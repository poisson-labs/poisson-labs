"""The files of one source: which there are, what each holds, and where a path ends.

A source is one of three: the folder as it stands (`None`), a commit's export on the disk
(`Export`), or a commit in git's own store (`Commit`). `files_of` lists it once. The identity of an
agent (`_identity.py`), the digests of its scenarios (`_digest.py`), the setup's check and the copy
of a commit (`_arms.py`) all ask the same list, so no two of them take one file for another.

- **Which files.** The ones git lists: in the folder, tracked, and untracked but not ignored; in a
  commit, its tree. What a listed path is, is asked of the disk, folder by folder. A path below a
  link or a file is not there, whatever git's list says. A folder with a `.git` in it is a
  repository, and is listed by itself, wherever it is met on the way down.
- **A name** is git's bytes, as text by UTF-8 with each byte that is none kept as itself. Where a
  file is, is told by the names in its folder's own list: two that git lists are one file where the
  folder has one entry for both, and two where it has two. A file is known by git's first name for
  it, with an accent written as one letter, unless the source has both.
- **A path ends** where the system would end it, by the source's own links (`follow`). One that
  leads out of the source, or by a link or to a file that git does not list, is there and cannot be
  known (`Astray`). That is never the same as nothing there.
- **Only a regular file is opened.** What is there and cannot be read, and a git that failed, is
  `Unread`.

Every path is counted from the top of the source. Nothing is written, and no program but git is
started.
"""

from __future__ import annotations

import errno
import functools
import hashlib
import os
import stat
import unicodedata
import uuid
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple

from poisson_labs import _disk as disk
from poisson_labs import scenario_files
from poisson_labs._disk import folded

from . import _git as git

PLAIN, RUNNABLE, LINK = "plain", "runnable", "link"
#: What else a place may be: a file of either kind, a folder, something that is neither or that
#: cannot be looked at, and a place out of the source.
FILE, FOLDER, OTHER, OUTSIDE = "file", "folder", "other", "outside"
#: git's modes. Any other mode of a file is a plain one.
_KINDS = {"100755": RUNNABLE, "120000": LINK}
_SUBMODULE = "160000"
#: How many files are read at once, and the fewest worth it. A disk that has none of them in memory
#: gives one after the other several times as slowly, and so does a machine busy with other work.
_AT_ONCE, _MANY = 4, 200


class Unread(Exception):
    """Something that is needed is there and could not be read, or git could not say."""


class Astray(Unread):
    """A file that is there, and nothing would tell of it or of the way to it being another."""


# --- where the files are --------------------------------------------------------------------------


@dataclass(frozen=True)
class Checkout:
    """A system's folder, the top of its checkout, and where the folder is in it."""

    folder: Path
    top: Path
    place: str

    @classmethod
    def of(cls, folder: Path) -> Checkout | None:
        """The checkout a folder is of, or `None` for a folder that is no checkout's. Raises
        `Unread` where git cannot say: a git that failed has not said that there is none."""
        top = git.top(folder)
        if top is None:
            if repository_above(folder) is not None:
                raise Unread(str(folder))
            return None
        kept, place = git.keeps(folder, top), git.place(folder)
        if kept is None or place is None:
            raise Unread(str(folder))
        return cls(folder, top, place) if kept else None


def repository_above(folder: Path) -> Path | None:
    """The nearest folder, this one or one above it, that holds a `.git`: what the disk says of a
    checkout, for where git is not asked or gave no answer."""
    here = Path(os.path.realpath(folder))
    return next((one for one in (here, *here.parents) if os.path.lexists(one / ".git")), None)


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


# --- names ----------------------------------------------------------------------------------------


def composed(path: str) -> str:
    """A path with each accent written as one letter with its own."""
    return path if path.isascii() else unicodedata.normalize("NFC", path)


def _text(name: bytes) -> str:
    return name.decode("utf-8", "surrogateescape")


def _on_disk(name: str) -> str:
    """A name as Python hands it to this machine's disk, whatever letters the machine is set to."""
    return name if name.isascii() else os.fsdecode(name.encode("utf-8", "surrogateescape"))


def _from_disk(name: str) -> str:
    return name if name.isascii() else _text(os.fsencode(name))


def above(path: str) -> Iterable[str]:
    """Each folder a path is in, from the top down."""
    at = path.find("/")
    while at > 0:
        yield path[:at]
        at = path.find("/", at + 1)


# --- a file's content -----------------------------------------------------------------------------


def content(kind: str, data: bytes) -> str:
    """A file's content: the digest of its kind, a zero byte and its bytes. Lines end one way
    whatever the disk has, but in a link and in a file that holds a zero byte."""
    if kind != LINK and b"\0" not in data:
        data = data.replace(b"\r\n", b"\n")
    return hashlib.sha256(kind.encode("ascii") + b"\0" + data).hexdigest()


#: The content of a plain file that holds nothing.
EMPTY = content(PLAIN, b"")


def each(read: Callable[[str], str | None], paths: Iterable[str]) -> dict[str, str | None]:
    """What `read` says of each path; many paths are read several at once."""
    asked = list(paths)
    if len(asked) < _MANY:
        return {path: read(path) for path in asked}
    with ThreadPoolExecutor(_AT_ONCE) as pool:
        parts = pool.map(lambda first: [(path, read(path)) for path in asked[first::_AT_ONCE]], range(_AT_ONCE))
        return {path: held for part in parts for path, held in part}


# --- the files of a source ------------------------------------------------------------------------


class File(NamedTuple):
    """A listed file: the name it is known by, where it is in the source, what is there (`None` for
    nothing), every way its path is written, git's mode for it where git has one, and for a file of
    a commit the repository that holds it and git's id for its bytes."""

    name: str
    at: str
    kind: str | None
    spelled: frozenset[str]
    mode: str | None = None
    repo: str = ""
    id: str = ""


class End(NamedTuple):
    """Where a path ends, what is there, and whether git lists every link on the way as one."""

    at: str
    kind: str | None
    known: bool


class Files:
    """The files of a source, by the one name each is known by. `base` is the top of the checkout:
    whether its disk takes one letter case for the other is how names are compared in the folder, in
    a copy and in a commit alike."""

    def __init__(self, base: Path | None) -> None:
        self.base = os.path.realpath(base or os.sep)
        self._alike = folded if os.path.lexists(os.path.join(self.base, ".GIT")) else composed
        self.listed: dict[str, File] = {}
        self._name_at: dict[str, str] = {}
        self._taken: dict[str, list[File]] = {}
        #: What each folder has, by name, and those names by what the disk takes for each.
        self._lists: dict[str, dict[str, str] | None] = {}
        self._alikes: dict[str, dict[str, list[str]]] = {}
        self._paths: dict[str, dict[str, str]] = {}

    # ---- what each kind of source says

    def _inside(self, folder: str) -> dict[str, str] | None:
        """The names in a folder and what each is, or `None` where its list cannot be read."""

    def _to(self, at: str) -> str:
        """The text of the link at a place."""

    def data(self, path: str) -> bytes | None:
        """The bytes of the regular file a path leads to, or `None` where there is none."""

    def fetch(self, names: Iterable[str]) -> None:
        """Make ready what `data` will be asked for, where one file after the other is slow."""

    def contents(self, names: Iterable[str]) -> dict[str, str]:
        """The content of each of these that is there. One that is not is left out: no run can
        read it either."""

    # ---- names

    def _take(self, path: str, at: str, kind: str | None, mode: str | None = None, repo: str = "", ident: str = "") -> None:
        """Take in a path of git's list, and where it is. The first for a place is git's own record."""
        self._taken.setdefault(at, []).append(File(path, at, kind, frozenset((path, at)), mode, repo, ident))

    def _named(self) -> Files:
        """Give each file taken in the name it is known by."""
        places: defaultdict[str, set[str]] = defaultdict(set)
        for at, (first, *_) in self._taken.items():
            if not first.name.isascii():
                for one, place in zip((*above(first.name), first.name), (*above(at), at), strict=True):
                    places[composed(one)].add(place)
        for at, held in self._taken.items():
            first, one = held[0].name, composed(held[0].name)
            name = first if one != first and any(len(places[part]) > 1 for part in (*above(one), one)) else one
            self.listed[name] = held[0] if len(held) == 1 and name == first else held[0]._replace(
                name=name, spelled=frozenset((name,)).union(*(file.spelled for file in held)))
            self._name_at[at] = name
        return self

    @functools.cached_property
    def _by_spelling(self) -> dict[str, list[str]]:
        """The files by every way their paths are written, and by each as the disk compares it."""
        exact = {one: [file.name] for file in self.listed.values() for one in file.spelled}
        loose: dict[str, set[str]] = defaultdict(set)
        for one, (name,) in exact.items():
            loose[self._alike(one)].add(name)
        return {**{one: sorted(names) for one, names in loose.items()}, **exact}

    def as_listed(self, path: str) -> list[str]:
        """The files listed by this name: the one, or with none, each that the disk may take for it."""
        return [path] if path in self.listed else self._by_spelling.get(path) or self._by_spelling.get(self._alike(path), [])

    def _beneath(self, place: str) -> dict[str, str]:
        """The files in a folder, by every way a path from it is written, in the paths' order."""
        if place not in self._paths:
            deep, under = place.count("/") + 1 if place else 0, f"{self.follow(place).at}/" if place else ""
            self._paths[place] = dict(sorted((one.split("/", deep)[deep], file.name) for file in self.listed.values() if file.at.startswith(under)
                                             for one in file.spelled))
        return self._paths[place]

    def paths(self, place: str) -> list[str]:
        """Every way the path of a file that is there is written, counted from a folder."""
        return [one for one, name in self._beneath(place).items() if self.follow(self.listed[name].at).kind == FILE]

    def matching(self, patterns: Iterable[str], place: str) -> dict[str, str]:
        """The files that patterns counted from a folder name, by the path each is known by from
        there. A pattern is matched against every way git writes a file's path."""
        deep, named = place.count("/") + 1 if place else 0, self._beneath(place)
        found = scenario_files.found({form for one in patterns for form in (one, composed(one))}, list(named))
        return {named[one].split("/", deep)[deep]: named[one] for one in found}

    def name(self, at: str) -> str:
        """The name the file at a place is known by."""
        return self._name_at.get(at, at)

    # ---- where a path ends

    def forget(self) -> None:
        """Ask the source again what is where. The files are the ones git listed before."""

    def at(self, path: str) -> str:
        """Where a path is itself: a link it ends in is not followed."""
        folder, _, last = path.rpartition("/")
        end = self.follow(folder)
        return self._entry(end.at, last)[0] if end.kind == FOLDER else path

    def _entry(self, folder: str, name: str) -> tuple[str, str | None]:
        """Where a folder has a name, as its own list writes it, and what is there."""
        inside = self._inside(folder)
        if inside and name not in inside:
            if folder not in self._alikes:
                held = self._alikes[folder] = defaultdict(list)
                for one in inside:
                    held[self._alike(one)].append(one)
            alike = self._alikes[folder].get(self._alike(name), [])
            alike = [one for one in alike if composed(one) == composed(name)] or alike
            name = alike[0] if len(alike) == 1 else name
        return f"{folder}/{name}" if folder else name, OTHER if inside is None else inside.get(name)

    def follow(self, path: str) -> End:
        """Where a path ends, as the system follows it: a step that is missing or is no folder ends
        it, and `..` is the folder above the one really reached."""
        here, kind, known, links = "", FOLDER, True, 0
        left = path.split("/")[::-1]
        if path.startswith("/"):
            return End(path, OUTSIDE, True)
        while left:
            part = left.pop()
            if part in ("", "."):
                continue
            if part == "..":
                if not here:
                    return End("/".join((part, *left[::-1])), OUTSIDE, known)
                here = here.rpartition("/")[0]
                continue
            at, found = self._entry(here, part)
            if found == LINK and links < disk.MOST_LINKS:
                known = known and at in self._name_at and self.listed[self._name_at[at]].mode != _SUBMODULE
                links, to = links + 1, self._to(at)
                if to.startswith("/"):
                    return End("/".join((to, *left[::-1])), OUTSIDE, known)
                left += to.split("/")[::-1]
                continue
            if found == OTHER and left:
                raise Unread(path)
            if found != FOLDER:
                return End("/".join((at, *left[::-1])), None if left or found == LINK else found, known)
            here = at
        return End(here, kind, known)

    def holds(self, path: str) -> bool:
        """Whether a file is at a path: on the disk for a folder or a commit's copy, whatever git's
        list still names, and in the commit for a commit."""
        return self._is_file(self.follow(path))

    def _is_file(self, end: End) -> bool:
        return end.kind == FILE or (end.kind == OUTSIDE and os.path.isfile(os.path.join(self.base, end.at)))

    def file(self, path: str) -> str | None:
        """The listed file a path ends at, or `None` where no file is. Raises `Astray`."""
        end = self.follow(path)
        if not self._is_file(end):
            return None
        if end.kind == OUTSIDE or not end.known or end.at not in self._name_at:
            raise Astray(path)
        return self._name_at[end.at]

    def module(self, name: str | None, folders: Iterable[str]) -> list[str]:
        """The files Python reads to import a module from these folders: the `__init__.py` of each
        package above it, and last its own. Empty where there is none."""
        way: list[str] = []
        held = None
        for part in name.split(".") if name else ():
            held, folders = self._imported(part, folders)
            way += [held] if held else []
        return way if held else []

    def _imported(self, name: str, folders: Iterable[str]) -> tuple[str | None, list[str]]:
        """The file Python imports a name from, and the folders that what is below it is looked for
        in. Python takes the first folder that has a package or a module of the name, in its own
        letter case, and a folder with no `__init__.py` only where none has one."""
        bare = []
        for folder in folders:
            end, at = self.follow(folder), os.path.join(folder, name)
            inside = self._inside(end.at) if end.kind == FOLDER else None
            if inside is None or name in inside:
                if held := self.file(f"{at}/__init__.py"):
                    return held, [at]
                bare.append(at)
            if inside is None or f"{name}.py" in inside:
                if held := self.file(f"{at}.py"):
                    return held, []
        return None, bare

    def content_at(self, end: End) -> str:
        """The name of the file whose content a file named by a setup has. One that git does not
        list is taken in: it is read where it is."""
        at = os.path.realpath(os.path.join(self.base, end.at)) if end.kind == OUTSIDE else end.at
        if at not in self._name_at:
            self.listed[at], self._name_at[at] = File(at, at, end.kind, frozenset((at,))), at
        return self._name_at[at]


class _OnDisk(Files):
    """The files of a folder on the disk: a checkout as it stands, or a commit's copy."""

    def __init__(self, base: Path | None, top: Path, *, by_git: bool) -> None:
        super().__init__(base)
        self.top = _from_disk(os.path.realpath(top))
        #: Whether git says who may run a file, and not the disk.
        self._by_git = by_git
        self._places: dict[str, tuple[str, str | None]] = {"": ("", FOLDER)}
        self._repositories: list[str] = []

    def _on(self, at: str) -> str:
        return _on_disk(os.path.join(self.top, at))

    def forget(self) -> None:
        self._lists.clear()
        self._alikes.clear()

    def _inside(self, folder: str) -> dict[str, str] | None:
        if folder not in self._lists:
            held: dict[str, str] = {}
            try:
                with os.scandir(self._on(folder)) as inside:
                    held.update((_from_disk(one.name), LINK if one.is_symlink() else FOLDER if one.is_dir(follow_symlinks=False)
                                 else FILE if one.is_file(follow_symlinks=False) else OTHER) for one in inside)
                self._lists[folder] = held
            except OSError as wrong:
                self._lists[folder] = {} if isinstance(wrong, (FileNotFoundError, NotADirectoryError)) else None
        return self._lists[folder]

    def _to(self, at: str) -> str:
        try:
            return _from_disk(os.readlink(self._on(at)))
        except OSError as wrong:
            raise Unread(at) from wrong

    # ---- listing them

    def _place(self, path: str) -> tuple[str, str | None]:
        """Where a path of git's list is, with no link on the way to it, and what is there. Each
        repository met on the way is kept, to be listed by itself."""
        if path in self._places:
            return self._places[path]
        folder, _, last = path.rpartition("/")
        at, kind = self._place(folder)
        if kind != FOLDER:
            return path, OTHER if kind == OTHER else None
        at, kind = self._entry(at, last)
        if kind == FOLDER:
            self._places[path] = at, kind
            if at not in self._repositories and ".git" in (self._inside(at) or ()):
                self._repositories.append(at)
        return at, kind

    def list_folder(self) -> Files:
        """Take in what git lists here, and in each repository inside."""
        self._list("")
        for at in self._repositories:           # it grows as they are listed
            self._list(f"{at}/")
        return self._named()

    def _list(self, under: str) -> None:
        top = Path(self._on(under.rstrip("/")))
        # A repository inside another is named to git, or one that is broken would have the one
        # around it answer.
        own = {"GIT_DIR": str(top / ".git"), "GIT_WORK_TREE": str(top)} if under else {}
        held: dict[str, str | None] = {}
        for one in _names(top, "ls-files", "--stage", more=own):
            about, _, name = one.partition("\t")
            held[name] = about.partition(" ")[0]
        for name in _names(top, "ls-files", "--others", "--exclude-standard", more=own):
            held.setdefault(name, None)
        for name in [name for name, mode in held.items() if not self._taken_in(under + name, mode)]:
            # git says nothing of what is in a folder where it has a submodule on record. Asked with
            # no record at all, it lists the folder as any other.
            nothing = {**own, "GIT_INDEX_FILE": os.path.join(top, f".{uuid.uuid4().hex}")}
            for one in _names(top, "ls-files", "--others", "--exclude-standard", "--", f":(literal){name}/", more=nothing):
                self._taken_in(under + one, None)

    def _taken_in(self, path: str, mode: str | None) -> bool:
        """Take in a path as the disk has it, and say whether that is all of it: an ordinary folder
        where git has a submodule on record is not."""
        at, kind = self._place(path.rstrip("/"))
        if kind == FOLDER and at in self._repositories:
            return True
        if path.endswith("/"):
            raise Unread(path)                  # git listed a repository there, and it is gone
        if mode == _SUBMODULE and kind in (None, FOLDER):
            return kind is None
        self._take(path, at, None if kind == FOLDER else kind, mode)
        return True

    def list_commit(self, held: Mapping[str, git.Entry]) -> Files:
        """Take in the files of the commit this is a copy of."""
        for path, entry in held.items():
            self._take(path, *self._place(path), entry.mode)
        return self._named()

    def list_walked(self) -> Files:
        """Take in every file there is, for a folder git knows nothing of."""
        for folder, _, names in os.walk(self.top):
            for name in names:
                path = _from_disk(os.path.relpath(os.path.join(folder, name), self.top))
                self._take(path, path, FILE)
        return self._named()

    # ---- what they hold

    def data(self, path: str) -> bytes | None:
        try:
            return disk.regular(self._on(path))
        except (FileNotFoundError, NotADirectoryError, IsADirectoryError):
            return None
        except OSError as wrong:
            if wrong.errno == errno.ELOOP:
                return None                     # links that go round in a circle lead nowhere
            raise Unread(path) from wrong

    def contents(self, names: Iterable[str]) -> dict[str, str]:
        return {name: held for name, held in each(self._content, names).items() if held is not None}

    def _content(self, name: str) -> str | None:
        file = self.listed[name]
        path = self._on(file.at)
        try:
            if file.kind is None and os.path.realpath(os.path.dirname(path)) != os.path.dirname(path):
                return None                     # below a link, where nothing of this name can be
            held = os.lstat(path)
            if stat.S_ISLNK(held.st_mode):
                kind, data = LINK, os.fsencode(os.readlink(path))
            else:
                runs = _KINDS.get(file.mode or "") == RUNNABLE if self._by_git else bool(held.st_mode & stat.S_IXUSR)
                kind, data = RUNNABLE if runs else PLAIN, disk.regular(path, links=False)
        except (FileNotFoundError, NotADirectoryError, IsADirectoryError):
            return None                         # not there, or a folder: nothing of a file's to read
        except OSError as wrong:
            raise Unread(name) from wrong
        return content(kind, data)


class _Stored(Files):
    """The files of a commit, read from git's own store."""

    def __init__(self, base: Path, held: Mapping[str, git.Entry]) -> None:
        super().__init__(base)
        self._held: dict[str, bytes] = {}
        self._lists[""] = {}
        self._list(base, held, "")
        self._named()

    def _list(self, repo: Path, held: Mapping[str, git.Entry], under: str) -> None:
        for name, entry in held.items():
            path = under + name
            if entry.mode == _SUBMODULE:
                inner = git.tree(repo / name, entry.id) if os.path.lexists(repo / name / ".git") else None
                if inner is not None:
                    self._list(repo / name, inner, f"{path}/")
                    continue
            kind = OTHER if entry.mode == _SUBMODULE else LINK if _KINDS.get(entry.mode) == LINK else FILE
            self._take(path, path, kind, entry.mode, str(repo), entry.id)
            for one in (path, *reversed(list(above(path)))):
                folder, _, last = one.rpartition("/")
                there = folder in self._lists
                self._lists.setdefault(folder, {})[last] = kind if one == path else FOLDER
                if there:
                    break

    def _inside(self, folder: str) -> dict[str, str] | None:
        return self._lists[folder]

    def _to(self, at: str) -> str:
        return self.links[at]

    @functools.cached_property
    def links(self) -> dict[str, str]:
        """The text of each link, by where it is."""
        links = [file for file in self.listed.values() if file.kind == LINK]
        return {file.at: _text(data) for file, data in zip(links, self._blobs(links), strict=True)}

    def _blobs(self, files: list[File], *, laid: bool = False) -> list[bytes]:
        """What git holds of these files, asked for at once, or with `laid` what it lays in a folder."""
        out: dict[File, bytes] = {}
        for repo in {file.repo for file in files}:
            asked = [file for file in files if file.repo == repo]
            held = git.blobs(Path(repo), [file.id for file in asked], [file.name for file in asked] if laid else None)
            if held is None or any(file.kind == OTHER for file in asked):
                raise Unread(repo)
            out.update(zip(asked, held, strict=True))
        return [out[file] for file in files]

    def fetch(self, names: Iterable[str]) -> None:
        ends = [self._name_at.get(self.follow(self.listed[name].at).at) for name in names]
        files = [self.listed[name] for name in ends if name is not None and self.listed[name].kind == FILE]
        self._held.update(zip([file.name for file in files], self._blobs(files, laid=True), strict=True))

    def data(self, path: str) -> bytes | None:
        end = self.follow(path)
        if end.kind in (OUTSIDE, OTHER):
            raise Astray(path)
        if end.kind != FILE:
            return None
        file = self.listed[self._name_at[end.at]]
        return self._held[file.name] if file.name in self._held else self._blobs([file], laid=True)[0]

    def contents(self, names: Iterable[str]) -> dict[str, str]:
        files = [self.listed[name] for name in names]
        return {file.name: content(_KINDS.get(file.mode or "", PLAIN), data) for file, data in zip(files, self._blobs(files), strict=True)}

    def content_at(self, end: End) -> str:
        if end.kind == OUTSIDE:
            raise Astray(end.at)                # the commit does not say what is there
        return super().content_at(end)


# --- listing them ---------------------------------------------------------------------------------


def files_of(checkout: Checkout, source: Source = None) -> Files:
    """The files of a source, listed once. Raises `Unread`."""
    if source is None:
        return _OnDisk(checkout.top, checkout.top, by_git=_keeps_no_bit(checkout.top)).list_folder()
    held = git.tree(checkout.top, source.commit)
    if held is None:
        raise Unread(source.commit)
    if isinstance(source, Commit):
        return stored(checkout.top, held)
    return _OnDisk(checkout.top, source.top, by_git=True).list_commit(held)


def files_in(folder: Path) -> Files:
    """The files of a folder alone, by their paths from it: the ones git lists, or in a folder that is
    no checkout's every file there is. Raises `Unread` where git cannot say."""
    checkout = Checkout.of(folder)
    files = _OnDisk(checkout and checkout.top, folder, by_git=False)
    return files.list_walked() if checkout is None else files.list_folder()


def stored(top: Path, held: Mapping[str, git.Entry]) -> _Stored:
    """The files of a commit by the tree git gave for it."""
    return _Stored(top, held)


def _names(folder: Path, *asked: str, more: Mapping[str, str]) -> list[str]:
    """The names git lists, each as it is. A name may hold anything but a zero byte."""
    said = git.listing(folder, *asked, more=more)
    if said is None:
        raise Unread(str(folder))
    return [_text(one) for one in said.split(b"\0") if one]


def _keeps_no_bit(top: Path) -> bool:
    """Whether the disk shows every file as one that may be run: git's own file, which git never
    makes so, is shown as one. In a linked worktree and a submodule that is the file `.git`."""
    own = top / ".git"
    try:
        return bool(os.lstat(own if own.is_file() else own / "HEAD").st_mode & stat.S_IXUSR)
    except OSError:
        return False


__all__ = ["FILE", "FOLDER", "LINK", "OUTSIDE", "PLAIN", "RUNNABLE", "Astray", "Checkout", "Commit", "End", "Export", "File", "Files", "Source",
           "Unread", "above", "composed", "content", "each", "files_in", "files_of", "repository_above", "stored"]
