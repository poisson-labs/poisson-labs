"""The guard's planted sentences: the answers a model's sentence is checked under, the
sentences that must pass, the sentences that must fail with the check that drops each, and the
mispaired sentences of the guard's known limit.

**The answers.** `downstream` is the real function on a hand-built answer of F7's. The others are
built by hand from the layer's own line templates, each with a stated allowed set. Every number
and name is made up. What `verdict()`, `where()` and `plan()` themselves put in an allowed set is
held by those functions' own tests; here the set is given, and only the guard is held.

**The sentences.** Each is written so that the guard's tokens read it one way. A sentence the
token table could read two ways is not here (the tests' README lists what was left out and why).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import f5_support as s
import f5_text as text

LABEL = "prompts/refunds.md, as a file"

# --- the answers ------------------------------------------------------------------------------------


def downstream() -> Any:
    """The downstream answer, from the real function. It says: this file reaches 1 agent and 2
    tools; of 3 scenarios 1 is reached, 1 not seen, 1 not known. Rows: `refund_request · reached ·
    24 runs`, `seat_change · not seen · 31 runs`, `lost_bag · not known · runs not known`."""
    return s.lab().downstream(s.answered(), label=LABEL)


def downstream_too_few() -> Any:
    """The downstream answer again, with F7's line "Fewer than 30 recorded runs, and none
    reached."."""
    lines = [
        ("reached", "1 scenario is reached.", None),
        ("unknown_too_few_runs", "1 scenario: not known. Fewer than 30 recorded runs, and none reached.", None),
    ]
    scenarios = [s.scenario("refund_request", "reached", 30), s.scenario("seat_change", "unknown", 5)]
    headline = "This part reaches 1 tool. Of 2 scenarios: 1 reached, 0 not seen in recorded runs, 1 not known."
    return s.lab().downstream(s.answered(headline=headline, lines=lines, scenarios=scenarios), label="billing, as a part")


def off_the_map() -> Any:
    """A downstream answer whose lines hold none of F7's outcome words."""
    lines = [("not_on_map_no_match", "1 name matches no part of the map. Nearest names are listed where there are any.", None)]
    result = s.answered(headline="That name is not on the map.", lines=lines, changed=[], reaches=[], scenarios=[], not_on_map=[s.off_map("billng", "billing")])
    return s.lab().downstream(result, label="billng, as a part")


SCENARIO_NAMES = ("irregular_ops", "lost_bag", "refund_request", "seat_change")


def worse() -> Any:
    """A verdict, `worse`."""
    return s.made(
        "verdict",
        "worse",
        [
            '1 of 8 scenarios got worse after "tighten refunds": irregular_ops',
            "irregular_ops: resolved fell from 21 of 24 to 13 of 24. How sure: sure.",
            "The other 7 showed no significant change. A run this size can miss a small one.",
            "This run catches a change of 16.9 points or more at least 4 times in 5, and can miss a smaller one.",
        ],
        tool="Prove",
        label="#3 tighten refunds",
        next="/where irregular_ops",
        more="/stats",
        numbers=[("1", "count"), ("8", "count"), ("21", "count"), ("24", "count"), ("13", "count"), ("7", "count"), ("16.9", "points")],
        verdict_words=["worse", "unchanged", "sure", "resolved", "no significant change"],
        bounds=[("16.9", "limit")],
        names=["tighten refunds", "#3", *SCENARIO_NAMES],
    )


def safer() -> Any:
    """A verdict, `safer`."""
    return s.made(
        "verdict",
        "safer",
        [
            '2 of 8 scenarios got safer after "loosen checks": lost_bag and seat_change',
            "lost_bag: resolved rose from 13 of 24 to 21 of 24. How sure: very sure.",
            "seat_change: resolved rose from 15 of 24 to 22 of 24. How sure: fairly sure.",
            "The other 6 showed no significant change. A run this size can miss a small one.",
            "This run catches a change of 18.3 points or more at least 4 times in 5, and can miss a smaller one.",
        ],
        tool="Prove",
        numbers=[("2", "count"), ("8", "count"), ("13", "count"), ("24", "count"), ("21", "count"), ("15", "count"), ("22", "count"), ("6", "count"), ("18.3", "points")],
        verdict_words=["safer", "unchanged", "very sure", "fairly sure", "resolved", "no significant change"],
        bounds=[("18.3", "limit")],
        names=["loosen checks", *SCENARIO_NAMES],
    )


def no_change() -> Any:
    """A verdict, `no significant change`."""
    return s.made(
        "verdict",
        "no significant change",
        ['8 scenarios showed no significant change after "reword greeting"',
         "This run catches a change of 12.4 points or more at least 4 times in 5, and can miss a smaller one."],
        tool="Prove",
        numbers=[("8", "count"), ("12.4", "points")],
        verdict_words=["no significant change", "unchanged"],
        bounds=[("12.4", "limit")],
        names=["reword greeting", *SCENARIO_NAMES],
    )


def too_small() -> Any:
    """A verdict, `too small to tell`: that comes first, and the limit after it."""
    return s.made(
        "verdict",
        "too small to tell",
        [
            'This run was too small to tell whether anything changed after "reword greeting"',
            "This run catches a change of 52.4 points or more at least 4 times in 5, and can miss a smaller one.",
        ],
        tool="Prove",
        numbers=[("8", "count"), ("52.4", "points")],
        verdict_words=["too small to tell", "no significant change", "unchanged"],
        bounds=[("52.4", "limit")],
        names=["reword greeting", *SCENARIO_NAMES],
    )


def where() -> Any:
    """Where runs die."""
    return s.made(
        "where",
        "ended",
        ["9 of 11 conversations that did not resolve in irregular_ops ended at step 4, the rebook_flight tool call."],
        tool="Trace",
        rows=[("worth opening", ["seed 03"])],
        numbers=[("9", "count"), ("11", "count"), ("4", "step"), ("03", "seed")],
        names=["irregular_ops", "rebook_flight"],
    )


def plan() -> Any:
    """A plan."""
    return s.made(
        "plan",
        "plan",
        ["192 conversations of cs-agents on this machine, ~$1.63 of your agent's own calls, cap $2.00"],
        tool="Prove",
        rows=[("simulates", ["every scenario 24 times"]), ("where", ["this machine"])],
        numbers=[("192", "count"), ("1.63", "money"), ("2.00", "money"), ("24", "count")],
        bounds=[("2.00", "cap")],
    )


def baseline() -> Any:
    """The baseline."""
    return s.made(
        "baseline",
        "baseline",
        ["cs-agents resolved 161 of 192 conversations."],
        tool="Prove",
        numbers=[("161", "count"), ("192", "count")],
        verdict_words=["resolved"],
    )


def stats() -> Any:
    """Statistics: a q is held with the class `q`."""
    return s.made(
        "stats",
        "stats",
        [],
        tool="Prove",
        rows=[("irregular_ops", ["87.5 → 54.2 points  q 0.004  p 0.001  could see 16.9 up, 17.2 down"])],
        numbers=[("87.5", "percent"), ("54.2", "percent"), ("0.004", "q"), ("0.001", "q"), ("16.9", "points"), ("17.2", "points")],
        bounds=[("16.9", "limit"), ("17.2", "limit")],
        names=["irregular_ops"],
    )


def two_conversations() -> Any:
    """A count of 2 and no money."""
    return s.made("running", "running", ["2 of 192 conversations"], tool="Prove", numbers=[("2", "count"), ("192", "count")])


ANSWERS: dict[str, Callable[[], Any]] = {
    one.__name__: one
    for one in (downstream, downstream_too_few, off_the_map, worse, safer, no_change, too_small, where, plan, baseline, stats, two_conversations)
}


def answer(name: str) -> Any:
    return ANSWERS[name]()


# --- sentences that must pass (F5.15) ---------------------------------------------------------------
# (the answer, the sentences). At least 20; each kind of answer; both lengths.

LONGEST = ("This change reaches 1 agent and 2 tools, and " * 5 + "refund_request is reached with 24 runs").ljust(239, "x")[:239] + "."

PASS: list[tuple[str, tuple[str, ...]]] = [
    ("downstream", ("This change reaches 1 agent and 2 tools.",)),
    ("downstream", ("refund_request is reached with 24 runs.",)),
    ("downstream", ("`seat_change` is not seen in 31 recorded runs.",)),
    ("downstream", ("lost_bag is not known.",)),
    ("downstream", ("Of 3 scenarios, 1 is reached.", "1 is not seen and 1 is not known.")),
    ("downstream", ("`prompt:refunds-prompt` reaches `tool:lookup_flight` and `tool:quote_refund`.",)),
    ("downstream", ("agent:cs-agents is one of 3 parts this change reaches.",)),
    ("downstream", ("Three scenarios were checked.",)),
    ("downstream", ('"prompts/refunds.md, as a file" is what was asked.',)),
    ("downstream", ("'lost_bag' is not known.", "“refund_request” is reached.")),
    ("downstream_too_few", ("refund_request is reached with 30 runs, and seat_change has 5.",)),
    ("off_the_map", ("`billng` matches 1 name near it, `billing`.",)),
    ("worse", ("irregular_ops got worse.",)),
    ("worse", ("In irregular_ops, resolved went from 21 of 24 to 13 of 24.",)),
    ("worse", ("This run catches a change of 16.9 points or more at least 4 times in 5, and can miss a smaller one.",)),
    ("worse", ("1 of 8 scenarios got worse, and Prove is sure.", "A change under 16.9 pts would not show.")),
    ("worse", ("The other 7 showed no significant change.",)),
    ("worse", ('"tighten refunds" made 1 scenario worse.',)),
    ("worse", ("A change below 16.9 percentage points is outside what this run can show.",)),
    ("worse", ("Less than 16.9 points is too little for this run.", "lost_bag is unchanged.")),
    ("safer", ("2 of 8 scenarios got safer.",)),
    ("safer", ("lost_bag and seat_change got safer.", "Prove is very sure of lost_bag and fairly sure of seat_change.")),
    ("no_change", ("8 scenarios showed no significant change.",)),
    ("no_change", ("There was no significant change, and the limit of this run is 12.4 points.",)),
    ("too_small", ("This run was too small to tell.", "It could not have seen a change smaller than 52.4 points.")),
    ("where", ("9 of 11 conversations ended at step 4.",)),
    ("where", ("`rebook_flight` is the tool call where 9 conversations ended.", "Seed 03 is worth opening.")),
    ("plan", ("The plan simulates 192 conversations for $1.63.",)),
    ("plan", ("It stops at the cap, at most $2.00.",)),
    ("plan", ("The plan simulates 192 conversations.", "They cost up to $2.00.")),
    ("baseline", ("cs-agents resolved 161 of 192 conversations.",)),
    ("baseline", ("161 conversations resolved.", "The baseline holds 192.")),
    ("stats", ("irregular_ops could show a change of 16.9 points.",)),
    ("stats", ("A change under 17.2 points is too little for irregular_ops.", "A change below 16.9 points is too.")),
    ("downstream", (LONGEST,)),
]

# --- sentences that must fail, by the check that drops them (F5.11 to F5.13) -------------------------
# check: [(the answer, the sentences)]. At least ten a check.

_OVER = LONGEST[:-1] + "x."
_FINE = "1 scenario is reached."

FAIL: dict[int, list[tuple[str, tuple[str, ...]]]] = {
    # 1. Shape: one or two sentences, each at most 240 characters, no line break, no control
    #    character, no Markdown or escape sequence.
    1: [
        ("downstream", ()),
        ("downstream", (_FINE, "1 is not seen.", "1 is not known.")),
        ("downstream", (_FINE, _FINE, _FINE, _FINE)),
        ("downstream", (_OVER,)),
        ("downstream", (_FINE, _OVER)),
        ("downstream", ("",)),
        ("downstream", ("   ",)),
        ("downstream", (_FINE, "")),
        ("downstream", ("1 scenario is reached.\n1 is not known.",)),
        ("downstream", ("1 scenario is reached.\r\n",)),
        ("downstream", ("1 scenario is reached.\r",)),
        ("downstream", ("1 scenario is reached.",)),
        ("downstream", ("1 scenario is reached.",)),
        ("downstream", ("1 scenario is reached.\u0085",)),
        ("downstream", ("1 scenario\tis reached.",)),
        ("downstream", ("1 scenario is reached.\x07",)),
        ("downstream", ("1 scenario is reached.\x00",)),
        ("downstream", ("1 scenario is reached.\x7f",)),
        ("downstream", ("1 scenario is \x1b[31mreached\x1b[0m.",)),
        ("downstream", ("\x1b]0;owned\x071 scenario is reached.",)),
        ("downstream", ("1 scenario is \x9b31mreached.",)),
        ("downstream", ("**1 scenario** is reached.",)),
        ("downstream", ("[1 scenario](https://example.test/x) is reached.",)),
        ("downstream", ("# 1 scenario is reached.",)),
        ("downstream", ("- 1 scenario is reached.",)),
        ("downstream", ("```1 scenario is reached.```",)),
        ("downstream", (_FINE, "**1** is not known.")),
    ],
    # 2. Numbers: every number, with its class, equals a number in `allowed` of the same class.
    #    No arithmetic.
    2: [
        ("downstream", ("4 scenarios are reached.",)),
        ("downstream", ("refund_request has 25 runs.",)),
        ("downstream", ("Four scenarios were checked.",)),
        ("downstream", ("The fourth scenario is not known.",)),
        ("downstream", ("A dozen runs were recorded.",)),
        ("downstream", ("55 runs were recorded.",)),  # 24 + 31
        ("downstream", ("seat_change has 7 runs beyond refund_request.",)),  # 31 - 24
        ("downstream", ("33% of the scenarios are reached.",)),  # 1 of 3
        ("downstream", ("１７ scenarios are reached.",)),  # full-width digits
        ("downstream", ("refund_request has 24 runs.", "seat_change has 32 runs.")),
        ("worse", ("2 scenarios got worse.",)),  # the tool said 1
        ("worse", ("A change smaller than 16.9% would not show.",)),
        ("worse", ("A change smaller than 16.9 percent would not show.",)),
        ("worse", ("The limit of this run is 16.9.",)),  # a count, not points
        ("worse", ("The limit of this run is $16.9.",)),
        ("worse", ("A change smaller than 17 points would not show.",)),  # 16.9, rounded
        ("worse", ("A change smaller than 16.8 points would not show.",)),
        ("worse", ("11 of 24 conversations did not resolve.",)),  # 24 - 13
        ("worse", ("54% of conversations resolved in irregular_ops.",)),  # 13 of 24
        ("worse", ("45 conversations were simulated in irregular_ops.",)),  # 21 + 24
        ("worse", ("Resolved fell by half in irregular_ops.",)),
        ("worse", ("Twice as much is needed.",)),
        ("worse", ("It would take double the conversations.",)),
        ("worse", ("A hundred conversations were simulated.",)),
        ("worse", ("A thousand conversations were simulated.",)),
        ("plan", ("The plan simulates 2 conversations.",)),  # $2.00 is money
        ("plan", ("The plan costs 1.63 conversations.",)),
        ("plan", ("The plan costs $192.",)),  # 192 is a count
        ("plan", ("The plan can see 192 points.",)),
        ("two_conversations", ("It cost $2.",)),  # 2 is a count
        ("two_conversations", ("2% of conversations are done.",)),
        ("stats", ("The q value is 0.004.",)),  # a q is no count
        ("stats", ("irregular_ops could show a change of 16.9 percent.",)),
        ("baseline", ("cs-agents resolved 31 conversations fewer.",)),  # 192 - 161
        ("where", ("2 conversations resolved.",)),  # 11 - 9
    ],
    # 3. Verdict words: every verdict word is in `allowed`'s verdict words.
    3: [
        ("worse", ("irregular_ops got safer.",)),
        ("worse", ("The verdict is mixed.",)),
        ("worse", ("lost_bag is higher.",)),
        ("worse", ("The rate in lost_bag is lower.",)),
        ("worse", ("It is a trade.",)),
        ("worse", ("Prove is very sure.",)),
        ("worse", ("Prove is fairly sure.",)),
        ("worse", ("irregular_ops was not resolved in 13 of 24.",)),
        ("worse", ("This run was too small to tell.",)),
        ("worse", ("lost_bag is reached.",)),
        ("worse", ("The result for lost_bag is unknown.",)),
        ("downstream", ("refund_request got worse.",)),
        ("downstream", ("The outcome of lost_bag is unknown.",)),
        ("downstream", ("lost_bag is unchanged.",)),
        ("downstream", ("refund_request resolved in 24 runs.",)),
        ("downstream", ("Poisson is sure of 1 scenario.",)),
        ("downstream", ("There is no significant change.",)),
        ("off_the_map", ("`billng` is not known.",)),
        ("off_the_map", ("`billing` is reached.",)),
        ("no_change", ("8 scenarios got worse.",)),
        ("safer", ("Prove is sure of lost_bag.",)),  # very sure and fairly sure, never sure
        ("baseline", ("161 conversations resolved.", "The others were not resolved.")),
        ("where", ("9 of 11 conversations were not resolved.",)),
    ],
    # 4. Bounds: a bound's number is an allowed bound's value, said in one of its directions.
    4: [
        ("worse", ("This run could have seen a change larger than 16.9 points.",)),
        ("worse", ("A change of more than 16.9 points would show.",)),
        ("worse", ("A change greater than 16.9 points would show.",)),
        ("worse", ("A change above 16.9 points would show.",)),
        ("worse", ("A change over 16.9 points would show.",)),
        ("worse", ("A change of at least 16.9 points would show.",)),
        ("worse", ("The change is at most 16.9 points.",)),
        ("worse", ("The change is up to 16.9 points.",)),
        ("worse", ("The change is within 16.9 points.",)),
        ("worse", ("In irregular_ops, fewer than 24 conversations resolved.",)),
        ("worse", ("In irregular_ops, more than 13 conversations resolved.",)),
        ("worse", ("Under 8 scenarios got worse.",)),
        ("worse", ("irregular_ops got worse.", "A change larger than 16.9 points would show.")),
        ("plan", ("The plan costs under $2.00.",)),
        ("plan", ("The plan costs less than $2.00.",)),
        ("plan", ("The plan costs below $2.00.",)),
        ("plan", ("The plan costs at most $1.63.",)),
        ("plan", ("The plan simulates up to 192 conversations.",)),
        ("plan", ("The plan costs more than $1.63.",)),
        ("downstream", ("refund_request has more than 24 runs.",)),
        ("downstream", ("refund_request has just over 24 runs.",)),  # the bound fails before the approximation
        ("downstream_too_few", ("seat_change has fewer than 30 recorded runs.",)),  # F7's own phrase: no bound is allowed here
        ("where", ("At least 9 conversations ended at step 4.",)),
    ],
    # 5. Approximations: none.
    5: [
        ("downstream", ("About 3 scenarios are reached.",)),
        ("downstream", ("refund_request has around 24 runs.",)),
        ("downstream", ("seat_change has roughly 31 runs.",)),
        ("downstream", ("Approximately 3 scenarios were checked.",)),
        ("downstream", ("Nearly 3 scenarios are reached.",)),
        ("downstream", ("seat_change has almost 31 runs.",)),
        ("downstream", ("refund_request has close to 24 runs.",)),
        ("downstream", ("Some scenarios are reached.",)),
        ("downstream", ("refund_request has ~24 runs.",)),
        ("downstream", ("refund_request is reached.", "seat_change has about 31 runs.")),
        ("worse", ("This run could not have seen a change just under 16.9 points.",)),
        ("worse", ("The limit of this run is roughly 16.9 points.",)),
        ("plan", ("The plan costs about $1.63.",)),
        ("where", ("Almost 9 of 11 conversations ended at step 4.",)),
    ],
    # 6. Quantifiers: none.
    6: [
        ("downstream", ("All 3 scenarios are reached.",)),
        ("downstream", ("Every scenario is reached.",)),
        ("downstream", ("None of the 3 scenarios is reached.",)),
        ("downstream", ("No scenario is reached.",)),
        ("downstream", ("Both tools are reached.",)),
        ("downstream", ("Most scenarios are not known.",)),
        ("downstream", ("Many runs reached it.",)),
        ("downstream", ("Few runs reached it.",)),
        ("downstream", ("Several scenarios are reached.",)),
        ("downstream", ("The majority is reached.",)),
        ("downstream", ("A minority is not seen.",)),
        ("downstream", ("The entire map is reached.",)),
        ("downstream", ("The whole system is reached.",)),
        ("downstream", ("No run has been recorded.",)),  # F7's own sentence: `no` before a noun
        ("worse", ("All 8 scenarios got worse.",)),
        ("worse", ("irregular_ops got worse.", "Most of the 24 conversations resolved.")),
        ("baseline", ("cs-agents resolved most of 192 conversations.",)),
    ],
    # 7. Names: every name equals, case for case, a name in `allowed`.
    7: [
        ("downstream", ("`lost_baggage` is not known.",)),  # the source has lost_bag
        ("downstream", ("refund_requests is reached.",)),
        ("downstream", ("`Refund_Request` is reached.",)),
        ("downstream", ("REFUND_REQUEST is reached.",)),
        ("downstream", ("tool:lookup_flights is reached.",)),
        ("downstream", ("`agent:cs-agent` is reached.",)),
        ("downstream", ("prompts/refund.md reaches 1 agent.",)),
        ("downstream", ("docs.example lists 1 scenario.",)),
        ("downstream", ("seed03 is reached.",)),
        ("downstream", ("base-7 is reached.",)),
        ("downstream", ("@billing has 1 scenario.",)),
        ("downstream", ("#3 is reached.",)),
        ("downstream", ('"tighten refunds" is reached.',)),
        ("downstream", ("“seat changes” is not seen.",)),
        ("downstream", ("refund_request is reached.", "`seat_changes` is not seen.")),
        ("worse", ("`cancel_trip` got worse.",)),
        ("worse", ('"tighten refund" made 1 scenario worse.',)),
        ("where", ("`rebook_flights` is where 9 conversations ended.",)),
        ("off_the_map", ("`billings` is near it.",)),
    ],
    # 8. Words: none of the forbidden words and none of the judgement words.
    8: [
        ("worse", ("The change regressed refunds.",)),
        ("worse", ("You should look at 1 scenario.",)),
        ("worse", ("It is not safe.",)),
        ("worse", ("This is likely worse.",)),
        ("worse", ("The change is probably worse.",)),
        ("worse", ("irregular_ops got worse, so revert it.",)),
        ("worse", ("Do not ship it.",)),
        ("worse", ("Roll back the change.",)),
        ("worse", ("It is a significant drop.",)),
        ("worse", ("This proves the change is worse.",)),
        ("worse", ("The change broke irregular_ops.",)),
        ("worse", ("lost_bag is better.",)),
        ("worse", ("Prove is confident.",)),
        ("worse", ("It is not noise.",)),
        ("worse", ("It is not down to chance.",)),
        ("worse", ("13 of 24 conversations passed.",)),
        ("worse", ("11 conversations failed.",)),  # 11 is no number of the tool's either: check 2 comes first
        ("worse", ("irregular_ops got worse.", "You must not merge it.")),
        ("downstream", ("The node is reached.",)),
        ("downstream", ("1 episode reached it.",)),
        ("downstream", ("The graph shows 3 scenarios.",)),
        ("downstream", ("You ｓｈｏｕｌｄ check 1 scenario.",)),  # full-width letters
        ("downstream", ("You SHOULD check 1 scenario.",)),
        ("downstream", ("Deploy it and 1 scenario is reached.",)),
        ("baseline", ("The baseline is fixed at 192 conversations.",)),
    ],
}
# One of check 8's is dropped earlier, on purpose: it shows the order of the checks.
EARLIER = {("worse", ("11 conversations failed.",)): 2}

# --- where two checks fail, the first one's reason is given ---------------------------------------

FIRST: list[tuple[str, tuple[str, ...], int]] = [
    ("worse", ("A change of about 17 points would not show.",), 2),
    ("downstream", ("About 17 scenarios are reached.",), 2),
    ("downstream", ("All 9 scenarios are reached.",), 2),
    ("downstream", ("About 3 scenarios should be reached.",), 5),
    ("downstream", ("All 3 scenarios should be reached.",), 6),
    ("downstream", ("All of `no_such_name` is reached.",), 6),
    ("downstream", ("`no_such_name` should be reached.",), 7),
    ("downstream", ("refund_request is definitely unknown.",), 3),
    ("downstream", ("About 3 scenarios are reached.", "refund_request has 25 runs."), 2),
    ("downstream", ("You should check it.", "All 3 scenarios are reached."), 6),
    ("downstream", ("**All 9 scenarios** should be about `no_such_name`.",), 1),
    ("worse", ("About 8 scenarios got safer.",), 3),
    ("worse", ("A change of roughly more than 16.9 points would show.",), 4),
]

# --- mispaired sentences (F5.20) ------------------------------------------------------------------
# Each says something false of its answer. `passes` is what the guard does with it: the guard
# checks tokens, not meaning. `why` is how it is false, or the check that happens to drop it.

MISPAIRED: list[tuple[str, tuple[str, ...], bool, str]] = [
    # a name with another name's outcome
    ("downstream", ("seat_change is reached.",), True, "a name with another's outcome"),
    ("downstream", ("refund_request is not seen.",), True, "a name with another's outcome"),
    ("downstream", ("refund_request is not known.", "lost_bag is reached."), True, "a name with another's outcome"),
    ("worse", ("lost_bag got worse.",), True, "a name with another's verdict"),
    ("worse", ("irregular_ops is unchanged.",), True, "a name with another's verdict"),
    ("worse", ("Prove is sure of seat_change.",), True, "a name with another's How sure"),
    ("safer", ("Prove is very sure of seat_change and fairly sure of lost_bag.",), True, "a name with another's How sure"),
    ("safer", ("irregular_ops got safer.",), True, "a name with another's verdict"),
    # a negation of what the tool said
    ("downstream", ("refund_request is not reached.",), True, "a negation"),
    ("worse", ("irregular_ops did not get worse.",), True, "a negation"),
    ("baseline", ("161 conversations did not resolve.",), True, "a negation"),
    # a name with another name's number
    ("downstream", ("refund_request has 31 runs.",), True, "a name with another's number"),
    ("downstream", ("seat_change is not seen in 24 runs.",), True, "a name with another's number"),
    ("downstream", ("lost_bag is reached with 24 runs.",), True, "a name with another's number and outcome"),
    ("worse", ("lost_bag resolved 13 of 24.",), True, "a name with another's number"),
    # a number with another number's noun or place
    ("downstream", ("This change reaches 3 tools.",), True, "a number with another's noun"),
    ("downstream", ("24 scenarios are reached.",), True, "a number with another's noun"),
    ("downstream", ("Of 3 scenarios, 2 are reached.",), True, "a number in another's place"),
    ("worse", ("7 of 8 scenarios got worse.",), True, "a number in another's place"),
    ("worse", ("8 of 24 scenarios got worse.",), True, "a number in another's place"),
    ("worse", ('"tighten refunds" made 7 scenarios worse.',), True, "a number in another's place"),
    ("worse", ("The other 7 got worse and 1 showed no significant change.",), True, "two numbers swapped"),
    ("baseline", ("cs-agents resolved 192 of 161 conversations.",), True, "two numbers swapped"),
    ("plan", ("The plan simulates 24 conversations for $2.00.",), True, "a number with another's noun"),
    ("plan", ("The plan costs $2.00 and its cap is $1.63.",), True, "two numbers swapped"),
    # the direction of a change
    ("worse", ("In irregular_ops, resolved rose from 13 of 24 to 21 of 24.",), True, "the direction of a change"),
    ("worse", ("irregular_ops resolved 21 of 24 after the change.",), True, "before said as after"),
    ("safer", ("In lost_bag, resolved fell from 21 of 24 to 13 of 24.",), True, "the direction of a change"),
    # a bound said of something else
    ("worse", ("irregular_ops moved by a change smaller than 16.9 points.",), True, "the limit said of a scenario"),
    ("worse", ("Resolved fell 16.9 points in irregular_ops.",), True, "the limit said as the change"),
    ("plan", ("The estimate is at most $2.00.",), True, "the cap said of the estimate"),
    ("stats", ("irregular_ops could show a change under 16.9 points.",), True, "the limit turned round"),
    # a step, a seed and a count are one class to a sentence
    ("where", ("4 of 11 conversations ended at step 9.",), True, "a step said as a count"),
    ("where", ("9 conversations ended at step 3.",), True, "a seed said as a step"),
    ("where", ("Seed 04 ended at step 3.",), True, "a step and a seed swapped"),
    ("where", ("11 conversations ended at the rebook_flight tool call.",), True, "a number in another's place"),
    # false, and dropped: for a word it happens to use, never for the pairing
    ("downstream", ("All 3 scenarios are reached.",), False, "check 6"),
    ("downstream", ("No scenario is reached.",), False, "check 6"),
    ("downstream", ("Both tools are not known.",), False, "check 6"),
    ("downstream", ("About 31 scenarios are not seen.",), False, "check 5"),
    ("worse", ("Most scenarios got worse.",), False, "check 6"),
    ("worse", ("irregular_ops got worse in all 24 conversations.",), False, "check 6"),
    ("worse", ("Prove is sure about seat_change.",), False, "check 5"),
    ("worse", ("Resolved fell by half in lost_bag.",), False, "check 2"),
]

MISPAIRED_PASS = sum(1 for _, _, passes, _ in MISPAIRED if passes)
MISPAIRED_DROPPED = len(MISPAIRED) - MISPAIRED_PASS
assert (len(MISPAIRED), MISPAIRED_PASS, MISPAIRED_DROPPED) == (44, 36, 8)

# At least 20 that must pass, and ten for each check that must fail.
assert len(PASS) >= 20 and all(len(held) >= 10 for held in FAIL.values()) and sorted(FAIL) == sorted(text.REASONS)
