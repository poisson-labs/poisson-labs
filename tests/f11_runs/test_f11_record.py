"""Recording, replaying and the cap, through jobs. F11.37 to F11.41, F11.48, F11.50, F11.51, F11.53,
F11.55, F11.57, F11.61 to F11.64, F11.68.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

import f11_format as fmt
import f11_support as s
import f11_system as system
from f0_support import digests
from f11_hosts import OPENAI_USAGE

pytestmark = pytest.mark.server

ONE = ["order-status"]
RECORDS_LINE = "and records it, so it can be replayed at $0"
FIX_LINE = "Let this client read its address from the environment."
REPLY_MARK = "PLANTED-REPLY-TEXT-7e"
EXTRAS = s.STANDINS / "extras"


def call_cost() -> Decimal:
    return fmt.cost(s.price_row(system.MODEL), OPENAI_USAGE)


def recorded(world: Any, scenarios: Any = ONE, **body: Any) -> dict:
    world.baseline(scenarios=list(scenarios))
    _, job = world.compare(scenarios=list(scenarios), record=True, **body)
    assert job["status"] == "done", world.log(job["name"])
    return job


# ---------------------------------------------------------------- F11.38, F11.50: the cap

@pytest.mark.parametrize("record", (False, True))
def test_f11_50_a_job_is_stopped_at_its_cap_by_the_gateway(world: Any, record: bool, monkeypatch: pytest.MonkeyPatch) -> None:
    """F11.50, F11.38 (with OT31 and F0.59): a live run, recorded or not, sends every
    model call through the gateway; when the tally reaches the cap the job ends `stopped`,
    `stop_reason: "cap"`, with no verdict; the provider receives no request after it; what
    finished is kept; `progress.spent_usd` is the tally. No document of Prove's names the stop.
    (The agent's model is one with no known maximum output, so its calls leave under a cap of
    twelve calls' cost.)"""
    s.no_known_maximum(monkeypatch)
    world.baseline(scenarios=["order-status", "sc-costly"])
    since = world.provider.count()
    world.provider.usage = lambda got: {"prompt_tokens": 10000, "completion_tokens": 2000, "total_tokens": 12000}
    cap = call_cost() * 12                                   # the estimate, from the baseline's conversations: not over it
    plan = world.planned(kind="compare", scenarios=["order-status", "sc-costly"], cap_usd=str(cap), record=record)
    assert Decimal(plan["estimate_usd"]) == cap
    job = world.wait(world.start(plan["name"]).must_be(202).json["name"])
    assert (job["status"], job["stop_reason"], job["result"]) == ("stopped", "cap", None), world.log(job["name"])
    assert world.provider.count() == since + 2, "a call left after the cap was reached"
    lines = world.ledger(job["name"])
    tally = s.money_sum([line["cost_usd"] for line in lines])
    assert len(lines) == 2 and tally == call_cost() * 20 >= cap, "each call now costs ten times what the estimate knew"
    assert Decimal(job["progress"]["spent_usd"]) == tally and fmt.is_money(job["progress"]["spent_usd"])
    folder = world.job_folder(job["name"])
    assert not (folder / "diff.json").exists() and not (folder / "sweep.json").exists()
    served = world.comparison(job["name"])
    assert (served["verdict"], served["sentence"], served["stopped"], served["prove"]) == (None, None, "cap", None)
    assert not world.commands("diff"), "Prove's diff was run on a job the cap stopped"
    assert not any("stopped_by" in p.read_text(encoding="utf-8") for p in (world.tools.folder / "printed").glob("*-sweep.txt"))
    arm_run = world.prove_runs(job["name"])[-1]
    kept = [r for r in world.stored(arm_run) if r["outcome"] is not None]
    assert kept and all(r["config"]["scenario"] == "order-status" for r in kept), "what had finished was not kept"
    if record:
        assert {fmt.read_tape(p)[0]["scenario"] for p in world.tapes(job["name"])["new"]} <= {"order-status"}
    else:
        assert world.tapes(job["name"]) in ({}, {"new": []}), "a run that is not recorded wrote a tape"


def test_f11_38_nothing_records_without_a_started_plan(world: Any) -> None:
    """F11.38: recording is off unless the plan asks, is planned and approved like any
    run, and nothing records before the plan is started. The plan says so in one line."""
    world.baseline(scenarios=ONE)
    since = world.provider.count()
    asked = world.planned(kind="compare", scenarios=ONE, record=True)
    plain = world.planned(kind="compare", scenarios=ONE)
    assert fmt.holds(asked, RECORDS_LINE) and not fmt.holds(plain, RECORDS_LINE)
    assert world.provider.count() == since and not list(world.home.rglob("*.jsonl.gz"))
    job = world.wait(world.start(plain["name"]).must_be(202).json["name"])
    assert job["status"] == "done" and not list(world.home.rglob("*.jsonl.gz")), "a job recorded without being asked"
    job = world.wait(world.start(asked["name"]).must_be(202).json["name"])
    assert job["status"] == "done" and len(world.tapes(job["name"])["new"]) == 2


# ---------------------------------------------------------------- F11.51: a call that cannot be priced

def test_f11_51_a_plan_whose_model_the_table_lacks_is_not_ready(worlds: Any) -> None:
    """F11.51: a plan whose model the price table does not hold is not
    ready, `cannot_price`, naming the model as data and the table's version; no job starts."""
    world = worlds(system_options={"model": system.UNPRICED_MODEL})
    plan = world.planned(kind="baseline", scenarios=ONE)
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "cannot_price", plan["not_ready"]
    assert fmt.holds(plan["not_ready"], system.UNPRICED_MODEL) and fmt.holds(plan["not_ready"], s.lab_version())
    world.start(plan["name"]).must_be_error(409, "refused", "not_ready")
    assert world.provider.count() == 0


def test_f11_51_a_call_that_cannot_be_priced_during_a_run_fails_the_job(world: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """F11.51: an answer with no usage during a run is not `cannot_price` and never fails the job;
    it is counted at its worst case, never at $0. The system's calls name no output limit and its
    model is one with no known maximum output, so each reserves all that is left of the plan's
    cap, and the first such answer spends the cap: the job ends `stopped`, `stop_reason: "cap"`.
    A model the table has no row for is still `cannot_price` (the test above)."""
    s.no_known_maximum(monkeypatch)
    plan = world.planned(kind="baseline", scenarios=ONE)
    world.provider.usage = lambda got: None
    job = world.wait(world.start(plan["name"]).must_be(202).json["name"])
    assert (job["status"], job["stop_reason"]) == ("stopped", "cap"), world.log(job["name"])
    assert world.job_file(job["name"])["failed"] is None, world.job_file(job["name"])["failed"]
    lines = world.ledger(job["name"])
    assert lines and lines[0]["model"] == system.MODEL and Decimal(lines[0]["cost_usd"]) == Decimal(plan["cap_usd"]), lines
    assert s.money_sum([line["cost_usd"] for line in lines]) == Decimal(plan["cap_usd"]), "an answer with no usage was not counted at its worst case"


# ---------------------------------------------------------------- F11.37, F11.48: what can be recorded

def test_f11_37_a_client_on_a_fixed_address_cannot_be_recorded(worlds: Any) -> None:
    """F11.37: a system with a model client built on a fixed address is not ready,
    `cannot_record`, for a recording plan and for a replay plan, with the citation of the line
    and the one-line fix; the seam says the same."""
    world = worlds(system_options={"app": {"fixed_address": "https://llm.fixed.example/v1"}})
    for body in ({"kind": "baseline", "record": True, "scenarios": ONE}, {"kind": "compare", "arm": {"kind": "replay"}, "scenarios": ONE}):
        plan = world.planned(**body)
        assert plan["ready"] is False and plan["not_ready"]["reason"] == "cannot_record", plan["not_ready"]
        assert any(re.search(r"agent/app\.py:\d+", text) for text in fmt.strings(plan["not_ready"])), plan["not_ready"]
        assert fmt.holds(plan["not_ready"], FIX_LINE)
    assert s.recorder().can_record(world.folder) == (False, "cannot_record")


def test_f11_48_the_recorder_stands_behind_the_seam(world: Any, bench: Any) -> None:
    """F11.48: with F11 built the seam is never `None`; `can_record`
    answers from the repo alone, `(True, None)` for a system whose clients read their address
    from the environment, and starts nothing."""
    recorder = s.recorder()
    assert recorder is not None and callable(recorder.can_record) and callable(recorder.record)
    started: list[str] = []
    sys.addaudithook(lambda event, args: started.append(str(args[0])) if event == "subprocess.Popen" else None)
    received = (world.provider.count(), bench.provider.count())
    assert recorder.can_record(world.folder) == (True, None)
    assert recorder.can_record(bench.folder) == (True, None)
    assert started == [], f"can_record started {started}"
    assert (world.provider.count(), bench.provider.count()) == received


@pytest.mark.waits("F15's build: `poisson_labs.fix` (its tests are frozen on a stand-in recorder)")
def test_f11_48_f15s_three_fp_29_tests_pass_unchanged() -> None:
    """F11.48: with F11's recorder behind the seam, F15's three FP.29 tests pass unchanged. They
    are run here as they are frozen; they are red until F15 is built."""
    out = subprocess.run([sys.executable, "-m", "pytest", "tests/f15_fix/test_f15_job.py", "-k", "fp_29", "-q", "-p", "no:cacheprovider"],
                         cwd=str(s.REPO), capture_output=True, text=True, timeout=600)
    assert re.search(r"\b3 passed\b", out.stdout) and "failed" not in out.stdout, out.stdout[-600:]


def test_f11_68_each_process_has_its_own_token(bench: Any) -> None:
    """F11.68: the session's `environ` carries no provider's base address,
    so none carries another process's token: two children of one session each hold their own."""
    session = bench.record()
    assert set(dict(session.environ)) == {fmt.GATEWAY_VAR, fmt.MODE_VAR}
    assert not any("/p/" in str(value) for value in dict(session.environ).values())
    first = bench.sweep(session, ONE).held()[0]["env"]["OPENAI_BASE_URL"]
    second = bench.sweep(session, ["address-change"]).held()[0]["env"]["OPENAI_BASE_URL"]
    bench.close(session)
    assert first != second and first.rsplit("/p/", 1)[0] == second.rsplit("/p/", 1)[0]


# ---------------------------------------------------------------- F11.62: sealing and the manifest

@pytest.mark.parametrize("arm", (None, {"kind": "model", "model": system.CUSTOMER_MODEL}))
def test_f11_62_a_recording_is_sealed_when_its_job_ends(world: Any, arm: Any) -> None:
    """F11.62: after a recording job ends, each tape's header holds its
    Prove row's `outcome` and `t` and the fingerprint of its stored trace; `manifest.json` holds
    exactly the eighteen keys, `created_at` to the second with `Z`, and each tape's SHA-256 and
    size as sealed; no `corpus.jsonl.gz` is written. A model arm's recording carries the price row
    of the arm's model, the model its calls were made with, not the base model's."""
    job = recorded(world, ["order-status", "refund-partial"], **({"arm": arm} if arm else {}))
    side = world.job_folder(job["name"]) / "tapes" / "new"
    tapes = fmt.tapes_in(side)
    arm_run = world.prove_runs(job["name"])[-1]
    rows = {(r["config_hash"], r["seed"]): r for r in world.stored(arm_run)}
    assert len(tapes) == 4 == len(rows)
    for path in tapes:
        header, _ = fmt.read_tape(path)
        row = rows[(header["config_hash"], header["seed"])]
        assert (header["outcome"], header["t"]) == (row["outcome"], row["t"])
        assert header["fingerprint"] == fmt.fingerprint(s.spans(row)), "not the fingerprint of the stored trace"
    assert {fmt.read_tape(p)[0]["outcome"] for p in tapes} == {"resolved", "wrong_refund"}
    manifest = json.loads((side / "manifest.json").read_text(encoding="utf-8"))
    assert tuple(manifest) == fmt.MANIFEST_KEYS or set(manifest) == set(fmt.MANIFEST_KEYS), sorted(manifest)
    version = s.lab_version()
    assert (manifest["app"], manifest["fork_repo"], manifest["fork_commit"]) == (system.NAME, system.SYSTEM_ID, world.git("rev-parse", "HEAD"))
    assert (manifest["patches_sha256"], manifest["template_constants"], manifest["user_model"]) == (None, None, None)
    assert manifest["wrapper_version"] == manifest["harness_version"] == manifest["prices_version"] == version
    assert manifest["model"] == system.MODEL
    assert manifest["model_map"] == ({system.MODEL: arm["model"]} if arm else {})
    priced = arm["model"] if arm else system.MODEL          # a model arm's recording carries the arm's own row
    row = s.price_row(priced)
    assert tuple(sorted(manifest["price_row"])) == tuple(sorted(fmt.PRICE_ROW_KEYS))
    assert (manifest["price_row"]["provider"], manifest["price_row"]["model"]) == (row["provider"], priced)
    for key in ("input_usd_per_mtok", "output_usd_per_mtok"):
        assert fmt.is_money(manifest["price_row"][key]) and Decimal(manifest["price_row"][key]) == Decimal(str(row[key]))
    assert manifest["prove_run_ids"] == [arm_run] and manifest["run_salt"] == world.manifest(arm_run)["run_salt"]
    assert manifest["run"] == job["name"] and re.fullmatch(r"\d{4}-\d{2}-\d{2}", manifest["pinned_date"])
    assert fmt.SECOND.fullmatch(manifest["created_at"]), manifest["created_at"]
    assert manifest["tapes"] == [{"file": p.name, "sha256": fmt.sha256(p), "bytes": p.stat().st_size} for p in tapes]
    assert sorted(p.name for p in side.iterdir()) == sorted([*(p.name for p in tapes), "manifest.json"]), "something else was written beside the tapes"
    if arm:
        assert {g.json["model"] for g in world.provider.got[-4:]} == {arm["model"]}, "the arm's model was not applied to the agent's requests"
        assert {n["env"][system.MODEL_ENV] for n in world.seen()[-4:]} == {arm["model"]}, "the rollout did not set the model variable to the arm's model"
        for path in tapes:                                   # F11.60: the swap is applied before the key
            for e in fmt.read_tape(path)[1]:
                body = fmt.unb64(e["request_body"])
                assert json.loads(body)["model"] == arm["model"]
                assert e["key"] == fmt.request_key(e["namespace"], e["method"], e["path"], body)


# ---------------------------------------------------------------- F11.61, F11.63: a replay job

def test_f11_61_a_replay_that_misses_ends_the_job_failed_with_the_count(world: Any) -> None:
    """F11.61, F11.33: with a prompt changed since the recording, the replay job ends `failed`,
    reason `tape_miss`, with the count; each missed conversation is counted in
    `failed_not_agent`; the provider receives nothing."""
    job = recorded(world)
    world.relay(app={"prompt": "You are a different agent now."})
    since = world.provider.count()
    plan = world.planned(kind="compare", arm={"kind": "replay"}, recording=job["name"], scenarios=ONE)
    assert plan["ready"] is True, plan["not_ready"]
    replay = world.wait(world.start(plan["name"]).must_be(202).json["name"])
    assert (replay["status"], replay["stop_reason"]) == ("failed", None), world.log(replay["name"])
    assert world.job_file(replay["name"])["failed"] == {"reason": "tape_miss", "count": 2}
    assert replay["progress"]["failed_not_agent"] == 2
    report = world.file(replay["name"], "replay.json")
    assert [(m["side"], m["ordinal"], m["namespace"]) for m in report["misses"]] == [("new", 0, "agent")] * 2
    assert world.provider.count() == since
    world.api.get(f"/comparisons/{replay['name']}").must_be_error(404, "not_found")


def test_f11_61_a_changed_scenario_id_is_no_recording_and_a_changed_cap_still_replays(world: Any) -> None:
    """F11.61: with the setup changed in its cap, a citation, a comment
    and its key order, the recording still serves the plan and the replay has zero misses; with
    a scenario's id changed, the plan is not ready, `no_recording`."""
    job = recorded(world)
    world.relay(cap=9.5, cited="cs-agents:agent/app.py:99", comment="A comment that reaches no request.", reverse=True)
    for path in world.tapes(job["name"])["new"]:              # the fingerprint chooses no tape
        header, exchanges = fmt.read_tape(path)
        fmt.write_tape(path, {**header, "fingerprint": "0" * 64}, exchanges)
    plan = world.planned(kind="compare", arm={"kind": "replay"}, recording=job["name"], scenarios=ONE, cap_usd="9.50")
    assert plan["ready"] is True, plan["not_ready"]
    replay = world.wait(world.start(plan["name"]).must_be(202).json["name"])
    assert replay["status"] == "done", world.log(replay["name"])
    assert world.file(replay["name"], "replay.json")["misses"] == []
    scenarios = [{"id": "order-state" if sid == "order-status" else sid, "input": system.INPUTS[sid]} for sid in system.SCENARIOS]
    world.relay(scenarios=scenarios)
    renamed = world.planned(kind="compare", arm={"kind": "replay"}, recording=job["name"], scenarios=["order-state"])
    assert renamed["ready"] is False and renamed["not_ready"]["reason"] in ("no_recording", "no_baseline", "baseline_differs"), renamed["not_ready"]


def test_f11_63_a_trace_that_changed_shape_is_reported_and_fails_nothing(world: Any) -> None:
    """F11.63: a replay whose conversations' traces differ in shape from
    their tapes' fingerprints, with every request on tape, ends as it would have, and
    `replay.json`'s `unfaithful` is the count that differ."""
    job = recorded(world)
    world.relay(scenarios=[{"id": sid, "input": system.INPUTS[sid] + ("; tool update_address" if sid == "order-status" else "")} for sid in system.SCENARIOS])
    plan = world.planned(kind="compare", arm={"kind": "replay"}, recording=job["name"], scenarios=ONE)
    replay = world.wait(world.start(plan["name"]).must_be(202).json["name"])
    assert replay["status"] == "done", world.log(replay["name"])
    report = world.file(replay["name"], "replay.json")
    assert (report["misses"], report["unconsumed"], report["unfaithful"]) == ([], [], 2)
    assert world.job_file(replay["name"])["failed"] is None


# ---------------------------------------------------------------- F11.39 to F11.41, F11.53, F11.57

def test_f11_39_a_tapes_text_is_nowhere_but_the_tape(world: Any) -> None:
    """F11.39: no tape, and no text from one, is in any call's answer, or in any file outside
    the job's own tapes."""
    world.provider.say = lambda got: f"reply to: {REPLY_MARK}"
    job = recorded(world)
    name = job["name"]
    assert any(REPLY_MARK.encode() in fmt.tape_bytes(p) for p in world.tapes(name)["new"]), "the tape does not hold the conversation's text"
    answers = [world.job(name), world.comparison(name), world.log(name), world.api.items(f"/systems/{world.sys}/runs"),
               world.api.items(f"/systems/{world.sys}/plans"), world.api.items(f"/comparisons/{name}/rows"),
               world.api.items("/jobs", query={"system": world.sys})]
    assert not fmt.holds(answers, REPLY_MARK) and not fmt.holds(answers, ".jsonl.gz")
    tapes = world.job_folder(name) / "tapes"
    for path, raw in world.kept([world.home]).items():
        if not Path(path).is_relative_to(tapes):
            assert REPLY_MARK.encode() not in raw, f"{path} holds a tape's text"
    assert not [p for p in world.folder.rglob("*") if p.is_file() and ".git" not in p.parts and REPLY_MARK.encode() in p.read_bytes()]
    assert not list(world.folder.rglob("*.jsonl.gz")), "a tape was written into the repo"


def test_f11_40_no_keys_value_is_kept_anywhere(world: Any) -> None:
    """F11.40, F11.53: no key's value is in any file under the lab's home, in any log line or in
    any document; no tape, manifest, ledger line, log line or document holds the folder's path;
    every row's and manifest's `fork_repo` is the setup's `[system] id`."""
    job = recorded(world, ["order-status", "refund-simple"])
    for path, raw in world.kept().items():
        for key in world.keys.values():
            assert key.encode() not in raw, f"{path} holds a key's value"
        if Path(path).name not in ("rollout.py", "job.json") and "/systems/" not in path and "/plans/" not in path:
            assert str(world.folder).encode() not in raw, f"{path} holds the folder's path"
    said = [world.log(job["name"]), world.job(job["name"]), world.comparison(job["name"])]
    for key in world.keys.values():
        assert not fmt.holds(said, key)
    assert not fmt.holds([world.log(job["name"]), world.comparison(job["name"])], str(world.folder))
    rows = world.stored(world.prove_runs(job["name"])[-1])
    assert {r["meta"]["lab"]["fork_repo"] for r in rows} == {system.SYSTEM_ID}
    assert world.file(job["name"], "tapes/new/manifest.json")["fork_repo"] == system.SYSTEM_ID


def test_f11_41_a_job_changes_nothing_of_the_persons_folder_but_the_store_and_the_labs_own(world: Any) -> None:
    """F11.41, F11.36: across every kind of job, the only paths changed in the person's folder
    are the Prove store and `.poisson/`; `.env` and the person's files are as they were."""
    skip = ("/.git/", "/.poisson/", "/prove-runs/")
    before = digests(world.folder, skip=skip)
    env_file = (world.folder / ".env").read_bytes()
    world.baseline(scenarios=ONE)
    _, rec = world.compare(scenarios=ONE, record=True)
    for body in ({"arm": {"kind": "replay"}, "recording": rec["name"]}, {"arm": {"kind": "ref", "ref": "HEAD"}},
                 {"arm": {"kind": "model", "model": system.CUSTOMER_MODEL}}):
        _, job = world.compare(scenarios=ONE, **body)
        assert job["status"] == "done", (body, world.log(job["name"]))
    assert digests(world.folder, skip=skip) == before
    assert (world.folder / ".env").read_bytes() == env_file


def test_f11_57_the_jobs_log_names_a_host_the_guard_refused(worlds: Any) -> None:
    """F11.57: a conversation that called a host no row names is
    counted in `failed_not_agent`, the job's log names the host as data, and a recording keeps
    no tape of it.

    A paid job whose setup names a `[capture] instrument` stops when its first conversation
    called the agent's model and captured no step of the agent. So the second scenario's input
    ends with a tool step, `tool lookup_order`, and the agent's step is captured."""
    world = worlds(system_options={"scenarios": [{"id": "order-status", "input": "ask Where is order 7?; escape"},
                                                  {"id": "address-change", "input": "ask Please change my address; tool lookup_order"}]})
    plan = world.planned(kind="baseline", scenarios=["order-status", "address-change"], record=True)
    job = world.wait(world.start(plan["name"]).must_be(202).json["name"])
    assert job["progress"]["failed_not_agent"] == 2, job["progress"]
    assert any(system.ESCAPE_HOST in line for line in world.log(job["name"])), world.log(job["name"])
    assert {fmt.read_tape(p)[0]["scenario"] for p in world.tapes(job["name"])["new"]} == {"address-change"}


def test_f11_31_the_log_says_a_recording_was_dropped(world: Any) -> None:
    """F11.31: a tape that would hold a key's value is deleted, and the job's log
    says a recording was dropped; the key is in no line."""
    key = world.keys[system.KEY_ENV]
    world.provider.say = lambda got: f"your key is {key}"
    plan = world.planned(kind="baseline", scenarios=ONE, record=True)
    job = world.wait(world.start(plan["name"]).must_be(202).json["name"])
    assert world.tapes(job["name"]).get("new", []) == []
    log = world.log(job["name"])
    assert any("dropped" in line for line in log), log
    assert not fmt.holds(log, key)


# ---------------------------------------------------------------- F11.55: the setup file

def test_f11_55_a_setup_with_a_cloud_table_runs(worlds: Any) -> None:
    """F11.55: a `poisson.toml` holding the lab's `[cloud]` table is planned and run."""
    world = worlds(system_options={"extra": '[cloud]\nsend = false\n'})
    assert world.baseline(scenarios=ONE)["status"] == "done"


@pytest.mark.parametrize("options, named", [
    ({"extra": '[billing]\nplan = "free"\n'}, "billing"),
    ({"system_id": None}, "id"),
    ({"rules": [{"outcome": "resolved", "when": "metric", "adapter": "trulens", "metric": "m:M", "model": "gpt-4.1", "cut": 0.5, "below": True}]}, "trulens"),
    ({"conversation": {"turn_target": "agent.app:turn", "horizon": 2, "simuser_model": system.CUSTOMER_MODEL_ANTHROPIC}, "t_unit": "turns", "horizon": 2,
      "scenarios": [{"id": "order-status", "input": "Hello", "persona": "A shopper.", "goal": "Help."}], "hosts": "no-anthropic"}, "anthropic"),
])
def test_f11_55_a_file_the_loader_refuses_is_a_plan_that_is_not_ready(worlds: Any, options: dict, named: str) -> None:
    """F11.55, F11.64: a setup the loader refuses, a metric rule
    naming another adapter, or a setup with no host row for the customer's provider, makes the
    plan not ready, `setup_invalid`, with a sentence that names what is wrong; no job starts."""
    if options.get("hosts") == "no-anthropic":
        options = {**options, "hosts": [{"name": "openai", "url": "http://127.0.0.1:9/openai", "location": "header",
                                         "field": "Authorization", "format": "Bearer {key}", "env": system.KEY_ENV}]}
    world = worlds(system_options=options)
    plan = world.planned(kind="baseline", scenarios=ONE)
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "setup_invalid", plan["not_ready"]
    assert fmt.holds(plan["not_ready"], named), plan["not_ready"]
    world.start(plan["name"]).must_be_error(409, "refused", "not_ready")
    assert not world.sweeps(dry=False) and world.provider.count() == 0


# ---------------------------------------------------------------- F11.64: the metric adapter

def metric(adapter: str = "deepeval", model: str = system.CUSTOMER_MODEL, cut: float = 0.5, below: bool = True) -> dict:
    return {"outcome": "wrong_refund", "when": "metric", "adapter": adapter, "metric": "agent.metrics:Scored", "model": model,
            "cut": cut, "below": below}


@pytest.mark.parametrize("adapter", ("deepeval", "ragas"))
def test_f11_64_a_metric_rule_whose_extra_is_absent_is_not_ready(worlds: Any, adapter: str) -> None:
    """F11.64: a `metric` rule whose extra is not installed makes the
    plan not ready, `metric_adapter_missing`, naming the extra as data; it never reads as a
    rule that did not match."""
    world = worlds(system_options={"rules": [metric(adapter), *system.default_rules()]})
    plan = world.planned(kind="baseline", scenarios=ONE)
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "metric_adapter_missing", plan["not_ready"]
    assert fmt.holds(plan["not_ready"], adapter)
    world.start(plan["name"]).must_be_error(409, "refused", "not_ready")


def test_f11_64_a_judge_model_the_table_lacks_cannot_be_priced(worlds: Any, monkeypatch: Any) -> None:
    """F11.64: with the extra there, a judge model the price table does not hold is
    `cannot_price`."""
    monkeypatch.syspath_prepend(str(EXTRAS))
    world = worlds(system_options={"rules": [metric(model=system.UNPRICED_MODEL), *system.default_rules()]})
    plan = world.planned(kind="baseline", scenarios=ONE)
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "cannot_price", plan["not_ready"]
    assert fmt.holds(plan["not_ready"], system.UNPRICED_MODEL)


JUDGE_ASK = "Score this answer from 0 to 1: "


def judged(benches: Any, says: str, mode: str = "record") -> tuple[Any, Any]:
    """One conversation judged by a `metric` rule through the stand-in of deepeval's interface:
    the judge's model is the stand-in provider, which answers `says`."""
    bench = benches(rules=[metric(), *system.default_rules()], scenarios=[{"id": "order-status", "input": "ask Where is order 7?"}])
    bench.provider.say = lambda got: says if JUDGE_ASK in got.body.decode() else "reply to: fine"
    session = bench.gateway(mode)
    found = str(Path(s.lab().__file__).resolve().parents[1])
    ran = bench.sweep(session, ONE, env={"PYTHONPATH": ":".join([str(s.SITE), str(EXTRAS), found])})
    bench.close(session)
    return bench, ran


@pytest.mark.unit
def test_f11_64_a_metric_is_judged_through_the_gateways_judge_namespace(benches: Any) -> None:
    """F11.64: a `metric` rule naming `deepeval` is judged through `/p/<proc>/judge/v1`
    with the placeholder as its key: the judge's call reaches the provider with the row's own
    key, is priced and ledgered, and is on the tape under `judge`. Past the cut, it matches."""
    bench, ran = judged(benches, "0.2")
    assert ran.outcomes == {("order-status", 0): "wrong_refund"}, (ran.rows, ran.stderr)
    [judge] = [g for g in bench.provider.got if JUDGE_ASK in g.body.decode()]
    assert judge.json["model"] == system.CUSTOMER_MODEL
    assert judge.headers["authorization"] == f"Bearer {bench.keys[system.KEY_ENV]}"
    assert fmt.PLACEHOLDER.encode() not in judge.everything()
    assert [line["namespace"] for line in bench.ledger()] == ["agent", "judge"]
    assert Decimal(bench.ledger()[1]["cost_usd"]) == fmt.cost(s.price_row(system.CUSTOMER_MODEL), OPENAI_USAGE)
    assert [e["namespace"] for e in bench.tape("order-status")[1]] == ["agent", "judge"]
    [judgement] = ran.lab_meta("order-status")["judgements"]
    assert judgement["score"] == 0.2 and judgement["model"] == system.CUSTOMER_MODEL


@pytest.mark.unit
def test_f11_65_a_metric_at_exactly_the_cut_does_not_match(benches: Any) -> None:
    """F11.65: a metric rule matches strictly past its cut; a score equal to the cut does not."""
    _, ran = judged(benches, "0.5", mode="live")
    assert ran.outcomes == {("order-status", 0): "resolved"}, (ran.rows, ran.stderr)


@pytest.mark.unit
def test_f11_64_a_metric_with_no_score_errors_the_row(benches: Any) -> None:
    """F11.64: a metric that gives no score is a judge fault: the row is errored, never an
    outcome."""
    _, ran = judged(benches, "no score at all", mode="live")
    [row] = ran.rows
    assert row["outcome"] is None and row["error"], row
