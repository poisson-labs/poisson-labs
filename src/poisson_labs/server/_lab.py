"""What the server knows, read from files each time it is asked.

Plans and jobs are the lab's own records, kept one file each under the home folder and held in
memory while the server runs. Everything else is read from the user's files and the tools'
documents when a call asks: systems from their pointers and setup files, runs from Prove's
`runs/1`, comparisons from the lab's own finished compare jobs. Nothing here is a database, and
nothing is written by a read.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import importlib
import json
import os
import re
import secrets
import shutil
import threading
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from poisson_labs.runs import _hunts as hunts

from . import _files as files
from . import _hunt_rows as of_break
from . import _map as maps
from . import _setup as setups
from . import _tools as tools
from . import _wire as wire
from . import engines

SESSION_LABEL = b"poisson.lab.session/1"
CURSOR_LABEL = b"poisson.lab.cursor/1"
COOKIE_NAME = "poisson_session"
SESSION_SECONDS = 7 * 24 * 3600
CODE_SECONDS = 60
#: How long the server remembers the page a browser with no session asked for, and how long an
#: address it will remember may be.
PAGE_SECONDS = 600
PAGE_LONGEST = 512
KEY_SECONDS = 24 * 3600
LISTED = 10
#: The name's word for each kind of plan and job.
KIND_WORD = {"smoke": "smoke", "baseline": "base", "compare": "compare", "propose": "propose", "import": "import",
             "experiment": "experiment", "fix": "fix", "demo_recording": "demo",
             "pin": "pinjob"}     # a pin job's name, apart from its pins' names
#: The blocks a job's file keeps beside the job, each under its kind's own key: what a kind's job
#: says of itself that the contract's job record has no key for.
JOB_BLOCKS = ("demo_recording",)
#: A job of two sides runs them in this order and holds each side's run as `<job>-<side>`, with
#: the side as its role (`poisson_labs.fix`, `poisson_labs.experiment`).
TWO_SIDES = {"fix": ("old", "new"), "experiment": ("a", "b")}
STOPPED_UNDER = "The server stopped under this job."
#: Beside a record whose own file is not the lab's alone (a pin's files are copied into a repo, a
#: production case's file is served whole): the `Idempotency-Key` that made it, the digest of the
#: body and the call, so the key is held across a restart as a plan's and a job's are.
MADE_NAME = "made.json"
MADE_SCHEMA = "poisson.lab.made/1"
#: The folders whose records keep a `made.json`, by the kind of record.
MADE_IN = {"pin": ("pins",), "production_case": ("production", "cases")}
LOCAL_BY_ID = "local"
ACTION = "action"


#: What is kept beside a plan, in its file and through a restart: the call that made it, the files it
#: was made from by their digests, whether its cap is the setup file's, the size it was asked at, the
#: size it was priced at, and the choice of the smaller comparison.
KEPT_BESIDE = ("call", "setup_sha256", "made_from", "cap_from", "replicates", "size", "all")


def captured_by(rows: list[dict[str, Any]]) -> dict[str, bool]:
    """Whether these rows hold a step of the agent's, and whether they hold a prompt, an output or what
    the customer was told."""
    steps = text = False
    for row in rows:
        text = text or bool(tools.answers_kept(row))
        spans = tools.spans_of(row)
        if spans is None:
            continue
        # A step is the agent's: a conversation that holds only a simulated customer's turns
        # (a run with nothing instrumented) captured none.
        steps = steps or bool(tools.steps_of(spans))
        text = text or any(tools.holds_text(span) for span in spans)
        if steps and text:
            break
    return {"steps": steps, "text": text}


class Lab:
    """One home folder, served."""

    def __init__(self, home: Path, port: int, clock: Callable[[], datetime]) -> None:
        self.home, self.port, self.clock = Path(home), port, clock
        files.make_home(self.home)
        self.token = files.ensure_token(self.home)
        self.install = files.ensure_install(self.home)
        self.session_key = hmac.new(self.token.encode("utf-8"), SESSION_LABEL, hashlib.sha256).digest()
        self.cursor_key = hmac.new(self.session_key, CURSOR_LABEL, hashlib.sha256).digest()
        self.started_at = wire.utc(self.now())
        self.lock = threading.RLock()
        self.plans: dict[str, dict[str, Any]] = {}
        self.jobs: dict[str, dict[str, Any]] = {}
        self.logs: dict[str, list[dict[str, Any]]] = {}
        self.codes: dict[str, datetime] = {}
        self.keys: dict[str, dict[str, Any]] = {}
        self.answers: dict[str, dict[str, Any]] = {}
        self._created: dict[str, str | None] = {}
        self._captured: dict[tuple[str, str], tuple[Any, dict[str, Any]]] = {}
        self._rows_kept: dict[tuple[str, str], tuple[str, list[dict[str, Any]]]] = {}
        #: Held only while the kept rows are looked in or changed, never while a store is read:
        #: requests are answered side by side.
        self._rows_lock = threading.Lock()
        self._growing: dict[tuple[str, str], tuple[dict[str, Any], list[dict[str, Any]]]] = {}
        self._growing_lock = threading.Lock()
        self._served: dict[tuple[str, str], tuple[list[dict[str, Any]], list[tuple[dict[str, Any], dict[str, Any]]]]] = {}
        #: The pairs of a comparison that `GET /comparisons/{comparison}/rows` pages through, by
        #: (comparison, scenario), with the state of its two runs' folders they were read from:
        #: kept between pages while neither folder changes.
        self._pairs: dict[tuple[str, str | None], tuple[Any, list[dict[str, Any]]]] = {}
        self.worker: Any = None
        self._load()
        from . import _runner

        _runner.load(self)

    def home_is_there(self) -> bool:
        """Whether the home folder this server started on is still in its place: it holds the
        token or the install id the server read from it. A folder made again under the same path,
        by a job's next write or by a person, holds neither."""
        return (files.read_token(self.home) == self.token
                or (files.read_text(self.home / files.INSTALL_NAME) or "").strip() == self.install)

    # ---- the clock, and who made a record

    def now(self) -> datetime:
        return self.clock().replace(microsecond=0)

    def stamp(self) -> str:
        return wire.utc(self.now())

    def by(self, name: Any = None, client: str | None = None) -> dict[str, Any]:
        """Who made a record. The `action` client is the Poisson workflow on a team's runner, and
        no person: `{id: "action", name: null}`."""
        if client == ACTION:
            return {"id": ACTION, "name": None}
        return {"id": LOCAL_BY_ID, "name": name if isinstance(name, str) and name else None}

    def origin(self, host: str = "localhost") -> str:
        """Where every link the server builds starts: the public address when one is given
        (`POISSON_LAB_PUBLIC_ADDRESS`, a team container's), else this machine's, as it always
        was."""
        try:
            public = files.public_address()
        except ValueError:
            public = None
        return public if public is not None else f"http://{host}:{self.port}"

    def record(self, schema: str, id: str, name: str | None, created_at: str | None, by: dict[str, Any] | None = None) -> dict[str, Any]:
        """The keys every record carries, after `schema`."""
        return {"schema": schema, "id": id, "name": name, "tenant": wire.TENANT, "install": self.install,
                "by": by if by is not None else self.by(), "created_at": created_at}

    # ---- plans and jobs, as files

    def _load(self) -> None:
        """Read every plan and job file, and close each job a server left open: one found
        `running` or `queued` with no process behind it is `failed`, with one line saying why."""
        # A system registered before the home kept acceptance: its checkout's record is read
        # here, once, and kept in the home. Done at start so that no read writes a file.
        for folder in self.folders().values():
            try:
                setups.move_setup_accepted(self.home, folder)
            except OSError:
                continue
        for file in sorted((self.home / "plans").glob("*.json")):
            try:
                held = files.read_json(file)
            except (OSError, ValueError):
                continue
            if isinstance(held, dict) and isinstance(held.get("plan"), dict) and isinstance(held["plan"].get("name"), str):
                # The plan is served as it was written. What is kept beside it is the lab's own to
                # read: a number comes back as a number.
                self.plans[held["plan"]["name"]] = {key: value if key == "plan" else wire.plain(value) for key, value in held.items()}
        for file in sorted((self.home / "jobs").glob("*/job.json")):
            try:
                held = files.read_json(file)
            except (OSError, ValueError):
                continue
            if not (isinstance(held, dict) and isinstance(held.get("job"), dict) and isinstance(held["job"].get("name"), str)):
                continue
            name = held["job"]["name"]
            held.setdefault("runs", [])
            held.setdefault("comparison", None)
            held.setdefault("failed", None)
            self.jobs[name] = held
            if held["job"].get("status") in ("running", "queued"):
                held["job"].update(status="failed", ended_at=self.stamp(), stop_reason=None, result=None, record=None)
                progress = held["job"].get("progress")
                if held.get("plan") is not None and isinstance(progress, dict):
                    # What it spent before the server went from under it is in its ledger.
                    from . import _jobs as jobs

                    held["job"]["progress"] = {**progress, "spent_usd": jobs.ledger_spent(self.job_folder(name))}
                if held["job"].get("kind") == "fix":
                    # The old commit a fix job exported is removed whatever the job's end, the server
                    # stopping under it among them: found here, at the next start.
                    shutil.rmtree(self.job_folder(name) / "old", ignore_errors=True)
                if held["job"].get("kind") == "experiment":
                    # A commit an experiment's side exported is removed on every end, this one among them.
                    for export in ("export-a", "export-b"):
                        shutil.rmtree(self.job_folder(name) / export, ignore_errors=True)
                if held["job"].get("kind") == "demo_recording":
                    # The two trees a demo recording runs on are removed on every end, this one among
                    # them.
                    shutil.rmtree(self.job_folder(name) / "trees", ignore_errors=True)
                from . import _measured as measured     # here, not above: the families read this module

                measured.tidy(self.job_folder(name))
                self.save_job(name)
                self.log(name, STOPPED_UNDER)
        for kind, held_by_name in (("plan", self.plans), ("job", self.jobs)):
            for name, held in held_by_name.items():
                key, made = held.get("idempotency_key"), wire.parse_utc(held[kind].get("created_at"))
                if isinstance(key, str) and made is not None:
                    call = held.get("call") if isinstance(held.get("call"), str) else self._call_of(kind, name, held)
                    self.keys[key] = {"digest": held.get("body_sha256"), "kind": kind, "name": name, "made": made, "call": call}
        for kind, under in MADE_IN.items():
            for file in sorted(self.home.joinpath(*under).glob(f"*/{MADE_NAME}")):
                try:
                    held = files.read_json(file)
                except (OSError, ValueError):
                    continue
                if not isinstance(held, dict) or held.get("schema") != MADE_SCHEMA:
                    continue
                key, made = held.get("idempotency_key"), wire.parse_utc(held.get("made_at"))
                if isinstance(key, str) and made is not None and isinstance(held.get("call"), str):
                    self.keys[key] = {"digest": held.get("body_sha256"), "kind": kind, "name": file.parent.name, "made": made,
                                      "status": 201, "call": held["call"], "now": self._made_now(kind, file.parent.name)}

    def _call_of(self, kind: str, name: str, held: dict[str, Any]) -> str | None:
        """The call that made a plan or a job whose file was written before files held it, where
        the record itself says: a job with a plan was that plan's start, and a plan was made on
        its system's plans or by revising the plan that names it. `None` where it does not say,
        and such a key answers no call."""
        api = "/api/v1"
        if kind == "job":
            return f"{api}/plans/{held['plan']}/start" if isinstance(held.get("plan"), str) else None
        for old, other in self.plans.items():
            if other["plan"].get("replaced_by") == name:
                return f"{api}/plans/{old}/revise"
        system = held["plan"].get("system")
        return f"{api}/systems/{system}/plans" if isinstance(system, str) else None

    def _made_now(self, kind: str, name: str) -> Callable[[], Any]:
        """How a pin or a production case stands now, for a replay of the key that made it."""
        def now() -> Any:
            if kind == "pin":
                from . import _pins as pins

                return pins.pin_record(self, pins.find_pin(self, name))
            from . import _production as production

            return production.case_record(self, production.find_case(self, name))
        return now

    def keep_made(self, folder: Path, kind: str, name: str, req: Any) -> None:
        """Hold the key that made a pin or a production case: in memory, and in `made.json` in
        the record's own folder under the home, so the same key and body after a restart answers
        the record it made and makes no second one."""
        if req.key is None:
            return
        files.write_json(folder / MADE_NAME, {"schema": MADE_SCHEMA, "idempotency_key": req.key, "body_sha256": req.digest,
                                              "call": req.call, "made_at": self.stamp()}, mode=0o600)
        self.keys[req.key] = {"digest": req.digest, "kind": kind, "name": name, "made": self.clock(), "status": 201,
                              "call": req.call, "now": self._made_now(kind, name)}

    def save_plan(self, name: str) -> None:
        held = self.plans[name]
        folder = self.home / "plans"
        folder.mkdir(mode=0o700, exist_ok=True)
        files.write_json(folder / f"{name}.json", {"schema": files.PLAN_FILE_SCHEMA, "plan": held["plan"],
                                                   "idempotency_key": held.get("idempotency_key"),
                                                   "body_sha256": held.get("body_sha256"),
                                                   **{key: held[key] for key in KEPT_BESIDE if key in held}})

    def drop_plan(self, name: str) -> None:
        """Forget a plan nobody started: the plan, its file, and the key that made it, so the
        same key makes a plan again and never answers one that is gone."""
        held = self.plans.pop(name, None)
        if held is None:
            return
        for key in [key for key, made in self.keys.items() if made.get("kind") == "plan" and made.get("name") == name]:
            del self.keys[key]
        (self.home / "plans" / f"{name}.json").unlink(missing_ok=True)

    def job_folder(self, name: str) -> Path:
        return self.home / "jobs" / name

    def save_job(self, name: str, job: dict[str, Any] | None = None) -> None:
        """Write a job's file. `job` is the job as it is to be written, when that is not yet the
        job as it is served: an ending job is written first and served as ended after, so nobody
        who sees it ended finds its file half written."""
        held = self.jobs[name]
        folder = self.job_folder(name)
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        document = {"schema": files.JOB_FILE_SCHEMA, "job": held["job"] if job is None else job, "plan": held.get("plan"),
                    "runs": held.get("runs") or [], "comparison": held.get("comparison"),
                    # Why a job ended `failed`, `{reason, count}`; `null` for any other end.
                    "failed": held.get("failed")}
        for key in JOB_BLOCKS:
            if isinstance(held.get(key), dict):
                document[key] = held[key]
        if isinstance(held.get("commit"), str):
            document["commit"] = held["commit"]      # the commit a pull request check's job was started on
        if "idempotency_key" in held:
            document["idempotency_key"] = held.get("idempotency_key")
            document["body_sha256"] = held.get("body_sha256")
            if isinstance(held.get("call"), str):
                document["call"] = held["call"]          # the call the key was taken on
        files.write_json(folder / "job.json", document)

    def read_log(self, name: str) -> list[dict[str, Any]]:
        """A job's log lines. The first read of a log is from its file, under the lab's lock: a
        read that took none could put what it had read over a line a job wrote meanwhile."""
        held_lines = self.logs.get(name)
        if held_lines is not None:
            return held_lines
        with self.lock:
            if name not in self.logs:
                lines = []
                text = files.read_text(self.job_folder(name) / "log.jsonl") or ""
                for line in text.splitlines():
                    try:
                        held = json.loads(line)
                    except ValueError:
                        continue
                    if isinstance(held, dict) and {"n", "at", "line"} <= set(held):
                        lines.append({"n": held["n"], "at": held["at"], "line": held["line"]})
                self.logs[name] = lines
            return self.logs[name]

    def log(self, name: str, line: str) -> None:
        """One more line of a job's log. A line is the server's own fixed words: it never holds a
        key, a prompt or an output."""
        with self.lock:
            lines = self.read_log(name)
            lines.append({"n": (lines[-1]["n"] + 1) if lines else 1, "at": self.stamp(), "line": line})
            folder = self.job_folder(name)
            folder.mkdir(mode=0o700, parents=True, exist_ok=True)
            files.write_atomic(folder / "log.jsonl", "".join(json.dumps(one) + "\n" for one in lines).encode("utf-8"))

    def next_name(self, system: str | None, kind: str) -> str:
        """`<system>-<word>-<n>`, `n` one more than the highest used for that system and word,
        so a name is never used twice while its file is there."""
        stem = f"{system}-{KIND_WORD[kind]}-" if system is not None else f"{KIND_WORD[kind]}-"
        pattern = re.compile(re.escape(stem) + r"([0-9]+)")
        used = [0]
        names = set(self.plans) | set(self.jobs)
        for folder, glob in ((self.home / "plans", "*.json"), (self.home / "jobs", "*")):
            names |= {p.stem if p.suffix == ".json" else p.name for p in folder.glob(glob)}
        for name in names:
            found = pattern.fullmatch(name)
            if found:
                used.append(int(found.group(1)))
        return f"{stem}{max(used) + 1}"

    # ---- sessions, codes, cursors

    def _mac(self, key: bytes, text: str) -> str:
        return hmac.new(key, text.encode("utf-8"), hashlib.sha256).hexdigest()

    def new_cookie(self) -> str:
        """A session: a random id, its expiry seven days on, and an HMAC over both under a key
        made from the token file. It never holds the token, and no session is written anywhere."""
        held = f"{secrets.token_hex(16)}.{int(self.clock().timestamp()) + SESSION_SECONDS}"
        return f"{held}.{self._mac(self.session_key, held)}"

    def good_cookie(self, value: str | None) -> bool:
        if not value or value.count(".") != 2:
            return False
        held, _, mac = value.rpartition(".")
        if not hmac.compare_digest(mac.encode("utf-8"), self._mac(self.session_key, held).encode("utf-8")):
            return False
        expiry = held.partition(".")[2]
        return expiry.isascii() and expiry.isdigit() and int(expiry) > self.clock().timestamp()

    def new_code(self) -> tuple[str, datetime]:
        """A one-time code for the dashboard's link, kept in memory only: 60 seconds, one use."""
        with self.lock:
            now = self.clock()
            self.codes = {c: at for c, at in self.codes.items() if (now - at).total_seconds() <= CODE_SECONDS}
            code = secrets.token_urlsafe(24)
            self.codes[code] = now
            return code, now

    def use_code(self, code: str) -> bool:
        with self.lock:
            made = self.codes.pop(code, None)
            return made is not None and (self.clock() - made).total_seconds() <= CODE_SECONDS

    def new_cursor(self, path: str, place: list[Any]) -> str:
        held = base64.urlsafe_b64encode(json.dumps(place).encode("utf-8")).decode("ascii").rstrip("=")
        return f"{held}.{self._mac(self.cursor_key, path + chr(10) + held)[:40]}"

    def read_cursor(self, path: str, text: str) -> list[Any]:
        """The place a cursor names. One this server did not give for this list is refused."""
        held, dot, mac = text.partition(".")
        if not dot or not hmac.compare_digest(mac.encode("utf-8"), self._mac(self.cursor_key, path + chr(10) + held)[:40].encode("utf-8")):
            raise wire.Refuse("bad_request", "cursor")
        try:
            place = json.loads(base64.urlsafe_b64decode(held + "=" * (-len(held) % 4)))
        except ValueError as error:
            raise wire.Refuse("bad_request", "cursor") from error
        if not isinstance(place, list) or len(place) != 2:
            raise wire.Refuse("bad_request", "cursor")
        return place

    # ---- idempotency keys

    def key_made(self, key: str) -> dict[str, Any] | None:
        """What an `Idempotency-Key` made, while it is still honoured: 24 hours from the record's
        `created_at`, and 60 seconds for a one-time code, which is no record."""
        held = self.keys.get(key)
        if held is None:
            return None
        if (self.clock() - held["made"]).total_seconds() >= held.get("seconds", KEY_SECONDS):
            del self.keys[key]
            return None
        return held

    # ---- systems

    def folders(self) -> dict[str, Path]:
        return files.pointers(self.home)

    def registration(self, folder: Path) -> dict[str, Any] | None:
        """A system's registration as the server reads it: the checkout's record for what the
        checkout says of itself (`here`, `repos`), and the home's for whether a person accepted
        the setup file (`setup_sha256`, `accepted_at`). A record that cannot be read is refused,
        as `read_registration` refuses it."""
        record = setups.read_registration(folder)
        accepted = setups.read_setup_accepted(self.home, folder)
        if accepted is setups.NOT_KEPT:
            # A pointer laid since the server started, by something other than a registration
            # call: read as it will be moved at the next start, and nothing is written here.
            return record
        return setups.with_setup_accepted(record, accepted)

    def keep_registration(self, folder: Path, record: dict[str, Any] | None, *, setup_sha256: str, accepted: Any = setups._KEEP
) -> None:
        """Move the registration's digest, and its accept time when one is given: in the home,
        which is what is read, and in the checkout's record, which the downstream layer and the
        commands read. With no accept time given the digest follows only a file that is accepted."""
        setups.write_registration(folder, record, setup_sha256=setup_sha256, accepted=accepted)
        tools.overlook(folder)
        if accepted is not setups._KEEP:
            setups.write_setup_accepted(self.home, folder, setup_sha256, accepted)
            return
        held = setups.read_setup_accepted(self.home, folder)
        if isinstance(held, dict):
            setups.write_setup_accepted(self.home, folder, setup_sha256, held["accepted_at"])

    def system(self, key: str) -> tuple[str, Path]:
        """A system by its name or its id."""
        held = self.folders()
        if key in held:
            return key, held[key]
        for slug, folder in held.items():
            if wire.derived_id(self.install, "sys", slug) == key:
                return slug, folder
        raise wire.Refuse("not_found")

    def setup_of(self, folder: Path) -> setups.Setup:
        setup = setups.read(folder)
        if setup is None:
            raise wire.Refuse("not_found", "no_setup")
        return setup

    def created_at(self, slug: str, folder: Path) -> str | None:
        """When a system was made: the commit that added its setup file, and outside a git
        checkout the time it was registered, which the pointer file carries."""
        if slug not in self._created:
            added = tools.git(folder, "log", "--diff-filter=A", "--format=%cI", "--", files.SETUP_NAME) if tools.is_checkout(folder) else None
            lines = (added or "").split()
            if lines:
                self._created[slug] = wire.utc_text(lines[-1])
            else:
                try:
                    stamp = os.stat(self.home / "systems" / f"{slug}.json").st_mtime
                    return wire.utc(datetime.fromtimestamp(int(stamp), tz=UTC))
                except OSError:
                    return None
        return self._created[slug]

    def system_record(self, slug: str, folder: Path) -> dict[str, Any]:
        record = self.record("poisson.api.system/1", wire.derived_id(self.install, "sys", slug), slug, self.created_at(slug, folder))
        # A folder that is gone, or holds no poisson.toml (one registered before its first file
        # among them), is `folder_missing`.
        # `branch`: the git branch of the folder, read now; `null`
        # when the folder is no git checkout, or stands on no branch. Never the folder itself.
        fields: dict[str, Any] = {"state": None, "problem": "folder_missing", "baseline": None, "latest": None,
                                  "changed_parts": None, "setup_behind": None, "project": None,
                                  "branch": tools.branch(folder)}
        if setups.read(folder) is not None:
            baseline = self.baseline_job(slug)
            listed = self.listed(slug)
            fields.update(state="measured" if listed else ("baseline" if baseline else "set_up"), problem=None)
            if baseline is not None and baseline["runs"]:
                fields["baseline"] = {"name": baseline["runs"][0]["name"]}
            # A demo system says what its record holds of the demo's one edit.
            shown = importlib.import_module("poisson_labs.demo").shown(folder, baseline_done=baseline is not None, measured=bool(listed))
            if shown is not None:
                fields["demo"] = shown
            if listed:
                newest = listed[0]
                fields["latest"] = {"name": newest["job"]["name"], "verdict": self.verdict_of(newest)["verdict"],
                                    "created_at": newest["job"]["created_at"]}
            try:
                fields["changed_parts"] = maps.changed_parts(self, slug, folder)
                fields["setup_behind"] = self.behind(slug, folder)
            except wire.Refuse as refused:
                if refused.reason in ("record_damaged", "newer_format"):
                    fields["problem"] = refused.reason
                else:
                    raise
        return {**record, **fields}

    # ---- the drift check (the setup engine), skipped changes, citations

    def drift(self, slug: str, folder: Path, *, write: bool) -> tuple[list[dict[str, Any]], list[dict[str, Any]]] | None:
        """The pending setup changes and those applied without asking, or `None` when there is
        no drift check: not known, never "none pending".

        The engine is asked each time. A change is left out while `skipped.json` holds its id
        and the digest of its hunk as proposed now. With `write` (the setup changes list alone,
        `GET /systems/{system}/setup/changes`): a citation that only moved is applied to
        `poisson.toml` at once, the registration's digest follows it when the file was as accepted
        before the write, and a skipped entry whose hunk has changed is dropped."""
        engine = engines.pending
        if engine is None:
            return None
        setup = self.setup_of(folder)
        record = self.registration(folder)
        try:
            found = list(engine(str(folder), None if record is None else record.get("setup_sha256")))
        except Exception as error:  # noqa: BLE001 - whatever stops the engine, the answer is not known
            raise wire.Refuse("unavailable", "tool_failed") from error
        skipped = {e.get("change"): e for e in setups.read_skipped(folder)}
        made_at = setups.accepted_at(record)
        text = setup.text
        pending, citations, stale = [], [], []
        for change in found:
            if not isinstance(change, dict) or not isinstance(change.get("key"), str):
                continue
            hunk = change.get("hunk")
            if hunk is not None and not isinstance(hunk, dict):
                continue
            change_id = wire.derived_id(self.install, "chg", change["key"])
            held = {**self.record("poisson.api.setup_change/1", change_id, change_id, made_at), "hunk": hunk,
                    "evidence": change.get("evidence"), "alters": change.get("alters"), "key": change["key"]}
            # A change that could not be placed is pending: it can be skipped, never accepted.
            if change.get("citation_only") and hunk is not None:
                citations.append(held)
                continue
            entry = skipped.get(change_id)
            if entry is not None and entry.get("hunk_sha256") == setups.hunk_digest(change["hunk"]):
                held["skipped"] = True
            elif entry is not None:
                stale.append(change_id)
            pending.append(held)
        applied: list[dict[str, Any]] = []
        # The file's bytes now must be the bytes the look was made against.
        # When the person changed it meanwhile, nothing is written, and the next look places the
        # change against the file as it then stands.
        on_disk = setups.read(folder) if write and citations else None
        if write and text is not None and (not citations or (on_disk is not None and on_disk.sha256 == setup.sha256)):
            after = text
            for held in citations:
                moved = setups.apply_hunk(after, held["hunk"])
                if moved is not None and (record is None or files.lab_folder_is_own(folder)):
                    applied.append({**held, "text": setups.hunk_text(after, held["hunk"])})
                    after = moved
            if after != text:
                from . import _approved as approved

                data = after.encode("utf-8")
                with self.lock:         # a job that starts now sees both or neither
                    files.write_atomic(folder / files.SETUP_NAME, data)
                    approved.follow_setup(self, slug, setup.sha256, wire.sha256_hex(data))
                # The digest follows this write only for a file that was as accepted before it,
                # as `PUT /systems/{system}/send`'s does: an edit nobody accepted is never taken in.
                # The accepted text and the basis of the keys written move with it, after the
                # rename.
                if record is not None and record.get("setup_sha256") == setup.sha256:
                    self.keep_registration(folder, record, setup_sha256=wire.sha256_hex(data))
                    setups.write_accepted(folder, data, only_if_kept=True)
                self.move_basis(folder, [held["key"] for held in applied], only_if_kept=True)
                text = after
            if stale and files.lab_folder_is_own(folder):
                setups.write_skipped(folder, [e for e in setups.read_skipped(folder) if e.get("change") not in stale])
        for held in pending:
            held["text"] = setups.hunk_text(text, held["hunk"])
        return pending, applied

    def move_basis(self, folder: Path, keys: list[str] | None, *, only_if_kept: bool = False) -> None:
        """Write the basis of these decision keys (every key, for `None`) from the repo's
        evidence as read now, through the setup reader. A key that is not the reader's is passed
        over, and a reader that fails moves nothing: the basis is never what blocks a write."""
        try:
            reader = importlib.import_module("poisson_labs.setup")
            wanted = None if keys is None else [k for k in keys if reader.is_decision_key(k)]
            if wanted == []:
                return
            digests = reader.digests(str(folder))
        except Exception:  # noqa: BLE001 - see above
            return
        setups.write_basis(folder, digests, self.stamp(), keys=wanted, only_if_kept=only_if_kept)

    def behind(self, slug: str, folder: Path) -> int | None:
        """How many changes the setup file is behind: the pending ones that wait for a decision.
        `None` when there is no drift check, which is "not known" and never 0."""
        found = self.drift(slug, folder, write=False)
        return None if found is None else len([c for c in found[0] if not c.get("skipped")])

    def change_record(self, held: dict[str, Any], **more: Any) -> dict[str, Any]:
        """A setup change as a call answers it: the record keys, its hunk as diff text, its
        evidence, and whether it alters the graph or what the results mean."""
        out = {key: held[key] for key in ("schema", "id", "name", "tenant", "install", "by", "created_at")}
        text = held.get("text")
        out.update(hunk=text if isinstance(text, str) else setups.hunk_text(None, held.get("hunk")),
                   evidence=held["evidence"], alters=held["alters"], **more)
        return out

    # ---- when the agent's own code last changed

    def core_changed_at(self, folder: Path, setup: setups.Setup) -> datetime | None:
        """When the agent's own code last changed: the last commit that
        touched the file the setup's entry names, or now when that file has changes not yet
        committed. `None` outside a git checkout, where it is not known."""
        file = setup.entry_file
        if file is not None and file.endswith(".py") and not (folder / file).is_file() and (folder / file[:-3] / "__init__.py").is_file():
            file = file[:-3] + "/__init__.py"       # the symbol's module is a package
        if file is None or not tools.is_checkout(folder):
            return None
        status = tools.git(folder, "status", "--porcelain", "--", file)
        if status is None or status.strip():
            return self.now()
        last = tools.git(folder, "log", "-1", "--format=%cI", "--", file)
        return wire.parse_utc((last or "").strip()) if last and last.strip() else None

    # ---- jobs of a system, the baseline, the comparisons

    def jobs_of(self, slug: str) -> list[dict[str, Any]]:
        return [held for held in list(self.jobs.values()) if held["job"].get("system") == slug]

    @staticmethod
    def _newest_first(held: dict[str, Any]) -> tuple[str, str]:
        return (held["job"].get("created_at") or "", held["job"].get("id") or "")

    def baseline_job(self, slug: str) -> dict[str, Any] | None:
        """The newest `done` baseline job. Its run is the baseline."""
        done = [h for h in self.jobs_of(slug) if h["job"].get("kind") == "baseline" and h["job"].get("status") == "done" and h.get("runs")]
        return max(done, key=self._newest_first) if done else None

    def comparisons(self, slug: str) -> list[dict[str, Any]]:
        """Every comparison the lab made, the newest first."""
        from . import _jobs as jobs

        made = [h for h in self.jobs_of(slug) if jobs.made_comparison(h, h["job"])]
        return sorted(made, key=self._newest_first, reverse=True)

    def listed(self, slug: str) -> list[dict[str, Any]]:
        """The 10 newest comparisons: the ones the local server lists, fetches and counts."""
        return self.comparisons(slug)[:LISTED]

    def run_names(self, slug: str) -> dict[str, dict[str, Any]]:
        """Each run the lab made, by Prove's own id for it: its name, role, commit and job."""
        found: dict[str, dict[str, Any]] = {}
        for held in self.jobs_of(slug):
            for run in held.get("runs") or []:
                if isinstance(run, dict) and isinstance(run.get("prove_run"), str):
                    found[run["prove_run"]] = {**run, "held": held}
        return found

    def comparison_id(self, slug: str, held: dict[str, Any]) -> str:
        names = {run["name"]: prove_run for prove_run, run in self.run_names(slug).items()}
        comparison = held["comparison"]
        own = f"{names.get(comparison['before'], comparison['before'])}..{names.get(comparison['after'], comparison['after'])}"
        return wire.derived_id(self.install, "cmp", own)

    def result_id(self, made: str) -> str:
        """The id of the result record of a comparison, a run or a downstream answer, from the
        id of what it describes."""
        return wire.derived_id(self.install, "res", made)

    def comparison(self, key: str, system: str | None = None, every: bool = False) -> tuple[str, dict[str, Any]]:
        """A listed comparison by its name or its id. One past the 10 newest is not found, but
        with `every`, which looks through all of them, however old. With `system`, a system's
        name, only that system's are looked through, and one is also found by the id of its
        result record."""
        for slug in self.folders() if system is None else (system,):
            for held in self.comparisons(slug) if every else self.listed(slug):
                if held["job"]["name"] == key:
                    return slug, held
                id = self.comparison_id(slug, held)
                if key == id or (system is not None and key == self.result_id(id)):
                    return slug, held
        raise wire.Refuse("not_found")

    def kept(self, held: dict[str, Any], name: str) -> tuple[str, Any] | None:
        """One of Prove's documents a job kept, as printed when the job ended."""
        text = files.read_text(self.job_folder(held["job"]["name"]) / name)
        if text is None:
            return None
        try:
            return text, wire.loads_exact(text)
        except ValueError:
            return None

    def verdict_of(self, held: dict[str, Any]) -> dict[str, Any]:
        """A comparison's `verdict`, `sentence`, `prove` and `not_read`, read from the kept
        `diff` document: its schema is checked first, and a verdict word outside the eight is
        not read out."""
        kept = self.kept(held, "diff.json")
        out: dict[str, Any] = {"verdict": None, "sentence": None, "prove": None, "not_read": None}
        if kept is None:
            return out
        doc = kept[1]
        schema = doc.get("schema") if isinstance(doc, dict) else None
        if schema != "poisson-prove.diff/1":
            out["not_read"] = tools.not_read(schema, "poisson-prove.diff/1")
            return out
        out["prove"] = doc
        word = doc.get("verdict")
        if word not in wire.VERDICT_WORDS:
            out["not_read"] = {"reason": "verdict_word", "found": word if isinstance(word, str) else None}
            return out
        sentence = doc.get("sentence")
        out.update(verdict=str(word), sentence=str(sentence) if isinstance(sentence, str) else None)
        return out

    # ---- runs

    @staticmethod
    def sweep_name(name: str, held: dict[str, Any]) -> str | None:
        """The name a job gives the sweep it has in hand, and then holds the run under. A job of
        two sides (a fix check, an experiment) runs them in order and holds each as
        `<job>-<side>`, so its sweep in hand is the first side it does not hold yet. `None` for a
        demo recording, which keeps no run under its job, and once both sides are held."""
        kind = held["job"].get("kind")
        if kind in TWO_SIDES:
            done = {run.get("role") for run in held.get("runs") or [] if isinstance(run, dict)}
            side = next((one for one in TWO_SIDES[kind] if one not in done), None)
            return f"{name}-{side}" if side is not None else None
        return name if kind in ("baseline", "smoke") else f"{held['job'].get('system')}-arm-{name.rsplit('-', 1)[1]}" if kind == "compare" else None

    def in_flight(self, slug: str) -> tuple[str | None, str] | None:
        """The run a running job of this system is writing now, as `(name, Prove's id for it)`:
        the folder its sweep made in the store, and the name the job will hold it under when the
        sweep ends (`sweep_name`). `None` when no job of the system is running, when its sweep has
        made no folder yet, and once the job holds the run."""
        worker = self.worker
        now = getattr(worker, "now", None)
        held = self.jobs.get(now) if isinstance(now, str) else None
        # The job the worker has in hand reads `queued` for the instant between its sweep's start
        # and the job being marked `running`.
        if held is None or held["job"].get("system") != slug or held["job"].get("status") not in ("queued", "running"):
            return None
        made = worker.run_folder()
        if made is None or any(isinstance(run, dict) and run.get("prove_run") == made.name for run in held.get("runs") or []):
            return None
        return Lab.sweep_name(str(now), held), made.name

    def run_in_flight(self, key: str) -> tuple[Path, dict[str, Any]] | None:
        """The run a running job is writing, by the name the job will hold it under: its folder
        and what reads its rows. Nothing else of it is settled until the sweep ends."""
        for slug, folder in self.folders().items():
            flying = self.in_flight(slug)
            if flying is not None and flying[0] == key:
                return folder, {"name": key, "prove": {"run_id": flying[1]}}
        return None

    def runs(self, slug: str, folder: Path) -> list[dict[str, Any]]:
        """Every run Prove lists for the system's store, each with what the lab knows of it: its
        name, its role, who started it and the commit it ran on, all from the job that made it. A
        run the lab did not make has none of these, and is named from Prove's own number."""
        from . import _measured as measured     # here, not above: the families read this module
        from . import _versions as versions

        doc = tools.runs_document(folder)
        # In this order: a sweep that ends between the two reads is held by its job in the second.
        flying = self.in_flight(slug)
        made = self.run_names(slug)
        tags = versions.read_tags(self, slug)
        out = []
        for index, entry in enumerate(doc["runs"]):
            if not isinstance(entry, dict) or not isinstance(entry.get("run_id"), str):
                continue
            known = made.get(entry["run_id"])
            if known is None and flying is not None and entry["run_id"] == flying[1]:
                continue                       # a running job's own run: listed once the job holds it
            hunted = None if known else hunts.in_store(Path(tools.store_of(folder)), entry["run_id"])
            if hunted is not None:
                out.append(self.hunt_record(slug, folder, hunted, entry, tags))
                continue
            number = entry.get("number")
            name = known["name"] if known else f"{slug}-run-{number if isinstance(number, str) and number.isdigit() else index + 1}"
            job = known["held"]["job"] if known else None
            record = self.record("poisson.api.run/1", wire.derived_id(self.install, "run", entry["run_id"]), name,
                                 wire.utc_text(entry.get("created_at")), job["by"] if job else None)
            # Prove's entry says how many rows the run holds, and nothing of what they captured or
            # what the run cost: those are read from the rows and from the job's own kept document.
            read = self.rows_read(folder, entry)
            episodes = entry.get("rows")
            episodes = int(episodes) if isinstance(episodes, wire.Num) and episodes.isdigit() else read["rows"]
            record.update(system=slug, role=known["role"] if known else None,
                          episodes=episodes, cost_usd=self.run_cost(known, entry),
                          captured={"steps": read["steps"], "text": read["text"]},
                          started=job.get("started") if job else None, commit=known.get("commit") if known else None,
                          prove=entry,
                          # What the run measured. `null` is not known: a run the lab did not
                          # make, or one an earlier version made. It is never worked out later.
                          **{key: known.get(key) if known else None for key in measured.KEYS})
            # The agent version the run recorded, `{id, short, tags}`,
            # or `null` with the reason word in `not_versioned`, and the files behind it.
            record["agent_version"], record["not_versioned"] = versions.of_run(self, slug, known, tags)
            record["not_versioned_files"] = versions.files_behind(known, record["not_versioned"])
            if known and known.get("any_answer") is True:
                # Only a run made while any answer at all was a success says it.
                record["any_answer"] = True
            out.append(record)
        return out

    def rows_read(self, folder: Path, entry: dict[str, Any]) -> dict[str, Any]:
        """What a run's stored rows say that Prove's `runs/1` does not, read through Prove's own
        reader: `steps` when a conversation holds a step of the agent's among its stored spans, `text` when a span holds a prompt
        or an output (its own, or a model call's messages in its attributes) or its record holds
        what the customer was told, and `rows`, how many there are (`None` when they cannot be read). A
        finished run's rows do not change, so its answer is kept for as long as Prove lists the
        run the same way and the run's folder in the store holds the same files, unchanged
        (`run_state`). One that is not finished is read again when there is more of it."""
        key = (tools.store_of(folder), entry["run_id"])
        whole = entry.get("status") == "complete"
        listed_as = (wire.dumps(entry), run_state(folder, entry["run_id"]) if whole else tools.run_files(folder, entry["run_id"]))
        kept = self._captured.get(key)
        if kept is not None and listed_as[1] is not None and kept[0] == listed_as:
            return dict(kept[1])
        try:
            rows = tools.rows(folder, entry["run_id"])
        except wire.Refuse:
            return {"steps": False, "text": False, "rows": None}
        found = {**captured_by(rows), "rows": len(rows)}
        if listed_as[1] is not None and (not whole or run_state(folder, entry["run_id"]) == listed_as[1]):
            self._captured[key] = (listed_as, found)
        else:
            self._captured.pop(key, None)
        return dict(found)

    def run_cost(self, known: dict[str, Any] | None, entry: dict[str, Any]) -> str | None:
        """What a run cost. A run a job of this lab made cost what the gateway of its own side
        tallied, which the job wrote on the run's record (`spent_usd`): a job of two sides lists
        each run at its side's spend, the two add up to what the job spent, and a side that ran
        on recorded replies cost nothing. It is never the total Prove printed or lists for the
        run, which is Prove's estimate. A record written before runs carried the figure is read
        as it can be: a job's one run cost what the job spent (`progress.spent_usd`); a run of
        a job of several cost what the job's ledger holds for its side, and nothing is said
        of it where the job itself says no spend. Only a run no job of
        this lab made reads the `cost.total_usd` Prove lists it with; `None` where Prove gives
        none."""
        if known is not None:
            if known.get("spent_usd") is not None:
                return wire.money(known["spent_usd"])
            held = known["held"]
            progress = held["job"].get("progress")
            spent = wire.money(progress.get("spent_usd")) if isinstance(progress, dict) else None
            if spent is not None and len(held.get("runs") or []) > 1:
                from . import _jobs as jobs

                return wire.money(jobs.ledger_spent(self.job_folder(held["job"]["name"]), str(known.get("role"))))
            return spent
        cost = entry.get("cost") if isinstance(entry, dict) else None
        return wire.money(cost.get("total_usd")) if isinstance(cost, dict) else None

    def run(self, key: str, system: str | None = None) -> tuple[str, Path, dict[str, Any]]:
        """A run by its name or its id, with its system. With `system`, a system's name, only
        that system's are looked through, and one is also found by the id of its result record."""
        held = {slug: folder for slug, folder in self.folders().items() if system in (None, slug)}
        first = [slug for slug in held if key.startswith(slug + "-")] + list(held)
        for slug in dict.fromkeys(first):
            folder = held[slug]
            if setups.read(folder) is None:
                continue
            for record in self.runs(slug, folder):
                if key in (record["name"], record["id"]) or (system is not None and key == self.result_id(record["id"])):
                    return slug, folder, record
        raise wire.Refuse("not_found")

    # ---- a Break hunt's runs, which are found by name or by id and join no list

    def run_or_hunts(self, key: str, system: str | None = None, hunt: str | None = None) -> tuple[str, Path, dict[str, Any], hunts.Found | None]:
        """A run by its name or its id (`run`), and the hunt's run it is, when it is one. A hunt's run
        that is in no list is given by its id, its name and when it was made. With `hunt`, a hunt's
        name, only the runs of that hunt are looked through."""
        try:
            if hunt is not None:
                raise wire.Refuse("not_found")
            slug, folder, run = self.run(key, system)
        except wire.Refuse as refused:
            hunted = self.hunt_run(key, system, hunt) if refused.error == "not_found" else None
            if hunted is None:
                raise
            slug, folder, found = hunted
            return slug, folder, {"id": self.hunt_id(found), "name": found.name(slug), "commit": None,
                                  "created_at": wire.utc_text(found.manifest.get("created_at"))}, found
        return slug, folder, run, hunts.in_store(Path(tools.store_of(folder)), run["prove"]["run_id"])

    def hunt_run(self, key: str, system: str | None = None, hunt: str | None = None) -> tuple[str, Path, hunts.Found] | None:
        """A hunt's run by its name or its id, with its system, looked for in Break's output folder of
        each system, or `None`. With `system`, a system's name, only that system's are looked
        through, and one is also found by the id of its result record. With `hunt`, a hunt's name,
        only that hunt's: a copy of a hunt's folder holds runs of the same names and ids."""
        for slug, folder in self.folders().items():
            if system not in (None, slug) or setups.read(folder) is None:
                continue
            for found in hunts.of_system(folder, hunt):
                id = self.hunt_id(found)
                if key in (found.name(slug), id) or (system is not None and key == self.result_id(id)):
                    return slug, folder, found
        return None

    def hunt_id(self, found: hunts.Found) -> str:
        return wire.derived_id(self.install, "run", found.own)

    @staticmethod
    def hunt_rows(found: hunts.Found) -> list[dict[str, Any]]:
        """The rows of a hunt's run. Raises `hunts.NoRecord` for a run Prove's reader cannot read and
        for one that holds a cell twice."""
        hunts.check_rows(found.store / found.prove_id)
        try:
            rows = tools.rows(found.hunt, found.prove_id, str(found.store))
        except wire.Refuse as refused:
            if refused.reason != "tool_failed":
                raise
            raise hunts.NoRecord("hunt_damaged") from None
        return hunts.one_each(rows)

    def hunt_record(self, slug: str, folder: Path, found: hunts.Found, entry: dict[str, Any] | None = None,
                    tags: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        """A hunt's run as `GET /runs/{run}` answers it. The lab did not make it, so it has no job, no
        role, no commit and nothing it was measured with. Its version and the function Break called
        are what Break wrote on its rows. `entry` is what Prove lists of the run, when it has been
        asked."""
        from . import _measured as measured
        from . import _versions as versions

        if entry is None:
            listed = tools.runs_document(folder, str(found.store))["runs"]
            entry = next((one for one in listed if isinstance(one, dict) and one.get("run_id") == found.prove_id), {"run_id": found.prove_id})
        read = self.hunt_read(folder, found)
        digest, reason = read["version"]
        record = self.record("poisson.api.run/1", self.hunt_id(found), found.name(slug), wire.utc_text(found.manifest.get("created_at")))
        record.update(system=slug, role=None, episodes=read["rows"], cost_usd=self.run_cost(None, entry),
                      captured={"steps": read["steps"], "text": read["text"]}, started=None, commit=None, prove=entry,
                      **{key: None for key in measured.KEYS})
        record["agent_version"] = None if digest is None else versions.named(self, slug, digest, tags)
        record["not_versioned"], record["not_versioned_files"] = reason, None
        record["hunt_target"] = read["target"]
        return record

    def hunt_read(self, folder: Path, found: hunts.Found) -> dict[str, Any]:
        """What the rows of a hunt's run say of it, kept as `rows_read` keeps a finished run's: for as
        long as the run's folder holds the same files, unchanged. `folder` is its system's."""
        key, place = (str(found.store), found.prove_id), found.store / found.prove_id
        state = tools.settled_state(place)
        kept = self._captured.get(key)
        if kept is not None and state is not None and kept[0] == state:
            return dict(kept[1])
        try:
            rows = self.hunt_rows(found)
        except hunts.NoRecord:
            return {"steps": False, "text": False, "rows": None, "version": (None, "not_recorded"), "target": None}
        setup = setups.read(folder)
        records, _ = of_break.asked(found.hunt, rows, mix=False, keys=() if setup is None else setup.key_variables())
        read = {**captured_by(rows), "rows": len(rows), "version": hunts.version_of(records), "target": hunts.target_of(records)}
        if state is not None and tools.settled_state(place) == state:
            self._captured[key] = (state, read)
        return dict(read)

    @staticmethod
    def without_prove(record: dict[str, Any]) -> dict[str, Any]:
        """A run as it is carried inside a baseline or a comparison: without Prove's own entry,
        which `GET /systems/{system}/runs` and `GET /runs/{run}` carry."""
        return {key: value for key, value in record.items() if key != "prove"}

    # ---- rows

    def row_id(self, run_id: str, row: dict[str, Any]) -> str:
        return wire.derived_id(self.install, "row", f"{run_id}/{row.get('config_hash')}/{row.get('replicate_index')}")

    def row_record(self, run_id: str, row: dict[str, Any]) -> dict[str, Any]:
        """One conversation's facts: no prompt, no output, no error message, and no statistic."""
        from poisson_labs.runs import _store as stores

        spans = tools.spans_of(row)
        steps = tools.steps_of(spans)
        limit = stores.call_limit(row)
        return {
            "id": self.row_id(run_id, row),
            "config_hash": row.get("config_hash"),
            "replicate": row.get("replicate_index"),
            "seed": row.get("seed"),
            "scenario": tools.scenario_of(row),
            "outcome": row.get("outcome") if isinstance(row.get("outcome"), str) else None,
            "ended_at": tools.step_names(spans, steps[-1:])[0] if steps else None,
            "tools_called": None if spans is None else [str(s.get("name")) for s in stores.tool_calls(spans)],
            "rule": None,
            "error_type": tools.error_type(row.get("error")),
            "cost_usd": None,
            # How many steps the conversation took, and the number
            # of the step it ended at, counted from 1 as Trace counts. `null` when no steps
            # were captured.
            "steps": len(steps) if steps else None,
            "ended_at_step": len(steps) if steps else None,
            # Only a conversation stopped at the limit on its model calls says what the limit was.
            **({} if limit is None else {"call_limit": limit}),
        }

    def own_runs(self, slug: str, folder: Path, names: tuple[str, ...]) -> dict[str, dict[str, Any]] | None:
        """The runs of these names as the lab's own jobs record them, `{name: {"prove": {"run_id"}}}`,
        when every one is a run the lab made and its folder is in the store; `None` otherwise,
        when only Prove's list of runs can say which run a name is."""
        made = {run["name"]: prove_run for prove_run, run in self.run_names(slug).items() if isinstance(run.get("name"), str)}
        store = Path(tools.store_of(folder))
        found = {}
        for name in names:
            run_id = made.get(name)
            if run_id is None or not (store / run_id / "manifest.json").is_file():
                return None
            found[name] = {"name": name, "prove": {"run_id": run_id}}
        return found

    def pairs_kept(self, key: tuple[str, str | None], state: Any) -> list[dict[str, Any]] | None:
        held = self._pairs.get(key)
        return held[1] if held is not None and held[0] == state else None

    def keep_pairs(self, key: tuple[str, str | None], state: Any, items: list[dict[str, Any]]) -> None:
        self._pairs[key] = (state, items)

    def rows(self, folder: Path, run: dict[str, Any]) -> list[tuple[dict[str, Any], dict[str, Any]]]:
        """Every conversation of a run: the stored record, and what a call may say of it. What was
        said of a record that is still kept is not worked out again."""
        run_id = run["prove"]["run_id"]
        stored = self.stored_rows(folder, run["prove"])
        key = (tools.store_of(folder), run_id)
        with self._rows_lock:
            held = self._served.get(key)
        if held is not None and held[0] is stored:
            return held[1]
        said = {id(row): served for row, served in held[1]} if held is not None else {}
        pairs = [(row, said.get(id(row)) or self.row_record(run_id, row)) for row in stored]
        with self._rows_lock:
            self._served.pop(key, None)
            self._served[key] = (stored, pairs)
            while len(self._served) > self.ROWS_KEPT:
                del self._served[next(iter(self._served))]
        return pairs

    #: How many finished runs' rows are kept at once: a change's page reads two, its before and after.
    ROWS_KEPT = 4

    def stored_rows(self, folder: Path, entry: dict[str, Any]) -> list[dict[str, Any]]:
        """A run's stored conversations. A finished run's rows do not change, so the last few
        read are kept for as long as Prove lists the run the same way and the run's folder in
        the store holds the same files, unchanged: reading one conversation and then another of
        the same run reads the store once. One whose folder was changed by anything, in place or
        not, is read again, and a run still being written is read on from where it was
        (`growing_rows`)."""
        run_id = entry["run_id"]
        if entry.get("status") != "complete":
            return self.growing_rows(folder, run_id)
        key = (tools.store_of(folder), run_id)
        listed_as = (wire.dumps(entry), run_state(folder, run_id))
        with self._rows_lock:
            kept = self._rows_kept.get(key)
            if kept is not None and listed_as[1] is not None and kept[0] == listed_as:
                return kept[1]
            self._rows_kept.pop(key, None)
        rows = tools.rows(folder, run_id)
        if listed_as[1] is None or run_state(folder, run_id) != listed_as[1]:
            return rows                     # read while its files could not be told unchanged: not kept
        with self._rows_lock:
            self._rows_kept[key] = (listed_as, rows)
            while len(self._rows_kept) > self.ROWS_KEPT:
                del self._rows_kept[next(iter(self._rows_kept))]
        return rows

    def growing_rows(self, folder: Path, run_id: str) -> list[dict[str, Any]]:
        """The stored conversations of a run that is not finished. A look at one that is going on
        reads the conversations finished since the last look, and none when there are none: the
        files its conversations are in are only ever added to. When one of them is no longer as it
        was, the run is read whole again."""
        files_now = tools.run_files(folder, run_id)
        if files_now is None:
            return tools.rows(folder, run_id)
        key = (tools.store_of(folder), run_id)
        with self._growing_lock:            # looks at one moment read it once
            held = self._growing.pop(key, None)
            if held is not None and held[0] == files_now:
                rows = held[1]
            else:
                rows = None
                if held is not None and all(files_now.get(place) == state for place, state in held[0].items()):
                    try:
                        rows = tools.rows_since(folder, run_id, held[1])
                    except (KeyError, TypeError, ValueError):
                        rows = None         # a record that does not say which conversation it is
                if rows is None:
                    rows = tools.rows(folder, run_id)
            self._growing[key] = (files_now, rows)
            while len(self._growing) > self.ROWS_KEPT:
                del self._growing[next(iter(self._growing))]
        return rows


def step_counts(rows: list[dict[str, Any]]) -> list[dict[str, Any]] | None:
    """Per step, how many of these conversations reached it and how many ended there: counts of
    the run's rows, made from their stored steps and from nothing of Trace's. The
    step's name is the most common one at that place, ties broken by name; a model call's step
    is named by the agent it belongs to, as Trace names it (`tools.step_names`)."""
    spans = [tools.spans_of(row) for row in rows]
    lists = [tools.step_names(one, tools.steps_of(one) or []) for one in spans]
    held = [steps for steps in lists if steps]
    if not held:
        return None
    out = []
    for index in range(max(len(steps) for steps in held)):
        names: dict[str, int] = {}
        for steps in held:
            if len(steps) > index:
                name = steps[index]
                names[name] = names.get(name, 0) + 1
        out.append({"step": index, "name": sorted(names, key=lambda n: (-names[n], n))[0],
                    "reached": sum(1 for steps in held if len(steps) > index),
                    "ended_here": sum(1 for steps in held if len(steps) == index + 1)})
    return out


def expires(created_at: str) -> str:
    made = wire.parse_utc(created_at)
    assert made is not None
    return wire.utc(made + timedelta(hours=24))


def folder_state(folder: Path) -> tuple[Any, ...] | None:
    """What a run's folder in the store holds as it stands (`tools.settled_state`): two equal
    states are the same files, unchanged. `None` when that cannot be said: the folder cannot
    be read, or something in it was changed too lately for its times to vouch for it. A
    folder just written is waited for, for the moment that takes."""
    return tools.settled_state(folder, tools.SETTLE_WAIT_S)


def run_state(folder: Path, run_id: str) -> tuple[Any, ...] | None:
    """The state of one run's folder in the system's store."""
    return tools.settled_state(os.path.join(tools.store_of(folder), run_id), tools.SETTLE_WAIT_S)
