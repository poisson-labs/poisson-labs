"""The Python environments that lie in a checkout.

What is installed in an environment is nobody's edit and no file of an agent's, also where git lists
it: one that `python -m venv` made on Python 3.11 or 3.12 tells git nothing of itself, and a person
may have committed one. An environment is known by Python's own mark in it (`pyvenv.cfg`), or by
being the one of the Python that runs here. One that holds the system's own folder is told apart by
the folders its packages are installed in, since the agent's code lies beside those.

Nothing is written, and no program is started.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Callable, Iterable
from pathlib import Path

#: The file Python leaves at the top of an environment.
MARK = "pyvenv.cfg"


def _is_in(at: str, folder: str) -> bool:
    return at == folder or at.startswith(folder.rstrip(os.sep) + os.sep)


def running(kept: Iterable[str], passed: Callable[[str], list[str]]) -> tuple[list[str], list[str]]:
    """Where the Python that runs here is, as two lists of whole paths: its folders, and the links
    on the way to them. `kept` are the folders that hold an agent's code, each with no link in its
    path, and `passed` gives the links a path goes through and then where it ends."""
    folders: list[str] = []
    links: list[str] = []
    for prefix in dict.fromkeys(os.path.join(os.getcwd(), one) for one in (sys.prefix, sys.exec_prefix)):
        *through, end = passed(prefix)
        links += through
        if not any(_is_in(one, end) for one in kept):
            folders.append(end)
            continue
        import sysconfig        # asked for in this one case, so that an agent's process rarely loads it

        given = {"base": end, "platbase": end}
        inside = {os.path.realpath(sysconfig.get_path(name, vars=given)) for name in ("stdlib", "platstdlib", "purelib", "platlib")}
        folders += sorted(one for one in inside if _is_in(one, end) and not any(_is_in(kept_one, one) for kept_one in kept))
    return folders, links


def in_checkout(top: Path, folder: Path, names: Iterable[str], *, marked: Callable[[str], bool] | None = None) -> tuple[str, ...]:
    """The folders of a checkout that are environments' own, from its top. `folder` is the system's,
    and `names` are files git names in the checkout. Whether a folder has Python's mark is asked of
    the disk, or of `marked`, a folder in, for a commit whose files are on none."""
    from poisson_labs.harness.seen import passed

    here, system = os.path.realpath(top), os.path.realpath(folder)
    folders, links = running([system], passed)
    out = {os.path.relpath(one, here).replace(os.sep, "/") for one in (*folders, *links) if one != here and _is_in(one, here)}
    known = {"": False}

    def has_mark(at: str) -> bool:
        return os.path.isfile(os.path.join(here, at, MARK))

    def installed(at: str) -> bool:
        """Whether this folder is an environment, or lies in one."""
        if at not in known:
            around = installed(at.rpartition("/")[0])
            if is_one := not around and (marked or has_mark)(at) and not _is_in(system, os.path.join(here, at)):
                out.add(at)
            known[at] = around or is_one
        return known[at]

    for name in names:
        installed(name.rpartition("/")[0])
    return tuple(sorted(out))


def within(name: str, folders: Iterable[str]) -> bool:
    """Whether a file's name is one of these folders', or a link that is one."""
    return any(name == one or name.startswith(one + "/") for one in folders)


__all__ = ["MARK", "in_checkout", "running", "within"]
