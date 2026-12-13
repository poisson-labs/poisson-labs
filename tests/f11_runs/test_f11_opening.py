"""Four behaviours of runs, one test each: where a row keeps the date its conversation ran on
and the date a replay job hands its gateway; the entry that seals a recording side's tapes; the
one-tape replayer opening a tape by its header and not its file's name; and `played.json` for a
job with two sides.

Each test names the invariant it holds. They reach the build only through its published surface:
`poisson_labs.tape` and the recorder's seam.
"""

from __future__ import annotations

import datetime
import json
import shutil
from pathlib import Path
from typing import Any

import pytest

import f11_format as fmt
import f11_support as s
import f11_system as system

ONE = ["order-status"]
PINNED = "2026-02-27"
TAPES_SCHEMA = "poisson.lab.tapes/1"
TAPES_ENTRY = ("side", "file", "sha256", "bytes", "scenario", "config_hash", "seed", "run")


# ---------------------------------------------------------------- F11.58: a row's date, and a replay's

@pytest.mark.server
def test_f11_58_a_replay_jobs_rows_carry_the_date_of_its_recording(worlds: Any) -> None:
    """F11.58: the run's row keeps the date a conversation ran on at `meta["lab"]["pinned_date"]`,
    and a replay job passes its recording's manifest's date to its gateway. The recording is made
    under a `[pin] date` that is not today; the setup then loses its `[pin]`, so a replay that
    worked the date out for itself would serve today's."""
    today = datetime.datetime.now(datetime.timezone.utc).date()
    assert datetime.date.fromisoformat(PINNED) not in (today, today - datetime.timedelta(days=1), today + datetime.timedelta(days=1))
    world = worlds(system_options={"pin": {"date": PINNED}})
    world.baseline(scenarios=ONE)
    _, recorded = world.compare(scenarios=ONE, record=True)
    assert recorded["status"] == "done", world.log(recorded["name"])
    manifest = json.loads((world.job_folder(recorded["name"]) / "tapes" / "new" / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["pinned_date"] == PINNED
    rows = world.stored(world.prove_runs(recorded["name"])[-1])
    assert len(rows) == 2 and [row["meta"]["lab"]["pinned_date"] for row in rows] == [PINNED, PINNED], \
        "a recorded conversation's row does not keep the date it ran on"

    world.relay(pin=None)
    assert "[pin]" not in (world.folder / "poisson.toml").read_text(encoding="utf-8")
    plan = world.planned(kind="compare", arm={"kind": "replay"}, recording=recorded["name"], scenarios=ONE)
    assert plan["ready"] is True, plan["not_ready"]
    replay = world.wait(world.start(plan["name"]).must_be(202).json["name"])
    assert replay["status"] == "done", world.log(replay["name"])
    assert world.file(replay["name"], "replay.json")["misses"] == []
    replayed = world.stored(world.prove_runs(replay["name"])[-1])
    assert len(replayed) == 2 and all(row["outcome"] is not None for row in replayed), replayed
    assert [row["meta"]["lab"]["pinned_date"] for row in replayed] == [PINNED, PINNED], \
        "a replay job did not hand its gateway its recording's date"
    assert {row["meta"]["lab"]["mode"] for row in replayed} == {"replay"}


# ---------------------------------------------------------------- F11.62: the entry that seals

#: The fixture system's scenarios, and one whose conversation calls a host no `[[hosts]]` row
#: names: its row errors, so its tape is removed when the side is sealed.
ESCAPING = [*({"id": sid, "input": system.INPUTS[sid]} for sid in system.SCENARIOS), {"id": "sc-escape", "input": "escape; ask Hello"}]


def _entries(bench: Any, side: str, run: str) -> list[dict]:
    """What `tapes.json` holds for a side, read from the side's tapes as they stand."""
    out = []
    for tape in bench.tapes(side):
        header, _ = fmt.read_tape(tape)
        out.append({"side": side, "file": tape.name, "sha256": fmt.sha256(tape), "bytes": tape.stat().st_size,
                    "scenario": header["scenario"], "config_hash": header["config_hash"], "seed": header["seed"], "run": run})
    return out


@pytest.mark.recorder
def test_f11_62_the_seam_has_an_entry_that_seals_a_side_from_its_rows(benches: Any) -> None:
    """F11.62: a job that reaches F11 only through the seam seals a side it recorded with
    `recorder.seal(tapes=, rows=, run=, salt=)`, once the side's session is closed. A tape whose row
    has an outcome gets the row's `outcome`, its `t` and the fingerprint of its stored trace; a tape
    whose row errored is removed; no exchange changes; the side's `manifest.json` is completed with
    the run's id and salt and each tape's digest as sealed; `tapes.json` gains the side's entries
    and keeps the other side's; the entry returns the side's entries and the count removed; sealing
    again changes no byte; and it is `poisson_labs.tape.seal(folder=, side=, …)`, the one function.
    """
    bench = benches(scenarios=ESCAPING)
    seal = s.recorder().seal

    old = bench.record(side="old")
    old_ran = bench.sweep(old, ONE, name="old")
    assert bench.close(old) is None
    was = seal(tapes=bench.job / "tapes" / "old", rows=old_ran.rows, run=old_ran.run_id, salt=bench.manifest(old_ran.run_id)["run_salt"])
    assert was == {"tapes": _entries(bench, "old", old_ran.run_id), "removed": 0} and len(was["tapes"]) == 1

    session = bench.record()
    ran = bench.sweep(session, ["order-status", "refund-partial", "sc-escape"], name="new")
    bench.close(session)
    assert ran.code == 0 and len(ran.errored) == 1 and ran.errored[0]["config"]["scenario"] == "sc-escape", (ran.stderr, ran.rows)
    side = bench.job / "tapes" / "new"
    closed = {tape.name: fmt.read_tape(tape) for tape in bench.tapes()}
    assert len(closed) == 3, "the gateway writes a tape for each episode it closes"
    assert all((h["outcome"], h["t"], h["fingerprint"]) == (None, None, None) for h, _ in closed.values())
    before = json.loads((side / "manifest.json").read_text(encoding="utf-8"))
    assert set(before) == set(fmt.MANIFEST_KEYS) and (before["prove_run_ids"], before["run_salt"]) == ([], None), \
        "until a side is sealed its manifest holds what the gateway knew"
    assert [t["file"] for t in before["tapes"]] == sorted(closed)

    salt = bench.manifest(ran.run_id)["run_salt"]
    out = seal(tapes=side, rows=ran.rows, run=ran.run_id, salt=salt)
    tapes = bench.tapes()
    rows = {(r["config_hash"], r["seed"]): r for r in ran.rows}
    assert sorted(fmt.read_tape(t)[0]["scenario"] for t in tapes) == ["order-status", "refund-partial"], \
        "a tape whose row errored was kept, or one whose row has an outcome was removed"
    for tape in tapes:
        header, exchanges = fmt.read_tape(tape)
        row = rows[(header["config_hash"], header["seed"])]
        assert tuple(header) == fmt.HEADER_KEYS
        assert (header["outcome"], header["t"]) == (row["outcome"], row["t"]) and row["outcome"] is not None
        assert header["fingerprint"] == fmt.fingerprint(s.spans(row)), "not the fingerprint of the stored trace"
        assert exchanges == closed[tape.name][1], "sealing changed an exchange"
    assert {fmt.read_tape(t)[0]["outcome"] for t in tapes} == {"resolved", "wrong_refund"}

    manifest = json.loads((side / "manifest.json").read_text(encoding="utf-8"))
    assert set(manifest) == set(fmt.MANIFEST_KEYS), sorted(manifest)
    assert (manifest["prove_run_ids"], manifest["run_salt"], manifest["run"]) == ([ran.run_id], salt, s.JOB)
    assert fmt.SECOND.fullmatch(manifest["created_at"]), manifest["created_at"]
    assert manifest["tapes"] == [{"file": t.name, "sha256": fmt.sha256(t), "bytes": t.stat().st_size} for t in tapes]
    assert {k: manifest[k] for k in ("app", "fork_repo", "fork_commit", "model", "model_map", "pinned_date")} == \
        {k: before[k] for k in ("app", "fork_repo", "fork_commit", "model", "model_map", "pinned_date")}
    assert sorted(p.name for p in side.iterdir()) == sorted([*(t.name for t in tapes), "manifest.json"])

    new = _entries(bench, "new", ran.run_id)
    assert out == {"tapes": new, "removed": 1}, out
    raw = (bench.job / "tapes.json").read_bytes()
    doc = json.loads(raw)
    assert set(doc) == {"schema", "tapes"} and doc["schema"] == TAPES_SCHEMA
    assert all(tuple(sorted(entry)) == tuple(sorted(TAPES_ENTRY)) for entry in doc["tapes"])
    by = lambda entry: (entry["side"], entry["file"])  # noqa: E731
    assert sorted(doc["tapes"], key=by) == sorted([*was["tapes"], *new], key=by), "tapes.json lost a side's entries, or lists a removed tape"
    for path in (bench.folder, bench.home, bench.job):
        assert str(path).encode() not in raw, "tapes.json names a path"

    sealed = {tape.name: tape.read_bytes() for tape in tapes}
    again = s.lab(s.TAPE).seal(folder=bench.job, side="new", rows=ran.rows, run=ran.run_id, salt=salt)
    assert again == {"tapes": new, "removed": 0}
    assert {tape.name: tape.read_bytes() for tape in bench.tapes()} == sealed, "sealing a side again changed a tape"
    assert json.loads((bench.job / "tapes.json").read_text(encoding="utf-8")) == doc


# ---------------------------------------------------------------- F11.29: the one-tape replayer

@pytest.mark.recorder
def test_f11_29_the_one_tape_replayer_opens_a_renamed_tape_by_its_header(bench: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """F11.29: `poisson_labs.tape.replay(tape)` is a session in replay mode over that one tape. A
    pin keeps its tape under another name, so the open is matched against the tape's header
    (`config_hash` and `seed`), not the file's name; any other open is not recorded. The session
    holds `environ` (the two variables), `port` and `close()`, which returns `{misses: [{ordinal,
    namespace}], unconsumed, judge_served}`; the setup's path is read from `POISSON_LABS_SETUP` in
    this process's environment; no call leaves."""
    session = bench.record()
    first = bench.sweep(session, ONE)
    bench.close(session)
    assert first.code == 0 and not first.errored, (first.stderr, first.rows)
    [recorded] = bench.tapes()
    header, exchanges = fmt.read_tape(recorded)
    pin = tmp_path / "pins" / "order-status-1"
    pin.mkdir(parents=True)
    tape = pin / "conversation.jsonl.gz"
    shutil.copyfile(recorded, tape)
    shutil.rmtree(bench.job / "tapes")
    assert tape.name != fmt.tape_name(header["config_hash"], header["seed"])
    received = bench.provider.count()
    monkeypatch.setenv(fmt.SETUP_VAR, str(bench.setup))
    tape_module = s.lab(s.TAPE)

    def replay(through: Any) -> Any:
        opened = through(tape)
        bench._sessions.append(opened)
        return opened

    with s.watching() as watch:
        again = replay(tape_module.replay)
        assert dict(again.environ) == {fmt.GATEWAY_VAR: f"http://127.0.0.1:{again.port}", fmt.MODE_VAR: "replay"}
        ran = bench.sweep(again, ONE, pair_with=first.run_id)
        report = bench.close(again)
        assert ran.code == 0 and ran.outcomes == first.outcomes == {("order-status", 0): "resolved"}, (ran.stderr, ran.rows)
        assert ran.lab_meta("order-status")["mode"] == "replay"
        assert report == {"misses": [], "unconsumed": 0, "judge_served": False}
        assert not s.listening(again.port)

        other = replay(tape_module.replayer.replay)        # the object F17's seam holds
        wire = s.Wire(other)
        refused = wire.open(seed=header["seed"] + 1, config_hash=header["config_hash"])
        assert refused.status == 404 and refused.json == {"error": {"type": fmt.NOT_RECORDED}}, refused.body
        elsewhere = wire.open(scenario="refund-partial", seed=header["seed"])
        assert elsewhere.status == 404 and elsewhere.json == {"error": {"type": fmt.NOT_RECORDED}}, elsewhere.body
        opened = wire.open(seed=header["seed"], config_hash=header["config_hash"])
        assert opened.status == 200 and opened.json["mode"] == "replay", opened.body
        assert wire.chat("agent", "a question that was never recorded").status >= 400
        assert wire.close().status == 200
        missed = bench.close(other)
        assert missed == {"misses": [{"ordinal": 0, "namespace": "agent"}], "unconsumed": len(exchanges), "judge_served": False}
    assert watch.left == [] and bench.provider.count() == received, "the one-tape replayer let a call leave"
    assert watch.to(bench.provider.port) == 0 and watch.to(bench.tools.port) == 0
    assert not (bench.job / "tapes").exists(), "the replayer looked for its tape in a job's folder"
    assert fmt.read_tape(tape) == (header, exchanges), "replaying changed the tape"
    assert [p.name for p in pin.iterdir()] == [tape.name], "the replayer wrote beside the pin's tape"


# ---------------------------------------------------------------- F11.46: `played.json` with two sides

CASE = "cs-agents-case-1"
TURN_MARK = "PLANTED-TURN-TEXT-c3"
RESULT_MARK = "PLANTED-RESULT-TEXT-d4"
PLAYED = {"conversation": {"turn_target": "agent.app:turn", "horizon": 6, "simuser_model": system.CUSTOMER_MODEL},
          "t_unit": "turns", "horizon": 6,
          "scenarios": [{"id": "order-status", "input": "The scenario's own opening line", "persona": "A shopper.", "goal": "Find the order."}],
          "rules": [{"outcome": "resolved", "when": "turns_at_most", "value": 6}]}
SCRIPT = {"case": CASE, "turns": [f"My order never came {TURN_MARK}", "It was order 7.", "Thank you."],
          "tool_calls": [{"name": "issue_refund", "arguments": {"order": "7"}, "result": {"refunded": True, "note": RESULT_MARK}, "occurrence": 0}]}


@pytest.mark.recorder
def test_f11_46_played_json_keeps_each_side_of_a_job_with_two(benches: Any) -> None:
    """F11.46: a production pin's job with a base records two sides, each handed the case's script.
    With one side closed the file is the one-side form, exactly its four keys. When the second side
    closes it gains `sides`, each side's own `{turns, tool_calls}`, and the top-level counts are
    side `new`'s; each side's `close()` returns its own side's report; the file holds no text of the
    script and no key."""
    bench = benches(**PLAYED)

    old = bench.record(side="old", scenarios=ONE, cap_usd="1.00", script=SCRIPT)
    wire = s.Wire(old)
    opened = wire.open(seed=3)
    assert opened.status == 200 and opened.json["opening"] == SCRIPT["turns"][0], opened.body
    assert wire.chat("user", "the customer is asked for a turn", model=system.CUSTOMER_MODEL).status == 200
    assert wire.close().status == 200
    old_report = bench.close(old)
    old_side = {"turns": {"in_script": 3, "played": 2, "ran_out": False},
                "tool_calls": {"in_script": 1, "from_production": 0, "forwarded": 0, "not_asked": 1}}
    assert old_report == {"turns": {"played": 2, "ran_out": False}, "tool_calls": {"from_production": 0, "forwarded": 0, "not_asked": 1}}
    one = bench.json("played.json")
    assert tuple(one) == fmt.PLAYED_KEYS, "with one side recorded the file has its four keys only"
    assert one == {"schema": fmt.PLAYED_SCHEMA, "case": CASE, **old_side}

    new = bench.record(side="new", scenarios=ONE, cap_usd="1.00", script=SCRIPT)
    wire = s.Wire(new)
    assert wire.open(seed=3).json["opening"] == SCRIPT["turns"][0]
    for _ in range(3):
        assert wire.chat("user", "the customer is asked for a turn", model=system.CUSTOMER_MODEL).status == 200
    refund = wire.tool("orders", "POST", "/tools/issue_refund", json.dumps({"order": "7"}).encode())
    assert refund.status == 200 and refund.json == SCRIPT["tool_calls"][0]["result"], refund.body
    assert wire.close().status == 200
    new_report = bench.close(new)
    new_side = {"turns": {"in_script": 3, "played": 3, "ran_out": True},
                "tool_calls": {"in_script": 1, "from_production": 1, "forwarded": 0, "not_asked": 0}}
    assert new_report == {"turns": {"played": 3, "ran_out": True}, "tool_calls": {"from_production": 1, "forwarded": 0, "not_asked": 0}}

    raw = (bench.job / "played.json").read_bytes()
    both = json.loads(raw)
    assert tuple(both) == (*fmt.PLAYED_KEYS, "sides"), tuple(both)
    assert (both["schema"], both["case"]) == (fmt.PLAYED_SCHEMA, CASE)
    assert both["sides"] == {"old": old_side, "new": new_side}
    assert {"turns": both["turns"], "tool_calls": both["tool_calls"]} == new_side, "the top-level counts are not side new's"
    assert bench.provider.count() == 0 and bench.tools.count() == 0, "a played turn or a production answer was forwarded"
    for marker in (TURN_MARK, RESULT_MARK, "issue_refund", "Thank you", *bench.keys.values()):
        assert marker.encode() not in raw, f"played.json holds {marker!r}"
