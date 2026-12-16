"""The world of the keyless demo's server tests: the lab's own local server through its loader
(`tests/f0_server/f0_support.py`'s `Lab`, as the runs tests' world loads it), with the fixture demo
installed beside it, the stand-in Prove that really runs each job's spec through the lab's
rollout (`standins/prove_cli.py`), and the real change library.

The loader's contract fixture system is served too and left alone: the demo is laid down by the
server's own O8 with `{demo: true}`, into a folder of this world's, and every plan and job a test
makes is on that system. The loader's stand-in change library answers from the contract fixture
for every folder, so it is taken out: reach on the demo is the real library's, from the runs the
demo's own jobs made.
"""

from __future__ import annotations

import contextlib
import importlib
import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any, Iterable, Mapping

import f0_support
import f11_format as fmt
import kd_support as s
from f0_support import q, start, wait


PLANTED_NAME = "PLANTED PERSON"
PLANTED_EMAIL = "planted.person@example.test"
PLANTED_SIGNING_KEY = "PLANTEDSIGNINGKEY0123"
PLANTED_TEMPLATE = "PLANTED-TEMPLATE-DESCRIPTION"
#: The word the gateway forwards for a system that is not the demo: made up, and no key's shape.
PLAIN_KEY = "kd-made-up-word-for-the-scripted-provider"
GIT_LOG = Path(__file__).resolve().parent.parent / "f11_runs" / "standins" / "git_log.py"
#: What laying the demo down, the planted change and the lab's reads may ask of git. Nothing that
#: fetches is among them (KD.12).
GIT_FETCHES = ("clone", "fetch", "pull", "remote", "ls-remote", "submodule", "archive", "bundle", "push")


class World:
    def __init__(self, tmp: Path, *, demo: Any, environ: Mapping[str, str | None] | None = None, real_library: bool = True,
                 netoff: bool = False, real_prove: bool = False, **options: Any):
        self.tmp = Path(tmp)
        self.demo = demo
        self._undo: list[Any] = []
        self.netoff_log = self.tmp.parent / (self.tmp.name + "-netoff.log")
        if netoff:
            # every Python the server starts (Prove, the rollout, the system's own code) raises on
            # anything but loopback, and writes down what it tried
            self.netoff_log.write_text("", encoding="utf-8")
            self._setenv("KD_NETOFF_LOG", str(self.netoff_log))
            self._setenv("PYTHONPATH", os.pathsep.join([str(s.NETOFF), *[p for p in os.environ.get("PYTHONPATH", "").split(os.pathsep) if p]]))
        # the demo's wheel, where this process and every child the server starts will find it
        # (`demo=None`: a machine where the demo wheel is not installed)
        if demo is not None:
            path = [str(demo.site), *[p for p in os.environ.get("PYTHONPATH", "").split(os.pathsep) if p and p != str(demo.site)]]
            self._setenv("PYTHONPATH", os.pathsep.join(path))
            sys.path.insert(0, str(demo.site))
            self._undo.append(lambda: sys.path.remove(str(demo.site)) if str(demo.site) in sys.path else None)
        importlib.invalidate_caches()
        for name in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "OPENAI_BASE_URL", "ANTHROPIC_BASE_URL"):
            self._setenv(name, None)                       # no key variable of the tester's own
        for name, value in dict(environ or {}).items():
            self._setenv(name, value)
        options.setdefault("file_records", False)
        self.lab = f0_support.Lab(self.tmp, "base", **options)
        self.api, self.backend = self.lab.api, self.lab.backend
        self.home, self.tools = self.lab.home, self.lab.tools
        for path_ in list(self.tools.store.iterdir()):          # the contract fixture's own runs: every run seen is a job's own
            shutil.rmtree(path_) if path_.is_dir() else path_.unlink()
        if real_library and self.backend.library is not None:
            self.backend.library.remove()
        self.real_prove = real_prove
        shim = self.tools.bin / "poisson-prove"
        if real_prove:
            # the tests that wait on Prove's release: no stand-in command and no stand-in reader,
            # so the server runs the `poisson-prove` and reads with the `poisson_prove` this
            # environment has. The command in the tools' folder only writes each command line
            # down where the stand-in writes its own, then becomes the real one.
            shim.unlink()
            real = shutil.which("poisson-prove", path=os.pathsep.join(
                p for p in os.environ.get("PATH", "").split(os.pathsep) if Path(p) != self.tools.bin))
            if real is not None:
                shim.write_text(
                    f"#!{sys.executable}\nimport json, os, sys\n"
                    f'with open({str(self.tools.log)!r}, "a", encoding="utf-8") as f:\n'
                    '    f.write(json.dumps({"tool": "poisson-prove", "argv": sys.argv[1:], "cwd": os.getcwd()}) + "\\n")\n'
                    f"os.execv({real!r}, [{real!r}, *sys.argv[1:]])\n", encoding="utf-8")
                shim.chmod(0o755)
            for name in [k for k in sys.modules if k == "poisson_prove" or k.startswith("poisson_prove.")]:
                del sys.modules[name]
            for site in [p for p in sys.path if p.endswith(os.path.join("standins", "site"))]:
                sys.path.remove(site)
                self._undo.append(lambda site=site: sys.path.insert(0, site))
            importlib.invalidate_caches()
        else:
            shim.write_text(f'#!/bin/sh\nPYTHONPATH="{s.F11_SITE}${{PYTHONPATH:+:$PYTHONPATH}}" exec "{sys.executable}" "{s.PROVE}" "$@"\n',
                            encoding="utf-8")
            shim.chmod(0o755)
        # the keychain, stood in: the lab asks macOS whether it holds a key of a name (never its
        # value). Here it holds none, whatever the tester's own keychain holds, and is never asked.
        keychain = self.tools.bin / "security"
        keychain.write_text("#!/bin/sh\nexit 44\n", encoding="utf-8")
        keychain.chmod(0o755)
        if real_prove:
            self.reader = importlib.import_module("poisson_prove.store")
        else:
            self._put_reader()
        # the loader serves without `poisson up`, which is what writes the address a client reads:
        # written here, so the chat, the commands and the MCP server a test starts find this server
        (self.home / "service.address").write_text(self.backend.address + "\n", encoding="utf-8")
        self.work = self.tmp.parent / (self.tmp.name + "-work")
        self.work.mkdir()
        self.sys: str | None = None
        self.folder: Path | None = None

    # ---- the stand-ins
    def _setenv(self, name: str, value: str | None) -> None:
        old = os.environ.get(name)
        if value is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = value
        self._undo.append(lambda: os.environ.pop(name, None) if old is None else os.environ.__setitem__(name, old))

    def _put_reader(self) -> None:
        """Prove's reader with `manifest` (the run's salt): the runs tests' stand-in package, in
        place of the loader's, for the server's own process."""
        held = {k: v for k, v in sys.modules.items() if k == "poisson_prove" or k.startswith("poisson_prove.")}
        for k in held:
            del sys.modules[k]
        sys.path.insert(0, str(s.F11_SITE))

        def undo() -> None:
            for k in [k for k in sys.modules if k == "poisson_prove" or k.startswith("poisson_prove.")]:
                del sys.modules[k]
            sys.modules.update(held)
            if str(s.F11_SITE) in sys.path:
                sys.path.remove(str(s.F11_SITE))

        self._undo.append(undo)
        self.reader = importlib.import_module("poisson_prove.store")

    def how(self, **how: Any) -> None:
        """Script the stand-in Prove (see its docstring): `kd.json`, and the runs stand-in's
        `f11.json`."""
        own = {k: v for k, v in how.items() if k in ("fresh_seeds", "limit")}
        (self.tools.folder / "kd.json").write_text(json.dumps(own), encoding="utf-8")
        (self.tools.folder / "f11.json").write_text(json.dumps({k: v for k, v in how.items() if k not in own}), encoding="utf-8")

    def close(self) -> None:
        # this world's own changes are undone first, newest first, and the loader's after them:
        # a variable both changed (PATH) must end as it was before either
        for undo in reversed(self._undo):
            with contextlib.suppress(Exception):
                undo()
        with contextlib.suppress(Exception):
            self.lab.close()

    # ---- a person's git settings, planted, and a watch on git
    def plant_git_settings(self) -> Path:
        """Give this process, and so every git the server starts, a person's global git
        settings: a name and an email, a signing key with signing on, a hooks path and a
        template whose hooks write a marker, a signing program that writes one, and fsmonitor
        on. Gives the marker file: it stays empty when none of them ran."""
        base = self.tmp.parent / (self.tmp.name + "-person")
        (base / "hooks").mkdir(parents=True)
        (base / "template" / "hooks").mkdir(parents=True)
        marker = base / "ran.log"
        marker.write_text("", encoding="utf-8")

        def script(path: Path, word: str, code: int = 0) -> None:
            path.write_text(f'#!/bin/sh\necho "{word} $*" >> "{marker}"\nexit {code}\n', encoding="utf-8")
            path.chmod(0o755)

        for hook in ("pre-commit", "prepare-commit-msg", "commit-msg", "post-commit", "post-checkout", "post-index-change", "pre-applypatch",
                     "post-applypatch", "applypatch-msg", "reference-transaction"):
            script(base / "hooks" / hook, f"hook {hook}")
            script(base / "template" / "hooks" / hook, f"template-hook {hook}")
        (base / "template" / "description").write_text(PLANTED_TEMPLATE + "\n", encoding="utf-8")
        script(base / "sign", "signing-program", 1)
        script(base / "monitor", "fsmonitor")
        (base / "gitconfig").write_text(
            f"[user]\n\tname = {PLANTED_NAME}\n\temail = {PLANTED_EMAIL}\n\tsigningkey = {PLANTED_SIGNING_KEY}\n"
            f"[commit]\n\tgpgsign = true\n[tag]\n\tgpgsign = true\n[gpg]\n\tprogram = {base / 'sign'}\n"
            f"[core]\n\thooksPath = {base / 'hooks'}\n\tfsmonitor = {base / 'monitor'}\n"
            f"[init]\n\ttemplateDir = {base / 'template'}\n\tdefaultBranch = planted-branch\n", encoding="utf-8")
        self._setenv("GIT_CONFIG_GLOBAL", str(base / "gitconfig"))
        self._setenv("GIT_CONFIG_NOSYSTEM", None)
        self._setenv("GIT_AUTHOR_NAME", None)
        self._setenv("GIT_COMMITTER_NAME", None)
        self._setenv("GIT_AUTHOR_EMAIL", None)
        self._setenv("GIT_COMMITTER_EMAIL", None)
        return marker

    def hide_git(self) -> None:
        """Make git not found by the server, as on a machine without it: its PATH holds the
        stand-in tools' folder and nothing else."""
        self._setenv("PATH", str(self.tools.bin))

    def watch_git(self) -> Path:
        """Put a `git` first on the server's PATH that writes down each command line and its
        working folder, then runs the real one (as the runs tests' world does)."""
        import subprocess

        log = self.tools.folder / "git.jsonl"
        log.write_text("", encoding="utf-8")
        without = os.pathsep.join(p for p in os.environ.get("PATH", "").split(os.pathsep) if p != str(self.tools.bin))
        real = subprocess.run(["which", "git"], capture_output=True, text=True, env={**os.environ, "PATH": without}).stdout.strip()
        assert real, "git is not on PATH"
        file = self.tools.bin / "git"
        file.write_text(f'#!/bin/sh\n"{sys.executable}" "{GIT_LOG}" "{log}" "$@"\nexec "{real}" "$@"\n', encoding="utf-8")
        file.chmod(0o755)
        return log

    @staticmethod
    def git_verbs(log: Path) -> list[str]:
        import f11_world

        out = []
        for line in log.read_text(encoding="utf-8").splitlines():
            entry = json.loads(line)
            out.append(str(f11_world.git_verb(entry["argv"], entry["cwd"])[0]))
        return out

    # ---- laying the demo down
    def lay_reply(self, folder: Path | None = None, **more: Any) -> Any:
        """O8 with `{demo: true}`, the folder the command runs in sent as `dir` (README.md)."""
        return self.api.post("/systems", {"demo": True, "dir": str(folder or self.work), **more})

    def lay(self, folder: Path | None = None) -> dict:
        record = self.lay_reply(folder).must_be(201).json
        self.sys = q(record["name"])
        self.folder = (folder or self.work) / record["name"]
        return record

    def system(self) -> dict:
        return self.api.get(f"/systems/{self.sys}").must_be(200).json

    def record(self) -> dict:
        return s.read_json(self.folder / ".poisson" / "lab" / "demo.json")

    def git(self, *args: str, check: bool = True) -> str:
        return s.git(self.folder, *args, check=check)

    def status(self) -> str:
        return self.git("status", "--porcelain=v2", "--untracked-files=all")

    # ---- plans and jobs
    def plan(self, kind: str, **body: Any) -> Any:
        return self.api.post(f"/systems/{self.sys}/plans", {"kind": kind, "where": "this_machine", **body})

    def planned(self, kind: str, **body: Any) -> dict:
        return self.plan(kind, **body).must_be(201).json

    def start(self, plan: str, **kw: Any) -> Any:
        return start(self.api, plan, **kw)

    def jobs(self) -> list[dict]:
        return [j for j in self.api.items("/jobs") if j["system"] == self.sys]

    def job(self, name: str) -> dict:
        return self.api.get(f"/jobs/{q(name)}").must_be(200).json

    def wait(self, name: str, seconds: float = 180.0) -> dict:
        return wait(self.api, name, seconds=seconds)

    def run(self, kind: str, seconds: float = 180.0, **body: Any) -> tuple[dict, dict]:
        plan = self.planned(kind, **body)
        assert plan["ready"] is True, plan["not_ready"]
        started = self.start(plan["name"]).must_be(202).json
        return plan, self.wait(started["name"], seconds)

    def done(self, kind: str, **body: Any) -> tuple[dict, dict]:
        plan, job = self.run(kind, **body)
        assert job["status"] == "done", (job, self.log(job["name"]), self.job_file(job["name"]).get("failed"))
        return plan, job

    def log(self, job: str) -> list[str]:
        return [item["line"] for item in self.api.items(f"/jobs/{q(job)}/log")]

    def comparison(self, name: str) -> dict:
        """O33, its numbers as plain numbers (the shared client keeps each as it was written)."""
        return json.loads(self.api.get(f"/comparisons/{q(name)}").must_be(200).text)

    def four(self) -> dict[str, tuple[dict, dict]]:
        """The demo's four runs, each a plan started and run to `done`: the one conversation, the
        baseline, the first comparison, and "Run all instead"."""
        out = {"smoke": self.done("smoke"), "baseline": self.done("baseline")}
        out["first"] = self.done("compare")
        out["all"] = self.done("compare", all=True)
        return out

    # ---- the setup file
    def setup_text(self) -> str:
        return (self.folder / "poisson.toml").read_text(encoding="utf-8")

    def accept(self, text: str) -> Any:
        """O12: a person accepts this text as the setup file, and with it where each `[[hosts]]`
        row that asks sends its key, as `poisson approve` does after its one question. The demo's
        own rows are on the providers' own addresses and ask nothing."""
        import lab_hosts

        return self.api.put(f"/systems/{self.sys}/setup", {"text": text, "by": "A. Tester", "agreed_hosts": lab_hosts.asks(text)})

    def edit_setup(self, old: str, new: str) -> None:
        """Change the setup file and accept it as it then stands, as a person does."""
        text = self.setup_text()
        assert text.count(old) >= 1, old
        self.accept(text.replace(old, new)).must_be(200)

    # ---- a job's files
    def job_folder(self, job: str) -> Path:
        return self.home / "jobs" / job

    def job_file(self, job: str) -> dict:
        return s.read_json(self.job_folder(job) / "job.json")

    def replay(self, job: str) -> dict:
        return s.read_json(self.job_folder(job) / "replay.json")

    def spec(self, job: str) -> dict:
        import tomllib
        return tomllib.loads((self.job_folder(job) / "spec" / "prove.toml").read_text(encoding="utf-8"))

    # ---- what Prove was asked, printed and holds
    def commands(self, verb: str | None = None) -> list[list[str]]:
        return [c for c in self.lab.ran("poisson-prove") if verb is None or verb in c]

    def sweeps(self, dry: bool | None = None) -> list[list[str]]:
        return [c for c in self.commands("sweep") if dry is None or ("--dry-run" in c) == dry]

    def printed(self, verb: str) -> list[dict]:
        """Each document the stand-in Prove printed for a verb, as printed, oldest first. With
        real Prove nothing keeps what it printed but the job itself: the documents the jobs kept."""
        if self.real_prove:
            return [s.read_json(p) for p in sorted((self.home / "jobs").glob(f"*/{verb}.json"))]
        folder = self.tools.folder / "printed"
        return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(folder.glob(f"*-{verb}.txt"))] if folder.is_dir() else []

    def prove_runs(self, job: str) -> list[str]:
        return [run["prove_run"] for run in self.job_file(job)["runs"]]

    def rows(self, job: str) -> list[dict]:
        out: list[dict] = []
        for run in self.prove_runs(job):
            out += self.reader.Store(self.tools.store).read(run, trace="full").to_dict("records")
        return out

    # ---- everything the lab and Prove kept, for a marker hunt
    def kept_roots(self) -> list[Path]:
        return [self.home, self.tools.store, self.tools.folder, self.work]

    # ---- the dashboard's side (what a page is served)
    def as_dashboard(self, method: str, path: str, body: Any = None) -> Any:
        return self.lab.as_dashboard(method, path, self.lab.cookie(), body, **{"X-Poisson-Client": "dashboard"})

    def diff(self, job: str) -> dict:
        """Prove's `diff/1` for a comparison's job, as the job kept it."""
        return s.read_json(self.job_folder(job) / "diff.json")

    def pairs(self, comparison: str) -> list[dict]:
        return self.api.items(f"/comparisons/{q(comparison)}/rows")

    # ---- children: the lab's own commands, pointed at this world's server
    def _chat_environ(self, first_run: bool = False, **more: str) -> dict[str, str]:
        """The chat's own machine, as the plan tests' world gives it: a state folder that has seen
        a first run (or, with `first_run`, a fresh one that has seen none), no model, and the chat
        tests' own site folder, whose stand-in for model access answers that there is no model."""
        import site

        f4 = Path(__file__).resolve().parent.parent / "f4_chat"
        state = self.tmp.parent / (self.tmp.name + ("-first-chat-state" if first_run else "-chat-state")) / "poisson-labs"
        state.mkdir(parents=True, exist_ok=True)
        if not first_run:
            (state / "first-run").write_text(json.dumps({"schema": "poisson.chat.first_run/1", "at": "2026-11-20T10:00:00Z",
                                                         "version": "0.1.0a1"}) + "\n", encoding="utf-8")
        harness = self.tmp.parent / (self.tmp.name + "-harness")
        harness.mkdir(exist_ok=True)
        home = self.tmp.parent / (self.tmp.name + "-user-home")
        home.mkdir(exist_ok=True)
        env = self.environ()
        sites = list(site.getsitepackages()) + ([site.getusersitepackages()] if site.ENABLE_USER_SITE else [])
        env.update({"PYTHONPATH": str(f4 / "f4_site") + os.pathsep + env["PYTHONPATH"], "F4_HARNESS": "1",
                    "F4_SITES": os.pathsep.join(sites), "F4_MODEL": str(f4 / "f4_model.py"), "F4_MODEL_LOG": str(harness / "model.jsonl"),
                    "XDG_STATE_HOME": str(state.parent), "HOME": str(home), "PYTHONUTF8": "1", "BROWSER": "true", **more})
        return env

    def chat(self, *lines: str, cwd: Path | None = None, **env: str) -> str:
        """The chat in script mode: `poisson` in the demo's folder, these lines on a pipe."""
        import subprocess

        done = subprocess.run([sys.executable, "-m", "poisson_labs"], cwd=str(cwd or self.folder), env=self._chat_environ(**env),
                              input="".join(line + "\n" for line in lines).encode("utf-8"), capture_output=True, timeout=240)
        return done.stdout.decode("utf-8", "replace") + done.stderr.decode("utf-8", "replace")

    def terminal(self, *args: str, cwd: Path | None = None, first_run: bool = False, **env: str) -> s.Terminal:
        """A command of `poisson` at a pseudo-terminal, in plain lines."""
        return s.Terminal([sys.executable, "-m", "poisson_labs", *args], cwd or self.folder, self._chat_environ(first_run, **env))

    def mcp(self, tool: str, given: Mapping[str, Any]) -> tuple[str, Any]:
        """One tool of `poisson mcp`, started in the demo's folder as a coding agent starts it,
        asked with the MCP SDK's own client. Gives the result's text and its structured content."""
        import anyio
        from mcp import Client, StdioServerParameters

        server = StdioServerParameters(command=sys.executable, args=["-m", "poisson_labs", "mcp", "--dir", str(self.folder)],
                                       env=self._chat_environ(), cwd=str(self.folder))

        async def session() -> Any:
            async with Client(server, read_timeout_seconds=90) as client:
                result = await client.call_tool(tool, dict(given))
                texts = [block.text for block in result.content if block.type == "text"]
                return (texts[0] if texts else ""), result.structured_content

        return anyio.run(session)

    # ---- a system that is not the demo: the fixture's own code, live, against a scripted provider
    def plain_system(self, name: str = "air-own") -> tuple[str, Path, Any]:
        """A copy of the fixture's repo under another name, laid down by the test itself and
        registered by O8 with `{dir}`: an ordinary system with no demo record. Its host row
        points at a scripted provider on loopback (`kd_provider.Provider`), and the key the
        gateway forwards is a made-up word, so its runs are live, call no model and cost nothing."""
        import kd_provider

        provider = kd_provider.Provider()
        self._undo.append(provider.close)
        folder = self.work / name
        shutil.copytree(self.demo.root / "repo", folder)
        file = folder / "poisson.toml"
        text = file.read_text(encoding="utf-8").replace("https://api.openai.com/v1", provider.url("openai") + "/v1")
        text = text.replace('"poisson-air"', f'"{name}"').replace("[depends.poisson-air]", f"[depends.{name}]").replace('"poisson-air:', f'"{name}:')
        file.write_text(text, encoding="utf-8")
        s.git(folder, "init", "-q", "-b", "main")
        s.git(folder, "add", "-A")
        s.git(folder, "commit", "-q", "-m", "a system of the person's own")
        self._setenv("OPENAI_API_KEY", PLAIN_KEY)
        record = self.api.post("/systems", {"dir": str(folder)}).must_be(201).json
        # Accepted with where its host row sends the key: the scripted provider on this machine
        # is not the provider's own address, so it is a row a person agrees to.
        import lab_hosts

        self.api.put(f"/systems/{q(record['name'])}/setup", {"text": text, "by": "A. Tester", "agreed_hosts": lab_hosts.asks(text)}).must_be(200)
        s.git(folder, "add", "-A")
        s.git(folder, "commit", "-q", "-m", "accepted", "--allow-empty")
        return q(record["name"]), folder, provider

    def run_on(self, system: str, kind: str, **body: Any) -> tuple[dict, dict]:
        """Plan a run of a system and run it to its end. A live plan is priced from finished
        conversations of its scenarios, so one that is not ready for want of them is measured
        first, by the smoke the plan itself names (run live, as any job), and planned again."""
        def planned() -> dict:
            return self.api.post(f"/systems/{system}/plans", {"kind": kind, "where": "this_machine", **body}).must_be(201).json

        plan = planned()
        held = plan["not_ready"] or {}
        if held.get("reason") == "not_measured" and isinstance(held.get("next"), dict):
            smoke = self.api.post(f"/systems/{system}/plans", {"where": "this_machine", **held["next"]}).must_be(201).json
            assert smoke["ready"] is True, smoke["not_ready"]
            measured = self.wait(self.start(smoke["name"]).must_be(202).json["name"])
            assert measured["status"] == "done", ("the measuring smoke did not end done", measured)
            plan = planned()
        assert plan["ready"] is True, plan["not_ready"]
        started = self.start(plan["name"]).must_be(202).json
        return plan, self.wait(started["name"])

    def environ(self, **more: str) -> dict[str, str]:
        env = self.backend.environment()
        env.update({"NO_COLOR": "1", "TERM": "dumb", **more})
        return env


def loopback(host: Any) -> bool:
    import f11_support

    return f11_support._loopback(host)


def value_of(argv: list[str], option: str) -> str | None:
    for i, a in enumerate(argv):
        if a == option and i + 1 < len(argv):
            return argv[i + 1]
        if a.startswith(option + "="):
            return a.split("=", 1)[1]
    return None


def tape_names(folder: Path) -> list[str]:
    return [p.name for p in fmt.tapes_in(folder)]


def strings(value: Any) -> Iterable[str]:
    return fmt.strings(value)
