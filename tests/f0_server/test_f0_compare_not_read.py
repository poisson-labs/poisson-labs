"""O37 says why `compare` is null: `compare_not_read`, `{reason, found}`, null when `compare`
holds Trace's document. `not_asked` when no hazard ratio was asked for; `trace_refused` when
Trace was asked to compare the one scenario and gave no comparison (its exit code 1).

And which hazard ratio O37 takes: a decimal above 1."""

from __future__ import annotations

import pytest
from f0_support import Lab
from test_f0_server_fixes import ONE, SWAP, refusing_scenarios


def test_without_a_ratio_compare_is_not_asked(lab: Lab) -> None:
    both = lab.api.get(f"/comparisons/{SWAP}/where").must_be(200).json
    assert both["compare"] is None and both["compare_not_read"] == {"reason": "not_asked", "found": None}, both.get("compare_not_read")


def test_with_trace_s_comparison_the_key_is_null(lab: Lab) -> None:
    both = lab.api.get(f"/comparisons/{SWAP}/where", query={"max_mde_hr": "1.5"}).must_be(200).json
    assert isinstance(both["compare"], dict) and both["compare_not_read"] is None, both.get("compare_not_read")


def test_a_scenario_trace_cannot_compare_is_trace_refused(lab: Lab) -> None:
    refusing_scenarios(lab, ("compare",))
    both = lab.api.get(f"/comparisons/{SWAP}/where", query={"scenario": ONE, "max_mde_hr": "1.5"}).must_be(200).json
    assert both["compare"] is None and both["compare_not_read"] == {"reason": "trace_refused", "found": None}, both.get("compare_not_read")


def test_the_key_sits_after_compare(lab: Lab) -> None:
    both = lab.api.get(f"/comparisons/{SWAP}/where").must_be(200).json
    keys = list(both)
    assert keys.index("compare_not_read") == keys.index("compare") + 1, keys


@pytest.mark.parametrize("ratio", ["1", "1.0", "0.8", "0"])
def test_a_ratio_that_is_no_size_of_change_is_refused_and_no_trace_is_run(lab: Lab, ratio: str) -> None:
    """A hazard ratio of 1 is no change, and one under it is not a size worth catching: 400
    `bad_request`, `max_mde_hr`, in a sentence that says what is taken, before any tool is run."""
    for query in ({"max_mde_hr": ratio}, {"scenario": ONE, "max_mde_hr": ratio}):
        said = lab.api.get(f"/comparisons/{SWAP}/where", query=query).must_be_error(400, "bad_request", "max_mde_hr").json
        assert said["sentence"] == "max_mde_hr is the hazard ratio worth catching, a decimal number above 1 written as text."
    assert lab.ran("poisson-trace") == []


def test_a_ratio_just_above_1_is_taken_and_passed_as_given(lab: Lab) -> None:
    both = lab.api.get(f"/comparisons/{SWAP}/where", query={"max_mde_hr": "1.01"}).must_be(200).json
    assert isinstance(both["compare"], dict) and both["compare_not_read"] is None, both.get("compare_not_read")
    compared = [command for command in lab.ran("poisson-trace") if "compare" in command]
    assert [command[command.index("--max-mde-hr") + 1] for command in compared] == ["1.01"], compared
