"""Fix and prove: one plan, one approval, one job, two sweeps.

The developer's coding agent drafts a change in the working tree. The lab plans one run and
starts nothing. A person starts it, and the lab re-runs the conversations that did not resolve on
the old code and on the change, side by side, then says two things, each in a tool's words:
whether those conversations now resolve more often (Trace's fix-check on the two fresh sides),
and whether anything else got worse (Prove's comparison of the change against the baseline).

    make_plan(lab, req, slug, folder, spec)   the plan for `kind: "fix"`, nothing started
    run(worker, name, held)                   the `fix` job, in the server's one job thread

The lab suggests and verifies. It never edits the developer's repo: the old code is `git archive`
of the old commit, unpacked into the job's own folder and removed when the job ends. No number
here is the lab's but a count of records, a cost or a time: the size of change to catch is the
person's, the number of conversations is Prove's, the verdict words are Trace's and Prove's.

Importing this module starts nothing: no thread, no socket, no file, no tool.
"""

from __future__ import annotations

from ._job import run
from ._plan import FIELDS, KIND, make_plan, revised

__all__ = ["FIELDS", "KIND", "make_plan", "revised", "run"]
