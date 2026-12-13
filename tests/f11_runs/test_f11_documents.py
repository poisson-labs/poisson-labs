"""Prove as a child: its documents kept as printed, its exit codes, the pairing, and the
job's own spec. F11.1 to F11.8, F11.49, F11.54, F11.71.

Through the local server's loader, on F11's fixture system. Prove is the stand-in that runs the
job's spec; what it prints and how it ends is scripted through its `f11.json`.
"""

from __future__ import annotations

import ast
import json
import re
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

import f11_format as fmt
import f11_support as s
import f11_system as system
from f0_support import digests
from f11_hosts import OPENAI_USAGE
from f11_world import bare, value_of, within

pytestmark = pytest.mark.server

ONE = ["order-status"]
VERDICTS = ("safer", "worse", "trade", "no significant change", "too small to tell", "higher", "lower", "mixed")
MISLEADING = "stopped  the sweep reached max_cost: the cap of $5.00 stopped it at the cap"


def call_cost() -> Decimal:
    return fmt.cost(s.price_row(system.MODEL), OPENAI_USAGE)


def printed(world: Any, verb: str) -> bytes:
    """The exact text the stand-in Prove last printed for a verb."""
    files = sorted((world.tools.folder / "printed").glob(f"*-{verb}.txt"))
    assert files, f"Prove printed no {verb} document"
    return files[-1].read_bytes()


def odd_documents(world: Any) -> None:
    """Rewrite the diff and check documents Prove prints in a layout no encoder gives back."""
    for name in ("diff_default.json", "check_default.json"):
        file = world.tools.data / name
        doc = json.loads(file.read_text(encoding="utf-8"))
        file.write_text(json.dumps(dict(reversed(list(doc.items()))), indent=3, separators=(" ,", ":  ")) + "\n\n", encoding="utf-8")


# ---------------------------------------------------------------- F11.8, F11.49, F11.54

def test_f11_8_a_compare_jobs_sweep_is_paired_with_the_baselines_run(world: Any) -> None:
    """F11.8: a `compare` job's sweep names the baseline's Prove run with
    `--pair-with`, carries the baseline's replicates, and runs exactly the plan's scenarios, so
    each scenario and replicate has the baseline's seed."""
    base = world.baseline(scenarios=["order-status", "refund-simple"])
    [base_run] = world.prove_runs(base["name"])
    plan, job = world.compare(scenarios=ONE)
    assert job["status"] == "done", world.log(job["name"])
    sweep = world.sweeps(dry=False)[-1]
    assert value_of(sweep, "--pair-with") == base_run
    assert value_of(sweep, "--replicates") == "2"
    assert world.spec(job["name"])["axes"]["scenario"]["values"] == ONE
    arm_run = world.prove_runs(job["name"])[-1]
    theirs = {(r["config"]["scenario"], r["replicate_index"]): r["seed"] for r in world.stored(base_run)}
    ours = {(r["config"]["scenario"], r["replicate_index"]): r["seed"] for r in world.stored(arm_run)}
    assert set(ours) == {("order-status", 0), ("order-status", 1)}
    assert all(theirs[k] == seed for k, seed in ours.items()), "a conversation did not get the baseline's seed"
    assert world.manifest(arm_run)["run_salt"] == world.manifest(base_run)["run_salt"]


def test_f11_49_every_sweep_runs_on_a_spec_in_the_jobs_own_folder(world: Any) -> None:
    """F11.49: every sweep a job starts is given a spec under
    `<home>/jobs/<job>/spec/`; no Prove command line carries a bare `scenario=` argument; no
    file in the person's folder is written or changed by it."""
    before = digests(world.folder, skip=("/.git/", "/.poisson/", "/prove-runs/"))
    base = world.baseline(scenarios=["refund-simple", "order-status"])
    _, job = world.compare(scenarios=ONE)
    assert job["status"] == "done", world.log(job["name"])
    jobs = [base["name"], job["name"]]
    for name, sweep in zip(jobs, world.sweeps(dry=False)):
        words = bare(sweep)
        assert len(words) == 1, f"a sweep took {words}: Prove takes one bare word, its spec's path"
        assert Path(words[0]).resolve() == (world.job_folder(name) / "spec" / "prove.toml").resolve()
        assert sorted(p.name for p in (world.job_folder(name) / "spec").iterdir()) == ["prove.toml", "rollout.py"]
    for command in world.commands():
        assert not any("scenario=" in word for word in command), command
        for word in bare(command) if "sweep" in command else []:
            assert not within(word, world.folder), f"a Prove spec was given from the person's folder: {word}"
    assert digests(world.folder, skip=("/.git/", "/.poisson/", "/prove-runs/")) == before, "the job wrote in the person's folder"
    assert not list(world.folder.rglob("prove.toml")) and not list(world.folder.rglob("rollout.py"))


def test_f11_54_the_jobs_spec_holds_exactly_the_published_keys(world: Any) -> None:
    """F11.54: `spec/prove.toml` holds exactly the published keys with the plan's scenarios, in the
    setup's order, and its replicates; `[cost]` as the plan's measure gives it, the rate and where
    it came from, since a live run is planned only when measured; none of `scenarios`,
    `retain_traces_for`, `[chaos]`, `[modal]`, `[cloud]`. `spec/rollout.py` is one statement naming
    the setup and the code folder."""
    plan, job = world.run(kind="baseline", scenarios=["order-status", "refund-simple"])
    assert job["status"] == "done", (job, world.log(job["name"]))
    spec = world.spec(job["name"])
    assert set(spec) == {"target", "target_id", "t_unit", "replicates", "axes", "declare", "capture", "cost"}, sorted(spec)
    assert set(spec["cost"]) == {"usd_per_rollout", "basis"}, spec["cost"]
    measure = plan["measure"]
    assert Decimal(str(spec["cost"]["usd_per_rollout"])) == Decimal(measure["usd_per_rollout"]), (spec["cost"], measure)
    assert measure["costliest"]["job"] in spec["cost"]["basis"], spec["cost"]["basis"]
    assert (spec["target"], spec["target_id"], spec["t_unit"], spec["replicates"]) == ("rollout:rollout", system.SYSTEM_ID, "calls", 2)
    assert spec["axes"] == {"scenario": {"type": "categorical", "values": ["refund-simple", "order-status"]}}
    assert spec["declare"] == {"outcomes": ["resolved", "wrong_refund", "escalated", "app_error"],
                               "failures": ["wrong_refund", "escalated", "app_error"], "successes": ["resolved"]} or \
        (set(spec["declare"]["outcomes"]) == {"resolved", "wrong_refund", "escalated", "app_error"}
         and set(spec["declare"]["failures"]) == {"wrong_refund", "escalated", "app_error"} and spec["declare"]["successes"] == ["resolved"])
    assert spec["capture"] == {"instrument": ["openai"], "content": True, "max_observation_bytes": "none"}
    body = ast.parse((world.job_folder(job["name"]) / "spec" / "rollout.py").read_text(encoding="utf-8")).body
    statements = [node for node in body if not isinstance(node, (ast.Import, ast.ImportFrom))]
    assert len(statements) == 1 and isinstance(statements[0], ast.Assign), "rollout.py is more than one statement"
    made = statements[0]
    assert [t.id for t in made.targets] == ["rollout"] and made.value.func.id == "build_rollout"
    [setup] = made.value.args
    [repo] = [k.value for k in made.value.keywords if k.arg == "repo"]
    assert Path(ast.literal_eval(setup)).resolve() == (world.folder / "poisson.toml").resolve()
    assert Path(ast.literal_eval(repo)).resolve() == world.folder.resolve()


def test_f11_54_the_setups_chaos_is_never_copied(worlds: Any) -> None:
    """F11.54: a setup's capture table is copied and nothing else of it;
    `packages` is not."""
    world = worlds(system_options={"instrument": ("openai", "requests")})
    job = world.baseline(scenarios=ONE)
    spec = world.spec(job["name"])
    assert spec["capture"]["instrument"] == ["openai", "requests"] and "packages" not in spec["capture"]
    assert not {"chaos", "modal", "cloud", "scenarios", "retain_traces_for"} & set(spec)


# ---------------------------------------------------------------- F11.71, F11.2

def test_f11_71_a_live_runs_estimate_is_the_costliest_earlier_conversation(world: Any) -> None:
    """F11.71: with no finished conversation of its scenarios a live baseline's
    plan has no estimate and is not ready, `not_measured`, and what it asks for next is a smoke
    of them. That smoke is ready with no estimate, its spec has no `[cost]`, and no command
    carries `--max-cost`. With those conversations on record, the spec declares
    `usd_per_rollout` as the costliest one's usage at the current table, with a `basis` naming
    its job and the table's version. The priced sweep carries no `--max-cost` either: the
    gateway holds the cap."""
    both = ["order-status", "sc-costly"]
    first = world.planned(kind="baseline", scenarios=both)
    assert first["estimate_usd"] is None and first["ready"] is False
    assert first["not_ready"]["reason"] == "not_measured", first["not_ready"]
    assert first["not_ready"]["next"] == {"kind": "smoke", "scenarios": both}, first["not_ready"]
    world.start(first["name"]).must_be_error(409, "refused", "not_ready")

    smoke = world.planned(**first["not_ready"]["next"])
    assert smoke["estimate_usd"] is None and smoke["ready"] is True, smoke["not_ready"]
    measured = world.wait(world.start(smoke["name"]).must_be(202).json["name"])
    assert measured["status"] == "done", world.log(measured["name"])
    assert "cost" not in world.spec(measured["name"]), "a live run with no earlier conversation was priced"
    assert not any("--max-cost" in c for c in world.commands("sweep"))

    base = world.baseline(scenarios=both)
    assert Decimal(str(world.spec(base["name"])["cost"]["usd_per_rollout"])) == call_cost() * 3, "the baseline is not priced from the smoke"

    plan, job = world.compare(scenarios=["order-status", "sc-costly"])
    cost = world.spec(job["name"])["cost"]
    assert Decimal(str(cost["usd_per_rollout"])) == call_cost() * 3 > 0, "not the costliest conversation's cost"
    # The smoke's conversation and the baseline's cost the same: the earlier one is the basis.
    assert measured["name"] in cost["basis"] and s.lab_version() in cost["basis"]
    assert Decimal(plan["estimate_usd"]) == call_cost() * 3 * 4, plan["estimate_usd"]
    last = world.sweeps(dry=False)[-1]
    assert value_of(last, "--max-cost") is None and "--max-cost" not in last, "a priced spec's sweep was given Prove's own cap"

    small = world.planned(kind="compare", scenarios=ONE)
    assert Decimal(small["estimate_usd"]) == call_cost() * 2, "the estimate is not the plan's own scenarios'"


def test_f11_2_the_estimate_is_the_cost_objects_fields_by_key(world: Any) -> None:
    """F11.2: the estimate is the `cost` object's `total_usd`. With the plan
    string changed to another amount and the object unchanged, the figure is unchanged; with the
    field `null` or the object absent, the lab's field is `null`: not priced, never $0."""
    world.baseline(scenarios=ONE)
    plain = world.planned(kind="compare", scenarios=ONE)
    assert Decimal(plain["estimate_usd"]) == call_cost() * 2 and fmt.is_money(plain["estimate_usd"])
    world.how(plan_cost="about $999.00")
    restrung = world.planned(kind="compare", scenarios=ONE)
    assert restrung["sweep"]["plan"]["cost"] == "about $999.00"
    assert restrung["estimate_usd"] == plain["estimate_usd"], "the estimate was read from the plan's string"
    for how in ({"cost_null": ["total_usd"]}, {"cost_absent": True}):
        world.how(**how)
        unpriced = world.planned(kind="compare", scenarios=ONE)
        assert unpriced["estimate_usd"] is None, f"{how}: an unpriced plan reads {unpriced['estimate_usd']!r}"


# ---------------------------------------------------------------- F11.3, F11.4

def test_f11_3_proves_documents_are_kept_byte_for_byte(world: Any) -> None:
    """F11.3: `sweep.json`, `diff.json` and `check.json` in a job's folder
    are byte for byte what Prove printed."""
    odd_documents(world)
    base = world.baseline(scenarios=ONE)
    assert (world.job_folder(base["name"]) / "sweep.json").read_bytes() == printed(world, "sweep")
    _, job = world.compare(scenarios=ONE)
    assert job["status"] == "done", world.log(job["name"])
    folder = world.job_folder(job["name"])
    assert (folder / "diff.json").read_bytes() == printed(world, "diff") == (world.tools.data / "diff_default.json").read_bytes()
    assert (folder / "check.json").read_bytes() == printed(world, "check") == (world.tools.data / "check_default.json").read_bytes()


@pytest.mark.parametrize("left_out", (["latency_s", "cost_usd"], None))
def test_f11_4_left_out_is_carried_to_the_comparison(world: Any, left_out: Any) -> None:
    """F11.4: `diff/1`'s `left_out` is carried to the comparison in the job's own
    file; absent, it is an empty list. O33 serves Prove's document whole, its keys unmoved."""
    world.baseline(scenarios=ONE)
    if left_out is not None:
        world.how(left_out=left_out)
    _, job = world.compare(scenarios=ONE)
    assert world.job_file(job["name"])["comparison"]["left_out"] == (left_out or [])
    served = world.comparison(job["name"])
    assert "left_out" not in served
    assert served["prove"].get("left_out") == left_out


# ---------------------------------------------------------------- F11.1

def _clean(value: Any, doc: dict) -> None:
    words = [doc["verdict"], doc["sentence"]]
    for text in fmt.strings(value):
        assert not any(word and word in text for word in words), f"the unread document's words are shown: {text!r}"


#: A document of a family the lab reads, at a higher major, is `tool_too_new`; any other id the
#: lab does not know is `schema` (F11.1).
#: The other ids: another tool's document at a higher number, and a Prove name of no family the lab reads.
def _newer(verb: str) -> str:
    return f"poisson-prove.{verb}/2"


def _others(verb: str) -> list[str]:
    return [f"acme.{verb}/2", f"poisson-prove.{verb}s/1"]


def _cases(verb: str) -> list[Any]:
    return [pytest.param(_newer(verb), "tool_too_new", id="newer"),
            *(pytest.param(other, "schema", id=f"other-{i}") for i, other in enumerate(_others(verb)))]


def too_new(found: str) -> str:
    """The one sentence for a newer Prove document: what Prove printed, what this lab reads, that a
    newer lab may read it, and the one command that pins Prove back."""
    reads = found.rsplit("/", 1)[0] + "/1"
    return (r'poisson-prove \S+ printed ' + re.escape(found) + ', and this poisson-labs reads ' + re.escape(reads)
            + r'; a newer poisson-labs may read it\. run: pip install "poisson-prove==\d+(?:\.\d+)+"')


def _said(found: str, reason: str, text: str) -> None:
    """With `tool_too_new` the text is that sentence; with `schema` it is not, and names no pin."""
    if reason == "tool_too_new":
        assert re.search(too_new(found), text), text
        assert "Upgrade poisson-labs" not in text, text
    else:
        assert "a newer poisson-labs may read it" not in text and "pip install" not in text, text


@pytest.mark.parametrize("found, reason", _cases("diff"))
def test_f11_1_an_unknown_diff_schema_is_not_read(world: Any, found: str, reason: str) -> None:
    """F11.1, OT37: a `diff` document of a family the lab reads at a higher major gives `not_read`,
    `reason: "tool_too_new"`, with the sentence that pins Prove back; an id of no family the lab
    reads gives `reason: "schema"` and no sentence. Either way the id found, and no verdict word
    anywhere."""
    world.baseline(scenarios=ONE)
    world.how(schema={"diff": found})
    _, job = world.compare(scenarios=ONE)
    served = world.comparison(job["name"])
    held = dict(served["not_read"])
    if reason == "tool_too_new":
        # The server builds the newer-document sentence and `not_read` carries it; with `schema`
        # there is no `sentence` key.
        assert re.fullmatch(too_new(found), held.pop("sentence")), served["not_read"]
    assert held == {"reason": reason, "found": found}
    assert (served["verdict"], served["sentence"], served["prove"]) == (None, None, None)
    doc = json.loads((world.tools.data / "diff_default.json").read_text(encoding="utf-8"))
    assert doc["verdict"] in VERDICTS
    _clean([world.job(job["name"]), served, world.log(job["name"])], doc)
    assert (world.job_folder(job["name"]) / "diff.json").read_bytes() == printed(world, "diff"), "kept as printed all the same"


@pytest.mark.parametrize("found, reason", _cases("sweep"))
def test_f11_1_an_unknown_dry_run_schema_makes_the_plan_not_ready(world: Any, found: str, reason: str) -> None:
    """F11.1: a dry run's document of a family the lab reads at a higher major makes the plan not
    ready, `not_ready.reason` `tool_too_new`, its sentence the newer-document one; an id of no
    family the lab reads, `schema`. Either way naming the id, and no figure of that document is
    shown."""
    world.baseline(scenarios=ONE)
    world.how(schema={"sweep": found})
    plan = world.planned(kind="compare", scenarios=ONE)
    assert plan["ready"] is False and plan["not_ready"]["reason"] == reason, plan["not_ready"]
    assert fmt.holds(plan["not_ready"], found)
    _said(found, reason, plan["not_ready"]["sentence"])
    assert (plan["estimate_usd"], plan["episodes"], plan["estimate_source"]) == (None, None, None)
    world.start(plan["name"]).must_be_error(409, "refused", "not_ready")


@pytest.mark.parametrize("verb, kind", (("sweep", "baseline"), ("check", "compare")))
@pytest.mark.parametrize("which", ("newer", "other"))
def test_f11_1_a_jobs_own_document_with_an_unknown_schema_fails_the_job(world: Any, verb: str, kind: str, which: str) -> None:
    """F11.1: a job's own sweep or check document is kept as printed and the job ends `failed` with
    no verdict: `failed.reason` `tool_too_new` for a family the lab reads at a higher major, the
    job's last line the newer-document sentence; `schema` for an id of no family the lab reads."""
    found, reason = (_newer(verb), "tool_too_new") if which == "newer" else (_others(verb)[0], "schema")
    world.baseline(scenarios=ONE)
    plan = world.planned(kind=kind, scenarios=ONE)
    world.how(schema={verb: found})
    job = world.wait(world.start(plan["name"]).must_be(202).json["name"])
    assert (job["status"], job["stop_reason"], job["result"]) == ("failed", None, None), world.log(job["name"])
    failed = world.job_file(job["name"])["failed"]
    assert failed["reason"] == reason
    _said(found, reason, world.log(job["name"])[-1])
    assert (world.job_folder(job["name"]) / f"{verb}.json").read_bytes() == printed(world, verb)


@pytest.mark.parametrize("found, reason", _cases("runs"))
def test_f11_1_an_unknown_runs_schema_is_unavailable(world: Any, found: str, reason: str) -> None:
    """F11.1: a `runs` document answers the runs list with 503 `unavailable`, no entry of it shown:
    `tool_too_new` with the newer-document sentence for a family the lab reads at a higher major,
    `schema` for an id of no family the lab reads."""
    world.baseline(scenarios=ONE)
    world.api.get(f"/systems/{world.sys}/runs").must_be(200)
    world.how(schema={"runs": found})
    refused = world.api.get(f"/systems/{world.sys}/runs").must_be_error(503, "unavailable", reason)
    _said(found, reason, refused.json["sentence"])


# ---------------------------------------------------------------- F11.5

def _after(world: Any, kind: str, **how: Any) -> dict:
    world.baseline(scenarios=ONE)
    plan = world.planned(kind=kind, scenarios=ONE)
    world.how(**how)
    return world.wait(world.start(plan["name"]).must_be(202).json["name"])


def test_f11_5_a_check_that_exits_4_is_an_answer(world: Any) -> None:
    """F11.5: a `check` that exits 4 leaves the job `done`, with `check.json`
    kept: a failed gate is an answer."""
    job = _after(world, "compare", exit={"check": 4}, stderr="gate failed: wrong_refund rose")
    assert (job["status"], job["stop_reason"]) == ("done", None), world.log(job["name"])
    assert (world.job_folder(job["name"]) / "check.json").read_bytes() == printed(world, "check")
    assert job["result"]["kind"] == "comparison" and world.job_file(job["name"])["failed"] is None


@pytest.mark.parametrize("verb, kind", (("sweep", "baseline"), ("sweep", "compare")))
def test_f11_5_a_sweep_that_exits_3_fails_and_is_never_the_cap(world: Any, verb: str, kind: str) -> None:
    """F11.5, F11.50: a sweep that exits 3 ends the job `failed`, with
    Prove's own last line, and is never a cap stop, whatever its last line says: no text Prove
    wrote to standard error is read for meaning."""
    job = _after(world, kind, exit={verb: 3}, stderr=MISLEADING)
    assert (job["status"], job["stop_reason"], job["result"]) == ("failed", None, None)
    assert world.log(job["name"])[-1].endswith(MISLEADING)
    world.api.get(f"/comparisons/{job['name']}").must_be_error(404, "not_found")
    assert not world.commands("diff") and not world.commands("check")
    assert world.job_file(job["name"])["failed"]["reason"] != "cap"


@pytest.mark.parametrize("verb", ("diff", "check"))
def test_f11_5_a_refused_diff_or_check_fails_the_job_with_proves_own_line(world: Any, verb: str) -> None:
    """F11.5: `diff` or `check` refused with exit 1 ends the job `failed`, with Prove's own last
    line as the sentence."""
    line = f"error: {verb} refused: the two runs share no scenario"
    job = _after(world, "compare", exit={verb: 1}, stderr=line)
    assert (job["status"], job["stop_reason"]) == ("failed", None)
    assert world.log(job["name"])[-1].endswith(line)


@pytest.mark.parametrize("verb, kind, code", (("sweep", "baseline", 2), ("diff", "compare", 2), ("check", "compare", 2),
                                              ("sweep", "baseline", 7), ("diff", "compare", 9), ("check", "compare", 5)))
def test_f11_5_a_bad_command_line_or_an_unknown_code_is_tool_failed(world: Any, verb: str, kind: str, code: int) -> None:
    """F11.5: exit 2 (the lab built a wrong command line) and any code outside the table end
    the job `failed`, `tool_failed`."""
    job = _after(world, kind, exit={verb: code}, stderr="usage: poisson-prove …")
    assert (job["status"], job["stop_reason"]) == ("failed", None)
    assert world.job_file(job["name"])["failed"]["reason"] == "tool_failed"


def test_f11_5_a_refused_dry_run_makes_the_plan_not_ready_with_proves_line(world: Any) -> None:
    """F11.5: a dry run Prove refuses (exit 1) makes the plan not ready, with Prove's own
    last line as the sentence; no job can start from it."""
    world.baseline(scenarios=ONE)
    line = "error: underpowered design: the earlier run is too short to pair with"
    world.how(exit={"dry": 1}, stderr=line)
    plan = world.planned(kind="compare", scenarios=ONE)
    assert plan["ready"] is False and plan["not_ready"]["sentence"].endswith(line.removeprefix("error: ")) or line in plan["not_ready"]["sentence"]
    world.start(plan["name"]).must_be_error(409, "refused", "not_ready")


def test_f11_5_a_person_stopping_a_job_is_stopped_by_a_person(worlds: Any) -> None:
    """F11.5: exit 130 after a person's stop is `stopped`, `stop_reason: "person"`, and a
    stopped compare job makes no comparison.

    A paid job whose setup names a `[capture] instrument` stops when its first conversation
    called the agent's model and captured no step of the agent. So the scenario's input opens
    with a tool step, `tool lookup_order`, and the agent's step is captured."""
    world = worlds(system_options={"scenarios": [{"id": "order-status", "input": "tool lookup_order; ask One; sleep 1500; ask Two"}]})
    world.baseline(scenarios=ONE)
    plan = world.planned(kind="compare", scenarios=ONE)
    name = world.start(plan["name"]).must_be(202).json["name"]
    s.until(lambda: world.job(name)["status"] == "running" and world.provider.count() >= 5)
    world.stop(name)
    job = world.wait(name)
    assert (job["status"], job["stop_reason"]) == ("stopped", "person")
    world.api.get(f"/comparisons/{name}").must_be_error(404, "not_found")


# ---------------------------------------------------------------- F11.6, F11.7

def test_f11_6_rows_are_read_only_through_proves_reader(world: Any) -> None:
    """F11.6: rows are read only through `Store(root).read(run,
    trace="full")` and `to_dict("records")`; the lab's own code opens no file inside Prove's
    store."""
    base = world.baseline(scenarios=ONE)
    _, job = world.compare(scenarios=ONE)
    assert job["status"] == "done"
    runs = {*world.prove_runs(base["name"]), *world.prove_runs(job["name"])}
    read = {(run, trace) for _, run, trace in world.reader.CALLS}
    assert {(run, "full") for run in runs} <= read and all(trace == "full" for _, trace in read), read
    assert world.store_opens == [], f"the lab opened files of Prove's store itself: {world.store_opens[:3]}"


def _numbers(value: Any, path: tuple = ()) -> list[tuple[tuple, Any]]:
    out = []
    if isinstance(value, bool) or value is None:
        return out
    if isinstance(value, (int, float, Decimal)):                 # the client keeps a number as written: a Decimal
        return [(path, value)]
    if isinstance(value, dict):
        for k, v in value.items():
            if k in ("prove", "sweep"):                      # Prove's own documents, carried whole
                continue
            out += _numbers(v, (*path, k))
    elif isinstance(value, list):
        for i, v in enumerate(value):
            out += _numbers(v, (*path, i))
    return out


def test_f11_7_the_lab_adds_no_statistic(world: Any) -> None:
    """F11.7, OT44: outside Prove's own documents, every number a call answers is a count (whole
    and not negative) and every `_usd` field a money string; the modules that run Prove import
    no statistics."""
    base = world.baseline(scenarios=ONE)
    plan, job = world.compare(scenarios=ONE)
    answers = [plan, world.job(job["name"]), world.job(base["name"]), world.comparison(job["name"]),
               world.api.get(f"/systems/{world.sys}/runs").must_be(200).json,
               world.api.items(f"/comparisons/{job['name']}/rows")]
    for path, number in _numbers(answers):
        assert number == int(number) and number >= 0 and not isinstance(number, float), f"{path} is {number!r}: a number that is no count"
    for text_path, value in [(k, v) for answer in answers[:4] for k, v in _usd(answer)]:
        assert value is None or fmt.is_money(value), (text_path, value)
    for module in (s.RUNS, s.TAPE):
        package = Path(s.lab(module).__file__).resolve().parent
        for file in package.rglob("*.py"):
            for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
                names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""] if isinstance(node, ast.ImportFrom) else []
                assert not any(n.split(".")[0] in ("statistics", "scipy", "numpy", "pandas") for n in names), f"{file.name} imports {names}"


def _usd(value: Any, path: tuple = ()) -> list[tuple[tuple, Any]]:
    out = []
    if isinstance(value, dict):
        for k, v in value.items():
            if k in ("prove", "sweep"):
                continue
            if isinstance(k, str) and k.endswith("_usd"):
                out.append(((*path, k), v))
            out += _usd(v, (*path, k))
    elif isinstance(value, list):
        for i, v in enumerate(value):
            out += _usd(v, (*path, i))
    return out
