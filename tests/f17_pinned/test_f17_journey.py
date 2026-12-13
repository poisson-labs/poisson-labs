"""PT.69 and PT.70: journey P, end to end, over this suite's stand-ins.

The person is the front door and the chat as child processes; the coding agent is an MCP client;
the server is the real one, through its loader; Prove, Trace, the recorder and the hosts are the
stand-ins. The reader is `otel`. The same journey on the real tools, on the demo repo, belongs in
the journeys' harness, not here.

It waits on Trace's conversation command, and the stand-in's `otel` reader answers from
`documents/trace/import_otel.json`: on a right build it stops at P.1. Three things of the journey
have no counterpart on stand-ins and are not held here: "the recorded-replies sentence" (P.6),
`replay.json` (P.7) and `poisson approve` typed with a `y` (P.7; the start is sent as the `cli`
client sends it).

The two sides are two trials at `--seed 0`, which store no run (`world.trials()`), and "nothing
ran" counts a trial as a call (`world.calls()`).
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

import f17_cases as cases
import f17_documents as docs
import f17_gateway as gw
import f17_support as f17
import f17_text as text
from f17_support import sim

pytestmark = [pytest.mark.journey, pytest.mark.waits("Trace's conversation command and its otel reader")]

SCENARIO = "refund-simple"
COUNTS = {"email": 2, "phone": 1, "card": 1, "iban": 1, "ip": 2, "key_shaped": 3, "long_number": 1}


def markers(world: Any) -> list[tuple[str, str]]:
    return [*docs.NEVER_KEPT.items(), ("the key's value", world.key), ("a request header", f17.HEADER_MARKER),
            ("a query credential", f17.QUERY_MARKER), *[(f"a planted {k}", v) for k, values in docs.PLANTED.items() for v in values]]


def changed(world: Any) -> list[str]:
    """`git status --porcelain` in the demo copy, line by line, but for the fixture's own
    untracked `.env` and the run layer (`.poisson/`, F0's)."""
    done = subprocess.run(["git", "-C", str(world.folder), "status", "--porcelain"], capture_output=True, text=True)
    return [line for line in done.stdout.splitlines() if line[3:] != ".env" and not line[3:].startswith(".poisson")]


def pytest_in(world: Any) -> str:
    """`pytest tests/poisson` in the demo copy, with the network made to raise and no key set."""
    env = f17.clean_env({**world.hosts.environ(), "POISSON_F17_NO_NETWORK": "1"})
    done = subprocess.run([sys.executable, "-m", "pytest", "tests/poisson", "-q", "-p", "no:cacheprovider", "-rA"], cwd=str(world.folder),
                          env=env, capture_output=True, text=True, timeout=300)
    return done.stdout + done.stderr


@pytest.mark.wire
def test_pt_69_and_pt_70_journey_p(worlds: Any, tmp_path: Path) -> None:
    """PT.69: journey P, from P.0 to P.13, each step's "must see" present and "must not see"
    absent. PT.70: after it, none of the fixture's planted markers is in any file under the
    test's home, the demo copy, the pin, any output or any request a stand-in host received."""
    outputs: list[str] = []

    # P.0  The start: a clean checkout at P, the commit production ran; the traces outside it.
    world = worlds(code=None)
    world.trace(**docs.control(world.key))
    paths = docs.trace_files(tmp_path / "exports")
    assert changed(world) == [], "P.0: the demo copy is not clean at P"
    P = world.old_commit
    tap = world.tap(tmp_path / "tap-home")
    folder, exports = f17.snapshot(world.folder), f17.snapshot(tmp_path / "exports")

    # P.1  The person reads the traces.
    said = f17.front_door(world, tap, "production", "read", "otel", *[str(p) for p in paths], "--", *docs.FLAGS)
    outputs.append(said.out + said.err)
    read = "cs-agents-read-1"
    assert said.code == 0 and f"read {read}: 7 conversations from your traces, 3 did not resolve" in said.flat, \
        f"P.1 waits on Trace's conversation command and otel reader: {said.out}{said.err}"
    assert "read by Trace's otel reader; " + text.READ_SECOND_LINE in said.flat
    assert "[y/N]" not in said.out and tap.named("O20", "O24") == [], "P.1: a plan or a y was asked for"
    assert all(f17.loopback(h) for h in world.backend.outbound()) and world.hosts.received() == [] and world.sweeps() == []
    assert f17.moved(folder, f17.snapshot(world.folder)) == [] and f17.moved(exports, f17.snapshot(tmp_path / "exports")) == []
    number = cases.number_of(world, read, docs.SESSION_ID)

    # P.2  The coding agent looks at the reads and at the conversations that did not resolve.
    tools = {t["name"]: t for t in f17.mcp_tools(world, tap)}
    assert "keep_customer_text" not in json.dumps(tools["production"]["inputSchema"]), "P.2: the tool's schema can unmask"
    reads, one = f17.mcp_calls(world, tap, ("production", {}), ("production", {"read": read}))
    outputs += [reads.text, one.text]
    assert read in reads.text, "P.2: the read is not listed"
    failures = one.structured["production"]["failures"]
    assert [f["kind"] for f in failures] == ["tool_error", "wrong_answer", "crash"], "P.2: not newest first with the listed facts"
    assert one.text.index('"answer"') < one.text.index('"production"'), "P.2: the lab's sentences are not first"

    # P.3  The coding agent picks the failing conversation.
    [picked] = f17.mcp_calls(world, tap, ("production", {"read": read, "conversation": number}))
    outputs.append(picked.text)
    case = picked.structured["production"]
    assert picked.structured["result"] == "answered" and case["name"] == "cs-agents-case-1"
    assert case["case"]["masked"] == COUNTS, f"P.3: the masked counts are not the planted counts: {case['case']['masked']}"
    answer = f17.flat(json.dumps(picked.structured["answer"]))
    assert text.WORDS_NOT_FOUND in answer and case["script"] in picked.text
    assert docs.NAME not in picked.text and "customer-1@example.com" not in picked.text, "P.3: the script's text is in the result"
    assert "production" in json.dumps(picked.structured["answer"].get("next")) and "pin" in json.dumps(picked.structured["answer"].get("next"))

    # P.4  The person reads the script.
    said = f17.chat(world, tap, tmp_path, f"/production show {case['name']}")
    outputs.append(said.out + said.err)
    assert text.OWN_DISK in said.flat and "customer-1@example.com" in said.flat, f"P.4: {said.out}"

    # P.5  The coding agent undoes the planted change in the working tree, committing nothing.
    f17.write_sim(world.folder, sim("v2"))
    assert f17.git(world.folder, "rev-parse", "HEAD") == P and changed(world) == [" M agent/sim.py"]

    # P.6  The coding agent plans the pinned test, to be played through F11's own recorder.
    world.on_wire()
    [planned] = f17.mcp_calls(world, tap, ("plan", {"kind": "pin", "cap_usd": "1.00",
                                                    "pin_of": {"production": case["name"], "scenario": SCENARIO, "base": P}}))
    outputs.append(planned.text)
    result = planned.structured
    assert result["result"] == "planned" and result["started"] is False, result.get("not_ready")
    assert result["plan"]["episodes"] == 2, "P.6: the plan is not of 2 conversations"
    said_plan = f17.flat(json.dumps(result["answer"]))
    for row in (f"3 customer turns, from your production traces", f"your change, and on {P[:7]} before it (exported, read only)",
                text.DECIDES, text.SENDS_MASKED):
        assert row in said_plan, f"P.6: the plan's lines lack: {row}"
    plan_name = result["plan"]["name"]
    assert result["approve_with"]["command"] == f"poisson approve {plan_name}"
    # A trial is counted as a call: it is one conversation Prove runs.
    assert [j for j in world.api.items("/jobs") if j["kind"] == "pin"] == [] and world.calls() == []
    assert tap.named("O24") == []

    # P.7  The person approves it.
    job = world.wait(world.start(plan_name).must_be(202).json["name"])
    assert job["status"] == "done", f"P.7: {world.log(job['name'])}"
    # The two sides are two trials, and a trial stores no run.
    assert world.runs_made() == [], "P.7: a side stored a Prove run: a trial stores none"
    old, new = world.trials()
    assert [old["outcome"], new["outcome"]] == ["escalated", "resolved"], (old["outcome"], new["outcome"])
    assert all(t["seed"] == 0 and t["config"] == {"scenario": SCENARIO} for t in (old, new)), (old["config"], new["config"])
    assert world.hosts.user.received == [], "P.7: the simulated customer's model was called"

    # P.8  The person makes the pin.
    said = f17.chat(world, tap, tmp_path, f"/pin {job['name']}")
    outputs.append(said.out + said.err)
    record = world.pin("cs-agents-pin-1").must_be(200).json
    flat = said.flat
    content = flat.index(text.MASKED_CONTENT_START)
    assert "2 email addresses" in flat and case["script"] in flat
    wanted = [text.PLAYED_AGAIN, text.tools_line(1, 2), text.did_not_resolve_before(P[:7]), record["copy"], "poisson pin verify cs-agents-pin-1"]
    assert all(line in flat for line in wanted), f"P.8: {said.out}"
    assert content < flat.index(text.PLAYED_AGAIN) < flat.index(record["copy"]) < flat.index("poisson pin verify cs-agents-pin-1")
    assert "it resolved too" not in flat

    # P.9  The person runs the printed copy command.
    before = f17.snapshot(world.folder, leave_out=(".poisson",))
    assert world.copy_in(record).returncode == 0
    added = sorted(p for p in f17.moved(before, f17.snapshot(world.folder, leave_out=(".poisson",))) if not (world.folder / p).is_dir())
    assert added == sorted(f"tests/poisson/{rel}" for rel in ("test_pinned_refund_simple_seed_0.py", "pinned/cs-agents-pin-1/pin.json",
                                                              "pinned/cs-agents-pin-1/conversation.jsonl.gz",
                                                              "pinned/cs-agents-pin-1/production.json")), f"P.9: {added}"

    # P.10  The person verifies it.
    world.hosts.clear()
    spent = len(world.sweeps())
    said = f17.front_door(world, tap, "pin", "verify", "cs-agents-pin-1")
    outputs.append(said.out + said.err)
    assert said.code == 0 and "tells them apart cs-agents-pin-1" in said.flat, f"P.10: {said.out}{said.err}"
    assert f"on your code {text.RESOLVED_HERE}" in said.flat and f"on {P[:7]}" in said.flat
    assert "its recording does not hold" in said.flat or "did not resolve: it ended" in said.flat
    assert len(world.sweeps()) == spent and world.hosts.received() == [], "P.10: a spend or a connection"

    # P.11  The person runs the test like any test, with the network made to raise and no key set.
    out = pytest_in(world)
    outputs.append(out)
    assert re.search(r"\b1 passed\b", out) and "skipped" not in out, f"P.11: {out[-1500:]}"
    assert world.hosts.received() == []

    # P.12  The planted change again: the test does not hold.
    f17.write_sim(world.folder, sim("v1"))
    out = pytest_in(world)
    outputs.append(out)
    assert re.search(r"\b1 failed\b", out) and "skipped" not in out and "passed" not in out, f"P.12: {out[-1500:]}"
    assert "its recording does not hold" in out or "did not resolve: it ended" in out

    # P.13  The finish.
    f17.write_sim(world.folder, sim("v2"))
    assert re.search(r"\b1 passed\b", pytest_in(world))
    status = {line[3:].split("/")[0] for line in changed(world)}
    assert status == {"agent", "tests"}, f"P.13: the demo copy differs from P by more than the reversal and the copied files: {changed(world)}"
    assert f17.git(world.folder, "rev-parse", "HEAD") == P
    assert all(f17.loopback(h) for h in world.backend.outbound())

    # PT.70  No planted marker anywhere.
    places = {"a file under the test's home": f17.all_text(world.home, leave_out=(f"production/reads/{read}/",)),
              "the demo copy": f17.all_text(world.folder, leave_out=(".git/", "/.env")),
              "the pin": f17.all_text(world.pin_folder("cs-agents-pin-1")),
              "an output": "\n".join(outputs) + json.dumps(world.api.items("/jobs")) +
              "\n".join(line for one in world.api.items("/jobs") for line in world.log(one["name"])),
              "a request a stand-in host received": world.hosts.text()}
    for where, held in places.items():
        for what, marker in markers(world):
            if where == "a request a stand-in host received" and marker in (world.key, f17.HEADER_MARKER, f17.QUERY_MARKER):
                continue                      # the system's own key and headers, sent to its own model by its own code
            if where == "the demo copy" and marker in (f17.HEADER_MARKER, f17.QUERY_MARKER):
                continue                      # written in the stand-in system's own source
            assert marker not in held, f"PT.70: {what} is in {where}: {marker}"
    tape = gw.tape_text(world.pin_folder("cs-agents-pin-1") / "tests/poisson/pinned/cs-agents-pin-1/conversation.jsonl.gz")
    assert "customer-1@example.com" in tape and docs.NAME in tape, "the pin's tape does not hold the played customer's words"
