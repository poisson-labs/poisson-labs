"""The world of F11's server tests: the local server through its loader, on F11's own fixture
system (a full `poisson.setup/2` file), with the stand-in Prove that runs the job's spec and
loopback hosts behind the lab's gateway.

The contract fixture is loaded as the server's own tests load it (`f0_support.Lab`), with one
change laid over its repo before the load: the stand-in system of `f11_system.py`, whose
`poisson.toml` is a full `poisson.setup/2` file, committed, and accepted in the registration.
The fixture's own runs are taken out of Prove's store unless a test asks for them, so every run
a test sees is one a job of its own made.
"""

from __future__ import annotations

import contextlib
import importlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Iterable, Mapping

import f0_support
import f11_format as fmt
import f11_support as s
import f11_system as system
from f0_support import q, run_to_end, start, wait  # noqa: F401
from f11_hosts import Provider, ToolHost

import lab_hosts  # noqa: E402 - beside the loader (tests/contract), on the path once f0_support is
import measured as measure  # noqa: E402 - the shared support's laid conversations (tests/contract, on the path once f0_support is)

EXTRA_KEYS = {system.ANTHROPIC_ENV: s.KEYS[system.ANTHROPIC_ENV], system.ORDERS_ENV: s.KEYS[system.ORDERS_ENV]}
GIT_ALLOWED = ("archive", "rev-parse", "ls-files", "status", "diff", "ls-tree", "cat-file")        # a job's git commands


class World:
    def __init__(self, tmp: Path, *, scene: str = "base", fresh: bool = True, checkout: bool = True, system_options: Mapping[str, Any] | None = None,
                 environ: Mapping[str, str] | None = None, measured: bool = True, **options: Any):
        self.tmp = Path(tmp)
        self.provider = Provider()
        self.tools_host = ToolHost()
        self.system_options = dict(system_options or {})
        self.checkout = checkout
        self._undo: list[Any] = []
        for name, value in {**EXTRA_KEYS, **dict(environ or {})}.items():
            self._setenv(name, value)
        if fresh:
            options.setdefault("file_records", False)
        self.lab = f0_support.Lab(self.tmp, scene, mutate=self._lay, **options)
        self.api, self.fx, self.backend = self.lab.api, self.lab.fx, self.lab.backend
        self.home, self.folder, self.tools = self.lab.home, self.lab.folder, self.lab.tools
        self.sys = self.lab.s
        self.keys = {system.KEY_ENV: self.fx.markers["key"], **EXTRA_KEYS}
        if fresh:
            for path in list(self.tools.store.iterdir()):
                shutil.rmtree(path) if path.is_dir() else path.unlink()
        registration = self.folder / ".poisson" / "lab" / "registration.json"
        if registration.is_file():                           # the loader names a second repo that is no checkout here;
            doc = json.loads(registration.read_text(encoding="utf-8"))    # with it the change library cannot rule a core change out
            doc["repos"] = {}
            registration.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
        self.seen_file = self.tools.folder / "seen.jsonl"
        self.seen_file.write_text("", encoding="utf-8")
        shim = self.tools.bin / "poisson-prove"
        shim.write_text(f'#!/bin/sh\nPYTHONPATH="{s.SITE}${{PYTHONPATH:+:$PYTHONPATH}}" F11_SEEN="{self.seen_file}" '
                        f'exec "{sys.executable}" "{s.PROVE}" "$@"\n', encoding="utf-8")
        shim.chmod(0o755)
        self._put_reader()
        self.store_opens: list[str] = []
        self._watch_store()
        #: The world's own measuring job, and what has been laid in it (`measure`).
        self.measuring: str | None = None
        self.limit: Any = ...                 # the output limit laid conversations' agent calls carry; `...` for no key
        self.laid: set[str] = set()
        if measured and fresh and self.api is not None:
            self.measuring = f"{self.sys}-measured-1"
            measure.file_job(home=self.home, store=self.tools.store, folder=self.folder, install=self.backend.install, system=str(self.sys),
                             name=self.measuring, at=self.backend.clock(), plan=False, laid=False)
            self.backend.restart()

    # ---- the measuring step
    def measure(self, body: Mapping[str, Any]) -> None:
        """Put one finished conversation of each scenario a live run names on record, on the
        models it runs on, so its plan is priced: a live plan with a scenario not measured is
        not ready. The lines are laid in a job of the world's own, filed empty when the world
        was made, with their rows in the store, each measured at $0: so the stand-in provider
        answers nothing for it, Prove is asked nothing, and a plan under any cap is ready and
        meets its cap as its job runs. `plan` does this before it asks. A world made with
        `measured=False` lays nothing: its plans find the system as its own jobs left it."""
        if self.measuring is None or body.get("kind") not in ("baseline", "compare"):     # a smoke needs none
            return
        arm = body.get("arm") if isinstance(body.get("arm"), dict) else {}
        model = arm.get("model") if arm.get("kind") in ("model", "local") else None
        named = body.get("scenarios")
        try:
            now = json.dumps([measure.standing(self.folder), named, model, arm.get("kind") == "local"], sort_keys=True)
        except Exception:  # noqa: BLE001 - a setup that cannot be read is measured no further
            return
        if now not in self.laid:
            measure.lay(home=self.home, store=self.tools.store, folder=self.folder, job=self.measuring, at=self.backend.clock(),
                        usage=measure.FREE, scenarios=list(named) if isinstance(named, list) else None, agent_model=model,
                        local=arm.get("kind") == "local", output_limit=self.limit)
            self.laid.add(now)

    def names_a_limit(self, limit: int | None, held: Any = ...) -> None:
        """The agent's finished calls named this output limit: one finished conversation of
        each scenario is laid whose agent call carries it, and every conversation laid after
        carries it too. A plan then counts one call's hold at that limit, whatever the agent
        sends when the job runs. With `held`, the laid call also says what input it was held at,
        and a plan counts a request of that size; with none, a plan counts its own allowance."""
        assert self.measuring is not None, "a world made with measured=False has no job to lay lines in"
        self.limit = limit
        measure.lay(home=self.home, store=self.tools.store, folder=self.folder, job=self.measuring, at=self.backend.clock(),
                    usage=measure.FREE, output_limit=limit, input_held=held)

    def _watch_store(self) -> None:
        """Keep every open of a file inside Prove's store that this process makes outside
        Prove's own reader and outside the test's own thread: the lab's own (F11.6)."""
        import threading

        test_thread, world = threading.get_ident(), self
        state = {"on": True}

        def hook(event: str, args: tuple) -> None:
            if not state["on"] or event != "open" or not args or not isinstance(args[0], (str, bytes, os.PathLike)):
                return
            if threading.get_ident() == test_thread or world.reader.reading():
                return
            path = os.fsdecode(args[0])
            if within(path, world.tools.store) and not path.endswith("events.jsonl"):    # progress is the event log's (F0.60)
                world.store_opens.append(path)

        sys.addaudithook(hook)
        self._undo.append(lambda: state.update(on=False))

    # ---- laying the system over the fixture's repo
    @property
    def orders_url(self) -> str:
        return self.tools_host.url(host="localhost")

    def _lay(self, fixture: Path) -> None:
        repo = fixture / "repo"
        file = system.lay(repo, provider=self.provider.url(), orders=self.orders_url, **self.system_options)
        if not self.checkout:
            shutil.rmtree(repo / ".git")
        self._accept(fixture, file)

    @staticmethod
    def _accept(fixture: Path, file: Path) -> None:
        digest = system.digest(file)
        registration = file.parent / ".poisson" / "lab" / "registration.json"
        if registration.is_file():
            doc = json.loads(registration.read_text(encoding="utf-8"))
            doc["setup_sha256"] = digest
            doc["repos"] = {}                                 # no repo that is not a checkout on this machine
            doc["accepted_at"] = "2026-11-21T00:00:00Z"       # after the system's last commit
            registration.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
        manifest = fixture / "fixture.json"
        if manifest.is_file():
            doc = json.loads(manifest.read_text(encoding="utf-8"))
            doc["system"]["setup_sha256"] = digest
            manifest.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")

    def relay(self, commit: bool = True, agree: bool = True, **options: Any) -> Path:
        """Write the system again in the served folder with other options, and accept the file:
        the file itself, and where its `[[hosts]]` rows send their keys, as a person would at
        `poisson approve`. With `agree` false only the rows agreed before stay agreed."""
        self.system_options.update(options)
        file = system.lay(self.folder, provider=self.provider.url(), orders=self.orders_url, commit=commit, **self.system_options)
        self._accept(self.folder.parent, file)
        lab_hosts.accept(self.home, self.folder)
        if agree:
            lab_hosts.agree(self.home, self.folder)
        return file

    def git(self, *args: str, check: bool = True) -> str:
        return system.git(self.folder, *args, check=check)

    def commit(self, message: str = "a change") -> str:
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message, "--allow-empty")
        return self.git("rev-parse", "HEAD")

    # ---- the stand-ins
    def _setenv(self, name: str, value: str | None) -> None:
        old = os.environ.get(name)
        if value is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = value
        self._undo.append(lambda: os.environ.pop(name, None) if old is None else os.environ.__setitem__(name, old))

    def _put_reader(self) -> None:
        """Prove's reader, with `manifest` (the run's salt): F11's stand-in package in place of
        the loader's, for the server's own process."""
        held = {k: v for k, v in sys.modules.items() if k == "poisson_prove" or k.startswith("poisson_prove.")}
        for k in held:
            del sys.modules[k]
        sys.path.insert(0, str(s.SITE))

        def undo() -> None:
            for k in [k for k in sys.modules if k == "poisson_prove" or k.startswith("poisson_prove.")]:
                del sys.modules[k]
            sys.modules.update(held)
            if str(s.SITE) in sys.path:
                sys.path.remove(str(s.SITE))

        self._undo.append(undo)
        self.reader = importlib.import_module("poisson_prove.store")
        self.reader.CALLS.clear()
        self.reader.MANIFESTS.clear()

    def how(self, **how: Any) -> None:
        """Script the stand-in Prove (see its docstring). The stand-in then answers as another
        Prove would, so its command is put on `PATH` afresh, as installing another Prove puts
        it: the server keeps Prove's list of runs for as long as the store, the environment
        and the program on `PATH` are the same."""
        (self.tools.folder / "f11.json").write_text(json.dumps(how), encoding="utf-8")
        shim = self.tools.bin / "poisson-prove"
        fresh = shim.with_name("poisson-prove.new")
        fresh.write_bytes(shim.read_bytes())
        fresh.chmod(0o755)
        os.replace(fresh, shim)

    def close(self) -> None:
        # This world's own changes are undone first, newest first, and the loader's after them.
        # The stand-in reader was put in over the loader's: undone after the loader's close, it
        # would put the loader's stand-in back into `sys.modules` for every test file that runs
        # later in this process.
        for undo in reversed(self._undo):
            with contextlib.suppress(Exception):
                undo()
        with contextlib.suppress(Exception):
            self.lab.close()
        self.provider.close()
        self.tools_host.close()

    # ---- plans and jobs
    def plan(self, **body: Any) -> Any:
        self.measure(body)
        return self.api.post(f"/systems/{self.sys}/plans", {"where": "this_machine", "cap_usd": "5.00", **body})

    def planned(self, **body: Any) -> dict:
        return self.plan(**body).must_be(201).json

    def start(self, plan: str, **kw: Any) -> Any:
        return start(self.api, plan, **kw)

    def job(self, name: str) -> dict:
        return self.api.get(f"/jobs/{q(name)}").must_be(200).json

    def wait(self, name: str, seconds: float = 120.0, until: Any = None) -> dict:
        return wait(self.api, name, until=until, seconds=seconds)

    def run(self, seconds: float = 120.0, **body: Any) -> tuple[dict, dict]:
        plan = self.planned(**body)
        assert plan["ready"] is True, plan["not_ready"]
        started = self.start(plan["name"]).must_be(202).json
        return plan, self.wait(started["name"], seconds)

    def baseline(self, **body: Any) -> dict:
        _, job = self.run(kind="baseline", **body)
        assert job["status"] == "done", (job, self.log(job["name"]))
        return job

    def compare(self, **body: Any) -> tuple[dict, dict]:
        return self.run(kind="compare", **body)

    def stop(self, job: str) -> None:
        self.api.post(f"/jobs/{q(job)}/stop").must_be(200)

    def log(self, job: str) -> list[str]:
        return [item["line"] for item in self.api.items(f"/jobs/{q(job)}/log")]

    def comparison(self, name: str) -> dict:
        return self.api.get(f"/comparisons/{q(name)}").must_be(200).json

    # ---- a job's files
    def job_folder(self, job: str) -> Path:
        return self.home / "jobs" / job

    def job_file(self, job: str) -> dict:
        return json.loads((self.job_folder(job) / "job.json").read_text(encoding="utf-8"))

    def file(self, job: str, name: str) -> Any:
        return json.loads((self.job_folder(job) / name).read_text(encoding="utf-8"))

    def tapes(self, job: str) -> dict[str, list[Path]]:
        root = self.job_folder(job) / "tapes"
        return {side.name: fmt.tapes_in(side) for side in sorted(root.iterdir()) if side.is_dir()} if root.is_dir() else {}

    def ledger(self, job: str) -> list[dict]:
        file = self.job_folder(job) / "ledger.jsonl"
        return [json.loads(line) for line in file.read_text(encoding="utf-8").splitlines() if line.strip()] if file.is_file() else []

    def spec(self, job: str) -> dict:
        import tomllib
        return tomllib.loads((self.job_folder(job) / "spec" / "prove.toml").read_text(encoding="utf-8"))

    # ---- what Prove was asked, and what it holds
    def commands(self, verb: str | None = None) -> list[list[str]]:
        ran = self.lab.ran("poisson-prove")
        return [c for c in ran if verb is None or verb in c]

    def sweeps(self, dry: bool | None = None) -> list[list[str]]:
        return [c for c in self.commands("sweep") if dry is None or ("--dry-run" in c) == dry]

    def stored(self, prove_run: str) -> list[dict]:
        return self.reader.Store(self.tools.store).read(prove_run, trace="full").to_dict("records")

    def prove_runs(self, job: str) -> list[str]:
        return [run["prove_run"] for run in self.job_file(job)["runs"]]

    def manifest(self, prove_run: str) -> dict:
        return json.loads((self.tools.store / prove_run / "manifest.json").read_text(encoding="utf-8"))

    def seen(self, what: str = "env") -> list[dict]:
        lines = [json.loads(line) for line in self.seen_file.read_text(encoding="utf-8").splitlines() if line.strip()]
        return [line for line in lines if line.get("what") == what]

    # ---- the runs file
    @property
    def layer_file(self) -> Path:
        return self.folder / ".poisson" / "upstream" / "layer.json"

    def layer(self) -> dict | None:
        return json.loads(self.layer_file.read_text(encoding="utf-8")) if self.layer_file.is_file() else None

    def layer_runs(self) -> dict[tuple[str, tuple], int]:
        """The runs file's entries, counted by scenario and the tools called."""
        out: dict[tuple[str, tuple], int] = {}
        for run in (self.layer() or {"runs": []})["runs"]:
            key = (run["scenario"], tuple(run["tools"]))
            out[key] = out.get(key, 0) + int(run.get("count", 1))
        return out

    def downstream(self, node: str = "check_policy") -> dict[str, tuple]:
        """What the real change library answers for a tool of this checkout (a run records tool calls only), read from the runs
        file as it stands: `{scenario: (outcome, reason, runs)}`. Asked in a process of its own,
        outside the loader's stand-ins."""
        code = (
            "import json, sys\nfrom datetime import datetime, timezone\nfrom poisson_labs import downstream as d\n"
            "q = d.Question(ask='node', node=sys.argv[2], change_kind=None, files=(), since=None, base=None, head=None, repo=None)\n"
            "r = d.answer(project=sys.argv[1], setup=None, question=q, now=datetime.now(timezone.utc))\n"
            "doc = json.loads(r.envelope)\n"
            "print(json.dumps({x['scenario']: [x['outcome'], x['reason'], x['runs']] for x in doc['walk']['scenarios']}))\n")
        found = str(Path(s.lab().__file__).resolve().parents[1])
        self.git("status", "--porcelain")        # the loader copied the checkout: let git see its files are as indexed
        out = subprocess.run([sys.executable, "-c", code, str(self.folder.resolve()), node], capture_output=True, text=True,
                             env=s.clean_env(PYTHONPATH=found, GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_SYSTEM="/dev/null"), timeout=120)
        assert out.returncode == 0, out.stderr[-800:]
        return {k: tuple(v) for k, v in json.loads(out.stdout).items()}

    def plant_run(self, name: str, created_at: str, rows: list[dict]) -> None:
        """A run in Prove's store that no job of the lab made: as Prove itself, or Trace's
        import, leaves one."""
        folder = self.tools.store / name
        folder.mkdir(parents=True)
        (folder / "manifest.json").write_text(json.dumps({"run_id": name, "run_name": name, "created_at": created_at, "run_salt": "feedfacefeedface"}), encoding="utf-8")
        (folder / "rows.jsonl").write_text("".join(json.dumps({"run_id": name, **row}) + "\n" for row in rows), encoding="utf-8")
        # Prove 0.5.0's eleven keys; the stand-in numbers the list when it prints it.
        entry = {"number": 0, "run_id": name, "run_name": name, "status": "complete", "backend": "local", "target_id": "agent",
                 "t_unit": "turns", "rows": len(rows), "no_outcome": 0, "created_at": created_at, "poisson_prove_version": "0.5.0"}
        (folder / "entry.json").write_text(json.dumps(entry, indent=2), encoding="utf-8")

    def hide_prove(self) -> None:
        """Make `poisson_prove` not importable in the server's own process, as on a machine
        where Prove's package is not installed beside the lab."""
        import importlib.abc

        class Hidden(importlib.abc.MetaPathFinder):
            def find_spec(self, name: str, path: Any = None, target: Any = None) -> Any:
                if name == "poisson_prove" or name.startswith("poisson_prove."):
                    raise ImportError("No module named 'poisson_prove'")
                return None

        finder = Hidden()
        held = {k: v for k, v in sys.modules.items() if k == "poisson_prove" or k.startswith("poisson_prove.")}
        for k in held:
            del sys.modules[k]
        sys.meta_path.insert(0, finder)
        self._undo.append(lambda: (sys.meta_path.remove(finder) if finder in sys.meta_path else None, sys.modules.update(held)))

    # ---- a watch on git
    def watch_git(self) -> Path:
        """Put a `git` first on PATH that writes down each command line and its working folder,
        then runs the real one."""
        log = self.tools.folder / "git.jsonl"
        log.write_text("", encoding="utf-8")
        without = os.pathsep.join(p for p in os.environ.get("PATH", "").split(os.pathsep) if p != str(self.tools.bin))
        real = subprocess.run(["which", "git"], capture_output=True, text=True, env={**os.environ, "PATH": without}).stdout.strip()
        assert real, "git is not on PATH"
        file = self.tools.bin / "git"
        file.write_text(f'#!/bin/sh\n"{sys.executable}" "{s.STANDINS / "git_log.py"}" "{log}" "$@"\nexec "{real}" "$@"\n', encoding="utf-8")
        file.chmod(0o755)
        return log

    @staticmethod
    def git_commands(log: Path) -> list[dict]:
        out = []
        for line in log.read_text(encoding="utf-8").splitlines():
            entry = json.loads(line)
            entry["verb"], entry["where"] = git_verb(entry["argv"], entry["cwd"])
            out.append(entry)
        return out

    # ---- everything the lab kept, as bytes, for a marker hunt
    def kept(self, roots: Iterable[Path] | None = None) -> dict[str, bytes]:
        out: dict[str, bytes] = {}
        for root in roots or (self.home, self.tools.store):
            for p in sorted(Path(root).rglob("*")):
                if p.is_file() and p.name != "planted-key-file" and p.name != "service.token":
                    out[str(p)] = fmt.tape_bytes(p) if p.name.endswith(".jsonl.gz") else p.read_bytes()
        return out


_GIT_TAKES = ("-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path", "--super-prefix", "--config-env")


def git_verb(argv: list[str], cwd: str) -> tuple[str | None, str]:
    """The verb of a git command line, and the folder it worked in."""
    where, i = cwd, 0
    while i < len(argv):
        a = argv[i]
        if a == "-C" and i + 1 < len(argv):
            where = os.path.join(where, argv[i + 1])
            i += 2
        elif a in _GIT_TAKES and i + 1 < len(argv):
            i += 2
        elif a.startswith("-"):
            i += 1
        else:
            return a, where
    return None, where


def within(path: str | Path, folder: Path) -> bool:
    a, b = os.path.realpath(path), os.path.realpath(folder)
    return a == b or a.startswith(b + os.sep)


def value_of(argv: list[str], option: str) -> str | None:
    for i, a in enumerate(argv):
        if a == option and i + 1 < len(argv):
            return argv[i + 1]
        if a.startswith(option + "="):
            return a.split("=", 1)[1]
    return None


def bare(argv: list[str]) -> list[str]:
    """A sweep's bare words: what is neither an option nor an option's value nor the verb."""
    takes = {"--store", "--max-cost", "--name", "--pair-with", "--replicates", "--salt", "--max-rollouts"}
    out, i = [], 0
    while i < len(argv):
        a = argv[i]
        if a in takes:
            i += 2
            continue
        if not a.startswith("--") and a != "sweep":
            out.append(a)
        i += 1
    return out
