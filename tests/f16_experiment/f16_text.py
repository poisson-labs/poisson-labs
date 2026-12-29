"""The fixed text an experiment's plan, record and answer are held to. It shares no code with
any build.
"""

from __future__ import annotations

import re
from typing import Any

MODULE = "poisson_labs.experiment"
WORDS_MODULE = "poisson_labs.words"

# --- reason words and their sentences -------------------------------------------------------------

#: What the scripted backend of the chat's and the tool's tests says when it refuses a request with
#: no size of change: a made-up sentence that names the field. The chat and the tool do not print
#: it; they print `no_detectable_change`'s, which says what to give and how.
NO_MAX_MDE = "The request leaves out max_mde, the size of change to catch."

SENTENCES = {
    "no_detectable_change": "An experiment needs the size of change it has to be able to see. Give it in points with --detect.",
    "size_not_worked_out": "Prove did not give the number of conversations this experiment needs, so the size is not worked out.",
    "unknown_scenario": "A scenario you named is not in poisson.toml.",
    # Of the part `policy-store`, with the eight scenarios as `f16_support.reaching` lays them.
    "no_scenario_reaches": "No scenario was seen to reach policy-store, in 256 conversations recorded 2026-11-04 to 2026-11-13, "
                           "so there is nothing to simulate.",
    "arm_not_for_experiment": "A replayed run cannot be one side of an experiment.",
    "same_arms": "The two sides are the same, so there is nothing to compare.",
}

# --- the record -----------------------------------------------------------------------------------

RECORD_KEYS = ("id", "name", "tenant", "install", "by", "created_at")
EXPERIMENT_KEYS = ("system", "plan", "started", "question", "arms", "runs", "scenarios", "max_mde", "replicates", "verdict",
                   "sentence", "prove", "tested", "stopped", "ran", "not_read")
TESTED_KEYS = ("scenarios", "conversations", "cost_usd", "not_run")
#: What the plan's `experiment` holds.
PLAN_EXPERIMENT_KEYS = ("arms", "scenarios", "max_mde", "question", "replicates")
EIGHT = ("safer", "worse", "trade", "no significant change", "too small to tell", "higher", "lower", "mixed")

# --- arm labels (the words layer's arm words) -----------------------------------------------------


def label(arm: dict[str, Any]) -> str:
    kind = arm["kind"]
    if kind == "working_tree":
        return "your working tree"
    if kind == "ref":
        return f"the code at {arm['ref']}"
    if kind == "model":
        return f"the model {arm['model']}"
    assert kind == "local", kind
    return f"the local model {arm['model']}"


# --- the answer's lead, for the six words whose lead is written -----------------------------------


def things(n: int, noun: str = "scenario") -> str:
    return f"{n} {noun}" + ("" if n == 1 else "s")


def named(p: dict[str, Any], *words: str) -> str:
    """The scenarios that moved, in Prove's order, as the verdict line ends: two at most are joined
    by "and", and with both kinds of move in the line each has its word."""
    moved = [(cell["config"]["scenario"], cell["verdict"]) for cell in p["cells"] if cell["verdict"] in words]
    assert 1 <= len(moved) <= 2, moved
    if len({word for _, word in moved}) > 1:
        return ": " + ", ".join(f"{name} {word}" for name, word in moved)
    return ": " + " and ".join(name for name, _ in moved)


def lead(verdict: str, p: dict[str, Any], a: dict[str, Any], b: dict[str, Any]) -> str | None:
    """The words layer's verdict line with `after "{label}"` written as `with {side b} than with
    {side a}`, and the scenarios that moved named at its end. The two words with no change name
    both sides with `between {side a} and {side b}`."""
    kinded = p.get("n_worse") is not None or p.get("n_safer") is not None
    n = sum(p.get(k) or 0 for k in (("n_safer", "n_worse") if kinded else ("n_higher", "n_lower"))) + (p.get("n_unchanged") or 0)
    tail = f"with {label(b)} than with {label(a)}"
    between = f"between {label(a)} and {label(b)}"
    event = p["event"]
    if verdict in ("worse", "safer", "trade", "higher", "lower", "mixed"):
        tail += named(p, *(("worse", "safer") if kinded else ("higher", "lower")))
    return {
        "no significant change": f"{things(n)} showed no significant change {between}",
        "too small to tell": f"This experiment was too small to tell whether anything changed {between}",
        "worse": f"{p.get('n_worse')} of {things(n)} got worse {tail}",
        "safer": f"{p.get('n_safer')} of {things(n)} got safer {tail}",
        "trade": f"{p.get('n_worse')} of {things(n)} got worse and {p.get('n_safer')} got safer {tail}",
        "higher": f"{p.get('n_higher')} of {things(n)} had a higher {event} rate {tail}",
        "lower": f"{p.get('n_lower')} of {things(n)} had a lower {event} rate {tail}",
        "mixed": f"{p.get('n_higher')} of {things(n)} had a higher {event} rate and {p.get('n_lower')} a lower one {tail}",
    }.get(verdict)


#: How sure, from Prove's own thresholds, as the words layer words them.
HOW_SURE = ((0.001, "very sure"), (0.01, "sure"), (0.05, "fairly sure"))


def how_sure(q: float) -> str | None:
    return next((word for below, word in HOW_SURE if q < below), None)


def moved_line(cell: dict[str, Any], event: str = "resolved") -> str:
    """The words layer's line for a scenario that moved: side a's count first, then side b's."""
    fell = cell["events_b"] < cell["events_a"]
    sure = how_sure(float(cell["q"]))
    return (f"{cell['config']['scenario']}: {event} {'fell' if fell else 'rose'} from {cell['events_a']} of {cell['n_a']} "
            f"to {cell['events_b']} of {cell['n_b']}. How sure: {sure}.")


def points_up(fraction: str) -> str:
    """A limit as points, one decimal, rounded up, as the words layer prints it."""
    from decimal import ROUND_CEILING, Decimal

    return str((Decimal(fraction) * 100).quantize(Decimal("0.1"), rounding=ROUND_CEILING))


def limit_line(max_mde_unchanged: str) -> str:
    """The limit sentence: the words layer's, said of an experiment."""
    return (f"This experiment catches a change of {points_up(max_mde_unchanged)} points or more at least 4 times in 5, "
            "and can miss a smaller one.")


#: The two words in whose answer the limit stands. In the others something moved, and it is in `/stats`.
WITH_THE_LIMIT = ("no significant change", "too small to tell")


def others_line(n_unchanged: int) -> str:
    return f"The other {n_unchanged} showed no significant change. A run this size can miss a small one."


def whole_points(max_mde: str) -> str:
    """`"0.10"` as the plan's `can see` row prints it: `10`. Held for a whole number of points
    only."""
    from decimal import Decimal

    points = Decimal(max_mde) * 100
    assert points == points.to_integral_value(), "these tests hold the can-see row for whole points only"
    return str(int(points))


# --- banned words: the words layer's, and EX.23's own ---------------------------------------------

#: The words layer's banned words, as its own tests hold them (`tests/f5_words/f5_text.py`): the
#: words it never prints, the words of a command or a judgement, the words of chance.
F5_FORBIDDEN = ("episode", "episodes", "node", "nodes", "the graph", "passed", "failed",
                "ship", "block", "safe", "unsafe", "pass", "should", "must", "recommend", "revert", "roll back", "merge", "deploy",
                "chance", "random", "luck", "noise", "fluke")
#: The answer's banned verbs (no use, switch, recommend or better) and EX.23's (use, switch,
#: choose or prefer as a verb about a side), with their plain forms. No line of this module has
#: cause to hold any of them.
SIDE_VERBS = ("use", "uses", "used", "using", "switch", "switches", "switched", "switching", "choose", "chooses", "chose",
              "chosen", "choosing", "prefer", "prefers", "preferred", "preferring", "better", "recommends",
              "recommended")


def banned_in(text: str) -> list[str]:
    """Each banned word a line holds, as a whole word, whatever its case."""
    low = text.lower()
    return [w for w in (*F5_FORBIDDEN, *SIDE_VERBS) if re.search(rf"(?<![a-z0-9_-]){re.escape(w)}(?![a-z0-9_-])", low)]


# --- the asked row --------------------------------------------------------------------------------

ASKED_CUT = 200


def asked_holds(shown: str, question: str) -> bool:
    """Whether `shown` is the question as a quoted label, whole when it is at most 200 characters
    and cut there with an ellipsis otherwise. Whether the ellipsis is one of the 200 is left open,
    so both are taken."""
    if not (shown.startswith('"') and shown.endswith('"') and len(shown) >= 2):
        return False
    inner = shown[1:-1]
    if len(question) <= ASKED_CUT:
        return inner == question
    if not inner.endswith("…"):
        return False
    kept = inner[:-1]
    return len(kept) in (ASKED_CUT - 1, ASKED_CUT) and question.startswith(kept)


# --- the contract's and the MCP server's fixed text the MCP lane reads ----------------------------

#: The git subcommands the lab may run in the developer's folder, and no other.
GIT_ALLOWED = ("archive", "rev-parse", "diff", "status", "log", "ls-files", "ls-tree", "cat-file")
MONEY = re.compile(r"^[0-9]+(\.[0-9]{1,6})?$")
NAME = re.compile(r"^[a-z0-9-]+-experiment-[0-9]+$")
