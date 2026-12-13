"""A plan previewed: worked out and answered, and nothing kept.

A page that offers "Run baseline" says what the baseline would be, its conversations and its
estimate, before any plan exists. The plan call takes `preview: true` for that: the plan is
worked out as it would be made, answered 200 with `preview: true`, and nothing of it stays. No
plan is listed or stored, no name is used up, no folder is left behind, and nothing can be started
from it. Without the key, and with `preview: false`, the call makes a plan as before.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest

from f0_support import Lab, names_of, q, shared_support

KEPT_THE_SAME = ("kind", "episodes", "estimate_usd", "estimate_source", "cap_usd", "covers", "leaves_out", "where", "calls", "ready", "says")


def preview(lab: Lab, kind: str = "baseline", **more: Any) -> Any:
    return lab.api.post(f"/systems/{lab.s}/plans", {"kind": kind, "preview": True, **more})


def left(lab: Lab) -> tuple[set[str], set[str]]:
    """The plan files and the job folders in the lab's home."""
    plans, jobs = Path(lab.home) / "plans", Path(lab.home) / "jobs"
    return ({p.name for p in plans.glob("*")} if plans.is_dir() else set(), {p.name for p in jobs.glob("*")} if jobs.is_dir() else set())


def test_a_previewed_baseline_is_answered_as_its_plan_would_be(lab: Lab) -> None:
    seen = preview(lab).must_be(200).json
    assert seen["schema"] == "poisson.api.plan/1" and seen["preview"] is True and seen["kind"] == "baseline"
    assert isinstance(seen["episodes"], int) and seen["episodes"] >= 1
    made = lab.api.post(f"/systems/{lab.s}/plans", {"kind": "baseline"}).must_be(201).json
    assert "preview" not in made or made["preview"] is False
    for key in KEPT_THE_SAME:
        assert seen[key] == made[key], f"{key}: previewed {seen[key]!r}, made {made[key]!r}"
    assert (seen["sweep"] or {}).get("plan") == (made["sweep"] or {}).get("plan")


def test_a_preview_keeps_nothing_and_uses_up_no_name(lab: Lab) -> None:
    listed = names_of(lab.api, f"/systems/{lab.s}/plans")
    files = left(lab)
    numbers = [int(found.group(1)) for name in listed if (found := re.fullmatch(rf"{re.escape(lab.s)}-base-(\d+)", name))]
    for _ in range(3):
        seen = preview(lab).must_be(200).json
        assert seen["job"] is None and seen["approve_with"] is None
        lab.api.get(f"/plans/{q(seen['name'])}").must_be_error(404, "not_found")
        lab.api.post(f"/plans/{q(seen['name'])}/start", {}).must_be_error(404, "not_found")
    assert names_of(lab.api, f"/systems/{lab.s}/plans") == listed
    assert left(lab) == files, "a preview left a file or a folder behind"
    made = lab.api.post(f"/systems/{lab.s}/plans", {"kind": "baseline"}).must_be(201).json
    assert made["name"] == f"{lab.s}-base-{max(numbers, default=0) + 1}", "previews used up plan names"


def test_a_previewed_comparison_is_answered_too_and_starts_nothing(lab: Lab) -> None:
    jobs = names_of(lab.api, "/jobs")
    seen = preview(lab, "compare").must_be(200).json
    assert seen["preview"] is True and seen["kind"] == "compare" and "covers" in seen and "leaves_out" in seen
    assert names_of(lab.api, "/jobs") == jobs


@pytest.mark.parametrize("value", ["yes", 1, None, []])
def test_preview_is_true_or_false_and_nothing_else(lab: Lab, value: Any) -> None:
    reply = lab.api.post(f"/systems/{lab.s}/plans", {"kind": "baseline", "preview": value})
    if value is None:
        reply.must_be(201)       # a key sent as null is a key not sent
    else:
        reply.must_be_error(400, "bad_request", "bad_value")


def test_preview_false_makes_a_plan_as_before(lab: Lab) -> None:
    made = lab.api.post(f"/systems/{lab.s}/plans", {"kind": "baseline", "preview": False}).must_be(201).json
    assert made["name"] in names_of(lab.api, f"/systems/{lab.s}/plans")
    lab.api.get(f"/plans/{q(made['name'])}").must_be(200)


def test_a_plan_of_a_later_kind_is_not_previewed(lab: Lab) -> None:
    lab.api.post(f"/systems/{lab.s}/plans", {"kind": "fix", "preview": True}).must_be_error(400, "bad_request", "wrong_field")


def test_a_plan_made_after_a_preview_is_the_plan_the_preview_showed(lab: Lab) -> None:
    seen = preview(lab).must_be(200).json
    made = shared_support.plan(lab.api, lab.fx, "baseline") if "baseline" in getattr(lab.fx, "plans", {}) else \
        lab.api.post(f"/systems/{lab.s}/plans", {"kind": "baseline"}).must_be(201).json
    if made["scenarios"] is None:
        assert (made["episodes"], made["estimate_usd"]) == (seen["episodes"], seen["estimate_usd"])
