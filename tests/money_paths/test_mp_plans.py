"""The money paths through a plan and its job, end to end on this machine.

A world (`tests/f11_runs/f11_world.py`) serves the lab over a system whose model and tool hosts
are loopback stand-ins and whose Prove is F11's stand-in: every conversation really passes the
lab's gateway, and nothing calls a model or spends.

- MPT.20: a revise takes the setup file's lowered cap.
- MPT.21: a `"0"` cap ends the job stopped at the cap, with nothing sent.
- MPT.22, MPT.23: every live plan lists the hosts its run calls; plain http leaves this machine
  for no host.
- MPT.24: a plan with a tool host says the cap counts model calls only.
- MPT.25: a measure that met a model with no price is not ready, `cannot_price`.
- MPT.26: O24 refuses a plan whose setup file changed since it was made.
- MPT.27: the job's Prove holds no key's value.
- MPT.29: a job closed under it by a server stop has spent its ledger's sum.
- MPT.30: a run's cost is the gateway's spend.
- MPT.31: a plan made while a job of the system runs reads the lines it has written.
- MPT.32: Prove starts with SIGINT at its default, whatever the lab inherited.
- MPT.33: the simulated customer's client makes no retry of its own.
- MPT.34: a `poisson` command a test starts holds no provider key and its own state folder.
- MPT.35: a model arm on another provider is checked for that provider's key.
"""

from __future__ import annotations

import json
import os
import signal
import sys
import time
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

import f11_system as system
import measured as measure
import pp_support as pp

CAP_LINE = "The cap counts model calls; your agent's own tool hosts are not counted."
SETUP_CHANGED = "poisson.toml changed after this plan was made, so it is not the plan you approved. Plan again."
SHAPED = ("_KEY", "_TOKEN", "_SECRET", "_PASSWORD")


def plans(world: Any) -> str:
    return f"/systems/{world.sys}/plans"


def jobs_of(world: Any) -> list[str]:
    return pp.started_jobs(world)


def spent(job: dict) -> Decimal | None:
    held = (job.get("progress") or {}).get("spent_usd")
    return None if held is None else Decimal(held)


def ledger_sum(world: Any, job: str) -> Decimal:
    total = Decimal(0)
    for line in world.ledger(job):
        for key in ("usd", "cost_usd", "spent_usd"):
            if line.get(key) is not None:
                total += Decimal(str(line[key]))
                break
    return total


def watch_prove(world: Any) -> Path:
    """Put a line before the world's Prove that writes what the process was started with: its
    SIGINT disposition and its environment. The values stay in the test's own folder."""
    out = world.tmp / "prove-started.jsonl"
    shim = world.tools.bin / "poisson-prove"
    text = shim.read_text(encoding="utf-8")
    probe = ("import json, os, signal, sys; "
             "h = signal.getsignal(signal.SIGINT); "
             "open(sys.argv[1], 'a').write(json.dumps({'sigint': 'ignored' if h == signal.SIG_IGN else 'default', "
             "'env': dict(os.environ)}) + chr(10))")
    head, _, tail = text.partition("\n")
    shim.write_text(f"{head}\n\"{sys.executable}\" -c \"{probe}\" \"{out}\"\n{tail}", encoding="utf-8")
    return out


def started(out: Path) -> list[dict]:
    return [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines() if line.strip()] if out.is_file() else []


# ---- the cap

def test_mpt_20_a_revise_takes_the_setup_files_lowered_cap(worlds: Any) -> None:
    """MPT.20: a plan whose cap came from the setup file, revised after the file's `[cap] usd`
    was lowered, carries the lowered cap: a revise never keeps a cap the file no longer says."""
    world = worlds(system_options={"scenarios": pp.scenarios(pp.A), "cap": 5.0})
    plan = world.api.post(plans(world), {"where": "this_machine", "kind": "smoke"}).must_be(201).json
    assert Decimal(plan["cap_usd"]) == Decimal("5")
    world.relay(cap=1.0)
    revised = world.api.post(f"/plans/{plan['name']}/revise", {}).must_be(201).json
    assert Decimal(revised["cap_usd"]) == Decimal("1"), revised["cap_usd"]


def test_mpt_21_a_zero_cap_ends_the_job_stopped_at_the_cap_and_sends_nothing(worlds: Any) -> None:
    """MPT.21: a plan capped at `"0"` starts nothing that spends. With nothing known of the
    agent's output limit the plan is held back before it starts: a zero cap cannot hold one
    call (`cap_under_hold`), and no request reaches the provider. Where the agent's finished
    calls show a zero cap holds one (a limit of no tokens, held at no input), the plan starts; its first model
    call is refused at the gateway, which is the cap stop: the job ends `stopped`, `cap`,
    having spent `"0"`, and no request reached the provider."""
    world = worlds(system_options={"scenarios": pp.scenarios(pp.A)})
    held_back = world.planned(kind="smoke", cap_usd="0")
    assert held_back["ready"] is False and held_back["not_ready"]["reason"] == "cap_under_hold", held_back["not_ready"]
    assert world.start(held_back["name"]).status == 409
    with world.provider._lock:
        assert not list(world.provider.got)
    world.names_a_limit(0, held=0)
    plan = world.planned(kind="smoke", cap_usd="0")
    assert plan["ready"] is True, plan["not_ready"]
    job = pp.ended(world, plan)
    assert (job["status"], job.get("stop_reason")) == ("stopped", "cap"), (job, world.log(job["name"]))
    assert spent(job) == 0
    with world.provider._lock:
        assert not list(world.provider.got)


# ---- the hosts

def test_mpt_22_a_live_plan_lists_every_host_its_run_calls(worlds: Any) -> None:
    """MPT.22: every live plan carries `hosts`, in the setup file's order, each with its name, its
    address with no query or credential, and `for` `model` or `tool`."""
    world = worlds(system_options={"scenarios": pp.scenarios(pp.A)})
    plan = world.planned(kind="smoke")
    assert "hosts" in plan, sorted(plan)
    names = [(h["name"], h["for"]) for h in plan["hosts"]]
    assert names == [("openai", "model"), ("anthropic", "model"), ("orders", "tool")], plan["hosts"]
    for host in plan["hosts"]:
        assert "?" not in host["url"] and "@" not in host["url"].split("//", 1)[-1], host
    assert plan["hosts"][0]["url"] == world.provider.url() + "/openai"


def test_mpt_23_plain_http_to_another_machine_is_refused(worlds: Any) -> None:
    """MPT.23: a `[[hosts]]` row whose url is plain http to a host that is not this machine makes
    the setup invalid: no plan of it is ready, and the problem says to use https."""
    world = worlds(system_options={"scenarios": pp.scenarios(pp.A)})
    hosts = [{"name": "openai", "url": world.provider.url() + "/openai", "location": "header", "field": "Authorization",
              "format": "Bearer {key}", "env": system.KEY_ENV},
             {"name": "orders", "url": "http://orders.example.com/api", "location": "query", "field": "api_key",
              "format": "{key}", "env": system.ORDERS_ENV}]
    world.relay(hosts=hosts)
    answer = world.api.post(plans(world), {"where": "this_machine", "kind": "smoke", "cap_usd": "5.00"})
    text = json.dumps(answer.json, default=str)
    assert "[[hosts]] orders: plain http goes only to this machine; use https." in text, text[:2000]
    if answer.status == 201:
        assert answer.json["ready"] is False
    assert [job for job in jobs_of(world) if job != world.measuring] == []


def test_mpt_24_a_plan_with_a_tool_host_says_the_cap_counts_model_calls_only(worlds: Any) -> None:
    """MPT.24: a plan whose hosts hold a tool host says the cap counts model calls only, on the
    wire and in the lines the command line and the chat show."""
    from poisson_labs import setup_cli

    world = worlds(system_options={"scenarios": pp.scenarios(pp.A)})
    plan = world.planned(kind="smoke")
    assert CAP_LINE in json.dumps(plan, default=str), "the plan does not say what the cap counts"
    assert any(CAP_LINE in line for line in setup_cli.plan_lines(plan)), setup_cli.plan_lines(plan)


# ---- the measure

def test_mpt_25_a_measure_that_met_a_model_with_no_price_cannot_be_priced(worlds: Any) -> None:
    """MPT.25: the measuring conversations called a model the price table has no row for: the
    plan is not ready, `cannot_price`, naming the model, before any start."""
    world = worlds(system_options={"scenarios": pp.scenarios(pp.A)}, measured=True)
    measure.lay(home=world.home, store=world.tools.store, folder=world.folder, job=world.measuring, at=world.backend.clock(),
                usage=measure.FREE, agent_model=system.MODEL)
    file = world.job_folder(world.measuring) / "conversations.jsonl"
    held = [json.loads(line) for line in file.read_text(encoding="utf-8").splitlines() if line.strip()]
    for line in held:
        line["calls"].append({"namespace": "agent", "model": system.UNPRICED_MODEL, "usage": dict(measure.USAGE)})
    file.write_text("".join(json.dumps(line) + "\n" for line in held), encoding="utf-8")
    world.laid.add("held")
    world.backend.restart()
    plan = world.api.post(plans(world), {"where": "this_machine", "kind": "baseline", "cap_usd": "5.00"}).must_be(201).json
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "cannot_price", plan["not_ready"]
    assert system.UNPRICED_MODEL in json.dumps(plan["not_ready"], default=str)


# ---- the start

def test_mpt_26_the_start_refuses_a_plan_whose_setup_file_changed(worlds: Any) -> None:
    """MPT.26: O24 reads poisson.toml again; a file that differs from the one the plan was made
    from is refused, 409 `setup_changed`, with the words layer's sentence, and no job exists."""
    world = worlds(system_options={"scenarios": pp.scenarios(pp.A)})
    plan = world.planned(kind="smoke")
    assert plan["ready"] is True, plan["not_ready"]
    world.relay(commit=False, cap=4.0)
    answer = world.start(plan["name"])
    answer.must_be_error(409, "refused", "setup_changed")
    assert SETUP_CHANGED in json.dumps(answer.json, default=str)
    assert not (world.job_folder(plan["name"]) / "job.json").is_file()


def test_mpt_27_the_jobs_prove_holds_no_keys_value(worlds: Any) -> None:
    """MPT.27: the job's Prove is started with no provider key's value and no variable shaped
    like a key or a token: the gateway holds the keys."""
    world = worlds(system_options={"scenarios": pp.scenarios(pp.A)})
    out = watch_prove(world)
    pp.smoke(world)
    held = started(out)
    assert held, "Prove was not started"
    values = {value for value in world.keys.values() if value}
    for one in held:
        env = one["env"]
        assert not [name for name, value in env.items() if value in values], "a key's value reached Prove"
        assert not [name for name in env if name.endswith(SHAPED) or "API_KEY" in name], sorted(env)


# ---- the tally and the run's cost

def test_mpt_29_a_job_closed_under_a_server_stop_has_spent_its_ledgers_sum(worlds: Any) -> None:
    """MPT.29: a job the server found running when it started again (it stopped or crashed
    under it) is closed `failed` with `progress.spent_usd` the sum of its ledger, never null."""
    world = worlds(system_options={"scenarios": pp.scenarios(pp.A)})
    job = pp.smoke(world)
    name = job["name"]
    total = ledger_sum(world, name)
    assert total > 0, world.ledger(name)
    record = world.job_folder(name) / "job.json"
    doc = json.loads(record.read_text(encoding="utf-8"))
    doc["job"]["status"] = "running"
    for holder in (doc["job"], doc["job"].get("progress") or {}):
        holder.pop("spent_usd", None)
    record.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    world.backend.restart()
    after = world.job(name)
    assert after["status"] == "failed", after
    assert spent(after) == total, (after.get("progress"), str(total))


def test_mpt_30_a_runs_cost_is_the_gateways_spend(worlds: Any) -> None:
    """MPT.30: the run a job made says the job's `progress.spent_usd` as its cost on O29, never
    Prove's printed total nor "not priced"."""
    world = worlds(system_options={"scenarios": pp.scenarios(pp.A)})
    job = pp.smoke(world)
    assert spent(job) and spent(job) > 0, job.get("progress")
    runs = world.api.items(f"/systems/{world.sys}/runs")
    mine = [run for run in runs if str(run.get("name", "")).startswith(job["name"])]
    assert mine, runs
    for run in mine:
        assert run.get("cost_usd") is not None and Decimal(run["cost_usd"]) == spent(job), (run.get("cost_usd"), job["progress"])


def test_mpt_31_a_plan_made_while_a_job_runs_reads_its_finished_lines(worlds: Any) -> None:
    """MPT.31: a baseline planned while a smoke of the same system is still running, after its
    first conversation has finished, is measured by that conversation's line."""
    world = worlds(system_options={"scenarios": pp.scenarios(pp.A, pp.B)}, measured=False)
    world.how(delay_ms=4000)
    plan = world.planned(kind="smoke", scenarios=[pp.A, pp.B])
    name = world.start(plan["name"]).must_be(202).json["name"]
    try:
        deadline = time.monotonic() + 60
        while not pp.lines(world, name) and time.monotonic() < deadline:
            time.sleep(0.2)
        assert pp.lines(world, name), "no conversation finished"
        assert world.job(name)["status"] == "running"
        baseline = world.api.post(plans(world), {"where": "this_machine", "kind": "baseline", "cap_usd": "5.00",
                                                 "scenarios": [pp.A, pp.B]}).must_be(201).json
        first = pp.lines(world, name)[0]["scenario"]
        assert first not in baseline["measure"]["unmeasured"], baseline["measure"]
    finally:
        world.stop(name)
        world.wait(name, 60)


# ---- Prove's start and the customer's client

def test_mpt_32_prove_starts_with_sigint_at_its_default(worlds: Any) -> None:
    """MPT.32: the lab that starts Prove may itself ignore SIGINT (`poisson up` does, while it
    serves); Prove is started with SIGINT at its default all the same, so the stop reaches it."""
    world = worlds(system_options={"scenarios": pp.scenarios(pp.A)})
    out = watch_prove(world)
    held = signal.signal(signal.SIGINT, signal.SIG_IGN)
    try:
        pp.smoke(world)
    finally:
        signal.signal(signal.SIGINT, held)
    sweeps = [one for one in started(out)]
    assert sweeps, "Prove was not started"
    assert {one["sigint"] for one in sweeps} == {"default"}, [one["sigint"] for one in sweeps]


def test_mpt_33_the_simulated_customers_client_makes_no_retry(monkeypatch: pytest.MonkeyPatch) -> None:
    """MPT.33: the client the harness builds for the simulated customer is made with no retry of
    its own: one call, one answer, priced once."""
    import openai

    from poisson_labs.harness import simuser

    made: list[dict] = []

    class Client:
        def __init__(self, **kw: Any) -> None:
            made.append(kw)

    monkeypatch.setattr(openai, "OpenAI", Client)
    monkeypatch.setattr(simuser, "_ask_chat", lambda client, model, system_, transcript: "[DONE]")
    card = simuser.Card(id="refund", persona="in a hurry", goal="Get a refund.", facts={}, opening="alpha", max_turns=2,
                        expect={}, sha256="0" * 64)
    simuser.converse(card, lambda turn, message: "ok", user_base_url="http://127.0.0.1:9/v1", model="gpt-4.1-mini")
    assert made and all(kw.get("max_retries") == 0 for kw in made), made


# ---- the tests' own children

def test_mpt_34_a_child_of_a_test_holds_no_provider_key_and_its_own_state_folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """MPT.34: whatever the person running the tests has set, a `poisson` command a test starts
    holds no provider key and keeps its state in the test's own folder: no test can read a key
    and make a paid call."""
    import f0_support

    for name in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY"):
        monkeypatch.setenv(name, "not-a-key")
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "persons-state"))
    box = f0_support.Box(tmp_path / "box")
    assert not [name for name in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY") if name in box.env]
    assert Path(box.env["XDG_STATE_HOME"]).is_relative_to(tmp_path / "box"), box.env.get("XDG_STATE_HOME")


def test_mpt_35_a_model_arm_on_another_provider_needs_that_providers_key(worlds: Any) -> None:
    """MPT.35: a compare whose model arm runs on another provider's model is checked for
    that provider's key before any start: with it missing the plan is not ready, `key_missing`."""
    world = worlds(system_options={"scenarios": pp.scenarios(pp.A, pp.B)}, environ={system.ANTHROPIC_ENV: None})
    (world.tools.data / "keychain").unlink(missing_ok=True)       # and the keychain holds none
    pp.smoke(world, pp.A, pp.B)
    world.baseline()
    body = {"kind": "compare", "arm": {"kind": "model", "model": system.CUSTOMER_MODEL_ANTHROPIC}}
    plan = world.plan(**body).must_be(201).json
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "key_missing", plan["not_ready"]


# ---------------------------------------------------------------- MPT.36: a provider's key goes only to its own host

def _key_hosts(world: Any, where: str) -> list[dict]:
    """The setup's three `[[hosts]]` rows, one of them naming the openai provider's key variable
    where it does not belong: on the anthropic provider's row, or on the orders tool host."""
    url = world.provider.url()
    return [{"name": "openai", "url": url + "/openai", "location": "header", "field": "Authorization",
             "format": "Bearer {key}", "env": system.KEY_ENV},
            {"name": "anthropic", "url": url + "/anthropic", "location": "header", "field": "x-api-key",
             "format": "{key}", "env": system.KEY_ENV if where == "anthropic" else system.ANTHROPIC_ENV},
            {"name": "orders", "url": url + "/orders", "location": "query", "field": "api_key",
             "format": "{key}", "env": system.KEY_ENV if where == "orders" else system.ORDERS_ENV}]


@pytest.mark.parametrize("where", ["orders", "anthropic"])
def test_mpt_36_a_providers_key_goes_only_to_that_providers_own_host(worlds: Any, where: str) -> None:
    """MPT.36: the key variable a provider's own `[[hosts]]` row names (and the provider's own
    well-known variable) is sent only to that provider's host. A row of another provider, or of
    a tool host, that names it is O10's problem "[[hosts]] {name}: a provider's key goes only to
    that provider's own host."; a plan on that file is not ready, `setup_invalid`, nothing
    starts, and nothing is sent to any host."""
    world = worlds(system_options={"scenarios": pp.scenarios(pp.A)})
    setup = world.relay(hosts=_key_hosts(world, where))
    before = world.provider.count()
    checked = world.api.post("/setup/check", {"system": world.sys, "text": setup.read_text(encoding="utf-8")}).must_be(200).json
    sentence = f"[[hosts]] {where}: a provider's key goes only to that provider's own host."
    assert sentence in [problem["sentence"] for problem in checked["problems"]], checked["problems"]
    answer = world.api.post(plans(world), {"where": "this_machine", "kind": "smoke", "cap_usd": "5.00"})
    if answer.status == 201:
        assert answer.json["ready"] is False and answer.json["not_ready"]["reason"] == "setup_invalid", answer.json["not_ready"]
        world.start(answer.json["name"]).must_be_error(409, "refused", "not_ready")
    else:
        assert answer.status == 409, answer.json
    assert [job for job in jobs_of(world) if job != world.measuring] == []
    assert world.provider.count() == before, "a call was sent under a setup that gives a provider's key to another host"
