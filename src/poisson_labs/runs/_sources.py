"""The files of one source: which there are, what each holds, and where a name leads.

A source is one of three: the folder as it stands (`None`), a commit's export on the disk
(`Export`), or a commit in git's own store (`Commit`). `files_of` lists it once, and both the
identity of an agent (`_identity.py`) and the digests of its scenarios (`_digest.py`) are worked
out from that one list, so the two never take one file for another.

- **Which files.** The ones git lists: in the folder, tracked, and untracked but not ignored; in a
  commit, its tree. A repository inside the checkout, a submodule or not, is listed by the same
  rule under its own path. What a listed path is, is asked of the disk and not of git's list: a
  file where the list has a submodule is that file, and a folder there is listed as any other.
- **A name** is git's bytes, as text by UTF-8 with each byte that is none kept as itself. No letter
  of it is another: `\\` is a letter of a name. One thing has two spellings: an accent, written as
  one letter or as two. A disk, git and a person may each choose, so a file is known here by the
  first of them, unless the source lists both.
- **A link** is followed within the source, by the texts of the source's own links (`way`). Where
  one leads out of a commit it leads nowhere.
- **Only a regular file is opened.** What is there and cannot be read, and a git that failed, is
  `Unread`, and never the same as nothing there.

Every path is counted from the top of the checkout. Nothing is written, and no program but git is
started.
"""

from __future__ import annotations

import functools
import hashlib
import os
import stat
import unicodedata
import uuid
from collections.abc import Callable, Iterable, Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple

from poisson_labs import _disk as disk
from poisson_labs._disk import folded

from . import _git as git

PLAIN, RUNNABLE, LINK = "plain", "runnable", "link"
#: git's modes. Any other mode of a file is a plain one.
_KINDS = {"100755": RUNNABLE, "120000": LINK}
_SUBMODULE = "160000"
#: How many files are read at once, and the fewest worth it. A disk that has none of them in memory
#: gives one after the other several times as slowly, and so does a machine busy with other work.
_AT_ONCE, _MANY = 4, 200


class Unread(Exception):
    """Something that is needed is there and could not be read, or git could not say."""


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


# --- a file's content -----------------------------------------------------------------------------


def content(kind: str, data: bytes) -> str:
    """A file's content: the digest of its kind, a zero byte and its bytes. Lines end one way
    whatever the disk has, but in a link and in a file that holds a zero byte."""
    if kind != LINK and b"\0" not in data:
        data = data.replace(b"\r\n", b"\n")
    return hashlib.sha256(kind.encode("ascii") + b"\0" + data).hexdigest()


def each(read: Callable[[str], str | None], paths: Iterable[str]) -> dict[str, str | None]:
    """What `read` says of each path, in the paths' order; many paths are read several at once."""
    asked = list(paths)
    if len(asked) < _MANY:
        return {path: read(path) for path in asked}
    with ThreadPoolExecutor(_AT_ONCE) as pool:
        parts = pool.map(lambda first: [read(path) for path in asked[first::_AT_ONCE]], range(_AT_ONCE))
        said = {path: held for first, part in enumerate(parts) for path, held in zip(asked[first::_AT_ONCE], part, strict=True)}
    return {path: said[path] for path in asked}


# --- the files of a source ------------------------------------------------------------------------


class File(NamedTuple):
    """A listed file. `name` is as git spells it. `at` is where it is on the disk, or for a commit
    in git's store the repository that holds it. `mode` is git's record of it, `None` for a file git
    has none of, and `by_git` says that the kind is git's to say and not the disk's. `link` says that
    it was a link as it was listed."""

    name: str
    at: str
    mode: str | None
    by_git: bool
    link: bool
    id: str = ""


class Files:
    """The files of a folder on the disk, by the one name each is known by."""

    def __init__(self, top: Path, files: Iterable[File]) -> None:
        self.top = _from_disk(os.path.realpath(top))
        self.listed = _one_name_each(files, self._same)
        #: The content of what was read from the disk, by git's id for the same bytes and the
        #: kind: a commit that holds those bytes is not asked for them again.
        self.known: dict[tuple[str, str], str] = {}
        self._added: set[str] = set()
        self._read: dict[str, str | None] = {}

    def _at(self, path: str) -> str:
        """Where a path from the top is on the disk."""
        return _on_disk(os.path.join(self.top, path))

    @staticmethod
    def _same(one: File, other: File) -> bool:
        """Whether two listed names are one file, on a disk that takes either for it."""
        try:
            return os.path.samestat(os.lstat(one.at), os.lstat(other.at))
        except OSError:
            return False

    # ---- names

    def name(self, path: str) -> str | None:
        """The name a path is listed by, or `None` where it is not."""
        return next((one for one in (path, composed(path)) if one in self.listed), None)

    def as_listed(self, path: str) -> list[str]:
        """The files listed by this name: the one, or with none, each that a disk may take for it."""
        held = self.name(path)
        return self._by_folded.get(folded(path), []) if held is None else [held]

    @functools.cached_property
    def _by_folded(self) -> dict[str, list[str]]:
        out: dict[str, list[str]] = {}
        for name in sorted(self.listed):
            out.setdefault(folded(name), []).append(name)
        return out

    def add(self, path: str) -> None:
        """Know a file that git does not list."""
        self.listed[path] = File(path, self._at(path), None, _keeps_no_bit(self._at("")), False)
        self._added.add(path)
        self.__dict__.pop("_by_folded", None)   # worked out again with this file in it

    def beneath(self, place: str) -> dict[str, str]:
        """The files git lists in a folder: each by its path from there, as git spells it, and the
        name it is known by here."""
        first, deep = composed(f"{place}/") if place else "", len(place.split("/")) if place else 0
        return {file.name.split("/", deep)[deep]: name for name, file in self.listed.items()
                if name not in self._added and composed(file.name).startswith(first)}

    # ---- links

    @functools.cached_property
    def links(self) -> list[str]:
        return sorted(name for name, file in self.listed.items() if file.link)

    def _link(self, at: str) -> str | None:
        """The text of the link at a place on the disk."""
        if at not in self._read:
            to = disk.link_at(_on_disk(at))
            self._read[at] = None if to is None else _from_disk(to)
        return self._read[at]

    def followed(self, path: str) -> tuple[list[str], str | None]:
        """The links of this source a path from its top goes through, and where in the source it
        ends: `None` for one that ends outside or nowhere."""
        links, end = disk.followed(os.path.join(self.top, path), self._link)
        inside = [self._inside(at) for at in links]
        return [one for one in inside if one is not None], None if end is None else self._inside(end)

    def _inside(self, at: str) -> str | None:
        if at == self.top:
            return ""
        return at[len(self.top) + 1:] if at.startswith(self.top + os.sep) else None

    def way(self, path: str) -> list[str]:
        """The files a path is reached by: each link on its way, and last the file it ends at. Empty
        where that is no listed file, or one that is not there, and where one of the links is not
        listed: nothing would tell of it being led elsewhere."""
        links, end = self.followed(path)
        held = [*map(self.name, links), None if end is None else self._there(end)]
        return [one for one in held if one is not None] if None not in held else []

    def _there(self, end: str) -> str | None:
        """The listed file at a path no link is on, where it is there. A name given in another
        letter case than git's is the file's where the disk takes it."""
        names = self.as_listed(end)
        try:
            return names[0] if len(names) == 1 and stat.S_ISREG(os.lstat(self._at(end)).st_mode) else None
        except OSError:
            return None

    # ---- what they hold

    def data(self, path: str) -> bytes | None:
        """The bytes of the file a listed path leads to, or `None` where there is none."""
        end = self.followed(path)[1] if self.name(path) is not None else None
        try:
            return None if end is None else disk.regular(self._at(end))
        except (FileNotFoundError, NotADirectoryError, IsADirectoryError):
            return None
        except OSError as wrong:
            raise Unread(path) from wrong

    def contents(self, paths: Iterable[str]) -> dict[str, str]:
        """The content of each of these that is there. One that is not is left out: no run can
        read it either."""
        out = each(self._content, (path for path in paths if path in self.listed))
        return {path: held for path, held in out.items() if held is not None}

    def _content(self, path: str) -> str | None:
        file = self.listed[path]
        try:
            held = os.lstat(file.at)
            if stat.S_ISLNK(held.st_mode):
                kind, data = LINK, os.fsencode(os.readlink(file.at))
            else:
                runs = _KINDS.get(file.mode or "") == RUNNABLE if file.by_git else bool(held.st_mode & stat.S_IXUSR)
                kind, data = RUNNABLE if runs else PLAIN, disk.regular(file.at, links=False)
        except (FileNotFoundError, NotADirectoryError, IsADirectoryError):
            return None                         # not there, or a folder: nothing of a file's to read
        except OSError as wrong:
            raise Unread(path) from wrong
        said = content(kind, data)
        blob = hashlib.sha1(b"blob %d\0" % len(data), usedforsecurity=False)
        blob.update(data)
        self.known[blob.hexdigest(), kind] = said
        return said


class _Copy(Files):
    """The files of a commit's export: their bytes from the disk, their links as the commit has
    them. The setup file a run is given may stand where the commit has a link."""

    def __init__(self, repo: Path, top: Path, files: Iterable[File]) -> None:
        self._repo = str(repo)
        super().__init__(top, files)

    @staticmethod
    def _same(one: File, other: File) -> bool:
        return False                            # a commit that lists two names holds two files

    @functools.cached_property
    def _texts(self) -> dict[str, str]:
        """Each link's text, asked of git at once."""
        out: dict[str, str] = {}
        for repo in {self._store(self.listed[name]) for name in self.links}:
            names = [name for name in self.links if self._store(self.listed[name]) == repo]
            held = git.blobs(Path(repo), [self.listed[name].id for name in names])
            if held is None:
                raise Unread(repo)
            out.update({name: _text(data) for name, data in zip(names, held, strict=True)})
        return out

    def _store(self, file: File) -> str:
        return self._repo

    def _link(self, at: str) -> str | None:
        name = self.name(at[1:]) if self.links else None
        return self._texts.get(name) if name is not None else None

    def followed(self, path: str) -> tuple[list[str], str | None]:
        if path.startswith(os.sep):
            return [], None                     # a place on a disk, and none in a commit
        links, end = disk.followed(os.sep + path, self._link, closed=True)
        return [at[1:] for at in links], None if end is None else end[1:]

    def _there(self, end: str) -> str | None:
        return self.name(end)


class _Stored(_Copy):
    """The files of a commit, read from git's own store."""

    def __init__(self, repo: Path, files: Iterable[File], known: Mapping[tuple[str, str], str]) -> None:
        super().__init__(repo, repo, files)
        self.known = dict(known)

    def _store(self, file: File) -> str:
        return file.at

    def data(self, path: str) -> bytes | None:
        way = self.way(path)
        if not way:
            return None
        file = self.listed[way[-1]]
        held = git.blobs(Path(file.at), [file.id])
        if held is None:
            raise Unread(path)
        return held[0]

    def contents(self, paths: Iterable[str]) -> dict[str, str]:
        wanted = {path: (self.listed[path], _KINDS.get(self.listed[path].mode or "", PLAIN)) for path in paths if path in self.listed}
        missing: dict[str, list[tuple[str, str]]] = {}
        for file, kind in wanted.values():
            if (file.id, kind) not in self.known:
                missing.setdefault(file.at, []).append((file.id, kind))
        for repo, asked in missing.items():
            held = git.blobs(Path(repo), [ident for ident, _ in asked])
            if held is None:
                raise Unread(repo)
            self.known.update({key: content(key[1], data) for key, data in zip(asked, held, strict=True)})
        return {path: self.known[file.id, kind] for path, (file, kind) in wanted.items()}


def _one_name_each(files: Iterable[File], same: Callable[[File, File], bool]) -> dict[str, File]:
    """The files by the one name each is known by. A file listed under two spellings is there once,
    by git's own record of it where there is one: that is listed first."""
    alike: dict[str, list[File]] = {}
    for file in files:
        held = alike.setdefault(folded(file.name), [])
        if not any(same(file, other) for other in held):
            held.append(file)
    out: dict[str, File] = {}
    for held in alike.values():
        names = [composed(file.name) for file in held]
        out.update({file.name if names.count(name) > 1 else name: file for name, file in zip(names, held, strict=True)})
    return out


# --- listing them ---------------------------------------------------------------------------------


def files_of(checkout: Checkout, source: Source = None, *, known: Mapping[tuple[str, str], str] | None = None) -> Files:
    """The files of a source, listed once. `known` is what another reading's files held. Raises
    `Unread`."""
    if isinstance(source, Commit):
        return _Stored(checkout.top, _in_commit(checkout.top, source.commit), known or {})
    if isinstance(source, Export):
        return _Copy(checkout.top, source.top, _in_commit(checkout.top, source.commit, copy=source.top))
    return Files(checkout.top, _in_folder(checkout.top))


def files_in(folder: Path) -> Files:
    """The files git lists in a folder, by their paths from it. Raises `Unread`."""
    return Files(folder, _in_folder(folder))


def _names(folder: Path, *asked: str, more: Mapping[str, str] | None = None) -> list[str]:
    """The names git lists, each as it is. A name may hold anything but a zero byte."""
    said = git.listing(folder, *asked, more=more)
    if said is None:
        raise Unread(str(folder))
    return [_text(one) for one in said.split(b"\0") if one]


def _keeps_no_bit(top: str | Path) -> bool:
    """Whether the disk shows every file as one that may be run: git's own file, which git never
    makes so, is shown as one. In a linked worktree and a submodule that is the file `.git`."""
    own = Path(top) / ".git"
    try:
        return bool(os.lstat(own if own.is_file() else own / "HEAD").st_mode & stat.S_IXUSR)
    except OSError:
        return False


def _in_folder(top: Path, under: str = "", *, nested: bool = False) -> Iterable[File]:
    """What git lists in a checkout, or in a folder of one, and in each repository inside it."""
    # A repository inside another is asked for its own files alone. Where git finds that it is none
    # after all, it would go on to the one around it, and give that one's list.
    own = {"GIT_CEILING_DIRECTORIES": os.path.dirname(top)} if nested else None
    held: dict[str, str | None] = {}
    for one in _names(top, "ls-files", "--stage", more=own):
        about, _, name = one.partition("\t")
        held[name] = about.partition(" ")[0]
    for name in _names(top, "ls-files", "--others", "--exclude-standard", more=own):
        held.setdefault(name, None)
    yield from _as_they_are(top, held, under, _keeps_no_bit(top))


def _as_they_are(top: Path, held: Mapping[str, str | None], under: str, by_git: bool) -> Iterable[File]:
    """Each path of a list as the disk has it: a file, or the files of the folder that is there."""
    kinds = _kinds(top, held)
    for name, mode in held.items():
        if name in (".", "./"):
            raise Unread(under)                 # the repository around this folder answered for it
        at, kind = os.path.join(top, _on_disk(name.rstrip("/"))), kinds.get(name)
        if kind == _FOLDER and os.path.lexists(os.path.join(at, ".git")):
            yield from _in_folder(Path(at), f"{under}{name.rstrip('/')}/", nested=True)
        elif name.endswith("/"):
            raise Unread(name)                  # git listed a repository there, and it is gone
        elif mode != _SUBMODULE:
            yield File(under + name, at, mode, by_git, kind == LINK)
        elif kind == _FOLDER:
            # git says nothing of what is in a folder where it has a submodule on record. Asked with
            # no record at all, it lists the folder as any other.
            nothing = {"GIT_INDEX_FILE": os.path.join(top, f".{uuid.uuid4().hex}")}
            inside = _names(top, "ls-files", "--others", "--exclude-standard", "--", f":(literal){name}/", more=nothing)
            yield from _as_they_are(top, dict.fromkeys(inside), under, by_git)
        elif kind is not None:
            yield File(under + name, at, None, by_git, kind == LINK)


_FOLDER, _OTHER = "folder", "other"


def _kinds(top: Path, held: Mapping[str, str | None]) -> dict[str, str]:
    """Which of these paths are a link or a folder on the disk, and of the submodules' which are
    anything at all. The list of each folder says it, and a path is asked for by itself only where
    that list has a link or a folder of such a name."""
    out: dict[str, str] = {}
    odd: dict[str, set[str] | None] = {}
    for name, git_says in held.items():
        folder, _, last = name.rstrip("/").rpartition("/")
        if folder not in odd:
            odd[folder] = _links_and_folders(os.path.join(top, _on_disk(folder)))
        among = odd[folder]
        if among is None or git_says == _SUBMODULE or (among and folded(last) in among):
            try:
                mode = os.lstat(os.path.join(top, _on_disk(name.rstrip("/")))).st_mode
            except OSError:
                continue
            out[name] = LINK if stat.S_ISLNK(mode) else _FOLDER if stat.S_ISDIR(mode) else _OTHER
    return out


def _links_and_folders(folder: str) -> set[str] | None:
    """The names in a folder that are a link or a folder, or `None` where its list cannot be read."""
    try:
        with os.scandir(folder) as inside:
            return {folded(_from_disk(one.name)) for one in inside if one.is_symlink() or one.is_dir(follow_symlinks=False)}
    except (FileNotFoundError, NotADirectoryError):
        return set()
    except OSError:
        return None


def _in_commit(repo: Path, commit: str, under: str = "", *, copy: Path | None = None) -> Iterable[File]:
    """What a commit holds, to be read from git, or from `copy`, its export on the disk."""
    held = git.tree(repo, commit)
    if held is None:
        raise Unread(commit)
    for name, entry in held.items():
        if entry.mode != _SUBMODULE:
            at = str(repo) if copy is None else os.path.join(copy, _on_disk(name))
            yield File(under + name, at, entry.mode, True, _KINDS.get(entry.mode) == LINK, entry.id)
        elif copy is None and os.path.lexists(repo / name / ".git"):
            yield from _in_commit(repo / name, entry.id, f"{under}{name}/")
        else:
            raise Unread(name)                  # a submodule that is not here


__all__ = ["LINK", "PLAIN", "RUNNABLE", "Checkout", "Commit", "Export", "File", "Files", "Source", "Unread", "composed", "content", "each",
           "files_in", "files_of", "folded", "repository_above"]
