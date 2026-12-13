"""O37 says why `compare` is null: `compare_not_read`, `{reason, found}`, null when `compare`
holds Trace's document. `not_asked` when no hazard ratio was asked for; `trace_refused` when
Trace was asked to compare the one scenario and gave no comparison (its exit code 1)."""

from __future__ import annotations

from f0_support import Lab
from test_f0_server_fixes import ONE, SWAP, refusing_scenarios


def test_without_a_ratio_compare_is_not_asked(lab: Lab) -> None:
    both = lab.api.get(f"/comparisons/{SWAP}/where").must_be(200).json
    assert both["compare"] is None and both["compare_not_read"] == {"reason": "not_asked", "found": None}, both.get("compare_not_read")


def test_with_trace_s_comparison_the_key_is_null(lab: Lab) -> None:
    both = lab.api.get(f"/comparisons/{SWAP}/where", query={"max_mde_hr": "0.8"}).must_be(200).json
    assert isinstance(both["compare"], dict) and both["compare_not_read"] is None, both.get("compare_not_read")


def test_a_scenario_trace_cannot_compare_is_trace_refused(lab: Lab) -> None:
    refusing_scenarios(lab, ("compare",))
    both = lab.api.get(f"/comparisons/{SWAP}/where", query={"scenario": ONE, "max_mde_hr": "0.8"}).must_be(200).json
    assert both["compare"] is None and both["compare_not_read"] == {"reason": "trace_refused", "found": None}, both.get("compare_not_read")


def test_the_key_sits_after_compare(lab: Lab) -> None:
    both = lab.api.get(f"/comparisons/{SWAP}/where").must_be(200).json
    keys = list(both)
    assert keys.index("compare_not_read") == keys.index("compare") + 1, keys
