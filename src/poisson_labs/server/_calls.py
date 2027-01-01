"""The open calls of contract 1.1, as contract 1.3 has them. The open calls 1.2 adds are in
`_new` and its families.

Each function answers one call from the user's files and the tools' documents. Every number in
an answer is a tool's, carried as printed; the server's own numbers are counts of records, costs
and times. A call that reads writes nothing, but for two: the read of a system's setup changes,
which applies a citation that only moved, and the wording call. The wording call asks the
wording model model access picked to say a verdict's fixed lines in a sentence: the model on
this machine on every call, an API model only when the call asks for it (`ask`), since that
costs money. It keeps what an API model said under `wording/` in the lab's home, so it is paid
for once, and writes one line to `server.log` there when the model fails. The `mcp` client and
the pull request check's client (`action`) are given the tool's fixed lines and nothing else:
for them no model is called and nothing is written.
"""

from __future__ import annotations

import hashlib
import importlib
import json
import os
import re
import shutil
import threading
import types
from collections.abc import Callable, Collection
from datetime import timedelta
from decimal import Decimal
from functools import partial
from pathlib import Path
from typing import Any

from poisson_labs import __version__

from . import _approved as approved
from . import _contract as contract
from . import _edits as edits
from . import _files as files
from . import _imports as imports
from . import _jobs as jobs
from . import _lab as labs
from . import _map as maps
from . import _measured as measured
from . import _result as results
from . import _runner as runner
from . import _caps as caps
from . import _holds as holds
from . import _runs as runs
from . import _scoring as scoring
from . import _setup as setups
from . import _tools as tools
from . import _wire as wire
from ._approved import setup_digest

#: The five kinds of arm, each planned and run.
ARMS = runs.ARMS
PLAN_KINDS = ("smoke", "baseline", "compare")
#: Why a plan leaves a scenario out that its baseline never ran: `leaves_out[].outcome`, as
#: `poisson_labs.words` reads it. The server imports no words when it starts.
NOT_IN_BASELINE = "not_in_baseline"
#: The experiment kind contract 1.2 adds, which a plan is made for and this build does not run:
#: the plan is built and not ready.
EXPERIMENT = "experiment"
EXPERIMENT_FIELDS = ("arms", "max_mde", "question")
#: The kind fix plans add, planned and run by `poisson_labs.fix`, and its own request keys.
FIX = "fix"
FIX_FIELDS = ("failing_from", "base", "old_replicates")
#: The internal kind that records the keyless demo's two sides, planned and run by
#: `poisson_labs.demo_recording`, and its own request keys.
DEMO_RECORDING = "demo_recording"
DEMO_RECORDING_FIELDS = ("commit", "source_repo", "patch", "label", "replicates", "smoke", "pilot", "outcome")
#: The clients the kind is refused to, before any other check of the body.
DEMO_RECORDING_REFUSED = ("mcp", "action")
#: The longest `made_by_name`.
MADE_BY_NAME_MOST = 100
ASK_FIELDS = {"node": ("node", "change_kind"), "files": ("files",), "working_tree": ("since",),
              "pull_request": ("base", "head", "repo")}
TERMINAL = ("done", "stopped", "failed")
MAX_TIMINGS = 20


class Request:
    """One call, after its headers were checked."""

    def __init__(self, method: str, path: str, parts: list[str], query: dict[str, list[str]], headers: Any,
                 raw: bytes, client: str, key: str | None = None) -> None:
        self.method, self.path, self.parts, self.query = method, path, parts, query
        self.headers, self.raw, self.client, self.key = headers, raw, client, key
        #: The call, written one way however the request wrote its path: what an
        #: `Idempotency-Key` is held to.
        self.call = path
        self._body: Any = None
        self.digest: str | None = None

    def body(self) -> dict[str, Any]:
        """The body as a JSON object. No body is an empty one."""
        if self._body is None:
            if not self.raw.strip():
                self._body = {}
            else:
                try:
                    held = wire.plain(wire.loads_exact(self.raw.decode("utf-8")))
                except (ValueError, UnicodeDecodeError, RecursionError) as error:
                    raise wire.Refuse("bad_request", "body") from error
                if not isinstance(held, dict):
                    raise wire.Refuse("bad_request", "body")
                self._body = held
            self.digest = wire.sha256_hex(wire.canonical(self._body))
        return self._body

    def fields(self, allowed: tuple[str, ...], required: tuple[str, ...] = ()) -> dict[str, Any]:
        """The body, refused when it holds a field this version does not know: a field is never
        ignored silently."""
        held = self.body()
        if any(key not in allowed for key in held):
            raise wire.Refuse("unknown_field")
        if any(key not in held for key in required):
            raise wire.Refuse("bad_request", "missing_field")
        return held

    def one(self, name: str) -> str | None:
        values = self.query.get(name)
        if not values:
            return None
        if len(values) > 1:
            raise wire.Refuse("bad_request")
        return values[0]


class Text:
    """An answer that is not JSON: the published result format."""

    def __init__(self, text: str, type: str) -> None:
        self.text, self.type = text, type


# --- lists ----------------------------------------------------------------------------------------


def paged(lab: labs.Lab, req: Request, kind: str, items: list[dict[str, Any]], *, records: bool = True,
          more: dict[str, Any] | None = None, extra: dict[str, Any] | None = None) -> dict[str, Any]:
    """One page of a list. Records come newest first by `created_at`, then by
    `id`, and a cursor names the last one shown, so a record made during a walk is never shown
    twice. A list that holds no records pages by place."""
    limit_text, cursor = req.one("limit"), req.one("cursor")
    limit = 50
    if limit_text is not None:
        if not (limit_text.isascii() and limit_text.isdigit()) or not 1 <= int(limit_text) <= 200:
            raise wire.Refuse("bad_request", "limit")
        limit = int(limit_text)
    place = lab.read_cursor(req.path, cursor) if cursor is not None else None
    if records:
        def order(item: dict[str, Any]) -> tuple[str, str]:
            return (item.get("created_at") or "", item.get("id") or "")

        items = sorted(items, key=order, reverse=True)
        if place is not None:
            if not all(isinstance(p, str) for p in place):
                raise wire.Refuse("bad_request", "cursor")
            items = [i for i in items if order(i) < (place[0], place[1])]
    elif place is not None:
        if place[0] != "#" or not isinstance(place[1], int) or isinstance(place[1], bool) or place[1] < 0:
            raise wire.Refuse("bad_request", "cursor")
        items = items[place[1]:]
    shown, rest = items[:limit], items[limit:]
    # A list's item has the record keys and its own, and no
    # `schema`. The list's `kind` says what it is; the same record fetched alone has it first.
    cursor_of = shown[-1] if shown else None
    shown = [{key: held for key, held in item.items() if key != "schema"} if isinstance(item, dict) else item for item in shown]
    next_cursor = None
    if rest:
        if records:
            next_cursor = lab.new_cursor(req.path, [cursor_of.get("created_at") or "", cursor_of.get("id") or ""])
        else:
            next_cursor = lab.new_cursor(req.path, ["#", (place[1] if place else 0) + len(shown)])
    out = {"schema": "poisson.api.list/1", "tenant": wire.TENANT, "kind": kind, "items": shown, "limit": limit,
           "next_cursor": next_cursor, "more_on_cloud": more}
    out.update(extra or {})
    return out


# --- the service: health, contract, whoami, doctor, keys ------------------------------------------


def o1(lab: labs.Lab, req: Request) -> Any:
    if not lab.home_is_there():
        raise wire.Refuse("unavailable", "file_store")
    return 200, {"schema": "poisson.api.health/1", "ok": True, "started_at": lab.started_at}


def o2(lab: labs.Lab, req: Request) -> Any:
    return 200, contract.document(new.served())


def o3(lab: labs.Lab, req: Request) -> Any:
    scopes = wire.MCP_SCOPES if req.client == "mcp" else wire.SCOPES
    return 200, {"schema": "poisson.api.whoami/1", "tenant": wire.TENANT, "workspace": None, "signed_in": False,
                 "by": lab.by(), "scopes": list(scopes), "features": list(contract.FEATURES)}


def wording_model(lab: labs.Lab) -> Any:
    """The wording model model access picks for this machine, or `None`: when model access is
    not in this version, and when it finds no model."""
    del lab
    try:
        chooser = importlib.import_module("poisson_labs.model")
        return chooser.choose(environ=os.environ, state_dir=chat_state_folder())
    except Exception:  # noqa: BLE001 - with no model the tool's own lines stand
        return None


def chat_state_folder() -> Path:
    """Where model access keeps the developer's choice of model: `$XDG_STATE_HOME/poisson-labs`,
    or `~/.local/state/poisson-labs` when that variable is unset or not absolute. The chat and
    the dashboard word with the one choice."""
    given = os.environ.get("XDG_STATE_HOME") or ""
    base = Path(given) if os.path.isabs(given) else Path(os.path.expanduser("~")) / ".local" / "state"
    return base / "poisson-labs"


def word_request(comparison: dict[str, Any], lines: tuple[str, ...], told: Any = None) -> Any:
    """The wording call's request as model access takes it: a question, the tool's name, the
    fixed lines and the answer's rows as data, each row's label and its values, as the chat
    gives them. The tool's own document is not among them: every figure a model may repeat is
    in the lines, and a request holding the document is longer than a model is asked. With no
    model access in this version it is the same four things, loose."""
    del comparison
    rows = getattr(told, "rows", None) or ()
    held = {"question": "What does this comparison's verdict say?", "tool": "poisson-prove", "lines": lines,
            "fields": {str(row.label): [str(value) for value in row.values] for row in rows}}
    try:
        made = getattr(importlib.import_module("poisson_labs.model"), "WordRequest", None)
    except Exception:  # noqa: BLE001
        made = None
    return types.SimpleNamespace(**held) if made is None else made(**held)


def o4(lab: labs.Lab, req: Request) -> Any:
    def tool(name: str, version: str | None, ok: bool, problem: str) -> dict[str, Any]:
        return {"name": name, "version": version, "ok": ok, "problem": None if ok else problem}

    try:
        tools.library()
        has_library = True
    except wire.Refuse:
        has_library = False
    git = tools.git_version()
    model = wording_model(lab)
    return 200, {
        "schema": "poisson.api.doctor/1",
        "backend": {"name": "poisson-labs", "version": __version__},
        "contract": wire.CONTRACT,
        "tools": [
            tool("prove", tools.installed("poisson-prove"), tools.there(tools.PROVE) is not None, "not_found"),
            tool("trace", tools.installed("poisson-trace"), tools.there(tools.TRACE) is not None, "not_found"),
            tool("graph", tools.installed("poisson-graph"), has_library, "not_found"),
            tool("git", git, git is not None, "not_found"),
        ],
        "wording": None if model is None else {"model": str(getattr(model, "name", None)), "where": str(getattr(model, "where", None))},
    }


#: Whether the macOS keychain holds an item of this name; the one look-up is the files module's.
in_keychain = files.in_keychain


def key_report(folder: Path, setup: setups.Setup, names: list[str] | None = None) -> list[dict[str, Any]]:
    """The keys a run of this system needs, and where each was found: a file of the keys folder
    (`POISSON_LAB_KEYS_DIR`, a team container's), the shell, the folder's `.env`,
    the keychain. A key file is named first because it is the one the run is given. Never a
    value, and never a path. `names` are the variables a plan's own run needs (the `env` of each
    `[[hosts]]` row a model of the run is asked at); with none given, the model client's own."""
    if names is None:
        names = [setup.model_key] if setup.model_key is not None else []
    report = []
    for name in names:
        where = "file" if files.key_file(name) is not None else "shell" if os.environ.get(name) else "env_file" if setups.in_env_file(folder, name) else "keychain" if in_keychain(name) else None
        report.append({"name": name, "needed_for": "model", "found": where is not None, "where": where})
    return report


def hosts_held_back(lab: labs.Lab, folder: Path, setup: setups.Setup, name: str) -> dict[str, Any] | None:
    """What holds back a plan of a live run on a setup file with a `[[hosts]]` row that would
    send a key where no person has agreed it may go, or `None` when every such row is agreed:
    `{reason, sentence, next, names, hosts}`. The sentence names each variable and each
    address; `hosts` is the rows asked about, as `poisson approve` shows and sends them back."""
    asks = setups.hosts_unagreed(setup, setups.read_hosts_agreed(lab.home, folder))
    if not asks:
        return None
    step = f"poisson approve {name}"
    sentence = " ".join([*(setups.ask_sentence(ask) for ask in asks), setups.ASK_END.format(next=step)])
    return {"reason": "hosts_unagreed", "sentence": sentence, "next": step,
            "names": list(dict.fromkeys(ask["env"] for ask in asks)), "hosts": asks}


def hosts_lines(lab: labs.Lab, folder: Path, setup: setups.Setup) -> list[str]:
    """One line of a plan for each `[[hosts]]` row a person agreed may be sent a key: the
    variable, the address, and the day it was agreed."""
    return [setups.agreed_sentence(held) for held in setups.hosts_agreed_now(setup, setups.read_hosts_agreed(lab.home, folder))]


def live_lines(lab: labs.Lab, folder: Path, setup: setups.Setup, keys: list[dict[str, Any]], arms: Any = (None,)) -> list[str]:
    """The lines every plan of a live run says about its keys and its price: where an agreed row
    sends a key, the file and line one is read from, and the price the setup file gives when one
    of the models its sides (`arms`) call is priced from it."""
    priced = runs.file_price_line(folder, arms)
    return [*hosts_lines(lab, folder, setup), *key_lines(folder, keys), *([] if priced is None else [priced])]


def agreeing(given: Any, setup: setups.Setup) -> list[dict[str, str]]:
    """The rows an accept agrees to, each one a row of the text being accepted that asks. A
    row that is not one of them, or anything that is no row, is refused: an agreement is to
    what the file holds, and to nothing else."""
    if given is None:
        return []
    asks = setup.host_asks()
    if not isinstance(given, list):
        raise wire.Refuse("bad_request", "bad_value")
    rows = []
    for one in given:
        row = {key: one.get(key) for key in ("name", "url", "env")} if isinstance(one, dict) else None
        if row is None or row not in asks:
            raise wire.Refuse("bad_request", "bad_value")
        rows.append(row)
    return rows


def key_lines(folder: Path, keys: list[dict[str, Any]]) -> list[str]:
    """One line of a plan for each key its run reads from the system's `.env`: the variable, the
    file and the line the value stands on. Never the value."""
    lines = []
    for key in keys:
        at = setups.env_file_line(folder, key["name"]) if key.get("where") == "env_file" else None
        if at is not None:
            lines.append(runs.ENV_FILE_LINE.format(name=key["name"], line=at))
    return lines


def needed_keys(folder: Path, setup: setups.Setup) -> list[str]:
    """The variables a live run of this system's own tree needs a key in: the model client's own,
    then the one of its simulated customer's model and of each judge's. The client's alone for a
    setup file that does not load."""
    own = [setup.model_key] if setup.model_key is not None else []
    harness, _ = runs.load_harness(folder)
    try:
        return list(dict.fromkeys([*own, *(runs.live_keys(harness) if harness is not None else [])]))
    except Exception:  # noqa: BLE001 - a setup whose keys cannot be worked out needs the client's
        return own


def o5(lab: labs.Lab, req: Request) -> Any:
    """The keys list. Asked for a system (`?system=NAME`), it is that system's own report: every key
    a live run of its own tree needs, and what a plan made there finds for its run. Asked for none, it is one row for each key any system
    needs, and a key is called found only when every system that needs it finds it: a folder's
    `.env` is that folder's alone, so a key held there is not found for the system beside it."""
    asked = req.one("system")
    if asked is not None:
        _, folder = lab.system(asked)
        setup = setups.read(folder)
        return 200, {"schema": "poisson.api.keys/1", "keys": key_report(folder, setup, needed_keys(folder, setup)) if setup is not None else []}
    rows: dict[str, list[dict[str, Any]]] = {}
    for folder in lab.folders().values():
        setup = setups.read(folder)
        for key in key_report(folder, setup, needed_keys(folder, setup)) if setup is not None else []:
            rows.setdefault(key["name"], []).append(key)
    keys = []
    for held in rows.values():
        if all(key["found"] for key in held):
            # Where every system finds it. When they differ, one reads its own `.env` and
            # another the machine's place, which holds for both: that is the one named.
            places = list(dict.fromkeys(key["where"] for key in held))
            where = places[0] if len(places) == 1 else next((place for place in places if place != "env_file"), places[0])
            keys.append({**held[0], "found": True, "where": where})
        else:
            keys.append({**held[0], "found": False, "where": None})
    return 200, {"schema": "poisson.api.keys/1", "keys": keys}


# --- systems: list, read, register ----------------------------------------------------------------


def o6(lab: labs.Lab, req: Request) -> Any:
    return 200, paged(lab, req, "system", [lab.system_record(slug, folder) for slug, folder in lab.folders().items()])


def o7(lab: labs.Lab, req: Request, system: str) -> Any:
    return 200, lab.system_record(*lab.system(system))


def o8(lab: labs.Lab, req: Request) -> Any:
    data = req.fields(("dir", "demo"))
    if data.get("demo") is True:
        return lay_demo(lab, req, data.get("dir"))
    where = data.get("dir")
    if not isinstance(where, str) or not os.path.isabs(where) or "\x00" in where:
        raise wire.Refuse("bad_request", "dir")
    folder = Path(os.path.normpath(where))
    setup = setups.read(folder)
    held = lab.folders()
    for slug, known in held.items():
        if os.path.realpath(known) == os.path.realpath(folder):
            if req.client == runner.ACTION:
                runner.registered(lab, slug, known)          # a runner's checkout is cleaned
            hold_system_key(lab, req, slug, 200)
            return 200, lab.system_record(slug, known)
    # A folder with no poisson.toml yet is registered under its name made a slug, so
    # `poisson init` can propose its first file and accept it.
    if setup is None:
        if not folder.is_dir():
            raise wire.Refuse("bad_request", "dir")
        name: str | None = folder_slug(folder)
    else:
        name = setup.name
    if name is None:
        raise wire.Refuse("refused", "no_system_name")
    if name in held:
        raise wire.Refuse("refused", "name_taken")
    # Before the pointer: a folder registered here starts accepted by nobody, whatever record
    # its checkout brings. One the home already holds an acceptance for keeps it.
    if setups.read_setup_accepted(lab.home, folder) is setups.NOT_KEPT:
        setups.write_setup_accepted(lab.home, folder, None, None)
    files.write_pointer(lab.home, name, folder, lab.now().timestamp())
    if req.client == runner.ACTION:
        runner.registered(lab, name, folder)                 # a runner's checkout is cleaned
    hold_system_key(lab, req, name, 201)
    return 201, lab.system_record(name, folder)


def hold_system_key(lab: labs.Lab, req: Request, name: str, status: int) -> None:
    """A registration takes its key whether it made the system or found it there: the same key
    on another call is refused either way. A pointer holds a folder and nothing else, so this
    key is held while the server runs; a registration sent again after a restart answers the
    system that is there."""
    if req.key is not None:
        lab.keys[req.key] = {"digest": req.digest, "kind": "system", "name": name, "made": lab.clock(), "status": status,
                             "call": req.call}


def lay_demo(lab: labs.Lab, req: Request, where: Any) -> Any:
    """`POST /systems` with `{demo: true}`: the installed demo's repo is copied into a new folder
    named for its system inside `dir`, the folder the command runs in, made a git checkout with
    one commit, and registered as a system whose setup file is accepted as shipped. A folder
    already there that is this demo is used as it is, accepted only if the lab's home already
    says so; anything else there is refused, and nothing is written."""
    demos = importlib.import_module("poisson_labs.demo")
    installed = demos.installed()
    if installed is None:
        raise wire.Refuse("unavailable", "demo_missing")
    if not isinstance(where, str) or not os.path.isabs(where) or "\x00" in where:
        raise wire.Refuse("bad_request", "dir")

    def registration(folder: Path) -> None:
        setup = lab.setup_of(folder)
        at = lab.stamp()
        lab.keep_registration(folder, None, setup_sha256=setup.sha256, accepted=at)
        # And that this lab laid the folder: `poisson demo` starts a run unasked in no other.
        setups.write_setup_accepted(lab.home, folder, setup.sha256, at, demo=installed.version)
        # The demo's file is accepted as shipped, so the lay keeps what an accept keeps: the
        # text as accepted, and the evidence each decision was accepted on. Without that basis
        # every value the file's author chose reads as never accepted, and counts as a change
        # the file is behind.
        setups.write_accepted(folder, setup.data)
        lab.move_basis(folder, None)

    try:
        found, folder, made = demos.lay(Path(os.path.normpath(where)), registration=registration)
    except demos.NotLaid as refused:
        if refused.reason == "demo_missing":
            raise wire.Refuse("unavailable", "demo_missing") from refused
        if refused.reason == "git_missing":
            raise wire.Refuse("unavailable", "git_missing", sentence=refused.sentence) from refused
        raise wire.Refuse("refused", "demo_folder_taken" if refused.reason == "taken" else "demo_not_laid",
                          sentence=refused.sentence) from refused
    if made:
        # A copy laid now starts clean. A plan made on an earlier copy, since deleted, that
        # nobody started is no plan of this one, and is not left waiting on it.
        for waiting in [name for name, kept in lab.plans.items()
                        if kept["plan"].get("system") == found.system and kept["plan"].get("job") is None
                        and kept["plan"].get("replaced_by") is None]:
            lab.drop_plan(waiting)
    held = lab.folders()
    for slug, known in held.items():
        if os.path.realpath(known) == os.path.realpath(folder):
            if made:
                # Laid again where an earlier copy was deleted: the pointer's time says when this
                # copy began, so its first baseline is told from the deleted copy's.
                files.write_pointer(lab.home, slug, known, lab.now().timestamp())
            hold_system_key(lab, req, slug, 200)
            return 200, lab.system_record(slug, known)
    name = found.system
    if name in held and (not made or held[name].is_dir()):
        if made:
            shutil.rmtree(folder, ignore_errors=True)
        which = demos.other_version(held[name])
        raise wire.Refuse("refused", "name_taken", sentence=demos.NOT_LAID_AGAIN.format(which=which) if which is not None else None)
    # A folder that was there already and that the home holds nothing about was laid somewhere
    # else: its own record of an acceptance is not read, as for any folder registered here.
    if not made and setups.read_setup_accepted(lab.home, folder) is setups.NOT_KEPT:
        setups.write_setup_accepted(lab.home, folder, None, None)
    # A name whose folder is gone was an earlier copy of the demo, since deleted: the name goes
    # to the copy laid now.
    files.write_pointer(lab.home, name, folder, lab.now().timestamp())
    hold_system_key(lab, req, name, 201)
    return 201, lab.system_record(name, folder)


def folder_slug(folder: Path) -> str | None:
    """The folder's name made a slug, the name a system takes before its file names one."""
    made = "-".join(part for part in re.split(r"[^a-z0-9]+", folder.name.lower()) if part)
    return made if made and wire.SLUG.match(made) else None


# --- setup: the file, its check, proposals, changes, sending --------------------------------------


def setup_document(lab: labs.Lab, slug: str, folder: Path) -> dict[str, Any]:
    """A system's setup file as it stands (`text`, `sha256`), and what the lab's home holds of
    a person's accept of it: when (`accepted_at`) and of which file (`accepted_sha256`, the
    digest of the bytes accepted). The file as it stands is the accepted one only when the two
    digests are equal. A client that asks whether the file was accepted reads it here, and
    never in the checkout, whose own records a repository can bring with it."""
    setup = lab.setup_of(folder)
    behind = lab.behind(slug, folder)
    record = lab.registration(folder)
    accepted_at = setups.accepted_at(record)
    digest = record.get("setup_sha256") if record is not None and accepted_at is not None else None
    return {"schema": "poisson.api.setup/1", "text": setup.text, "sha256": setup.sha256, "parsed": setup.parsed(),
            "problems": setup.problems(slug), "accepted_at": accepted_at,
            "accepted_sha256": digest if isinstance(digest, str) else None,
            "checked_at": None if behind is None else lab.stamp(), "behind": behind}


def o9(lab: labs.Lab, req: Request, system: str) -> Any:
    # A folder with no poisson.toml answers 404 `not_found`, `no_setup`.
    return 200, setup_document(lab, *lab.system(system))


def o10(lab: labs.Lab, req: Request) -> Any:
    data = req.fields(("system", "text"), ("system", "text"))
    if not isinstance(data["system"], str) or not isinstance(data["text"], str):
        raise wire.Refuse("bad_request", "bad_value")
    folder: Path | None
    try:
        slug, folder = lab.system(data["system"])
    except wire.Refuse as refused:
        # A coding agent checks a folder's file before the folder is a system. A name
        # no system has yet is the name the text is checked against.
        if refused.error != "not_found" or not wire.SLUG.match(data["system"]):
            raise
        slug, folder = data["system"], None
    # A scenario's `files` patterns are matched against the folder's files; a name that is no
    # system yet has no folder, and its patterns are not matched.
    held = setups.folder_files(folder) if folder is not None else None
    return 200, {"schema": "poisson.api.setup_check/1",
                 "problems": setups.Setup(data["text"].encode("utf-8")).checked(slug, folder=folder, folder_files=held)}


def by_name(data: dict[str, Any]) -> str | None:
    name = data.get("by")
    if name is not None and not isinstance(name, str):
        raise wire.Refuse("bad_request", "bad_value")
    return name or None


def engine_job(lab: labs.Lab, req: Request, kind: str, slug: str | None, asks: Any, by: str | None, *,
               name: str | None = None) -> dict[str, Any]:
    """A job with no plan and no cap: a `propose` or `import` job, which calls an engine that is
    another module's, and the jobs the calls of contract 1.2 start (`_new`), each under
    the name its family gives it. `asks` is what the job was asked, kept for its runner."""
    lab.worker.takes_jobs()
    name = lab.next_name(slug, kind) if name is None else name
    stamp = lab.stamp()
    record = lab.record("poisson.api.job/1", wire.new_id("job", lab.clock()), name, stamp, lab.by(by, req.client))
    record.update(system=slug, kind=kind, status="queued",
                  started={"by": record["by"], "client": req.client, "trigger": "ci" if req.client == "action" else "manual",
                           "plan": None, "at": stamp},
                  started_at=None, ended_at=None,
                  progress={"episodes_done": None, "episodes_total": None, "spent_usd": None, "cap_usd": None,
                            "failed_not_agent": None, "eta_s": None},
                  result=None, stop_reason=None, queued_behind=None, where="this_machine", record=None)
    lab.jobs[name] = {"job": record, "plan": None, "runs": [], "comparison": None, "idempotency_key": req.key,
                      "body_sha256": req.digest, "call": req.call, "asks": asks}
    lab.save_job(name)
    if req.key is not None:
        lab.keys[req.key] = {"digest": req.digest, "kind": "job", "name": name, "made": lab.clock(), "call": req.call}
    lab.worker.submit(name)
    return job_served(lab, name)


def o11(lab: labs.Lab, req: Request, system: str) -> Any:
    data = req.fields(("by",))
    slug, folder = lab.system(system)
    # A folder with no poisson.toml yet is what a proposal is for.
    return 202, engine_job(lab, req, "propose", slug, str(folder), by_name(data))


SHA256_HEX = re.compile(r"[0-9a-f]{64}")


def invalid_setup_sentence(problem: dict[str, Any]) -> str:
    """The refusal of a setup text, with the first thing wrong with it: the check's own
    sentence, which holds no value of the file's, and its line where it has one. So a client
    that shows only the refusal still says why."""
    said = str(problem.get("sentence") or "").strip()
    line = problem.get("line")
    at = f" Line {line}:" if isinstance(line, int) and not isinstance(line, bool) else ""
    return f"{wire.SENTENCES[('bad_request', 'invalid_setup')]}{at} {said}".rstrip()


def o12(lab: labs.Lab, req: Request, system: str) -> Any:
    data = req.fields(("text", "by", "agreed_hosts", "setup_sha256"), ("text",))
    slug, folder = lab.system(system)
    if not isinstance(data["text"], str):
        raise wire.Refuse("bad_request", "bad_value")
    by = by_name(data)
    new = setups.Setup(data["text"].encode("utf-8"))
    # An accept may name the file it is for, by the digest of its bytes: the file a plan was
    # made from, which a person was shown. It is then an accept of that file as it stands and
    # of nothing else. A file that has changed since, or a text that is not that file, is
    # refused before anything is checked, written or agreed.
    meant = data.get("setup_sha256")
    if meant is not None:
        if not isinstance(meant, str) or not SHA256_HEX.fullmatch(meant):
            raise wire.Refuse("bad_request", "bad_value")
        if setup_digest(folder) != meant or new.sha256 != meant:
            raise wire.Refuse("refused", "setup_changed")
    # The loader check the setup check runs: a file the harness's loader refuses would fail to
    # load for every run, so it is not accepted.
    wrong = new.checked(slug, folder=folder)
    if wrong:
        raise wire.Refuse("bad_request", "invalid_setup", sentence=invalid_setup_sentence(wrong[0]))
    # The `[[hosts]]` rows the person agrees may be sent a key, each a row of this text.
    agreed = agreeing(data.get("agreed_hosts"), new)
    try:
        record = lab.registration(folder)
    except wire.Refuse as refused:
        if refused.reason != "record_damaged":
            raise
        # An accept is what replaces a record that cannot be read.
        record = setups.with_setup_accepted(None, setups.read_setup_accepted(lab.home, folder))
    # An accept that only agrees to rows of a file already accepted as it stands changes
    # nothing in the checkout: the agreement is the home's to keep, so it is kept also where
    # the checkout cannot be written (a team container's, mounted for reading).
    as_it_stands = setup_digest(folder) == new.sha256
    stands = bool(agreed) and as_it_stands and not setups.is_unaccepted(new, record)
    if not stands and files.lab_folder_is_own(folder):
        files.write_atomic(folder / files.SETUP_NAME, new.data)
        lab.keep_registration(folder, setups.read_registration_or_none(folder), setup_sha256=new.sha256, accepted=lab.stamp())
        # After the file's rename: the accepted text, and every decision key's basis.
        setups.write_accepted(folder, new.data)
        lab.move_basis(folder, None)
    elif not stands and as_it_stands:
        # The file as it stands, accepted where `.poisson/lab/` is not the lab's to write (a
        # team container's checkout): nothing of the checkout changes, and the acceptance is
        # the home's to keep, which is where it is read.
        setups.write_setup_accepted(lab.home, folder, new.sha256, lab.stamp())
    elif not stands:
        raise wire.Refuse("refused", "lab_folder_not_own")
    if agreed:
        # Kept in the lab's home, beside what still stands for this text's rows.
        stands = setups.hosts_agreed_now(new, setups.read_hosts_agreed(lab.home, folder))
        at = lab.stamp()
        fresh = [{**row, "at": at, "by": by} for row in agreed if not any(setups._same_row(row, held) for held in stands)]
        setups.write_hosts_agreed(lab.home, folder, [*stands, *fresh])
    return 200, setup_document(lab, slug, folder)


def o13(lab: labs.Lab, req: Request, system: str) -> Any:
    slug, folder = lab.system(system)
    found = lab.drift(slug, folder, write=True)
    pending, applied = found if found is not None else ([], [])
    items = [lab.change_record(c) for c in pending if not c.get("skipped")]
    return 200, paged(lab, req, "setup_change", items, extra={"applied": [lab.change_record(c) for c in applied]})


def pending_change(lab: labs.Lab, slug: str, folder: Path, key: str) -> dict[str, Any]:
    found = lab.drift(slug, folder, write=False)
    for change in found[0] if found is not None else []:
        if key in (change["id"], change["name"]):
            return change
    raise wire.Refuse("not_found")


#: What an accept of one change says when the file is not the one the change was shown against.
CHANGE_FILE_MOVED = "poisson.toml has changed since this change was shown. Look at the pending changes again."
#: What it says when no person has accepted the file the change would be written into.
CHANGE_FILE_UNACCEPTED = ("poisson.toml has not been accepted by a person as it stands, so a change to it cannot be accepted on "
                          "its own. Accept the file first, with poisson approve.")
#: What it says when the send setting cannot be written into the file with the rest of it left as it reads.
SETTING_NOT_PLACED = ("Poisson could not write this setting into poisson.toml as the file stands, so nothing was written. "
                      "Set send under [cloud] in the file by hand.")


def waiting_approve(lab: labs.Lab, slug: str) -> str | None:
    """The approve command of the system's newest plan that waits on its setup file's
    acceptance, or `None` when no plan waits on it."""
    waiting = [held["plan"] for held in list(lab.plans.values())
               if held["plan"].get("system") == slug and held["plan"].get("job") is None and held["plan"].get("replaced_by") is None
               and (held["plan"].get("not_ready") or {}).get("reason") == "setup_unaccepted"]
    if not waiting:
        return None
    newest = max(waiting, key=lambda plan: (str(plan.get("created_at") or ""), str(plan.get("id") or "")))
    command = (newest.get("approve_with") or {}).get("command")
    return command if isinstance(command, str) else None


def o14(lab: labs.Lab, req: Request, system: str, change: str) -> Any:
    data = req.fields(("by", "setup_sha256", "must_be_refused"))
    slug, folder = lab.system(system)
    by = by_name(data)                                   # read here: a name it cannot use is refused before a write
    # An accept may name the file the change was shown against, by the digest of its bytes. A
    # file that has changed since is refused before anything is written, as the setup PUT
    # refuses it.
    meant = data.get("setup_sha256")
    if meant is not None and (not isinstance(meant, str) or not SHA256_HEX.fullmatch(meant)):
        raise wire.Refuse("bad_request", "bad_value")
    if meant is not None and setup_digest(folder) != meant:
        raise wire.Refuse("refused", "setup_changed", sentence=CHANGE_FILE_MOVED)
    held = pending_change(lab, slug, folder, change)
    setup = lab.setup_of(folder)
    # One change is accepted into a file a person has accepted, and only then: the accept
    # stamps the file it writes, so the file before the change has to be the one the lab's
    # home holds as accepted. A file never accepted here, or changed since, is accepted whole
    # first, where a person is shown all of it.
    try:
        accepted = lab.registration(folder)
    except wire.Refuse:
        accepted = None
    if accepted is None or setups.accepted_at(accepted) is None or accepted.get("setup_sha256") != setup.sha256:
        raise wire.Refuse("refused", "setup_unaccepted", sentence=CHANGE_FILE_UNACCEPTED, next=waiting_approve(lab, slug))
    if held.get("hunk") is None:
        raise wire.Refuse("refused", "not_placed")       # it can only be skipped
    after = setups.apply_hunk(setup.text, held["hunk"]) if setup.text is not None else None
    if after is None:
        raise wire.Refuse("refused", "stale")
    # The customers this change adds that the person said must be refused: their rules are
    # written with the change, so no run ever reads the one without the other. The field may be left
    # out; given, it is a list, and null is no list.
    if "must_be_refused" in data:
        refused = data["must_be_refused"]
        from poisson_labs.setup import _must_refuse as must_refuse

        named = isinstance(refused, list) and all(isinstance(one, str) for one in refused)
        after = must_refuse.begun(after, refused) if named else None
        if after is None:
            raise wire.Refuse("bad_request", "bad_value")
    record = setups.read_registration(folder)
    if not files.lab_folder_is_own(folder):
        raise wire.Refuse("refused", "lab_folder_not_own")
    written = after.encode("utf-8")
    wrong = setups.Setup(written).checked(slug, folder=folder)
    if wrong:                                            # as the setup PUT refuses such a file
        raise wire.Refuse("bad_request", "invalid_setup", sentence=invalid_setup_sentence(wrong[0]))
    files.write_atomic(folder / files.SETUP_NAME, written)
    lab.keep_registration(folder, record, setup_sha256=wire.sha256_hex(written), accepted=lab.stamp())
    setups.write_accepted(folder, written, only_if_kept=True)
    lab.move_basis(folder, [held["key"]])
    if held.get("skipped"):
        setups.write_skipped(folder, [e for e in setups.read_skipped(folder) if e.get("change") != held["id"]])
    held = {**held, "by": lab.by(by)}
    return 200, lab.change_record(held, status="accepted")


def o15(lab: labs.Lab, req: Request, system: str, change: str) -> Any:
    data = req.fields(("by",))
    slug, folder = lab.system(system)
    held = pending_change(lab, slug, folder, change)
    entry = {"change": held["id"], "hunk_sha256": setups.hunk_digest(held["hunk"]), "skipped_at": lab.stamp(), "by": by_name(data)}
    setups.write_skipped(folder, [e for e in setups.read_skipped(folder) if e.get("change") != held["id"]] + [entry])
    held = {**held, "by": lab.by(by_name(data))}
    return 200, lab.change_record(held, status="skipped")


def send_document(setup: setups.Setup) -> dict[str, Any]:
    return {"schema": "poisson.api.send/1", **setup.cloud}


def o16(lab: labs.Lab, req: Request, system: str) -> Any:
    _, folder = lab.system(system)
    return 200, send_document(lab.setup_of(folder))


def o17(lab: labs.Lab, req: Request, system: str) -> Any:
    data = req.fields(("send", "tool_names", "key_env", "by"), ("send",))
    if "key_env" in data and "tool_names" not in data:
        raise wire.Refuse("bad_request", "missing_field")
    slug, folder = lab.system(system)
    send, key_env = data["send"], data.get("key_env")
    if not isinstance(send, bool) or data.get("tool_names", "clear") not in ("clear", "keyed") or not (key_env is None or setups.is_variable(key_env)):
        raise wire.Refuse("bad_request", "bad_value")
    # A body that says nothing of how names are written leaves that as the file has it at this moment.
    wanted = {"send": send} | ({"tool_names": data["tool_names"], "key_env": key_env} if "tool_names" in data else {})
    by = by_name(data)
    if by is not None and len(by) > setups.CONSENT_TEXT_LIMIT:
        raise wire.Refuse("bad_request", "bad_value")       # its consent line would be in no record
    setup = lab.setup_of(folder)
    if setup.text is None or setup.table is None:
        raise wire.Refuse("bad_request", "invalid_setup")
    changed = setup.cloud["send"] != send
    text = setups.edit_cloud(setup.text, wanted)
    if text is None:
        raise wire.Refuse("refused", "not_placed", sentence=SETTING_NOT_PLACED)
    # The registration's digest follows this write, and never the accept time, so a
    # send toggle does not make the file read as changed since it was accepted. It follows only
    # a file that was as accepted before the write: an edit nobody accepted is never taken in.
    try:
        record = lab.registration(folder)
    except wire.Refuse:
        record = None           # a record that cannot be read is left as it is
    follows = text != setup.text and record is not None and record.get("setup_sha256") == setup.sha256
    if (changed or follows) and not files.lab_folder_is_own(folder):
        raise wire.Refuse("refused", "lab_folder_not_own")
    if text != setup.text:
        if setup_digest(folder) != setup.sha256:
            return o17(lab, req, system)        # an editor or a checkout wrote the file since it was read
        written = text.encode("utf-8")
        files.write_atomic(folder / files.SETUP_NAME, written)
        approved.follow_setup(lab, slug, setup.sha256, wire.sha256_hex(written))
        if follows:
            lab.keep_registration(folder, setups.read_registration_or_none(folder), setup_sha256=wire.sha256_hex(written))
            setups.write_accepted(folder, written, only_if_kept=True)
    if changed:
        setups.append_consent(folder, {"schema": setups.CONSENT_SCHEMA, "install": lab.install, "system_ids": [slug],
                                       "switch": "send", "value": send, "at": lab.stamp(),
                                       "format": setups.RESULT_FORMAT, "by": by})
    return 200, send_document(lab.setup_of(folder))


# --- the map and downstream -----------------------------------------------------------------------


def o18(lab: labs.Lab, req: Request, system: str) -> Any:
    slug, folder = lab.system(system)
    return 200, maps.document(lab, slug, folder)


def o19(lab: labs.Lab, req: Request, system: str) -> Any:
    data = req.fields(("ask", "node", "change_kind", "files", "since", "base", "head", "repo", "brief"), ("ask",))
    slug, folder = lab.system(system)
    setup = lab.setup_of(folder)
    kind = data["ask"]
    if not isinstance(kind, str) or kind not in ASK_FIELDS:
        raise wire.Refuse("bad_request", "bad_value")
    for other, own in ASK_FIELDS.items():
        if other != kind and any(key in data for key in own):
            raise wire.Refuse("bad_request", "wrong_field")
    brief = data.get("brief", False)
    if not isinstance(brief, bool):
        raise wire.Refuse("bad_request", "bad_value")
    dwn1, _ = tools.library()

    def text(name: str) -> str | None:
        value = data.get(name)
        if value is not None and (not isinstance(value, str) or not value.isprintable()):
            raise wire.Refuse("bad_request", "bad_value")
        return value

    if kind == "node":
        node = text("node")
        if node is None:
            raise wire.Refuse("bad_request", "missing_field")
        if not 1 <= len(node) <= 200:
            raise wire.Refuse("bad_request", "bad_value")
        ask = dwn1.AskNode(name=node, change_kind=text("change_kind"))
    elif kind == "files":
        given = data.get("files")
        if not isinstance(given, list) or not given:
            raise wire.Refuse("bad_request", "missing_field" if given is None else "bad_value")
        paths, pairs = [], []
        for entry in given:
            if isinstance(entry, str) and entry and entry.isprintable():
                # A relative path is read against the system's folder, never the server's own.
                paths.append(entry if os.path.isabs(entry) else os.path.normpath(os.path.join(folder, entry)))
            elif isinstance(entry, dict) and set(entry) == {"repo", "path"} and all(isinstance(v, str) and v for v in entry.values()):
                pairs.append((entry["repo"], entry["path"]))
            else:
                raise wire.Refuse("bad_request", "bad_value")
        ask = dwn1.AskFiles(paths=tuple(paths), repo_paths=tuple(pairs))
    elif kind == "working_tree":
        ask = dwn1.AskWorkingTree(since=text("since"))
    else:
        ask = dwn1.AskPullRequest(repo=text("repo"), base=text("base"), head=text("head"))

    call = tools.downstream_call(folder, lab.registration(folder), ask, lab.core_changed_at(folder, setup))
    ran = tools.ran_line(call)
    answer = tools.ask_downstream(call)
    envelope = wire.loads_exact(dwn1.to_json(answer))
    if not isinstance(envelope, dict):
        raise wire.Refuse("unavailable", "tool_failed")
    if brief:
        envelope = {key: held for key, held in envelope.items() if key not in ("map", "walk")}
    receipt = envelope.get("receipt")
    own = str(receipt.get("id")) if isinstance(receipt, dict) and receipt.get("id") is not None else wire.sha256_hex(wire.dumps(envelope).encode())
    record = lab.record("poisson.api.downstream/1", wire.derived_id(lab.install, "dwn", own), None, lab.stamp())
    lab.answers[record["id"]] = {"receipt": receipt, "created_at": record["created_at"]}
    return 200, {**record, "ran": ran, "downstream": envelope}


# --- plans: make, list, read, revise, start -------------------------------------------------------


def make_plan(lab: labs.Lab, req: Request, slug: str, folder: Path, spec: dict[str, Any]) -> dict[str, Any]:
    """Build a plan and start nothing. What it could see is Prove's own `sweep`
    document from a dry run of the job's own spec; the estimate is that document's
    `cost.total_usd`, and the cap is the cap as sent."""
    kind = spec.get("kind")
    if kind == "onboard":
        raise wire.Refuse("not_in_this_version")
    if kind not in PLAN_KINDS and kind not in (EXPERIMENT, FIX, DEMO_RECORDING, PIN):
        raise wire.Refuse("bad_request", "unknown_kind")
    # `pin_of` is a pin plan's alone.
    if kind != PIN and spec.get("pin_of") is not None:
        raise wire.Refuse("bad_request", "wrong_field")
    # The keys of an experiment are an experiment's alone, and a fix check's its own:
    # `max_mde` is both kinds', and a demo recording's too.
    if kind != EXPERIMENT and any(spec.get(key) is not None for key in EXPERIMENT_FIELDS
                                  if not (kind in (FIX, DEMO_RECORDING) and key == "max_mde")):
        raise wire.Refuse("bad_request", "wrong_field")
    if kind != FIX and any(spec.get(key) is not None for key in FIX_FIELDS):
        raise wire.Refuse("bad_request", "wrong_field")
    # `replicates` is a demo recording's, and a baseline's too: the size a new baseline is run at
    # when a fix plan finds the one it has too short to pair with.
    if kind != DEMO_RECORDING and any(spec.get(key) is not None for key in DEMO_RECORDING_FIELDS
                                      if not (kind == "baseline" and key == "replicates")):
        raise wire.Refuse("bad_request", "wrong_field")
    # `preview`: the plan is worked out and answered and nothing of it is kept, so that a page
    # can say what a run would be before anyone asks for its plan. A smoke's, a baseline's and
    # a comparison's alone.
    preview = spec.get("preview")
    if preview is not None and not isinstance(preview, bool):
        raise wire.Refuse("bad_request", "bad_value")
    if preview and kind not in PLAN_KINDS:
        raise wire.Refuse("bad_request", "wrong_field")
    asked_replicates = spec.get("replicates") if kind == "baseline" else None
    if asked_replicates is not None and not (isinstance(asked_replicates, int) and not isinstance(asked_replicates, bool)
                                             and asked_replicates >= 1):
        raise wire.Refuse("bad_request", "bad_value")
    # `made_by_name`: the declared name of the program that made the
    # plan, kept and answered as data. It never enters a result record.
    made_by_name = spec.get("made_by_name")
    if made_by_name is not None and not (isinstance(made_by_name, str) and 1 <= len(made_by_name) <= MADE_BY_NAME_MOST
                                         and made_by_name.isprintable()):
        raise wire.Refuse("bad_request", "made_by_name")
    where = spec.get("where") or "this_machine"
    if where in ("hosted", "cheapest"):
        raise wire.CloudFeature("hosted_compute")
    if where not in ("this_machine", "own_cloud"):
        raise wire.Refuse("bad_request", "where")
    setup = lab.setup_of(folder)

    arm = spec.get("arm")
    if kind == "compare":
        if arm is None:
            arm = {}
        if not isinstance(arm, dict):
            raise wire.Refuse("bad_request", "unknown_arm")
        # `commit` is the plan's own to work out: one sent back from an older plan is not read.
        if any(key not in ("kind", "ref", "model", "commit") for key in arm):
            raise wire.Refuse("unknown_field")
        arm = {"kind": arm.get("kind", "working_tree"), "ref": arm.get("ref"), "model": arm.get("model")}
        if arm["kind"] not in ARMS:
            raise wire.Refuse("bad_request", "unknown_arm")
        if any(arm[key] is not None and not isinstance(arm[key], str) for key in ("ref", "model")):
            raise wire.Refuse("bad_request", "bad_value")
    elif kind == "smoke" and arm is not None:
        # A smoke measures a side before its plan is priced, so it runs on that side's own agent
        # model: an arm that names a model, and no other.
        if not isinstance(arm, dict) or arm.get("kind") not in ("model", "local") or any(key not in ("kind", "model") for key in arm):
            raise wire.Refuse("bad_request", "wrong_field")
        if not isinstance(arm.get("model"), str) or not arm["model"]:
            raise wire.Refuse("bad_request", "bad_value")
        arm = {"kind": arm["kind"], "ref": None, "model": arm["model"]}
    elif arm is not None:
        raise wire.Refuse("bad_request", "wrong_field" if kind in (EXPERIMENT, FIX, DEMO_RECORDING) else "bad_value")

    # `record` asks that the run be recorded, `recording` names the job whose
    # tapes a `replay` arm plays. Both are a run's own, and an experiment's plan takes neither.
    to_record, recording = spec.get("record"), spec.get("recording")
    if (to_record is not None or recording is not None) and kind == EXPERIMENT:
        raise wire.Refuse("bad_request", "wrong_field")
    if not (to_record is None or isinstance(to_record, bool)) or not (recording is None or isinstance(recording, str)):
        raise wire.Refuse("bad_request", "bad_value")
    scenarios = spec.get("scenarios")
    if scenarios is not None and (not isinstance(scenarios, list) or not all(isinstance(s, str) for s in scenarios)):
        raise wire.Refuse("bad_request", "bad_value")
    from_node = spec.get("from_node")
    if from_node is not None and not isinstance(from_node, str):
        raise wire.Refuse("bad_request", "bad_value")
    # `all` is a comparison's, every scenario whatever the change
    # reaches. It is a question of the request, and the plan answers it in `covers`.
    every = spec.get("all")
    if every is not None and not isinstance(every, bool):
        raise wire.Refuse("bad_request", "bad_value")
    if every and kind != "compare":
        raise wire.Refuse("bad_request", "wrong_field")
    if kind == PIN:
        # The pin plan. Nothing starts.
        return importlib.import_module("poisson_labs.server._pinjob").make_plan(lab, req, slug, folder, spec)  # type: ignore[no-any-return]
    if kind == DEMO_RECORDING:
        # The plan is `poisson_labs.demo_recording`'s to work out. Nothing starts.
        return importlib.import_module("poisson_labs.demo_recording").make_plan(lab, req, slug, folder, spec)  # type: ignore[no-any-return]
    if kind == FIX:
        # The fix plan is `poisson_labs.fix`'s to work out. Nothing starts.
        return importlib.import_module("poisson_labs.fix").make_plan(lab, req, slug, folder, spec)  # type: ignore[no-any-return]
    if kind == EXPERIMENT:
        # The experiment plan is `poisson_labs.experiment`'s to work out. Nothing starts.
        return importlib.import_module("poisson_labs.experiment").make_plan(lab, req, slug, folder, spec)  # type: ignore[no-any-return]
    # The cap as sent, else the file's: `[cap] usd` as typed; `[sweep] cap_usd` is no cap.
    # A cap that is sent is an amount, or the request is refused. With none sent and none in the
    # file the plan has no cap: it is still built and priced, and it is not ready, `no_cap`.
    # A coding agent's is held to the file's.
    if "cap_usd" in spec and not wire.is_money(spec["cap_usd"]):
        raise wire.Refuse("bad_request", "cap_usd")
    cap, cap_from, held_to = caps.settle(req.client, spec.get("cap_usd"), setup.cap_usd)
    setup_state, setup_sentence = setup_held_back(lab, slug, folder, setup, cap)
    # A scenario the setup does not declare: no plan, of any kind. A
    # file that cannot be read declares none, and says nothing about the scenarios asked for:
    # its plan is not ready for the file itself.
    unknown = setup.table is not None and any(s not in setup.scenarios for s in scenarios or [])
    if unknown:
        raise wire.Refuse("bad_request", "unknown_scenario")

    # A plan covers what it names, else every scenario. A comparison asked with `all` false covers
    # the scenarios the downstream layer's answer for the working tree reaches or does not know;
    # an answer that is not the whole answer covers every scenario, since "not known" is never
    # "nothing". The answer is of the working tree's own edits: a comparison of a commit or of
    # another model is of another change, whose reach was not asked.
    whole, outcomes, seen = False, None, None
    if kind == "compare" and arm["kind"] == "working_tree":
        tools.overlook(folder)          # a store that an earlier version left is none of those edits
        whole, outcomes, seen = reach(lab, folder)
    smaller = kind == "compare" and scenarios is None and every is False
    if scenarios is not None:
        covers = list(scenarios)
    elif smaller and whole and outcomes is not None:
        covers = [s for s in setup.scenarios if outcomes.get(s, "unknown") != "not_seen"]
    else:
        covers = list(setup.scenarios)
    # A comparison that names no scenario, and was not asked for every one, is of those its
    # baseline ran, where the baseline ran some of them: one it never ran (`fresh`) has nothing to
    # be compared with. It is left out, and the plan says which it is and why. Asked for by name or
    # with `all`, it is planned, and the plan asks for a new baseline.
    baseline = lab.baseline_job(slug)
    held_scenarios = baseline_scenarios(lab, baseline) if kind == "compare" and baseline is not None else None
    fresh: list[str] = []
    if scenarios is None and not every and held_scenarios is not None and any(s in held_scenarios for s in covers):
        fresh = [s for s in covers if s not in held_scenarios]
        covers = [s for s in covers if s not in fresh]
    # Where every scenario is asked for and the answer is not whole, none is left out for its reach,
    # and there is no smaller comparison to offer.
    not_seen = seen([s for s in setup.scenarios if s not in fresh]) if seen is not None and (scenarios is not None or whole) else None
    # What the sweep runs: the plan's own choice, or what the comparison covers when it chose.
    picked = covers if fresh or (smaller and whole) else scenarios
    # A demo system's one conversation at setup is the one its manifest names.
    # A demo folder whose tree is the person's own edit is run live when its keys are found.
    live = runs.live_edit(folder, arm["kind"] if kind == "compare" or (kind == "smoke" and arm is not None) else None,
                          lambda name: key_report(folder, setup, [name])[0]["found"])
    one = jobs.demo_smoke(folder, kind, scenarios, live=live)
    if one is not None and one in setup.scenarios:
        covers = picked = [one]
    elif kind == "smoke" and scenarios is None and setup.scenarios:
        # A smoke that names no scenario is one conversation of the setup's first.
        covers = picked = [setup.scenarios[0]]
    has_arm = kind == "compare" or (kind == "smoke" and arm is not None)

    keys = key_report(folder, setup)
    # The same conversations need a baseline whose scenarios hold every one planned.
    differs = held_scenarios is not None and any(s not in held_scenarios for s in covers)
    # A preview takes no name of the kind's own: the next plan made has the name it would have had.
    name = f"{slug}-{labs.KIND_WORD[kind]}-preview" if preview else lab.next_name(slug, kind)
    scratch = lab.job_folder(name) if preview else None
    scratch_was_there = scratch is not None and scratch.exists()
    not_ready, sweep, ran, episodes, estimate, source = None, None, None, None, None, None
    made_at: str | None = None
    replicates: int | None = None
    found: runs.Look | None = None
    told: dict[str, Any] | None = None       # a reason that carries its own sentence and data
    measure: Any = None
    no_price: list[str] = []
    sized: int | None = None                 # the size Prove gave a baseline nobody chose one for
    if where == "own_cloud":
        not_ready = "where_not_here"
    elif smaller and whole and not covers:
        # No scenario was seen to reach the change. The plan is made and can start nothing.
        not_ready = setup_state or "reaches_none"
        if not_ready == "reaches_none" and not_seen is not None:
            told = {"reason": not_ready, "sentence": reaches_none_sentence(not_seen), "next": not_ready_next(not_ready, name)}
    else:
        # A comparison runs the baseline's replicates; any other run, the setup's own.
        # A smoke is one conversation of each scenario, whatever the setup's replicates.
        replicates = 1 if one is not None or kind == "smoke" else asked_replicates if asked_replicates is not None else \
            jobs.replicates_of(lab, folder, baseline if kind == "compare" else None, live=live)
        demo = runs.demo_of(folder, arm["kind"] if has_arm else None, live=live)
        found = runs.look(lab, slug, folder, kind=kind, arm=arm if has_arm else None, record=bool(to_record),
                          recording=recording, scenarios=picked, replicates=replicates, environ=os.environ, live=live)
        if live and kind == "compare" and baseline is not None:
            before = (lab.plans.get(baseline.get("plan")) or {}).get("plan")
            if isinstance(before, dict) and runs.REPLAY_LINE in (before.get("says") or []):
                found.says.append(runs.DEMO_BASELINE_LINE)
        if found.harness is not None:
            keys = key_report(folder, setup, found.key_names)
        # The order: the server's own problems and its not-accepted check, then
        # what the open harness and the arm refuse, then the baseline, Prove's dry run, the keys.
        if setup_state is not None:
            not_ready = setup_state
            if setup_sentence is not None:
                told = {"reason": "setup_invalid", "sentence": setup_sentence, "next": None}
        elif found.reason is not None:
            not_ready, told = found.reason, runs.not_ready(found)
        elif not found.replay and (asked := hosts_held_back(lab, folder, setup, name)) is not None:
            # A live run would send a key where no person has agreed it may go: said before the
            # baseline, the dry run and the keys, and the plan keeps its figures.
            not_ready, told = "hosts_unagreed", asked
        # What a live side's finished conversations measure, read as the plan is made: the
        # plan's own time is the one the thirty days are counted from. A run on recorded
        # replies calls no model and has no measure.
        made_at = lab.stamp()
        if not found.replay:
            # A `ref` arm runs a commit, so its scenarios are read as that commit holds them.
            commit = found.arm.get("commit") if has_arm and found.arm is not None and arm["kind"] == "ref" else None
            side = runs.side_models(folder, arm if has_arm else None)
            held_digests = runs.digests(folder, commit=commit) if isinstance(commit, str) else None
            measure = runs.measured(lab, slug, folder, scenarios=picked, made_at=made_at, models=side, held=held_digests)
            # A scenario no line prices may have run on a model the table has no row for.
            no_price = runs.unpriced(lab, slug, folder, scenarios=list(measure["unmeasured"]), made_at=made_at, models=side,
                                     held=held_digests) if measure["unmeasured"] else []
        cost = specs_cost(found.replay, measure)

        def dry_at(size: int) -> Any:
            return jobs.plan_dry_run(lab, folder, name, cost=cost, scenarios=picked, replicates=size,
                                     baseline=baseline if kind == "compare" else None, quiet=not_ready is not None,
                                     more=runs.run_words(demo, kind))

        dry = dry_at(replicates)
        if kind == "baseline" and asked_replicates is None and demo is None and replicates == runs.PLACEHOLDER_SIZE and dry.needed is not None:
            # Nobody chose the size the file holds, and Prove says which would do: asked again at
            # it, once. A size Prove refuses too leaves the plan as the file has it.
            again = dry_at(dry.needed)
            if again.reason is None and again.sweep is not None:
                sized = replicates = dry.needed
                dry = again
        sweep, ran = dry.sweep, dry.ran
        printed = sweep.get("cost") if isinstance(sweep, dict) and isinstance(sweep.get("cost"), dict) else {}
        estimate = wire.money(printed.get("total_usd"))
        source = printed.get("agent_basis") if isinstance(printed.get("agent_basis"), str) else None
        counted = sweep.get("episodes") if isinstance(sweep, dict) else None
        if counted is None and isinstance(sweep, dict) and isinstance(sweep.get("plan"), dict):
            counted = sweep["plan"].get("rollouts")
        episodes = int(counted) if isinstance(counted, wire.Num) and counted.isdigit() else None
        if not_ready is not None:
            pass
        elif kind == "compare" and baseline is None:
            not_ready = "no_baseline"
        elif kind == "compare" and differs:
            not_ready = "baseline_differs"
        elif kind == "compare" and (scored := scoring.held_back(lab, folder, baseline, arm=found.arm,
                                                                left_out=never_compared(setup, held_scenarios, covers))) is not None:
            # Both sides are scored one way, or a difference could come from the scoring.
            not_ready, told = scored["reason"], scored
        elif dry.reason is not None:
            not_ready, told = dry.reason, {"reason": dry.reason, "sentence": dry.sentence, "next": None, **dry.data}
        elif measure is not None and kind != "smoke" and (cannot_read := runs.tool_missing()) is not None:
            # Without Prove's package no conversation reads as finished, and a smoke would not help.
            not_ready, told = "tool_missing", cannot_read
        elif no_price:
            # The conversations that would measure this side called a model with no price: the
            # run could not be held to its cap, as with a declared model that has none.
            not_ready, told = "cannot_price", {
                "reason": "cannot_price", "next": None, "names": [no_price[0]], "table": runs.lab_version(),
                "sentence": runs.cannot_price(folder, no_price[0])}
        elif measure is not None and measure["unmeasured"] and kind != "smoke":
            # No finished conversation prices this side: a smoke of what is not measured comes
            # first. A smoke is that step, so it is never held back for it.
            unmeasured = list(measure["unmeasured"])
            not_ready, told = "not_measured", {
                "reason": "not_measured", "sentence": runs.NOT_MEASURED.format(u=len(unmeasured), k=len(measure["scenarios"])),
                "next": runs.measuring_smoke(unmeasured, arm if has_arm else None), "names": unmeasured}
        elif (missing_capture := runs.capture_missing(setup.table)) is not None:
            # A run whose agent steps no installed instrumentor records would be paid for and
            # show nothing: said after the measure, which a smoke settles first, and before the
            # keys, since installing the capture package is the step that comes first.
            not_ready, told = "capture_missing", missing_capture
        elif (no_key := next((key["name"] for key in keys if not key["found"]), None)) is not None:
            not_ready, told = "key_missing", key_missing(no_key, None if preview else name, req.client)
        elif over_cap(estimate, cap):
            # Only a priced plan has an estimate to hold against its cap, so this is looked at last.
            not_ready, told = "over_cap", {"reason": "over_cap", "sentence": over_cap_sentence(estimate, cap),
                                           "next": f"poisson approve {name} --cap <amount>", "names": None}
        elif not found.replay:
            # A live run under a cap that cannot hold one call's worst case stops before its
            # first call: said here, before anyone approves the plan.
            local = has_arm and arm["kind"] == "local"        # the agent's calls then hold nothing
            agent = [] if local else [runs.side_models(folder, arm if has_arm else None)[0]]
            held_under = cap_under_hold(cap, estimate, agent, runs.named_limits(lab, slug, agent, made_at), name,
                                        runs.request_sizes(lab, slug, agent, made_at),
                                        holds.others(lab, slug, [(folder, arm if has_arm else None)], made_at, covers),
                                        rows=runs.price_rows(folder))
            if held_under is not None:
                not_ready, told = "cap_under_hold", held_under

    stamp = made_at if made_at is not None else lab.stamp()
    record = lab.record("poisson.api.plan/1", wire.new_id("pln", lab.clock()), name, stamp, lab.by(None, req.client))
    try:
        behind = lab.behind(slug, folder)
    except wire.Refuse:
        behind = None           # a look that cannot be made is not known, and never stops the plan
    record.update(
        system=slug, kind=kind, arm=(found.arm if found is not None else arm) if has_arm else None,
        from_node=from_node, scenarios=scenarios, where=where,
        does={"kind": kind, "against": baseline["runs"][0]["name"] if kind == "compare" and baseline is not None else None},
        calls={"client": setup.get("model", "client"),
               "model": arm["model"] if has_arm and arm["kind"] in ("model", "local") and arm["model"] else setup.get("model", "requested")},
        episodes=episodes, estimate_usd=estimate, estimate_source=source, cap_usd=cap, measure=measure,
        # `covers` is scenario ids, `leaves_out` pairs of a scenario and the change library's word for
        # its reach, `null` where no reach was worked out, or `not_in_baseline` for one that is left
        # out because the baseline never ran it. A plan naming no scenarios covers every one the
        # baseline ran, or a comparison's reach.
        covers=covers,
        leaves_out=[{"scenario": s, "outcome": NOT_IN_BASELINE if s in fresh else None if outcomes is None else outcomes.get(s)}
                    for s in setup.scenarios if s not in covers],
        sweep=sweep, keys=keys, ready=not_ready is None,
        # `next`: for a file nobody accepted, the one command that accepts it.
        # `{reason, sentence, next, names}`, `names` the variables a reason names.
        not_ready=None if not_ready is None else {"names": None, **told} if told is not None else {
            "reason": not_ready, "sentence": not_ready_sentence(not_ready, None), "next": not_ready_next(not_ready, name),
            "names": None},
        approve_with={"command": f"poisson approve {name}", "url": f"{lab.origin()}/{slug}/runs/{name}"},
        expires_at=labs.expires(stamp), made_by=req.client, replaced_by=None, job=None, ran=ran,
        # New in contract 1.2. `same_conversations`: a comparison pairs with
        # the baseline's run when there is one that holds every scenario planned.
        made_by_name=made_by_name, setup_behind=behind,
        same_conversations=(baseline is not None and not differs) if kind == "compare" else None,
        # The scenarios recorded runs did not show reaching the change, how many conversations
        # those runs were, and the UTC days of the first and the last. `null` when there is none
        # or no reach was worked out.
        not_seen=not_seen,
    )
    if kind in PLAN_KINDS:
        # The plan's fixed lines, each present only when it applies, and the
        # request's `record` and `recording` answered back. Every host a live run calls is
        # listed; a run on recorded replies calls none. A plan that calls a host of the agent's
        # own says the cap does not count it.
        hosts = setup.plan_hosts() if found is not None and not found.replay else []
        says = [*held_to, *(found.says if found is not None else [])]
        size_line = runs.sized_line(sized, sweep) if sized is not None else None
        if size_line is not None:
            says.append(size_line)
        if any(host["for"] == "tool" for host in hosts):
            says.append(runs.CAP_LINE)
        given = setup.agent_env() if found is not None and not found.replay else []
        if given:
            says.append(runs.AGENT_ENV_LINE.format(names=", ".join(given)))
        if found is not None and not found.replay:
            says += live_lines(lab, folder, setup, keys, (arm if has_arm else None,))
        if kind == "baseline" and found is not None and not found.replay and demo is None:
            # A baseline of a tree with uncommitted edits holds them: the plan names the files,
            # so the person sees it before anything starts.
            edits = runs.uncommitted_line(tools.changed_files(folder) if tools.is_checkout(folder) else None)
            if edits is not None:
                says.append(edits)
        if kind == "compare" and found is not None and not found.replay and demo is None \
                and (not has_arm or arm["kind"] == "working_tree") and same_code(folder, baseline):
            # The working tree still holds the uncommitted edits the baseline ran with, and
            # nothing else: the two runs would be of the same code, and the verdict would say
            # those edits changed nothing. Said in the plan, before anything is spent.
            says.append(runs.SAME_CODE)
        record.update(says=says, record=bool(to_record), recording=recording, hosts=hosts)
    if preview:
        # Nothing is kept: no plan to list, fetch or start, and what the dry run wrote for it is taken away.
        if scratch is not None and not scratch_was_there:
            shutil.rmtree(scratch, ignore_errors=True)
        record.update(preview=True, approve_with=None, expires_at=None)
        return record
    lab.plans[name] = {"plan": record, "idempotency_key": req.key, "body_sha256": req.digest, "call": req.call, "cap_from": cap_from}
    if asked_replicates is not None:
        # Kept beside the plan, not in it: the job runs the baseline at this size, and a revised
        # plan asks for it again.
        lab.plans[name]["replicates"] = asked_replicates
    if replicates is not None:
        # And the size it was priced at, whichever way that was found: it is the size the job runs.
        lab.plans[name]["size"] = replicates
    if smaller or every:
        # So is the choice of the smaller comparison, or of every scenario: made again, it is the same one.
        lab.plans[name]["all"] = every
    lab.save_plan(name)
    if req.key is not None:
        lab.keys[req.key] = {"digest": req.digest, "kind": "plan", "name": name, "made": lab.clock(), "call": req.call}
    return record


def specs_cost(replay: bool, measure: Any) -> Any:
    """What a plan's spec declares a rollout to cost: nothing for a run on recorded replies,
    the measured figure for a measured live side, and no cost at all for one not measured."""
    from poisson_labs.runs import _spec as specs

    return specs.Cost(Decimal(0)) if replay else runs.measured_cost(measure)


def over_cap(estimate: Any, cap: Any) -> bool:
    """Whether a plan's estimate is above its cap, compared as decimals. An estimate equal to
    the cap is not over it; a plan with no estimate or no cap has nothing to compare."""
    try:
        return estimate is not None and cap is not None and Decimal(str(estimate)) > Decimal(str(cap))
    except ArithmeticError:
        return False


def over_cap_sentence(estimate: Any, cap: Any) -> str:
    from poisson_labs import words
    from poisson_labs.words import _plan as said

    return said.OVER_CAP.format(cost=words.fmt("money", estimate), cap=cap)


def reaches_none_sentence(not_seen: dict[str, Any]) -> str:
    from poisson_labs.words import _plan as said

    return said.reaches_none(not_seen)


#: What a live plan says when its cap is below what the gateway holds for one call.
HOLD_NO_LIMIT = ("The cap ${cap} cannot hold one call to {model}: a call that names no output limit is held at {hold} before it "
                 "is sent, the cost of its request and of the model's maximum output ({tokens:,} tokens). A cap of ${fits} would "
                 "fit this plan. Or set an output limit on the agent's calls: once a conversation whose calls name one has "
                 "finished, a plan is held to that limit. Nothing was started.")
HOLD_LIMIT = ("The cap ${cap} cannot hold one call to {model}: the agent's calls name an output limit of up to {tokens:,} tokens, "
              "and {hold} is held for such a call before it is sent. A cap of ${fits} would fit this plan, or lower that limit. "
              "Nothing was started.")


def cap_under_hold(cap: Any, estimate: Any, models: Any, limits: Any, name: str, requests: Any = None,
                   others: Any = (), rows: Any = None) -> dict[str, Any] | None:
    """Why a live plan whose cap cannot hold one call is not ready, or `None` when it can.

    The job's gateway holds each call's worst case against the cap before it sends it: every
    byte of its request as input, and the call's output limit, or for a call that names none
    the most its model can answer, as output. A run under a cap below that is stopped before
    its first call, so the plan says so before anyone approves it. `models` are the agent's
    models of the plan's live sides, `limits` the output limit each one's finished calls are
    known to name (`runs.named_limits`), and `requests` the most input each one's finished
    calls are known to have been held at (`runs.request_sizes`). With no limit known a call is
    counted at the model's maximum; with no request known, at a request of
    `REQUEST_ALLOWANCE_BYTES`, so the hold is one a first call fits under. `others` are the
    run's other known calls (`_holds.others`): the customer's, the judges' and those the agent
    makes to other models. Of the calls that do not fit, the one held at the most is named, with
    what is held for it and a cap that would fit them all: the hold and the plan's estimate, to
    the cent above. `rows` are the rows the system's calls are priced at (`runs.price_rows`),
    the table's alone when none are given. A model with no price row, or whose row gives no
    maximum, holds nothing here: the plan cannot know its hold."""
    prices = importlib.import_module("poisson_labs.tape._prices")
    try:
        held_to = Decimal(str(cap))
        planned = Decimal(str(estimate)) if estimate is not None else Decimal(0)
    except ArithmeticError:
        return None
    if cap is None or not held_to.is_finite():
        return None
    cent = Decimal("0.01")
    agents = dict.fromkeys(one for one in models or () if isinstance(one, str) and one)
    calls = [holds.Call("agent", model, (limits or {}).get(model), (requests or {}).get(model)) for model in agents]
    held = [(prices.plan_hold(call.model, call.limit, call.request, rows), call) for call in (*calls, *others)]
    over = [(hold, call) for hold, call in held if hold is not None and held_to < hold]
    if not over:
        return None
    hold, call = max(over, key=lambda one: one[0])       # among equals, the first
    fits = (hold + (planned if planned.is_finite() and planned > 0 else Decimal(0))).quantize(cent, rounding="ROUND_CEILING")
    shown = f"${hold.quantize(cent, rounding='ROUND_CEILING')}"
    row = prices.price_row(call.model, rows)
    said = holds.HOLD_HARNESS if call.namespace != "agent" else HOLD_LIMIT if call.limit is not None else HOLD_NO_LIMIT
    if said is HOLD_NO_LIMIT and row is not None and row.get("from_file") is True:
        from poisson_labs.words._stop import MAXIMUM_OUTPUT, TABLE_MAXIMUM

        said = said.replace(MAXIMUM_OUTPUT, TABLE_MAXIMUM)
    tokens = call.limit if call.limit is not None else prices.max_output(row)
    sentence = said.format(cap=cap, model=call.model, hold=shown, tokens=tokens, fits=fits, whose=holds.WHOSE.get(call.namespace))
    return {"reason": "cap_under_hold", "sentence": sentence, "next": f"poisson approve {name} --cap <amount>", "names": [call.model],
            "held_usd": prices.money(hold), "fits_usd": str(fits), "output_limit": call.limit}


def not_ready_next(reason: str, name: str) -> str | None:
    """The one step a not-ready plan names."""
    if reason in ("setup_unaccepted", "no_cap"):
        return f"poisson approve {name}"
    if reason in ("no_baseline", "baseline_differs"):
        return "/plan baseline"
    if reason == "reaches_none":
        return "/plan compare"
    return None


def reach(lab: labs.Lab, folder: Path) -> tuple[bool, dict[str, str] | None, Callable[[list[str]], dict[str, Any] | None] | None]:
    """The downstream layer's answer for the working tree, as a comparison reads it: whether it
    is the whole answer, each scenario's outcome, and what recorded runs did not show
    (`not_seen_of`). An answer the downstream layer does not give is not the whole answer. The
    outcomes are the document's own: the layer's lists hold forty scenarios at most. The last is
    asked with the scenarios its figures are to be of."""
    try:
        f7 = tools.f7()
        found = f7.answer(project=str(folder), setup=None, now=lab.now(),
                          question=f7.Question(ask="working_tree", node=None, change_kind=None, files=(), since=None, base=None,
                                               head=None, repo=None))
        if not isinstance(found, f7.Answered):
            return False, None, None
        doc = json.loads(found.envelope)
        outcomes = {str(row["scenario"]): str(row["outcome"]) for row in doc["walk"]["scenarios"]}
        f7.not_seen_of(doc)             # a document without those figures is not the whole answer
        return bool(found.words.whole), outcomes, partial(f7.not_seen_of, doc)
    except Exception:  # noqa: BLE001 - a reach that cannot be worked out covers every scenario
        return False, None, None


def baseline_scenarios(lab: labs.Lab, baseline: dict[str, Any]) -> set[str] | None:
    """The scenarios the baseline's run holds, read from its rows; `None` when it cannot be read."""
    try:
        _, folder, record = lab.run(baseline["runs"][0]["name"])
        return {str(served["scenario"]) for _, served in lab.rows(folder, record)}
    except (wire.Refuse, KeyError, IndexError, TypeError, OSError):
        return None


def never_compared(setup: setups.Setup, ran: Collection[str] | None, covers: Collection[str]) -> list[str]:
    """The scenarios of the setup file that the baseline never ran (`ran` are those it did, `None`
    where that cannot be read) and that a comparison does not cover, however it was asked for: a rule
    that names no other scores nothing that is compared."""
    return [] if ran is None else [one for one in setup.scenarios if one not in ran and one not in covers]


def same_code(folder: Path, baseline: dict[str, Any] | None) -> bool:
    """Whether the working tree still holds the uncommitted edits the baseline ran with, and
    nothing else: the same commit, the same content beyond it, and the same setup file. Only a baseline that ran a
    tree with uncommitted edits is asked about: there the person's change is inside the
    baseline, and a comparison would report no change for it. A tree with no edits compared
    with its own baseline is a comparison of nothing with nothing, and says so truthfully. Not
    known, and so false, for a baseline whose record does not say all of what it measured (one
    made by an earlier version), outside a checkout, or when git cannot say (`_measured.stands`)."""
    run = (baseline.get("runs") or [None])[0] if isinstance(baseline, dict) else None
    then = run.get("commit") if isinstance(run, dict) else None
    return isinstance(then, dict) and then.get("dirty") is True and measured.stands(run, folder)


#: Where a person puts a key that a run needs and that was not found.
SET_KEY = "Set {name} in your shell or in this folder's .env, then run this again."


def key_missing(key: str, plan: str | None, client: str | None) -> dict[str, Any]:
    """The not-ready answer of a plan whose key was not found: `{reason, sentence, next, names}`.
    It says where to put one, and `next` is the command that looks again. A team's container is
    given its keys as files, and a pull request's check as its workflow's secrets, so neither is
    sent to a shell or a `.env`."""
    sentence = not_ready_sentence("key_missing", key)
    if client == runner.ACTION or os.environ.get(files.KEYS_DIR_VARIABLE):
        return {"reason": "key_missing", "sentence": sentence, "next": None, "names": [key]}
    return {"reason": "key_missing", "sentence": f"{sentence} {SET_KEY.format(name=key)}",
            "next": f"poisson approve {plan}" if plan is not None else None, "names": [key]}


def not_ready_sentence(reason: str, missing: str | None) -> str:
    """The fixed sentence of a reason a plan is not ready."""
    if reason == "unknown_scenario":
        return wire.SENTENCES[("bad_request", "unknown_scenario")]
    return wire.Refuse("refused", reason, name=missing).sentence


PLAN_FIELDS = ("kind", "arm", "from_node", "scenarios", "all", "where", "cap_usd", "made_by_name", "record", "recording", "preview",
               *EXPERIMENT_FIELDS, *FIX_FIELDS, *DEMO_RECORDING_FIELDS, "pin_of")
#: The pin plan's kind.
PIN = "pin"


def not_for_this_client(req: Request, kind: Any) -> None:
    """The demo recording's kind is the lab's internal tool: from the `mcp` or `action` client a
    request of that kind is 403 `not_allowed`, before any other check of its body."""
    if kind == DEMO_RECORDING and req.client in DEMO_RECORDING_REFUSED:
        raise wire.Refuse("not_allowed")


def o20(lab: labs.Lab, req: Request, system: str) -> Any:
    not_for_this_client(req, req.body().get("kind"))
    data = req.fields(PLAN_FIELDS, ("kind",))
    slug, folder = lab.system(system)
    # Building a plan is a moment of the setup-changes look, so a citation that only moved
    # is written first. A look that cannot be made never stops the plan.
    try:
        lab.drift(slug, folder, write=True)
    except wire.Refuse:
        pass
    made = plan_from_file(lab, req, slug, folder, data)
    return 200 if made.get("preview") is True else 201, plan_answered(made, folder)


def plan_from_file(lab: labs.Lab, req: Request, slug: str, folder: Path, spec: dict[str, Any]) -> dict[str, Any]:
    """Make a plan and keep, beside it, the digests of the files it was made from: the start and
    the plan's job read them again, and nothing runs on a file that is no longer that one. They
    are read before the plan is worked out, so a file changed meanwhile is a changed file."""
    before, scenarios = setup_digest(folder), runs.digests(folder)
    record = make_plan(lab, req, slug, folder, spec)
    held = lab.plans.get(record["name"])
    if held is not None and held["plan"] is record:
        held["setup_sha256"] = before
        held["made_from"] = approved.made_from(folder, record, scenarios)
        lab.save_plan(record["name"])
    return record


#: The kinds of plan contract 1.2 adds. Their plans are made and stored without the
#: three lines below, and are answered with them, so a client reads one shape of plan.
LATER_PLAN_KINDS = (FIX, EXPERIMENT, "pin", "board")
#: What a plan that never had the three lines is answered with: `says` is the list of the
#: plan's fixed lines, each present only when it applies, so `[]` for a plan made before any
#: applied; `record` answers back the request's `record`, which is off unless the plan asks;
#: `recording` answers back the request's `recording`, the job whose tapes a
#: `replay` arm plays, and a plan that names none has `null`. They are the values
#: `make_plan` gives a plan made now that asks for none of them.
OLDER_PLAN_LINES = (("says", list), ("record", lambda: False), ("recording", lambda: None))


def plan_served(plan: dict[str, Any]) -> dict[str, Any]:
    """A stored plan as a call answers it. A plan stored before plans carried them, of a kind
    that has them, lacks `says`, `record` and `recording`, and so does every plan of a later kind
    (a fix, an experiment, a pin, a board): it is answered with the values of a plan that never
    had them, added after its own keys. The stored plan and its file are not
    changed; a plan that has the keys is answered as it is. A smoke, baseline or compare plan
    stored before plans carried what their cost was measured from is answered with `measure`
    `null`, the same way, and so is one stored without `not_seen`."""
    if plan.get("kind") in PLAN_KINDS and "measure" not in plan:
        plan = {**plan, "measure": None}
    if plan.get("kind") in PLAN_KINDS and "hosts" not in plan:
        # A plan stored before plans listed their hosts is answered with none.
        plan = {**plan, "hosts": []}
    if plan.get("kind") in PLAN_KINDS and "not_seen" not in plan:
        plan = {**plan, "not_seen": None}
    if plan.get("kind") not in (*PLAN_KINDS, *LATER_PLAN_KINDS) or all(key in plan for key, _ in OLDER_PLAN_LINES):
        return plan
    return {**plan, **{key: make() for key, make in OLDER_PLAN_LINES if key not in plan}}


def plan_answered(plan: dict[str, Any], folder: Path | None) -> dict[str, Any]:
    """A stored plan as a call answers it, its folder looked at now: in one another version of
    the demo laid, the plan is not ready and says so (`demo.held`). The stored plan stays as it
    was made, so it is answered as made again when the person deletes the demo's record."""
    return importlib.import_module("poisson_labs.demo").held(plan_served(plan), folder)


#: What a plan can wait for that is no part of the plan: a package to install, a key to set. Once
#: it is there the same plan can start.
WAITS_FOR = ("capture_missing", "key_missing")


def setup_held_back(lab: labs.Lab, slug: str, folder: Path, setup: setups.Setup, cap: str | None) -> tuple[str | None, str | None]:
    """What the setup file itself holds a plan back for, and the sentence where it has one of its
    own: a file that does not validate, no cap, a file no person has accepted as it stands."""
    try:
        record = lab.registration(folder)
    except wire.Refuse:
        record = None
    # A file that does not validate, and a file no person has
    # accepted as it stands, give a plan that is built and not ready.
    # A plan with no cap says so before it says the file was not accepted: a file whose only
    # fault is a missing cap is told what to do about it.
    problems = setup.problems(slug)
    # A conversation scenario with no persona or goal passes the check and accept, but the
    # harness's loader refuses it at the run: the plan says so before it asks for the cap.
    gap = None if problems else setup.scenario_gap(folder)
    state = "setup_invalid" if problems or gap is not None else "no_cap" if cap is None else \
        "setup_unaccepted" if setups.is_unaccepted(setup, record) else None
    # A `[[hosts]]` row that would send a key where it must not go is said in the plan itself.
    why = next((one["sentence"] for one in problems if str(one.get("key") or "").startswith(("hosts.", "agent."))), None)
    if why is None and gap is not None:
        why = gap["sentence"]
    return state, None if why is None else runs.SENTENCES["setup_invalid"].format(why=why)


def held_back_now(lab: labs.Lab, held: dict[str, Any], folder: Path, setup: setups.Setup, client: str | None, seen: dict[Any, Any],
                  keys: list[dict[str, Any]]) -> dict[str, Any] | None:
    """What holds a stored plan back as things stand: `not_ready` as a plan made now would say it,
    or `None`. Every check of a new plan whose answer can have moved is asked, in a new plan's order.
    Those that are left out read only what the plan was made from, which is held to be the same
    first: Prove's dry run, and what the finished conversations measured by the plan's own time."""
    plan = held["plan"]
    slug, kind, name, cap, estimate = plan["system"], plan["kind"], plan["name"], plan.get("cap_usd"), plan.get("estimate_usd")

    def once(what: Any, ask: Any) -> Any:
        if what not in seen:
            seen[what] = ask()
        return seen[what]

    def say(reason: str, sentence: str | None = None, next_: str | None = None, **more: Any) -> dict[str, Any]:
        return {"reason": reason, "sentence": sentence or not_ready_sentence(reason, None), "next": next_, "names": None, **more}

    if kind != DEMO_RECORDING:          # a recording's setup is its commit's, which its own checks look at
        state, sentence = once(("setup", cap is None), lambda: setup_held_back(lab, slug, folder, setup, cap))
        if state is not None:
            return say(state, sentence, None if sentence is not None else not_ready_next(state, name))
    why = approved.changed(held, folder)
    if why is not None:
        return say("setup_changed", why)
    own = {FIX: "poisson_labs.fix._plan", PIN: "poisson_labs.server._pinjob", DEMO_RECORDING: "poisson_labs.demo_recording._plan"}.get(kind)
    told = importlib.import_module(own).held_back_now(lab, plan, folder) if own is not None else None
    if told is not None:
        return told  # type: ignore[no-any-return]

    baseline = approved.baseline(lab, plan) if kind in ("compare", FIX) else None
    arms = [plan.get("arm")] if kind in PLAN_KINDS else [{"kind": "working_tree", "ref": None, "model": None}] if kind == FIX else \
        list(((plan.get("experiment") or {}).get("arms") or {}).values()) if kind == EXPERIMENT else []
    commits = (plan.get("experiment") or {}).get("commits") or {}
    size = held.get("size")
    for side, arm in zip("ab", arms, strict=False):
        # A side that runs a commit is held to that commit, wherever its name points now.
        at = commits.get(side) or (arm or {}).get("commit")
        asked = {**arm, "ref": at or arm.get("ref")} if isinstance(arm, dict) and arm.get("kind") == "ref" else arm
        picked = jobs.run_scenarios(plan) if kind in PLAN_KINDS else (plan.get("experiment") or {}).get("scenarios")
        found = once(("look", kind, json.dumps([asked, plan.get("record"), plan.get("recording"), picked, size], default=str)),
                     lambda asked=asked, picked=picked: runs.look(
                         lab, slug, folder, kind=kind if kind in PLAN_KINDS else "compare", arm=asked, record=bool(plan.get("record")),
                         recording=plan.get("recording"), scenarios=picked, environ=os.environ, live=runs.planned_live(plan), baseline=baseline,
                         replicates=size if size is not None else jobs.replicates_of(lab, folder, baseline, live=runs.planned_live(plan))))
        if found.reason is not None:
            return {"names": None, **runs.not_ready(found)}
    replay = runs.planned_replay(plan)
    # Two checks a plan that was ready has passed are left to its job: its gateway names a host's row
    # whose agreement was taken back and sends nothing, and a run is made where Prove cannot be read,
    # with a line in its log that the runs file was not updated.
    was_ready = bool(plan.get("ready"))
    if not replay and not was_ready and (hosts := hosts_held_back(lab, folder, setup, name)) is not None:
        return hosts
    if kind in ("compare", FIX) and baseline is None:
        return say("no_baseline", None, not_ready_next("no_baseline", name))
    if kind in ("compare", FIX):
        ran = once(("ran", baseline["runs"][0]["name"]), lambda: baseline_scenarios(lab, baseline))
        scored = scoring.held_back(lab, folder, baseline, arm=plan.get("arm"), left_out=never_compared(setup, ran, plan.get("covers", setup.scenarios)))
        if scored is not None:
            return scored
    if not replay and not was_ready and kind not in ("smoke", PIN) and (cannot_read := runs.tool_missing()) is not None:
        return cannot_read
    if kind not in (PIN, DEMO_RECORDING) and (capture := once("capture", lambda: runs.capture_missing(setup.table))) is not None:
        return capture  # type: ignore[no-any-return]
    no_key = next((key["name"] for key in keys if not key["found"]), None)
    if no_key is not None:
        return key_missing(no_key, name, client)
    if over_cap(estimate, cap):
        return say("over_cap", over_cap_sentence(estimate, cap), f"poisson approve {name} --cap <amount>")
    if replay:
        return None
    agents = [(plan.get("calls") or {}).get("model")] if kind == DEMO_RECORDING else \
        [runs.side_models(folder, arm)[0] for arm in arms or [None] if not (isinstance(arm, dict) and arm.get("kind") in ("local", "replay"))]
    beside = holds.others(lab, slug, [(folder, arm if isinstance(arm, dict) else None) for arm in arms or [None]], plan["created_at"],
                          plan.get("covers"), customer=not (plan.get("pin_of") or {}).get("production"))
    return cap_under_hold(cap, estimate, agents, runs.named_limits(lab, slug, agents, plan["created_at"]), name,
                          runs.request_sizes(lab, slug, agents, plan["created_at"]), beside, rows=runs.price_rows(folder))


def looked_again(lab: labs.Lab, plan: dict[str, Any], folder: Path | None, client: str | None, seen: dict[Any, Any] | None = None) -> dict[str, Any]:
    """A stored plan that is ready, or that waits for a package or a key, as it stands now that
    every check of a new plan is asked again (`held_back_now`): it says ready only where a start
    would start it. Any other plan is given back as it is, and so is one that was started, replaced
    or has expired. The size, the price, the cap and the file a person was shown are the plan's own,
    and none is worked out again. Nothing is written here. `seen` keeps what was found, for a call
    that reads several plans."""
    if not waits(plan) or plan.get("kind") not in (*PLAN_KINDS, FIX, EXPERIMENT, PIN, DEMO_RECORDING) or folder is None:
        return plan
    expires = wire.parse_utc(plan.get("expires_at"))
    if plan.get("job") is not None or plan.get("replaced_by") is not None or expires is None or lab.clock() > expires:
        return plan
    setup = setups.read(folder)
    if setup is None:
        return plan
    seen = {} if seen is None else seen
    keys = []
    for name in [key["name"] for key in plan.get("keys") or [] if isinstance(key, dict) and isinstance(key.get("name"), str)]:
        if name not in seen:
            seen[name] = key_report(folder, setup, [name])[0]
        keys.append(dict(seen[name]))
    told = held_back_now(lab, lab.plans.get(plan["name"], {"plan": plan}), folder, setup, client, seen, keys)
    # The line that says where a key put in the folder's `.env` is read from.
    lines = [line for line in key_lines(folder, keys) if line not in (plan.get("says") or [])]
    return {**plan, "keys": keys, "ready": told is None, "not_ready": None if told is None else {"names": None, **told},
            **({"says": [*(plan.get("says") or []), *lines]} if lines else {})}


def waits(plan: dict[str, Any]) -> bool:
    """Whether a stored plan is one that is looked at again: ready as it was made, or held back only
    for what is no part of it."""
    return bool(plan.get("ready")) or (plan.get("not_ready") or {}).get("reason") in WAITS_FOR


def o21(lab: labs.Lab, req: Request, system: str) -> Any:
    slug, folder = lab.system(system)
    seen: dict[Any, Any] = {}
    return 200, paged(lab, req, "plan", [plan_answered(looked_again(lab, held["plan"], folder, req.client, seen), folder)
                                         for held in list(lab.plans.values()) if held["plan"].get("system") == slug])


def find_plan(lab: labs.Lab, key: str) -> dict[str, Any]:
    for held in list(lab.plans.values()):
        if key in (held["plan"]["name"], held["plan"]["id"]):
            return held
    raise wire.Refuse("not_found")


def o22(lab: labs.Lab, req: Request, plan: str) -> Any:
    held = find_plan(lab, plan)["plan"]
    folder = lab.folders().get(held["system"])
    return 200, plan_answered(looked_again(lab, held, folder, req.client), folder)


def o23(lab: labs.Lab, req: Request, plan: str) -> Any:
    old = find_plan(lab, plan)
    not_for_this_client(req, old["plan"].get("kind"))
    data = req.fields(PLAN_FIELDS[1:])
    slug, folder = lab.system(old["plan"]["system"])
    spec = {key: wire.plain(old["plan"].get(key)) for key in PLAN_FIELDS
            if key not in EXPERIMENT_FIELDS and key not in FIX_FIELDS and key not in DEMO_RECORDING_FIELDS}
    spec.update({key: wire.plain((old["plan"].get("experiment") or {}).get(key)) for key in EXPERIMENT_FIELDS})
    if old["plan"].get("kind") == FIX:
        # A fix plan's own keys are read back from its `fix` block.
        spec.update(wire.plain(importlib.import_module("poisson_labs.fix").revised(old["plan"])))
    if old["plan"].get("kind") == "baseline" and old.get("replicates") is not None:
        # A baseline asked at a size is revised at that size. One that was given Prove's is given it
        # again, by the setup file as it stands now.
        spec["replicates"] = old["replicates"]
    if old["plan"].get("kind") == DEMO_RECORDING:
        # A demo recording plan's own keys are read back from its block, and its patch from the plan.
        spec.update({key: held for key, held in wire.plain(importlib.import_module("poisson_labs.demo_recording").revised(old["plan"])).items()
                     if held is not None})
    if old["plan"].get("kind") == PIN:
        # A pin plan is made again from its own `pin_of`, on the recording it named: a plan
        # that replays at $0 stays a replay when it is revised, and never becomes a live run.
        spec = {key: spec.get(key) for key in ("kind", "where", "cap_usd", "made_by_name", "pin_of", "recording")}
    if caps.outlived(old.get("cap_from"), spec.get("cap_usd"), lab.setup_of(folder).cap_usd):
        # The plan had no cap, its cap was the file's, or a coding agent asked for more than the
        # file now says: the new one takes the file's as it stands now, so a cap lowered in the
        # file is never outlived by the one a plan carried.
        spec.pop("cap_usd", None)
    agents = old.get("cap_from") == caps.AGENT and "cap_usd" in spec and "cap_usd" not in data
    if isinstance(old.get("all"), bool) and "scenarios" not in data:
        # The smaller comparison made again is the smaller one, and one of every scenario is of
        # every scenario, unless the request says otherwise.
        spec["all"] = old["all"]
    spec.update(data)
    new = plan_from_file(lab, req, slug, folder, spec)
    if agents:
        # The cap carried over is still the coding agent's, whoever asked for the plan again.
        lab.plans[new["name"]]["cap_from"] = caps.AGENT
        lab.save_plan(new["name"])
    old["plan"]["replaced_by"] = new["name"]
    lab.save_plan(old["plan"]["name"])
    return 201, plan_answered(new, folder)


def job_served(lab: labs.Lab, name: str) -> dict[str, Any]:
    """A job as a call answers it: a running job's progress is read from Prove's event log now."""
    return {**lab.jobs[name]["job"], "progress": lab.worker.progress(name)}


def own_plan_only(lab: labs.Lab, plan: str, word: str) -> None:
    """A plan's start from the `action` client starts only a plan whose
    `made_by` is `action`. Any other plan is 403 `not_allowed`, and no job is made. A plan that
    is not there is left to the call itself to answer."""
    try:
        held = find_plan(lab, plan)
    except wire.Refuse:
        return
    if held["plan"].get("made_by") != word:
        raise wire.Refuse("not_allowed", sentence="The GitHub action starts only a plan it made itself.")


def action_month(lab: labs.Lab, month_cap: Any, cap: Any) -> None:
    """Hold the month's cap for a start from the `action` client, under the server's one lock.
    This month's `action` jobs are summed: one that ended at what it spent, one queued or
    running at its cap, since it may yet spend all of it. A plan whose cap is above what is
    left, or a month with nothing left, starts nothing."""
    now = lab.clock()
    used = Decimal(0)
    for held in list(lab.jobs.values()):
        job = held.get("job") or {}
        started = job.get("started") if isinstance(job.get("started"), dict) else {}
        at = wire.parse_utc(started.get("at"))
        if started.get("client") != "action" or at is None or (at.year, at.month) != (now.year, now.month):
            continue
        progress = job.get("progress") if isinstance(job.get("progress"), dict) else {}
        # An ended job has its spend written ("0" when it made no call); a record with none is
        # counted at its cap, as a job still running is, never at nothing.
        live = job.get("status") in ("queued", "running") or progress.get("spent_usd") is None
        try:
            figure = Decimal(str(progress.get("cap_usd") if live else progress.get("spent_usd")))
        except ArithmeticError:
            figure = Decimal(0)
        used += figure if figure.is_finite() and figure > 0 else Decimal(0)
    left = Decimal(str(month_cap)) - used
    if left <= 0 or Decimal(str(cap)) > left:
        raise wire.Refuse("refused", "over_month_cap")


def action_sweep_running(lab: labs.Lab, slug: str, sha: str | None) -> bool:
    """Whether a job the `action` client started for this system on this commit is queued or
    running: a check run again never starts a second sweep beside the first."""
    for held in list(lab.jobs.values()):
        job = held.get("job") or {}
        started = job.get("started") if isinstance(job.get("started"), dict) else {}
        if started.get("client") == "action" and job.get("system") == slug and job.get("status") in ("queued", "running") \
                and held.get("commit") == sha:
            return True
    return False


def o24(lab: labs.Lab, req: Request, plan: str) -> Any:
    from_action = req.client == runner.ACTION
    data = req.fields(("by", "month_cap_usd", "pr") if from_action else ("by",))
    pull = None if data.get("pr") is None else results.pull_request(data["pr"])
    month_cap = data.get("month_cap_usd")
    if month_cap is not None and not wire.is_money(month_cap):
        raise wire.Refuse("bad_request", "bad_value")
    held = find_plan(lab, plan)
    record = held["plan"]
    by = by_name(data)
    if record.get("job") is not None:
        raise wire.Refuse("refused", "started")
    if record.get("replaced_by") is not None:
        # A plan a newer one replaced starts nothing.
        raise wire.Refuse("refused", "replaced", next=f"poisson approve {record['replaced_by']}")
    expires = wire.parse_utc(record.get("expires_at"))
    if expires is None or lab.clock() > expires:
        raise wire.Refuse("refused", "expired")
    slug, folder = lab.system(record["system"])
    # A plan that waited for a package or a key is started as it is now, and is kept so below.
    now = looked_again(lab, record, folder, req.client)
    told = plan_answered(now, folder).get("not_ready") or {}
    if told.get("reason") == "no_recording" and not runs.planned_replay(record):
        # A folder another version of the demo laid starts no run that calls a model. A plan that
        # said it replays goes on, and its job ends saying the same, with no model called.
        raise wire.Refuse("refused", "not_ready", sentence=told.get("sentence"))
    if waits(record) and (why := approved.changed(held, folder)) is not None:
        # The files are read again: a plan made from another file is not the plan a person approved.
        raise wire.Refuse("refused", "setup_changed", sentence=why)
    if not now.get("ready"):
        if (now.get("not_ready") or {}).get("reason") == "over_cap":
            # A plan over its cap says so when it is started, as when it was made.
            raise wire.Refuse("refused", "over_cap")
        raise wire.Refuse("refused", "not_ready", sentence=(now.get("not_ready") or {}).get("sentence"))
    needed = [key["name"] for key in record.get("keys") or [] if isinstance(key, dict) and isinstance(key.get("name"), str)]
    missing = next((key["name"] for key in key_report(folder, lab.setup_of(folder), needed) if not key["found"]), None)
    if missing is not None:
        raise wire.Refuse("refused", "not_ready", sentence=key_missing(missing, record["name"], req.client)["sentence"])
    if record.get("cap_usd") is None:
        # A plan with no cap is never ready; one that reads ready all the same starts nothing.
        raise wire.Refuse("refused", "not_ready", sentence=wire.Refuse("refused", "no_cap").sentence)
    if over_cap(record.get("estimate_usd"), record.get("cap_usd")):
        raise wire.Refuse("refused", "over_cap")
    sha: str | None = None
    if from_action:
        # Both are looked at and the job is made under the one lock every call that changes
        # something holds, so two starts at once cannot both fit the same month or the same commit.
        here = tools.commit(folder)
        sha = here["sha"] if here is not None else None
        if action_sweep_running(lab, slug, sha):
            raise wire.Refuse("refused", "running")
        if month_cap is not None:
            action_month(lab, month_cap, record["cap_usd"])
    lab.worker.takes_jobs()

    name, stamp = record["name"], lab.stamp()
    job = lab.record("poisson.api.job/1", wire.new_id("job", lab.clock()), name, stamp, lab.by(by, req.client))
    job.update(system=slug, kind=record["kind"], status="queued",
               started={"by": job["by"], "client": req.client, "trigger": "ci" if req.client == "action" else "manual",
                        "plan": name, "at": stamp, **({} if pull is None else {"pr": pull})},
               started_at=None, ended_at=None,
               progress={"episodes_done": 0, "episodes_total": record.get("episodes"), "spent_usd": None,
                         "cap_usd": record["cap_usd"], "failed_not_agent": 0, "eta_s": None},
               result=None, stop_reason=None, queued_behind=None, where=record["where"], record=None)
    lab.jobs[name] = {"job": job, "plan": name, "runs": [], "comparison": None, "idempotency_key": req.key,
                      "body_sha256": req.digest, "call": req.call, **({"commit": sha} if from_action else {})}
    record.update(now, job=name)
    lab.save_plan(name)
    lab.save_job(name)
    lab.log(name, "Queued.")
    if req.key is not None:
        lab.keys[req.key] = {"digest": req.digest, "kind": "job", "name": name, "made": lab.clock(), "call": req.call}
    lab.worker.submit(name)
    return 202, job_served(lab, name)


# --- jobs: list, read, log, stop ------------------------------------------------------------------


def find_job(lab: labs.Lab, key: str) -> str:
    for name, held in list(lab.jobs.items()):
        if key in (name, held["job"]["id"]):
            return name
    raise wire.Refuse("not_found")


def o25(lab: labs.Lab, req: Request) -> Any:
    wanted = req.one("system")
    slug = lab.system(wanted)[0] if wanted is not None else None
    return 200, paged(lab, req, "job", [job_served(lab, name) for name, held in list(lab.jobs.items())
                                        if slug is None or held["job"].get("system") == slug])


def o26(lab: labs.Lab, req: Request, job: str) -> Any:
    return 200, job_served(lab, find_job(lab, job))


def o27(lab: labs.Lab, req: Request, job: str) -> Any:
    return 200, paged(lab, req, "log_line", list(lab.read_log(find_job(lab, job))), records=False)


def o28(lab: labs.Lab, req: Request, job: str) -> Any:
    by_name(req.fields(("by",)))
    name = find_job(lab, job)
    if lab.jobs[name]["job"]["status"] in TERMINAL:
        raise wire.Refuse("refused", "ended")
    lab.worker.stop(name)
    return 200, job_served(lab, name)


# --- runs, the baseline, comparisons --------------------------------------------------------------


def o29(lab: labs.Lab, req: Request, system: str) -> Any:
    slug, folder = lab.system(system)
    lab.setup_of(folder)
    return 200, paged(lab, req, "run", lab.runs(slug, folder))


def imported_run(lab: labs.Lab, key: str, refused: wire.Refuse) -> tuple[imports.Imported, str]:
    """A run read from a result file, for a name this machine made no run of.
    Anything but "there is no such run here" is answered as it was."""
    found = imports.run(lab, key) if refused.error == "not_found" and refused.reason is None else None
    if found is None:
        raise refused
    return found


def imported_comparison(lab: labs.Lab, key: str, refused: wire.Refuse) -> imports.Imported:
    found = imports.comparison(lab, key) if refused.error == "not_found" and refused.reason is None else None
    if found is None:
        raise refused
    return found


def o30(lab: labs.Lab, req: Request, run: str) -> Any:
    try:
        return 200, lab.run(run)[2]
    except wire.Refuse as refused:
        hunted = lab.hunt_run(run) if refused.error == "not_found" else None
        if hunted is not None:
            return 200, lab.hunt_record(*hunted)
        return 200, imports.run_record(*imported_run(lab, run, refused))


def o31(lab: labs.Lab, req: Request, system: str) -> Any:
    slug, folder = lab.system(system)
    lab.setup_of(folder)
    held = lab.baseline_job(slug)
    if held is None:
        raise wire.Refuse("not_found", "no_baseline")
    name = held["runs"][0]["name"]
    run = next((r for r in lab.runs(slug, folder) if r["name"] == name), None)
    if run is None:
        raise wire.Refuse("not_found", "no_baseline")
    kept = lab.kept(held, "sweep.json")
    # `ran`: the command the baseline's job ran Prove with, as a record of what ran. That sweep
    # spent money and ran with `--yes`, and Prove reads `./prove.toml` when no spec is named, so
    # the line is printed as a shell comment: pasted, it runs nothing. A baseline this server did
    # not run has none.
    ran = None
    plan = (lab.plans.get(held.get("plan") or "") or {}).get("plan")
    if held["job"].get("started") is not None and isinstance(plan, dict) and wire.is_money(plan.get("cap_usd")):
        ran = "# " + tools.shown(tools.PROVE, tools.prove(folder, *jobs.sweep_words(plan, name)))
    return 200, {"schema": "poisson.api.baseline/1", "run": lab.without_prove(run),
                 "comparisons": [c["job"]["name"] for c in lab.listed(slug) if c["comparison"].get("before") == name],
                 "prove": None if kept is None else kept[1], "ran": ran}


def comparison_record(lab: labs.Lab, slug: str, folder: Path, held: dict[str, Any]) -> dict[str, Any]:
    """A comparison, served from the documents its job kept: Prove is run
    for neither `diff` nor `check` on a read."""
    job, comparison = held["job"], held["comparison"]
    said = lab.verdict_of(held)
    runs = {r["name"]: r for r in lab.runs(slug, folder)}
    before, after = runs.get(comparison["before"]), runs.get(comparison["after"])
    plan = (lab.plans.get(held.get("plan") or "") or {}).get("plan") or {}
    # A fix job's comparison is of its new side, which ran every scenario the plan covers;
    # the plan's own `scenarios` are the ones re-run on the old code.
    scenarios = plan.get("covers") if plan.get("kind") == FIX else plan.get("scenarios")
    record = lab.record("poisson.api.comparison/1", lab.comparison_id(slug, held), job["name"], job["created_at"], job["by"])
    ran = None
    if lab.kept(held, "diff.json") is not None and before is not None and after is not None:
        ran = tools.shown(tools.PROVE, ["diff", before["prove"]["run_id"], after["prove"]["run_id"], "--json",
                                             "--store", tools.store_of(folder)], folder)
    record.update(
        runs={"before": None if before is None else lab.without_prove(before),
              "after": None if after is None else lab.without_prove(after)},
        arm=comparison.get("arm"), started=job.get("started"), label=comparison.get("label"), files=comparison.get("files"),
        verdict=said["verdict"], sentence=said["sentence"], prove=said["prove"],
        tested={"scenarios": len(scenarios) if isinstance(scenarios, list) else None,
                "conversations": None if after is None else after["episodes"],
                "cost_usd": None if after is None else after["cost_usd"],
                "not_run": not_run(plan.get("leaves_out")),
                # Those of them that were left out because the baseline never ran them.
                NOT_IN_BASELINE: never_ran(plan.get("leaves_out")),
                # The conversations the job planned and the
                # cap it ran under, so a comparison the cap stopped can say how far it got.
                # A fix job's comparison is of one of its two sides: what that side planned and the
                # cap it ran under are the job's own notes of it.
                "planned": comparison["planned"] if plan.get("kind") == FIX and "planned" in comparison else planned(job, plan),
                "cap_usd": comparison["cap_usd"] if plan.get("kind") == FIX and "cap_usd" in comparison else cap_of(job, plan)},
        setup_behind=lab.behind(slug, folder),
        stopped="cap" if job.get("stop_reason") == "cap" else None,
        ran=ran, not_read=said["not_read"],
    )
    # A demo system's comparison says how many conversations a scenario a side its recording
    # holds, for the line that says what size of change its design was let through at.
    demo = importlib.import_module("poisson_labs.demo").of(folder)
    if demo is not None:
        # And which of the demo's two versions its run was of: only the comparison that measured
        # the demo's edit is said to be of an edit the demo made. One that was not played on the
        # demo's recorded replies is `other`; one an earlier version made kept nothing, and gives
        # `None`.
        record["demo"] = {"replicates": demo.replicates, "side": (comparison["demo_side"] or "other") if "demo_side" in comparison else None}
    return record


def not_run(leaves_out: Any) -> list[str] | None:
    """The scenarios a comparison did not run, by id: the plan's
    `leaves_out`, whose items are pairs since contract 1.2 and were ids before it."""
    if not isinstance(leaves_out, list):
        return None
    return [str(one.get("scenario")) if isinstance(one, dict) else str(one) for one in leaves_out]


def never_ran(leaves_out: Any) -> list[str] | None:
    """The scenarios of a plan's `leaves_out` that its baseline never ran, by id."""
    if not isinstance(leaves_out, list):
        return None
    return [str(one.get("scenario")) for one in leaves_out if isinstance(one, dict) and one.get("outcome") == NOT_IN_BASELINE]


def planned(job: dict[str, Any], plan: dict[str, Any]) -> int | None:
    """How many conversations a job planned: Prove's own count from its event log, kept in the
    job's progress, else the plan's `episodes`."""
    for held in ((job.get("progress") or {}).get("episodes_total"), plan.get("episodes")):
        if isinstance(held, wire.Num) and held.isdigit():
            return int(held)
        if isinstance(held, int) and not isinstance(held, bool):
            return held
    return None


def cap_of(job: dict[str, Any], plan: dict[str, Any]) -> str | None:
    for held in ((job.get("progress") or {}).get("cap_usd"), plan.get("cap_usd")):
        if wire.is_money(held):
            return str(held)
    return None


def o32(lab: labs.Lab, req: Request, system: str) -> Any:
    slug, _ = lab.system(system)
    items = []
    for held in lab.listed(slug):
        said = lab.verdict_of(held)
        record = lab.record("", lab.comparison_id(slug, held), held["job"]["name"], held["job"]["created_at"], held["job"]["by"])
        del record["schema"]
        items.append({**record, "label": held["comparison"].get("label"), "verdict": said["verdict"], "sentence": said["sentence"]})
    more = wire.cloud_feature("timeline") if len(lab.comparisons(slug)) > labs.LISTED else None
    return 200, paged(lab, req, "comparison", items, more=more)


def o33(lab: labs.Lab, req: Request, comparison: str) -> Any:
    try:
        slug, held = lab.comparison(comparison)
    except wire.Refuse as refused:
        return 200, imports.comparison_record(imported_comparison(lab, comparison, refused))
    return 200, comparison_record(lab, slug, lab.folders()[slug], held)


def o34(lab: labs.Lab, req: Request, comparison: str) -> Any:
    slug, held = lab.comparison(comparison)
    kept = edits.kept(held["comparison"])
    if kept is not None:
        return 200, {"schema": "poisson.api.diff_text/1", "files": kept}
    # A comparison an earlier version made kept no edit. Between two commits the diff is what it
    # was; an uncommitted edit is gone or changed since, and what the folder holds now is not it.
    folder = lab.folders()[slug]
    commits = {run["name"]: run.get("commit") for run in lab.run_names(slug).values()}
    before, after = commits.get(held["comparison"]["before"]), commits.get(held["comparison"]["after"])
    committed = isinstance(before, dict) and isinstance(after, dict) and after.get("dirty") is False and before.get("sha") != after.get("sha")
    out = []
    top = tools.checkout_top(folder) or folder          # git names a file from the checkout's top
    for path in held["comparison"].get("files") or []:
        text = tools.git(top, "diff", str(before.get("sha")), str(after.get("sha")), "--", path) \
            if committed and isinstance(before, dict) and isinstance(after, dict) and isinstance(path, str) else None
        out.append({"path": path, "text": text})
    return 200, {"schema": "poisson.api.diff_text/1", "files": out}


def o35(lab: labs.Lab, req: Request, comparison: str) -> Any:
    try:
        slug, held = lab.comparison(comparison)
    except wire.Refuse as refused:
        return 200, imports.check(imported_comparison(lab, comparison, refused))
    kept = lab.kept(held, "check.json")
    check = None if kept is None else kept[1]
    setup = setups.read(lab.folders()[slug])
    # The word Prove's check ran under, as Prove prints it: one string (`worse`, `any`, `higher`,
    # `lower`). As the repo's own list where its setup lists that word: a check that ran before the
    # list was written, or under another word, did not ask what the list asks.
    said = wire.plain(check).get("fail_on") if isinstance(check, dict) else None
    word = said if isinstance(said, str) and said else None
    listed = setup.get("check", "fail_on") if setup is not None else None
    fail_on = listed if word is not None and listed == [word] else word
    return 200, {"schema": "poisson.api.check/1", "check": check, "fail_on": fail_on}


# --- where runs die, and one conversation ---------------------------------------------------------


def timings_of(req: Request) -> list[str]:
    """The `timings_of` values, each `HASH:REPLICATE` in Trace's own form.
    A badly formed value, and more than 20, is refused before any tool is run."""
    values = req.query.get("timings_of") or []
    for value in values:
        config_hash, colon, replicate = value.rpartition(":")
        if not colon or not config_hash or not (replicate.isascii() and replicate.isdigit()):
            raise wire.Refuse("bad_request", "timings_of")
    if len(values) > MAX_TIMINGS:
        raise wire.Refuse("bad_request", "timings_of")
    return values


def trace_events(folder: Path, *runs: list[dict[str, Any]]) -> list[str]:
    """The `--event=NAME` words of a Trace command over these runs' rows: one for each failure of the
    system's setup that a conversation of one of the runs ended with. The failures are the ones
    Prove's gate is asked about: `[outcomes] failure` in the file's order, then `app_error`,
    which every run can end with. Trace refuses a name none of the runs carries. The option and the
    name are one word, so a name that begins with a dash is read as a name."""
    from poisson_labs.runs import _spec as specs

    setup = setups.read(folder)
    carried = {row.get("outcome") for rows in runs for row in rows}
    return [f"--event={event}" for event in specs.failures((setup.table if setup is not None else None) or {}) if event in carried]


def held_by(rows: list[dict[str, Any]], timings: list[str]) -> list[str]:
    """The `timings_of` values that name a conversation of these rows, in the order given."""
    held = {f"{row.get('config_hash')}:{row.get('replicate_index')}" for row in rows}
    return [value for value in timings if f"{value.rpartition(':')[0]}:{int(value.rpartition(':')[2])}" in held]


def where_side(lab: labs.Lab, folder: Path, run: dict[str, Any], scenario: str | None, timings: list[str],
               *, own_only: bool = False, read: dict[str, list[dict[str, Any]]] | None = None,
               scoped: set[str] | None = None) -> tuple[dict[str, Any], str | None]:
    """One run's side of "where runs die": Trace's own document as printed, and beside it the
    server's counts of the run's rows. A run with no captured steps says so, and names the setting
    that turns capture on; it is never drawn as an empty curve. A scenario the run did not run is
    `not_found` for a run asked alone; as one side of a comparison that side has no document.

    A read asked for one scenario covers that scenario and no more. A run that holds the
    scenario alone is read whole, since the whole run is then what was asked. A run that holds
    others is read through Trace's own filter, `--scenario NAME`, and the counts beside the
    document are of that scenario's rows; `scoped`, when given, gains the run's id. Trace takes
    a name that is not empty, is at most 80 characters and is one line with no control character
    but the tab, and matches it exactly: a name outside those limits is refused here, 400
    `bad_value`, and Trace is not run. With the filter on, a `timings_of` value that names a
    conversation of another scenario is left out, as Trace would refuse it; and a question Trace
    can read and cannot answer on that scenario (its exit code 1) is `not_found` for a run asked
    alone, and no document for one side of a comparison.

    Trace keeps no default for what a failure is: with no `trace.toml` it refuses a command that
    names no `--event`, and it refuses an event no conversation of the run ended with. So the
    command names the failures the run carries (`trace_events`), and a run that carries
    none of them is not given to Trace: its side has no document, and the step counts say what
    the run did."""
    if not run["captured"]["steps"]:
        return {"captured": False, "setting": setups.CAPTURE_SETTING, "where": None, "steps": None}, None
    run_id = run["prove"]["run_id"]
    rows = tools.rows(folder, run_id)
    filtered = False
    if scenario is not None:
        every = len(rows)
        rows = [row for row in rows if tools.scenario_of(row) == scenario]
        if not rows and own_only:
            return {"captured": True, "setting": None, "where": None, "steps": None}, None
        if not rows:
            raise wire.Refuse("not_found")
        filtered = len(rows) != every
        if filtered and not tools.trace_takes_scenario(scenario):
            raise wire.Refuse("bad_request", "bad_value")
    if read is not None:
        read[run_id] = rows                              # the rows this side was read from, for the caller
    if filtered and scoped is not None:
        scoped.add(run_id)
    if own_only or filtered:
        timings = held_by(rows, timings)
    events = trace_events(folder, rows)
    if not events:
        return {"captured": True, "setting": None, "where": None, "steps": labs.step_counts(rows)}, None
    args = ["where", run_id, *events, "--json", "--by", "step", *([f"--scenario={scenario}"] if filtered and scenario is not None else []),
            "--store", tools.trace_store(folder)]
    for value in timings:
        args += ["--timings-of", value]
    if not filtered:
        _, doc = tools.document(tools.TRACE, args, folder)
    else:
        found = tools.answered(tools.TRACE, args, folder)
        if found is None and not own_only:
            raise wire.Refuse("not_found")
        if found is None:
            return {"captured": True, "setting": None, "where": None, "steps": labs.step_counts(rows)}, None
        _, doc = found
    doc = tools.without_store_path(doc, folder)
    return {"captured": True, "setting": None, "where": doc, "steps": labs.step_counts(rows)}, tools.shown(tools.TRACE, args, folder)


def o36(lab: labs.Lab, req: Request, run: str) -> Any:
    timings, scenario = timings_of(req), req.one("scenario")
    try:
        _, folder, record = lab.run(run)
    except wire.Refuse as refused:
        return 200, imports.where_side(*imported_run(lab, run, refused))
    side, ran = where_side(lab, folder, record, scenario, timings)
    return 200, {"schema": "poisson.api.where/1", **side, "ran": ran}


def hazard_ratio(req: Request) -> str | None:
    """`max_mde_hr`: the hazard ratio worth catching, a decimal above 1 as text, since a
    ratio of 1 is no change. It is passed to Trace as given."""
    value = req.one("max_mde_hr")
    if value is None:
        return None
    if not re.fullmatch(r"[0-9]+(\.[0-9]+)?", value) or Decimal(value) <= 1:
        raise wire.Refuse("bad_request", "max_mde_hr")
    return value


def o37(lab: labs.Lab, req: Request, comparison: str) -> Any:
    timings, scenario, ratio = timings_of(req), req.one("scenario"), hazard_ratio(req)
    try:
        slug, held = lab.comparison(comparison)
    except wire.Refuse as refused:
        return 200, imports.where_pair(imported_comparison(lab, comparison, refused))
    folder = lab.folders()[slug]
    runs = {r["name"]: r for r in lab.runs(slug, folder)}
    sides: dict[str, dict[str, Any]] = {}
    read: dict[str, list[dict[str, Any]]] = {}
    scoped: set[str] = set()
    ran = None
    for word in ("before", "after"):
        run = runs.get(held["comparison"][word])
        if run is None:
            sides[word] = {"captured": False, "setting": setups.CAPTURE_SETTING, "where": None, "steps": None}
        else:
            sides[word], ran_side = where_side(lab, folder, run, scenario, timings, own_only=True, read=read, scoped=scoped)
            ran = ran_side or ran
    if scenario is not None and all(side["captured"] and side["steps"] is None for side in sides.values()):
        raise wire.Refuse("not_found")
    # Trace's compare is run only when a ratio is asked for, at that ratio:
    # without it `compare` is `null`, and a client says Trace was not asked.
    # It names the failures either run carries, as Trace's compare takes them; with none on
    # either side there is nothing to compare, and Trace is not run.
    compare, refused = None, False
    if ratio is not None and all(side["captured"] and side["steps"] is not None for side in sides.values()):
        ids = [runs[held["comparison"][word]]["prove"]["run_id"] for word in ("before", "after")]
        events = trace_events(folder, *(read.get(run_id, []) for run_id in ids))
    else:
        events = []
    if events and not scoped:
        args = ["compare", *ids, *events, "--json", "--by", "step", "--max-mde-hr", ratio, "--store", tools.trace_store(folder)]
        for value in timings:
            args += ["--timings-of", value]
        _, compare = tools.document(tools.TRACE, args, folder)
        compare = tools.without_store_path(compare, folder)
        ran = tools.shown(tools.TRACE, args, folder)
    elif events and scenario is not None:
        # One side or both hold other scenarios too: Trace compares that scenario's conversations
        # alone, and is given only the `timings_of` values that name one of them. A pair of
        # subsets Trace cannot compare (no failure it can place on either, no cell in common) is
        # its exit code 1: there is then no comparison, and each side's own reading stands.
        args = ["compare", *ids, *events, "--json", "--by", "step", "--max-mde-hr", ratio, f"--scenario={scenario}",
                "--store", tools.trace_store(folder)]
        for value in held_by([row for run_id in ids for row in read.get(run_id, [])], timings):
            args += ["--timings-of", value]
        found = tools.answered(tools.TRACE, args, folder)
        if found is not None:
            compare = tools.without_store_path(found[1], folder)
            ran = tools.shown(tools.TRACE, args, folder)
        else:
            refused = True
    # Why `compare` is null, beside it: Trace asked for the one scenario gave no comparison
    # (`trace_refused`), or it was not asked; null beside Trace's document.
    not_read = None if compare is not None else {"reason": "trace_refused" if refused else "not_asked", "found": None}
    return 200, {"schema": "poisson.api.where/1", "before": sides["before"], "after": sides["after"], "compare": compare,
                 "compare_not_read": not_read, "ran": ran}


def in_flight_rows(lab: labs.Lab, folder: Path, record: dict[str, Any], scenario: str | None, step: str | None,
                   outcome: str | None) -> list[dict[str, Any]]:
    """The conversations of a run still being written, as far as Prove's reader gives them: a
    run it cannot read yet has none so far."""
    try:
        held = lab.rows(folder, record)
    except wire.Refuse:
        return []
    return [served for _, served in held
            if (scenario is None or served["scenario"] == scenario) and (outcome is None or served["outcome"] == outcome)
            and (step is None or served["ended_at"] == step)]


def o38(lab: labs.Lab, req: Request, run: str) -> Any:
    scenario, step, outcome = req.one("scenario"), req.one("step"), req.one("outcome")
    try:
        _, folder, record = lab.run(run)
    except wire.Refuse as refused:
        # A running job's own run is no run of the list yet, and the conversations it has
        # finished so far are served under the name the job will hold it by.
        flying = lab.run_in_flight(run) if refused.error == "not_found" else None
        if flying is not None:
            folder, record = flying
            return 200, paged(lab, req, "row", in_flight_rows(lab, folder, record, scenario, step, outcome), records=False, extra={"ran": None})
        held, side = imported_run(lab, run, refused)
        kept = [row for row in imports.rows(held, side)
                if (scenario is None or row.get("scenario") == scenario) and (outcome is None or row.get("outcome") == outcome)
                and (step is None or row.get("ended_at") == step)]
        return 200, paged(lab, req, "row", kept, records=False, extra={"ran": None})
    items = []
    for row, served in lab.rows(folder, record):
        if scenario is not None and served["scenario"] != scenario:
            continue
        if outcome is not None and served["outcome"] != outcome:
            continue
        if step is not None and served["ended_at"] != step:
            steps = tools.steps_of(tools.spans_of(row)) if step.isdigit() else None
            if not steps or len(steps) - 1 != int(step):
                continue
        items.append(served)
    # `ran`: the rows are read through Prove's own Python reader,
    # which is no command, so there is no line to give.
    return 200, paged(lab, req, "row", items, records=False, extra={"ran": None})


def first_difference(mine: list[str] | None, theirs: list[str] | None) -> int | None:
    """The first place two conversations' step names differ. A step on one side and none on the
    other is a difference: when one list is the start of the other it is the length of the
    shorter, and `None` only when the two are equal."""
    if mine is None or theirs is None:
        return None
    for index in range(max(len(mine), len(theirs))):
        if index >= len(mine) or index >= len(theirs) or mine[index] != theirs[index]:
            return index
    return None


def find_row(lab: labs.Lab, folder: Path, record: dict[str, Any], key: str) -> tuple[dict[str, Any], dict[str, Any]]:
    for row, served in lab.rows(folder, record):
        if served["id"] == key:
            return row, served
    raise wire.Refuse("not_found")


def o39(lab: labs.Lab, req: Request, run: str, row: str) -> Any:
    try:
        slug, folder, record = lab.run(run)
    except wire.Refuse as refused:
        return 200, imports.row(*imported_run(lab, run, refused), row)
    stored, served = find_row(lab, folder, record, row)
    spans = tools.spans_of(stored)
    steps = tools.steps_of(spans)
    span_docs = None
    if spans is not None:
        starts = [s.get("start_ns") for s in spans if isinstance(s.get("start_ns"), int)]
        zero = min(starts) if starts else 0
        span_docs = []
        for span in spans:
            start, end = span.get("start_ns"), span.get("end_ns")
            ended = isinstance(end, int) and isinstance(start, int)
            failed = bool(span.get("error"))
            span_docs.append({
                "id": tools.written_id(span.get("span_id")), "parent": tools.written_id(span.get("parent_id")),
                "kind": span.get("kind"), "name": span.get("name"),
                "start_ms": (start - zero) // 1_000_000 if isinstance(start, int) else None,
                "duration_ms": (end - start) // 1_000_000 if ended else None,
                "status": "unknown" if not ended else ("error" if failed else "ok"),
                "error_type": tools.error_type(span.get("error")) if ended and failed else None,
            })
    pair = None
    side = next(((held, "after" if held["comparison"]["before"] == record["name"] else "before") for held in lab.comparisons(slug)
                 if record["name"] in (held["comparison"]["before"], held["comparison"]["after"])), None)
    if side is not None:
        other_name = side[0]["comparison"][side[1]]
        other = next((r for r in lab.runs(slug, folder) if r["name"] == other_name), None)
        for other_row, other_served in lab.rows(folder, other) if other is not None else []:
            if (other_served["config_hash"], other_served["replicate"]) == (served["config_hash"], served["replicate"]):
                their_spans = tools.spans_of(other_row)
                theirs = tools.steps_of(their_spans)
                pair = {"row": other_served["id"], "run": other_name,
                        "first_difference": first_difference(None if steps is None else tools.step_names(spans, steps),
                                                             None if theirs is None else tools.step_names(their_spans, theirs))}
                break
    return 200, {"schema": "poisson.api.row/1", **served,
                 "steps": None if steps is None else [{"name": name, "kind": s.get("kind")}
                                                      for s, name in zip(steps, tools.step_names(spans, steps), strict=True)],
                 "spans": span_docs, "pair": pair}


def o40(lab: labs.Lab, req: Request, run: str, row: str) -> Any:
    limit_text = req.one("max_bytes")
    limit = 4000
    if limit_text is not None:
        if not (limit_text.isascii() and limit_text.isdigit()) or not 1 <= int(limit_text) <= 20000:
            raise wire.Refuse("bad_request", "max_bytes")
        limit = int(limit_text)
    try:
        _, folder, record = lab.run(run)
    except wire.Refuse as refused:
        return 200, imports.content(*imported_run(lab, run, refused), row)
    stored, _ = find_row(lab, folder, record, row)
    if not record["captured"]["text"]:
        # Text that was not captured is said, with the setup key that turns it on, as a run's
        # "where runs die" read says it of steps. Nothing of the row is given as text.
        return 200, {"schema": "poisson.api.content/1", "captured": False, "items": [], "setting": setups.CONTENT_SETTING}
    spans = tools.spans_of(stored) or []
    steps = tools.steps_of(spans) or []
    place = {id(span): index for index, span in enumerate(steps)}

    def wrapped(value: Any) -> dict[str, Any]:
        """Captured text, wrapped and cut. It is the agent's, never the lab's."""
        text = value if isinstance(value, str) else wire.dumps(value)
        data = text.encode("utf-8")
        if len(data) <= limit:
            return {"untrusted": True, "text": text, "truncated": False}
        return {"untrusted": True, "text": data[:limit].decode("utf-8", "ignore"), "truncated": True}

    items = []
    texts = tools.texts_of(spans)
    for span in spans:
        prompt, output = texts[id(span)]
        for role, held in (("prompt", prompt), ("output", output), ("error", span.get("error"))):
            if held is not None and held != "":
                items.append({"step": place.get(id(span)), "span_id": tools.written_id(span.get("span_id")), "role": role,
                              "content": wrapped(held)})
    # What the customer was told, where the last text of a turn is something else. An answer of the
    # agent's own code is an output of no span; one a model wrote is a second output of its call.
    for step, span, answer in tools.answers_told(stored, spans, steps):
        items.append({"step": step, "span_id": None if span is None else tools.written_id(span.get("span_id")), "role": "output",
                      "content": wrapped(answer)})
    if stored.get("error") and not any(span.get("error") for span in spans):
        items.append({"step": None, "span_id": None, "role": "error", "content": wrapped(stored["error"])})
    return 200, {"schema": "poisson.api.content/1", "captured": True, "items": items, "setting": None}


def o44(lab: labs.Lab, req: Request, comparison: str) -> Any:
    scenario = req.one("scenario")
    try:
        slug, held = lab.comparison(comparison)
    except wire.Refuse as refused:
        kept = [pair for pair in imports.pairs(imported_comparison(lab, comparison, refused))
                if scenario is None or pair.get("scenario") == scenario]
        return 200, paged(lab, req, "pair", kept, records=False, extra={"ran": None})
    folder = lab.folders()[slug]
    names = (held["comparison"]["before"], held["comparison"]["after"])
    # The comparison's runs are the lab's own: its jobs say which Prove runs they are, so Prove
    # is not asked for its list of runs. A run it did not make is still found in that list.
    runs = lab.own_runs(slug, folder, names)
    state = None
    if runs is not None:
        store = Path(tools.store_of(folder))
        state = tuple(labs.folder_state(store / runs[name]["prove"]["run_id"]) for name in names)
        kept = lab.pairs_kept((held["job"]["name"], scenario), state) if None not in state else None
        if kept is not None:
            return 200, paged(lab, req, "pair", kept, records=False, extra={"ran": None})
    else:
        runs = {r["name"]: r for r in lab.runs(slug, folder)}
    sides: dict[str, dict[tuple[str, Any], dict[str, Any]]] = {}
    for word in ("before", "after"):
        run = runs.get(held["comparison"][word])
        sides[word] = {}
        for _, served in lab.rows(folder, run) if run is not None else []:
            if served["scenario"] is not None and (scenario is None or served["scenario"] == scenario):
                sides[word][(served["scenario"], served["seed"])] = {
                    "row": served["id"], "outcome": served["outcome"], "ended_at": served["ended_at"],
                    "config_hash": served["config_hash"], "replicate": served["replicate"]}
    keys = sorted(set(sides["before"]) | set(sides["after"]), key=lambda k: (k[0], k[1] if isinstance(k[1], int) else -1))
    items = [{"scenario": name, "seed": seed, "before": sides["before"].get((name, seed)), "after": sides["after"].get((name, seed))}
             for name, seed in keys]
    if state is not None and None not in state:
        lab.keep_pairs((held["job"]["name"], scenario), state, items)
    return 200, paged(lab, req, "pair", items, records=False, extra={"ran": None})


# --- wording, result files, the result record -----------------------------------------------------


WORDING_FOLDER = "wording"
WORDING_SCHEMA = "poisson.lab.wording/1"
SERVER_LOG = "server.log"
#: One wording is asked for at a time, so two tabs asking for the same record pay once.
WORDING_LOCK = threading.Lock()


def api_wording_choice(model: Any) -> Any:
    """What was chosen, when the wording model is an API model, or `None`: with the model on
    this machine and with no model. The model says it of itself (`choice`); nothing is called."""
    chosen = getattr(model, "choice", None)
    return chosen if getattr(chosen, "kind", None) == "api" else None


def wording_path(lab: labs.Lab, record: str, part: str) -> Path:
    name = hashlib.sha256(f"{record}\x00{part}".encode()).hexdigest()
    return lab.home / WORDING_FOLDER / f"{name}.json"


def kept_wording(lab: labs.Lab, record: str, part: str) -> dict[str, Any] | None:
    """The answer kept for a record and part, or `None`."""
    try:
        held = json.loads(files.read_text(wording_path(lab, record, part)) or "")
    except ValueError:
        return None
    if not isinstance(held, dict) or held.get("schema") != WORDING_SCHEMA or held.get("record") != record or held.get("part") != part:
        return None
    if held.get("sentence") is not None and not isinstance(held["sentence"], str):
        return None
    return held


def keep_wording(lab: labs.Lab, record: str, part: str, answer: dict[str, Any]) -> None:
    """Keep a model's answer, the sentence or the dropped sentence's `null`, in the lab's home:
    a reload, a second tab, a retry and a restart then pay nothing more."""
    path = wording_path(lab, record, part)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    document = {"schema": WORDING_SCHEMA, "record": record, "part": part, "sentence": answer["sentence"],
                "checked": answer["checked"], "worded_by": answer["worded_by"], "at": wire.utc(lab.clock())}
    scratch = path.with_suffix(".tmp")
    scratch.write_text(json.dumps(document) + "\n", encoding="utf-8")
    scratch.chmod(0o600)
    os.replace(scratch, path)


def server_log(lab: labs.Lab, line: str, more_keys: Any = ()) -> None:
    """One line in the local server's own log, `server.log` in the lab's home, with the value of
    every key removed. Writing it never fails the call it is written for."""
    for value in jobs.key_values(None, None, more_keys):
        line = line.replace(value, "[removed]")
    line = " ".join(line.split())
    try:
        path = lab.home / SERVER_LOG
        with open(os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600), "a", encoding="utf-8") as out:
            out.write(f"{wire.utc(lab.clock())} {line}\n")
    except OSError:
        pass


def wording_offer(chosen: Any, request: Any) -> dict[str, Any]:
    """What asking would call and roughly cost: the model, its provider, and one call's cost at
    the price table's rates, `null` for a model the table has no row of."""
    try:
        chooser = importlib.import_module("poisson_labs.model._lab")
        about = chooser.about_word_cost(chosen, request)
    except Exception:  # noqa: BLE001 - an offer with no figure still names the model
        about = None
    return {"model": str(chosen.model), "provider": str(chosen.provider), "about_usd": None if about is None else tape_money(about)}


def tape_money(amount: Decimal) -> str:
    return importlib.import_module("poisson_labs.tape").money(amount)


#: The clients the wording call words nothing for: they get the tool's fixed lines only.
WORDED_BY_NO_MODEL = ("mcp", runner.ACTION)


def o41(lab: labs.Lab, req: Request) -> Any:
    data = req.fields(("record", "part", "ask"), ("record", "part"))
    if not isinstance(data["record"], str) or not isinstance(data["part"], str) or not isinstance(data.get("ask", False), bool):
        raise wire.Refuse("bad_request", "bad_value")
    if data["part"] != "verdict":
        raise wire.Refuse("bad_request", "unknown_part")    # the one part
    slug, held = lab.comparison(data["record"])
    answer: dict[str, Any] = {"schema": "poisson.api.wording/1", "sentence": None, "worded_by": None, "checked": None, "lines": None,
                              "offer": None, "kept": False}
    folder = lab.folders()[slug]
    comparison = wire.plain(comparison_record(lab, slug, folder, held))
    if comparison["not_read"] is not None or comparison["prove"] is None:
        return 200, answer
    try:
        words = importlib.import_module("poisson_labs.words")
        try:
            beside = known_beside(lab, slug, folder, held, comparison)
        except Exception as error:  # noqa: BLE001 - what is known beside the document is more to say, and the answer stands without it
            server_log(lab, f"reading what was edited since a change was measured failed: {type(error).__name__}: {error}")
            beside = {}
        told = words.change(comparison, **beside, whole=True)
        answer["lines"] = [line.text for line in told.lines]
    except Exception:  # noqa: BLE001 - with no words layer there are no fixed lines and no sentence check
        words, told = None, None
    # The tool's lines are the whole answer for the `mcp` client, whose own model words them,
    # and for the pull request check's client, whose runs are held to a month's cap that a
    # wording call is no part of: neither is worded by a model, asked for or not.
    if req.client in WORDED_BY_NO_MODEL:
        return 200, answer
    model = wording_model(lab)
    chosen = api_wording_choice(model)
    # The keyless demo's system never calls an API model and offers none: it spends nothing
    # and reads no key. The model on this machine costs nothing, and words there as anywhere.
    if chosen is not None and demo_system(folder):
        return 200, answer
    if chosen is None:
        # The model on this machine costs nothing to ask: it is asked on every call.
        if model is not None:
            answer.update(word_now(lab, model, comparison, answer, words, told, ())[0])
        return 200, answer
    record, part = held["job"]["name"], data["part"]
    with WORDING_LOCK:
        kept = kept_wording(lab, record, part)
        if kept is not None:
            answer.update(sentence=kept["sentence"], checked=bool(kept.get("checked")), worded_by=kept.get("worded_by"), kept=True)
            return 200, answer
        request = word_request(comparison, tuple(answer["lines"] or ()), told)
        if data.get("ask") is not True:
            # An API model costs money: it is called only when asked, and the answer says what
            # asking would call and roughly cost.
            answer["offer"] = wording_offer(chosen, request)
            return 200, answer
        said, failed = word_now(lab, model, comparison, answer, words, told, (getattr(chosen, "key_env", None),))
        answer.update(said)
        if not failed:
            keep_wording(lab, record, part, answer)
    return 200, answer


def known_beside(lab: labs.Lab, slug: str, folder: Path, held: dict[str, Any], comparison: dict[str, Any]) -> dict[str, Any]:
    """What the answer for a comparison says that is not in its document, as the chat reads it for
    itself: the files edited since, the changes before it, and whether the demo made its run."""
    reads = importlib.import_module("poisson_labs.reads")
    records = {one["job"]["name"]: one for one in lab.listed(slug)}
    listed = [{"name": name, "verdict": lab.verdict_of(one)["verdict"]} for name, one in records.items()]

    def before(name: str) -> dict[str, Any]:
        return wire.plain(comparison_record(lab, slug, folder, records[name]))

    plan = (lab.plans.get(held.get("plan") or "") or {}).get("plan")
    return {"since": reads.edited_since(comparison, listed, folder, lambda: edits.kept(held["comparison"])),
            "earlier": reads.earlier_changes(comparison, listed, before),
            "own": "demo" in comparison and reads.demo_own(wire.plain(plan))}


def demo_system(folder: Path) -> bool:
    try:
        return importlib.import_module("poisson_labs.demo").of(folder) is not None
    except Exception:  # noqa: BLE001 - with no demo in this version no folder is its system
        return False


def word_now(lab: labs.Lab, model: Any, comparison: dict[str, Any], answer: dict[str, Any], words: Any, told: Any,
             more_keys: Any) -> tuple[dict[str, Any], bool]:
    """Ask the model once: what goes into the answer, and whether the wording failed. What the
    model said is shown only as the words layer's guard leaves it. A wording that fails is
    written to the server's log and the tool's lines stand."""
    out: dict[str, Any] = {"worded_by": {"model": str(getattr(model, "name", None)), "where": str(getattr(model, "where", None))},
                           "checked": False}
    try:
        request = word_request(comparison, tuple(answer["lines"] or ()), told)
        result = model.word(request, cancel=None)
        if result.sentences is None:
            # No sentence. A reply that used tokens was a reply the model's access dropped, and
            # it is not asked for again; with no tokens there was no reply at all, which is a
            # failure: logged, and asked again when asked again.
            failed = getattr(result, "usage", None) is None
            if failed:
                server_log(lab, "wording the answer failed: the model gave no reply.", more_keys)
            return out, failed
        # The one check is the words layer's guard with the ban on numbers, with the allowed set
        # the words layer builds for this record: a model's sentence
        # holds no number, the tool's own among them, since every number is in the fixed lines. A
        # sentence that fails is dropped whole: never repaired, never shown in part, never asked
        # again.
        shown = words.guard_no_numbers(tuple(result.sentences), told).shown if words is not None else None
    except Exception as error:  # noqa: BLE001 - a model that fails says nothing; the failure is logged, never silent
        server_log(lab, f"wording the answer failed: {type(error).__name__}: {error}", more_keys)
        return out, True
    if shown is not None:
        out.update(sentence=" ".join(shown), checked=True)
    return out, False


def o42(lab: labs.Lab, req: Request) -> Any:
    data = req.fields(("path", "by"), ("path",))
    path = data["path"]
    if not isinstance(path, str) or not os.path.isabs(path) or "\x00" in path:
        raise wire.Refuse("bad_request", "bad_value")
    return 202, engine_job(lab, req, "import", None, path, by_name(data))


def o43(lab: labs.Lab, req: Request, record: str) -> Any:
    return 200, results.preview(lab, record, req.one("system"), req.one("hunt"))


def o45(lab: labs.Lab, req: Request) -> Any:
    req.fields(())
    code, made = lab.new_code()
    document = {"schema": "poisson.api.session_code/1", "code": code, "url": f"{lab.origin()}/?code={code}",
                "expires_at": wire.utc(made + timedelta(seconds=labs.CODE_SECONDS))}
    if req.key is not None:
        lab.keys[req.key] = {"digest": req.digest, "kind": "code", "document": document, "made": lab.clock(), "seconds": labs.CODE_SECONDS,
                             "call": req.call}
    return 201, document


def o46(lab: labs.Lab, req: Request) -> Any:
    return 200, Text(results.format_markdown(), "text/markdown")


def o46_html(lab: labs.Lab, req: Request) -> Any:
    return 200, Text(results.format_html(), "text/html")


def replay(lab: labs.Lab, made: dict[str, Any]) -> Any:
    """The first answer again, for an `Idempotency-Key` sent twice with the same body: the
    record as it stands now, with the status it was first answered with."""
    kind = made["kind"]
    if callable(made.get("now")):
        # A record of a call contract 1.2 added: its family says how it stands now.
        return made.get("status", 201), made["now"]()
    if kind == "plan":
        return 201, plan_served(lab.plans[made["name"]]["plan"])
    if kind == "job":
        return 202, job_served(lab, made["name"])
    if kind == "system":
        return made.get("status", 201), lab.system_record(*lab.system(made["name"]))
    return 201, made["document"]


# --- the table ------------------------------------------------------------------------------------

LIST_QUERY = ("limit", "cursor")
#: Each open call: its function, the scope it needs (`None`: no token), whether it makes or starts
#: something, and the query fields it takes.
ROUTES: dict[tuple[str, str], tuple[Any, str | None, bool, tuple[str, ...]]] = {
    ("O1", "/health"): (o1, None, False, ()),
    ("O2", "/contract"): (o2, None, False, ()),
    ("O3", "/whoami"): (o3, "read", False, ()),
    ("O4", "/doctor"): (o4, "read", False, ()),
    ("O5", "/keys"): (o5, "read", False, ("system",)),
    ("O6", "/systems"): (o6, "read", False, LIST_QUERY),
    ("O7", "/systems/{system}"): (o7, "read", False, ()),
    ("O8", "/systems"): (o8, "plan", True, ()),
    ("O9", "/systems/{system}/setup"): (o9, "read", False, ()),
    ("O10", "/setup/check"): (o10, "read", False, ()),
    ("O11", "/systems/{system}/setup/proposals"): (o11, "write", True, ()),
    ("O12", "/systems/{system}/setup"): (o12, "write", False, ()),
    ("O13", "/systems/{system}/setup/changes"): (o13, "read", False, LIST_QUERY),
    ("O14", "/systems/{system}/setup/changes/{change}/accept"): (o14, "write", False, ()),
    ("O15", "/systems/{system}/setup/changes/{change}/skip"): (o15, "write", False, ()),
    ("O16", "/systems/{system}/send"): (o16, "read", False, ()),
    ("O17", "/systems/{system}/send"): (o17, "write", False, ()),
    ("O18", "/systems/{system}/map"): (o18, "read", False, ()),
    ("O19", "/systems/{system}/downstream"): (o19, "read", False, ()),
    ("O20", "/systems/{system}/plans"): (o20, "plan", True, ()),
    ("O21", "/systems/{system}/plans"): (o21, "read", False, LIST_QUERY),
    ("O22", "/plans/{plan}"): (o22, "read", False, ()),
    ("O23", "/plans/{plan}/revise"): (o23, "plan", True, ()),
    ("O24", "/plans/{plan}/start"): (o24, "approve", True, ()),
    ("O25", "/jobs"): (o25, "read", False, (*LIST_QUERY, "system")),
    ("O26", "/jobs/{job}"): (o26, "read", False, ()),
    ("O27", "/jobs/{job}/log"): (o27, "read", False, LIST_QUERY),
    ("O28", "/jobs/{job}/stop"): (o28, "approve", False, ()),
    ("O29", "/systems/{system}/runs"): (o29, "read", False, LIST_QUERY),
    ("O30", "/runs/{run}"): (o30, "read", False, ()),
    ("O31", "/systems/{system}/baseline"): (o31, "read", False, ()),
    ("O32", "/systems/{system}/comparisons"): (o32, "read", False, LIST_QUERY),
    ("O33", "/comparisons/{comparison}"): (o33, "read", False, ()),
    ("O34", "/comparisons/{comparison}/diff"): (o34, "read", False, ()),
    ("O35", "/comparisons/{comparison}/check"): (o35, "read", False, ()),
    ("O36", "/runs/{run}/where"): (o36, "read", False, ("scenario", "timings_of")),
    ("O37", "/comparisons/{comparison}/where"): (o37, "read", False, ("scenario", "timings_of", "max_mde_hr")),
    ("O38", "/runs/{run}/rows"): (o38, "read", False, (*LIST_QUERY, "scenario", "step", "outcome")),
    ("O39", "/runs/{run}/rows/{row}"): (o39, "read", False, ()),
    ("O40", "/runs/{run}/rows/{row}/content"): (o40, "content", False, ("max_bytes",)),
    ("O41", "/wording"): (o41, "read", False, ()),
    ("O42", "/imports"): (o42, "write", True, ()),
    ("O43", "/results/{record}/preview"): (o43, "read", False, ("system", "hunt")),
    ("O44", "/comparisons/{comparison}/rows"): (o44, "read", False, (*LIST_QUERY, "scenario")),
    ("O45", "/session/code"): (o45, "session", True, ()),
    ("O46", "/results/format"): (o46, None, False, ()),
    ("O46", "/results/format.html"): (o46_html, None, False, ()),
}


#: The calls that change something and make nothing: with the calls that make something, they are
#: the ones answered one at a time. The read of a system's setup changes is a `GET` that
#: writes (a citation that only moved).
CHANGES = ("O12", "O13", "O14", "O15", "O17", "O28")
#: The calls that need neither client header: both forms of `GET /results/format`.
HEADERLESS = ("O46",)


def changes() -> tuple[str, ...]:
    return CHANGES + new.changes()


def not_yet(method: str, parts: list[str]) -> str | None:
    """The sentence an unserved path answers with, when it has one of its own (`_new.not_yet`)."""
    return new.not_yet(method, parts)


def route(method: str, parts: list[str]) -> tuple[str, Any, str | None, bool, tuple[str, ...], list[str]] | None:
    """The open call a method and path is, with the parts its braces took. A call contract 1.2
    added is one only while this server serves it: until then its path is no
    call here, and answers `not_in_this_version` as any other."""
    for id, verb, pattern in contract.OPEN:
        if verb != method:
            continue
        taken = contract.matches(pattern, parts)
        if taken is not None:
            function, scope, creating, query = ROUTES[(id, pattern)]
            return id, function, scope, creating, query, taken
    served = None
    for id, verb, pattern in contract.NEW_OPEN:
        if verb != method:
            continue
        taken = contract.matches(pattern, parts)
        if taken is not None:
            served = new.served() if served is None else served
            if id not in served:
                return None
            function, scope, creating, query = new.routes()[(id, pattern)]
            return id, function, scope, creating, query, taken
    return None


def new_worker(lab: labs.Lab) -> jobs.Worker:
    return jobs.Worker(lab)


# The families of calls contract 1.2 adds read this module's own helpers, so they are brought in
# only once everything above is there.
from . import _new as new  # noqa: E402
