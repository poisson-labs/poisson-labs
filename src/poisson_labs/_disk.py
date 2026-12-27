"""What is asked of the disk one way by all who ask it: whether two names may be one, and what a
regular file holds. The standard library alone: the agent's own process asks the first."""

from __future__ import annotations

import errno
import os
import stat
import unicodedata

#: The most links followed for one path, as the system's own limit.
MOST_LINKS = 40
#: How a file is opened to be read: a named pipe that took the file's place a moment ago is not
#: waited on, and a terminal does not become this process's own.
_READ = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_NOCTTY", 0)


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


__all__ = ["MOST_LINKS", "folded", "regular"]
