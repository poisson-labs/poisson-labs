"""The local server's loader for the shared contract tests (`contract-tests/LOADER.md`).

    python -m pytest --pyargs poisson_contract_tests.tests --contract-loader=tests.contract.local_server:loader

`kind` is `local`, so groups O and L run. The server is `poisson_labs.server`, served in the
test's own process over a home folder, a port and a clock (`serve(home=, port=, clock=)`).
Everything the server reads of a tool is a stand-in kept beside this file (`standins/`): no
Prove, no Trace, no model, no key, $0. `git` and poisson-graph's run-layer writer are real.

`start_backend` is the same loader with its switches open, for the server's own tests
(`tests/f0_server/`).

What this loader holds beyond the contract tests' own terms is listed in
`tests/f0_server/README.md`.
"""

from __future__ import annotations

import hashlib
import importlib
import json
import os
import secrets
import shutil
import socket
import stat
import sys
import threading
import time
import tomllib
import types
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

HERE = Path(__file__).resolve().parent
STANDINS = HERE / "standins"
SITE = STANDINS / "site"
TRACE_LAYOUT = HERE / "trace_layout"
for _p in (str(HERE), str(STANDINS)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import family_runs  # noqa: E402
import lab_hosts  # noqa: E402
import family_versions  # noqa: E402
import measured  # noqa: E402
import provider as provider_standin  # noqa: E402
import translate  # noqa: E402
from change_library import ChangeLibrary  # noqa: E402
from engines import Drift, ResultFileReader  # noqa: E402

#: The loader's parts for the open calls contract 1.2 adds, O47 to O67 (each module says what it offers).
FAMILIES = (family_runs, family_versions)

SERVER_MODULE = "poisson_labs.server"
ENGINES_MODULE = "poisson_labs.server.engines"
MODEL_MODULE = "poisson_labs.model"
POINTER_SCHEMA = "poisson.lab.system_pointer/1"
JOB_FILE_SCHEMA = "poisson.lab.job/1"
PLAN_FILE_SCHEMA = "poisson.lab.plan/1"
ALPHABET = "0123456789abcdefghjkmnpqrstvwxyz"
#: The name's kind word for each plan kind (as in `cs-agents-base-7`).
KIND_WORD = {"smoke": "smoke", "baseline": "base", "compare": "compare", "propose": "propose", "import": "import"}
UTC_FORMAT = "%Y-%m-%dT%H:%M:%SZ"


# ---------------------------------------------------------------- ids

def _base32(number: int) -> str:
    digits = ""
    for _ in range(26):
        digits = ALPHABET[number % 32] + digits
        number //= 32
    return digits


def derived_id(install: str, kind: str, own: str) -> str:
    """An id read from a tool's files: the first 128 bits of SHA-256 over the
    install's id, the kind and the tool's own id, the three joined by line breaks."""
    digest = hashlib.sha256("\n".join((install, kind, own)).encode("utf-8")).digest()
    return f"{kind}_{_base32(int.from_bytes(digest[:16], 'big'))}"


def made_id(kind: str, at: datetime, seed: str) -> str:
    """An id for a record the loader files as if the backend had made it: time-ordered, and
    the same on every run of a test."""
    millis = int(at.timestamp() * 1000)
    tail = int.from_bytes(hashlib.sha256(seed.encode()).digest()[:10], "big")
    return f"{kind}_{_base32((millis << 80) | tail)}"


def own_id_of_comparison(before_prove_run: str, after_prove_run: str) -> str:
    return f"{before_prove_run}..{after_prove_run}"


def own_id_of_row(prove_run: str, config_hash: str, replicate_index: int) -> str:
    return f"{prove_run}/{config_hash}/{replicate_index}"


# ---------------------------------------------------------------- watching the process

class Watch:
    """One audit hook for the process. While a backend is running it records, for that
    backend, every file opened and every host a connection or a name lookup was tried for.

    The tests' own HTTP calls are made on the test's thread, so only what happens on another
    thread, or inside a call of the loader's that runs the server's own code (`serve`), is
    recorded as the server's."""

    def __init__(self) -> None:
        self.active: "Backend | None" = None
        self.installed = False
        self.test_thread: int | None = None
        self.in_server = False

    def install(self) -> None:
        if not self.installed:
            sys.addaudithook(self._hook)
            self.installed = True

    def _hook(self, event: str, args: tuple) -> None:
        b = self.active
        if b is None or event not in ("open", "socket.connect", "socket.getaddrinfo"):
            return
        if threading.get_ident() == self.test_thread and not self.in_server:
            return
        try:
            if event == "open":
                if isinstance(args[0], (str, bytes, os.PathLike)):
                    b._opened.append(os.fsdecode(args[0]))
            elif event == "socket.connect":
                address = args[1]
                b._hosts.append(str(address[0]) if isinstance(address, tuple) else str(address))
            else:
                b._hosts.append(str(args[0]))
        except Exception:  # an audit hook must never break what it watches
            pass


WATCH = Watch()


def _arm_models(value: Any) -> set[str]:
    """Every model a plan body anywhere in the fixture's manifest names as a `model` arm."""
    found: set[str] = set()
    if isinstance(value, Mapping):
        arm = value.get("arm")
        if isinstance(arm, Mapping) and arm.get("kind") == "model" and isinstance(arm.get("model"), str):
            found.add(arm["model"])
        for held in value.values():
            found |= _arm_models(held)
    elif isinstance(value, (list, tuple)):
        for held in value:
            found |= _arm_models(held)
    return found


# ---------------------------------------------------------------- the wording stand-in

class WordingModel:
    """A stand-in for the lab's wording model. `script` is what it says: `faithful` copies the
    tool's sentence, a mapping with `appends` adds that to it, a list of sentences is said as
    given."""

    name = "standin-wording-model"
    where = "on this machine"

    def __init__(self, script: Any):
        self.script = script
        self.requests: list[Any] = []

    def _tools_sentence(self, request: Any) -> str:
        found: list[str] = []

        def look(value: Any) -> None:
            if isinstance(value, Mapping):
                for k, v in value.items():
                    if k == "sentence" and isinstance(v, str):
                        found.append(v)
                    look(v)
            elif isinstance(value, (list, tuple)):
                for v in value:
                    look(v)

        look(getattr(request, "fields", None))
        lines = list(getattr(request, "lines", ()) or ())
        return found[0] if found else (lines[0] if lines else "")

    def word(self, request: Any, *, cancel: Any = None) -> Any:
        self.requests.append(request)
        if isinstance(self.script, (list, tuple)):
            sentences = tuple(self.script)
        elif isinstance(self.script, Mapping):
            sentences = (self._tools_sentence(request) + self.script["appends"],)
        else:
            sentences = (self._tools_sentence(request),)
        return types.SimpleNamespace(sentences=sentences, usage=None)

    def route(self, request: Any, *, cancel: Any = None) -> Any:
        raise AssertionError("the local server routes nothing: O41 words, and that is all")


# ---------------------------------------------------------------- the backend

class Tools:
    """The stand-in tools' own folder, outside the backend's root: the commands, the store,
    what they print and the record of how they were run."""

    def __init__(self, folder: Path):
        self.folder = folder
        self.bin = folder / "bin"
        self.data = folder / "data"
        self.store = folder / "store"
        self.log = folder / "commands.jsonl"

    def make(self) -> None:
        for d in (self.bin, self.data, self.store):
            d.mkdir(parents=True, exist_ok=True)
        self.log.write_text("", encoding="utf-8")
        for name, script in (("poisson-prove", "prove_cli.py"), ("poisson-trace", "trace_cli.py")):
            self.command(name, script)
        (self.data / "trace_layout").write_text("fixture\n", encoding="utf-8")

    def command(self, name: str, script: str) -> None:
        file = self.bin / name
        file.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{STANDINS / script}" "$@"\n', encoding="utf-8")
        file.chmod(0o755)

    def remove(self, name: str) -> None:
        """Take a tool's command away, as if it were not installed."""
        (self.bin / name).unlink()

    def commands(self, tool: str | None = None) -> list[list[str]]:
        out = []
        for line in self.log.read_text(encoding="utf-8").splitlines():
            entry = json.loads(line)
            if tool is None or entry["tool"] == tool:
                out.append([entry["tool"], *entry["argv"]])
        return out

    def records(self) -> list[dict]:
        return [json.loads(line) for line in self.log.read_text(encoding="utf-8").splitlines()]

    def trace_layout(self, layout: str) -> None:
        (self.data / "trace_layout").write_text(layout + "\n", encoding="utf-8")


def _written() -> dict[str, list[str]]:
    """The kinds of file the local server writes, each with glob patterns relative to the backend's root
    (LOADER.md, `written`; LT11): the ten kinds of contract 1.2."""
    written = {
        "token": ["home/service.token", "home/service.address"],
        "install": ["home/install"],
        "plans": ["home/plans/*"],
        "jobs": ["home/jobs/*/*"],
        "registration": ["*/.poisson/lab/registration.json", "*/.poisson/lab/skipped.json", "*/.poisson/lab/consent.jsonl",
                         "*/.poisson/lab/.gitignore", "home/systems/*.json",
                         # Setup: the accepted text and each decision key's basis.
                         "*/.poisson/lab/accepted.toml", "*/.poisson/lab/basis.json",
                         # What a person agreed about a system's `[[hosts]]` rows: part of its
                         # registration, kept in the home beside its pointer, one file a folder.
                         "home/hosts/*.json",
                         # That a person accepted a system's setup file: kept in the home too,
                         # one file a folder, so that no checkout can bring its own.
                         "home/accepted/*.json"],
        "run_layer": ["*/.poisson/upstream/*"],
        # Contract 1.2: four more kinds, ten in all (LT11). `imports` is what O42's job keeps of a
        # result file; `pins`, `production` and `tags` are the families' (`FAMILIES`).
        "imports": ["home/imports/*/*", "home/imports/*/*/*"],
    }
    for family in FAMILIES:
        for kind, patterns in family.WRITTEN.items():
            held = written.setdefault(kind, [])
            held.extend(p for p in patterns if p not in held)
    return written


class Backend:
    """The `backend` object of LOADER.md, for the lab's local server."""

    limits = {"tenants": 1, "tokens": 1, "checkout": True}
    tokens: Mapping[str, str] = {}
    written = _written()

    def __init__(self, fixture: Path, work: Path, environ: Mapping[str, str], *, drift: Any = "scene",
                 wording: Any = "scene", engines: Mapping[str, Any] | None = None, script: Mapping | None = None,
                 sweep: str | None = None, file_records: bool = True, register: bool = True, serve: bool = True,
                 families: bool = False, measured: bool = True, measured_at: datetime | None = None):
        self.fixture = Path(fixture)
        self.root = Path(work)
        self.manifest = json.loads((self.fixture / "fixture.json").read_text(encoding="utf-8"))
        self.scene = self.manifest.get("scene", "base")
        self.flags = self.manifest["scenes"][self.scene].get("flags", {})
        self.install = self.manifest["install"]
        self.system = self.manifest["system"]["name"]
        self.home = self.root / "home"
        self.folder = self.root / "repo"
        self.tools = Tools(self.root.parent / (self.root.name + "-tools"))
        self.planted: list[str] = []
        self._environ = dict(environ)
        self._options = {"drift": drift, "wording": wording, "engines": dict(engines or {}), "script": script,
                         "sweep": sweep, "file_records": file_records, "register": register, "families": families,
                         "measured": measured, "measured_at": measured_at}
        self._opened: list[str] = []
        self._hosts: list[str] = []
        self._undo: list[Callable[[], None]] = []
        self._running: Any = None
        self._closed = False
        self._now = datetime.strptime(self.manifest["clock"]["now"], UTC_FORMAT).replace(tzinfo=timezone.utc)
        self._began = time.monotonic()
        self._advanced = 0.0
        self.drift: Drift | None = None
        self.wording: WordingModel | None = None
        self.library: ChangeLibrary | None = None
        self.provider: provider_standin.Provider | None = None
        try:
            self._load()
            if serve:
                self._stand_in()
                self._serve(first=True)
        except BaseException:
            self.close()
            raise

    # ---- the clock (LOADER.md 1)

    def clock(self) -> datetime:
        return self._now + timedelta(seconds=time.monotonic() - self._began + self._advanced)

    def advance(self, seconds: int) -> None:
        self._advanced += seconds

    # ---- loading the fixture (LOADER.md 2 to 6)

    def _load(self) -> None:
        shutil.copytree(self.fixture, self.root, symlinks=True, dirs_exist_ok=True)
        self.home.mkdir(mode=0o700)
        (self.home / "install").write_text(self.install + "\n", encoding="utf-8")
        token = self.home / "service.token"
        token.write_text(secrets.token_hex(32), encoding="utf-8")
        token.chmod(0o600)
        if self._options["register"]:
            (self.home / "systems").mkdir()
            self._write(self.home / "systems" / f"{self.system}.json", {"schema": POINTER_SCHEMA, "folder": str(self.folder)})
        # The fixture's file is one a person accepted, and with it where its `[[hosts]]` rows
        # send their keys: every address here is a stand-in on this machine, never a provider's
        # own, so each row is one a person is asked about. A test of the question takes the
        # agreement away again (`lab_hosts.forget`).
        lab_hosts.agree(self.home, self.folder)
        self.tools.make()
        data, m = self.tools.data, self.manifest
        hashes = translate.config_hashes(self.fixture)
        self._write(data / "config_hashes.json", hashes)
        # The stand-in Prove's scenario ids are the setup file's `[[scenarios]]` tables', in the file's order (1.1.7).
        # A file that is no TOML (contract 1.2's `setup_invalid` scene) names none here: the manifest's stand.
        try:
            tables = tomllib.loads((self.folder / "poisson.toml").read_text(encoding="utf-8")).get("scenarios", [])
        except tomllib.TOMLDecodeError:
            tables = [{"id": one} for one in m["system"]["scenarios"]]
        self._write(data / "scenarios.json", [t["id"] for t in tables if isinstance(t, dict) and isinstance(t.get("id"), str)])
        # Contract 1.2's `one_scenario` scene (OT99): a Prove with no scenario filter, as real Prove is today.
        if self.flags.get("scenario_filter", True) is False:
            (data / "no_scenario_filter").write_text("the scene's flag: scenario_filter is false\n", encoding="utf-8")
        script = dict(self._options["script"] or json.loads((self.fixture / m["script"]["upstream"]).read_text(encoding="utf-8")))
        script.setdefault("replicates", 3)
        self._write(data / "script.json", script)
        shutil.copyfile(self.fixture / m["prove"]["documents"]["sweep"], data / "sweep.json")
        if self._options["sweep"] is not None:
            (data / "sweep.json").write_text(self._options["sweep"], encoding="utf-8")
        first = m["prove"]["comparisons"][0]
        shutil.copyfile(self.fixture / first["diff"], data / "diff_default.json")
        shutil.copyfile(self.fixture / first["check"], data / "check_default.json")
        shutil.copytree(TRACE_LAYOUT, data / "trace_steps")
        tool_id = {r["name"]: r["tool_id"] for r in m["prove"]["runs"]}
        (data / "trace" / "where").mkdir(parents=True)
        (data / "trace" / "compare").mkdir(parents=True)
        shutil.copyfile(self.fixture / m["prove"]["documents"]["runs"], self.tools.store / "runs.head.json")
        for run in m["prove"]["runs"]:
            folder = self.tools.store / run["tool_id"]
            folder.mkdir()
            self._write(folder / "manifest.json", {"run_id": run["tool_id"], "run_name": run["name"], "created_at": run["created_at"]})
            rows = translate.store_rows(self.fixture, run, hashes)
            (folder / "rows.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
            if run["where"]:
                shutil.copyfile(self.fixture / run["where"], data / "trace" / "where" / f"{run['tool_id']}.json")
        for c in m["prove"]["comparisons"]:
            rel = m["trace"]["compare"].get(c["name"])
            if rel:
                shutil.copyfile(self.fixture / rel, data / "trace" / "compare" / f"{tool_id[c['before']]}__{tool_id[c['after']]}.json")
        if self._options["file_records"] and self._options["register"]:
            self._file_records(tool_id)
            # The world's provider is scripted, so no conversation here is real: one finished
            # conversation of each scenario is laid on record, and live plans are priced from them.
            # The same for each model a plan of the fixture names as its arm: that side runs on it.
            if self._options["measured"]:
                for model in (None, *sorted(_arm_models(self.manifest))):
                    measured.lay(home=self.home, store=self.tools.store, folder=self.folder, job=f"{self.system}-smoke-1",
                                 at=self._options["measured_at"] or self._now, hashes=hashes, agent_model=model)
            if self._options["families"]:
                for family in FAMILIES:
                    family.file(self)
        if self.flags.get("key", True):
            marker = m["markers"]["key"]
            (data / "keychain").write_text(marker + "\n", encoding="utf-8")
            planted = self.home / "planted-key-file"
            planted.write_text(marker + "\n", encoding="utf-8")
            planted.chmod(0o600)
            self.planted.append("home/planted-key-file")
        keychain = self.tools.bin / "security"                # the keychain stand-in (macOS's own command)
        keychain.write_text(f'#!/bin/sh\necho "security $*" >> "{self.tools.folder}/keychain.log"\n'
                            f'[ -f "{data}/keychain" ] && cat "{data}/keychain" && exit 0\nexit 44\n', encoding="utf-8")
        keychain.chmod(0o755)

    @staticmethod
    def _write(path: Path, value: Any) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")

    def _file_records(self, tool_id: Mapping[str, str]) -> None:
        """The fixture's runs and its 12 comparisons, filed as finished jobs with their plans:
        a smoke job, a baseline job and 12 compare jobs. Each started
        nothing here, so `started` is `null` on the job, its runs and its comparison; but for the
        comparison the `pull_request` scene says the GitHub action started, for a pull request."""
        m = self.manifest
        checked = self.flags.get("started_by_pull_request") or {}
        runs = {r["name"]: r for r in m["prove"]["runs"]}
        by = {"id": "local", "name": None}
        filed: list[tuple[str, str, dict, dict | None]] = [
            ("smoke", f"{self.system}-smoke-1", runs[f"{self.system}-smoke-1"], None),
            ("baseline", m["prove"]["baseline"]["name"], runs[m["prove"]["baseline"]["name"]], None),
        ] + [("compare", c["name"], runs[c["after"]], c) for c in m["prove"]["comparisons"]]
        for kind, name, run, comparison in filed:
            at = comparison["created_at"] if comparison else run["created_at"]
            when = datetime.strptime(at, UTC_FORMAT).replace(tzinfo=timezone.utc)
            record = {"tenant": "local", "install": self.install, "by": by, "created_at": at}
            arm = comparison["arm"] if comparison else None
            started = None if name != checked.get("comparison") else {
                "by": {"id": "action", "name": None}, "client": "action", "trigger": "ci", "pr": checked["pr"], "plan": name, "at": at}
            result = None
            if comparison:
                result = {"kind": "comparison",
                          "id": derived_id(self.install, "cmp", own_id_of_comparison(tool_id[comparison["before"]], tool_id[comparison["after"]])),
                          "name": name, "verdict": comparison["verdict"] if comparison["read"] else None,
                          "sentence": comparison["sentence"] if comparison["read"] else None}
            elif kind == "baseline":
                result = {"kind": "baseline", "id": derived_id(self.install, "run", run["tool_id"]), "name": run["name"]}
            else:
                result = {"kind": "run", "id": derived_id(self.install, "run", run["tool_id"]), "name": run["name"]}
            plan = {
                "schema": "poisson.api.plan/1", "id": made_id("pln", when, "plan/" + name), "name": name, **record,
                "system": self.system, "kind": kind, "arm": arm, "from_node": None,
                "scenarios": m["system"]["scenarios"][:4] if kind != "smoke" else None, "where": "this_machine",
                "does": None, "calls": None, "episodes": run["episodes"], "estimate_usd": None, "estimate_source": None,
                "cap_usd": "5.00", "covers": None, "leaves_out": None, "sweep": None, "keys": None, "ready": True,
                "not_ready": None, "approve_with": {"command": f"poisson approve {name}", "url": None},
                "expires_at": (when + timedelta(hours=24)).strftime(UTC_FORMAT), "made_by": None, "replaced_by": None,
                "job": name, "ran": None,
                # New in contract 1.2, as a plan the server made carries them.
                "made_by_name": None, "setup_behind": None, "same_conversations": None,
            }
            self._write(self.home / "plans" / f"{name}.json",
                        {"schema": PLAN_FILE_SCHEMA, "plan": plan, "idempotency_key": None, "body_sha256": None})
            job = {
                "schema": "poisson.api.job/1", "id": made_id("job", when, "job/" + name), "name": name, **record,
                "system": self.system, "kind": kind, "status": "done", "started": started, "started_at": at, "ended_at": at,
                "progress": {"episodes_done": run["episodes"], "episodes_total": run["episodes"], "spent_usd": None,
                             "cap_usd": "5.00", "failed_not_agent": 0, "eta_s": None},
                "result": result, "stop_reason": None, "queued_behind": None, "where": "this_machine",
            }
            folder = self.home / "jobs" / name
            self._write(folder / "job.json", {
                "schema": JOB_FILE_SCHEMA, "job": job, "plan": name,
                "runs": [{"name": run["name"], "role": run["role"], "prove_run": run["tool_id"], "commit": run["commit"]}],
                "comparison": None if comparison is None else {
                    "name": name, "before": comparison["before"], "after": comparison["after"],
                    "label": comparison["label"], "files": comparison["files"], "arm": comparison["arm"]},
            })
            (folder / "log.jsonl").write_text(json.dumps({"n": 1, "at": at, "line": "Filed from the fixture."}) + "\n", encoding="utf-8")
            if comparison:
                shutil.copyfile(self.fixture / comparison["diff"], folder / "diff.json")
                shutil.copyfile(self.fixture / comparison["check"], folder / "check.json")
            elif kind == "baseline":
                shutil.copyfile(self.fixture / m["prove"]["baseline"]["document"], folder / "sweep.json")

    # ---- the stand-ins (LOADER.md 3, 6, 7)

    def _setenv(self, name: str, value: str | None) -> None:
        old = os.environ.get(name)
        if value is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = value
        self._undo.append(lambda: os.environ.pop(name, None) if old is None else os.environ.__setitem__(name, old))

    def environment(self) -> dict[str, str]:
        """The variables a child process needs to see what the server sees: the stand-in
        commands first on `PATH`, the stand-in reader first on the import path, the lab's own
        package where this process found it, the store, the home folder and the fixture's
        variables. A child the tests start (`poisson up`) is given exactly this."""
        env = {k: v for k, v in os.environ.items() if k != self.manifest["environ"]["key"]}
        env.update(self._environ)
        lab = importlib.import_module("poisson_labs")
        found = str(Path(lab.__file__).resolve().parents[1])
        path = [str(SITE), found] + [p for p in env.get("PYTHONPATH", "").split(os.pathsep) if p and p != str(SITE)]
        env["PYTHONPATH"] = os.pathsep.join(dict.fromkeys(path))
        if str(self.tools.bin) not in env.get("PATH", "").split(os.pathsep):
            env["PATH"] = str(self.tools.bin) + os.pathsep + env.get("PATH", "")
        env.update({"POISSON_PROVE_STORE": str(self.tools.store), "POISSON_STANDIN_HOME": str(self.tools.folder),
                    "POISSON_STANDIN_BESIDE": str(self.tools.bin),
                    "POISSON_LAB_HOME": str(self.home), "PYTHONDONTWRITEBYTECODE": "1"})
        return env

    def _stand_in(self) -> None:
        names = self.manifest["environ"]
        self._setenv(names["key"], None)
        for name, value in self._environ.items():
            self._setenv(name, value)
        self._setenv("PATH", str(self.tools.bin) + os.pathsep + os.environ.get("PATH", ""))
        # The lab looks for Prove and Trace beside itself first: there too it finds the stand-ins.
        own = importlib.import_module("poisson_labs._tools")
        installed = own.script_folder
        own.script_folder = lambda: str(self.tools.bin)
        self._undo.append(lambda: setattr(own, "script_folder", installed))
        self._setenv("POISSON_PROVE_STORE", str(self.tools.store))
        self._setenv("POISSON_STANDIN_HOME", str(self.tools.folder))
        self._setenv("POISSON_LAB_HOME", str(self.home))
        # Prove's reader: the stand-in package comes first on the path, and replaces a loaded Prove.
        held = {k: v for k, v in sys.modules.items() if k == "poisson_prove" or k.startswith("poisson_prove.")}
        for k in held:
            del sys.modules[k]
        sys.path.insert(0, str(SITE))

        def put_back() -> None:
            for k in [k for k in sys.modules if k == "poisson_prove" or k.startswith("poisson_prove.")]:
                del sys.modules[k]
            sys.modules.update(held)
            if str(SITE) in sys.path:
                sys.path.remove(str(SITE))

        self._undo.append(put_back)
        self.reader = importlib.import_module("poisson_prove.store")
        self.reader.CALLS.clear()
        self.library = ChangeLibrary(self.fixture, self.folder, self.tools.log)
        self.library.install()
        self._undo.append(self.library.remove)
        # The engines that are other modules': the drift check in the scene that needs it.
        importlib.import_module(SERVER_MODULE)
        engines = importlib.import_module(ENGINES_MODULE)
        wanted = dict(self._options["engines"])
        drift = self._options["drift"]
        if drift == "scene":
            drift = Drift() if "pending" in self.flags else None
        if drift is not None:
            self.drift = drift
            wanted.setdefault("pending", drift.pending)
        for name in ("propose", "pending", "read_result"):
            old = getattr(engines, name)
            setattr(engines, name, wanted.get(name))
            self._undo.append(lambda name=name, old=old: setattr(engines, name, old))
        # The wording model: only in the two wording scenes.
        wording = self._options["wording"]
        if wording == "scene":
            word = self.flags.get("wording")
            script = json.loads((self.fixture / self.manifest["script"]["wording"]).read_text(encoding="utf-8"))
            # A list is said as given (contract 1.2's `wording_plain` scenes, OT70).
            wording = None if word is None else (script[word] if isinstance(script[word], (Mapping, list)) else "faithful")
        self.wording = None if wording is None else (wording if isinstance(wording, WordingModel) else WordingModel(wording))
        api = self.flags.get("wording_model")
        if self.wording is not None and isinstance(api, Mapping):
            # An API wording model, as the scene names it: its choice is the API's, and it
            # still says only what the script gives, calling nothing and spending nothing.
            try:
                made = importlib.import_module(MODEL_MODULE).Choice(kind="api", provider=api["provider"], model=api["model"], url=None, key_env=None)
            except (ImportError, AttributeError, TypeError):
                made = types.SimpleNamespace(kind="api", provider=api["provider"], model=api["model"], url=None, key_env=None)
            self.wording.choice = made
            self.wording.name = api["model"]
        self._put_model()
        self._put_provider()
        if self._options["families"]:
            for family in FAMILIES:
                self._undo.extend(family.stand_in(self))

    def _put_model(self) -> None:
        """`poisson_labs.model.choose` answers the stand-in wording model, or none."""
        package = importlib.import_module("poisson_labs")
        try:
            model = importlib.import_module(MODEL_MODULE)
            made = False
        except ImportError:
            model = types.ModuleType(MODEL_MODULE)
            sys.modules[MODEL_MODULE] = model
            setattr(package, "model", model)
            made = True
        old = getattr(model, "choose", None)
        model.choose = lambda **_: self.wording

        def undo() -> None:
            if made:
                sys.modules.pop(MODEL_MODULE, None)
                if getattr(package, "model", None) is model:
                    delattr(package, "model")
            else:
                model.choose = old

        self._undo.append(undo)

    def _put_provider(self) -> None:
        """A stand-in model provider behind the job's gateway (poisson-contract-tests 1.2.2). The
        stand-in Prove sends a
        conversation of a scenario the script marks `through_gateway` through the job's gateway, in a
        sweep whose every scenario is so marked; the
        gateway forwards it to the address the setup's `[[hosts]]` row names, which this loader carries
        to the stand-in (`standins/provider.py`), answered at the script's `cost_usd`. The gateway's
        tally then holds the plan's cap (OT31, OT110). A build with no gateway gets nothing here."""
        try:
            gateway = importlib.import_module(provider_standin.GATEWAY_MODULE)
            prices = importlib.import_module(provider_standin.PRICES_MODULE)
        except ImportError:
            return
        try:
            setup = tomllib.loads((self.folder / "poisson.toml").read_text(encoding="utf-8"))
        except (OSError, tomllib.TOMLDecodeError):
            return
        hosts = {row["name"]: row["url"] for row in setup.get("hosts", [])
                 if isinstance(row, dict) and isinstance(row.get("name"), str) and isinstance(row.get("url"), str)}
        script = json.loads((self.tools.data / "script.json").read_text(encoding="utf-8"))
        self.provider = provider_standin.Provider(script, lambda model: prices.price_row(model, provider="openai"))
        self._undo.append(self.provider.close)
        self._undo.append(provider_standin.redirect(gateway, hosts, self.provider, self._hosts.append))

    # ---- serving (LOADER.md 8)

    def _serve(self, first: bool = False) -> None:
        server = importlib.import_module(SERVER_MODULE)
        if first:
            with socket.socket() as s:
                s.bind(("127.0.0.1", 0))
                self.port = s.getsockname()[1]
            WATCH.install()
        WATCH.test_thread = threading.get_ident()
        WATCH.active = self
        WATCH.in_server = True
        try:
            deadline = time.monotonic() + 5
            while True:
                try:
                    self._running = server.serve(home=self.home, port=self.port, clock=self.clock)
                    break
                except OSError:
                    if time.monotonic() > deadline:
                        raise
                    time.sleep(0.05)
        finally:
            WATCH.in_server = False
        self.address = self._running.address
        self.origin = self.address.removesuffix("/api/v1")
        self.token = (self.home / "service.token").read_text(encoding="utf-8").strip()

    def restart(self) -> None:
        WATCH.in_server = True
        try:
            self._running.close()
        finally:
            WATCH.in_server = False
        self._running = None
        self._serve()

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        aside = self._aside
        if aside.is_dir() and not self.home.exists():
            aside.rename(self.home)
        try:
            if self._running is not None:
                WATCH.in_server = True
                self._running.close()
        finally:
            WATCH.in_server = False
            if WATCH.active is self:
                WATCH.active = None
            for undo in reversed(self._undo):
                undo()

    # ---- beyond the five

    @property
    def _aside(self) -> Path:
        return self.root / "home-taken-away"

    def unhealthy(self) -> None:
        """The part this server cannot do without is its home folder, which holds its records and its
        token: it is taken away, as an unmounted disk takes it, and put back by `close`."""
        self.home.rename(self._aside)

    def fail_after(self, conversations: int | None) -> None:
        """Every sweep from now on breaks off, by a failure of Prove's own, once it has kept this many
        conversations; `None` ends that."""
        file = self.tools.data / "fails_after"
        if conversations is None:
            file.unlink(missing_ok=True)
        else:
            file.write_text(f"{conversations}\n", encoding="utf-8")

    def session(self, role: str) -> tuple[str, str]:
        """The dashboard's session, as a person opens it: a one-time code's link, followed once. This
        server has one person and no roles, so it is the same session whatever `role` says, and the
        member is the one `GET /whoami` names."""
        if role not in ("admin", "member", "viewer"):
            raise ValueError(f"no role {role!r}")
        asked = {"Authorization": f"Bearer {self.token}", "X-Poisson-Client": "cli", "X-Poisson-Install": self.install,
                 "X-Poisson-Contract": "1.1",
                 "Idempotency-Key": secrets.token_hex(16), "Content-Type": "application/json"}
        with self._ask("POST", self.address + "/session/code", asked) as reply:
            url = json.loads(reply.read())["url"]
        with self._ask("GET", url, {}) as reply:
            cookie = (reply.headers["Set-Cookie"] or "").split(";")[0]
        with self._ask("GET", self.address + "/whoami", asked) as reply:
            return cookie, json.loads(reply.read())["by"]["id"]

    @staticmethod
    def _ask(method: str, url: str, headers: Mapping[str, str]) -> Any:
        """One request, a redirect answered as it came."""
        class Stay(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *args: Any, **kw: Any) -> None:
                return None

        request = urllib.request.Request(url, method=method, headers=dict(headers), data=b"{}" if method == "POST" else None)
        try:
            return urllib.request.build_opener(urllib.request.ProxyHandler({}), Stay).open(request, timeout=10)
        except urllib.error.HTTPError as answer:
            if answer.code in (302, 303):
                return answer
            raise

    def wording_calls(self) -> list[Any]:
        """Every call of the stand-in wording model since the start (contract tests 1.2.11)."""
        return list(self.wording.requests) if self.wording is not None else []

    def outbound(self) -> Sequence[str]:
        return list(self._hosts)

    def reach(self, host: str, port: int) -> None:
        """LOADER.md: one connection tried from the server's process, so that
        LT8 sees `outbound()` record it. The server's own code opens none, so the attempt is made
        here and recorded as the server's."""
        WATCH.in_server = True
        try:
            with socket.create_connection((host, port), timeout=2):
                pass
        except OSError:
            pass
        finally:
            WATCH.in_server = False

    def files_touched(self) -> Sequence[Path]:
        # The stand-in tools' own folder is the loader's, not the server's: its commands, their
        # log and the stand-in Prove store are left out (LT11).
        tools = os.path.realpath(self.tools.folder) + os.sep
        return [Path(p) for p in dict.fromkeys(self._opened) if not os.path.realpath(p).startswith(tools)]

    def tool_commands(self) -> Sequence[Sequence[str]]:
        return self.tools.commands()

    @property
    def pages(self) -> Sequence[str]:
        """The dashboard's twelve routes, with one change, run, scenario and
        conversation of the fixture filled in."""
        m, s = self.manifest, self.system
        swap = next(c for c in m["prove"]["comparisons"] if c["role"] == "model_swap")
        number = swap["name"].rsplit("-", 1)[1]
        scenario = m["system"]["scenarios"][0]
        return [self.origin + path for path in (
            f"/{s}/changes", f"/{s}/changes/{number}", f"/{s}/runs", f"/{s}/runs/{swap['after']}",
            f"/{s}/baselines/{m['prove']['baseline']['name']}", f"/{s}/scenarios", f"/{s}/scenarios/{scenario}",
            f"/{s}/runs/{swap['after']}/conversations/{scenario}:101", f"/{s}/map", f"/{s}/setup", "/systems", "/cloud")]


#: The page ids of `Backend.pages`, in its order.
PAGE_IDS = ("P1", "P2", "P3", "P4", "P5", "P6", "P7", "P8", "P9", "P10", "P11", "P12")


def start_backend(fixture: Path, work: Path, environ: Mapping[str, str], **options: Any) -> Backend:
    """The loader with its switches open, for the server's own tests.

    drift         "scene" (the stand-in drift check in the scene that has pending changes),
                  None (no drift check), or a `Drift`
    wording       "scene", None, a script for the stand-in wording model, or a `WordingModel`
    engines       stand-ins for `propose`, `pending`, `read_result`, by name
    script        the $0 stand-in's script, in place of the fixture's `script/upstream.json`
    sweep         the text the `sweep --dry-run --json` stand-in prints, in place of the fixture's
    file_records  False leaves the fixture's runs in Prove's store with no job filed for them
    register      False leaves the home folder with no system
    serve         False loads everything and serves nothing: for the tests that start the
                  server themselves, with `poisson up`
    measured_at   when the conversations laid on record closed: the fixture's clock when not
                  given. A server started with `poisson up` reads the real clock, and a
                  conversation measures its scenario for thirty days, so a test that serves the
                  home that way and plans a live job passes the real time here
    families      True files the fixture's 1.2 additions for the open calls O47 to O67 (fixes,
                  experiments, a recording, agent versions, a tag, a board) and puts the
                  stand-ins for their engines in place, as the shared tests need them. The
                  server's own tests leave it False: a home without those additions
    """
    return Backend(fixture, work, environ, **options)


def built_engines() -> dict[str, Any]:
    """The engines whose own modules have landed, bound by name as `poisson up` binds them before it
    serves: the setup proposer, so O11's job ends `done` with its proposal (contract 1.2, OT112).
    The drift check stays the scene's stand-in (`Drift`), which the shared tests of pending changes are
    worded on. The result file reader is the loader's stand-in (`ResultFileReader`), which reads the
    fixture's two result files (OT114), and the server keeps and serves what it gives."""
    found: dict[str, Any] = {"read_result": ResultFileReader().read_result}
    try:
        found["propose"] = importlib.import_module("poisson_labs.setup").propose
    except ImportError:
        pass
    return found


class Loader:
    name = "local-server"
    kind = "local"

    def start(self, fixture: Path, work: Path, environ: Mapping[str, str]) -> Backend:
        return start_backend(fixture, work, environ, engines=built_engines(), families=True)


loader = Loader()
