"""What is asked of the disk one way by all who ask it: where a path ends once every link on its way
is followed, whether a disk may take one name for another, and what a regular file holds.

The standard library alone: the agent's own process asks the first two (`harness/seen.py`), and may
have its own errors raised in the middle of them (`anothers`).
"""

from __future__ import annotations

import errno
import os
import stat
import unicodedata
from collections.abc import Callable

#: The most links followed for one path, as the system's own limit.
MOST_LINKS = 40
#: How a file is opened to be read: a named pipe that took the file's place a moment ago is not
#: waited on, and a terminal does not become this process's own.
_READ = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_NOCTTY", 0)


def anothers(error: BaseException) -> bool:
    """Whether an error caught here was raised by somebody else's code in the middle of ours. Python
    runs a signal's handler between any two steps, and gives it the frame it stopped; it also raises
    an error in a thread when it is asked to. Both are how a program ends its own work in time. Our
    code raises no error but of Python's own classes."""
    if type(error).__module__ != "builtins":
        return True
    step = error.__traceback__
    while step is not None and step.tb_next is not None:
        stopped, step = step.tb_frame, step.tb_next
        for given in step.tb_frame.f_locals.values():
            if given is stopped or (type(given) is tuple and any(one is stopped for one in given)):
                return True
    return False


def link_at(path: str) -> str | None:
    """A link's text, or `None` where there is no link."""
    try:
        return os.readlink(path)
    except OSError as error:
        if anothers(error):
            raise
        return None


def followed(path: str, link: Callable[[str], str | None] = link_at, *, closed: bool = False) -> tuple[list[str], str | None]:
    """The links an absolute path goes through, each where it is, and where the path ends: `None`
    where it ends nowhere, for a circle of links.

    `link` gives the text of the link at a path, or `None` where there is none. With `closed` the
    root is the top of something that is no disk, a commit's files: a link that starts from the
    disk's root or leads above that top has left it, and ends nowhere."""
    links: list[str] = []
    done, left = os.sep, _parts(path)
    while left:
        part = left.pop()
        if part == "..":
            if closed and done == os.sep:
                return links, None
            done = os.path.dirname(done)
            continue
        at = os.path.join(done, part)
        to = link(at)
        if to is None:
            done = at
            continue
        links.append(at)
        if len(links) > MOST_LINKS or (closed and to.startswith(os.sep)):
            return links, None
        if to.startswith(os.sep):
            done = os.sep
        left += _parts(to)
    return links, done


def _parts(path: str) -> list[str]:
    """A path's names, the last one first."""
    return [one for one in reversed(path.split(os.sep)) if one not in ("", ".")]


def folded(path: str) -> str:
    """A path without regard to letter case or to how an accent is written, as a disk that takes
    one name for another compares two."""
    return path.lower() if path.isascii() else unicodedata.normalize("NFC", unicodedata.normalize("NFC", path).casefold())


def regular(path: str | os.PathLike[str], *, links: bool = True) -> bytes:
    """The bytes of a regular file. `OSError` for anything else, which is not opened: a named pipe
    keeps whoever opens it waiting. With `links` off a link is something else too."""
    _is_regular(os.stat(path, follow_symlinks=links), path)
    held = os.open(path, _READ | (0 if links else getattr(os, "O_NOFOLLOW", 0)))
    with open(held, "rb") as file:
        _is_regular(os.fstat(held), path)
        return file.read()


def _is_regular(held: os.stat_result, path: str | os.PathLike[str]) -> None:
    if stat.S_ISDIR(held.st_mode):
        raise IsADirectoryError(errno.EISDIR, os.strerror(errno.EISDIR), os.fspath(path))
    if not stat.S_ISREG(held.st_mode):
        raise OSError(errno.EINVAL, "no regular file", os.fspath(path))


__all__ = ["MOST_LINKS", "anothers", "folded", "followed", "link_at", "regular"]
