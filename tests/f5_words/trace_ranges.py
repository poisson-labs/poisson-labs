"""Trace's `compare/1` `comparison` in both of its forms: with `decided_by`, the test or the range
that settled the verdict, and without it, as every Trace up to 0.7.0 writes it.

The documents that name what decided are built by hand from Trace's published keys, one for each way
a comparison can end. `ranged` gives them; `DIFFERENT` and `SETTLED` hold one of each with the line it
is read out as.
"""

from __future__ import annotations

from typing import Any

import f5_documents as d

METHOD = "pooled per-step rate ratio, stratified Miettinen-Nurminen score range"


def ranged(verdict: str, decided_by: str | None, low: float | None, high: float | None, *, ratio: float | None = 1.0, asked: float = 1.5,
           p: float = 0.521, limit: float | None = 1.532, level: float | None = 0.95, observed: float = 110.0, expected: float = 114.6,
           direction: str | None = None) -> dict[str, Any]:
    """A comparison that names what decided it, its keys in Trace's order. A `high` or a `ratio` of
    `None` is a range with no upper end and a pair with no ratio. `direction` is the sentence of
    Trace's that goes with the counts, unless another is given."""
    said = d.EARLIER if observed < expected else d.LATER if observed > expected else d.NO_DIRECTION
    guidance = None if verdict != "too small to tell" else {
        "deaths": None, "runs": None, "inputs": None, "repeats": None if decided_by != "range" else 10,
        "accepts_at": None if decided_by != "range" or not low or high is None else round(max(high, 1 / low) + 0.0005, 3)}
    return {"cells": 50, "excluded_cells": {"a_only": 0, "b_only": 0}, "observed_a": observed, "expected_a": expected,
            "variance": 0.0 if low is None else 49.1, "statistic": 0.0 if low is None else 0.412, "p": p, "alpha": 0.05,
            "direction": said if direction is None else direction, "paired": False,
            "hazard_ratio": ratio, "hazard_ratio_lo": low, "hazard_ratio_hi": high, "hazard_ratio_method": METHOD, "hazard_ratio_level": level,
            "mde_hazard_ratio": limit, "max_mde_hr": asked, "verdict": verdict, "decided_by": decided_by, "guidance": guidance}


MORE_OFTEN = ranged("different", "test", 1.1406, 1.9792, ratio=1.5, p=0.00197, limit=1.412, observed=60.0, expected=75.0)
LESS_OFTEN = ranged("different", "test", 0.4418, 0.8127, ratio=0.6, p=0.0008, limit=1.61, observed=75.0, expected=60.0)
NONE_BEFORE = ranged("different", "test", 4.7702, None, ratio=None, p=2.3e-08, limit=None, observed=0.0, expected=11.5)
NONE_AFTER = ranged("different", "test", 0, 0.2096, ratio=0, p=2.3e-08, limit=None, observed=23.0, expected=11.5)

NO_DIFFERENCE = ranged("no significant difference", "range", 0.8381, 1.4177, ratio=1.0901)
REACHES_A_RISE = ranged("too small to tell", "range", 0.8381, 1.4177, ratio=1.0901, asked=1.3)
REACHES_A_FALL = ranged("too small to tell", "range", 0.24405, 1.12129, ratio=0.5714, asked=1.2, p=0.094, limit=None, observed=9.0, expected=7.4)
REACHES_EITHER = ranged("too small to tell", "range", 0.5512, 1.9014, ratio=1.0237, p=0.871, limit=2.281)
BY_THE_FLOOR = ranged("too small to tell", "floor", 0.4217, 2.3683, ratio=1.0, asked=3, p=1.0, limit=16.55, observed=7.0, expected=7.0)
NO_VARIANCE = ranged("too small to tell", None, None, None, ratio=None, p=1.0, limit=None, observed=20.0, expected=20.0)

#: Each way a comparison ends in a difference, and the line it is read out as.
DIFFERENT: dict[str, tuple[dict[str, Any], str]] = {
    "more often": (MORE_OFTEN, (
        "Trace: different. Over all steps, conversations still running fail more often in the change than in the baseline. The 95% range of the "
        "per-step failure rate is 1.14 to 1.98 times the baseline's (log-rank, p = 0.002).")),
    "less often": (LESS_OFTEN, (
        "Trace: different. Over all steps, conversations still running fail less often in the change than in the baseline. The 95% range of the "
        "per-step failure rate is 0.44 to 0.81 times the baseline's (log-rank, p = 8.0e-04).")),
    "no failure before": (NONE_BEFORE, (
        "Trace: different. Over all steps, conversations still running fail more often in the change than in the baseline. The 95% range of the "
        "per-step failure rate is from 4.77 times the baseline's up (log-rank, p = 2.3e-08).")),
    "no failure after": (NONE_AFTER, (
        "Trace: different. Over all steps, conversations still running fail less often in the change than in the baseline. The 95% range of the "
        "per-step failure rate is from 0 to 0.21 times the baseline's (log-rank, p = 2.3e-08).")),
}

#: Each way a comparison ends without a difference, and the line it is read out as.
SETTLED: dict[str, tuple[dict[str, Any], str]] = {
    "no significant difference": (NO_DIFFERENCE, (
        "Trace: no significant difference. The 95% range of the per-step failure rate, 0.84 to 1.42 times the baseline's, lies inside the "
        "1.5-fold change asked for.")),
    "too small, a rise": (REACHES_A_RISE, (
        "Trace: too small to tell. The 95% range of the per-step failure rate, 0.84 to 1.42 times the baseline's, still reaches a 1.3-fold rise.")),
    "too small, a fall": (REACHES_A_FALL, (
        "Trace: too small to tell. The 95% range of the per-step failure rate, 0.24 to 1.12 times the baseline's, still reaches a 1.2-fold fall.")),
    "too small, either way": (REACHES_EITHER, (
        "Trace: too small to tell. The 95% range of the per-step failure rate, 0.55 to 1.90 times the baseline's, still reaches a 1.5-fold change "
        "either way.")),
    "too small, by the floor": (BY_THE_FLOOR, (
        "Trace: too small to tell. The 95% range of the per-step failure rate, 0.42 to 2.37 times the baseline's, rests on too few conversations "
        "to rule out a 3-fold change.")),
    "too small, no variance": (NO_VARIANCE, (
        "Trace: too small to tell. These conversations give Trace's test no way to tell the two rates apart.")),
    "too small, no upper end": (ranged("too small to tell", "range", 0.4412, None, ratio=None, asked=3, p=0.083, limit=None, observed=0.0, expected=1.5), (
        "Trace: too small to tell. The 95% range of the per-step failure rate, from 0.44 times the baseline's up, still reaches a 3-fold rise.")),
    "too small, no lower end": (ranged("too small to tell", "range", 0, 2.0941, ratio=0, asked=1.5, p=0.157, limit=None, observed=2.0, expected=1.0), (
        "Trace: too small to tell. The 95% range of the per-step failure rate, from 0 to 2.09 times the baseline's, still reaches a 1.5-fold change "
        "either way.")),
    "too small, no lower end, a fall": (ranged("too small to tell", "range", 0, 1.2104, ratio=0, asked=1.5, p=0.064, limit=None, observed=4.0, expected=2.0), (
        "Trace: too small to tell. The 95% range of the per-step failure rate, from 0 to 1.21 times the baseline's, still reaches a 1.5-fold fall.")),
}
