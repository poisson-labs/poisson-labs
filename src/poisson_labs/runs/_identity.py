"""Which agent a folder holds: the identity document an agent version is the digest of.

    {"schema": "poisson.lab.agent_version_identity/1", "system": <[system] id>,
     "code": <hex>, "setup": <hex>, "models": {"agent": <the model asked for>},
     "prompt_files": [{"path": <path>, "content": <hex, or null>}, ...]}

`code` is one digest over the agent's files, `setup` one over the agent's tables of
`poisson.toml`, and `prompt_files` the files its parts declare by name. Nothing else moves a
version: no commit, branch, time or machine, no scenario and no rule. So the same files give the
same digest on every machine, and two agents never share one.

`identity` is the one way to work it out, whichever of three places the files are read from: the
folder as it stands, a commit's export on the disk, or a commit in git's own store. It gives the
document, or one reason word where there is none. `read` gives the same with what the start of a
run needs beside it. git says which files there are and holds a commit's bytes; it never says what
a file is. Nothing is written, and no program but git is started.

Every path is counted from the top of the checkout, also where the system is in a folder of it.
"""

from __future__ import annotations

import functools
import hashlib
import os
import stat
import tomllib
import unicodedata
from collections.abc import Callable, Iterable, Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from poisson_labs import scenario_files

from . import _digest as digests
from . import _git as git

SCHEMA = "poisson.lab.agent_version_identity/1"
SETUP_NAME = "poisson.toml"
#: Why there is no version.
NOT_A_CHECKOUT, REPO_UNKNOWN, SETUP_UNREADABLE, FILES_NOT_READ = "not_a_checkout", "repo_unknown", "setup_unreadable", "files_not_read"
#: The kinds of part whose `paths` are code.
CODE_KINDS = ("agent", "service", "job", "shared")
#: The folder the lab keeps of its own beside a setup file, and the one Break fills when its
#: settings name none.
LAB_FOLDER, BREAK_FOLDER = ".poisson", "break-runs"
PLAIN, RUNNABLE, LINK = "plain", "runnable", "link"
#: git's modes. Any other mode of a file is a plain one.
_KINDS = {"100755": RUNNABLE, "120000": LINK}
_SUBMODULE = "160000"


#: How many files are read at once, and the fewest worth it. A disk that has none of them in memory
#: gives one after the other several times as slowly, and so does a machine busy with other work.
_AT_ONCE, _MANY = 4, 200


class Unread(Exception):
    """Something the version needs is there and could not be read."""


@dataclass(frozen=True)
class Checkout:
    """A system's folder, the top of its checkout, and where the folder is in it."""

    folder: Path
    top: Path
    place: str

    @classmethod
    def of(cls, folder: Path) -> Checkout | None:
        top = git.top(folder) if git.is_checkout(folder) else None
        return None if top is None else cls(folder, top, git.place(folder))


@dataclass(frozen=True)
class Export:
    """A commit's files as they were copied to `top` on the disk."""

    commit: str
    top: Path


@dataclass(frozen=True)
class Commit:
    """A commit in git's own store."""

    commit: str


#: Where the files are read from. `None` is the folder as it stands.
Source = Export | Commit | None


# --- a file's content -----------------------------------------------------------------------------


def content(kind: str, data: bytes) -> str:
    """A file's content: the digest of its kind, a zero byte and its bytes. Lines end one way
    whatever the disk has, but in a link and in a file that holds a zero byte."""
    if kind != LINK and b"\0" not in data:
        data = data.replace(b"\r\n", b"\n")
    return hashlib.sha256(kind.encode("ascii") + b"\0" + data).hexdigest()


def digest(value: Any) -> str:
    """The hex SHA-256 of a value's canonical JSON."""
    return hashlib.sha256(digests.canonical(digests.plain(value))).hexdigest()


def _each(read: Callable[[str], str | None], paths: Iterable[str]) -> dict[str, str | None]:
    """What `read` says of each path, in the paths' order; many paths are read several at once."""
    asked = list(paths)
    if len(asked) < _MANY:
        return {path: read(path) for path in asked}
    with ThreadPoolExecutor(_AT_ONCE) as pool:
        parts = pool.map(lambda first: [read(path) for path in asked[first::_AT_ONCE]], range(_AT_ONCE))
        said = {path: held for first, part in enumerate(parts) for path, held in zip(asked[first::_AT_ONCE], part, strict=True)}
    return {path: said[path] for path in asked}


# --- the files of a source ------------------------------------------------------------------------


@dataclass(frozen=True)
class _File:
    """A listed file: where it is on the disk, and git's record of it. `mode` is `None` for a file
    git has no record of. `by_git` says that the kind is git's to say and not the disk's."""

    at: Path
    mode: str | None
    by_git: bool
    id: str = ""


class Files:
    """The files of one source, by their path from the top."""

    def __init__(self) -> None:
        self.listed: dict[str, _File] = {}
        #: The content of what was read from the disk, by git's id for the same bytes and the
        #: kind: a commit that holds those bytes is not asked for them again.
        self.known: dict[tuple[str, str], str] = {}

    def contents(self, paths: Iterable[str]) -> dict[str, str]:
        """The content of each of these that is there. One that is not is left out: no run can
        read it either."""
        out = _each(self._content, (path for path in paths if path in self.listed))
        return {path: held for path, held in out.items() if held is not None}

    def data(self, path: str) -> bytes | None:
        """One file's bytes, or `None` when it is not there or cannot be read."""
        try:
            return self.listed[path].at.read_bytes() if path in self.listed else None
        except OSError:
            return None

    def _content(self, path: str) -> str | None:
        file = self.listed[path]
        try:
            held = os.lstat(file.at)
            if stat.S_ISLNK(held.st_mode):
                kind, data = LINK, os.fsencode(os.readlink(file.at))
            elif stat.S_ISREG(held.st_mode):
                runs = _KINDS.get(file.mode or "") == RUNNABLE if file.by_git else bool(held.st_mode & stat.S_IXUSR)
                kind, data = RUNNABLE if runs else PLAIN, file.at.read_bytes()
            else:
                return None                     # a folder or a pipe: nothing of a file's to read
        except (FileNotFoundError, NotADirectoryError):
            return None
        except OSError as wrong:
            raise Unread(path) from wrong
        said = content(kind, data)
        blob = hashlib.sha1(b"blob %d\0" % len(data), usedforsecurity=False)
        blob.update(data)
        self.known[blob.hexdigest(), kind] = said
        return said


class _Stored(Files):
    """The files of a commit, read from git's own store."""

    def __init__(self, known: Mapping[tuple[str, str], str]) -> None:
        super().__init__()
        self.known = dict(known)

    def contents(self, paths: Iterable[str]) -> dict[str, str]:
        wanted = {path: (self.listed[path], _KINDS.get(self.listed[path].mode or "", PLAIN)) for path in paths if path in self.listed}
        missing: dict[Path, list[tuple[str, str]]] = {}
        for file, kind in wanted.values():
            if (file.id, kind) not in self.known:
                missing.setdefault(file.at, []).append((file.id, kind))
        for repo, asked in missing.items():
            held = git.blobs(repo, [ident for ident, _ in asked])
            if held is None:
                raise Unread(str(repo))
            self.known.update({key: content(key[1], data) for key, data in zip(asked, held, strict=True)})
        return {path: self.known[file.id, kind] for path, (file, kind) in wanted.items()}

    def data(self, path: str) -> bytes | None:
        held = git.blobs(self.listed[path].at, [self.listed[path].id]) if path in self.listed else None
        return held[0] if held else None


def _names(folder: Path, *asked: str) -> list[str]:
    """The names git lists, each as it is. A name may hold anything but a zero byte."""
    said = git.listing(folder, *asked)
    if said is None:
        raise Unread(str(folder))
    return [one.decode("utf-8", "surrogateescape") for one in said.split(b"\0") if one]


def _keeps_no_bit(top: Path) -> bool:
    """Whether the disk shows every file as one that may be run: git's own file, which git never
    makes so, is shown as one. In a linked worktree and a submodule that is the file `.git`."""
    own = top / ".git"
    try:
        return bool(os.lstat(own if own.is_file() else own / "HEAD").st_mode & stat.S_IXUSR)
    except OSError:
        return False


def _in_folder(top: Path, under: str = "", into: Files | None = None) -> Files:
    """What git lists in a checkout: tracked, and untracked but not ignored. A repository inside
    it, a submodule or not, is read by the same rule under its own path."""
    out, by_git = into or Files(), _keeps_no_bit(top)
    held: dict[str, str | None] = {}
    for one in _names(top, "ls-files", "--stage"):
        about, _, name = one.partition("\t")
        held[name] = about.partition(" ")[0]
    for name in _names(top, "ls-files", "--others", "--exclude-standard"):
        held.setdefault(name, None)
    for name, mode in held.items():
        if mode != _SUBMODULE and not name.endswith("/"):
            out.listed[under + name] = _File(top / name, mode, by_git)
        elif (top / name / ".git").exists():
            _in_folder(top / name, f"{under}{name.rstrip('/')}/", out)
    return out


def _in_commit(repo: Path, commit: str, out: Files, under: str = "", *, copy: Path | None = None) -> Files:
    """What a commit holds, to be read from git, or from `copy`, its export on the disk."""
    held = git.tree(repo, commit)
    if held is None:
        raise Unread(commit)
    for name, entry in held.items():
        if entry.mode != _SUBMODULE:
            out.listed[under + name] = _File(repo if copy is None else copy / name, entry.mode, True, entry.id)
        elif copy is None and (repo / name / ".git").exists():
            _in_commit(repo / name, entry.id, out, f"{under}{name}/")
        else:
            raise Unread(name)                  # a submodule that is not here
    return out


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
    store, and Break's output folder where its settings lie beside the setup file. A folder that
    holds the system's own is none of them: the agent's code is in it."""
    out = [_join(checkout.place, LAB_FOLDER), os.path.relpath(os.path.realpath(store), os.path.realpath(checkout.top)).replace(os.sep, "/")]
    settings = files.data(_join(checkout.place, "break.toml"))
    if settings is not None:
        try:
            named = _table(tomllib.loads(settings.decode("utf-8")), "output").get("folder")
        except (ValueError, RecursionError):
            named = None
        out.append(_join(checkout.place, named if isinstance(named, str) and named else BREAK_FOLDER))
    return tuple(one for one in out if one not in ("", ".", "..") and not one.startswith(("../", "/")) and not _within(checkout.place, [one]))


def _is_own(path: str, own: Iterable[str]) -> bool:
    return "__pycache__" in path.split("/")[:-1] or _within(path, own)


def _above(path: str) -> Iterable[str]:
    """Each folder a path is in, from the top down."""
    at = path.find("/")
    while at > 0:
        yield path[:at]
        at = path.find("/", at + 1)


def folded(path: str) -> str:
    """A path without regard to letter case or to how an accent is written, as a disk that takes
    one name for another compares two."""
    return unicodedata.normalize("NFC", unicodedata.normalize("NFC", path).casefold())


@dataclass(frozen=True)
class _Named:
    """What a setup names among the files of a source: the entry's file, the files of the code,
    the prompt files, and the file of each judge's module."""

    entry: str | None
    code: list[str]
    prompts: list[str]
    judges: dict[str, str | None]


def _named(doc: Mapping[str, Any], place: str, listed: Mapping[str, Any], repo: str, own: tuple[str, ...]) -> _Named:
    folders = [*(_join(place, one) for one in _texts(_table(doc, "entry").get("pythonpath"))), place]

    def file_of(module: str | None) -> str | None:
        """The first match in the setup's own folders, in the order Python looks in them."""
        relative = (module or "").replace(".", "/")
        tried = (_join(folder, one) for folder in folders for one in (f"{relative}/__init__.py", f"{relative}.py"))
        return next((path for path in tried if path in listed), None) if module else None

    def turn_file() -> str | None:
        """The turn function's file: the one beside the setup file goes first, as the harness
        imports it from there."""
        module = _module(_table(doc, "conversation").get("turn_target"))
        beside = _join(place, f"{module}.py")
        return beside if module and "." not in module and beside in listed else file_of(module)

    # The harness calls `[entry] target` where there is one, and the turn function elsewhere.
    target = _module(_table(doc, "entry").get("target"))
    entry = file_of(target) if target else turn_file()
    symbols = [*_texts(_table(doc, "pin").get("date_symbols")), *(_table(axis, "apply").get("symbol") for axis in _table(doc, "axes").values())]
    always = {entry, turn_file(), *(file_of(_module(symbol)) for symbol in symbols)}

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
    of_the_lab = [one for one in paths if LAB_FOLDER in one.split("/")]
    scenario, setup_path = _scenarios(doc, place), _join(place, SETUP_NAME)

    def is_code(path: str) -> bool:
        if path in prompts or path == setup_path:
            return False
        if path in always:
            return True
        if not (whole or path in paths or any(one in paths for one in _above(path))) or _is_own(path, own):
            return False
        if path in paths:
            return True
        # Another system's own folder of the lab's is no code, unless a path names that folder.
        if LAB_FOLDER in path.split("/")[:-1] and not _within(path, of_the_lab):
            return False
        return not scenario(path)

    return _Named(entry, sorted(filter(is_code, listed)), sorted(prompts), {module: file_of(module) for module in _judges(doc)})


def _scenarios(doc: Mapping[str, Any], place: str) -> Callable[[str], bool]:
    """Whether a path is a scenario's own file, by the setup's patterns."""
    patterns = tuple(dict.fromkeys(scenario_files.patterns(doc)))
    return lambda path: bool(patterns) and scenario_files.is_scenario_file(patterns, scenario_files.inside(path, place))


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
    _setup: tuple[str, str] = ("", "")
    _place: str = ""
    _files: Files = field(default_factory=Files)
    _contents: Mapping[str, str | None] = field(default_factory=dict)
    _judges: Mapping[str, str | None] = field(default_factory=dict)
    _own: tuple[str, ...] = ()
    _base: Path | None = None
    _matched: tuple[str, ...] = ()

    @functools.cached_property
    def _by_folded(self) -> dict[str, list[str]]:
        out: dict[str, list[str]] = {}
        for path in sorted(self._files.listed):
            out.setdefault(folded(path), []).append(path)
        return out

    def as_listed(self, path: str) -> list[str]:
        """The files git lists by this name: itself, or with none, each that a disk may take for
        it. Empty for a file git does not list."""
        return [path] if path in self._files.listed else self._by_folded.get(folded(path), [])

    def covers(self, path: str) -> bool:
        """Whether an edit to this file is another version."""
        return path in self._contents

    def accounted(self, path: str) -> bool:
        """Whether a run may open this file and keep its version: the version covers it, the run
        is measured with it, it is the setup file, or our own tools write it."""
        return (self.covers(path) or path == self._setup[0] or _is_own(path, self._own) or path in self._judges.values()
                or bool(_scenarios(self._doc, self._place)(path)))

    def changed(self, setup_file: Path) -> list[str]:
        """The files of the version that are not as they were read: edited, gone, or no longer to
        be read. The files are not listed again: a run may write files of its own."""
        def now(path: str) -> str | None:
            try:
                return self._files.contents([path]).get(path)
            except Unread:
                return None

        edited = [path for path, held in _each(now, self._contents).items() if held != self._contents[path]]
        return sorted([*edited, *([] if _bytes_digest(setup_file) == self._setup[1] else [self._setup[0]])])

    def measured_with(self) -> dict[str, Any]:
        """What the run was measured with, read a second time: a digest that is not what it was
        is `None`."""
        again = _measuring(self._doc, self._files, self._contents, self._judges, self._base, self._matched)
        return {"rules": self.rules if self.rules == again[0] else None,
                "scenarios": {one: held if again[1].get(one) == held else None for one, held in self.scenarios.items()}}


def _bytes_digest(file: Path) -> str | None:
    try:
        return hashlib.sha256(file.read_bytes()).hexdigest()
    except OSError:
        return None


def _measuring(doc: Mapping[str, Any], files: Files, contents: Mapping[str, str | None], judges: Mapping[str, str | None], base: Path | None,
               matched: tuple[str, ...]) -> tuple[str | None, dict[str, str]]:
    """The digest of the rules, with the content of each judge's file, and the scenarios' digests
    by the lab's one rule for them."""
    try:
        held = {**files.contents(sorted({path for path in judges.values() if path is not None and path not in contents})), **contents}
        rules = digest({**measuring_tables(doc), "judges": [[module, None if path is None else held.get(path)] for module, path in judges.items()]})
    except Unread:
        rules = None
    return rules, {} if base is None else digests.of_folder(doc, base, names=matched)


def read(checkout: Checkout | None, *, here: str | None, store: Path, source: Source = None, setup_file: Path | None = None,
         model: str | None = None, scenarios: Iterable[str] = (), known: Mapping[tuple[str, str], str] | None = None) -> Reading:
    """Read a source as one agent. `here` is the name a person recorded for the checkout and
    `store` the system's Prove store. `setup_file` is the file a run is given, `None` for the
    source's own; `model` the model a run puts the agent on, `None` for the one the setup asks
    for; `scenarios` the ones a run simulates; and `known` what another reading's files held.
    Whatever cannot be read is said as a reason and never raised."""
    if checkout is None:
        return Reading(reason=NOT_A_CHECKOUT)
    try:
        return _read(checkout, here, store, source, setup_file, model, scenarios, known or {})
    except (Unread, OSError, ValueError):       # a `ValueError` is a name no file can have
        return Reading(reason=FILES_NOT_READ)


def _read(checkout: Checkout, here: str | None, store: Path, source: Source, setup_file: Path | None, model: str | None,
          scenarios: Iterable[str], known: Mapping[tuple[str, str], str]) -> Reading:
    place, setup_path = checkout.place, _join(checkout.place, SETUP_NAME)
    if isinstance(source, Commit):
        files, base = _in_commit(checkout.top, source.commit, _Stored(known)), None
    elif isinstance(source, Export):
        files, base = _in_commit(checkout.top, source.commit, Files(), copy=source.top), source.top / place
    else:
        files, base = _in_folder(checkout.top), checkout.folder
    if setup_file is None and source is None:
        setup_file = checkout.folder / SETUP_NAME
    try:
        data = files.data(setup_path) if setup_file is None else setup_file.read_bytes()
        doc = tomllib.loads((data or b"").decode("utf-8"))
    except (OSError, ValueError, RecursionError):
        return Reading(reason=SETUP_UNREADABLE)
    system = _table(doc, "system")
    if not isinstance(system.get("id"), str) or not system["id"]:
        return Reading(reason=SETUP_UNREADABLE)
    repo = repo_of(doc, here)
    own = _own_folders(checkout, store, files)
    named = None if repo is None else _named(doc, place, files.listed, repo, own)
    if named is None or named.entry is None:
        return Reading(reason=REPO_UNKNOWN)
    if source is None:
        # A prompt file is named by the setup, so it is read where it is, also when git ignores it.
        for path in named.prompts:
            if path not in files.listed and _join("", path) == path and not path.startswith(("/", "../")):
                files.listed[path] = _File(checkout.top / path, None, _keeps_no_bit(checkout.top))
    code, prompts = files.contents(named.code), files.contents(named.prompts)
    document = {"schema": SCHEMA, "system": system["id"], "code": digest([[path, code[path]] for path in sorted(code)]),
                "setup": digest(agents_tables(doc)), "models": {"agent": model if model is not None else _table(doc, "model").get("requested")},
                "prompt_files": [{"path": path, "content": prompts.get(path)} for path in named.prompts]}
    contents = {**dict.fromkeys([*named.code, *named.prompts]), **code, **prompts}
    asked = list(scenarios)
    matched = tuple(digests.listed(base)) if base is not None and asked and scenario_files.patterns(doc) else ()
    rules, made = _measuring(doc, files, contents, named.judges, base, matched) if asked else (None, {})
    return Reading(document, None, {key: system[key] if isinstance(system.get(key), str) else None for key in ("version", "parent")},
                   rules, {one: made.get(one) for one in asked}, doc, (setup_path, hashlib.sha256(data or b"").hexdigest()), place, files,
                   contents, named.judges, own, base, matched)


def lists_any(checkout: Checkout, reading: Reading, paths: Iterable[str]) -> bool:
    """Whether git lists one of these files in the person's checkout, where a run of a commit's
    copy has none of its files: the setup file and what our own tools write are not counted."""
    wanted = {path for path in paths if path != reading._setup[0] and not _is_own(path, reading._own)}
    if not wanted:
        return False
    names = _in_folder(checkout.top).listed
    folds = {folded(path) for path in names}
    return any(path in names or folded(path) in folds for path in wanted)


def identity(folder: Path, *, here: str | None, store: Path) -> dict[str, Any] | str:
    """The identity document of a system's folder as it stands, or the one reason it has none."""
    held = read(Checkout.of(folder), here=here, store=store)
    return held.document if held.document is not None else str(held.reason)


def is_home(reading: Reading, checkout: Checkout, commit: str, *, here: str | None, store: Path, model: str | None) -> bool:
    """Whether a commit, read by itself with its own setup file, is the version of a reading."""
    held = read(checkout, here=here, store=store, source=Commit(commit), model=model, known=reading._files.known)
    return held.document is not None and held.document == reading.document
