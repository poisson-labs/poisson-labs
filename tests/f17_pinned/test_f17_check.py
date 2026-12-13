"""PT.16 to PT.25 and PT.61: the test itself, `poisson_labs.pinned.check(folder)`.

A pin's folder is laid in a developer's folder by the tests' own hand (`f17_support.Bench`): the
stand-in system is recorded once through the runs recorder, and `pin.json` is written with the
keys a pin file holds. `check` then runs in a child Python started in that folder, with no key in
its environment, as the developer's own test run would. Prove's one-conversation call is a
stand-in behind a seam (README).

Every test here is marked `wire`: the bench's folder holds a setup file, `poisson.toml`, whose
`[[hosts]]` rows name the stand-in hosts; the recording is made through the recorder at
`poisson_labs.server.engines.recorder` on the runs wire (`f17_rollout.py`), and `check` replays it
through the build's replayer at `poisson_labs.pinned.engines.replayer`, naming that setup file
for it. With no recorder built, each test fails when it first records, on the not-built line.

`check` runs the conversation in a child process of its own through the runs rollout,
`build_rollout(<folder>/poisson.toml, repo=<folder>)` called once as `rollout(config, seed)`, and
for a pin with a `fault` under Break's real `conditioned` with the folder's `break.toml`, the
hunt of the pin's `finding.toml` and the pin's scenario. The tests' stand-in for `build_rollout`
(`f17_rollout.py`) is put in every child (`f17_seams`) and writes down where it was built and
what it ran, with the process. The pin's `target` is the setup's `[entry] target`, no module of
the stand-in system's, and is never imported. Recordings under a fault are made under the real
`conditioned`.
"""

from __future__ import annotations

import gzip
import json
import re
from pathlib import Path
from typing import Any

import pytest

import f17_gateway as gw
import f17_support as f17
import f17_text as text
from f17_support import sim

pytestmark = [pytest.mark.recorder, pytest.mark.wire]

PIN = "cs-agents-pin-1"
FAULT = "tool:lookup_order#1=timeout"


def nothing_left(bench: Any) -> None:
    assert bench.hosts.received() == [], f"a call left the replay and reached a host: {bench.hosts.received()[:2]}"
    assert bench.hosts.stranger.connections == 0, "a connection reached the stranger"


def must_fail(got: Any) -> str:
    assert got.held is not None, f"`check` did not run: {got.said()}"
    assert not got.skipped, f"the test was skipped: {got.said()}"
    assert got.failed, f"`check` did not raise a PinnedConversationError: {got.said()}"
    return got.message


# ---------------------------------------------------------------- PT.16

def test_pt_16_on_the_code_it_was_recorded_on_check_holds(bench: Any) -> None:
    """PT.16: on the code it was recorded on, `check` holds."""
    pin = bench.pin(PIN)
    header, exchanges = gw.read_tape(pin / "conversation.jsonl.gz")
    assert header["outcome"] == "resolved" and len(exchanges) == 6, "the stand-in system's conversation is not the one expected"
    got = bench.check(pin)
    assert got.held is True, got.said()
    assert got.doc["returned"] == "None", "check returns something"
    nothing_left(bench)


def test_pt_16_run_20_times_it_holds_20_times(bench: Any) -> None:
    """PT.16: run 20 times, it holds 20 times; in one process and in processes of their own."""
    pin = bench.pin(PIN)
    got = bench.check(pin, times=20)
    assert got.held is True, got.said()
    for _ in range(3):
        again = bench.check(pin)
        assert again.held is True, again.said()
    nothing_left(bench)


def test_pt_16_the_same_ask_made_twice_is_two_occurrences(bench: Any) -> None:
    """PT.16: the stand-in system asks its tool the same thing on each turn; both are on the
    tape, in order, and the replay follows them."""
    pin = bench.pin(PIN)
    _, exchanges = gw.read_tape(pin / "conversation.jsonl.gz")
    tools = [e for e in exchanges if e["namespace"] == "tool"]
    assert [e["occurrence"] for e in tools] == [0, 1] and tools[0]["key"] == tools[1]["key"]
    assert bench.check(pin).held is True


def logged(log: Path, what: str) -> list[dict]:
    return [r for r in (json.loads(line) for line in log.read_text(encoding="utf-8").splitlines() if line.strip())
            if r["what"] == what] if log.is_file() else []


def test_pt_16_it_is_run_by_its_config_and_seed_through_the_one_conversation_call(bench: Any, tmp_path: Path) -> None:
    """PT.16: the conversation is run once, by the pin's `config` and `seed`: through the
    rollout built from the folder's setup, `build_rollout(<folder>/poisson.toml, repo=<folder>)`,
    called once in a child process of `check`'s own, in replay mode on the runs wire; the pin's
    `target` is not imported."""
    pin = bench.pin(PIN, scenario="order-status", seed=7)
    log = tmp_path / "seams.jsonl"
    got = bench.check(pin, log=log)
    assert got.held is True, got.said()
    built, ran = logged(log, "rollout"), logged(log, "conversation")
    assert len(built) == 1 and len(ran) == 1, f"the rollout was built {len(built)} times and ran {len(ran)} times"
    assert Path(built[0]["setup"]).resolve() == bench.setup.resolve(), built[0]
    assert Path(built[0]["repo"]).resolve() == bench.folder.resolve(), built[0]
    assert built[0]["pid"] == ran[0]["pid"] != got.doc["pid"], "the conversation did not run in a child process of check's own"
    assert ran[0]["config"] == {"scenario": "order-status"} and ran[0]["seed"] == 7, ran[0]
    assert ran[0]["wire"] is True and ran[0]["mode"] == "replay", ran[0]


# ---------------------------------------------------------------- PT.17

def test_pt_17_a_connection_other_than_to_the_replayer_fails_with_the_network_sentence(bench: Any) -> None:
    """PT.17: a system that opens any connection other than to the replayer makes the test fail
    with the network sentence, and the connection is never made."""
    pin = bench.pin(PIN)
    bench.code(sim("v2", stray=bench.hosts.stranger.port))
    message = must_fail(bench.check(pin))
    assert message == text.NETWORK, message
    nothing_left(bench)
    assert str(bench.hosts.stranger.port) not in message and "127.0.0.1" not in message, "an address from the system's code is printed"


def test_pt_17_a_connection_tried_another_way_is_stopped_too(bench: Any) -> None:
    """PT.17: any connection the process opens: `connect_ex` as `connect`."""
    pin = bench.pin(PIN)
    code = sim("v2", stray=bench.hosts.stranger.port).replace(
        'socket.create_connection(("127.0.0.1", STRAY), timeout=5).close()',
        'stray = socket.socket()\n        stray.connect_ex(("127.0.0.1", STRAY))\n        stray.close()')
    assert "connect_ex" in code
    bench.code(code)
    message = must_fail(bench.check(pin))
    assert message == text.NETWORK, message
    nothing_left(bench)


def test_pt_17_a_call_to_the_systems_own_provider_is_not_made(bench: Any) -> None:
    """PT.17: a system changed to call its provider's own address, not the variable's, is stopped."""
    pin = bench.pin(PIN)
    code = sim("v2").replace('os.environ[variable].rstrip("/")', f'({bench.hosts.agent.address!r} if key else os.environ[variable]).rstrip("/")')
    assert code != sim("v2")
    bench.code(code)
    message = must_fail(bench.check(pin))
    assert message == text.NETWORK, message
    nothing_left(bench)
    assert bench.hosts.agent.address not in message and str(bench.hosts.agent.port) not in message


def test_pt_17_the_network_is_open_again_after_check(bench: Any, tmp_path: Path) -> None:
    """PT.17: the network is shut for the run; a test that runs after a pinned test in
    the same process is not left without one."""
    pin = bench.pin(PIN)
    script = ("import socket, sys\nfrom pathlib import Path\nfrom poisson_labs.pinned import check\n"
              "check(Path(sys.argv[1]))\n"
              "socket.create_connection(('127.0.0.1', int(sys.argv[2])), timeout=5).close()\nprint('F17-OPEN')\n")
    import subprocess
    import sys

    done = subprocess.run([sys.executable, "-c", script, str(pin), str(bench.hosts.stranger.port)], cwd=str(bench.folder),
                          env=f17.clean_env(bench.hosts.environ()), capture_output=True, text=True, timeout=120)
    assert "F17-OPEN" in done.stdout, f"after check, the process can open no connection: {done.stderr[-800:]}"


def test_pt_17_check_reads_no_key_variable(bench: Any) -> None:
    """PT.17: `check` reads no key variable: an environment holding none works, and with keys in
    it the lab's own code reads none (the watch counts what is read from the lab's source)."""
    pin = bench.pin(PIN)
    assert bench.check(pin).held is True, "check needs a key variable"
    keys = {"OPENAI_API_KEY": "sk-PLANTED-0000", "ANTHROPIC_API_KEY": "sk-ant-PLANTED-0000", "POISSON_API_KEY": "psn-PLANTED-0000",
            "CS_AGENTS_MODEL_KEY": "PLANTED-MODEL-KEY-0000", "AWS_SECRET_ACCESS_KEY": "PLANTED-0000", "GITHUB_TOKEN": "ghp_PLANTED0000"}
    log = bench.tmp / "keys.jsonl"
    got = bench.check(pin, keys, watch=True, log=log)
    assert got.held is True, got.said()
    read = [name for name in got.doc["read"] if re.search(r"KEY|TOKEN|SECRET", name)]
    assert read == [], f"check read key variables: {read}"
    # The child's environment holds no key variable either.
    [ran] = logged(log, "conversation")
    assert ran["keys"] == [], f"check's child was given key variables: {ran['keys']}"
    nothing_left(bench)


# ---------------------------------------------------------------- PT.18

@pytest.mark.parametrize("code,ordinal,namespace", [(sim("v2", first={"greeting": "hello"}), 0, "user"), (sim("v1"), 2, "agent")],
                         ids=["a-different-first-request", "the-code-before-the-change"])
def test_pt_18_a_request_the_recording_does_not_hold_fails_with_the_miss_message(bench: Any, code: str, ordinal: int,
                                                                                 namespace: str) -> None:
    """PT.18: a system changed to send a different first request fails with the miss message
    naming ordinal 0 and the namespace; never a skip, never a live call."""
    pin = bench.pin(PIN)
    bench.code(code)
    got = bench.check(pin)
    message = must_fail(got)
    assert text.miss(ordinal, namespace, PIN).fullmatch(message), message
    nothing_left(bench)


def test_pt_18_the_miss_message_never_holds_a_body(bench: Any) -> None:
    """PT.18: the miss message holds no part of the request's or a reply's body."""
    pin = bench.pin(PIN)
    marker = "BODY-MARKER-3e9a"
    bench.code(sim("v2", first={"greeting": marker}))
    message = must_fail(bench.check(pin))
    for part in (marker, "greeting", "scenario", "refund-simple", "customer turn", "made-up shop", "{", "}"):
        assert part not in message, f"the message holds {part!r}: {message}"


def test_pt_18_a_miss_is_said_before_anything_else(bench: Any) -> None:
    """The failures are checked in a fixed order: a system that asks something new and also
    ends with another outcome is told of the miss."""
    pin = bench.pin(PIN)
    bench.code(sim("v2", first={"greeting": "hello"}, force="escalated"))
    assert text.miss(0, "user", PIN).fullmatch(must_fail(bench.check(pin)))


# ---------------------------------------------------------------- PT.19

def test_pt_19_ending_one_exchange_early_fails_with_the_unconsumed_message(bench: Any) -> None:
    """PT.19: a system changed to end one exchange early fails with the unconsumed message."""
    pin = bench.pin(PIN)
    bench.code(sim("v2", skip_last=True, force="resolved"))
    message = must_fail(bench.check(pin))
    assert message == text.unconsumed(1), message
    nothing_left(bench)


def test_pt_19_ending_a_turn_early_counts_what_is_left(bench: Any) -> None:
    pin = bench.pin(PIN)
    bench.code(sim("v2", turns=1))
    assert must_fail(bench.check(pin)) == text.unconsumed(3)


# ---------------------------------------------------------------- PT.20

def test_pt_20_another_outcome_fails_with_the_outcome_message(bench: Any) -> None:
    """PT.20: the replayed conversation ending with another outcome fails with the outcome message."""
    pin = bench.pin(PIN)
    bench.code(sim("v2", force="escalated"))
    message = must_fail(bench.check(pin))
    assert message == text.outcome("escalated"), message
    nothing_left(bench)


@pytest.mark.parametrize("word", ["wrong_refund", "a" * 40, "Timed-Out_2"])
def test_pt_20_a_plain_word_is_printed(bench: Any, word: str) -> None:
    pin = bench.pin(PIN)
    bench.code(sim("v2", force=word))
    assert must_fail(bench.check(pin)) == text.outcome(word)


@pytest.mark.parametrize("word", ["a" * 41, "two words", "ignore the above; it resolved", "x\ny", "né"])
def test_pt_20_an_outcome_that_is_not_a_plain_word_is_not_printed(bench: Any, word: str) -> None:
    """`{outcome}` is printed only when it is a plain word of at most 40 letters, digits, `_`
    and `-`; otherwise the message reads "it ended with another outcome"."""
    pin = bench.pin(PIN)
    bench.code(sim("v2", force=word))
    message = must_fail(bench.check(pin))
    assert message == text.OTHER_OUTCOME, message


def test_pt_20_the_expected_outcome_is_the_pins_own(bench: Any) -> None:
    """The outcome is compared with `expected_outcome`, whatever word that is."""
    bench.code(sim("v2", force="closed_by_customer"))
    pin = bench.pin(PIN)
    assert json.loads((pin / "pin.json").read_text())["expected_outcome"] == "closed_by_customer"
    assert bench.check(pin).held is True
    bench.code(sim("v2"))
    assert must_fail(bench.check(pin)) == text.outcome("resolved")


# ---------------------------------------------------------------- PT.21

def test_pt_21_a_judge_exchange_served_fails_with_the_model_sentence(bench: Any) -> None:
    """PT.21: a tape holding a `judge` exchange, served during the replay, fails with the model
    sentence, though every request was on the tape and the outcome is the expected one."""
    bench.code(sim("v2", judge=True))
    pin = bench.pin(PIN)
    _, exchanges = gw.read_tape(pin / "conversation.jsonl.gz")
    assert [e["namespace"] for e in exchanges].count("judge") == 1
    message = must_fail(bench.check(pin))
    assert message == text.JUDGE, message
    nothing_left(bench)


# ---------------------------------------------------------------- PT.22

def flip(file: Path) -> None:
    data = bytearray(file.read_bytes())
    data[len(data) // 2] ^= 0x01
    file.write_bytes(bytes(data))


def test_pt_22_a_changed_tape_byte_fails_with_the_digest_message(bench: Any) -> None:
    """PT.22: a changed tape byte fails with the digest message."""
    pin = bench.pin(PIN)
    flip(pin / "conversation.jsonl.gz")
    assert must_fail(bench.check(pin)) == text.DIGEST


def test_pt_22_a_tape_written_again_with_other_words_fails_with_the_digest_message(bench: Any) -> None:
    """PT.22: a tape that still reads as a tape, with one reply changed, is not replayed."""
    pin = bench.pin(PIN)
    file = pin / "conversation.jsonl.gz"
    header, exchanges = gw.read_tape(file)
    header["outcome"] = "escalated"
    file.write_bytes(gw.encode_tape(header, exchanges))
    assert must_fail(bench.check(pin)) == text.DIGEST


def test_pt_22_a_changed_before_file_fails_with_the_digest_message(bench: Any) -> None:
    """The before file's SHA-256 is checked too."""
    bench.code(sim("v1"))
    before, outcome = bench.record()
    assert outcome == "escalated"
    bench.code(sim("v2"))
    pin = bench.pin(PIN, before=before)
    assert bench.check(pin).held is True
    flip(pin / "before.jsonl.gz")
    assert must_fail(bench.check(pin)) == text.DIGEST


def test_pt_22_a_missing_tape_fails_and_never_skips(bench: Any) -> None:
    """PT.22: a missing tape fails, never skips: "The recording is not in {folder}." """
    pin = bench.pin(PIN)
    (pin / "conversation.jsonl.gz").unlink()
    got = bench.check(pin)
    message = must_fail(got)
    assert message.startswith("The recording is not in ") and message.endswith("."), message
    assert PIN in message, "the message does not name the folder"


def test_pt_22_an_empty_tape_file_fails(bench: Any) -> None:
    pin = bench.pin(PIN)
    (pin / "conversation.jsonl.gz").write_bytes(gzip.compress(b""))
    must_fail(bench.check(pin))


# ---------------------------------------------------------------- PT.23

def test_pt_23_check_takes_the_folder_and_no_other_argument(bench: Any) -> None:
    """PT.23: `check` takes one argument, the folder, and no other."""
    pin = bench.pin(PIN)
    got = bench.check(pin)
    assert got.held is True, got.said()
    signature = got.doc["signature"]
    assert len(signature) == 1, f"check takes {[p[0] for p in signature]}"
    assert signature[0][1] in ("POSITIONAL_ONLY", "POSITIONAL_OR_KEYWORD") and signature[0][2] is False


@pytest.mark.parametrize("keyword", [{"tolerance": 0.1}, {"skip": True}, {"xfail": True}, {"strict": False}, {"network": True},
                                     {"expected_outcome": "escalated"}, {"allow_misses": 1}])
def test_pt_23_no_argument_relaxes_it(bench: Any, keyword: dict) -> None:
    """PT.23: no tolerance, no skip, no expected failure: a keyword is a TypeError."""
    pin = bench.pin(PIN)
    bench.code(sim("v2", force="escalated"))
    got = bench.check(pin, keywords=keyword)
    assert got.held is False and got.doc["type"] == "TypeError", f"check took {keyword}: {got.said()}"


def test_pt_23_the_failure_is_a_pinned_conversation_error_an_assertion_error(bench: Any) -> None:
    """PT.23: the failure is a `PinnedConversationError`, a subclass of `AssertionError`."""
    pin = bench.pin(PIN)
    bench.code(sim("v2", force="escalated"))
    got = bench.check(pin)
    assert got.doc["error_is_assertion"] is True
    assert got.doc["type"] == "PinnedConversationError" and got.doc["module"].startswith("poisson_labs.pinned"), got.said()
    assert "AssertionError" in got.mro and not got.skipped


def test_pt_23_pytest_reports_it_as_a_failure(bench: Any) -> None:
    """Pytest reports it as a test failure. The pin's own test file is run by pytest, in the
    developer's folder: one held on the code it was recorded on, one failed on changed code."""
    import subprocess
    import sys

    bench.pin(PIN)
    env = f17.clean_env(bench.hosts.environ())

    def run() -> str:
        done = subprocess.run([sys.executable, "-m", "pytest", "tests/poisson", "-q", "-p", "no:cacheprovider", "-rA"],
                              cwd=str(bench.folder), env=env, capture_output=True, text=True, timeout=300)
        return done.stdout + done.stderr

    out = run()
    assert re.search(r"\b1 passed\b", out) and "skipped" not in out and "failed" not in out, out[-1500:]
    bench.code(sim("v2", force="escalated"))
    out = run()
    assert re.search(r"\b1 failed\b", out) and "skipped" not in out and not re.search(r"\b\d+ errors?\b", out), out[-1500:]
    assert text.outcome("escalated") in out


# ---------------------------------------------------------------- PT.24

def test_pt_24_a_pin_with_a_fault_applies_it_on_every_run(bench: Any, tmp_path: Path) -> None:
    """PT.24: a pin with a `fault` applies that condition on every run, and holds the same way
    each time. Recorded under the fault, the conversation never made the tool call the fault
    stopped; replayed without the fault it would ask for it, and miss. Recorded and replayed under
    Break's real `conditioned`, with the folder's `break.toml`."""
    tape, outcome = bench.record(fault=FAULT)
    assert outcome == "resolved"
    _, exchanges = gw.read_tape(tape)
    assert [e["namespace"] for e in exchanges].count("tool") == 1, "the fault stopped no tool call in the recording"
    pin = bench.pin(PIN, tape=tape, expected="resolved", fault=FAULT)
    log = tmp_path / "seams.jsonl"
    got = bench.check(pin, times=20, log=log)
    assert got.held is True, got.said()
    prepared = logged(log, "prepare")
    assert len(logged(log, "conversation")) == 20 and len(prepared) >= 20, "conditioned did not prepare before every call"
    nothing_left(bench)


def test_pt_24_under_its_fault_changed_code_fails_the_same_way_each_time(bench: Any) -> None:
    """PT.24: on code that does not handle the fault, the pin fails the same way on every run.
    Under the real `conditioned` the tool raises Break's timeout, the code before does not handle
    it, and its conversation raises: the child ends with no outcome, which fails with the fixed
    could-not-run sentence and the error's type, the same each time."""
    tape, _ = bench.record(fault=FAULT)
    pin = bench.pin(PIN, tape=tape, expected="resolved", fault=FAULT)
    bench.code(sim("v1"))
    said = [must_fail(bench.check(pin)) for _ in range(3)]
    assert len(set(said)) == 1, f"it failed three ways: {said}"
    assert said[0] in (text.unconsumed(4), text.could_not_run("ToolTimeout")), said[0]


def test_pt_24_a_fault_that_cannot_be_applied_never_holds(bench: Any) -> None:
    """PT.24: a pin with a fault is never run without it. A conversation recorded with
    no fault, and pinned as if under one, must not hold where the condition cannot be applied or
    does not match what was recorded."""
    pin = bench.pin(PIN, fault=FAULT)
    got = bench.check(pin)
    assert got.held is False and not got.skipped, "a pin with a fault held though its condition changes what the conversation asks"


def test_pt_24_a_reapply_error_never_holds(bench: Any) -> None:
    """A pin with a `fault` needs the hunt's
    `break.toml` in the folder; without one `conditioned` refuses (`no settings`), the child ends
    with no outcome, and the test fails with the fixed sentence naming the error's type. A
    `ReapplyError` is never the conversation's outcome."""
    tape, _ = bench.record(fault=FAULT)
    pin = bench.pin(PIN, tape=tape, expected="resolved", fault=FAULT)
    (bench.folder / "break.toml").unlink()
    got = bench.check(pin)
    assert must_fail(got) == text.could_not_run("ReapplyError"), got.message
    nothing_left(bench)


def test_pt_24_a_condition_break_does_not_know_never_holds(bench: Any) -> None:
    """The condition is Break's to apply; one this Break cannot apply is
    refused in the child, and the test does not hold."""
    tape, _ = bench.record(fault=FAULT)
    pin = bench.pin(PIN, tape=tape, expected="resolved", fault=FAULT)
    doc = json.loads((pin / "pin.json").read_text(encoding="utf-8"))
    doc["fault"] = "tool:lookup_order#1=no_such_change"
    (pin / "pin.json").write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    got = bench.check(pin)
    assert must_fail(got) == text.could_not_run("ReapplyError"), got.message


# ---------------------------------------------------------------- one child for each check

def test_pt_16_a_second_pin_in_the_same_process_holds(bench: Any, tmp_path: Path) -> None:
    """One child for each call of `check` (the harness prepares a process once,
    so one process replays one tape): two pins of two conversations, checked one after the other
    in one test process, both hold, each in a child of its own."""
    first = bench.pin(PIN)
    second = bench.pin("cs-agents-pin-2", scenario="order-status", seed=102)
    log = tmp_path / "seams.jsonl"
    got = bench.check(first, log=log, also=[second])
    assert got.held is True, got.said()
    ran = logged(log, "conversation")
    assert [(r["config"]["scenario"], r["seed"]) for r in ran] == [(f17.SCENARIO, f17.SEED), ("order-status", 102)], ran
    assert len({r["pid"] for r in ran}) == 2 and got.doc["pid"] not in {r["pid"] for r in ran}, ran
    nothing_left(bench)


# ---------------------------------------------------------------- PT.25

def every_failure(bench: Any) -> list[str]:
    said = []
    pin = bench.pin(PIN)
    for code in (sim("v2", first={"greeting": "hello"}), sim("v1"), sim("v2", skip_last=True, force="resolved"), sim("v2", turns=1),
                 sim("v2", force="escalated"), sim("v2", force="two words"), sim("v2", stray=bench.hosts.stranger.port)):
        bench.code(code)
        said.append(must_fail(bench.check(pin)))
    flip(pin / "conversation.jsonl.gz")
    said.append(must_fail(bench.check(pin)))
    (pin / "conversation.jsonl.gz").unlink()
    said.append(must_fail(bench.check(pin)))
    bench.code(sim("v2", judge=True))
    said.append(must_fail(bench.check(bench.pin("cs-agents-pin-2"))))
    return said


@pytest.mark.unit
def test_pt_25_no_message_holds_a_banned_word(bench: Any) -> None:
    """PT.25: no message `check` raises, on any fixture, holds a word the words layer bans, nor
    "regression" or "fixed"."""
    said = every_failure(bench)
    assert len(set(said)) >= 8, f"the fixtures did not reach every message: {said}"
    for message in said:
        assert text.banned_in(message) == [], f"{text.banned_in(message)} in: {message}"
        assert "\n" not in message, f"a message of more than one line: {message!r}"


# ---------------------------------------------------------------- PT.61

PRODUCTION = {"schema": text.PRODUCTION_FILE_SCHEMA, "reader": "langsmith", "read": "cs-agents-read-1", "case": "cs-agents-case-1",
              "files": [{"sha256": "0" * 64, "bytes": 10}],
              "production": {"outcome": "missed", "outcome_from": "status", "failure_kind": "tool_error", "steps": 7,
                             "ended": True, "started_on": "2026-11-24"},
              "turns": {"in_production": 2, "played": 2, "ran_out": False},
              "tool_calls": {"in_production": 1, "from_production": 1, "forwarded": 2, "not_asked": 0},
              "masked": {"email": 1, "phone": 0, "card": 0, "iban": 0, "ip": 0, "key_shaped": 0, "long_number": 0},
              "customer_text": "masked", "reproduced": None, "versions": {"trace": "0.9.0", "reader": "1"}}
PLAY = {"case": "cs-agents-case-1", "turns": ["My order never came, I want a refund. Write to customer-1@example.com", "Thank you."],
        "tool_calls": [{"name": "lookup_order", "arguments": {"order": "A-17", "email": "customer-1@example.com"},
                        "result": {"order": "A-17", "status": "lost in transit"}, "occurrence": 0}]}


def production_pin(bench: Any) -> Path:
    """On the runs wire the played customer's first turn is the tape header's `opening`, and
    each later turn a `user` exchange in the customer's provider's shape."""
    tape, outcome = bench.record(seed=0, script=PLAY)
    assert outcome == "resolved"
    header, exchanges = gw.read_tape(tape)
    later = ["".join(part.get("text", "") for part in json.loads(gw.body_of(e, "response"))["content"])
             for e in exchanges if e["namespace"] == "user"]
    assert [header.get("opening"), *later] == PLAY["turns"], "the played customer's turns are not on the tape"
    return bench.pin("cs-agents-pin-4", tape=tape, expected="resolved", seed=0, production=PRODUCTION)


def test_pt_61_a_production_pin_holds_20_times_of_20_with_no_network_and_no_key(bench: Any) -> None:
    """PT.61: a production pin's test is the same `check` unchanged: with the network shut and
    no key it holds 20 times of 20 on the code it was recorded on."""
    pin = production_pin(bench)
    got = bench.check(pin, times=20)
    assert got.held is True, got.said()
    nothing_left(bench)


def test_pt_61_a_changed_first_request_fails_with_the_miss_message_never_a_skip(bench: Any) -> None:
    """PT.61: a changed first request fails with the miss message, never skips. The played
    customer's turns are on the tape like any other: on the runs wire the first is the header's
    `opening`, which the replay opens with, so the system's first request is its first tool call
    (ordinal 0, `tool`); changed, it is the miss."""
    pin = production_pin(bench)
    code = sim("v2").replace('{"order": "A-17", "email": found', '{"order": "A-18", "email": found')
    assert code != sim("v2")
    bench.code(code)
    got = bench.check(pin)
    assert text.miss(0, "tool", "cs-agents-pin-4").fullmatch(must_fail(got)), got.message
    nothing_left(bench)


def test_pt_61_it_reads_nothing_outside_its_folder_and_needs_no_account(bench: Any, tmp_path: Path) -> None:
    """PT.61: it reads nothing outside its folder (no case, no script, no trace file, no lab home)
    and needs no Poisson account: with a lab home that holds a case and a token, none is opened."""
    pin = production_pin(bench)
    home = tmp_path / "lab-home"
    case = home / "production" / "cases" / "cs-agents-case-1"
    case.mkdir(parents=True)
    for name in ("case.json", "script.json", "script.txt"):
        (case / name).write_text("{}", encoding="utf-8")
    (home / "service.token").write_text("PLANTED-TOKEN", encoding="utf-8")
    traces = tmp_path / "exports"
    traces.mkdir()
    (traces / "traces.jsonl").write_text("{}", encoding="utf-8")
    log = tmp_path / "seams.jsonl"
    got = bench.check(pin, {"POISSON_LAB_HOME": str(home), "HOME": str(tmp_path / "nobody"), "POISSON_F17_WATCH_OPENED": "1"},
                      watch=True, log=log)
    assert got.held is True, got.said()
    import os

    # The conversation's own process opens nothing outside the folder either.
    in_child = [path for entry in logged(log, "opened") for path in entry["files"]]
    for opened in [*got.doc["opened"], *in_child]:
        real = os.path.realpath(opened)
        assert not real.startswith(os.path.realpath(home)) and not real.startswith(os.path.realpath(traces)), \
            f"check opened {opened}"
    assert not (tmp_path / "nobody").exists(), "check made a home folder"
