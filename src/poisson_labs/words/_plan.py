"""The plan's fixed sentences, held here so that the MCP server's tools, the chat and
`poisson approve` say them in the same characters.

Only strings: nothing here reads a file, the clock or the network.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from ._found import NAMED, few
from ._numbers import fmt
from ._read import get
from ._refs import Names, items, things

PLANNED = "A plan was made. Nothing has run and nothing has been spent."
NOT_READY = "A plan was made and it is not ready."
NO_PLAN = "No plan was made."
SAME_AS_BASELINE = ", on the same scenarios and seeds as the baseline."
NOT_PRICED = "Not priced: Prove gave no estimate for this run. Capped at {cap}."
ESTIMATED = "Estimated at {estimate}, capped at {cap}."
#: A measured plan says when its conversations were measured.
MEASURED = "Estimated at {estimate} from conversations measured on {date}, capped at {cap}."
MEASURED_NO_CAP = "Estimated at {estimate} from conversations measured on {date}. No cap is set: setup asks you for one."
#: The row a measured plan's block gains, and the next step of a plan that is not measured.
MEASURED_ROW = "costliest of {n} conversations, on {date}; prices of {as_of}"
SMOKE_NEXT = "/plan smoke"
#: A plan whose estimate is above its cap. `{cost}` carries its own `$`.
OVER_CAP = "The estimate {cost} is above the cap ${cap}. Nothing was started."
#: A plan with no cap: the cap clause gives way to one sentence, and no figure stands in for the cap.
NO_CAP = "No cap is set: setup asks you for one."
NOT_PRICED_NO_CAP = "Not priced: Prove gave no estimate for this run. " + NO_CAP
ESTIMATED_NO_CAP = "Estimated at {estimate}. " + NO_CAP
RECORDED = "It replays recorded replies: no key is used and no model is called."
CAN_CATCH = "It could catch a change of about {points} points."
NOT_KNOWN = "The smallest change it could catch is not known before it runs."
BEHIND = "poisson.toml is {n} changes behind this repo. The run goes ahead on the file as it is."
#: The same where the count is one: the noun and its verb follow the count.
ONE_BEHIND = "poisson.toml is 1 change behind this repo. The run goes ahead on the file as it is."
APPROVAL = "A person starts it: run the command in `approve_with`, or press Start on its page. This tool cannot."

WAITING = "This plan has not been started. A person starts it with the command in approve_with."
NOT_SAME = "These two runs did not use the same conversations."
REGISTERED = "This folder is now registered with Poisson on this machine. Nothing was accepted and nothing has run."

#: What a plan's question says where nothing typed can answer it.
SCRIPT_MODE = "a run starts only on a y typed at a terminal."

# --- what recorded runs did not show --------------------------------------------------------------
#
# A plan's `not_seen` is `{scenarios, conversations, first_day, last_day}`: the scenarios recorded
# runs did not show reaching the change, how many conversations those runs were, and the UTC days
# of the first and the last. Each line below that says "not seen" gives that count and those days.
# A plan kept without `not_seen` has neither, and its line says "in recorded runs".

#: What a comparison is of, where no part is named.
THIS_CHANGE = "this change"
#: How a person asks for the smaller comparison: in the chat and in a terminal, and in the MCP tool.
IN_CHAT = "/plan compare --reached"
IN_TOOL = "plan again with all: false"

WAS_NOT_SEEN = "{scenarios} {was} not seen to reach {what}, in {conversations} recorded {days}."
IN_THIS_PLAN = "{It} {is} in this plan."
TO_LEAVE_OUT = "To leave {it} out: {way}"
ARE_LEFT_OUT = "{scenarios} {is} left out, {asked}."
ARE_LEFT_OUT_KEPT = "{scenarios} {is} left out."
THEY_WERE_NOT_SEEN = "{It} {was} not seen to reach {what}, in {conversations} recorded {days}."
THEY_WERE_NOT_SEEN_KEPT = "{It} {was} not seen to reach {what} in recorded runs."
OLDER_CODE = "Those runs may be of older code."
REACH_NOT_KNOWN = "Whether the change reaches {them} is not known."

# --- what the baseline never ran -------------------------------------------------------------------
#
# A comparison that names no scenario is of those its baseline ran. One the baseline never ran has
# nothing to be compared with: the plan and the answer each say which it is and why, and the plan
# says how to have it compared too.

#: The `outcome` of such a scenario in a plan's `leaves_out`, and the key that lists them in a comparison.
NOT_IN_BASELINE = "not_in_baseline"
NEVER_RAN = "{names}. The baseline never ran {it}, so {it_is} not compared."
NEVER_RAN_COUNTED = "{scenarios} {is} left out: the baseline never ran {it}, so {it_is} not compared."
WAS_NOT_COMPARED = "{names} {was} not compared: the baseline never ran {it}."
TO_COMPARE_IT = ("To compare {it} too: commit poisson.toml, set your change aside, run /plan baseline, bring your change back, then run "
                 "/plan compare.")
TO_COMPARE_IT_IN_TOOL = ("To compare {it} too, the person commits poisson.toml, sets the change aside, takes a baseline, brings the "
                         "change back, and the comparison is planned again.")
#: The smaller comparison that has nothing to run, and an experiment on a part with nothing to simulate.
REACHES_NONE = "No scenario was seen to reach {what}, in {conversations} recorded {days}, so the smaller comparison has nothing to run."
NO_SCENARIO_REACHES = "No scenario was seen to reach {what}, in {conversations} recorded {days}, so there is nothing to simulate."


def _by_count(n: int) -> dict[str, str]:
    """The words that follow a count of scenarios."""
    return {"scenarios": things(n, "scenario", "scenarios"), **(
        {"is": "is", "was": "was", "it": "it", "It": "It", "it_is": "it is"} if n == 1 else
        {"is": "are", "was": "were", "it": "them", "It": "They", "it_is": "they are"})}


def days(seen: Mapping[str, Any]) -> str:
    """The day of the runs, or the first and the last."""
    first, last = seen["first_day"], seen["last_day"]
    return str(last) if first == last else f"{first} to {last}"


def _runs(seen: Mapping[str, Any]) -> dict[str, str]:
    """How many conversations, and when."""
    return {"conversations": things(seen["conversations"], "conversation", "conversations"), "days": days(seen)}


def figures(plan: Any) -> Mapping[str, Any] | None:
    """A plan's `not_seen`. `None` where no scenario was not seen, where the reach was not worked
    out, and in a plan kept without it."""
    held = get(plan, "not_seen")
    return held if isinstance(held, Mapping) and items(held.get("scenarios")) else None


def in_plan(seen: Mapping[str, Any], covers: int, way: str) -> str:
    """The full comparison's line, with the way to ask for the smaller one. Where every scenario
    is one of those not seen the smaller one has nothing to run, so it is not offered."""
    n = len(seen["scenarios"])
    held = _by_count(n)
    said = [WAS_NOT_SEEN.format(what=THIS_CHANGE, **held, **_runs(seen)), IN_THIS_PLAN.format(**held)]
    if n < covers:
        said.append(TO_LEAVE_OUT.format(way=way, **held))
    return " ".join(said)


def left_out(n: int, seen: Mapping[str, Any] | None, *, what: str = THIS_CHANGE, asked: str = "as asked") -> str:
    """The line of a run that left out `n` scenarios because recorded runs did not show them
    reaching `what`. `seen` is `None` for a plan kept with no figures."""
    held = _by_count(n)
    if seen is None:
        said = [ARE_LEFT_OUT_KEPT.format(**held), THEY_WERE_NOT_SEEN_KEPT.format(what=what, **held)]
    else:
        said = [ARE_LEFT_OUT.format(asked=asked, **held), THEY_WERE_NOT_SEEN.format(what=what, **held, **_runs(seen))]
    return " ".join([*said, OLDER_CODE])


def _named(left: list[Any], seen: Mapping[str, Any] | None) -> str:
    """The line where a person named the scenarios: how many are left out, of how many of those
    the reach is not known, and what recorded runs did not show."""
    held = _by_count(len(left))
    said = [ARE_LEFT_OUT.format(asked="as asked", **held)]
    unknown = sum(1 for one in left if get(one, "outcome") == "unknown")
    if unknown:
        said.append(REACH_NOT_KNOWN.format(them="it" if len(left) == 1 else f"{fmt('count', unknown)} of them"))
    if seen is not None and any(get(one, "outcome") == "not_seen" for one in left):
        said += [WAS_NOT_SEEN.format(what=THIS_CHANGE, **_by_count(len(seen["scenarios"])), **_runs(seen)), OLDER_CODE]
    return " ".join(said)


def never_ran(plan: Any) -> list[str]:
    """The scenarios a plan leaves out because its baseline never ran them, by name."""
    return [str(get(one, "scenario")) for one in items(get(plan, "leaves_out")) if get(one, "outcome") == NOT_IN_BASELINE]


def for_reach(plan: Mapping[str, Any]) -> list[Any]:
    """What a plan leaves out for its reach or because it was asked to: all but `never_ran`."""
    return [one for one in items(plan.get("leaves_out")) if get(one, "outcome") != NOT_IN_BASELINE]


def never_ran_line(names: Sequence[str], write: Names) -> str:
    """The plan's line on the scenarios its baseline never ran, each by its name, or how many where
    the line holds no name."""
    held = _by_count(len(names))
    return NEVER_RAN.format(names=few([write.scenario(one) for one in names]), **held) if write.names else NEVER_RAN_COUNTED.format(**held)


def to_compare_it(n: int, *, tool: bool = False) -> str:
    """How a person has `n` scenarios that the baseline never ran compared too."""
    return (TO_COMPARE_IT_IN_TOOL if tool else TO_COMPARE_IT).format(**_by_count(n))


def was_not_compared(names: Sequence[str], write: Names) -> str:
    """The answer's line on them. A name past the third is counted: neither written nor referred to."""
    return WAS_NOT_COMPARED.format(names=few([write.scenario(one) if n < NAMED else "" for n, one in enumerate(names)]), **_by_count(len(names)))


def reach_line(plan: Mapping[str, Any], way: str, *, part: str | None = None) -> str | None:
    """A plan's one line on what it leaves out, or on what recorded runs did not show and it
    covers all the same. `way` is how a person asks for the smaller comparison where the line is
    read, and `part` an experiment's part, as it is written there. `None` where there is nothing
    to say."""
    left, seen = for_reach(plan), figures(plan)
    all_not_seen = all(get(one, "outcome") == "not_seen" for one in left)
    if plan.get("kind") == "experiment":
        # A plan that leaves out one whose reach is not known does not say why it left them out.
        return left_out(len(left), seen, what=part) if left and part is not None and all_not_seen else None
    if plan.get("kind") != "compare":
        return None
    if left and items(plan.get("scenarios")):
        return _named(left, seen)
    if left:
        return left_out(len(left), seen) if all_not_seen else ARE_LEFT_OUT_KEPT.format(**_by_count(len(left)))
    if seen is None or items(plan.get("scenarios")):
        return None
    return in_plan(seen, len(items(plan.get("covers"))), way)


def reaches_none(seen: Mapping[str, Any]) -> str:
    return REACHES_NONE.format(what=THIS_CHANGE, **_runs(seen))


def no_scenario_reaches(seen: Mapping[str, Any], part: str) -> str:
    return NO_SCENARIO_REACHES.format(what=part, **_runs(seen))
