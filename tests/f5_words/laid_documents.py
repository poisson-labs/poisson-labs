"""Comparisons of four scenarios, with the counts a test lays over one cell at a time.

They start from a kept document of Prove's, so everything a test does not lay is as Prove wrote it.
"""

from __future__ import annotations

from typing import Any

import prove_documents as docs

SCENARIOS = ("refund", "cancel", "seat_change", "baggage")


def cell(comparison: dict[str, Any], event: str, scenario: str) -> dict[str, Any]:
    held: dict[str, Any] = next(one for one in comparison["prove"]["by_event"][event]["cells"] if one["config"]["scenario"] == scenario)
    return held


def lay(comparison: dict[str, Any], event: str, scenario: str, before: int, after: int, word: str = "unchanged", *, counts: bool = False,
        pairs: int = 182, of: tuple[int, int] = (182, 182)) -> None:
    """One cell's counts: `before` and `after` of the pairs, which are also the sides' own where
    `of` is not given. `counts` is whether Prove counts the word."""
    held = cell(comparison, event, scenario)
    held.update(events_a=before, events_b=after, n_a=of[0], n_b=of[1], pairs=pairs, verdict=word, holm=counts, holm_one_sided=counts,
                rate_a=before / of[0], rate_b=after / of[1], direction="higher" if after > before else "lower" if after < before else "unchanged")
    for side, events in (("share_a", before), ("share_b", after)):
        held[side] = {"value": events / pairs} if pairs else None


def say(comparison: dict[str, Any], word: str) -> dict[str, Any]:
    comparison["verdict"] = comparison["prove"]["verdict"] = word
    return comparison


def quiet(name: str = "desk-compare-2") -> dict[str, Any]:
    """Four scenarios of 182 conversations a side, in which nothing moved."""
    held, _ = docs.planted("0.7.5", "flags_not_counted", name=name)
    for event, n in (("resolved", 109), ("unresolved", 73)):
        for scenario in SCENARIOS:
            lay(held, event, scenario, n, n)
    return say(held, "no significant change")


def coverage(comparison: dict[str, Any], scenario: str, **more: int) -> None:
    next(one for one in comparison["prove"]["coverage"] if one["config"]["scenario"] == scenario).update(more)
