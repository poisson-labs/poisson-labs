"""Running the demo (KD.13 to KD.21). Lanes N and S.

The demo's four runs are made as a person makes them: a plan (O20), a start (O24), and the job
run to its end, through the local server's loader. Each replays the fixture demo's tapes through
the lab's own gateway and rollout under the stand-in Prove, which really runs the job's spec and
works its `diff` out from the two runs' own rows (`standins/prove_cli.py`). The same invariants
on real Prove and on the recorded demo run wait, and say so (`test_kd_real.py`).
"""

from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path
from typing import Any

import pytest

import f11_format as fmt
import kd_support as s
import kd_world as kw

RUNS = ("smoke", "baseline", "first", "all")


def moved(diff: dict) -> list[dict]:
    """The cells of Prove's `diff/1` that moved, each event's."""
    return [c for panel in diff["by_event"].values() for c in panel["cells"] if c["verdict"] != "unchanged"]


def limit_of(diff: dict) -> Any:
    """The limit of a comparison, from the event the limit sentence is worded from."""
    return s.limit_panel(diff)["max_mde_unchanged"]


def reached(world: Any, demo: Any) -> list[str]:
    """The scenarios the working tree's change reaches or whose reach is not known, in the
    manifest's order: the change library's own answer for the demo as laid down, read from the
    document the server hands on (`poisson.downstream/1`, its walk's outcome for each scenario).
    The library works it out from what the wheel records, the parts its setup file declares with
    their files and tools, and from the conversations already run. Every scenario but those it
    calls `not_seen` is one: not known is never "not reached"."""
    answer = world.api.post(f"/systems/{world.sys}/downstream", {"ask": "working_tree"}).must_be(200).json
    outcome = {row["scenario"]: row["outcome"] for row in answer["downstream"]["walk"]["scenarios"]}
    return [scenario for scenario in demo.manifest["scenarios"] if outcome.get(scenario, "unknown") != "not_seen"]


def expected_to_move(design: dict) -> set[str]:
    """The scenario the design says should move: the one its outcome names. A design whose
    outcome is an event's name alone lists the scenarios expected to move under `scenarios`."""
    outcome = design["outcome"]
    return {outcome["scenario"]} if isinstance(outcome, dict) else set(design["scenarios"])


# ---------------------------------------------------------------- KD.13

@pytest.mark.network
def test_kd_13_the_four_runs_end_done_with_the_network_made_to_raise_and_no_key(worlds: Any) -> None:
    """KD.13: with the network made to raise for every address but loopback,
    in the server and in every process a run starts, and no key variable set, the one
    conversation, the baseline, the first comparison and "Run all instead" each run to `done`;
    nothing was even tried beyond this machine."""
    s.lab(s.DEMO)
    world = worlds(netoff=True)
    with s.network_raises() as left:
        world.lay()
        ran = world.four()
    assert left == [], left
    assert s.left(world.netoff_log) == [], s.left(world.netoff_log)
    assert [h for h in world.backend.outbound() if not kw.loopback(h)] == []
    for name in RUNS:
        plan, job = ran[name]
        assert job["status"] == "done" and job["stop_reason"] is None, (name, job)
        assert job["progress"]["episodes_done"] == plan["episodes"] and job["progress"]["failed_not_agent"] == 0, (name, job["progress"])
    for name in ("first", "all"):
        assert ran[name][1]["result"]["kind"] == "comparison"


# ---------------------------------------------------------------- KD.14

@pytest.mark.network
def test_kd_14_planted_keys_are_read_by_no_run(worlds: Any) -> None:
    """KD.14: key-shaped markers in the environment and in `.env` files (the demo's folder, the
    folder the command ran in); after the four runs no marker is in any file the lab, Prove or
    the job kept, in any log line, in any document a call answers, or in the demo's own tree."""
    s.lab(s.DEMO)
    world = worlds(netoff=True, environ=dict(s.MARKERS))
    (world.work / ".env").write_text(f"OPENAI_API_KEY={s.DOTENV_MARKER}\n", encoding="utf-8")
    with s.network_raises() as left:
        world.lay()
        (world.folder / ".env").write_text(f"OPENAI_API_KEY={s.DOTENV_MARKER}\nANTHROPIC_API_KEY={s.KEY_FILE_MARKER}\n", encoding="utf-8")
        ran = world.four()
    assert left == [] and s.left(world.netoff_log) == []
    found = [f for f in s.holding(world.kept_roots(), s.ALL_MARKERS) if not f.split(":")[0].endswith("/.env")]
    assert found == [], found
    for name in RUNS:
        plan, job = ran[name]
        said = [plan, world.job(job["name"]), world.log(job["name"]), world.job_file(job["name"])]
        if job["result"]["kind"] == "comparison":
            said.append(world.comparison(job["result"]["name"]))
        for marker in s.ALL_MARKERS:
            assert not fmt.holds(said, marker), f"{name}: a planted key is in what a call answers"
        assert plan["keys"] == [], plan["keys"]
    # the planted files themselves are as they were, and the demo's tree holds no other change
    assert s.DOTENV_MARKER in (world.folder / ".env").read_text(encoding="utf-8")
    assert ".env" not in world.status()


@pytest.mark.network
def test_kd_14_a_miss_is_never_answered_live_even_with_a_key_set(worlds: Any) -> None:
    """KD.13, KD.14: a key is set, and a request the tapes do not hold is
    asked (the setup file's model name, changed and accepted). The job ends `failed`,
    `tape_miss`; no connection or lookup beyond loopback was tried by the server or by any
    process of the run; the planted key is nowhere."""
    s.lab(s.DEMO)
    world = worlds(netoff=True, environ=dict(s.MARKERS))
    with s.network_raises() as left:
        world.lay()
        world.edit_setup('requested = "gpt-4.1-mini"', 'requested = "gpt-4.1"')
        plan, job = world.run("baseline")
    assert left == [], left
    assert s.left(world.netoff_log) == [], s.left(world.netoff_log)
    assert job["status"] == "failed", job
    held = world.job_file(job["name"])
    assert held["failed"]["reason"] == "tape_miss" and held["failed"]["count"] >= 1, held["failed"]
    assert world.replay(job["name"])["misses"], "the miss is not in replay.json"
    assert s.holding(world.kept_roots(), s.ALL_MARKERS) == []
    assert job["result"] is None


# ---------------------------------------------------------------- KD.15

@pytest.mark.server
def test_kd_15_each_run_ends_with_no_miss_and_no_exchange_left_unasked(world: Any, fixture_demo: Any) -> None:
    """KD.15 (a planted mistake leaves a conversation with no tape): each of the four jobs
    keeps `replay.json`, `poisson.lab.replay/1`, with no miss, no exchange never asked for and no
    `judge` exchange served, and every conversation it planned has an outcome."""
    s.lab(s.DEMO)
    world.lay()
    ran = world.four()
    for name in RUNS:
        plan, job = ran[name]
        report = world.replay(job["name"])
        assert list(report) == list(fmt.REPLAY_KEYS) and report["schema"] == s.REPLAY_SCHEMA, report
        assert report["misses"] == [] and report["unconsumed"] == [], (name, report)
        assert report["judge_served"] is False
        rows = world.rows(job["name"])
        assert len(rows) == plan["episodes"] and all(r["outcome"] is not None and r["error"] is None for r in rows), name
        assert world.job_file(job["name"])["failed"] is None
    # the conversations asked for were the taped ones, by name, and each asked for every exchange
    # its tape holds and no other: the calls the rollout counted, by namespace, are the tape's own
    taped = {side: set(kw.tape_names(fixture_demo.root / "tapes" / side)) for side in ("base", "change")}
    for name, side in (("smoke", "base"), ("baseline", "base"), ("first", "change"), ("all", "change")):
        rows = world.rows(ran[name][1]["name"])
        asked = {fmt.tape_name(r["config_hash"], r["seed"]) for r in rows}
        assert asked <= taped[side], f"{name}: conversations with no tape of their name on {side}: {sorted(asked - taped[side])}"
        for row in rows:
            _, exchanges = fmt.read_tape(fixture_demo.root / "tapes" / side / fmt.tape_name(row["config_hash"], row["seed"]))
            on_tape: dict[str, int] = {}
            for exchange in exchanges:
                on_tape[exchange["namespace"]] = on_tape.get(exchange["namespace"], 0) + 1
            assert row["meta"]["lab"]["calls"] == on_tape, f"{name}/{row['config']['scenario']}: asked {row['meta']['lab']['calls']}, the tape holds {on_tape}"
    assert {fmt.tape_name(r["config_hash"], r["seed"]) for r in world.rows(ran["baseline"][1]["name"])} == taped["base"]
    assert {fmt.tape_name(r["config_hash"], r["seed"]) for r in world.rows(ran["all"][1]["name"])} == taped["change"]


@pytest.mark.server
def test_kd_15_the_one_conversation_is_the_manifests_smoke_conversation(world: Any, fixture_demo: Any) -> None:
    """KD.15: the run at setup is one conversation, the scenario and replicate the manifest
    names, served by one of `base`'s tapes."""
    s.lab(s.DEMO)
    world.lay()
    plan, job = world.done("smoke")
    (row,) = world.rows(job["name"])
    smoke = fixture_demo.manifest["smoke"]
    assert plan["episodes"] == 1 and row["config"]["scenario"] == smoke["scenario"] and row["replicate_index"] == smoke["replicate"]
    assert fmt.tape_name(row["config_hash"], row["seed"]) in kw.tape_names(fixture_demo.root / "tapes" / "base")


# ---------------------------------------------------------------- KD.16

def no_job(world: Any, plan: dict) -> None:
    assert world.api.get(f"/plans/{plan['name']}").must_be(200).json["job"] is None
    assert plan["name"] not in [j["name"] for j in world.jobs()]
    assert not (world.home / "jobs" / plan["name"] / "job.json").exists()


@pytest.mark.server
def test_kd_16_each_run_is_a_plan_that_makes_no_job_until_it_is_started(world: Any) -> None:
    """KD.16: each of the four is a plan first. A plan makes no job, starts
    no sweep and stores no run, however long it is left; the job exists only after a start is
    asked of the server (O24). The server starts no plan by itself, the demo's included: being
    free is no faster path through it. The one caller that asks for a start with no person's
    `y` is `poisson demo`, for its own baseline and comparison and only while the plan is the
    demo's free replay (`test_kd_demo_yes.py`); every other plan on the demo waits as here."""
    s.lab(s.DEMO)
    world.lay()
    steps = [("smoke", {}), ("baseline", {}), ("compare", {}), ("compare", {"all": True})]
    for kind, body in steps:
        jobs_before, runs_before, sweeps_before = len(world.jobs()), len(list(world.tools.store.iterdir())), len(world.sweeps(dry=False))
        plan = world.planned(kind, **body)
        assert plan["ready"] is True, (kind, plan["not_ready"])
        __import__("time").sleep(1.0)
        no_job(world, plan)
        assert len(world.jobs()) == jobs_before and len(world.sweeps(dry=False)) == sweeps_before, kind
        assert len(list(world.tools.store.iterdir())) == runs_before, f"{kind}: a run was stored for a plan nobody started"
        started = world.start(plan["name"]).must_be(202).json
        assert started["started"]["plan"] == plan["name"]
        job = world.wait(started["name"])
        assert job["status"] == "done", (kind, job, world.log(job["name"]))
        assert len(world.jobs()) == jobs_before + 1 and len(world.sweeps(dry=False)) == sweeps_before + 1


@pytest.mark.server
def test_kd_16_the_plans_need_no_key_and_say_they_replay(world: Any) -> None:
    """KD.16: with no key variable set each plan is ready, its key check lists no key
    as needed, it carries the recorded-replies sentence, its arm stays `working_tree`, and its
    estimate is what Prove's own `cost` object says for a spec that declares a rollout costs
    nothing."""
    s.lab(s.DEMO)
    world.lay()
    world.done("baseline")
    for kind, body in (("smoke", {}), ("baseline", {}), ("compare", {}), ("compare", {"all": True})):
        plan = world.planned(kind, **body)
        assert plan["ready"] is True and plan["not_ready"] is None, (kind, plan["not_ready"])
        assert plan["keys"] == [], f"{kind}: the key check lists {plan['keys']}"
        assert s.REPLAYS in list(fmt.strings(plan)), f"{kind}: the plan does not say it replays"
        cost = plan["sweep"]["cost"]
        assert float(cost["agent_usd_per_rollout"]) == 0 and float(cost["total_usd"]) == 0, cost
        assert plan["estimate_usd"] is not None and float(plan["estimate_usd"]) == float(cost["total_usd"]), plan["estimate_usd"]
        assert plan["estimate_source"] == cost["agent_basis"]
        if kind == "compare":
            assert plan["arm"]["kind"] == "working_tree" and plan["arm"]["ref"] is None, plan["arm"]


@pytest.mark.server
def test_kd_16_the_jobs_spec_declares_a_rollout_costs_nothing(world: Any) -> None:
    """KD.16: the Prove spec the lab writes for a demo job declares
    `[cost] usd_per_rollout = 0`, and holds the plan's scenarios and no other."""
    s.lab(s.DEMO)
    world.lay()
    for kind in ("smoke", "baseline"):
        plan, job = world.done(kind)
        spec = world.spec(job["name"])
        assert spec["cost"] == {"usd_per_rollout": 0}, spec.get("cost")
        assert spec["axes"]["scenario"]["values"] == plan["covers"]
        assert float(job["progress"]["spent_usd"] or 0) == 0


# ---------------------------------------------------------------- KD.17

@pytest.mark.server
def test_kd_17_the_first_comparison_is_worse_and_so_is_the_smaller_one_on_the_same_scenario(world: Any, fixture_demo: Any) -> None:
    """KD.17: the first comparison's verdict is `worse`, and the smaller comparison gives `worse`
    on the same scenario; each verdict, sentence and document is the one Prove printed for those
    two runs. The first comparison covers every scenario. The smaller one covers exactly the
    scenarios the change reaches or whose reach is not known, and the scenario the design says
    should move is among them."""
    s.lab(s.DEMO)
    world.lay()
    ran = {"smoke": world.done("smoke"), "baseline": world.done("baseline")}
    reach = reached(world, fixture_demo)      # asked once the edit is made, before the comparison is planned
    ran["first"] = world.done("compare")
    ran["smaller"] = world.done("compare", all=False)
    worse: list[list[str]] = []
    for name in ("first", "smaller"):
        plan, job = ran[name]
        printed = world.diff(job["name"])
        assert printed in world.printed("diff"), "the document the job kept is not one Prove printed"
        assert printed["verdict"] == "worse"
        comparison = world.comparison(job["result"]["name"])
        assert comparison["verdict"] == "worse" == job["result"]["verdict"]
        assert comparison["sentence"] == printed["sentence"] == job["result"]["sentence"]
        assert comparison["prove"] == printed
        base_run, arm_run = world.prove_runs(ran["baseline"][1]["name"])[0], world.prove_runs(job["name"])[0]
        if world.real_prove:
            # Prove's own document does not name the two runs: its command line does.
            asked = [c[c.index("diff") + 1:c.index("diff") + 3] for c in world.commands("diff")]
            assert [base_run, arm_run] in asked, "Prove was asked to compare other runs"
        else:
            assert printed["runs"] == {"a": base_run, "b": arm_run}, "Prove was asked to compare other runs"
        worse.append(sorted(c["config"]["scenario"] for c in moved(printed) if c["verdict"] == "worse"))
    assert worse[0] and worse[0] == worse[1], worse
    covers = ran["smaller"][0]["covers"]
    assert reach and sorted(covers) == sorted(reach), f"the smaller comparison covers {covers}; the change reaches, or may reach, {reach}"
    assert expected_to_move(fixture_demo.manifest["design"]) <= set(covers), "the scenario the design says should move is not compared"
    assert ran["first"][0]["covers"] == fixture_demo.manifest["scenarios"], "the first comparison does not cover every scenario"
    assert set(covers) <= set(ran["first"][0]["covers"])


@pytest.mark.server
def test_kd_17_the_verdict_follows_the_runs(world: Any) -> None:
    """KD.17: nothing about the result is canned. With the planted edit undone by the
    person, the working tree is the baseline's again, the comparison replays the
    baseline's own tapes, and Prove's verdict for it is not `worse`: no scenario moved."""
    s.lab(s.DEMO)
    world.lay()
    world.done("baseline")
    world.git("checkout", "--", ".")
    assert world.status() == ""
    plan, job = world.done("compare", all=True)
    printed = world.diff(job["name"])
    assert printed["verdict"] != "worse" and moved(printed) == [], printed["verdict"]
    assert world.comparison(job["result"]["name"])["verdict"] == printed["verdict"]


@pytest.mark.server
def test_kd_17_the_labs_source_and_the_wheel_hold_no_result_for_the_demo(fixture_demo: Any) -> None:
    """KD.17: no file of the lab's package or of the wheel is a `diff/1`
    document or holds one, and the lab's source names none of the demo's scenarios and not its
    change's label: it has nothing to say a result with."""
    lab = Path(s.lab(s.DEMO).__file__).resolve().parent
    manifest = fixture_demo.manifest
    words = [*manifest["scenarios"], manifest["change"]["label"]]
    for root in (lab, fixture_demo.root):
        for path in sorted(p for p in root.rglob("*") if p.is_file() and "__pycache__" not in p.parts):
            data = fmt.tape_bytes(path) if path.name.endswith(".jsonl.gz") else path.read_bytes()
            if path.suffix != ".py":
                assert b"poisson-prove.diff/" not in data, f"{path.relative_to(root)} holds a diff document"
                assert not re.search(rb'"verdict"\s*:', data), f"{path.relative_to(root)} holds a verdict"
            if root == lab:
                text = data.decode("utf-8", "replace")
                assert not [w_ for w_ in words if w_ in text], f"the lab's {path.relative_to(root)} names the demo's {[w_ for w_ in words if w_ in text]}"


# ---------------------------------------------------------------- KD.18

@pytest.mark.server
def test_kd_18_the_comparison_runs_the_baselines_same_conversations(world: Any) -> None:
    """KD.18: Prove's seed-match statement is true, every conversation of
    the change's side has the baseline's seed, and O44 has no `null` side for a scenario that
    was run."""
    s.lab(s.DEMO)
    world.lay()
    ran = world.four()
    base = {(r["config_hash"], r["replicate_index"]): r["seed"] for r in world.rows(ran["baseline"][1]["name"])}
    for name in ("first", "all"):
        plan, job = ran[name]
        printed = world.diff(job["name"])
        assert printed["seed_identity_match"] is True and printed["unpaired_analysis"] is False, name
        rows = world.rows(job["name"])
        assert rows and all(base[(r["config_hash"], r["replicate_index"])] == r["seed"] for r in rows), name
        run_name = world.job_file(job["name"])["runs"][0]["name"]
        (sweep,) = [c for c in world.sweeps(dry=False) if kw.value_of(c, "--name") == run_name]
        assert kw.value_of(sweep, "--pair-with") == world.prove_runs(ran["baseline"][1]["name"])[0], sweep
        pairs = [p for p in world.pairs(job["result"]["name"]) if p["scenario"] in plan["covers"]]
        assert len(pairs) == plan["episodes"], (name, len(pairs))
        assert all(p["before"] is not None and p["after"] is not None for p in pairs), [p for p in pairs if not (p["before"] and p["after"])]


def sweeps_of(world: Any, job: dict) -> list[list[str]]:
    """The sweeps Prove was asked for one job's runs, dry runs left out."""
    names = {run["name"] for run in world.job_file(job["name"])["runs"]}
    return [c for c in world.sweeps(dry=False) if kw.value_of(c, "--name") in names]


@pytest.mark.server
def test_kd_18_the_one_conversation_and_the_baseline_run_on_the_recordings_salt(world: Any, fixture_demo: Any) -> None:
    """The one conversation at setup and the baseline are run with `--salt` set to
    the `run_salt` of the baseline side's tape manifest, so each conversation's seed is one a
    tape is named for. A comparison is paired with the baseline and is given no salt of its own."""
    s.lab(s.DEMO)
    salt = s.read_json(fixture_demo.root / "tapes" / "base" / "manifest.json")["run_salt"]
    assert isinstance(salt, str) and salt
    world.lay()
    ran = world.four()
    for name in ("smoke", "baseline"):
        asked = sweeps_of(world, ran[name][1])
        assert asked, name
        for sweep in asked:
            assert kw.value_of(sweep, "--salt") == salt, (name, sweep)
            assert "--pair-with" not in sweep, (name, sweep)
    for name in ("first", "all"):
        asked = sweeps_of(world, ran[name][1])
        assert asked, name
        for sweep in asked:
            assert kw.value_of(sweep, "--pair-with") and kw.value_of(sweep, "--salt") is None, (name, sweep)


@pytest.mark.server
def test_kd_18_every_sweep_passes_the_gate_setting_the_recording_ran_under(worlds: Any, gated_demo: Any) -> None:
    """Every sweep on a demo system, a plan's dry run included, passes
    `--max-mde=<design.max_mde>` from the installed demo's `demo.json`, as it is written there;
    the one conversation at setup passes `--max-mde=1`."""
    s.lab(s.DEMO)
    setting = gated_demo.manifest["design"]["max_mde"]
    world = worlds(demo=gated_demo)
    world.lay()
    ran = world.four()
    smoke = {run["name"] for run in world.job_file(ran["smoke"][1]["name"])["runs"]}
    seen = world.sweeps()
    assert len([c for c in seen if "--dry-run" not in c]) == 4 and [c for c in seen if "--dry-run" in c], seen
    for sweep in seen:
        assert len([a for a in sweep if a == "--max-mde" or a.startswith("--max-mde=")]) == 1, sweep
        if kw.value_of(sweep, "--name") in smoke:
            assert kw.value_of(sweep, "--max-mde") == "1", sweep
        elif "--dry-run" not in sweep:
            assert kw.value_of(sweep, "--max-mde") == setting, sweep
        else:
            assert kw.value_of(sweep, "--max-mde") in (setting, "1"), sweep
    for name in ("first", "all"):
        printed = world.diff(ran[name][1]["name"])
        assert printed["threshold_source"] == "recorded" and printed["threshold"] == float(setting), printed


@pytest.mark.server
def test_kd_18_a_design_with_no_gate_setting_passes_none_and_another_system_passes_neither(world: Any) -> None:
    """With no `max_mde` in the installed demo's design no sweep is given one, but a smoke's:
    one conversation a scenario can flag nothing, so on every system a smoke's dry run and sweep
    let it through at `--max-mde=1`. A system that is not the demo is given neither the
    recording's salt nor any other gate setting."""
    smoke = re.compile(r"/jobs/[^/]+-smoke-\d+/spec/")

    def gate(sweep: list[str]) -> str | None:
        """The gate setting a sweep may carry: `1` for a smoke's, none for any other."""
        return "1" if any(smoke.search(a) for a in sweep) else None

    s.lab(s.DEMO)
    world.lay()
    world.four()
    assert [c for c in world.sweeps() if gate(c)], "the demo's smoke ran no sweep"
    for sweep in world.sweeps():
        assert kw.value_of(sweep, "--max-mde") == gate(sweep), sweep
    before = len(world.sweeps())
    system, _, _ = world.plain_system()
    _, job = world.run_on(system, "baseline")
    assert job["status"] == "done", world.log(job["name"])
    mine = world.sweeps()[before:]
    assert mine
    for sweep in mine:
        assert kw.value_of(sweep, "--salt") is None and kw.value_of(sweep, "--max-mde") == gate(sweep), sweep


# ---------------------------------------------------------------- KD.19

LET_THROUGH = "Prove's default asks a design to catch a change of"
#: What every limit sentence holds, whatever its figure.
AT_LEAST = "at least 4 times in 5"


def three_surfaces(world: Any, job: dict) -> tuple[dict, str, str, dict]:
    """One finished comparison as Prove printed it, as the chat says it with its statistics behind
    `/stats`, as the MCP `job` result holds it, and as the change's page is served it (O33, asked as
    the dashboard asks; what the page draws is left to the dashboard's own tests). The limit is part
    of the answer only where nothing moved, so here the chat's own answer holds none."""
    name = job["result"]["name"]
    chat = re.sub(r"\s+", " ", world.chat("/verdict", "/stats"))
    answer = re.sub(r"\s+", " ", world.chat("/verdict"))
    assert "worse" in answer and AT_LEAST not in answer and LET_THROUGH not in answer, answer
    text, structured = world.mcp("job", {"job": job["name"]})
    page = world.as_dashboard("GET", f"/comparisons/{kw.q(name)}")
    assert page.status == 200, page.text
    return world.diff(job["name"]), chat, json.dumps([text, structured]), json.loads(page.text)


@pytest.mark.server
def test_kd_19_the_limit_sentence_is_beside_the_verdict_on_every_surface(world: Any) -> None:
    """KD.19: the words layer's one limit sentence, with the figure from that
    comparison's `diff/1`, is one step behind the verdict in the chat, where a scenario moved
    (`/stats`), and in the MCP `job` result, and the change's page is served the same figure and
    verdict. The page shows the sentence inside "How sure", which is closed until asked for, and not
    beside the verdict (`tests/f0_dashboard/test_d_change_story.py` holds what it draws); this test
    holds what it is served."""
    s.lab(s.DEMO)
    words = s.lab("poisson_labs.words")
    world.lay()
    world.done("baseline")
    _, job = world.done("compare")
    printed, chat, tool, page = three_surfaces(world, job)
    figure = limit_of(printed)
    assert figure is not None, "the fixture's comparison has scenarios that did not move"
    sentence = words.limit_sentence(figure)
    assert words.points_up(figure) in sentence
    assert "worse" in chat and sentence in chat, chat
    assert "worse" in tool and sentence in tool.replace("\\n", " "), tool
    assert page["verdict"] == "worse" and limit_of(page["prove"]) == figure
    assert sentence in [line.text for line in words.change(page, whole=True).lines], "F5's answer for what the page is served has no limit sentence"
    # the figure is that comparison's: the other comparison's surfaces say its own
    _, other = world.done("compare", all=True)
    printed2, chat2, tool2, page2 = three_surfaces(world, other)
    sentence2 = words.limit_sentence(limit_of(printed2))
    assert sentence2 in chat2 and sentence2 in tool2.replace("\\n", " ") and limit_of(page2["prove"]) == limit_of(printed2)


@pytest.mark.server
def test_kd_19_the_figure_is_proves_and_not_the_labs(world: Any) -> None:
    """KD.19: the limit on each surface is the figure of the `diff/1` Prove printed.
    The stand-in is told to print another figure for the same runs, and every surface follows it."""
    s.lab(s.DEMO)
    words = s.lab("poisson_labs.words")
    world.lay()
    world.done("baseline")
    world.how(limit=0.3141)
    _, job = world.done("compare")
    printed, chat, tool, page = three_surfaces(world, job)
    assert limit_of(printed) == 0.3141
    sentence = words.limit_sentence(0.3141)
    assert sentence in chat and sentence in tool.replace("\\n", " ") and limit_of(page["prove"]) == 0.3141


@pytest.mark.server
def test_kd_19_what_the_design_was_let_through_at_is_said_beside_the_limit(worlds: Any, gated_demo: Any) -> None:
    """On the demo, where the comparison's `diff/1` holds the gate's setting its runs kept
    (`threshold`, `threshold_source: recorded`), the words layer's one line saying Prove's
    default and what this demo's design was let through at follows the limit sentence, in the
    chat's `/stats` and in the words layer's answer for what the change's page is served. The MCP
    `job` result holds the limit as its finding's own, and neither sentence among its lines. Both of its figures are that document's and the demo's own. On the page the
    two lines are shown together inside "How sure" (closed until asked for), in this order; the
    demo's own command prints neither."""
    s.lab(s.DEMO)
    words = s.lab("poisson_labs.words")
    world = worlds(demo=gated_demo)
    world.lay()
    world.done("baseline")
    for body in ({}, {"all": True}):
        _, job = world.done("compare", **body)
        printed, chat, tool, page = three_surfaces(world, job)
        assert printed["threshold_source"] == "recorded", printed
        line = words.let_through(printed["threshold"], gated_demo.manifest["replicates"])
        assert line and line.startswith(LET_THROUGH), line
        assert f"{words.limit_sentence(limit_of(printed))} {line}" in chat, chat
        told = json.loads(json.loads(tool)[0])
        assert told["finding"]["limit"] == words.limit_sentence(limit_of(printed)), told
        assert not [one for one in told["answer"]["lines"] if AT_LEAST in one["sentence"] or LET_THROUGH in one["sentence"]], told
        said = [one.text for one in words.change(page, whole=True).lines]
        at = said.index(words.limit_sentence(limit_of(printed)))
        assert said[at + 1] == line, said
        assert page["prove"]["threshold"] == printed["threshold"] and page["prove"]["threshold_source"] == "recorded"


@pytest.mark.server
def test_kd_19_a_demo_whose_design_holds_no_setting_says_no_such_line(world: Any) -> None:
    """The line is said only where Prove's own document says the setting was the one
    both runs kept. A demo whose design holds no setting is given none, Prove's
    document says its default, and no surface says the line. Another system is never given a
    setting either, so the line is said of none."""
    s.lab(s.DEMO)
    words = s.lab("poisson_labs.words")
    world.lay()
    world.done("baseline")
    _, job = world.done("compare")
    printed, chat, tool, page = three_surfaces(world, job)
    assert printed["threshold_source"] == "default", printed
    assert words.limit_sentence(limit_of(printed)) in chat
    assert LET_THROUGH not in chat and LET_THROUGH not in tool
    assert not [one.text for one in words.change(page, whole=True).lines if LET_THROUGH in one.text]


# ---------------------------------------------------------------- KD.20

@pytest.mark.server
def test_kd_20_every_outcome_was_decided_by_a_rule_and_steps_are_captured(world: Any) -> None:
    """KD.20: on every run, each conversation's outcome was decided by one
    of the setup file's rules or by its default, never by a model: no row's deciding rule is a
    `metric` rule, no row holds a judgement, and no `judge` exchange was served. A conversation
    whose app raised is the one other case: the harness gives it `app_error` with no rule and
    keeps the error on the row. Every row holds its captured steps, and on the scenario that got
    worse they name the tool each conversation ended at. A handoff between agents is among the
    captured steps and is no tool call."""
    s.lab(s.DEMO)
    world.lay()
    ran = world.four()
    rules = tomllib.loads(world.setup_text())["rule"]
    outcomes = tomllib.loads(world.setup_text())["outcomes"]
    for name in RUNS:
        plan, job = ran[name]
        assert world.replay(job["name"])["judge_served"] is False
        for row in world.rows(job["name"]):
            held = row["meta"]["lab"]
            index = held["rule"]
            raised = held.get("error")
            if raised:
                assert index is None and row["outcome"] == "app_error", (name, row["config"], row["outcome"])
                assert raised["type"] and "message" in raised, (name, raised)
            elif index is None:
                assert row["outcome"] == outcomes["default"], (name, row["config"], row["outcome"])
            else:
                rule = rules[index]
                assert rule["when"] != "metric" and rule["outcome"] == row["outcome"], (name, rule)
            assert held["judgements"] == [], "a model's judgement is on a row"
            assert held["calls"].get("judge", 0) == 0
            spans = row["meta"]["trace"]["spans"]
            assert spans, f"{name}: a conversation with no captured step"
            assert [sp["name"] for sp in s.tool_calls(spans)] == held["tools_called"]
            assert s.tool_calls(spans), (name, row["config"])
    worse = moved(world.diff(ran["first"][1]["name"]))[0]["config"]["scenario"]
    ended_at = [[sp["name"] for sp in s.tool_calls(r["meta"]["trace"]["spans"])][-1]
                for r in world.rows(ran["first"][1]["name"]) if r["config"]["scenario"] == worse]
    assert ended_at and all(ended_at), f"a conversation of the scenario that got worse ends at no named tool: {ended_at}"
    for run in world.api.items(f"/systems/{world.sys}/runs"):
        assert run["captured"]["steps"] is True, run["name"]


# ---------------------------------------------------------------- KD.21

@pytest.mark.server
def test_kd_21_two_fresh_folders_give_the_same_verdict_counts_and_limit(worlds: Any) -> None:
    """KD.21: run twice, each time in a fresh folder with a fresh home, the demo gives the same
    verdict word, the same counts and the same limit, for the first comparison and for "Run all
    instead"."""
    s.lab(s.DEMO)
    seen = []
    for _ in range(2):
        world = worlds()
        world.lay()
        ran = world.four()
        one = {}
        for name in ("first", "all"):
            printed = world.diff(ran[name][1]["name"])
            cells = sorted((c["config"]["scenario"], c["verdict"], c["events_a"], c["n_a"], c["events_b"], c["n_b"])
                           for panel in printed["by_event"].values() for c in panel["cells"])
            one[name] = (printed["verdict"], cells, limit_of(printed), printed["seed_identity_match"])
        one["resolved"] = [sorted((r["config"]["scenario"], r["replicate_index"], r["seed"], r["outcome"]) for r in world.rows(ran[n][1]["name"]))
                           for n in RUNS]
        seen.append(one)
    assert seen[0] == seen[1]
    assert seen[0]["first"][0] == "worse"
