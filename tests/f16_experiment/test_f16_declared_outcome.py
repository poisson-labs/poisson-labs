"""An experiment's answer reads the declared success outcome, whatever its name: Prove's panel
whose `kind` is `success`, never the first event Prove lists (`app_error`)."""

from __future__ import annotations

import copy
import importlib
from typing import Any

import pytest

import f16_documents as documents
import f16_text as text

NAMES = ("resolved", "completed", "order_placed")


def record(success: str, word: str, prove: str, *, verdict: str | None = None, worse_elsewhere: bool = False) -> dict[str, Any]:
    doc = documents.diff(word)
    held = {**doc["by_event"]["resolved"], "event": success}
    failure = copy.deepcopy(documents.diff("worse" if worse_elsewhere else "no significant change")["by_event"]["resolved"])
    failure.update(event="app_error", kind="failure")
    if prove == "0.7.2":
        held["n_unchanged_without_limit"] = failure["n_unchanged_without_limit"] = 0
    doc.update(verdict=verdict or word, events=["app_error", success], by_event={"app_error": failure, success: held})
    return documents.plain(documents.record(doc["verdict"], prove=doc))


def lines(made: dict[str, Any]) -> list[str]:
    return [line.text for line in importlib.import_module(text.WORDS_MODULE).experiment(made).lines]


@pytest.mark.parametrize("prove", ["0.7.1", "0.7.2"])
@pytest.mark.parametrize(("word", "lead"), [("worse", "1 of 4 scenarios got worse "), ("safer", "1 of 4 scenarios got safer "),
                                            ("no significant change", "4 scenarios showed no significant change ")])
@pytest.mark.parametrize("success", NAMES)
def test_the_experiment_counts_the_declared_success(success: str, word: str, lead: str, prove: str) -> None:
    said = lines(record(success, word, prove))
    assert said[0].startswith(lead), said
    moved = [line for line in said if "How sure" in line]
    assert len(moved) == (word != "no significant change") and all(f": {success} " in line for line in moved), said


@pytest.mark.parametrize("success", NAMES)
def test_the_experiment_never_says_0_got_worse(success: str) -> None:
    """A trade whose worse side is another outcome names that outcome, and counts it once."""
    said = lines(record(success, "safer", "0.7.1", verdict="trade", worse_elsewhere=True))
    assert not any("0 of 4" in line or "0 got" in line for line in said), said
    assert said[0].startswith("1 of 4 scenarios got worse on app_error and 1 got safer with the model"), said


def test_the_experiment_says_when_no_success_is_declared() -> None:
    made = record("timeout", "worse", "0.7.1")
    made["prove"]["by_event"]["timeout"]["kind"] = "failure"
    assert "No success outcome is declared ([outcomes] success: missing), so these counts are of timeout." in lines(made)
