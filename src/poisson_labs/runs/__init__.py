"""Local runs: the arms, the export of a commit, the reader of Prove's store, the stamp that says
when the core last changed, and the job's own Prove spec.

    _spec     the two files of a job's `spec/` folder, built from `poisson.toml` as it stands
    _arms     the `ref` arm: a ref resolved to a commit, and the commit exported read-only
    _store    Prove's rows, through its own reader, as the facts of the runs file
    _core     the core digest each run records, and when the core last changed
    _git      the five git commands a local run may ask, each of which only reads

Imports the standard library only. `poisson_prove` is imported when a job ends, never here.
"""

from __future__ import annotations

from ._arms import export, remove, resolve
from ._core import changed_at, core_files, core_paths, digest
from ._spec import Cost, failures, scenario_ids, write
from ._store import ProveMissing, facts, rows, salt

__all__ = ["Cost", "ProveMissing", "changed_at", "core_files", "core_paths", "digest", "export", "facts", "failures",
           "remove", "resolve", "rows", "salt", "scenario_ids", "write"]
