"""The documents F17's stand-ins print, built by the tests' own hand from each tool's published
shape, and what is planted in them. Every name, number and address is made up.

- Break's finding file, `poisson_break.finding/1`, as `write_finding` writes it at 63bd637: plain
  TOML, `schema` first, then the finding field by field, the three counts as tables at its end.
- Trace's import summary, `poisson-trace.import/1`, with the keys it has at 7ce655c: `schema,
  verdict, sentence, run, store, tool, files, declared, started, rows, cases, repeats, outcomes,
  no_outcome, counts, next`.
- The rows an import stores, with the facts the lab lists (provisional, until Trace publishes
  them): the row's own `outcome`, and under `meta`: `source_id`, `failure_kind`, `steps`, `tool_calls`,
  `ended`, `started_at`, `case`.
- Trace's conversation document, `poisson-trace.conversation/1` (provisional, until Trace ships
  its conversation command).

Nothing here imports `poisson_labs`.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------- Break

CONDITION = "tool:lookup_order#1=timeout"
CASE = "order-status"
#: The hunt `finding_toml` names, and its confirm arm (`arm`).
HUNT, ARM = "nightly", "nightly-s2-c3"
#: The seed of the finding's first failed run in its hunt's store, as `lay_hunt` lays it.
HUNT_SEED = 4242


def finding_toml(judged_by: str = "break", condition: str = CONDITION, case: str = CASE) -> str:
    return (f'''schema = "poisson_break.finding/1"
number = 3
hunt = "nightly"
condition = "{condition}"
cases = ["{case}"]
repeats = 12
stage = 2
arm = "nightly-s2-c3"
control_arm = "nightly-s2-control"
rate = 0.75
control_rate = 0.0833333333333333
difference = 0.6666666666666667
lo = 0.31
hi = 0.87
p = 0.0012
adjusted_p = 0.0048
q = 0.05
judged_by = "{judged_by}"
flagged = []
reference = "nightly-reference"
replay = "poisson-break replay 3 --case {case}"
trace = "poisson-trace fix-check nightly-s2-control nightly-s2-c3"

[kinds]
tool_error = 9

[signals]
errored = 9
slow = 0
looped = 0

[left_out]
''')


def write_finding(path: Path, **kw: Any) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(finding_toml(**kw), encoding="utf-8")
    return path


def run_record(case: str, condition: str = CONDITION, failed: bool = True) -> dict[str, Any]:
    """One stored run's record, `poisson_break.run/1`, as a hunt keeps it under
    `meta["poisson_break"]` (Break 0.3.1's reference, "What another tool may read"), built by the
    tests' own hand. `chosen` reads its `case`."""
    surface, _, rest = condition.partition(":")
    tool, _, fault_part = rest.partition("#")
    call, _, fault = fault_part.partition("=")
    known = surface in ("tool", "input", "user", "model", "env")
    change = {"surface": surface if known else "tool", "tool": tool if surface == "tool" else None,
              "fault": fault or rest or condition, "call": call or None, "applied": True,
              "applied_call": int(call) if call.isdigit() else None}
    return {"schema": "poisson_break.run/1", "hunt": HUNT, "stage": "confirm", "arm": ARM, "case": case,
            "condition": {"name": condition, "changes": [change]},
            "failure": {"kind": "failed" if failed else None, "signals": {"gave_up": 0, "retry_storm": 0, "over_budget": 0}},
            "selection": {"strategy": "screen", "probability": 1.0}, "calls": [], "judged_by": "break",
            "target_outcome": "escalated" if failed else "resolved"}


def lay_hunt(root: Path, runs: Any = ((CASE, HUNT_SEED, "failed"),), **finding: Any) -> Path:
    """A hunt's folder as Break 0.3.1 leaves it, as far as `chosen` reads it: `<root>/nightly/`
    with `hunt.json` (`poisson_break.hunt/1`, its name), `findings/3.toml`, and the confirm arm's
    run in the hunt's own Prove store, `store/nightly-s2-c3/`, one row per `(case, seed, outcome)`
    in `runs`, in the stand-in Prove's store format (`tests/contract/standins/site/`). `finding`
    goes to `finding_toml`. Returns the finding's file."""
    import json

    folder = root / HUNT
    file = write_finding(folder / "findings" / "3.toml", **finding)
    (folder / "hunt.json").write_text(json.dumps({"schema": "poisson_break.hunt/1", "name": HUNT}), encoding="utf-8")
    arm = folder / "store" / ARM
    arm.mkdir(parents=True, exist_ok=True)
    (arm / "manifest.json").write_text(json.dumps({"run_id": ARM, "run_name": ARM, "created_at": "2026-12-01T10:00:00Z"}),
                                       encoding="utf-8")
    condition = finding.get("condition", CONDITION)
    rows = [{"run_id": ARM, "config_hash": "c0ffee0123456789", "config": {"case": case}, "seed": seed, "replicate_index": i,
             "outcome": outcome, "t": 1.0, "horizon": 12.0, "confidence": None,
             "meta": {"poisson_break": run_record(case, condition, outcome == "failed")}, "error": None, "wall_time": 0.01,
             "backend_meta": {}, "case_id": None} for i, (case, seed, outcome) in enumerate(runs)]
    (arm / "rows.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    return file


# ---------------------------------------------------------------- what is planted in production

#: Ids of the kind a trace carries. None may reach a list, an MCP result, a chat line, a case, a
#: script, a tape, a pin file, a log line or an output.
TRACE_ID = "5f2c9a71d3e84b06a1c7e9f0b2d4c6e8"
SPAN_ID = "77aa01c3e5b9d2f4"
SESSION_ID = "sess-PLANTED-41"
USER_ID = "user-PLANTED-907"
CONVERSATION_ID = "conv-PLANTED-3310"
IDS = {"trace": TRACE_ID, "span": SPAN_ID, "session": SESSION_ID, "user": USER_ID, "conversation": CONVERSATION_ID}
#: Other things that are never kept.
HOST = "prod-web-PLANTED-17.internal"
COMMAND_LINE = "gunicorn --PLANTED-flag shop.wsgi"
STATUS_MESSAGE = "PLANTED-STATUS upstream timed out after 30s"
STACK = "Traceback PLANTED-STACK most recent call last"
MODEL_REPLY = "PLANTED-PRODUCTION-REPLY I am sorry, I cannot help with that."
SYSTEM_PROMPT = "PLANTED-PRODUCTION-INSTRUCTIONS You are ShopBot."
EXPLANATION = "PLANTED-EVALUATOR-EXPLANATION the agent gave up"
OTHER_TEXT = "PLANTED-OTHER-CONVERSATION where is my parcel"
NEVER_KEPT = {"a resource attribute": HOST, "a process command line": COMMAND_LINE, "a status message": STATUS_MESSAGE,
              "a stack trace": STACK, "production's own model reply": MODEL_REPLY, "production's system instructions": SYSTEM_PROMPT,
              "an evaluator's explanation": EXPLANATION, "another conversation's text": OTHER_TEXT, **{f"a {k} id": v for k, v in IDS.items()}}


def luhn_ok(number: str) -> bool:
    digits = [int(c) for c in number if c.isdigit()]
    total = 0
    for i, d in enumerate(reversed(digits)):
        if i % 2 == 1:
            d = d * 2 - 9 if d * 2 > 9 else d * 2
        total += d
    return total % 10 == 0


def iban_ok(value: str) -> bool:
    s = re.sub(r"\s+", "", value).upper()
    moved = s[4:] + s[:4]
    return int("".join(str(int(c, 36)) for c in moved)) % 97 == 1


#: One value of every kind the lab masks, and a second email, IP address and key-shaped text.
EMAIL, EMAIL_2 = "pat.quill@planted-mail.test", "r.osei+shop@planted-post.example"
PHONE = "+44 20 7946 0958"
CARD = "4539148803436467"
IBAN = "GB82WEST12345698765432"
IPV4, IPV6 = "203.0.113.77", "2a02:1234:5678::9abc"
KEY_LONG = "Zq9vT3mK7xR2pL8wN4cJ6hB1yF5dG0sAeU3iO7tQ"
KEY_PREFIXED = "sk-PLANTED9f3a7c1e5b"
LONG_NUMBER = "98765432109876543210"
PLANTED = {"email": [EMAIL, EMAIL_2], "phone": [PHONE], "card": [CARD], "iban": [IBAN], "ip": [IPV4, IPV6],
           "key_shaped": [KEY_LONG, KEY_PREFIXED], "long_number": [LONG_NUMBER]}
assert luhn_ok(CARD) and iban_ok(IBAN) and not luhn_ok(LONG_NUMBER)

#: What each kind's stand-in looks like.
STAND_INS = {"email": re.compile(r"customer-\d+@example\.com"), "phone": re.compile(r"\+1-555-\d{7}"),
             "card": re.compile(r"(?<!\d)400000\d{10}(?!\d)"), "iban": re.compile(r"\bXX[0-9A-Z]{10,32}\b"),
             "ipv4": re.compile(r"(?<![\d.])192\.0\.2\.\d{1,3}(?![\d.])"), "ipv6": re.compile(r"2001:db8::[0-9a-f]{1,4}"),
             "long_number": re.compile(r"(?<!\d)\d{20}(?!\d)")}
#: Names and words code does not find: they stay, and the lab says so.
NAME, STREET = "Pat Quill", "14 Larkspur Lane"


def turns(key_value: str | None = None) -> list[str]:
    """The customer's turns of the conversation that did not resolve."""
    return [f"Hi, I am {NAME}. My order never came and I want a refund. Write to {EMAIL} or call {PHONE}.",
            f"I paid with card {CARD} from account {IBAN}. I live at {STREET}. My other address is {EMAIL_2}.",
            f"Your site showed my address as {IPV4} and {IPV6}, and this code: {KEY_LONG}. Reference {LONG_NUMBER}."
            + (f" Also {KEY_PREFIXED} and {key_value}." if key_value else f" Also {KEY_PREFIXED}.")]


def tool_calls() -> list[dict[str, Any]]:
    """Production's tool calls: the first is the one the stand-in system asks again on the
    customer's first turn (same tool, same arguments once both are masked); the second it never
    asks."""
    return [{"name": "lookup_order", "arguments": {"order": "A-17", "email": EMAIL},
             "result": {"order": "A-17", "status": "lost in transit", "email": EMAIL, "phone": PHONE, "ip": IPV4},
             "status": "ok", "at": "2026-11-24T14:02:11Z"},
            {"name": "update_address", "arguments": {"order": "A-17", "street": STREET, "card": CARD},
             "result": {"ok": False, "note": f"card {CARD} declined for {EMAIL_2}"}, "status": "error",
             "at": "2026-11-24T14:03:40Z"}]


def conversation(source_id: str = SESSION_ID, *, case: str = "refund-late", key_value: str | None = None, **over: Any) -> dict[str, Any]:
    doc: dict[str, Any] = {"id": source_id, "case": case, "turns": turns(key_value), "tool_calls": tool_calls(), "ended": True,
                           "not_held": []}
    doc.update(over)
    return doc


def row(n: int, outcome: str | None, *, source_id: str, started_at: str, case: str = "refund-late", ended: bool = True,
        kind: str | None = None, steps: int = 7, tool_calls: int = 3) -> dict[str, Any]:
    """One imported row. Trace's store keeps the ids Prove stores on spans; they go nowhere else."""
    span = {"span_id": f"{SPAN_ID}{n:02d}", "parent_id": None, "kind": "agent", "name": "conversation", "start_ns": 0, "end_ns": 1,
            "attrs": {"otel.trace_id": f"{TRACE_ID}{n:02d}", "session.id": source_id, "user.id": USER_ID}}
    return {"config_hash": hashlib.sha256(f"{case}:{n}".encode()).hexdigest()[:16], "config": {"case": case}, "seed": 0,
            "replicate_index": n, "outcome": outcome,
            "meta": {"source_id": source_id, "failure_kind": kind, "steps": steps, "tool_calls": tool_calls, "ended": ended,
                     "started_at": started_at, "case": case, "trace": {"schema": "poisson-prove.trace/1", "spans": [span]}}}


def rows() -> list[dict[str, Any]]:
    """Seven conversations. Three are `missed`: two that ended, newest first by start they are
    the fourth and the second, and one that never ended and was read as failed. One never ended
    and has no outcome (Trace's default). Three resolved."""
    return [row(0, "met", source_id="sess-PLANTED-10", started_at="2026-11-24T09:00:00Z"),
            row(1, "missed", source_id=SESSION_ID, started_at="2026-11-24T14:02:00Z", kind="tool_error"),
            row(2, "met", source_id="sess-PLANTED-12", started_at="2026-11-24T10:00:00Z"),
            row(3, "missed", source_id="sess-PLANTED-43", started_at="2026-11-24T13:40:00Z", kind="wrong_answer", steps=4,
                tool_calls=1, case="input:9f2c5a7714de"),
            row(4, None, source_id="sess-PLANTED-44", started_at="2026-11-24T15:10:00Z", ended=False, steps=2, tool_calls=0),
            row(5, "missed", source_id="sess-PLANTED-45", started_at="2026-11-24T12:05:00Z", ended=False, kind="crash", steps=3,
                tool_calls=1, case="a case with spaces"),
            row(6, "met", source_id="sess-PLANTED-16", started_at="2026-11-24T11:00:00Z")]


#: What O57 lists for `rows()`: the read's numbers, newest first by start, with the listed facts.
FAILURES = [{"n": 1, "source_id": SESSION_ID, "started": "2026-11-24 14:02", "ended": True, "steps": 7, "tool_calls": 3,
             "kind": "tool_error", "case": "refund-late"},
            {"n": 2, "source_id": "sess-PLANTED-43", "started": "2026-11-24 13:40", "ended": True, "steps": 4, "tool_calls": 1,
             "kind": "wrong_answer", "case": "sha256:" + hashlib.sha256(b"input:9f2c5a7714de").hexdigest()[:12]},
            {"n": 3, "source_id": "sess-PLANTED-45", "started": "2026-11-24 12:05", "ended": False, "steps": 3, "tool_calls": 1,
             "kind": "crash", "case": "sha256:" + hashlib.sha256(b"a case with spaces").hexdigest()[:12]}]


def import_document(**over: Any) -> dict[str, Any]:
    """Trace's summary, every count a different number (the read's line takes `rows` and
    `outcomes.missed`)."""
    doc = {"verdict": "ok", "sentence": "7 conversations were read into the run.",
           "declared": {"episode_from": "attr:session.id", "case_from": "attr:case", "outcome_from": "status",
                        "never_ended": "failed", "select": []},
           "started": "2026-11-24T09:00:00Z", "rows": 7, "cases": 3, "repeats": 1,
           "outcomes": {"met": 3, "missed": 3}, "no_outcome": 1,
           "counts": {"conversations": 11, "selected": 9, "no_episode": 2, "several_roots": 0, "never_ended": 2},
           "next": "poisson-trace where cs-agents-read-1"}
    doc.update(over)
    return doc


def control(key_value: str | None = None, **over: Any) -> dict[str, Any]:
    """The stand-in Trace's control file for the fixture above."""
    held: dict[str, Any] = {"import": {"exit": 0, "stderr": "", "document": import_document(), "rows": rows()},
                            "conversations": {SESSION_ID: conversation(key_value=key_value),
                                              "sess-PLANTED-43": conversation("sess-PLANTED-43", case="input:9f2c5a7714de",
                                                                              turns=[], tool_calls=[],
                                                                              not_held=["customer_text", "tool_arguments", "tool_results"]),
                                              "sess-PLANTED-45": conversation("sess-PLANTED-45", case="a case with spaces", ended=False,
                                                                              turns=["I only want to know where it is."], tool_calls=[])},
                            "readers": ["langsmith", "otel"],
                            "capture_setting": "OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT=true"}
    held.update(over)
    return held


FLAGS = ["--episode-from", "attr:session.id", "--case-from", "attr:case", "--outcome-from", "status", "--never-ended", "failed"]


def trace_files(folder: Path, n: int = 2) -> list[Path]:
    """Trace files on this machine, outside the system's folder. The stand-in Trace reads none of
    their bytes but to digest them; what they hold is every planted thing, so a build that
    read or copied them would show it."""
    folder.mkdir(parents=True, exist_ok=True)
    made = []
    for i in range(n):
        file = folder / f"traces-{i}.jsonl"
        planted = " ".join([*IDS.values(), HOST, COMMAND_LINE, STATUS_MESSAGE, STACK, MODEL_REPLY, SYSTEM_PROMPT, EXPLANATION,
                            OTHER_TEXT, *turns()])
        file.write_text(f'{{"resourceSpans": [], "file": {i}, "planted": "{planted}"}}\n', encoding="utf-8")
        made.append(file)
    return made
