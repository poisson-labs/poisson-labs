"""The cap, a person's stop, and what the replays may spend: DR.22 to DR.24.

The scripted provider answers every call with the same usage, so a side's spend is the same from
one job to the next: the caps here are worked out from the spend of the recording that passed
every gate.
"""

from __future__ import annotations

import os
from decimal import Decimal
from typing import Any

import pytest

from dr_checks import checkout_untouched, same, trees_gone

pytestmark = pytest.mark.server


def support() -> Any:
    import dr_support

    return dr_support


def run(world: Any, **how: Any) -> Any:
    import dr_read

    return dr_read.run_once(world, **how)


def nothing_after_the_sides(rec: Any) -> None:
    """What a stop leaves out: no replay, no `diff`, no `demo.json`."""
    assert rec.replays == [], "a replay ran after the job was stopped"
    assert not [c for c in rec.commands if "diff" in c], "Prove's diff ran after the job was stopped"
    for name in ("demo.json", "diff_all.json", "diff_first.json", "replay.json"):
        assert not (rec.folder / name).exists(), f"{name} exists after a stop"
    assert rec.block["demo_json"] is None


def sealed_as_far_as_it_got(rec: Any, side: str, whole: bool = False) -> None:
    """A side that was stopped is sealed: its finished conversations taped, each with its
    outcome, `run_salt` the plan's, and no tape for a conversation that did not end."""
    dr = support()
    run_id = rec.side(side)["run_id"]
    assert run_id is not None, f"the {side} side made no run"
    held = rec.manifest(side)
    assert set(held) == set(dr.MANIFEST_KEYS)
    assert held["run_salt"] == rec.plan_block["salt"], f"the stopped {side} side's manifest does not hold the plan's salt"
    assert held["prove_run_ids"] == [run_id]
    seals = [s for s in rec.seals if same(s["tapes"], rec.folder / "tapes" / side)]
    assert seals, f"the stopped {side} side was not sealed through the recorder"
    ended = {(r["config_hash"], r["seed"]) for r in rec.rows[run_id] if r["outcome"] is not None}
    taped = {(h["config_hash"], h["seed"]) for h in rec.heads(side)}
    assert taped <= ended, "a conversation that did not end has a tape"
    assert taped, f"the {side} side kept no tape of the conversations that had finished"
    assert all(h["outcome"] is not None for h in rec.heads(side))
    listed = {(e["config_hash"], e["seed"]) for e in rec.tapes_json["tapes"] if e["side"] == side}
    assert listed == taped
    if whole:
        assert len(taped) == len(dr.SCENARIOS) * dr.REPLICATES
    else:
        assert len(taped) < len(dr.SCENARIOS) * dr.REPLICATES, "the side ran whole under a cap that should have stopped it"


# ---------------------------------------------------------------- DR.22

def test_dr_22_the_change_sides_gateway_holds_the_cap_less_what_the_base_side_spent(recording: Any) -> None:
    dr = support()
    recording.ended("done")
    cap = Decimal(recording.plan["cap_usd"])
    base, change = ([s for s in recording.sessions if s["mode"] == "record" and s["side"] == side] for side in dr.SIDES)
    assert len(base) == 1 and len(change) == 1
    spent = Decimal(base[0]["spent_usd"])
    assert spent > 0, "the base side's gateway tallied no spend: the cap's subtraction cannot be seen"
    assert Decimal(base[0]["cap_usd"]) == cap, "the base side's gateway does not hold the plan's cap"
    assert Decimal(change[0]["cap_usd"]) == cap - spent, "the change side's gateway does not hold the cap less the base side's spend"
    assert spent == recording.spent("base"), "the gateway's tally is not the ledger's"
    block = recording.block["sides"]
    assert Decimal(block["base"]["spent_usd"]) == spent and Decimal(block["change"]["spent_usd"]) == recording.spent("change")
    assert Decimal(recording.job["progress"]["spent_usd"]) == spent + recording.spent("change")


def test_dr_22_with_nothing_left_the_change_side_does_not_start(recording: Any, world: Any) -> None:
    dr = support()
    recording.ended("done")
    rec = run(world, cap_usd=dr.money(recording.spent("base")))
    job = rec.ended("stopped")
    assert job["stop_reason"] == "cap"
    assert len(rec.sides) == 1, "the change side started with nothing left of the cap"
    assert {s["side"] for s in rec.sessions if s["mode"] == "record"} == {"base"}
    assert rec.block["sides"]["change"] is None or rec.block["sides"]["change"].get("run") is None
    nothing_after_the_sides(rec)
    trees_gone(rec)


# ---------------------------------------------------------------- DR.23

def test_dr_23_the_cap_on_the_base_side(world: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    # The fixture agent names no output limit and this cap is a few calls' real cost: its model
    # is one with no known maximum output, so its calls leave under that cap.
    __import__("f11_support").no_known_maximum(monkeypatch)
    rec = run(world, cap_usd="0.02")
    job = rec.ended("stopped")
    assert job["stop_reason"] == "cap" and job["result"] is None
    assert len(rec.sides) == 1, "the change side ran after the base side reached the cap"
    sealed_as_far_as_it_got(rec, "base")
    assert len([c for c in rec.ledger]) > 0 and {line["side"] for line in rec.ledger} == {"base"}
    assert sum(len(rec.heads(side)) for side in ("base",)) == len([1 for line in (rec.folder / "conversations.jsonl").read_text().splitlines() if line.strip()]), \
        "conversations.jsonl holds a line for a conversation the cap stopped, or lacks one for a tape"
    nothing_after_the_sides(rec)
    trees_gone(rec)
    checkout_untouched(rec)
    assert rec.failed is None, "a cap stop is written down as a failure"


def test_dr_23_the_cap_on_the_change_side(recording: Any, world: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    # The fixture agent names no output limit and this cap is a few calls' real cost: its model
    # is one with no known maximum output, so its calls leave under that cap.
    __import__("f11_support").no_known_maximum(monkeypatch)
    dr = support()
    recording.ended("done")
    cap = recording.spent("base") + recording.spent("change") / 3
    rec = run(world, cap_usd=dr.money(cap.quantize(Decimal("0.000001"))))
    job = rec.ended("stopped")
    assert job["stop_reason"] == "cap"
    assert len(rec.sides) == 2
    sealed_as_far_as_it_got(rec, "base", whole=True)
    sealed_as_far_as_it_got(rec, "change")
    assert rec.manifest("change")["run_salt"] == rec.manifest("base")["run_salt"] == rec.plan_block["salt"]
    nothing_after_the_sides(rec)
    trees_gone(rec)
    checkout_untouched(rec)


def test_dr_23_a_persons_stop_seals_what_finished(world: Any) -> None:
    dr = support()

    def stop_once_a_conversation_ended(world: Any, job: str) -> None:
        dr.kd.until(lambda: (world.job_folder(job) / "conversations.jsonl").is_file(), 120)
        world.stop(job).must_be(200)

    world.how(delay_ms=150)
    rec = run(world, during=stop_once_a_conversation_ended)
    job = rec.ended("stopped")
    assert job["stop_reason"] == "person"
    assert len(rec.sides) == 1
    sealed_as_far_as_it_got(rec, "base")
    nothing_after_the_sides(rec)
    trees_gone(rec)
    checkout_untouched(rec)


# ---------------------------------------------------------------- DR.24

def test_dr_24_the_replays_and_diffs_add_no_ledger_line(recording: Any) -> None:
    dr = support()
    recording.ended("done")
    ledger = recording.ledger
    assert {line["side"] for line in ledger} == set(dr.SIDES), "a replay wrote a ledger line"
    assert len(recording.provider_got) - recording.provider_at_start == len(ledger), \
        "the provider got a request that is no priced call of a side: a replay reached it"
    replays = [s for s in recording.sessions if s["side"] in dr.REPLAY_SIDES]
    assert len(replays) == 4, f"{len(replays)} replay gateways were opened"
    for session in replays:
        assert session["mode"] == "replay", f"the {session['side']} gateway was opened in {session['mode']} mode: it holds an upstream address"
        assert Decimal(session["spent_usd"] or "0") == 0, f"the {session['side']} replay spent {session['spent_usd']}"
    last_paid = max(s["closed_ns"] for s in recording.sessions if s["mode"] == "record")
    assert all(s["opened_ns"] > last_paid for s in replays), "a replay started before the change side's gateway was closed"
    assert Decimal(recording.job["progress"]["spent_usd"]) == recording.spent("base") + recording.spent("change")


def test_dr_24_no_gateway_but_the_two_sides_can_reach_the_provider(recording: Any) -> None:
    recording.ended("done")
    forwarding = [s for s in recording.sessions if s["mode"] != "replay"]
    assert sorted(s["side"] for s in forwarding) == ["base", "change"], f"gateways that forward: {[(s['side'], s['mode']) for s in forwarding]}"
    assert all(s["mode"] == "record" for s in forwarding)
    assert all(same(s["folder"], recording.folder) for s in recording.sessions), "a gateway was opened on another folder"
    assert os.path.isdir(recording.folder)


# ---------------------------------------------------------------- the file's cap, lowered

def lower_the_files_cap(world: Any, usd: str) -> None:
    """Set the fork's setup file's `[cap] usd`, committed and accepted as the file before it was."""
    import hashlib
    import json
    import re

    import kd_support as kd

    setup = world.folder / "poisson.toml"
    text = setup.read_text(encoding="utf-8")
    found = re.search(r"(?m)^(\[cap\]\n(?:[^\[\n].*\n)*?)usd = [^\n]*$", text)
    assert found, "the fork's setup has no [cap] usd"
    setup.write_text(text[:found.start()] + found.group(1) + f"usd = {usd}" + text[found.end():], encoding="utf-8")
    kd.git(world.folder, "commit", "-q", "-am", "lower the cap")
    registration = world.folder / ".poisson" / "lab" / "registration.json"
    record = json.loads(registration.read_text(encoding="utf-8"))
    record["setup_sha256"] = hashlib.sha256(setup.read_bytes()).hexdigest()
    registration.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")


def kept_beside(world: Any, plan: dict) -> dict:
    """What the lab keeps beside a plan, as its plan file holds it."""
    import json

    return json.loads((world.home / "plans" / f"{plan['name']}.json").read_text(encoding="utf-8"))


def test_a_recordings_cap_is_the_requests_and_is_kept_as_the_requests(world: Any) -> None:
    """A demo recording's cap is the one its request sent, never the setup file's: the lab keeps
    beside the plan that the cap came from the request, so a revise after the file's `[cap] usd`
    was lowered keeps it. A recording sent no cap has none, and takes none from the file on a
    revise."""
    sent = world.planned_recording()
    capless = world.post_plan(world.body(cap_usd=None)).must_be(201).json
    assert capless["cap_usd"] is None
    assert kept_beside(world, sent).get("cap_from") == "request", sorted(kept_beside(world, sent))
    assert kept_beside(world, capless).get("cap_from") == "file", sorted(kept_beside(world, capless))
    lower_the_files_cap(world, f"{Decimal(support().CAP) / 2:.2f}")
    kept = world.api.post(f"/plans/{sent['name']}/revise", {}).must_be(201).json
    assert Decimal(kept["cap_usd"]) == Decimal(support().CAP), kept["cap_usd"]
    assert kept_beside(world, kept).get("cap_from") == "request"
    still = world.api.post(f"/plans/{capless['name']}/revise", {}).must_be(201).json
    assert still["cap_usd"] is None, still["cap_usd"]
