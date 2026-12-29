"""What the plan and job tools say of how conversations are scored. No line holds an outcome's or a
tool's name: the outcomes are in the reason's `names`, and the tool is in the job's own document.
"""

from __future__ import annotations

import f6p_backend as b
from f6p_support import Lab

from poisson_labs import _scored as scored
from poisson_labs import mcp_plan


def test_a_plan_held_back_for_its_outcomes_is_said_with_no_outcomes_name() -> None:
    for what in ("paid_out is new", "bad_refund is new, and wrong_refund is gone"):
        said = mcp_plan.in_arguments("compare", "baseline_differs", scored.OUTCOMES.format(what=what), "/plan baseline")
        assert said == ("The outcomes in poisson.toml are not the ones the baseline was scored with. Measure a new baseline first.", "/plan baseline")
    for sentence in (scored.RULES, scored.JUDGE_AT_COMMIT, "The baseline did not run every scenario this plan covers."):
        assert mcp_plan.in_arguments("compare", "baseline_differs", sentence, None) == (sentence, None)


def test_a_run_whose_rule_was_not_read_says_so_with_no_tools_name(lab: Lab) -> None:
    name, said = f"{b.SYSTEM}-base-9", scored.unread(["refund_payment"])
    result = {"kind": "baseline", "id": b.make_id("run", name), "name": name}
    lab.backend.add_job(b.job_record(name, kind="baseline", status="done", result={**result, "rule_unread": said}))
    doc = lab.one("job", {"job": name}).doc
    lines = [line["sentence"] for line in doc["answer"]["lines"]]
    assert lines.count("A rule on a tool could not be read: no tool call of this agent was recorded.") == 1
    assert "refund_payment" not in " ".join(lines) and doc["job"]["result"]["rule_unread"] == said
    other = f"{b.SYSTEM}-base-10"
    lab.backend.add_job(b.job_record(other, kind="baseline", status="done", result={**result, "name": other}))
    assert not any(line["about"] == "rule_unread" for line in lab.one("job", {"job": other}).doc["answer"]["lines"])
