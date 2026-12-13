"""PT.45 to PT.50: picking one conversation into a production case, masked by code, through the
server's loader.

Every pick asks Trace's conversation command, which Trace has not got yet: on a right build
these are red until it ships (README, "What waits").
"""

from __future__ import annotations

import collections
import importlib
import json
import re
from pathlib import Path
from typing import Any

import pytest

import f17_cases as cases
import f17_documents as docs
import f17_support as f17
import f17_text as text
from f17_cases import CASE, READ, T4

pytestmark = [pytest.mark.server, pytest.mark.waits(T4)]

COUNTS = {"email": 2, "phone": 1, "card": 1, "iban": 1, "ip": 2, "key_shaped": 3, "long_number": 1}


def planted(world: Any) -> list[tuple[str, str]]:
    return [(kind, value) for kind, values in docs.PLANTED.items() for value in values] + [("key_shaped", world.key)]


def script(world: Any, case: str = CASE) -> str:
    folder = cases.case_folder(world, case)
    return (folder / "script.json").read_text(encoding="utf-8") + "\n" + (folder / "script.txt").read_text(encoding="utf-8")


# ---------------------------------------------------------------- PT.45

def test_pt_45_the_files_are_checked_then_trace_is_asked_once_for_that_conversation(world: Any, tmp_path: Path) -> None:
    """PT.45: O58 checks every file's SHA-256 against the read's first, then runs Trace's
    conversation command once, for that conversation's source id, with the read's flags and `--json`."""
    name, paths = cases.read(world, tmp_path)
    before = len(world.trace_calls("conversation"))
    reply = world.pick(name, cases.number_of(world, name, docs.SESSION_ID))
    assert reply.status == 201, f"waits on {T4}: {reply.raw!r}"
    asked = [c for c in world.trace_calls("conversation")[before:] if "--readers" not in c["argv"]]
    assert len(asked) == 1, f"Trace's conversation command ran {len(asked)} times"
    argv = asked[0]["argv"]
    assert argv[:1 + len(paths)] == ["langsmith", *[str(p) for p in paths]], argv
    assert f17.value_of(argv, "--conversation") == [docs.SESSION_ID] and "--json" in argv and "--with-text" in argv
    flags = [a for i, a in enumerate(argv[1 + len(paths):]) if a not in ("--json", "--with-text", "--conversation")
             and argv[1 + len(paths):][i - 1] != "--conversation"]
    assert flags == docs.FLAGS, f"the read's flags were not given unchanged: {flags}"


@pytest.mark.parametrize("change", ["a byte", "a line more", "gone"])
def test_pt_45_a_changed_file_answers_trace_changed_and_runs_nothing(world: Any, tmp_path: Path, change: str) -> None:
    """PT.45: a changed file answers `trace_changed` and runs nothing."""
    name, paths = cases.read(world, tmp_path)
    number = cases.number_of(world, name, docs.SESSION_ID)
    before = len(world.trace_calls())
    if change == "a byte":
        data = bytearray(paths[1].read_bytes())
        data[5] ^= 0x01
        paths[1].write_bytes(bytes(data))
    elif change == "a line more":
        paths[0].write_text(paths[0].read_text(encoding="utf-8") + "{}\n", encoding="utf-8")
    else:
        paths[1].unlink()
    reply = world.pick(name, number)
    reply.must_be_error(409, "refused", "trace_changed")
    assert reply.json["sentence"] == text.REASONS["trace_changed"]
    assert len(world.trace_calls()) == before, "Trace was run on a file that changed since the read"
    assert f17.files_under(world.home / "production" / "cases") == []


# ---------------------------------------------------------------- PT.46

def test_pt_46_a_pick_starts_nothing_spends_nothing_and_writes_only_its_case(world: Any, tmp_path: Path) -> None:
    """PT.46: O58 starts no job, spends nothing, calls no model, opens no connection, and writes
    only under `<home>/production/cases/<case>/`."""
    name, paths = cases.read(world, tmp_path)
    number = cases.number_of(world, name, docs.SESSION_ID)
    home, jobs, folder, exports = f17.snapshot(world.home), world.api.items("/jobs"), f17.snapshot(world.folder), f17.snapshot(tmp_path / "exports")
    reply = world.pick(name, number)
    record = reply.must_be(201).json
    assert record["schema"] == text.CASE_SCHEMA and record["name"] == CASE and record["id"].startswith("case_")
    assert world.api.items("/jobs") == jobs and world.sweeps() == [] and world.hosts.received() == []
    assert all(f17.loopback(host) for host in world.backend.outbound()), world.backend.outbound()
    written = [p for p in f17.moved(home, f17.snapshot(world.home)) if (world.home / p).is_file()]
    assert written and all(p.startswith(f"production/cases/{CASE}/") for p in written), written
    assert sorted(f17.files_under(cases.case_folder(world))) == ["case.json", "script.json", "script.txt"]
    assert f17.moved(folder, f17.snapshot(world.folder)) == [] and f17.moved(exports, f17.snapshot(tmp_path / "exports")) == []
    held = json.loads((cases.case_folder(world) / "case.json").read_text(encoding="utf-8"))
    assert record["case"] == held and set(held) == set(text.CASE_KEYS), sorted(set(held) ^ set(text.CASE_KEYS))
    assert record["script"] == str(cases.case_folder(world) / "script.txt") and record["removed"] is None
    assert (held["read"], held["conversation"], held["reader"], held["customer_text"], held["made_by"]) == (name, number, "langsmith", "masked", "cli")
    assert set(held["production"]) == set(text.PRODUCTION_FACTS)
    assert held["production"] == {"outcome": "missed", "outcome_from": "status", "failure_kind": "tool_error", "steps": 7,
                                  "ended": True, "started_on": "2026-11-24"}
    assert (held["turns"], held["tool_calls"]) == (3, 2)
    assert sorted((f["sha256"], f["bytes"]) for f in held["files"]) == sorted((f17.sha256(p), p.stat().st_size) for p in paths)
    assert all(set(f) == {"sha256", "bytes"} for f in held["files"]), "a case's files hold a path or a name"
    assert world.api.get(f"/production-cases/{CASE}").must_be(200).json == record


def test_pt_46_from_the_mcp_client_it_makes_a_case(world: Any, tmp_path: Path) -> None:
    """PT.46: from `mcp` it makes a case."""
    name, _ = cases.read(world, tmp_path)
    reply = world.pick(name, cases.number_of(world, name, docs.SESSION_ID), client="mcp")
    assert reply.must_be(201).json["case"]["made_by"] == "mcp" and reply.json["case"]["customer_text"] == "masked"


def test_pt_46_keep_customer_text_from_the_mcp_client_is_not_allowed_and_writes_nothing(world: Any, tmp_path: Path) -> None:
    """PT.46: from `mcp` with `keep_customer_text: true` it answers `not_allowed` and writes nothing."""
    name, _ = cases.read(world, tmp_path)
    number = cases.number_of(world, name, docs.SESSION_ID)
    home, asked = f17.snapshot(world.home), len(world.trace_calls("conversation"))
    world.pick(name, number, True, client="mcp").must_be_error(403, "not_allowed")
    assert f17.moved(home, f17.snapshot(world.home)) == [], "a refused pick wrote a file"
    assert len(world.trace_calls("conversation")) == asked, "Trace printed a conversation for the MCP client's unmasked pick"
    assert world.pick(name, number, False, client="mcp").must_be(201).json["case"]["customer_text"] == "masked"
    assert world.pick(name, number, True, client="chat").must_be(201).json["case"]["customer_text"] == "kept"


def test_pt_46_a_conversation_that_is_not_listed_cannot_be_picked(world: Any, tmp_path: Path) -> None:
    """PT.46: one conversation, from those Trace read as not resolved; one not listed cannot be
    picked."""
    name, _ = cases.read(world, tmp_path)
    listed = {f["n"] for f in world.api.get(f"/production/{name}").json["failures"]}
    for number in (0, -1, max(listed) + 50):
        assert world.pick(name, number).status in (400, 404), number
    world.api.post(f"/production/{name}/cases", {"conversation": 1, "unmask": True}).must_be_error(400, "unknown_field")
    world.pick("cs-agents-read-99", 1).must_be_error(404, "not_found")
    assert f17.files_under(world.home / "production" / "cases") == []


# ---------------------------------------------------------------- PT.47

def test_pt_47_a_conversation_with_no_customer_turn_answers_no_customer_text(world: Any, tmp_path: Path) -> None:
    """PT.47: a conversation whose Trace document holds no customer turn answers
    `no_customer_text` with the setting Trace names for that reader, and writes nothing."""
    name, _ = cases.read(world, tmp_path)
    home = f17.snapshot(world.home)
    reply = world.pick(name, cases.number_of(world, name, "sess-PLANTED-43"))
    reply.must_be_error(409, "refused", "no_customer_text")
    assert reply.json["sentence"] == text.REASONS["no_customer_text"].format(setting="OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT=true")
    assert f17.moved(home, f17.snapshot(world.home)) == [], "a refused pick wrote a file"


# ---------------------------------------------------------------- PT.48

@pytest.mark.unit
def test_pt_48_no_planted_value_is_in_any_file_and_each_is_its_kinds_stand_in(world: Any, tmp_path: Path) -> None:
    """PT.48: with a marker of every kind the lab masks planted in customer turns, tool
    arguments and tool results, no marker appears in any file under the lab's home; each is its
    kind's stand-in; `masked`'s counts equal the planted counts (of different values, not places)."""
    record = cases.pick(world, tmp_path)
    everything = f17.all_text(world.home) + json.dumps(record) + "\n".join(line for job in world.api.items("/jobs") for line in world.log(job["name"]))
    for kind, value in planted(world):
        assert value not in everything, f"a planted {kind} is kept: {value}"
        assert re.sub(r"\s+", "", value) not in re.sub(r"\s+", "", everything), f"a planted {kind} is kept, spaced another way: {value}"
    assert record["case"]["masked"] == COUNTS, record["case"]["masked"]
    held = script(world)
    for pattern, n in (("email", 2), ("phone", 1), ("card", 1), ("iban", 1), ("ipv4", 1), ("ipv6", 1), ("long_number", 1)):
        found = set(docs.STAND_INS[pattern].findall(held))
        assert len(found) == n, f"{n} planted {pattern} values became {len(found)} stand-ins: {sorted(found)}"
    assert text.KEY_REMOVED in held
    [card] = set(docs.STAND_INS["card"].findall(held))
    assert docs.luhn_ok(card), "the card's stand-in does not pass the Luhn check"
    assert docs.NAME in held and docs.STREET in held, "words code does not find were taken out: the script is not the customer's"


@pytest.mark.unit
def test_pt_48_one_value_is_one_stand_in_and_two_values_are_two(world: Any, tmp_path: Path) -> None:
    """PT.48: one value is one stand-in across the case (turns, tool arguments, tool results) and
    two values are two. The first email is planted in a turn, a tool's arguments and its result;
    the second in a turn and another tool's result."""
    cases.pick(world, tmp_path)
    held = (cases.case_folder(world) / "script.json").read_text(encoding="utf-8")
    emails = collections.Counter(docs.STAND_INS["email"].findall(held))
    assert sorted(emails.values()) == [2, 3], f"the two emails' stand-ins are not used 3 times and 2 times: {dict(emails)}"
    cards = collections.Counter(docs.STAND_INS["card"].findall(held))
    assert list(cards.values()) == [3], f"the card's one stand-in is not used in all three places: {dict(cards)}"
    phones = collections.Counter(docs.STAND_INS["phone"].findall(held))
    assert list(phones.values()) == [2], dict(phones)
    ipv4 = collections.Counter(docs.STAND_INS["ipv4"].findall(held))
    assert list(ipv4.values()) == [2], dict(ipv4)


@pytest.mark.unit
def test_pt_48_two_cases_of_one_conversation_are_masked_the_same_way(world: Any, tmp_path: Path) -> None:
    """PT.48: fixed stand-ins. The same conversation picked twice gives the same script."""
    name, _ = cases.read(world, tmp_path)
    number = cases.number_of(world, name, docs.SESSION_ID)
    first, second = world.pick(name, number).must_be(201).json, world.pick(name, number).must_be(201).json
    assert first["name"] != second["name"]
    assert (cases.case_folder(world, first["name"]) / "script.json").read_bytes() == (cases.case_folder(world, second["name"]) / "script.json").read_bytes()


# ---------------------------------------------------------------- PT.49

@pytest.mark.unit
@pytest.mark.parametrize("keep", [False, True], ids=["masked", "kept"])
def test_pt_49_what_is_never_kept_is_in_no_file_outside_the_reads_folder(world: Any, tmp_path: Path, keep: bool) -> None:
    """PT.49: with `keep_customer_text` true and false alike, none of the never-kept items is
    in any file the lab writes outside the read's folder, nor in any log line or output."""
    record = cases.pick(world, tmp_path, keep=keep)
    everything = f17.all_text(world.home, leave_out=(f"production/reads/{READ}/",)) + json.dumps(record) + json.dumps(world.api.items("/jobs")) + \
        "\n".join(line for job in world.api.items("/jobs") for line in world.log(job["name"]))
    for what, marker in docs.NEVER_KEPT.items():
        assert marker not in everything, f"{what} is kept: {marker}"
    for value in (docs.KEY_LONG, docs.KEY_PREFIXED, world.key):
        assert value not in everything, "key-shaped text or a key's value is kept"
    assert "Authorization" not in everything and "authorization" not in script(world)


@pytest.mark.unit
def test_pt_49_kept_text_is_as_trace_printed_it_but_for_keys(world: Any, tmp_path: Path) -> None:
    """PT.49: with it true, every customer turn and tool result is as Trace printed it but for
    key-shaped text and key values."""
    record = cases.pick(world, tmp_path, keep=True)
    assert record["case"]["customer_text"] == "kept"
    held = script(world)
    for value in (docs.EMAIL, docs.EMAIL_2, docs.PHONE, docs.CARD, docs.IBAN, docs.IPV4, docs.IPV6, docs.LONG_NUMBER, docs.NAME, docs.STREET):
        assert value in held, f"kept text is not as Trace printed it: {value} is gone"
    turns = docs.turns(world.key)
    assert turns[0] in held and turns[1] in held
    wanted = turns[2].replace(docs.KEY_LONG, text.KEY_REMOVED).replace(docs.KEY_PREFIXED, text.KEY_REMOVED).replace(world.key, text.KEY_REMOVED)
    assert wanted in held, "the third turn is not as Trace printed it but for its key-shaped text"
    assert record["case"]["masked"] == {**{k: 0 for k in COUNTS}, "key_shaped": 3}


# ---------------------------------------------------------------- PT.50

@pytest.mark.unit
def test_pt_50_the_answer_prints_the_counts_and_the_words_sentence_before_any_path(world: Any, tmp_path: Path) -> None:
    """PT.50: a pick's answer prints the masked counts and the words sentence before any path,
    and no customer text."""
    record = cases.pick(world, tmp_path)
    said = f17.answer_text(importlib.import_module(text.WORDS).production_case(record))
    assert said.startswith(f"picked {CASE}: conversation {record['case']['conversation']} of {READ}, which did not resolve"), said[:200]
    assert "its 3 customer turns and 2 tool calls are in this machine's lab folder, with" in said
    assert "2 email addresses" in said and "1 card number" in said and "replaced by stand-ins." in said
    assert text.WORDS_NOT_FOUND in said
    path = str(cases.case_folder(world) / "script.txt")
    assert path in said and said.index(text.WORDS_NOT_FOUND) < said.index(path) and said.index("2 email addresses") < said.index(path)
    assert said.index("/") >= said.index(text.WORDS_NOT_FOUND), "a path is printed before the masking sentence"
    assert f"/plan pin --production {CASE} --scenario NAME --base COMMIT" in said
    for value in (docs.NAME, docs.STREET, "refund", "order never came", *docs.STAND_INS["email"].findall(script(world))):
        assert value not in said, f"customer text is in the answer: {value}"
    assert text.banned_in(said) == []


@pytest.mark.unit
def test_pt_50_with_nothing_found_the_words_sentence_stays(world: Any, tmp_path: Path) -> None:
    """PT.50: with nothing found it reads "with nothing found to replace by code", and the words
    sentence stays."""
    record = cases.pick(world, tmp_path, source_id="sess-PLANTED-45")
    assert record["case"]["masked"] == {k: 0 for k in COUNTS}
    said = f17.answer_text(importlib.import_module(text.WORDS).production_case(record))
    assert text.NOTHING_FOUND in said and text.WORDS_NOT_FOUND in said
    assert said.index(text.NOTHING_FOUND) < said.index(text.WORDS_NOT_FOUND) < said.index(str(cases.case_folder(world, record["name"])))
    assert "its 1 customer turn" in said or "its 1 customer turns" in said


@pytest.mark.unit
def test_pt_50_the_record_never_holds_the_script(world: Any, tmp_path: Path) -> None:
    """PT.50: O59 gives `case.json` whole and the script's path, never the script."""
    record = cases.pick(world, tmp_path, keep=True)
    served = world.api.get(f"/production-cases/{record['name']}").must_be(200).raw.decode()
    for value in (docs.NAME, docs.EMAIL, "order never came", docs.STREET):
        assert value not in served, f"a case's record holds the customer's text: {value}"
