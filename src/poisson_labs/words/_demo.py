"""The demo recording's words: a demo recording plan's lines, the sentence of each reason a plan
is held back for, the sentence of each gate, and the one line that says what size of change a
demo was let through at.

A gate's sentence says that the gate passed or did not pass and names what it read. It never
says a result: the verdict, the counts and the limit are Prove's, kept in Prove's own documents.
Every figure printed here is Prove's or the person's, as it was written.

Only pure functions and strings: nothing here reads a file, the clock or the network.
"""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal, InvalidOperation
from typing import Any

from . import _measure as measures
from ._clean import clean
from ._numbers import fmt
from ._objects import Answer, Line, Row
from ._read import count, get, newer_version, reads
from ._refs import Names, allowed, items, string, things

PLAN = "poisson.api.plan/1"
SWEEP = "poisson-prove.sweep/1"
KIND = "demo_recording"

# --- the reasons a plan is not ready for, and a job fails for: fixed text ---------------------------

REASONS: Mapping[str, str] = {
    "not_a_clean_checkout": "The fork's folder is not a clean git checkout. A demo is recorded from committed files only: "
                            "commit or remove what git status shows, then make the plan again.",
    "old_commit_unknown": "The fork's checkout does not hold that commit, so there is no source to record.",
    "patch_refused": "The planted change was not taken. It has to apply to the source commit and change exactly one file, "
                     "which is neither the setup file nor a file a scenario declares.",
    "not_every_scenario": "A recording names every scenario of the setup file. Only a pilot may leave one out.",
    "design_recorded": "This design was already recorded. A design is recorded once, however its result came out.",
    "salt_differs": "The baseline did not run on the salt its plan drew, so the two sides would not share their seeds. "
                    "Nothing more was recorded.",
    "no_design": "Prove's dry run gave no paired design figure, so the design cannot be stated before the recording.",
    "plan_changed": "The plan's design is not the one that was approved, so nothing was recorded.",
    "prove_version": "A demo is recorded on a final release of Prove at 0.5.0 or later. The poisson-prove on this machine is not one.",
    "plan_made_later": "This job was started before its plan was made, or its ledger is not empty, so nothing was recorded.",
    "manifest_differs": "demo.json did not read back the same as the documents this job left, so it was not kept.",
}
NEXT: Mapping[str, str] = {}


def no_agent_step(instrument: Any, packages: Any, spent_usd: Any, *, what: str = "recording",
                  missing: Any = None, install: Any = None, command: Any = None) -> str:
    """The sentence of a recording stopped because its first conversation captured no step of
    the agent: what to check, by the names the setup file's `[capture]` table gives, and what
    was spent before the stop. The names and the amount are data, written as they are. Every
    other paid job is stopped the same way and says the same, as a `run` (`what`).

    When an instrumentor the setup names is not installed (`missing`), the sentence says so and
    gives the command that installs it, in place of what to check: `command` when the caller
    has it in the form of the installer that made this environment, and `pip install` with the
    requirements (`install`) otherwise."""
    watched = [clean(str(one)) for one in instrument or [] if isinstance(one, str) and one]
    named = [clean(str(one)) for one in packages or [] if isinstance(one, str) and one]
    absent = [clean(str(one)) for one in missing or [] if isinstance(one, str) and one]
    wanted = [clean(str(one)) for one in install or [] if isinstance(one, str) and one]
    amount = clean(str(spent_usd)) if spent_usd is not None else "0"
    opening = f"The first conversation captured no step of the agent, so the {what} was stopped before another was paid for. "
    if absent:
        whole = clean(str(command)) if isinstance(command, str) and command else "pip install " + " ".join(f'"{one}"' for one in wanted)
        command = f" Install it with: {whole}." if wanted else ""
        return (f"{opening}Capture for {', '.join(absent)} ([capture] instrument in poisson.toml) is not installed "
                f"where the agent runs.{command} Spent so far: ${amount}.")
    check = "Check that [capture] in poisson.toml names what the agent is built on"
    if watched:
        check = f"Check that Prove's capture is on for {', '.join(watched)} ([capture] instrument in poisson.toml)"
    installed = f" and that {', '.join(named)} is installed where the agent runs" if named else \
        " and that the capture's package for it is installed where the agent runs"
    return f"{opening}{check}{installed}. Spent so far: ${amount}."

# --- the gates' sentences, fixed text -------------------------------------------------------------

GATE_1_PASSED = "Gate 1 passed: the plan, the checkout, Prove's version and the price table were checked again before anything was spent."
GATE_1_FAILED = "Gate 1 did not pass, so nothing was spent."
GATE_2_PASSED = "Gate 2 passed: on the recorded baseline, the changed file reaches a scenario and leaves another not seen."
GATE_2_NONE_NOT_SEEN = "Gate 2 did not pass: on the recorded baseline, no scenario reads not seen for the changed file."
GATE_2_NONE_REACHED = "Gate 2 did not pass: on the recorded baseline, no scenario reads reached or not known for the changed file."
GATE_2_NOT_ASKED = "Gate 2 did not pass: the change library could not be asked what the changed file reaches."
GATE_2_PILOT = " A pilot is not stopped by it."
GATE_3_PASSED = "Gate 3 passed. Prove's two comparisons are kept as printed."
GATE_3_FAILED = "Gate 3 did not pass. Prove's two comparisons are kept as printed."
GATE_4_PASSED = "Gate 4 passed: every replay asked for each recorded reply once and for nothing else."
GATE_4_FAILED = "Gate 4 did not pass: a replay asked for a reply that is not recorded, or left a recorded reply unasked."

# --- what a demo was let through at ---------------------------------------------------------------

LET_THROUGH = ("Prove's default asks a design to catch a change of 20 points; this demo's {replicates} conversations a scenario "
               "a side were let through at {points} points.")

# --- the plan's lines -----------------------------------------------------------------------------

PLAN_LINE = "a demo recording of {system} on {where}, {base} + {change} conversations, {estimate}, cap {cap}"
PILOT_LINE = "a pilot demo recording of {system} on {where}, {base} + {change} conversations, {estimate}, cap {cap}"
PLAN_LINE_NO_COUNT = "a demo recording of {system} on {where}, {estimate}, cap {cap}"
PILOT_LINE_NO_COUNT = "a pilot demo recording of {system} on {where}, {estimate}, cap {cap}"
PLAN_NOT_READY = "This demo recording is not ready to run."
NOT_PRICED = "not priced"
WHERE: Mapping[str, str] = {"this_machine": "this machine", "own_cloud": "your own cloud"}
SOURCE = "{repo} at {short}"
CHANGE = '"{label}", in {file}'
SIDES = "base, then change on base's seeds (salt {salt})"
DESIGN = "{scenarios} × {replicates} a side; Prove's gate set to {max_mde} (its default is {default})"
#: Prove's own default for the gate, as Prove prints a design figure.
PROVE_DEFAULT = "0.200"
CAN_SEE = "about {mde}, Prove's paired design figure"
OUTCOME_LEFT_OUT = "{scenario} is the scenario expected to move, and it is not in this pilot"
SPENT = "{spent} in earlier demo recordings of this system"
RECORDS = "every conversation of both sides, kept in this job's folder"
THEN = "four replays at $0, Prove's diff, and demo.json if every gate passes"
THEN_PILOT = "nothing is shipped from a pilot"
CALLS = "the agent's model, the simulated customer's model"


def money(value: Any) -> str | None:
    """A money string of the contract as a fixed line prints it. `None` where there is none."""
    if not isinstance(value, str) or not value:
        return None
    try:
        return fmt("money", Decimal(value))
    except (InvalidOperation, ValueError):
        return None


def short(sha: Any) -> str | None:
    held = string(sha)
    return None if held is None else clean(held)[:7]


def _rollouts(sweep: Any) -> int | None:
    return count(get(get(sweep, "plan"), "rollouts")) if reads(sweep, SWEEP) else None


def points(fraction: Any) -> str | None:
    """A fraction of Prove's as points, as it was written: `0.6` is `60`, `0.534` is `53.4`."""
    try:
        held = Decimal(str(fraction)) * 100
    except (InvalidOperation, ValueError):
        return None
    if not held.is_finite():
        return None
    return format(held.normalize(), "f") if held != 0 else "0"


def let_through(threshold: Any, replicates: Any) -> str | None:
    """The line beside a demo's verdict: Prove's default, and the size this
    demo's design was let through at. Both figures are Prove's: `threshold` is its comparison's
    own, read where its `threshold_source` is `recorded`. `None` when either is not a figure."""
    said = points(threshold)
    held = count(replicates)
    if said is None or held is None:
        return None
    return LET_THROUGH.format(replicates=fmt("count", held), points=said)


def plan(plan: Any, *, names: bool = True) -> Answer:  # noqa: A002 - the one name every plan's lines are asked by
    """A demo recording plan's lines: the plan line, then one row for each thing the plan
    says. A plan that is not ready says its reason's sentence, and no figure."""
    if not reads(plan, PLAN) or get(plan, "kind") != KIND:
        return newer_version()
    write = Names(names)
    block = get(plan, KIND)
    system = string(get(plan, "system"))
    where = WHERE.get(get(plan, "where"), WHERE["this_machine"])
    ran = get(plan, "ran")
    said_ran = " · ".join(clean(one) for one in items(ran) if isinstance(one, str)) or None if not isinstance(ran, str) else clean(ran)
    held_names: list[Any] = [system]

    not_ready = get(plan, "not_ready")
    if get(plan, "ready") is not True or isinstance(not_ready, Mapping):
        lines = [Line(text=PLAN_NOT_READY, tool=None, about="not_ready")]
        sentence = string(get(not_ready, "sentence"))
        if sentence is not None:
            lines.append(Line(text=clean(sentence), tool=None, about="reason"))
        named = [one for one in items(get(not_ready, "names")) if isinstance(one, str)]
        rows = [Row(label="named", values=tuple(clean(one) for one in named))] if named and names else []
        # A plan that is not measured names the smoke that measures it, with no scenario's name.
        next_ = measures.smoke_next(not_ready) or string(get(not_ready, "next"))
        return Answer(kind="plan", word="plan", label=None, lines=tuple(lines), rows=tuple(rows), next=next_ if names else None,
                      open=None, more=None, ran=said_ran, allowed=allowed(lines, names=[*held_names, *named]), refs=write.refs)

    pilot = get(block, "pilot") is True
    sides = get(plan, "sides")
    base, change = _rollouts(get(sides, "base")), _rollouts(get(sides, "change"))
    estimate = money(get(plan, "estimate_usd"))
    cap = money(get(plan, "cap_usd"))
    figures = {"system": write.system(system) if system else "", "where": where,
               "estimate": NOT_PRICED if estimate is None else f"~{estimate}", "cap": cap or ""}
    if base is not None and change is not None:
        first = (PILOT_LINE if pilot else PLAN_LINE).format(base=fmt("count", base), change=fmt("count", change), **figures)
    else:
        first = (PILOT_LINE_NO_COUNT if pilot else PLAN_LINE_NO_COUNT).format(**figures)
    lines = [Line(text=first, tool=None, about="plan")]

    rows: list[Row] = []
    repo, commit = string(get(block, "source_repo")), short(get(block, "commit"))
    if repo is not None and commit is not None:
        rows.append(Row(label="source", values=(SOURCE.format(repo=clean(repo), short=commit),)))
    label, file = string(get(block, "label")), string(get(block, "file"))
    if label is not None and file is not None:
        rows.append(Row(label="change", values=(CHANGE.format(label=clean(label), file=clean(file)),)))
    salt = string(get(block, "salt"))
    if salt is not None:
        rows.append(Row(label="sides", values=(SIDES.format(salt=clean(salt)),)))
    design = get(block, "design")
    scenarios = [one for one in items(get(block, "scenarios")) if isinstance(one, str)]
    replicates, max_mde = count(get(block, "replicates")), string(get(block, "max_mde"))
    if replicates is not None and max_mde is not None:
        rows.append(Row(label="design", values=(DESIGN.format(scenarios=things(len(scenarios), "scenario", "scenarios"),
                                                              replicates=fmt("count", replicates), max_mde=clean(max_mde),
                                                              default=PROVE_DEFAULT),)))
    # A pilot may leave out the scenario its change is expected to move: it says so.
    expected = string(get(get(design, "outcome"), "scenario"))
    if pilot and expected is not None and expected not in scenarios:
        rows.append(Row(label="outcome", values=(OUTCOME_LEFT_OUT.format(scenario=write.scenario(expected)),)))
        held_names.append(expected)
    # The one figure of what the design can see is the plan's own: Prove's paired figure, as the
    # plan wrote it down. No figure of a side's dry run is printed beside it.
    mde = string(get(get(design, "sized_to_catch"), "mde"))
    if mde is not None:
        rows.append(Row(label="can see", values=(CAN_SEE.format(mde=clean(mde)),)))
    spent = money(get(block, "spent_before_usd"))
    if spent is not None:
        rows.append(Row(label="spent", values=(SPENT.format(spent=spent),)))
    measured = measures.row(plan)
    if measured is not None:
        rows.append(Row(label="measured", values=(measured,)))
    rows.append(Row(label="records", values=(RECORDS,)))
    rows.append(Row(label="then", values=(THEN_PILOT if pilot else THEN,)))
    rows.append(Row(label="calls", values=(CALLS,)))
    return Answer(kind="plan", word="plan", label=None, lines=tuple(lines), rows=tuple(rows), next=None, open=None, more=None,
                  ran=said_ran, allowed=allowed(lines, names=held_names), refs=write.refs)


#: The smoke replay plays one base conversation of the plan's smoke scenario. When that
#: conversation was left out of the recording, the lowest replicate with a base tape is played.
SMOKE_MOVED = ("The smoke conversation, replicate 0 of {scenario}, was left out of the recording. "
               "The smoke replay plays replicate {replicate}, the lowest with a base tape.")
#: The job's last line when the smoke scenario has no base tape at all.
NO_SMOKE_TAPE = ("No conversation of the smoke scenario {scenario} was recorded on the base side, so there is none to play again. "
                 "Both sides are sealed. No demo.json was written.")

