"""The status line, the summary and the result folder read the declared success outcome, whatever
its name: Prove's panel whose `kind` is `success`, never the first event Prove lists (`app_error`).
"""

from __future__ import annotations

from typing import Any

import pytest

import f10_backend as b
import f10_text as t
import test_f10_status as status

pytestmark = pytest.mark.unit

NAMES = ("resolved", "completed", "order_placed")


def words() -> Any:
    import poisson_labs.words as module

    return module


def comparison(success: str, word: str = "worse", *, prove: str = "0.7.1", verdict: str | None = None, error: str = "no significant change") -> dict[str, Any]:
    """O33's document with `app_error` listed before the declared success."""
    doc = status.comparison(word, event=success)
    held = doc["prove"]
    failure = b.plain(b.diff(error, event="app_error", limit="0.0512"))["by_event"]["app_error"]
    # The shapes are a success's: a failure that rose is worse.
    failure["kind"] = "failure"
    held["by_event"] = {"app_error": failure, success: held["by_event"][success]}
    held["events"] = ["app_error", success]
    if prove == "0.7.2":
        for panel in held["by_event"].values():
            panel["n_unchanged_without_limit"] = 0
    if verdict is not None:
        doc["verdict"] = held["verdict"] = verdict
    return doc


def summary_of(doc: dict[str, Any]) -> str:
    return words().summary({"system": "cs-agents", "kind": "check", "posted": True, "ending": {"state": "success"}, "comparison": doc})


@pytest.mark.parametrize("prove", ["0.7.1", "0.7.2"])
@pytest.mark.parametrize("word", ["worse", "safer", "no significant change"])
@pytest.mark.parametrize("success", NAMES)
def test_the_status_is_the_declared_successes(success: str, word: str, prove: str) -> None:
    line = words().status_line(comparison(success, word, prove=prove))
    assert line == t.status_line(status.comparison(word, event=success)), line


@pytest.mark.parametrize("success", NAMES)
def test_the_summarys_table_is_the_declared_successes(success: str) -> None:
    doc = comparison(success, "worse")
    cell = next(c for c in doc["prove"]["by_event"][success]["cells"] if c["verdict"] == "worse")
    found = summary_of(doc).split(t.PARTS[2], 1)[1].split(t.PARTS[3], 1)[0]
    assert cell["config"]["scenario"] in found and "No scenario moved" not in found, found


@pytest.mark.parametrize("success", NAMES)
def test_neither_says_0_got_worse_or_that_nothing_moved_when_another_outcome_did(success: str) -> None:
    line = words().status_line(comparison(success, "no significant change", verdict="worse", error="worse"))
    assert line == "worse: 1 of 3 scenarios on app_error (refund-simple 23 → 13 of 24)", line
    traded = words().status_line(comparison(success, "safer", verdict="trade", error="worse"))
    assert traded == "trade: 1 worse on app_error and 1 safer of 3 scenarios", traded
    said = summary_of(comparison(success, "no significant change", verdict="worse", error="worse"))
    assert "0 of 3" not in said and "No scenario moved significantly.\n" not in said, said
    # Part 3 names the outcome that moved, and never says that nothing did.
    assert "No scenario moved significantly" not in said, said
    found = said.split(t.PARTS[2], 1)[1].split(t.PARTS[3], 1)[0]
    assert "| `refund-simple` | `app_error` | 23 of 24 | 13 of 24 | very sure |" in found, found


def test_the_status_says_when_no_success_is_declared() -> None:
    doc = comparison("timeout", "worse")
    doc["prove"]["by_event"]["timeout"]["kind"] = "failure"
    line = words().status_line(doc)
    assert line.startswith("worse: 1 of 3 scenarios") and line.endswith("; no success outcome declared"), line
    only = comparison("timeout", "worse", error="worse")
    del only["prove"]["by_event"]["timeout"]
    only["prove"]["events"] = ["app_error"]
    assert words().status_line(only) == "worse: 1 of 3 scenarios on app_error (refund-simple 23 → 13 of 24); no success outcome declared"
    only["prove"]["by_event"]["app_error"] = comparison("timeout")["prove"]["by_event"]["app_error"]
    only["verdict"] = only["prove"]["verdict"] = "no significant change"
    assert words().status_line(only) == "no significant change; no success outcome declared"


def test_the_summary_names_the_scenario_whose_agent_stopped_with_an_error_more_often() -> None:
    """With no outcome declared, `app_error` is the only one compared."""
    only = comparison("timeout", "worse", error="worse")
    del only["prove"]["by_event"]["timeout"]
    only["prove"]["events"] = ["app_error"]
    said = summary_of(only)
    assert "1 of 3 scenarios got worse on `app_error`" in said and "No scenario moved significantly" not in said, said
    found, same = said.split(t.PARTS[2], 1)[1].split(t.PARTS[3], 1)
    assert "| `refund-simple` | `app_error` | 23 of 24 | 13 of 24 | very sure |" in found, found
    held = [cell["config"]["scenario"] for cell in only["prove"]["by_event"]["app_error"]["cells"]]
    assert all(f"| `{name}` | " in same for name in held if name != "refund-simple") and "| `refund-simple` | " not in same, same


@pytest.mark.parametrize("success", NAMES)
def test_the_result_folder_holds_the_conversations_that_did_not_end_in_the_success(scenes: Any, monkeypatch: pytest.MonkeyPatch, success: str) -> None:
    row, diff = b.row, b.diff
    monkeypatch.setattr(b, "row", lambda run, scenario, replicate, outcome="resolved":
                        {**row(run, scenario, replicate, outcome), "outcome": success if outcome == "resolved" else outcome})
    monkeypatch.setattr(b, "diff", lambda *given, **how: diff(*given, **{"event": success, **how}))
    scene = scenes()
    done = scene.run()
    name = list(scene.backend.jobs)[0]
    before, after = scene.backend._names(name)
    broke = [r for r in scene.backend._rows(name, after) if r["outcome"] != success]
    twins = [r for r in scene.backend._rows(name, before) if (r["scenario"], r["seed"]) in {(x["scenario"], x["seed"]) for x in broke}]
    assert len(broke) == 1 and len(twins) == 1
    assert {one for one in done.files() if one.startswith("spans/")} == {f"spans/{r['id']}.json" for r in broke + twins}
