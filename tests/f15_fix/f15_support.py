"""What the fix plans' test modules share: a world served through the server's own loader with
the stand-ins for Prove and Trace, the developer's folder as a real git checkout with a change in its
working tree, snapshots of that folder, and readers of what the stand-ins were asked.

It shares no code with the lab. What it takes from the contract tests package is that package's
public pieces (the fixture, the wire), and from the server's tests their loader
(`tests/contract/local_server.py`), as it stands.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
from collections.abc import Callable, Iterable, Mapping
from decimal import Decimal
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
CONTRACT = REPO / "tests" / "contract"
STANDINS = HERE / "standins"
DOCUMENTS = HERE / "documents"
#: The action loop's one stand-in Prove, and the fix plans' fixture for it.
SHARED_PROVE = HERE.parent / "action_loop" / "prove_cli.py"
PROVE_FIXTURE = HERE / "f15_prove.py"
for _p in (str(CONTRACT), str(HERE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import local_server  # noqa: E402
from poisson_contract_tests import fixture as fixture_module  # noqa: E402
from poisson_contract_tests.fixture import Fixture  # noqa: E402
from poisson_contract_tests.plugin import TEST_INSTALL  # noqa: E402
from poisson_contract_tests.wire import (ID, MONEY, RECORD_KEYS, UTC, Api, Reply, loads_exact, q,  # noqa: E402,F401
                                         same_document, send, walk)

import f15_documents as docs  # noqa: E402
from f15_tap import Tap  # noqa: E402

TERMINAL = ("done", "stopped", "failed")
SYSTEM = "cs-agents"
BASELINE = "cs-agents-base-1"
BASELINE_RUN = "prove-run-base-1"
#: The comparison whose arm run is the selecting run of most tests, and that run.
SELECTING = "cs-agents-compare-8"
SELECTING_RUN = "cs-agents-arm-8"
SELECTING_PROVE_RUN = "prove-run-arm-8"
#: The setup's eight scenarios, in its order, and the four the fixture's runs hold rows for.
SCENARIOS = ("refund-simple", "refund-partial", "order-status", "address-change", "sc-slow", "sc-flaky", "sc-flaky-2",
             "sc-costly")
RUN_SCENARIOS = SCENARIOS[:4]
#: The setup's outcomes (the fixture's `poisson.toml`): one resolved, two that are not.
RESOLVED = "resolved"
DID_NOT_RESOLVE = ("wrong_refund", "escalated")
#: The setup's replicates.
REPLICATES = 3
#: The scenarios whose conversations did not all resolve in the selecting run, as most tests lay
#: its rows: two of the four.
FAILING = ("refund-simple", "order-status")

#: The files each scenario declares as its own, when a world is given `scenario_files` and no
#: `declares`.
DECLARED: dict[str, tuple[str, ...]] = {"refund-simple": ("scenarios/refunds.toml",), "order-status": ("scenarios/orders.toml",)}
FIX_SCHEMA = "poisson.api.fix/1"
#: A recording job, a fix job too, keeps `<home>/jobs/<job>/tapes.json`, and a pin made from the
#: fix reads its tapes through it.
TAPES_SCHEMA = "poisson.lab.tapes/1"
TAPES_ENTRY_KEYS = ("side", "file", "sha256", "bytes", "scenario", "config_hash", "seed", "run")
FIX_CHECK_SCHEMA = "poisson-trace.fix-check/2"
TRACE_VERDICTS = ("different", "no significant difference", "too small to tell")
TRACE_DIRECTIONS = ("failed less in new", "failed more in new", "no direction")

#: The git commands the lab may run in the developer's folder, by their first word.
GIT_ALLOWED = ("archive", "rev-parse", "diff", "status", "log", "ls-files", "ls-tree", "cat-file")
GIT_NEVER = ("checkout", "switch", "restore", "stash", "worktree", "branch", "tag", "commit", "add", "rm", "reset",
             "apply", "merge", "rebase", "cherry-pick", "clean", "config", "gc", "fetch", "pull")

#: The reason words and their sentences, as the words layer ships them. `baseline_too_small` is Prove's own.
REASONS: dict[str, str] = {
    "no_detectable_change": "A fix check needs the size of change it has to be able to see. Give it in points with --detect.",
    "size_not_worked_out": "Prove did not give the number of conversations this check needs, so the size is not worked out.",
    "none_did_not_resolve": "Every conversation resolved in that run, so there is nothing for a fix check to look at.",
    "not_a_failing_scenario": "A scenario you named had no conversation that did not resolve in that run.",
    "no_baseline": "There is no baseline yet. A fix check also measures your change against it.",
    "old_commit_unknown": "The run that found these conversations did not run on a commit, so the old code is not known. "
                          "Name it with --base.",
    "setup_changed": "Your change edits poisson.toml or a scenario file, so the two sides would not simulate the same scenarios.",
}


def until(what: Callable[[], Any], seconds: float = 30.0, every: float = 0.05) -> Any:
    deadline = time.monotonic() + seconds
    while True:
        got = what()
        if got:
            return got
        assert time.monotonic() < deadline, f"waited {seconds} seconds for nothing"
        time.sleep(every)


# ---------------------------------------------------------------- git, by the tests' own hand

def git(repo: Path, *args: str, check: bool = True) -> str:
    env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull,
           "GIT_AUTHOR_DATE": "2026-11-14T09:00:00Z", "GIT_COMMITTER_DATE": "2026-11-14T09:00:00Z"}
    done = subprocess.run(["git", "-C", str(repo), "-c", "commit.gpgsign=false", *args], env=env, capture_output=True, text=True)
    if check and done.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed in {repo}: {done.stderr.strip()}")
    return done.stdout.strip()


def head(repo: Path) -> str:
    return git(repo, "rev-parse", "HEAD")


def snapshot(root: Path, leave_out: Iterable[str] = ()) -> dict[str, tuple[str, int]]:
    """Every file and link under `root`, `.git` included, with the digest of its bytes and its
    mode. `leave_out` holds the paths under `root` whose contents are not held (the system's
    Prove store and `.poisson/`)."""
    skip = tuple(leave_out)
    out: dict[str, tuple[str, int]] = {}
    for p in sorted(Path(root).rglob("*")):
        rel = p.relative_to(root).as_posix()
        if any(rel == s or rel.startswith(s + "/") for s in skip):
            continue
        if p.is_symlink():
            out[rel] = ("link:" + os.readlink(p), 0)
        elif p.is_file():
            out[rel] = (hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_mode & 0o777)
        elif p.is_dir():
            out[rel] = ("dir", 0)
    return out


def moved(before: Mapping[str, Any], after: Mapping[str, Any]) -> list[str]:
    return sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))


# ---------------------------------------------------------------- the fixture, changed before a world loads it

def edit_manifest(folder: Path, change: Callable[[dict], Any]) -> None:
    file = folder / "fixture.json"
    m = json.loads(file.read_text(encoding="utf-8"))
    change(m)
    file.write_text(json.dumps(m, indent=2) + "\n", encoding="utf-8")


def _accept(folder: Path, setup: Path) -> None:
    """The setup file as changed is the one the fixture's registration accepted: its digest in
    the manifest and in the registration file, as the fixture had it for its own text."""
    digest = hashlib.sha256(setup.read_bytes()).hexdigest()
    edit_manifest(folder, lambda m: m["system"].update(setup_sha256=digest))
    registration = folder / "repo" / ".poisson" / "lab" / "registration.json"
    if registration.is_file():
        held = json.loads(registration.read_text(encoding="utf-8"))
        if "setup_sha256" in held:
            held["setup_sha256"] = digest
            registration.write_text(json.dumps(held, indent=2) + "\n", encoding="utf-8")


def edit_rows(folder: Path, run: str, change: Callable[[list[dict]], Any]) -> None:
    file = folder / "capture" / run / "rows.json"
    doc = json.loads(file.read_text(encoding="utf-8"))
    change(doc["rows"])
    file.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")


def lay_outcomes(rows: list[dict], failing: Iterable[str]) -> None:
    """Every conversation of a run resolves, but one in each scenario of `failing`: its first
    is `escalated`, and in `refund-simple` its second is `wrong_refund` too."""
    failing = tuple(failing)
    for row in rows:
        row["outcome"] = RESOLVED
        if row["scenario"] in failing and row["replicate"] == 0:
            row["outcome"] = "escalated"
        if row["scenario"] == "refund-simple" and "refund-simple" in failing and row["replicate"] == 1:
            row["outcome"] = "wrong_refund"


# ---------------------------------------------------------------- a world

class World:
    """The contract fixture, loaded and served by the server's own loader, with the stand-ins.

    The developer's folder (`folder`) is the fixture's repo, a real git checkout of six commits.
    By default every run of the fixture ran on its HEAD, clean; the selecting run's rows are laid
    so that exactly `failing` scenarios hold a conversation that did not resolve; and the working
    tree holds an uncommitted change to `agent/app.py`, the coding agent's draft.

    failing        the selecting run's scenarios with a conversation that did not resolve
    selecting      `{"commit": None}` or `{"dirty": True}`: the selecting run's commit
    baseline_back  how many commits before HEAD the baseline ran on (0: the same commit)
    same_salt      whether the selecting run's `run_salt` is the baseline's
    scenario_files files committed with the setup, path -> text; each scenario of `declares` carries its `files`
    declares       scenario -> the glob patterns of its `files` key; `DECLARED` when left out, none with `{}`
    change         files to write into the working tree after loading, path -> text (uncommitted)
    baseline       False: no baseline job is filed
    mutate         a last change to the built fixture folder before it is loaded
    after_load     a last change to the developer's folder, after the working tree's change is laid
    control        the stand-in Prove's control file, laid over `docs.control()`
    trace          the stand-in Trace's answer: `{"document", "exit", "stderr"}`
    """

    def __init__(self, tmp: Path, *, failing: Iterable[str] = FAILING, selecting: Mapping[str, Any] | None = None,
                 baseline_back: int = 0, same_salt: bool = True, change: Mapping[str, str] | None = None,
                 baseline: bool = True, mutate: Callable[[Path], None] | None = None,
                 control: Mapping[str, Any] | None = None, trace: Mapping[str, Any] | None = None,
                 scenario_files: Mapping[str, str] | None = None, declares: Mapping[str, Iterable[str]] | None = None,
                 recorder: Any = None, after_load: Callable[[Path], None] | None = None, **options: Any):
        tmp.mkdir(parents=True)
        built = fixture_module.build("base", tmp / "fixture")
        repo = built / "repo"
        if scenario_files:
            # A scenario's files are the ones its own `[[scenarios]]` table's `files` patterns match,
            # relative to the setup file's folder. Nothing is written under a `[scenarios]` table (an
            # older form, which cannot sit beside the tables). They are committed with the setup, and the
            # setup as changed is the one the fixture's registration accepted, as `recorder="build"` has
            # it below.
            setup = repo / "poisson.toml"
            text = setup.read_text(encoding="utf-8")
            for scenario, patterns in (DECLARED if declares is None else declares).items():
                table = f'[[scenarios]]\nid = {json.dumps(scenario)}\n'
                assert text.count(table) == 1, f"the fixture's setup has no one table for {scenario}"
                text = text.replace(table, table + f"files = [{', '.join(json.dumps(one) for one in patterns)}]\n", 1)
            assert "[scenarios]\n" not in text
            setup.write_text(text, encoding="utf-8")
            for rel, held in scenario_files.items():
                (repo / rel).parent.mkdir(parents=True, exist_ok=True)
                (repo / rel).write_text(held, encoding="utf-8")
            git(repo, "add", "--", "poisson.toml", *scenario_files)
            git(repo, "-c", "user.name=Fixture Author", "-c", "user.email=fixture@example.invalid", "commit", "-q", "-m",
                "declare the scenario files")
            _accept(built, setup)
        self.provider = None
        if recorder == "build":
            # The lab's own recorder is at the seam, and the gateway forwards what it records: the setup's
            # `openai` host row is committed pointing at a stand-in provider on loopback (as the runs
            # tests' world writes its hosts), so no call leaves this machine.
            from f15_provider import Provider

            self.provider = Provider()
            setup = repo / "poisson.toml"
            text = setup.read_text(encoding="utf-8")
            assert 'url = "https://api.openai.com/v1"' in text
            setup.write_text(text.replace('url = "https://api.openai.com/v1"', f'url = "{self.provider.url}"', 1), encoding="utf-8")
            git(repo, "add", "--", "poisson.toml")
            git(repo, "-c", "user.name=Fixture Author", "-c", "user.email=fixture@example.invalid", "commit", "-q", "-m",
                "point the model host at the stand-in provider")
            # The setup file as changed is the one the fixture's registration accepted, as the pinned
            # tests' world has it. A file edited after it was accepted is unaccepted, and no plan on it
            # is ready.
            _accept(built, setup)
        self.head = head(repo)
        self.old_commit = self.head
        self.baseline_commit = git(repo, "rev-parse", f"HEAD~{baseline_back}")
        selecting = dict(selecting or {})

        def commits(m: dict) -> None:
            for run in m["prove"]["runs"]:
                run["commit"] = {"sha": self.head, "branch": "main", "dirty": False}
            base = next(r for r in m["prove"]["runs"] if r["name"] == BASELINE)
            base["commit"]["sha"] = self.baseline_commit
            m["prove"]["baseline"]["commit"] = dict(base["commit"])
            one = next(r for r in m["prove"]["runs"] if r["name"] == SELECTING_RUN)
            if "commit" in selecting and selecting["commit"] is None:
                one["commit"] = None
            elif selecting.get("dirty"):
                one["commit"]["dirty"] = True
            if not baseline:
                # No baseline job is filed: the baseline's run stays in the store as a smoke run would.
                base["role"] = "smoke"

        edit_manifest(built, commits)
        edit_rows(built, SELECTING_RUN, lambda rows: lay_outcomes(rows, failing))
        if mutate:
            mutate(built)
        self.fx = Fixture(built)
        names = self.fx.environ_names
        env = {names["alerts"]: "http://127.0.0.1:9/alerts", names["names_key"]: self.fx.markers["names_key"],
               names["key"]: self.fx.markers["key"]}
        work = tmp / "backend"
        work.mkdir()
        options.setdefault("script", docs.upstream_script())
        self.backend = local_server.start_backend(self.fx.folder, work, env, serve=False, **options)
        self.root: Path = self.backend.root
        self.home: Path = self.backend.home
        self.folder: Path = self.backend.folder
        self.tools = self.backend.tools
        self.store: Path = self.tools.store
        self.f15: Path = self.tools.data / "f15"
        self._lay_stand_ins(same_salt, control, trace)
        if not baseline:
            self._drop_baseline()
        for rel, text in (change if change is not None else {"agent/app.py": docs.CHANGED_APP}).items():
            path = self.folder / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        if after_load:
            after_load(self.folder)
        self.recorder = recorder
        self.backend._stand_in()
        self._put_reader()
        self._put_recorder()
        self.backend._serve(first=True)
        self.api = Api(self.backend.address, self.backend.token, TEST_INSTALL)
        self.s = q(SYSTEM)
        self._taps: list[Tap] = []

    # ---- laying the stand-ins

    def _lay_stand_ins(self, same_salt: bool, control: Mapping[str, Any] | None, trace: Mapping[str, Any] | None) -> None:
        # Prove is the action loop's one stand-in, with this folder's fixture; Trace is this folder's own.
        file = self.tools.bin / "poisson-prove"
        file.write_text(f'#!/bin/sh\nPOISSON_PROVE_FIXTURE="{PROVE_FIXTURE}" exec "{sys.executable}" "{SHARED_PROVE}" "$@"\n',
                        encoding="utf-8")
        file.chmod(0o755)
        file = self.tools.bin / "poisson-trace"
        file.write_text(f'#!/bin/sh\nPOISSON_F15_TRACE_STANDIN="{local_server.STANDINS / "trace_cli.py"}" exec "{sys.executable}" '
                        f'"{STANDINS / "trace_cli.py"}" "$@"\n', encoding="utf-8")
        file.chmod(0o755)
        (self.f15 / "documents").mkdir(parents=True)
        for file in DOCUMENTS.rglob("*"):
            if file.is_file():
                target = self.f15 / "documents" / file.relative_to(DOCUMENTS)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(file.read_bytes())
        # Prove's documents are the action loop's one shared set, so `document("prove/…")` reads them
        # from there.
        shared = SHARED_PROVE.parent / "documents"
        for file in shared.rglob("*"):
            if file.is_file():
                target = self.f15 / "documents" / file.relative_to(shared)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(file.read_bytes())
        (self.f15 / "sweeps.jsonl").write_text("", encoding="utf-8")
        self.control(**{**docs.control(), "system_folder": str(self.folder), **dict(control or {})})
        self.trace(**dict(trace or {"document": "trace/different_less.json", "exit": 0}))
        # Every run of the store has a salt. The arms were paired with the baseline, so they
        # share its salt; a selecting run that was not has one of its own.
        for folder in sorted(p for p in self.store.iterdir() if p.is_dir()):
            file = folder / "manifest.json"
            manifest = json.loads(file.read_text(encoding="utf-8"))
            own = folder.name == SELECTING_PROVE_RUN and not same_salt
            manifest["run_salt"] = "salt-of-another-run" if own or folder.name == "prove-run-smoke-1" else docs.BASELINE_SALT
            file.write_text(json.dumps(manifest), encoding="utf-8")

    def _drop_baseline(self) -> None:
        for name in (BASELINE,):
            for path in (self.home / "plans" / f"{name}.json", self.home / "jobs" / name / "job.json"):
                if path.exists():
                    path.unlink()

    def _put_reader(self) -> None:
        """Prove's reader of a run's manifest, `Store(root).manifest(run_id)`, which the loader's
        stand-in does not hold: what it gives has `run_salt` and the run's other stored fields.
        Every call is written down in `self.manifests_read`."""
        import types

        reader = self.backend.reader
        self.manifests_read: list[str] = []
        asked = self.manifests_read

        def manifest(store: Any, run_id: str) -> Any:
            asked.append(run_id)
            file = Path(store._root) / run_id / "manifest.json"
            if not file.is_file():
                raise KeyError(f"unknown run: {run_id!r}")
            held = json.loads(file.read_text(encoding="utf-8"))
            return types.SimpleNamespace(run_id=run_id, target_id="cs-agents", t_unit="tool_calls", run_salt=held["run_salt"],
                                         status="complete", created_at=held.get("created_at"), name=held.get("run_name"),
                                         note=None)

        old = getattr(reader.Store, "manifest", None)
        reader.Store.manifest = manifest

        def undo() -> None:
            if old is None:
                del reader.Store.manifest
            else:
                reader.Store.manifest = old

        self.backend._undo.append(undo)

    def _put_recorder(self) -> None:
        """The recorder's place among the server's engines: `None` unless a test
        gives a stand-in."""
        import importlib

        engines = importlib.import_module(local_server.ENGINES_MODULE)
        old = getattr(engines, "recorder", None)
        if self.recorder == "build":
            # The lab's own recorder where the lab puts it, every call across the seam written down.
            from f15_recorder import Watched

            assert old is not None, "F11's recorder is not at `poisson_labs.server.engines.recorder`: this test holds the build's own"
            self.recorder = Watched(old)
        engines.recorder = self.recorder
        self.backend._undo.append(lambda: setattr(engines, "recorder", old))

    def control(self, **changes: Any) -> dict:
        """Change the stand-in Prove's control file."""
        file = self.f15 / "control.json"
        held = json.loads(file.read_text(encoding="utf-8")) if file.is_file() else {}
        held.update(changes)
        file.write_text(json.dumps(held, indent=2), encoding="utf-8")
        return held

    def trace(self, **answer: Any) -> None:
        """What the stand-in Trace's `fix-check` prints next, and its exit code."""
        (self.f15 / "trace.json").write_text(json.dumps(answer), encoding="utf-8")

    def document(self, rel: str) -> bytes:
        return (self.f15 / "documents" / rel).read_bytes()

    def close(self) -> None:
        for tap in self._taps:
            tap.close()
        self.backend.close()
        if self.provider is not None:
            self.provider.close()

    # ---- the calls

    def plan(self, **body: Any) -> Reply:
        """O20 with `kind: "fix"`. `failing_from` and `max_mde` are given unless a test leaves
        one out with `None`."""
        sent = {"kind": "fix", "failing_from": SELECTING, "max_mde": "0.10", "cap_usd": "5.00"}
        sent.update(body)
        return self.api.post(f"/systems/{self.s}/plans", {k: v for k, v in sent.items() if v is not None})

    def planned(self, **body: Any) -> dict:
        return self.plan(**body).must_be(201).json

    def start(self, plan: str, **kw: Any) -> Reply:
        return self.api.post(f"/plans/{q(plan)}/start", {}, **kw)

    def job(self, name: str) -> dict:
        return self.api.get(f"/jobs/{q(name)}").must_be(200).json

    def wait(self, name: str, seconds: float = 60.0) -> dict:
        return until(lambda: (lambda j: j if j["status"] in TERMINAL else None)(self.job(name)), seconds)

    def run(self, **body: Any) -> tuple[dict, dict]:
        """Plan a fix, start it and wait: the plan and the finished job."""
        plan = self.planned(**body)
        assert plan["ready"] is True, f"the plan is not ready: {plan['not_ready']}"
        started = self.start(plan["name"]).must_be(202).json
        return plan, self.wait(started["name"])

    def fixes(self) -> Reply:
        return self.api.get(f"/systems/{self.s}/fixes")

    def fix(self, name: str) -> Reply:
        return self.api.get(f"/fixes/{q(name)}")

    def comparisons(self) -> list[dict]:
        return self.api.items(f"/systems/{self.s}/comparisons")

    def log(self, job: str) -> list[str]:
        return [item["line"] for item in self.api.items(f"/jobs/{q(job)}/log")]

    # ---- what the stand-ins were asked

    def sweeps(self, dry_run: bool | None = None) -> list[dict]:
        """Each sweep the stand-in Prove was asked for, in order, as it made of it."""
        text = (self.f15 / "sweeps.jsonl").read_text(encoding="utf-8")
        found = [json.loads(line) for line in text.splitlines() if line.strip()]
        return [s for s in found if dry_run is None or s["dry_run"] is dry_run]

    def runs_made(self) -> list[dict]:
        return self.sweeps(dry_run=False)

    def commands(self, tool: str) -> list[dict]:
        """Each command line of a tool, in order, with its working folder."""
        return [r for r in self.tools.records() if r["tool"] == tool]

    def fix_checks(self) -> list[dict]:
        return [r for r in self.commands("poisson-trace") if r["argv"][:1] == ["fix-check"]]

    def proves(self, verb: str) -> list[dict]:
        return [r for r in self.commands("poisson-prove") if verb in r["argv"]]

    def stored(self, prove_run: str) -> list[dict]:
        return self.backend.reader.Store(self.store).read(prove_run, trace="full").to_dict("records")

    # ---- the job's folder

    def job_folder(self, job: str) -> Path:
        return self.home / "jobs" / job

    def tap(self, tmp: Path) -> Tap:
        tap = Tap(self.backend.address, self.home, tmp)
        self._taps.append(tap)
        return tap

    # ---- a git that writes down what it is asked

    def watch_git(self) -> Path:
        """Put a `git` first on PATH that writes down each command line and its working folder,
        then runs the real one. Returns the record's file."""
        log = self.tools.folder / "git.jsonl"
        log.write_text("", encoding="utf-8")
        real = subprocess.run(["which", "git"], capture_output=True, text=True, env={**os.environ, "PATH": _path_without(self.tools.bin)}).stdout.strip()
        assert real, "git is not on PATH"
        file = self.tools.bin / "git"
        file.write_text(f'#!/bin/sh\n"{sys.executable}" "{STANDINS / "git_log.py"}" "{log}" "$@"\nexec "{real}" "$@"\n', encoding="utf-8")
        file.chmod(0o755)
        return log

    def git_commands(self, log: Path, inside: Path | None = None) -> list[dict]:
        """Each git command run since `watch_git`, as `{argv, cwd, verb, where}`: `where` is the
        folder git worked in (its `-C`, else the working folder)."""
        out = []
        for line in log.read_text(encoding="utf-8").splitlines():
            entry = json.loads(line)
            entry["verb"], entry["where"] = git_verb(entry["argv"], entry["cwd"])
            if inside is None or _within(entry["where"], inside):
                out.append(entry)
        return out


def _path_without(folder: Path) -> str:
    return os.pathsep.join(p for p in os.environ.get("PATH", "").split(os.pathsep) if p != str(folder))


def _within(path: str, folder: Path) -> bool:
    a, b = os.path.realpath(path), os.path.realpath(folder)
    return a == b or a.startswith(b + os.sep)


#: git's own options that come before the verb and take a value.
_GIT_TAKES = ("-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path", "--super-prefix", "--config-env")


def git_verb(argv: list[str], cwd: str) -> tuple[str | None, str]:
    """The verb of a git command line, and the folder it worked in."""
    where = cwd
    i = 0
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


def value_of(argv: list[str], option: str) -> list[str]:
    """Every value an option was given on one command line, as `--opt value` or `--opt=value`."""
    out = []
    for i, a in enumerate(argv):
        if a == option and i + 1 < len(argv):
            out.append(argv[i + 1])
        elif a.startswith(option + "="):
            out.append(a.split("=", 1)[1])
    return out


def decimal(text: Any) -> Decimal:
    return Decimal(str(text))


def numbers_outside(value: Any, allowed: Callable[[tuple, Any], bool], path: tuple = ()) -> list[tuple[tuple, Any]]:
    """Every number in a JSON tree read with `loads_exact`, with its path, that `allowed` does
    not let through. Strings that are written as numbers are not numbers."""
    from poisson_contract_tests.wire import Num

    found: list[tuple[tuple, Any]] = []
    if isinstance(value, dict):
        for k, v in value.items():
            found += numbers_outside(v, allowed, path + (k,))
    elif isinstance(value, list):
        for i, v in enumerate(value):
            found += numbers_outside(v, allowed, path + (i,))
    elif isinstance(value, Num) and value not in ("true", "false", "null") and not allowed(path, value):
        found.append((path, value))
    return found


# ---------------------------------------------------------------- the lab's clients, as child processes

F4 = REPO / "tests" / "f4_chat"


def child_env(world: World, tap: Tap, extra: Mapping[str, str] | None = None) -> dict[str, str]:
    """What a client of the local server sees: the lab's package where this process found it,
    the stand-in tools, and a lab home whose address is the tap's."""
    env = world.backend.environment()
    env["POISSON_LAB_HOME"] = str(tap.home)
    env.update(extra or {})
    return env


class Called:
    """One MCP tool call's result."""

    def __init__(self, result: Any) -> None:
        texts = [block.text for block in result.content if block.type == "text"]
        self.text = texts[0] if texts else ""
        self.structured = result.structured_content
        self.is_error = bool(result.is_error)
        self.blocks = len(result.content)

    @property
    def doc(self) -> Any:
        return json.loads(self.text)


def mcp(world: World, tap: Tap, talk: Callable[[Any], Any]) -> Any:
    """Start `poisson mcp` in the developer's folder as a coding agent does, over stdio, and
    hand `talk` an MCP client that is already connected."""
    import anyio
    from mcp import Client, StdioServerParameters

    server = StdioServerParameters(command=sys.executable, args=["-m", "poisson_labs", "mcp", "--dir", str(world.folder)],
                                   env=child_env(world, tap), cwd=str(world.folder))

    async def session() -> Any:
        async with Client(server, read_timeout_seconds=120) as client:
            return await talk(client)

    return anyio.run(session)


def mcp_calls(world: World, tap: Tap, *calls: tuple[str, Mapping[str, Any]]) -> list[Called]:
    async def talk(client: Any) -> list[Called]:
        return [Called(await client.call_tool(name, dict(given))) for name, given in calls]

    return mcp(world, tap, talk)


class Said:
    def __init__(self, code: int, out: str, err: str) -> None:
        self.code, self.out, self.err = code, out, err

    @property
    def lines(self) -> list[str]:
        return [line.rstrip() for line in self.out.splitlines()]

    @property
    def flat(self) -> str:
        """What was printed as one text, every run of spaces and line breaks one space, so a
        sentence can be looked for however the chat wrapped it."""
        import re

        return re.sub(r"\s+", " ", self.out).strip()


def chat(world: World, tap: Tap, tmp: Path, *lines: str, route: Iterable[Mapping[str, Any]] | None = None) -> Said:
    """The chat in script mode: `poisson` in the developer's folder with these lines on a pipe.
    With `route`, a model is in use: the chat tests' own stand-in model (`tests/f4_chat/f4_model.py`),
    answering ROUTE from that script; without, there is no model."""
    import site

    harness = tmp / "chat-harness"
    harness.mkdir(parents=True, exist_ok=True)
    state = tmp / "chat-state" / "poisson-labs"
    state.mkdir(parents=True, exist_ok=True)
    (state / "first-run").write_text(json.dumps({"schema": "poisson.chat.first_run/1", "at": "2026-11-20T10:00:00Z",
                                                 "version": "0.1.0a1"}) + "\n", encoding="utf-8")
    env = child_env(world, tap)
    sites = list(site.getsitepackages()) + ([site.getusersitepackages()] if site.ENABLE_USER_SITE else [])
    env.update({"PYTHONPATH": str(F4 / "f4_site") + os.pathsep + env["PYTHONPATH"], "F4_HARNESS": "1",
                "F4_SITES": os.pathsep.join(sites), "F4_MODEL": str(F4 / "f4_model.py"),
                "F4_MODEL_LOG": str(harness / "model.jsonl"), "XDG_STATE_HOME": str(tmp / "chat-state"), "TERM": "dumb",
                "PYTHONUTF8": "1", "HOME": str(tmp / "chat-home")})
    (tmp / "chat-home").mkdir(exist_ok=True)
    if route is not None:
        script = harness / "model-script.json"
        script.write_text(json.dumps({"name": "stand-in-4b", "where": "on this machine", "route": list(route), "word": []}),
                          encoding="utf-8")
        env["F4_MODEL_SCRIPT"] = str(script)
    done = subprocess.run([sys.executable, "-m", "poisson_labs"], cwd=str(world.folder), env=env,
                          input="".join(line + "\n" for line in lines).encode("utf-8"), capture_output=True, timeout=180)
    return Said(done.returncode, done.stdout.decode("utf-8", "replace"), done.stderr.decode("utf-8", "replace"))
