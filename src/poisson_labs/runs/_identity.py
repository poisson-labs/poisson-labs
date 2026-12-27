"""Which agent a folder holds: the identity document an agent version is the digest of.

    {"schema": "poisson.lab.agent_version_identity/1", "system": <[system] id>,
     "code": <hex>, "setup": <hex>, "models": {"agent": <the model asked for>},
     "prompt_files": [{"path": <path>, "content": <hex, or null>}, ...]}

`code` is one digest over the agent's files, `setup` one over the agent's tables of
`poisson.toml`, and `prompt_files` the files its parts declare by name. Nothing else moves a
version: no commit, branch, time or machine, no scenario and no rule. So the same files give the
same digest on every machine, and two agents never share one.

`identity` is the one way to work it out, whichever source the files are read from (`_sources.py`):
the folder as it stands, a commit's export on the disk, or a commit in git's own store. It gives the
document, or one reason word where there is none. `read` gives the same with what the start of a
run needs beside it. Nothing is written, and no program but git is started.

Every path is counted from the top of the checkout, also where the system is in a folder of it. A
module, a prompt file and the settings are found through the source's links, and a link that leads
to a file of the agent is the agent's too: led elsewhere, it is another agent.
"""

from __future__ import annotations

import hashlib
import os
import tomllib
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from poisson_labs import _disk as disk
from poisson_labs import scenario_files
from poisson_labs._disk import folded

from . import _digest as digests
from . import _sources as sources
from ._sources import Checkout, Commit, Export, Files, Source, Unread, composed

SCHEMA = "poisson.lab.agent_version_identity/1"
SETUP_NAME = "poisson.toml"
#: Why there is no version.
NOT_A_CHECKOUT, REPO_UNKNOWN, SETUP_UNREADABLE, FILES_NOT_READ = "not_a_checkout", "repo_unknown", "setup_unreadable", "files_not_read"
#: The kinds of part whose `paths` are code.
CODE_KINDS = ("agent", "service", "job", "shared")
#: The folder the lab keeps of its own beside a setup file, and the one Break fills when its
#: settings name none.
LAB_FOLDER, BREAK_FOLDER = ".poisson", "break-runs"


def digest(value: Any) -> str:
    """The hex SHA-256 of a value's canonical JSON."""
    return hashlib.sha256(digests.canonical(digests.plain(value))).hexdigest()


# --- what a setup says ----------------------------------------------------------------------------


def _table(doc: Any, name: str) -> Mapping[str, Any]:
    held = doc.get(name) if isinstance(doc, Mapping) else None
    return held if isinstance(held, Mapping) else {}


def _texts(held: Any) -> list[str]:
    return [one for one in held if isinstance(one, str)] if isinstance(held, list) else []


def _parts(doc: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    return [part for part in _table(doc, "depends").values() if isinstance(part, Mapping)]


def _some(doc: Mapping[str, Any], wanted: Mapping[str, tuple[str, ...] | None]) -> dict[str, Any]:
    """These tables of a setup, each whole (`None`) or by the keys named. One that is not there, or
    holds none of its keys, is left out."""
    out: dict[str, Any] = {}
    for name, keys in wanted.items():
        if keys is None:
            out.update({name: doc[name]} if name in doc else {})
        elif held := {key: _table(doc, name)[key] for key in keys if key in _table(doc, name)}:
            out[name] = held
    return out


def agents_tables(doc: Mapping[str, Any]) -> dict[str, Any]:
    """The agent's tables of a setup, and no others. Where a part's evidence stands is not the
    agent's: its `cited` and `cites` are left out."""
    out = _some(doc, {"entry": None, "hosts": None, "env": None, "depends": None, "conversation": ("turn_target",),
                      "model": ("client", "model_env"), "agent": ("env",)})
    if isinstance(out.get("depends"), Mapping):
        out["depends"] = {name: {key: held for key, held in part.items() if key not in ("cited", "cites")} if isinstance(part, Mapping) else part
                          for name, part in out["depends"].items()}
    return out


def measuring_tables(doc: Mapping[str, Any]) -> dict[str, Any]:
    """What a run is measured with, but for its scenarios: each of those has a digest of its own."""
    out = _some(doc, {"outcomes": None, "rule": None, "pin": None, "sweep": ("t_unit", "horizon"),
                      "conversation": ("horizon", "simuser_model", "customer_version")})
    axes = {name: axis for name, axis in _table(doc, "axes").items() if name != "scenario"}
    return {**out, "axes": axes} if axes else out


def _module(symbol: Any) -> str | None:
    """The module of a `module:name`."""
    return (symbol.partition(":")[0] or None) if isinstance(symbol, str) and ":" in symbol else None


def _judges(doc: Mapping[str, Any]) -> list[str]:
    rules = doc.get("rule")
    named = {_module(rule.get("target")) for rule in (rules if isinstance(rules, list) else [])
             if isinstance(rule, Mapping) and rule.get("when") == "custom"}
    return sorted(one for one in named if one)


def repo_of(doc: Mapping[str, Any], here: str | None) -> str | None:
    """Which declared repo a checkout is: the name a person recorded (`here`); with none, the
    agent's, when the setup puts its agents in one repo and names no other. `None` when neither
    says."""
    if here is not None:
        return here
    named = [(part.get("kind"), part["repo"]) for part in _parts(doc) if "repo" in part]
    if not named or not all(isinstance(repo, str) for _, repo in named) or len({repo for _, repo in named}) != 1:
        return None
    return str(named[0][1]) if any(kind == "agent" for kind, _ in named) else None


# --- which files are whose ------------------------------------------------------------------------


def _join(place: str, relative: str) -> str:
    """A path counted from the system's folder, counted from the top instead."""
    held = os.path.normpath(os.path.join(place, relative)).replace(os.sep, "/")
    return "" if held == "." else held


def _within(path: str, folders: Iterable[str]) -> bool:
    return any(path == one or path.startswith(one + "/") for one in folders)


def _own_folders(checkout: Checkout, store: Path, files: Files) -> tuple[str, ...]:
    """The folders our own tools write in: the lab's beside the setup file, the system's Prove
    store, and Break's output folder where its settings lie beside the setup file; and where one of
    these is a link, the folder it leads to. A folder that holds the system's own is none of them:
    the agent's code is in it."""
    out = [_join(checkout.place, LAB_FOLDER), os.path.relpath(os.path.realpath(store), os.path.realpath(checkout.top)).replace(os.sep, "/")]
    settings = files.data(_join(checkout.place, "break.toml"))
    if settings is not None:
        try:
            named = _table(tomllib.loads(settings.decode("utf-8")), "output").get("folder")
        except (ValueError, RecursionError):
            named = None
        out.append(_join(checkout.place, named if isinstance(named, str) and named else BREAK_FOLDER))
    out = [composed(one) for one in out if one not in ("", ".", "..") and not one.startswith(("../", "/"))]
    out += [composed(end) for end in (files.followed(one)[1] for one in out) if end]
    return tuple(one for one in dict.fromkeys(out) if not _within(composed(checkout.place), [one]))


def _is_own(path: str, own: Iterable[str]) -> bool:
    return "__pycache__" in path.split("/")[:-1] or _within(path, own)


def _above(path: str) -> Iterable[str]:
    """Each folder a path is in, from the top down."""
    at = path.find("/")
    while at > 0:
        yield path[:at]
        at = path.find("/", at + 1)


@dataclass(frozen=True)
class _Named:
    """What a setup names among the files of a source."""

    #: The file the entry is in.
    entry: str | None
    #: The files of the code.
    code: list[str]
    #: Each prompt file as the setup writes it, and the file whose content it is.
    prompts: dict[str, str]
    #: Each judge's module: the links on the way to its file, and the file.
    judges: dict[str, list[str]]


def _named(doc: Mapping[str, Any], place: str, files: Files, repo: str, own: tuple[str, ...], setup: Collection[str]) -> _Named:
    folders = [*(f"{place}/{one}" if place and not one.startswith("/") else one for one in _texts(_table(doc, "entry").get("pythonpath"))), place]

    def way_to(module: str | None) -> list[str]:
        """The first match in the setup's own folders, in the order Python looks in them, among the
        files that are there."""
        relative = (module or "").replace(".", "/")
        tried = (f"{folder}/{one}" if folder else one for folder in folders for one in (f"{relative}/__init__.py", f"{relative}.py"))
        return next(filter(None, map(files.way, tried)), []) if module else []

    def turn_way() -> list[str]:
        """The way to the turn function's file: the one beside the setup file goes first, as the
        harness imports it from there."""
        module = _module(_table(doc, "conversation").get("turn_target"))
        beside = files.way(_join(place, f"{module}.py")) if module and "." not in module else []
        return beside or way_to(module)

    # The harness calls `[entry] target` where there is one, and the turn function elsewhere.
    target = _module(_table(doc, "entry").get("target"))
    turn = turn_way()
    entry = way_to(target) if target else turn
    symbols = [*_texts(_table(doc, "pin").get("date_symbols")), *(_table(axis, "apply").get("symbol") for axis in _table(doc, "axes").values())]
    always = {*entry, *turn, *(one for symbol in symbols for one in way_to(_module(symbol)))}

    whole, paths, prompts = False, set(), set()
    for part in _parts(doc):
        if part.get("repo") != repo:
            continue
        if part.get("kind") in CODE_KINDS:
            held = {one.rstrip("/") for one in _texts(part.get("paths"))} - {""}
            whole = whole or not held
            paths |= held
        for version in (part, *_table(part, "versions").values()):
            prompts.update(_texts(version.get("files")) if isinstance(version, Mapping) else ())
    paths |= set(map(composed, paths))
    of_the_lab = [one for one in paths if LAB_FOLDER in one.split("/")]
    content_of = {path: files.name(path) or next(iter(files.way(path)[-1:]), path) for path in sorted(prompts)}
    not_code = {*prompts, *content_of.values(), *setup}
    measured = _scenarios(digests.tables(doc).values(), place, files)

    def may_be(path: str) -> bool:
        """Whether nothing but what a part names keeps this file from being code."""
        # Another system's own folder of the lab's is no code, unless a path names that folder.
        others = LAB_FOLDER in path.split("/")[:-1] and not _within(path, of_the_lab)
        return not (path in not_code or path in measured or others or _is_own(path, own))

    def is_code(path: str) -> bool:
        if path in not_code:
            return False
        if path in always:
            return True
        if path in paths:
            return not _is_own(path, own)
        return (whole or any(one in paths for one in _above(path))) and may_be(path)

    code = set(filter(is_code, files.listed))
    return _Named(entry[-1] if entry else None, sorted(code | _leading_to({*code, *content_of.values()}, files, may_be)), content_of,
                  {module: way_to(module) for module in _judges(doc)})


def _leading_to(held: Iterable[str], files: Files, may_be: Any) -> set[str]:
    """The links that lead to one of these files, or to a folder that holds one. An agent that
    follows a link by itself opens the file it leads to and never the link, so nothing would tell
    which file it chose."""
    reached = {folded(one) for path in held for one in ("", *_above(path), path)}
    ends = {path: end for path, end in ((path, files.followed(path)[1]) for path in files.links if may_be(path)) if end is not None}
    out: set[str] = set()
    while more := {path for path, end in ends.items() if path not in out and folded(end) in reached}:
        out |= more                             # and a link to a folder that holds one of these
        reached.update(folded(one) for path in more for one in (*_above(path), path))
    return out


def _scenarios(tables: Iterable[Mapping[str, Any]], place: str, files: Files) -> frozenset[str]:
    """The listed files that are these scenarios' own, by the patterns of their tables."""
    patterns = scenario_files.patterns({"scenarios": list(tables)})
    beneath = files.beneath(place) if patterns else {}
    return frozenset(beneath[path] for path in scenario_files.found(patterns, sorted(beneath)))


def _with_their_ends(paths: Collection[str], files: Files) -> frozenset[str]:
    """These files, and for each that is a link what it goes through and leads to."""
    followed = [files.followed(path) for path in files.links if path in paths]
    return frozenset({*paths, *(files.name(one) or one for links, end in followed for one in (*links, end) if one)})


# --- one reading ----------------------------------------------------------------------------------


@dataclass(frozen=True)
class Reading:
    """One reading of a source: the document, or the reason there is none, and what it was made
    from."""

    document: dict[str, Any] | None = None
    reason: str | None = None
    #: The setup's own label: `[system]`'s `version` and `parent`.
    declared: Mapping[str, str | None] = field(default_factory=dict)
    #: The digest of the rules a run is measured with, and each scenario's; `None` for one that
    #: could not all be read.
    rules: str | None = None
    scenarios: Mapping[str, str | None] = field(default_factory=dict)
    _doc: Mapping[str, Any] = field(default_factory=dict)
    #: The setup file and the links on the way to it, and the digest of its bytes.
    _setup: tuple[tuple[str, ...], str] = ((), "")
    _place: str = ""
    _files: Files | None = None
    _contents: Mapping[str, str | None] = field(default_factory=dict)
    _judges: Mapping[str, list[str]] = field(default_factory=dict)
    _own: tuple[str, ...] = ()
    #: The files a run is measured with: those of the scenarios it simulates, and its judges'.
    _measured: frozenset[str] = frozenset()

    def as_listed(self, path: str) -> list[str]:
        """The files git lists by this name: itself, or with none, each that a disk may take for
        it. Empty for a file git does not list."""
        return [] if self._files is None else self._files.as_listed(path)

    def covers(self, path: str) -> bool:
        """Whether an edit to this file is another version."""
        return path in self._contents

    def accounted(self, path: str) -> bool:
        """Whether a run may open this file and keep its version: the version covers it, the run
        is measured with it, it is the setup file, or our own tools write it."""
        return self.covers(path) or path in self._setup[0] or path in self._measured or _is_own(path, self._own)

    def changed(self, setup_file: Path) -> list[str]:
        """The files of the version that are not as they were read: edited, gone, or no longer to
        be read. The files are not listed again: a run may write files of its own."""
        def now(path: str) -> str | None:
            try:
                return None if self._files is None else self._files.contents([path]).get(path)
            except Unread:
                return None

        edited = [path for path, held in sources.each(now, self._contents).items() if held != self._contents[path]]
        return sorted([*edited, *([] if _bytes_digest(setup_file) == self._setup[1] else self._setup[0][:1])])

    def measured_with(self) -> dict[str, Any]:
        """What the run was measured with, read a second time: a digest that is not what it was
        is `None`."""
        rules, made = (None, {}) if self._files is None else _measuring(self._doc, self._place, self._files, self._contents, self._judges, self.scenarios)
        return {"rules": self.rules if self.rules == rules else None,
                "scenarios": {one: held if made.get(one) == held else None for one, held in self.scenarios.items()}}


def _bytes_digest(file: Path) -> str | None:
    try:
        return hashlib.sha256(disk.regular(file)).hexdigest()
    except OSError:
        return None


def _measuring(doc: Mapping[str, Any], place: str, files: Files, contents: Mapping[str, str | None], judges: Mapping[str, list[str]],
               scenarios: Collection[str]) -> tuple[str | None, dict[str, str]]:
    """The digest of the rules, with the content of each judge's file, and these scenarios' digests
    by the lab's one rule for them."""
    ends = {module: way[-1] if way else None for module, way in judges.items()}
    try:
        held = {**files.contents(sorted({path for path in ends.values() if path is not None and path not in contents})), **contents}
        rules = digest({**measuring_tables(doc), "judges": [[module, None if path is None else held.get(path)] for module, path in ends.items()]})
    except Unread:
        rules = None

    def listed() -> dict[str, str]:
        return {path: files.listed[name].at for path, name in files.beneath(place).items()}

    return rules, digests.of_files(doc, listed, only=scenarios)


def read(checkout: Checkout | None, *, here: str | None, store: Path, source: Source = None, setup_file: Path | None = None,
         model: str | None = None, scenarios: Iterable[str] = (), known: Mapping[tuple[str, str], str] | None = None) -> Reading:
    """Read a source as one agent. `here` is the name a person recorded for the checkout and
    `store` the system's Prove store. `setup_file` is the file a run is given, `None` for the
    source's own; `model` the model a run puts the agent on, `None` for the one the setup asks
    for; `scenarios` the ones a run simulates, of a source that is on the disk; and `known` what
    another reading's files held. Whatever cannot be read is said as a reason and never raised."""
    if checkout is None:
        return Reading(reason=NOT_A_CHECKOUT)
    try:
        return _read(checkout, here, store, source, setup_file, model, scenarios, known or {})
    except (Unread, OSError, ValueError):       # a `ValueError` is a name no file can have
        return Reading(reason=FILES_NOT_READ)


def _read(checkout: Checkout, here: str | None, store: Path, source: Source, setup_file: Path | None, model: str | None,
          scenarios: Iterable[str], known: Mapping[tuple[str, str], str]) -> Reading:
    place, setup_path = checkout.place, _join(checkout.place, SETUP_NAME)
    files = sources.files_of(checkout, source, known=known)
    if setup_file is None and source is None:
        setup_file = checkout.folder / SETUP_NAME
    try:
        data = files.data(setup_path) if setup_file is None else disk.regular(setup_file)
        doc = tomllib.loads((data or b"").decode("utf-8"))
    except (OSError, ValueError, RecursionError):
        return Reading(reason=SETUP_UNREADABLE)
    system = _table(doc, "system")
    if not isinstance(system.get("id"), str) or not system["id"]:
        return Reading(reason=SETUP_UNREADABLE)
    repo = repo_of(doc, here)
    own, setup = _own_folders(checkout, store, files), tuple(dict.fromkeys([composed(setup_path), *files.way(setup_path)]))
    named = None if repo is None else _named(doc, place, files, repo, own, setup)
    if named is None or named.entry is None:
        return Reading(reason=REPO_UNKNOWN)
    if source is None:
        # A prompt file is named by the setup, so it is read where it is, also when git ignores it.
        for path in named.prompts:
            if named.prompts[path] not in files.listed and _join("", path) == path and not path.startswith(("/", "../")):
                files.add(path)
    contents = {**dict.fromkeys([*named.code, *named.prompts.values()]), **files.contents([*named.code, *named.prompts.values()])}
    code = [[path, contents[path]] for path in sorted(named.code) if contents[path] is not None]
    document = {"schema": SCHEMA, "system": system["id"], "code": digest(code),
                "setup": digest(agents_tables(doc)), "models": {"agent": model if model is not None else _table(doc, "model").get("requested")},
                "prompt_files": [{"path": path, "content": contents[held]} for path, held in named.prompts.items()]}
    asked = list(scenarios)
    rules, made = _measuring(doc, place, files, contents, named.judges, asked) if asked else (None, {})
    # Nothing is written down of a scenario the run does not simulate, so an agent that opens such a
    # one's file has used a file nobody named.
    cases = _with_their_ends(_scenarios([table for one, table in digests.tables(doc).items() if one in asked], place, files), files)
    return Reading(document, None, {key: system[key] if isinstance(system.get(key), str) else None for key in ("version", "parent")},
                   rules, {one: made.get(one) for one in asked}, doc, (setup, hashlib.sha256(data or b"").hexdigest()), place, files,
                   contents, named.judges, own, cases.union(*named.judges.values()))


def lists_any(checkout: Checkout, reading: Reading, paths: Iterable[str]) -> bool:
    """Whether git lists one of these files in the person's checkout, where a run of a commit's
    copy has none of its files: the setup file and what our own tools write are not counted."""
    wanted = {path for path in paths if path not in reading._setup[0] and not _is_own(path, reading._own)}
    if not wanted:
        return False
    here = sources.files_of(checkout)
    return any(here.as_listed(path) for path in wanted)


def identity(folder: Path, *, here: str | None, store: Path) -> dict[str, Any] | str:
    """The identity document of a system's folder as it stands, or the one reason it has none."""
    try:
        held = read(Checkout.of(folder), here=here, store=store)
    except Unread:
        return FILES_NOT_READ
    return held.document if held.document is not None else str(held.reason)


def is_home(reading: Reading, checkout: Checkout, commit: str, *, here: str | None, store: Path, model: str | None) -> bool:
    """Whether a commit, read by itself with its own setup file, is the version of a reading."""
    held = read(checkout, here=here, store=store, source=Commit(commit), model=model, known=reading._files.known if reading._files is not None else None)
    return held.document is not None and held.document == reading.document


__all__ = ["CODE_KINDS", "FILES_NOT_READ", "NOT_A_CHECKOUT", "REPO_UNKNOWN", "SCHEMA", "SETUP_NAME", "SETUP_UNREADABLE", "Checkout", "Commit", "Export",
           "Reading", "Source", "Unread", "agents_tables", "digest", "identity", "is_home", "lists_any", "measuring_tables", "read", "repo_of"]
