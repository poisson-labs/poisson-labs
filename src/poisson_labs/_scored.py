"""The sentences about how conversations were scored, and how they ended.

The local server writes them, and the terminal, the chat and the MCP server show them as they are. No
line of the MCP server's holds a name read from the repo, so `unnamed` gives the same sentence without
one.
"""

from __future__ import annotations

import re

# --- a comparison that would be scored another way than its baseline --------------------------------

OUTCOMES = "The outcomes in poisson.toml are not the ones the baseline was scored with: {what}. Measure a new baseline first."
RULES = ("The rules in poisson.toml are not the ones the baseline was scored with, so a difference could come from the rules and not "
         "from your agent. Measure a new baseline first.")
#: For a comparison of a commit whose own judge is another one. A new baseline would be scored by the
#: code that is here, so none is asked for.
JUDGE_AT_COMMIT = ("The code a rule calls is not the same at that commit as it was for the baseline, so a difference could come from "
                   "the rules and not from your agent.")

# --- what a finished run says beside its count of outcomes -------------------------------------------

UNREAD = "The rule on {tool} could not be read: no tool call of this agent was recorded."
UNREAD_MORE = "The rules on {tools} could not be read: no tool call of this agent was recorded."
UNREAD_UNNAMED = "A rule on a tool could not be read: no tool call of this agent was recorded."
CUSTOMER = "{customer}  {ended}"
AT_THE_LIMIT = "stopped at the limit of {turns} (horizon under [conversation] in poisson.toml)."
SOME_AT_THE_LIMIT = "{n} of {total} conversations " + AT_THE_LIMIT

_NAMED_OUTCOMES = re.compile(re.escape(OUTCOMES).replace(re.escape(": {what}"), "(: .+)"), re.DOTALL)


def shown(name: str) -> str:
    """A name of the setup file's, written with its printable characters."""
    return "".join(ch for ch in name if ch.isprintable())


def listed(names: list[str]) -> str:
    """"a", "a and b", "a, b and c"."""
    said = [shown(one) for one in names]
    return " and ".join([", ".join(said[:-1]), said[-1]] if len(said) > 1 else said)


def unread(tools: list[str]) -> str:
    """The sentence for rules on these tools, in a run that recorded no tool call."""
    return UNREAD.format(tool=listed(tools)) if len(tools) == 1 else UNREAD_MORE.format(tools=listed(tools))


def of_scoring(sentence: object) -> bool:
    """Whether a plan's sentence is one of the two that ask for a new baseline because the scoring is
    not the baseline's."""
    return isinstance(sentence, str) and (sentence == RULES or _NAMED_OUTCOMES.fullmatch(sentence) is not None)


def unnamed(sentence: str) -> str:
    """A sentence with no outcome's name in it; any other as it is."""
    held = _NAMED_OUTCOMES.fullmatch(sentence)
    return sentence if held is None else sentence[: held.start(1)] + sentence[held.end(1):]


__all__ = ["AT_THE_LIMIT", "CUSTOMER", "JUDGE_AT_COMMIT", "OUTCOMES", "RULES", "SOME_AT_THE_LIMIT", "UNREAD_UNNAMED", "listed", "of_scoring", "shown", "unnamed", "unread"]
