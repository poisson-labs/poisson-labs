"""The sentences that quote Prove say which of its lines they quote.

When Prove refuses a plan, the plan's sentence quotes Prove's `error:` line, never the `next:`
step that follows it. The sentence used to introduce that line as Prove's "last line", which it
is not for a two-line refusal. A failed job's log line had the same wording and quoted the last
line whatever it was, so a two-line refusal put the `next:` step in the log.

Both now say what they quote: Prove's error line when it wrote one, and its last line only when
it wrote no `error:` line at all (a crash that ends in a traceback). A job's log line keeps the
line as Prove wrote it, `error:` lead and all; a plan's sentence gives it without the lead.
"""

from __future__ import annotations

from typing import Any

import pytest

from f0_support import shared_support
from test_f0_server_fixes import as_it_is
from test_f0_team_container import MARKER, FakeSetup, keys_folder

PLAN_SENTENCE = "Prove refused this plan. Its error line: {line}"
JOB_ERROR_LINE = "{fixed} Its error line: {line}"
JOB_LAST_LINE = "{fixed} Its last line: {line}"
SWEEP = "Prove's sweep stopped with an error."
TWO_LINES = b"error: the target could not be loaded\n  next: poisson-prove sweep prove.toml --replicates 6417\n"


@pytest.mark.parametrize("which", ["baseline", "compare"])
def test_a_refused_plans_sentence_names_proves_error_line(labs: Any, which: str) -> None:
    from prove_as_it_is import REFUSED_WITH_NEXT

    lab = labs()
    as_it_is(lab, refuse_with_next=True)
    held = shared_support.make_plan(lab.api, lab.fx, which).must_be(201).json["not_ready"]
    assert held["reason"] == "prove_refused"
    assert held["sentence"] == PLAN_SENTENCE.format(line=REFUSED_WITH_NEXT[0]), held["sentence"]
    assert "last line" not in held["sentence"]


def test_a_failed_jobs_line_quotes_proves_error_line_and_says_so() -> None:
    from poisson_labs.server import _jobs as jobs

    line = jobs.Worker._last_line(TWO_LINES, FakeSetup(None))
    assert line == JOB_ERROR_LINE.format(fixed=SWEEP, line="error: the target could not be loaded"), line
    assert "next:" not in line and "6417" not in line, "the next: step is in a failed job's line"


def test_a_failed_jobs_line_keeps_the_tools_own_fixed_sentence() -> None:
    from poisson_labs.server import _jobs as jobs

    fixed = "Prove's diff stopped with an error."
    line = jobs.Worker._last_line(b"warning: 2 rows skipped\nerror: the runs are not paired\n", FakeSetup(None), fixed)
    assert line == JOB_ERROR_LINE.format(fixed=fixed, line="error: the runs are not paired"), line


def test_a_failed_jobs_line_says_last_line_only_when_prove_wrote_no_error_line() -> None:
    from poisson_labs.server import _jobs as jobs

    line = jobs.Worker._last_line(b"Traceback (most recent call last):\nRateLimit: slow down\n", FakeSetup(None))
    assert line == JOB_LAST_LINE.format(fixed=SWEEP, line="RateLimit: slow down"), line
    assert jobs.Worker._last_line(b"", FakeSetup(None)) == SWEEP


def test_a_failed_jobs_error_line_holding_a_key_is_never_logged(tmp_path: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from poisson_labs.server import _jobs as jobs

    monkeypatch.setenv("POISSON_LAB_KEYS_DIR", str(keys_folder(tmp_path, MADE_UP_MODEL_KEY=MARKER)))
    monkeypatch.delenv("MADE_UP_MODEL_KEY", raising=False)
    said = f"error: the provider refused the key {MARKER}\n  next: check the key\n".encode()
    line = jobs.Worker._last_line(said, FakeSetup("MADE_UP_MODEL_KEY"))
    assert MARKER not in line and line == SWEEP
