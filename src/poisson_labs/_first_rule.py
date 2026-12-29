"""The first rule of an agent that answers in its own words.

A setup file needs a rule for what a good answer is, and such an agent has no fixed reply to make one
from. The person setting it up is asked for a word or phrase that every good answer holds, by
`poisson init` and by the chat in the same words, and this module writes the outcomes block from what
they said: an answer that holds it, in any capitals, is the success and any other the failure, or,
with nothing said, any answer is the success and an empty one the failure.

That second start tells very little, so it is known again in a setup file for as long as it is the
only rule (`any_answer`), and the results made under it say so.
"""

from __future__ import annotations

import json
import re
import tomllib
from collections.abc import Mapping, Sequence
from typing import Any

HEARD = "your agent answers in its own words, so its code does not say which answers are good."
ASK = "a word or phrase that every good answer holds, or Enter to start with any answer at all:"
UNDER = ("this start tells an answer from no answer. it does not tell a good answer from a bad one. when you know what a good one holds, "
         "add it to poisson.toml:")
#: What the rule to copy holds in the place of the person's phrase.
EXAMPLE = "a word or phrase that every good answer holds"
IN_ITS_PLACE = "# in the place of [outcomes] and each [[rule]] it has now"
ANY_CAPITALS = "(?i): in any capitals"
ONLY_A_VALUE = ", in a value and not in the name of a key"
#: An answer with nothing in it, as the text rules read one: a string, or a dict as JSON, in which
#: every string is a key or is empty. JSON writes a space of some kinds as a code. Each piece of the
#: JSON can be read one way only: a string with a colon after it is a key, and one with none is not.
#: With two ways, each piece doubles the time.
EMPTY = r"^\s*$"
EMPTY_DICT = r'^([^"]|"([^"\\]|\\.)*":|"(\s|\\[nrtf]|\\u00(0b|1[c-f]))*"(?!:))*$'
#: A phrase in the text of a dict's value: the JSON is read from its start, string by string, to a
#: string that holds the phrase and is no key. A letter JSON writes as two is read as one.
IN_A_VALUE = r'^([^"]|"([^"\\]|\\.)*")*?"([^"\\]|\\.)*?{phrase}([^"\\]|\\.)*"(?!:)'
#: The same for a phrase that a value can hold without being text: a number, or a yes or no.
IN_ANY_VALUE = r'^([^"]|"([^"\\]|\\.)*")*?("([^"\\]|\\.)*?{phrase}([^"\\]|\\.)*"(?!:)|{phrase})'
_NO_TEXT = re.compile(r"-?[0-9][0-9.]*|true|false", re.IGNORECASE)
#: What a pattern reads as something other than itself.
_SPECIAL = re.compile(r"[\\.^$*+?{\[(|)]")


def _table(text: str) -> dict[str, Any]:
    try:
        return tomllib.loads(text)
    except (tomllib.TOMLDecodeError, RecursionError):
        return {}


def needed(proposal: Any) -> bool:
    """Whether the person has to say what a good answer is: the entry is one function, and the read
    found no fixed reply it gives."""
    if not isinstance(proposal, Mapping):
        return False
    entry = _table(str(proposal.get("text") or "")).get("entry")
    block = next((one for one in proposal.get("blocks") or [] if isinstance(one, Mapping) and one.get("block") == "outcomes"), {})
    gone = {one.get("what") for one in block.get("not_found") or [] if isinstance(one, Mapping)}
    replies = [one for one in block.get("findings") or [] if isinstance(one, Mapping) and one.get("what") == "outcome"]
    return isinstance(entry, dict) and entry.get("kind") == "call" and "target" in entry and "success" in gone and not replies


def _rule(outcome: str, when: str, value: str) -> list[str]:
    return ["[[rule]]", f"outcome = {outcome}", f'when = "{when}"', f"value = {value}"]


def _in_any_capitals(said: str, in_a_dict: bool) -> str:
    """The rule's value for a phrase, as it stands in the file: a pattern that finds the phrase in any
    capitals and nothing else. Only what a pattern would read otherwise is written another way. A dict
    is searched as its JSON, where a quote has another form, and only in its values: the name of a
    key is the same in every answer."""
    held = json.dumps(said, ensure_ascii=False)[1:-1] if in_a_dict else said
    value = _SPECIAL.sub(r"\\\g<0>", held)
    if in_a_dict:
        value = (IN_ANY_VALUE if _NO_TEXT.fullmatch(said) else IN_A_VALUE).replace("{phrase}", value)
    value = "(?i)" + value
    # In single quotes a backslash is one backslash, so the pattern stands in the file as it is.
    return f"'{value}'" if "'" not in value and value.isprintable() else json.dumps(value, ensure_ascii=False)


def block(lines: Sequence[str], phrase: str, *, in_a_dict: bool = False) -> list[str]:
    """The outcomes block `lines` with the first rule in it: `phrase` as the person typed it, or
    nothing for any answer at all. A rule the block has, for an exception, stays above it."""
    said = phrase.strip()
    if said:
        table = ['success = "resolved"', 'failure = ["unresolved"]', 'default = "unresolved"']
        rule = _rule('"resolved"', "result_regex", f"{_in_any_capitals(said, in_a_dict)}   # {ANY_CAPITALS}{ONLY_A_VALUE if in_a_dict else ''}")
    else:
        table = ['success = "answered"', 'failure = ["no_answer"]', 'default = "answered"']
        rule = _rule('"no_answer"   # an answer with no text in it', "result_regex", f"'{EMPTY_DICT if in_a_dict else EMPTY}'")
    at = next(index for index, line in enumerate(lines) if line.strip().startswith("[outcomes]"))
    rules = next((index for index, line in enumerate(lines) if line.strip().startswith("[[rule]]")), None)
    kept = "\n".join(lines[rules:]).strip("\n").splitlines() if rules is not None else []
    return [*lines[:at + 1], *table, "", *([*kept, ""] if kept else []), *rule, ""]


def _place(text: str) -> tuple[list[str], int, int]:
    """The file's lines, and where its outcomes block begins and ends in them."""
    lines = text.splitlines()
    start = next(index for index, line in enumerate(lines) if line.startswith("[outcomes]"))
    end = next((index for index, line in enumerate(lines) if index > start and line.startswith("[") and not line.startswith("[[rule]]")), len(lines))
    return lines, start, end


def begun(text: str, phrase: str) -> str:
    """The proposed file's text with the first rule in its outcomes block."""
    lines, start, end = _place(text)
    return "\n".join([*lines[:start], *block(lines[start:end], phrase, in_a_dict=returns_a_dict(text)), *lines[end:]]) + "\n"


def returns_a_dict(text: str) -> bool:
    entry = _table(text).get("entry")
    return isinstance(entry, dict) and entry.get("result_kind") == "dict"


def to_copy(text: str) -> list[str]:
    """The outcomes block of the proposed file with a rule for a good answer in it, for the person
    to finish: the loader takes it as it is printed."""
    lines, start, end = _place(text)
    rows = block(["[outcomes]", *lines[start + 1:end]], EXAMPLE, in_a_dict=returns_a_dict(text))
    return [IN_ITS_PLACE, *rows[:-1]]


def any_answer(table: Any) -> bool:
    """Whether this setup file's only rule for an answer is the one that tells an answer from none."""
    outcomes, rules = (table.get("outcomes"), table.get("rule")) if isinstance(table, Mapping) else (None, None)
    if not isinstance(outcomes, Mapping) or not isinstance(rules, list) or not all(isinstance(one, Mapping) for one in rules):
        return False
    told = [one for one in rules if one.get("when") != "exception"]
    return (len(told) == 1 and told[0].get("when") == "result_regex" and told[0].get("value") in (EMPTY, EMPTY_DICT)
            and outcomes.get("default") is not None and outcomes.get("default") == outcomes.get("success") != told[0].get("outcome"))
