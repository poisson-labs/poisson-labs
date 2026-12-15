"""The systems on this machine (from the systems list) and the evidence (from a comparison's
rows or a run's rows, and a row's content for one conversation's text). Every count is a count
of the records given. No text of a conversation is ever in a line."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from . import _text as text
from ._objects import Answer, Line
from ._read import count, get, newer_version, reads
from ._refs import CONTENT, LIST, Names, allowed, change_number, change_route, change_words, items, mappings, scenario_route, string, success_of, things
from ._verdict import COMPARISON, unreadable


def systems(doc: Any, *, names: bool = True) -> Answer:
    """One line for how many systems are on this machine, then for each, in the list's order:
    its state, its parts changed since the baseline and how far its setup file is behind, each
    only when the list says so. A `behind` that is not known gives no line, and never a 0."""
    if not reads(doc, LIST):
        return newer_version()
    write = Names(names)
    held = [one for one in mappings(get(doc, "items")) if string(get(one, "name"))]
    if not held:
        return Answer(kind="systems", word="systems", label=None, lines=(Line(text=text.NO_SYSTEMS, tool=None, about="systems"),), rows=(),
                      next=text.REGISTER, open=None, more=None, ran=None, allowed=allowed(()))  # fmt: skip
    lines = [Line(text=text.SYSTEMS.format(systems=things(len(held), "system", "systems")), tool=None, about="systems")]
    said_words: list[Any] = []
    file_named = False
    for one in held:
        name = get(one, "name")
        state = get(one, "state")
        if state == "measured":
            word = get(get(one, "latest"), "verdict")
            if word in text.PROVE_VERDICTS:
                said_words.append(word)
                lines.append(Line(text=text.SYSTEM_STATE["verdict"].format(system=write.system(name), verdict=word), tool=None, about="system"))
            else:
                lines.append(Line(text=text.SYSTEM_STATE["no_verdict"].format(system=write.system(name)), tool=None, about="system"))
        elif state in ("set_up", "baseline"):
            lines.append(Line(text=text.SYSTEM_STATE[state].format(system=write.system(name)), tool=None, about="system"))
        parts = [part for part in items(get(one, "changed_parts")) if part is not None]
        if parts:
            lines.append(Line(text=text.SYSTEM_PARTS.format(system=write.system(name), parts=things(len(parts), "part", "parts")), tool=None, about="parts_changed"))
        behind = count(get(one, "setup_behind"))
        if behind:
            file_named = True
            lines.append(Line(text=text.SYSTEM_BEHIND.format(changes=things(behind, "change", "changes"), system=write.system(name)), tool=None, about="setup_behind"))
    held_names = [get(one, "name") for one in held] + (["poisson.toml"] if file_named else [])
    return Answer(kind="systems", word="systems", label=None, lines=tuple(lines), rows=(), next=None, open=None, more=None, ran=None,
                  allowed=allowed(lines, names=held_names, words=said_words), refs=write.refs)  # fmt: skip


def _ending(half: Any) -> str:
    """The step one side of a conversation ended at, said only where the row holds its number:
    a step's name is data, and is in no line."""
    at = count(get(half, "ended_at"))
    return "" if at is None else text.SEED_AT.format(step=at)


def evidence(rows: Any, *, scenario: str, outcome: str = "not resolved", step: int | None = None, seed: int | None = None,
             total: int | None = None, comparison: Any = None, content: Any = None, names: bool = True) -> Answer:
    """The conversations behind an answer, counted. `rows` is a comparison's rows with
    `comparison` (the side read is the change's), or a run's rows. With `step`, the rows given
    are those that ended there, and `total` is the scenario's conversations before that
    narrowing. With `seed`, one conversation on both sides. `content` is the content answers
    asked, one per side: the line says where the text is, and never holds it.

    A conversation resolved when it ended in the success outcome, and in any other did not.
    The caller gives that outcome's name as `success` beside the rows, as it must for a run alone;
    on a change it is otherwise the one Prove's document declares, and `resolved` where none does."""
    if not reads(rows, LIST):
        return newer_version()
    on_change = comparison is not None
    if on_change and (not reads(comparison, COMPARISON) or get(comparison, "not_read") is not None):
        return unreadable(comparison)
    asked = [one for one in items(content) if one is not None] if content is not None else None
    if asked is not None and any(not reads(one, CONTENT) for one in asked):
        return newer_version()
    write = Names(names)
    success = string(get(rows, "success")) or success_of(get(comparison, "prove")) or text.RESOLVED

    def _resolved(half: Any) -> bool:
        return get(half, "outcome") == success

    where = change_words(comparison) if on_change else text.THIS_RUN
    held_names: list[Any] = [scenario]
    number = change_number(get(comparison, "name")) if on_change else None
    if number is not None:
        held_names.append(f"#{number}")
    # One item per conversation of the scenario that the side read holds.
    mine = []
    for one in mappings(get(rows, "items")):
        if get(one, "scenario") != scenario:
            continue
        after = get(one, "after") if on_change else one
        if isinstance(after, Mapping):
            mine.append((one, after))
    lines: list[Line] = []
    next_: str | None = None
    if seed is not None:
        found = next(((one, after) for one, after in mine if get(one, "seed") == seed), None)
        if found is not None:
            one, after = found
            said = text.SEED.format(seed=seed, scenario=write.scenario(scenario), did=text.DID[_resolved(after)], where=where) + _ending(after)
            before = get(one, "before") if on_change else None
            if isinstance(before, Mapping):
                said += text.SEED_BASELINE.format(did=text.DID[_resolved(before)]) + _ending(before)
            lines.append(Line(text=said + ".", tool=None, about="seed"))
            if on_change and not isinstance(before, Mapping):
                lines.append(Line(text=text.PAIR_NONE, tool=None, about="pair"))
        if asked is not None:
            texts = [get(item, "content") for one in asked for item in mappings(get(one, "items"))]
            if any(string(get(held, "text")) for held in texts):
                lines.append(Line(text=text.CONTENT.format(seed=seed), tool=None, about="content"))
                if any(get(held, "truncated") is True for held in texts):
                    lines.append(Line(text=text.CUT.format(max=f"{text.CONTENT_CAP:,}"), tool=None, about="cut"))
            else:
                next_ = next((string(get(one, "setting")) for one in asked if string(get(one, "setting"))), None)
                lines.append(Line(text=text.NOT_CAPTURED, tool=None, about="not_captured", next=next_))
    else:
        want = outcome == text.RESOLVED
        matched = [(one, after) for one, after in mine if _resolved(after) is want]
        did = text.DID[want]
        n = count(total) if count(total) is not None else len(mine)
        if not matched:
            lines.append(Line(text=text.EVIDENCE_NONE.format(scenario=write.scenario(scenario), did=did, where=where), tool=None, about="count"))
        else:
            said = text.EVIDENCE.format(k=len(matched), conversations=things(n, "conversation", "conversations"),  # type: ignore[arg-type]
                                        scenario=write.scenario(scenario), did=did, where=where)
            said += "." if count(step) is None else text.EVIDENCE_AT.format(step=step)
            lines.append(Line(text=said, tool=None, about="count"))
            if on_change:
                r = sum(1 for one, _ in matched if _resolved(get(one, "before")))
                lines.append(Line(text=text.EVIDENCE_PAIRS.format(r=r, k=len(matched)), tool=None, about="pairs"))
            lines.append(Line(text=text.LISTED, tool=None, about="listed"))
    if names:
        open_ = scenario_route(scenario) if isinstance(scenario, str) and scenario else None
    else:
        open_ = change_route(comparison, names) if on_change else text.OPEN_CHANGES
    return Answer(kind="evidence", word="evidence", label=None, lines=tuple(lines), rows=(), next=next_, open=open_, more=None, ran=None,
                  allowed=allowed(lines, names=held_names), refs=write.refs)  # fmt: skip
