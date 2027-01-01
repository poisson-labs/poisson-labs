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

Every path is counted from the top of the checkout, also where the system is in a folder of it.
Every link git lists is code, by its text, whatever it leads to: an agent that follows one opens the
file and never the link, so nothing would tell that it led elsewhere before. A link is followed to
find a module, the files a part names and the settings, and where one of those cannot be followed
there is no version.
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
from poisson_labs import _environments as environments
from poisson_labs import scenario_files

from . import _digest as digests
from . import _sources as sources
from ._sources import Astray, Checkout, Commit, Export, File, Files, Source, Unread, above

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
    says, or a person recorded two (`""`)."""
    if here is not None:
        return here or None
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
    """The folders that are no agent's. Our own tools write in some: the lab's beside the setup file,
    the system's Prove store, and Break's output folder where its settings lie beside the setup file;
    and where one of these is a link, the folder it leads to. The others are Python environments. A
    folder that holds the system's own is none of them: the agent's code is in it."""
    out = [_join(checkout.place, LAB_FOLDER), os.path.relpath(os.path.realpath(store), os.path.realpath(checkout.top)).replace(os.sep, "/")]
    settings = files.data(_join(checkout.place, "break.toml"))
    if settings is not None:
        try:
            named = _table(tomllib.loads(settings.decode("utf-8")), "output").get("folder")
        except (ValueError, RecursionError):
            named = None
        out.append(_join(checkout.place, named if isinstance(named, str) and named else BREAK_FOLDER))
    inside = [one for one in out if one not in ("", ".", "..") and not one.startswith(("../", "/"))]
    places = dict.fromkeys(at for one in inside for at in (files.at(one), files.follow(one).at))
    kept = [one for one in places if one and not _within(files.follow(checkout.place).at, [one])]
    listed = [file.at for file in files.listed.values()]
    return (*kept, *environments.in_checkout(checkout.top, checkout.folder, listed, marked=lambda at: files.holds(_join(at, environments.MARK))))


def _is_own(at: str, own: Iterable[str]) -> bool:
    return "__pycache__" in at.split("/")[:-1] or _within(at, own)


def _folders(doc: Mapping[str, Any], place: str) -> list[str]:
    """The folders the agent's modules are looked for in, in Python's order."""
    return [*(os.path.join(place, one) for one in _texts(_table(doc, "entry").get("pythonpath"))), place]


def _named(doc: Mapping[str, Any], place: str, files: Files, repo: str, own: tuple[str, ...],
           setup: Collection[str]) -> tuple[set[str], set[str], dict[str, str | None]] | None:
    """The files of the code; the `__init__.py` files that are read with them and are nobody else's;
    and each prompt file as the setup writes it with the file whose content it is (`None` for a
    folder). `None` where the entry's file is not known."""
    folders = _folders(doc, place)

    def turn() -> list[str]:
        """The turn function's file: the one beside the setup file goes first, as the harness
        imports it from there."""
        module = _module(_table(doc, "conversation").get("turn_target"))
        beside = files.file(os.path.join(place, f"{module}.py")) if module and "." not in module else None
        return [beside] if beside else files.module(module, folders)

    # The harness calls `[entry] target` where there is one, and the turn function elsewhere.
    target = _module(_table(doc, "entry").get("target"))
    try:
        entry = files.module(target, folders) if target else turn()
    except Astray:
        entry = []
    if not entry:
        return None
    symbols = [*_texts(_table(doc, "pin").get("date_symbols")), *(_table(axis, "apply").get("symbol") for axis in _table(doc, "axes").values())]
    ways = [entry, *([turn()] if target else ()), *(files.module(_module(symbol), folders) for symbol in symbols)]
    always = {way[-1] for way in ways if way}

    # A path that names a link names what is there too, so each is taken where it ends.
    whole, ends, prompts = False, set(), {}
    for part in _parts(doc):
        if part.get("repo") != repo:
            continue
        if part.get("kind") in CODE_KINDS:
            held = [files.follow(one.lstrip("/")) for one in _texts(part.get("paths"))]
            whole = whole or not held
            ends |= {end.at for end in held if end.known}
        for version in (part, *_table(part, "versions").values()):
            prompts.update({one: files.follow(one.lstrip("/")) for one in _texts(version.get("files"))} if isinstance(version, Mapping) else {})
    ends |= {end.at for end in prompts.values() if end.kind == sources.FOLDER and end.known}
    content_of = {path: None if end.kind == sources.FOLDER else files.content_at(end) for path, end in sorted(prompts.items())}
    of_the_lab = [one for one in ends if LAB_FOLDER in one.split("/")]
    not_code = {*content_of.values(), *setup}
    measured = _scenarios(digests.tables(doc).values(), place, files)

    def is_code(file: File) -> bool:
        if file.name in not_code or file.name in always:
            return file.name not in not_code
        # Another system's own folder of the lab's is no code, unless a path names that folder.
        if _is_own(file.at, own) or (LAB_FOLDER in file.at.split("/")[:-1] and not _within(file.at, of_the_lab)):
            return False
        if file.kind == sources.LINK or file.at in ends:
            return True
        return (whole or "" in ends or any(one in ends for one in above(file.at))) and file.name not in measured

    code = {file.name for file in files.listed.values() if is_code(file)}
    return code, {one for way in ways for one in way} - code - not_code, content_of


def _scenarios(tables: Iterable[Mapping[str, Any]], place: str, files: Files) -> frozenset[str]:
    """The listed files that are these scenarios' own, by the patterns of their tables."""
    patterns = scenario_files.patterns({"scenarios": list(tables)})
    return frozenset(files.matching(patterns, place).values() if patterns else ())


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
    #: The setup file and, where it is a link, the file it leads to, and the digest of its bytes.
    _setup: tuple[tuple[str, ...], str] = ((), "")
    _place: str = ""
    _files: Files = field(default_factory=lambda: Files(None))
    _contents: Mapping[str, str | None] = field(default_factory=dict)
    _own: tuple[str, ...] = ()
    #: The files a run is measured with: those of the scenarios it simulates, and its judges'.
    _measured: frozenset[str] = frozenset()

    def as_listed(self, path: str) -> list[str]:
        """The files git lists by this name: itself, or with none, each that a disk may take for
        it. Empty for a file git does not list."""
        return self._files.as_listed(path)

    def covers(self, path: str) -> bool:
        """Whether an edit to this file is another version."""
        return path in self._contents

    def not_covered(self, symbol: str) -> str | None:
        """The first file Python runs to import a function, `module:name`, that this version does not
        cover: the `__init__.py` of a package above the module, or the module's own file, looked for
        in the system's folder and counted from the top. The place it would be at, where it is in no
        file that git lists. `None` where the version covers every one."""
        parts = symbol.partition(":")[0].split(".")
        way: list[str] = []
        for deep in range(1, len(parts) + 1):
            try:
                way = self._files.module(".".join(parts[:deep]), [self._place])
            except Astray as astray:
                return str(astray)
            for path in way:
                if not self.covers(path):
                    return path
        return None if way else _join(self._place, "/".join(parts) + ".py")

    def accounted(self, path: str) -> bool:
        """Whether a run may open this file and keep its version: the version covers it, the run
        is measured with it, it is the setup file, or our own tools write it."""
        return self.covers(path) or path in self._setup[0] or path in self._measured or self._is_own(path)

    def _is_own(self, path: str) -> bool:
        return _is_own(self._files.at(path), self._own)

    def changed(self, setup_file: Path) -> list[str]:
        """The files of the version that are not as they were read: edited, gone, or no longer to
        be read. The files are not listed again: a run may write files of its own."""
        def now(path: str) -> str | None:
            try:
                return self._files.contents([path]).get(path)
            except Unread:
                return None

        edited = [path for path, held in sources.each(now, self._contents).items() if held != self._contents[path]]
        return sorted([*edited, *([] if file_digest(setup_file) == self._setup[1] else self._setup[0][:1])])

    def measured_with(self) -> dict[str, Any]:
        """What the run was measured with, read a second time: a digest that is not what it was
        is `None`."""
        self._files.forget()
        rules, made, _ = _measuring(self._doc, self._place, self._files, self._contents, self.scenarios)
        return {"rules": self.rules if self.rules == rules else None,
                "scenarios": {one: held if made.get(one) == held else None for one, held in self.scenarios.items()}}


def file_digest(file: Path) -> str | None:
    """The hex SHA-256 of a file's bytes, or `None` for one that cannot be read."""
    try:
        return hashlib.sha256(disk.regular(file)).hexdigest()
    except OSError:
        return None


def _measuring(doc: Mapping[str, Any], place: str, files: Files, contents: Mapping[str, str | None],
               scenarios: Collection[str]) -> tuple[str | None, dict[str, str], frozenset[str]]:
    """The digest of the rules, with the content of each judge's file and of the packages above it;
    these scenarios' digests by the lab's one rule for them; and the judges' files."""
    rules, judged = None, frozenset[str]()
    try:
        ways = {module: files.module(module, _folders(doc, place)) for module in _judges(doc)}
        judged = frozenset(path for way in ways.values() for path in way)
        held = {**(files.contents(more) if (more := judged - contents.keys()) else {}), **contents}
        rules = digest({**measuring_tables(doc), "judges": [[module, *(map(held.get, reversed(way)) if way else [None])] for module, way in ways.items()]})
    except Unread:
        pass
    return rules, digests.of_files(doc, lambda: (files, place), only=scenarios), judged


def read(checkout: Checkout | None, *, here: str | None, store: Path, source: Source = None, setup_file: Path | None = None,
         model: str | None = None, scenarios: Iterable[str] = ()) -> Reading:
    """Read a source as one agent. `here` is the name a person recorded for the checkout and
    `store` the system's Prove store. `setup_file` is the file a run is given, `None` for the
    source's own; `model` the model a run puts the agent on, `None` for the one the setup asks
    for; and `scenarios` the ones a run simulates, of a source that is on the disk. Whatever cannot
    be read is said as a reason and never raised."""
    if checkout is None:
        return Reading(reason=NOT_A_CHECKOUT)
    try:
        return _read(checkout, here, store, source, setup_file, model, scenarios)
    except (Unread, OSError, ValueError):       # a `ValueError` is a name no file can have
        return Reading(reason=FILES_NOT_READ)


def _read(checkout: Checkout, here: str | None, store: Path, source: Source, setup_file: Path | None, model: str | None,
          scenarios: Iterable[str]) -> Reading:
    place, setup_path = checkout.place, _join(checkout.place, SETUP_NAME)
    files = sources.files_of(checkout, source)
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
    own = _own_folders(checkout, store, files)
    setup = tuple(dict.fromkeys(map(files.name, (files.at(setup_path), files.follow(setup_path).at))))
    named = None if repo is None else _named(doc, place, files, repo, own, setup)
    if named is None:
        return Reading(reason=REPO_UNKNOWN)
    names, packages, prompts = named
    covered = sorted({*names, *packages, *(held for held in prompts.values() if held is not None)})
    contents = {**dict.fromkeys(covered), **files.contents(covered)}
    # An empty `__init__.py` that no part names is watched, and says nothing of the agent.
    names |= {path for path in packages if contents[path] != sources.EMPTY}
    code = [[path, contents[path]] for path in sorted(names) if contents[path] is not None]
    document = {"schema": SCHEMA, "system": system["id"], "code": digest(code),
                "setup": digest(agents_tables(doc)), "models": {"agent": model if model is not None else _table(doc, "model").get("requested")},
                "prompt_files": [{"path": path, "content": None if held is None else contents[held]} for path, held in prompts.items()]}
    asked = list(scenarios)
    rules, made, judged = _measuring(doc, place, files, contents, asked) if asked else (None, {}, frozenset())
    # Nothing is written down of a scenario the run does not simulate, so an agent that opens such a
    # one's file has used a file nobody named.
    cases = _scenarios([table for one, table in digests.tables(doc).items() if one in asked], place, files)
    ends = {files.name(files.follow(files.listed[path].at).at) for path in cases}
    return Reading(document, None, {key: system[key] if isinstance(system.get(key), str) else None for key in ("version", "parent")},
                   rules, {one: made.get(one) for one in asked}, doc, (setup, hashlib.sha256(data or b"").hexdigest()), place, files,
                   contents, own, cases | ends | judged)


def _rules_without(doc: dict[str, Any], scenarios: Collection[str]) -> None:
    """Take these scenarios out of the rules that name them, and a rule that names no other out of
    the file: such a rule scores none but them. A rule that names no scenario scores every one, and stays."""
    kept = []
    for rule in doc["rule"] if isinstance(doc.get("rule"), list) else []:
        named = rule.get("scenarios") if isinstance(rule, dict) else None
        if isinstance(named, list) and named:
            left = [one for one in named if one not in scenarios]
            if not left:
                continue
            rule = {**rule, "scenarios": left}
        kept.append(rule)
    if isinstance(doc.get("rule"), list):
        doc["rule"] = kept


def rules(folder: Path, *, source: Source = None, setup_file: Path | None = None, pin: bool = False, without: Collection[str] = ()) -> str | None:
    """The digest of the rules a run of this folder is measured with, also for a folder whose agent
    has no version. The date a run is pinned to is no rule and is left out, unless `pin` asks for the
    digest as a `Reading` has it. `without` asks for the rules of the other scenarios alone. `None`
    for a setup or a judge's file that cannot be read."""
    try:
        doc = tomllib.loads(disk.regular(setup_file or folder / SETUP_NAME).decode("utf-8"))
        if without:
            _rules_without(doc, without)
        if not pin:
            doc.pop("pin", None)
        if not _judges(doc):                    # no file of the folder has a part in them
            return _measuring(doc, "", Files(None), {}, ())[0]
        checkout = Checkout.of(folder)
        files = sources.files_in(folder) if checkout is None else sources.files_of(checkout, source)
        return _measuring(doc, "" if checkout is None else checkout.place, files, {}, ())[0]
    except (Unread, OSError, ValueError, RecursionError):
        return None


def lists_any(checkout: Checkout, reading: Reading, paths: Iterable[str]) -> bool:
    """Whether git lists one of these files in the person's checkout, where a run of a commit's
    copy has none of its files: the setup file and what our own tools write are not counted."""
    wanted = {path for path in paths if path not in reading._setup[0] and not reading._is_own(path)}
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
    held = read(checkout, here=here, store=store, source=Commit(commit), model=model)
    return held.document is not None and held.document == reading.document


__all__ = ["CODE_KINDS", "FILES_NOT_READ", "NOT_A_CHECKOUT", "REPO_UNKNOWN", "SCHEMA", "SETUP_NAME", "SETUP_UNREADABLE", "Checkout", "Commit", "Export",
           "Reading", "Source", "Unread", "agents_tables", "digest", "file_digest", "identity", "is_home", "lists_any", "measuring_tables", "read", "repo_of", "rules"]
