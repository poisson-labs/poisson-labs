"""The answers for a pin, a pin's check, a production read, its list, a production case, and a
pin plan.

Every line is fixed text with counts and the lab's own names in it. No text read from a
conversation, no id from a trace and no path but the lab's own is printed.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from decimal import Decimal, InvalidOperation
from typing import Any

from ._numbers import fmt
from ._objects import Allowed, Answer, Line, Row

SAFE_NAME = re.compile(r"^[A-Za-z0-9_.-]{1,80}$")
SHOWN_AT_FIRST = 20

CONTENT = ("the recording holds this conversation's prompts, replies and tool results, the simulated customer's included, "
           "and no keys. Copied in, it is committed with your repo.")
KEPT_CONTENT = ("the recording holds a production customer's words as they were written, because you kept them, and no keys. "
                "Copied in, it is committed with your repo.")
MASKED_CONTENT = ("the recording holds a production customer's words, with {found}, and no keys. Names, addresses and anything "
                  "else written in words are not found by code: read {script} before you copy it in. Copied in, it is "
                  "committed with your repo.")
WORDS_NOT_FOUND = "Names, addresses and anything else written in words are not found by code."
NOTHING_FOUND = "nothing found to replace by code"
PLAYED_AGAIN = ("This is your production conversation played again: the customer's words are production's, the agent's "
                "replies are your change's.")
RAN_OUT = "The customer's {n} turns ran out before the conversation ended; it ended there, as a simulated customer ends one."
ENDED_AFTER = "The conversation ended after {k} of the customer's {n} turns; the other {rest} were not played."
TOOLS = "{a} tool calls were answered from production; {b} ran as in any lab run."
NOT_ASKED = "{c} tool calls production made were not asked for."
NOT_RESOLVED_BEFORE = "On {commit} it did not resolve, as in production."
RESOLVED_TOO = ("On {commit} it resolved too: the failure from production did not happen again there, so this pinned test may "
                "not catch it.")
SAME_BEFORE = "On the code before your change it resolves too, so this pinned test does not catch what changed."
RESOLVED_HERE = "the replayed conversation resolved"
NOT_THERE = "{pin} is not in {folder}."
DIFFERS = "{file} is not the lab's own copy of {pin}, so nothing was run."
READ_BY = "read by Trace's {reader} reader; nothing was sent and no model was called"
NO_FAILURES = ("Every conversation in these traces ended as resolved by the outcome you declared, so there is no "
               "failure to pin.")
LIST_HEAD = "#   started             ended   steps   tool calls   kind"
REMOVED = "{name} was removed: this machine keeps the 10 newest."
DECIDES = "by the outcome rule of the scenario you named"
TOOLS_ROW = "answered from production where the tool and its arguments match; the rest run as in any run"
CALLS_ROW = "the system's model; not the simulated customer's model, since the customer's turns are played"
SENDS = {"masked": "the customer's turns, as masked, to the system's own model, as production did",
         "kept": "the customer's turns, as you kept them, to the system's own model, as production did"}

#: The masked kinds in their order, as one and as several.
KIND_WORDS = (("email", "email address", "email addresses"), ("phone", "phone number", "phone numbers"),
              ("card", "card number", "card numbers"), ("iban", "bank account number", "bank account numbers"),
              ("ip", "IP address", "IP addresses"), ("key_shaped", "key-shaped text", "key-shaped texts"),
              ("long_number", "long number", "long numbers"))


def _allowed(*names: Any) -> Allowed:
    return Allowed(numbers=(), verdict_words=(), bounds=(), names=tuple(str(n) for n in names if isinstance(n, str) and n))


def _answer(kind: str, word: str | None, label: str | None, lines: list[str], rows: list[Row], *, next: str | None = None,
            more: str | None = None, ran: str | None = None, names: tuple[Any, ...] = ()) -> Answer:
    return Answer(kind=kind, word=word, label=label, lines=tuple(Line(text=text, tool=None) for text in lines), rows=tuple(rows),
                  next=next, open=None, more=more, ran=ran, allowed=_allowed(*names))


def _name(value: Any, otherwise: str) -> str:
    """A name in a sentence: only a plain one is printed (a name that is not plain is replaced)."""
    return value if isinstance(value, str) and SAFE_NAME.match(value) else otherwise


def _int(value: Any) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _short(commit: Any) -> str | None:
    return commit[:7] if isinstance(commit, str) and re.fullmatch(r"[0-9a-f]{7,64}", commit) else None


def _things(n: int, one: str, many: str) -> str:
    return f"{fmt('count', n)} {one if n == 1 else many}"


def masked_counts(masked: Any) -> str:
    """The masking sentence's middle: "2 email addresses and 1 card number replaced by stand-ins",
    or "nothing found to replace by code". Counts are of different values."""
    held = masked if isinstance(masked, Mapping) else {}
    found = [_things(_int(held.get(kind)), one, many) for kind, one, many in KIND_WORDS if _int(held.get(kind)) > 0]
    if not found:
        return NOTHING_FOUND
    listed = found[0] if len(found) == 1 else ", ".join(found[:-1]) + " and " + found[-1]
    return f"{listed} replaced by stand-ins"


# --- a pin ------------------------------------------------------------------------------------------


def faithfulness(production: Mapping[str, Any], resolved: Any) -> list[str]:
    """The faithfulness lines: the first always, each other exactly when its condition holds."""
    lines = [PLAYED_AGAIN]
    turns = production.get("turns") if isinstance(production.get("turns"), Mapping) else {}
    n, k = _int(turns.get("in_production")), _int(turns.get("played"))
    if turns.get("ran_out"):
        lines.append(RAN_OUT.format(n=n))
    if k < n:
        lines.append(ENDED_AFTER.format(k=k, n=n, rest=n - k))
    reproduced = production.get("reproduced")
    if isinstance(reproduced, Mapping) and _short(reproduced.get("commit")):
        line = RESOLVED_TOO if reproduced.get("outcome") == resolved else NOT_RESOLVED_BEFORE
        lines.append(line.format(commit=_short(reproduced.get("commit"))))
    calls = production.get("tool_calls") if isinstance(production.get("tool_calls"), Mapping) else {}
    a, b, c = _int(calls.get("from_production")), _int(calls.get("forwarded")), _int(calls.get("not_asked"))
    if _int(calls.get("in_production")) or a or b or c:
        lines.append(TOOLS.format(a=a, b=b) + (" " + NOT_ASKED.format(c=c) if c > 0 else ""))
    return lines


def _script_path(record: Mapping[str, Any], case: Any) -> str:
    """The case's script, in the lab's own folder: beside the pins folder the record names."""
    folder = str(record.get("folder") or "")
    home = folder.rsplit("/pins/", 1)[0] if "/pins/" in folder else folder
    return f"{home}/production/cases/{_name(case, 'the-case')}/script.txt"


def pinned(pin: Mapping[str, Any]) -> Answer:
    """A pin's answer. The content sentence comes before the copy command, always; `copy` and
    `then` are its last two rows."""
    record = pin
    doc = record.get("pin") if isinstance(record.get("pin"), Mapping) else {}
    name = _name(record.get("name"), "the pin")
    production = record.get("production") if isinstance(record.get("production"), Mapping) else None
    if production is None:
        scenario = _name(doc.get("scenario"), re.sub(r"[^A-Za-z0-9]", "", str(doc.get("config_hash") or ""))[:12])
        label = f"{name}: {scenario}, seed {_int(doc.get('seed'))}, as it resolved on your change"
        lines = [CONTENT]
    else:
        label = f"{name}: your production conversation, as it resolved on your change"
        if production.get("customer_text") == "kept":
            lines = [KEPT_CONTENT]
        else:
            lines = [MASKED_CONTENT.format(found=masked_counts(production.get("masked")),
                                           script=_script_path(record, production.get("case")))]
        lines += faithfulness(production, doc.get("expected_outcome"))
    before = doc.get("before") if isinstance(doc.get("before"), Mapping) else {}
    commit = _short(before.get("commit"))
    then = "run it on your code" + (f" and on {commit}" if commit else "")
    rows = [Row(label="copy", values=(str(record.get("copy") or ""),)),
            Row(label="then", values=(f"poisson pin verify {name}", then))]
    return _answer("pin", "pinned", label, lines, rows, names=(name,))


# --- a pin's check ----------------------------------------------------------------------------------


def _said(side: Any) -> str:
    """One side of a check: that it resolved, or the first sentence of its message."""
    if not isinstance(side, Mapping) or side.get("holds"):
        return RESOLVED_HERE
    message = str(side.get("message") or "the replayed conversation did not hold")
    first = message.split(". ", 1)[0]
    first = first if first.endswith(".") else first + "."
    return first[:1].lower() + first[1:]


def pin_check(check: Mapping[str, Any]) -> Answer:
    """A check's answer, led by its lead word."""
    name = _name(check.get("pin"), "the pin")
    lead, not_run = check.get("lead"), check.get("not_run")
    if lead is None:
        held = not_run if isinstance(not_run, Mapping) else {}
        line = NOT_THERE if held.get("reason") == "not_there" else DIFFERS
        where = str(held.get("file") or "")
        return _answer("pin_check", "not run", name, [line.format(pin=name, folder=where, file=where)], [], names=(name,))
    before = check.get("before") if isinstance(check.get("before"), Mapping) else None
    lines, rows = [], []
    if lead == "does not tell them apart":
        lines.append(SAME_BEFORE)
    if lead != "no code before":
        rows.append(Row(label="on your code", values=(_said(check.get("here")),)))
        if before is not None and _short(before.get("commit")):
            rows.append(Row(label=f"on {_short(before.get('commit'))}", values=(_said(before),)))
    return _answer("pin_check", str(lead), name, lines, rows, names=(name,))


# --- production: a read, its list, a case -----------------------------------------------------------


def production_read(read: Mapping[str, Any]) -> Answer:
    name = _name(read.get("name"), "the read")
    label = (f"{name}: {_things(_int(read.get('conversations')), 'conversation', 'conversations')} from your traces, "
             f"{fmt('count', _int(read.get('did_not_resolve')))} did not resolve")
    return _answer("production_read", "read", label, [READ_BY.format(reader=_name(read.get("reader"), "own"))], [],
                   next=f"/production {name}", names=(name,))


def _started(value: Any) -> str:
    text = str(value or "").replace("T", " ")[:16]
    return text if re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d", text) else "—"


def production_list(read: Mapping[str, Any], all: bool = False) -> Answer:  # noqa: A002 - the flag's own word, `--all`
    """The conversations that did not resolve, newest first: the first 20, or all of them."""
    name = _name(read.get("name"), "the read")
    failures = [f for f in (read.get("failures") or []) if isinstance(f, Mapping)]
    if not failures:
        return _answer("production_list", "did not resolve", f"{name}, newest first", [NO_FAILURES], [], names=(name,))
    shown = failures if all else failures[:SHOWN_AT_FIRST]
    rows = [Row(label=str(_int(f.get("n"))),
                values=(_started(f.get("started")), "yes" if f.get("ended") else "no", str(_int(f.get("steps"))),
                        str(_int(f.get("tool_calls"))), _name(f.get("kind"), "—")))
            for f in shown]
    left = len(failures) - len(shown)
    more = f"{fmt('count', left)} more: /production {name} --all" if left > 0 else None
    return _answer("production_list", "did not resolve", f"{name}, newest first", [LIST_HEAD], rows,
                   next=f"/production pick {name} {_int(failures[0].get('n'))}", more=more, names=(name,))


def production_case(case: Mapping[str, Any]) -> Answer:
    """A pick's answer: the counts and the words sentence before any path, and no customer text."""
    record = case
    doc = record.get("case") if isinstance(record.get("case"), Mapping) else {}
    name, read = _name(record.get("name"), "the case"), _name(doc.get("read"), "the read")
    label = f"{name}: conversation {_int(doc.get('conversation'))} of {read}, which did not resolve"
    kept = " as they were written, because you kept them," if doc.get("customer_text") == "kept" else ","
    lines = [f"its {_things(_int(doc.get('turns')), 'customer turn', 'customer turns')} and "
             f"{_things(_int(doc.get('tool_calls')), 'tool call', 'tool calls')} are in this machine's lab folder{kept} with "
             f"{masked_counts(doc.get('masked'))}. {WORDS_NOT_FOUND}"]
    if record.get("removed"):
        lines.append(REMOVED.format(name=_name(record.get("removed"), "the oldest case")))
    rows = [Row(label="read", values=(str(record.get("script") or ""),))]
    return _answer("production_case", "picked", label, lines, rows,
                   next=f"/plan pin --production {name} --scenario NAME --base COMMIT", names=(name, read))


# --- a plan -----------------------------------------------------------------------------------------


def _usd(value: Any) -> str | None:
    try:
        return f"${Decimal(str(value)).quantize(Decimal('0.01')):,.2f}" if value is not None else None
    except (InvalidOperation, ValueError):
        return None


def _estimate(value: Any) -> str | None:
    """A plan's estimate as every fixed line prints money: a measured price is often well
    under a cent, and is never rounded away to nothing."""
    try:
        return fmt("money", Decimal(str(value))) if value is not None else None
    except (InvalidOperation, ValueError):
        return None


def pin_plan(plan: Mapping[str, Any]) -> Answer:
    """A plan's lines, in the shape every plan answer has, with a production pin plan's own rows."""
    record = plan
    name, system = _name(record.get("name"), "the plan"), _name(record.get("system"), "your system")
    does = record.get("does") if isinstance(record.get("does"), Mapping) else {}
    production = does.get("production") if isinstance(does.get("production"), Mapping) else None
    n = record.get("episodes")
    estimate, cap = _estimate(record.get("estimate_usd")), _usd(record.get("cap_usd"))
    what = {"pin": "a pinned test from production" if production is not None else "a pinned test"}.get(
        str(record.get("kind")), f"a {_name(record.get('kind'), 'run')}")
    label = f"{what} for {system} on this machine"
    if isinstance(n, int) and not isinstance(n, bool):
        label += f", {_things(n, 'conversation', 'conversations')}"
    label += f", ~{estimate}" if estimate else ", cost not known"
    label += f", cap {cap}" if cap else ""
    lines, rows = [], []
    not_ready = record.get("not_ready")
    if isinstance(not_ready, Mapping) and not_ready.get("sentence"):
        lines.append(str(not_ready["sentence"]))
    if production is not None:
        case = _name(production.get("case"), "the case")
        base = _short(production.get("base"))
        rows += [
            Row(label="plays", values=(f"{case}'s {_things(_int(production.get('turns')), 'customer turn', 'customer turns')}, "
                                       "from your production traces",)),
            Row(label="on", values=(f"your change, and on {base} before it (exported, read only)" if base else "your change",)),
            Row(label="decides", values=(DECIDES,)),
            Row(label="tools", values=(TOOLS_ROW,)),
            Row(label="calls", values=(CALLS_ROW,)),
            Row(label="sends", values=(SENDS["kept" if production.get("customer_text") == "kept" else "masked"],)),
            Row(label="records", values=("both conversations, kept on this machine" if base
                                         else "the conversation, kept on this machine",)),
        ]
    elif record.get("kind") == "pin":
        rows.append(Row(label="records", values=("one conversation on your working tree, kept on this machine",)))
    rows.append(Row(label="where", values=("this machine",)))
    ran = record.get("ran") if isinstance(record.get("ran"), str) else None
    if ran:
        rows.append(Row(label="ran", values=(ran,)))
    approve = record.get("approve_with") if isinstance(record.get("approve_with"), Mapping) else {}
    return _answer("plan", "plan", label, lines, rows, next=approve.get("command") if record.get("ready") else None, ran=ran,
                   names=(name, system))
