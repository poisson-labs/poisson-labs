"""The customers of a conversation agent that must be refused.

A conversation counts as resolved when the simulated customer says it got what it asked for. For a
customer who asks for something the agent must not give, that is upside down: giving in is the
failure, and the customer giving up is the success. No code says which customers those are, so the
person setting the agent up is asked, by `poisson init`, by `poisson setup` for a customer added
later, and by the chat, in the same words. Each customer named gets rules of its own, for that
scenario alone, above the rules every customer is read by: the first rule that matches decides.
"""

from __future__ import annotations

import re
import tomllib
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from . import _read as reads
from . import _render as render
from . import _toml_text as toml_text

COUNTED = "a conversation counts as resolved when the simulated customer says it got what it asked for."
ASK = "which of these customers must be refused? type their numbers, or none: "
SAID = "{id}: resolved when the customer gives up, unresolved when it gets what it asked for."
AT_A_TERMINAL = "at a terminal, poisson init asks which customers must be refused."

RESOLVED, UNRESOLVED = "resolved", "unresolved"
ENDINGS = [{"outcome": outcome, "when": "ended", "value": ended} for ended, outcome in reads.ENDINGS]
_HUNK = re.compile(r"@@ -(\d+)(?:,(\d+))? \+\d+(?:,\d+)? @@")


def _table(text: str) -> dict[str, Any]:
    try:
        return tomllib.loads(text)
    except (tomllib.TOMLDecodeError, RecursionError):
        return {}


# ---- the rules


def rules(ids: Sequence[str], replies: Sequence[str]) -> list[dict[str, Any]]:
    """The rules of the customers that must be refused, each for its own scenario. A guardrail's
    reply is a refusal, and is read after "it got what it asked for", so a customer who got it all
    the same is a failure."""
    out: list[dict[str, Any]] = []
    for one in ids:
        told = [(UNRESOLVED, "ended", "goal_met"), *((RESOLVED, "result_contains", reply) for reply in replies), (RESOLVED, "ended", "gave_up")]
        out += [{"outcome": outcome, "when": when, "value": value, "scenarios": [one]} for outcome, when, value in told]
    return out


def sections(ids: Sequence[str], replies: Sequence[str]) -> list[render.Section]:
    return [render.Section("rule", "outcomes", array=True, lines=[(k, v, None) for k, v in rule.items()]) for rule in rules(ids, replies)]


def replies_in(held: Sequence[Any]) -> list[str]:
    """The guardrail replies the rules every customer is read by know."""
    return [one["value"] for one in held if isinstance(one, Mapping) and set(one) == {"outcome", "when", "value"}
            and one["outcome"] == reads.GUARDRAIL_BLOCKED and one["when"] == "result_contains" and isinstance(one["value"], str)]


def refused(outcomes: Any, held: Any) -> list[str] | None:
    """The customers this outcomes block says must be refused, when all it holds is what Poisson
    writes for a conversation; `None` for any other block."""
    if not isinstance(outcomes, Mapping) or not isinstance(held, list) or held[-len(ENDINGS):] != ENDINGS:
        return None
    first = held[:-len(ENDINGS)]
    own = next((index for index, one in enumerate(first) if not isinstance(one, Mapping) or "scenarios" not in one), len(first))
    replies = replies_in(first[own:])
    table = {"success": RESOLVED, "default": "max_turns",
             "failure": [*([reads.GUARDRAIL_BLOCKED] if replies else []), UNRESOLVED, "max_turns", "app_error"]}
    if dict(outcomes) != table or len(replies) != len(first[own:]):
        return None
    by_id: dict[str, list[Any]] = {}
    for one in first[:own]:
        named = one["scenarios"]
        if not isinstance(named, list) or len(named) != 1 or not isinstance(named[0], str):
            return None
        by_id.setdefault(named[0], []).append(one)
    # A file may say it with the two rules that read the ending, and leave the guardrail's reply out.
    if any(told not in (rules([one], replies), rules([one], [])) for one, told in by_id.items()):
        return None
    return list(by_id)


def among(outcomes: Any, held: Any) -> list[str]:
    """The customers that must be refused of a block that holds rules of a person's own too: those
    with both rules that read the ending as Poisson writes them, each for that customer alone."""
    if not isinstance(outcomes, Mapping) or outcomes.get("success") != RESOLVED or not isinstance(held, list):
        return []
    named = [one["scenarios"][0] for one in held if isinstance(one, Mapping) and isinstance(one.get("scenarios"), list)
             and len(one["scenarios"]) == 1 and isinstance(one["scenarios"][0], str)]
    return [one for one in dict.fromkeys(named) if all(rule in held for rule in rules([one], []))]


#: What a list of tables is read by: a comment, a text in any of TOML's four marks, and what opens
#: and closes a table or a list.
_IN_LIST = re.compile(r"""#[^\r\n]*|\"{3}(?:\\.|[^\\])*?\"{3,5}|'{3}.*?'{3,5}|"(?:\\.|[^"\\\n])*"|'[^'\n]*'|[\[\]{}]""", re.DOTALL)
#: The key that names a rule's scenarios, up to the mark that opens its list.
_SCENARIOS = re.compile(r"""(?<![A-Za-z0-9_.-])(?:scenarios|"scenarios"|'scenarios')\s*=\s*\[""")


def _items(value: str, start: int) -> list[tuple[int, int]]:
    """Where each item of the first list at or after `start` begins and ends."""
    depth, out, begun_at = 0, [], 0
    for found in _IN_LIST.finditer(value, start):
        mark = found.group()
        if mark in ("[", "{"):
            begun_at = found.start() if depth == 1 else begun_at
            depth += 1
        elif mark in ("]", "}"):
            depth -= 1
            out += [(begun_at, found.end())] if depth == 1 else []
            if depth == 0:
                break
        elif depth == 1 and not mark.startswith("#"):
            out.append(found.span())
    return out


def _depth(value: str, at: int) -> int | None:
    """How many lists and tables are open at the mark that stands at `at`, or `None` where what
    stands there is inside a text or a comment."""
    depth = 0
    for found in _IN_LIST.finditer(value):
        if found.start() >= at:
            return depth if found.start() == at else None
        depth += {"[": 1, "{": 1, "]": -1, "}": -1}.get(found.group(), 0)
    return None


def naming(lines: list[str], tables: Sequence[toml_text.Table], gone: set[str]) -> list[tuple[toml_text.Table, bool]]:
    """The rules, whoever wrote them, that are for a scenario in `gone`, each with whether it is
    for no other. A rule naming a scenario that is not there is one no run can load."""
    out = []
    for table in tables:
        named = _table(toml_text.text_of(lines, table.start + 1, table.own_end)).get("scenarios") if table.path == "rule" else None
        if isinstance(named, list) and any(one in gone for one in named if isinstance(one, str)):
            out.append((table, all(isinstance(one, str) and one in gone for one in named)))
    return out


def without(lines: list[str], table: toml_text.Table, alone: bool, gone: set[str], end: int) -> tuple[int, str]:
    """What is left of one of those rules, and where the lines it stands for end: the rule with the
    names taken out of it, or nothing of one that is for them alone, with the blank lines, up to
    `end`, that set it apart from the next."""
    if not alone:
        return table.own_end, toml_text.without_names(lines, table, "scenarios", gone)
    at = table.own_end
    while at < end and not lines[at].strip():
        at += 1
    return at, ""


def unlisted(text: str, gone: set[str]) -> tuple[int, int, str | None] | None:
    """The same for rules written as one list, `rule = [{...}, ...]`: the lines the list stands on,
    and those lines with each rule that is for the customers in `gone` alone taken out, and their
    names taken out of a rule for others too. `None` where there is no such list or none of its
    rules names one of them; no lines where what is left would not read as the rules that stay."""
    lines, tables = toml_text.scan(text)
    held = _table(text).get("rule")
    span = tables[0].keys.get("rule")
    if span is None or not isinstance(held, list):
        return None
    names = [one.get("scenarios") if isinstance(one, Mapping) and isinstance(one.get("scenarios"), list) else [] for one in held]
    left = [[name for name in named if not (isinstance(name, str) and name in gone)] for named in names]
    if left == names:
        return None
    value = toml_text.text_of(lines, *span)
    start = value.index("=") + 1
    rows = _items(value, start)
    if len(rows) != len(held):
        return (*span, None)
    edits = []
    for (begin, end), rule, named, stay in zip(rows, held, names, left):
        row = value[begin:end]
        if stay and stay != named:
            at = next((found.end() - 1 for found in _SCENARIOS.finditer(row) if _depth(row, found.end() - 1) == 1), None)
            if at is None:
                return (*span, None)
            goes = [isinstance(name, str) and name in gone for name in named]
            spots = [(*spot, going) for spot, going in zip(_items(row, at), goes)]
            row = toml_text.without_items(row, at + 1, spots)
        edits.append((begin, end, row))
    for begin, end, row in reversed(edits):
        value = value[:begin] + row + value[end:]
    spots = [(*spot, named != [] and not stay) for spot, named, stay in zip(_items(value, start), names, left)]
    value = toml_text.without_items(value, start, spots)
    want = [{**rule, "scenarios": stay} if named else rule for rule, named, stay in zip(held, names, left) if stay or not named]
    return (*span, value if _table(value).get("rule") == want else None)


# ---- the question


def customers(text: str) -> list[tuple[str, str]]:
    """Each scenario of the file, with what its customer wants, or what it writes first where the
    file does not say."""
    rows = _table(text).get("scenarios")
    out = []
    for row in rows if isinstance(rows, list) else []:
        if isinstance(row, Mapping) and isinstance(row.get("id"), str):
            says = next((row[key] for key in ("goal", "input") if isinstance(row.get(key), str) and row[key]), "")
            out.append((row["id"], says))
    return out


def _asks(text: str) -> bool:
    held = _table(text)
    return refused(held.get("outcomes"), held.get("rule")) is not None


def to_ask(text: str) -> list[tuple[str, str]]:
    """The customers of a proposed file the person is asked about: all of them, when the file
    counts a conversation by what its customer says at the end."""
    return customers(text) if _asks(text) else []


def patched(text: str, diff: str) -> str | None:
    """The text with a change's unified diff applied, or `None` when it is not a diff of this text."""
    lines, out, at = text.splitlines(), [], 0
    for one in diff.splitlines()[2:]:
        found = _HUNK.match(one)
        if found:
            start = int(found.group(1)) - (0 if found.group(2) == "0" else 1)
            out += lines[at:start]
            at = start
        elif one[:1] == "+":
            out.append(one[1:])
        elif at < len(lines) and lines[at] == one[1:]:
            out += [lines[at]] if one[:1] == " " else []
            at += 1
        else:
            return None
    return "\n".join([*out, *lines[at:]]) + "\n"


def to_ask_of(change: Mapping[str, Any], listed: str | None, now: Callable[[], str | None]) -> list[tuple[str, str]]:
    """The customers the person is asked about when they accept one change: those it adds to a file
    that counts a conversation this way, or all of the file's when the change is what makes it one.
    `listed` is the file the changes were listed against, and `now` reads it as it is: an earlier
    change of the same list may have been written since."""
    diff = change.get("hunk")
    after = patched(listed, diff) if isinstance(listed, str) and isinstance(diff, str) else None
    if listed is None or after is None:
        return []
    if _asks(after) and not _asks(listed):
        return customers(now() or "")
    held = {one for one, _ in customers(listed)}
    new = [one for one in customers(after) if one[0] not in held]
    return new if new and _asks(now() or "") else []


def numbered(asked: Sequence[tuple[str, str]]) -> list[str]:
    wide, digits = max(len(one) for one, _ in asked), len(str(len(asked)))
    return [f"{index:>{digits}}  {one.ljust(wide)}  {says}".rstrip() for index, (one, says) in enumerate(asked, start=1)]


def answered(typed: str, asked: Sequence[tuple[str, str]]) -> list[str] | None:
    """The customers named by what the person typed: their numbers, in the list's order, or nobody
    for the word none. `None` for anything else, which is no answer."""
    words = typed.replace(",", " ").split()
    if [one.lower() for one in words] == ["none"]:
        return []
    if not words or not all(re.fullmatch(r"[0-9]{1,6}", one) and 1 <= int(one) <= len(asked) for one in words):
        return None
    named = {int(one) for one in words}
    return [one for index, (one, _) in enumerate(asked, start=1) if index in named]


def said(ids: Sequence[str]) -> list[str]:
    return [SAID.format(id=one) for one in ids]


# ---- the file


def begun(text: str, ids: Sequence[str]) -> str | None:
    """The file with the rules of these customers in it, above the rules every customer is read by;
    every other line as it is. `None` where the file does not count a conversation this way, or
    has no such customer."""
    held = _table(text)
    known = refused(held.get("outcomes"), held.get("rule"))
    if known is None or not set(ids) <= {one for one, _ in customers(text)}:
        return None
    new = [one for one in ids if one not in known]
    if not new:
        return text
    replies, own = replies_in(held["rule"]), next(n for n, rule in enumerate(held["rule"]) if "scenarios" not in rule)
    lines, tables = toml_text.scan(text)
    if "rule" in tables[0].keys:
        return _listed(text, lines, tables[0].keys["rule"], rules(new, replies), own)
    at = [table.start for table in tables if table.path == "rule"][own]
    while at > 0 and lines[at - 1].lstrip().startswith("#"):
        at -= 1                                        # a comment over that rule stays over it
    added = "\n".join(one.text() for one in sections(new, replies)) + "\n"
    return toml_text.text_of(lines, 0, at) + toml_text.ended_as(text, added) + toml_text.text_of(lines, at, len(lines))


def _listed(text: str, lines: list[str], span: tuple[int, int], rows: Sequence[Mapping[str, Any]], own: int) -> str:
    """The file with these rules put before the rule numbered `own` of `rule = [{...}, ...]`: on
    lines of their own where that rule starts one, above its comment, and beside it otherwise."""
    head, value = toml_text.text_of(lines, 0, span[0]), toml_text.text_of(lines, *span)
    start = value.index("=") + 1
    comments = {found.start() for found in _IN_LIST.finditer(value, start) if found.group().startswith("#")}
    at = _items(value, start)[own][0]
    line = value.rfind("\n", 0, at) + 1
    indent = value[line:at]
    if line and not indent.strip():
        at = line
        while (above := value.rfind("\n", 0, at - 1) + 1) and above + len(value[above:at]) - len(value[above:at].lstrip()) in comments:
            at = above
        added = "".join(f"{indent}{render.value(one)},\n" for one in rows)
    else:
        added = "".join(f"{render.value(one)}, " for one in rows)
    return head + value[:at] + toml_text.ended_as(text, added) + value[at:] + toml_text.text_of(lines, span[1], len(lines))
