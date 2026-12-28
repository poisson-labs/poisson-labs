"""A plan that waited for something outside it starts once that is there.

A plan that is not ready for a capture package that is not installed, or for a key that is not
found, says what to do. Doing it changes nothing of the plan, so the same plan is looked at again
each time it is read and when it is started: no other plan has to be made. Its size, its price, its
cap and the file it was made from are what the person was shown, and they are not worked out again.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

import f11_support as s
import lab_hosts
import pp_support as pp
from test_pp_capture_missing import OPENAI, installed
from test_pp_plan import with_key, without_key
from test_pp_words import approve

KEY = s.system.KEY_ENV
SET_IT = f"Set {KEY} in your shell or in this folder's .env, then run this again."
#: What a person is shown and says yes to.
AGREED = ("name", "kind", "scenarios", "covers", "episodes", "estimate_usd", "cap_usd", "sweep", "measure", "expires_at", "created_at")


def read(world: Any, name: str) -> dict:
    return world.api.get(f"/plans/{name}").must_be(200).json


def listed(world: Any, name: str) -> dict:
    return next(plan for plan in world.api.items(f"/systems/{world.sys}/plans") if plan["name"] == name)


def on_disk(world: Any, name: str) -> dict:
    return json.loads((world.home / "plans" / f"{name}.json").read_text(encoding="utf-8"))


def same(before: dict, after: dict) -> None:
    assert {key: after[key] for key in AGREED} == {key: before[key] for key in AGREED}


def measured(world: Any) -> None:
    pp.smoke(world, pp.A, pp.B)


def runs(world: Any, plan: dict) -> None:
    job = pp.ended(world, plan)
    assert job["name"] == plan["name"] and job["status"] == "done", (job, world.log(job["name"]))


# ------------------------------------------------------------------ the package

@pytest.mark.parametrize("kind", ["smoke", "baseline"])
def test_a_plan_that_waited_for_the_package_is_ready_once_it_is_installed_and_runs(pair: Any, monkeypatch: pytest.MonkeyPatch, kind: str) -> None:
    measured(pair)
    installed(monkeypatch)
    plan = pair.planned(kind=kind)
    assert plan["not_ready"]["reason"] == "capture_missing"
    installed(monkeypatch, "openai")
    now = read(pair, plan["name"])
    assert now["ready"] is True and now["not_ready"] is None
    same(plan, now)
    assert listed(pair, plan["name"])["ready"] is True
    shown = approve(pair, plan["name"])
    assert "not ready" not in shown and "a run starts only on a y typed at a terminal" in shown, shown[-1500:]
    runs(pair, plan)
    assert on_disk(pair, plan["name"])["plan"]["ready"] is True


def test_reading_a_plan_again_writes_nothing(pair: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    installed(monkeypatch)
    plan = pair.planned(kind="smoke", scenarios=[pp.A])
    kept = on_disk(pair, plan["name"])
    installed(monkeypatch, "openai")
    assert read(pair, plan["name"])["ready"] is True
    assert on_disk(pair, plan["name"]) == kept
    installed(monkeypatch)
    assert read(pair, plan["name"])["not_ready"] == plan["not_ready"], "taken away again, it waits again"


# ------------------------------------------------------------------ the key

def test_a_plan_with_no_key_says_where_to_put_one(pair: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    without_key(pair)
    # The command's shell has no key either: with one, the server is started again to have it.
    whole = pair.backend.environment()
    monkeypatch.setattr(pair.backend, "environment", lambda: {name: value for name, value in whole.items() if name != KEY})
    plan = pair.planned(kind="smoke", scenarios=[pp.A])
    assert plan["not_ready"] == {"reason": "key_missing", "sentence": f"This plan is not ready: the key {KEY} was not found. {SET_IT}",
                                 "next": f"poisson approve {plan['name']}", "names": [KEY]}
    shown = approve(pair, plan["name"])
    assert shown.count(SET_IT) == 1 and f"next       poisson approve {plan['name']}" in shown, shown[-1500:]
    pair.start(plan["name"]).must_be_error(409, "refused", "not_ready")


@pytest.mark.parametrize("kind", ["smoke", "baseline"])
def test_a_plan_that_waited_for_a_key_is_ready_once_the_key_is_there_and_runs(pair: Any, kind: str) -> None:
    measured(pair)
    without_key(pair)
    plan = pair.planned(kind=kind)
    assert plan["not_ready"]["reason"] == "key_missing"
    with_key(pair)
    now = read(pair, plan["name"])
    assert now["ready"] is True and now["not_ready"] is None
    assert [(key["name"], key["found"], key["where"]) for key in now["keys"] if key["name"] == KEY] == [(KEY, True, "shell")]
    same(plan, now)
    runs(pair, plan)


def test_a_key_put_in_the_folders_env_file_says_the_line_it_is_read_from(pair: Any) -> None:
    without_key(pair)
    plan = pair.planned(kind="smoke", scenarios=[pp.A])
    file = Path(pair.folder) / ".env"
    before = file.read_text(encoding="utf-8").splitlines() if file.is_file() else []
    file.write_text("\n".join([*before, f"{KEY}={pair.keys[KEY]}"]) + "\n", encoding="utf-8")
    now = read(pair, plan["name"])
    line = f"{KEY} is read from .env, line {len(before) + 1}."
    assert now["ready"] is True and now["says"].count(line) == 1 and line not in plan["says"]
    assert now["says"] == [*plan["says"], line]


def test_a_plan_that_waits_for_both_names_the_key_once_the_package_is_there(pair: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    without_key(pair)
    installed(monkeypatch)
    plan = pair.planned(kind="smoke", scenarios=[pp.A])
    assert plan["not_ready"]["reason"] == "capture_missing"
    assert plan["not_ready"]["next"] == s.install_command(OPENAI)
    installed(monkeypatch, "openai")
    now = read(pair, plan["name"])
    assert now["ready"] is False and now["not_ready"]["reason"] == "key_missing" and SET_IT in now["not_ready"]["sentence"]
    with_key(pair)
    assert read(pair, plan["name"])["ready"] is True


# ------------------------------------------------------------------ what was agreed to

def test_a_plan_over_its_cap_says_so_once_its_key_is_there(pair: Any) -> None:
    measured(pair)
    without_key(pair)
    plan = pair.planned(kind="baseline", cap_usd="0.000001")
    assert plan["not_ready"]["reason"] == "key_missing"
    with_key(pair)
    now = read(pair, plan["name"])
    assert now["ready"] is False and now["not_ready"]["reason"] == "over_cap", now["not_ready"]
    assert now["not_ready"]["next"] == f"poisson approve {plan['name']} --cap <amount>"
    pair.start(plan["name"]).must_be_error(409, "refused", "over_cap")


def test_a_cap_that_cannot_hold_one_call_is_still_said(pair: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    installed(monkeypatch)
    plan = pair.planned(kind="smoke", scenarios=[pp.A], cap_usd="0.000001")
    assert plan["not_ready"]["reason"] == "capture_missing"
    installed(monkeypatch, "openai")
    now, fresh = read(pair, plan["name"]), pair.planned(kind="smoke", scenarios=[pp.A], cap_usd="0.000001")
    assert now["not_ready"]["reason"] == fresh["not_ready"]["reason"] == "cap_under_hold"
    assert now["not_ready"]["sentence"] == fresh["not_ready"]["sentence"]


def test_a_file_changed_since_the_plan_starts_nothing(pair: Any) -> None:
    without_key(pair)
    plan = pair.planned(kind="smoke", scenarios=[pp.A])
    with_key(pair)
    file = Path(pair.folder) / "poisson.toml"
    file.write_text(file.read_text(encoding="utf-8") + "\n# another file\n", encoding="utf-8")
    pair.start(plan["name"]).must_be_error(409, "refused", "setup_changed")
    assert not pair.sweeps(dry=False)


# ------------------------------------------------------------------ every check a new plan gets

def package(world: Any, monkeypatch: pytest.MonkeyPatch) -> str:
    installed(monkeypatch)
    return "capture_missing"


def unaccepted(world: Any, monkeypatch: pytest.MonkeyPatch) -> str:
    file = Path(world.folder) / "poisson.toml"
    file.write_text(file.read_text(encoding="utf-8") + "\n# another file\n", encoding="utf-8")
    return "setup_unaccepted"


def another_accepted(world: Any, monkeypatch: pytest.MonkeyPatch) -> str:
    world.relay(replicates=3)
    return "setup_changed"


def hosts(world: Any, monkeypatch: pytest.MonkeyPatch) -> str:
    lab_hosts.forget(world.home, world.folder)
    return "hosts_unagreed"


def nothing_reads_the_address(world: Any, monkeypatch: pytest.MonkeyPatch) -> str:
    from poisson_labs.server import _runs

    monkeypatch.setattr(_runs, "cannot_record", lambda folder, recorded: ("It cannot be recorded.", {"cite": None, "why": "planted"}))
    return "cannot_record"


def prove_gone(world: Any, monkeypatch: pytest.MonkeyPatch) -> str:
    world.hide_prove()
    return "tool_missing"


CHANGES = [package, unaccepted, another_accepted, nothing_reads_the_address]


# Two of these a plan that was ready leaves to its job, which says them itself: an agreement that was
# taken back (`tests/server_review/test_sr_hosts_keys.py`) and a Prove that cannot be read
# (`tests/f11_runs/test_f11_runs_file.py`).
@pytest.mark.parametrize("change, waited", [(hosts, True), (prove_gone, True), *((one, waited) for one in CHANGES for waited in (True, False))])
def test_a_plan_is_never_ready_where_a_start_is_refused(pair: Any, monkeypatch: pytest.MonkeyPatch, change: Any, waited: bool) -> None:
    """A plan that was ready, and one whose key came back, are asked every check of a new plan: what
    changed since is said when the plan is read, and it starts nothing."""
    measured(pair)
    if waited:
        without_key(pair)
    plan = pair.planned(kind="baseline")
    assert plan["ready"] is not waited, plan["not_ready"]
    with_key(pair)
    kept, paid = on_disk(pair, plan["name"]), len(pair.sweeps(dry=False))
    reason = change(pair, monkeypatch)
    for now in (read(pair, plan["name"]), listed(pair, plan["name"])):
        assert now["ready"] is False and now["not_ready"]["reason"] == reason, now["not_ready"]
        assert now["not_ready"]["sentence"], now["not_ready"]
        same(plan, now)
    refused = pair.start(plan["name"])
    assert refused.status == 409 and refused.json["reason"] in ("not_ready", "setup_changed"), refused.json
    assert on_disk(pair, plan["name"]) == kept and len(pair.sweeps(dry=False)) == paid
    if reason not in ("setup_changed", "tool_missing"):
        fresh = pair.planned(kind="baseline")
        assert fresh["not_ready"]["reason"] == reason, "a new plan says another thing"


def test_a_ready_plan_whose_key_is_taken_away_waits_for_it(pair: Any) -> None:
    plan = pair.planned(kind="smoke", scenarios=[pp.A])
    without_key(pair)
    now = read(pair, plan["name"])
    assert plan["ready"] is True and now["ready"] is False and now["not_ready"]["reason"] == "key_missing"
    with_key(pair)
    assert read(pair, plan["name"])["ready"] is True


def test_approve_of_a_plan_whose_file_was_accepted_anew_asks_nothing(pair: Any) -> None:
    plan = pair.planned(kind="smoke", scenarios=[pp.A])
    pair.relay(replicates=3)
    shown = approve(pair, plan["name"])
    assert "not ready  poisson.toml changed after this plan was made" in shown and "[y/n]" not in shown, shown[-1500:]


def test_a_plan_another_replaced_and_one_not_waiting_for_these_stay_as_they_are(pair: Any) -> None:
    unmeasured = pair.planned(kind="baseline")
    assert unmeasured["not_ready"]["reason"] == "not_measured"
    without_key(pair)
    old = pair.planned(kind="smoke", scenarios=[pp.A])
    pair.api.post(f"/plans/{old['name']}/revise", {"cap_usd": "0.50"}).must_be(201)
    with_key(pair)
    pp.smoke(pair, pp.A, pp.B)
    assert read(pair, unmeasured["name"])["not_ready"] == unmeasured["not_ready"], "its price would have to be worked out"
    assert read(pair, old["name"])["not_ready"] == old["not_ready"]
    pair.start(old["name"]).must_be_error(409, "refused", "replaced")
