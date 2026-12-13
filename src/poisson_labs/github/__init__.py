"""The lab's pull request checks.

    poisson github setup    writes `.github/workflows/poisson.yml` on a typed `y`
    poisson github run      the workflow's one step on the team's own runner
    poisson open FILE       opens a check's result file on a developer's machine

A pull request gets three things, all open: a commit status in Prove's words, the workflow run's
summary, and a result file. Nothing here builds a request to any Poisson host, reads a cloud
token, or imports an HTTP package beyond the standard library's; the run talks to the local server
on loopback and to the GitHub API host the runner names, and to nothing else. The workflow
template is this package's data, `poisson.yml.template`.
"""

from __future__ import annotations

import os
from typing import Any

__all__ = ["main", "report"]


def report(result_folder: str | os.PathLike[str] | Any) -> None:
    """The seam for signing in to a team workspace: what a check would send to the team's workspace.
    This build sends nothing, reads nothing, writes nothing, and returns `None`."""
    return None


def main(verb: str, args: list[str]) -> int:
    """`poisson github <verb>`: `setup` or `run`."""
    if verb == "setup":
        from . import _setup

        return _setup.main(args)
    if verb == "run":
        from . import _run

        return _run.main(args)
    raise ValueError(verb)
