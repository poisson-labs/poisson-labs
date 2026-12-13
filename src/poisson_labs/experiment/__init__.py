"""An experiment from a question: one plan, one approval, one job, two sweeps, one comparison.

A person asks whether one thing differs from another: the working tree against a model, a commit
against the working tree, one model against another. The lab plans one run and starts nothing. A
person starts it, and the lab runs the same scenarios on side `a`, fresh, then on side `b`,
paired with side `a`'s run, and asks Prove to compare the two. No baseline is read or named.

    make_plan(lab, req, slug, folder, spec)   the plan for `kind: "experiment"`, nothing started
    run(worker, name, held)                   the `experiment` job, in the server's one job thread

The size of change to see is the person's and nothing is put in its place. The number of
conversations is Prove's. The verdict word, every count and the limit are Prove's. The lab never
edits the developer's repo: a side that runs a commit runs `git archive` of it, unpacked into
the job's own folder and removed when the job ends.

Importing this module starts nothing: no thread, no socket, no file, no tool.
"""

from __future__ import annotations

from ._job import run
from ._plan import FIELDS, KIND, make_plan

__all__ = ["FIELDS", "KIND", "make_plan", "run"]
