"""Fixes to the local server, each held by a test written before its fix. The frozen files of
this folder are left as they are.

1. A plan that names scenarios, on a Prove with no scenario filter, never puts them to Prove as
   words it would refuse: the job's own Prove spec holds them.
2. `--max-cost` is passed to no Prove command, whether its spec declares `[cost]` or not: the
   gateway holds the cap.
3. No exit 3 of Prove's is read as a cap stop: the job fails with Prove's own line.
4. O17 moves the registration's digest and never its accept time.
   O13's citation-only write follows the same rule: only a file that was as accepted.
5. `ls-files` is in the server's list of read-only git commands, and git is asked
   nothing outside that list.
6. F7 exports its sentences, its core-change check and its `ran` line, and the server uses them.
7. A job's last log line is written before the job is seen ended, and a log read while a line is
   being written loses nothing (the cause of the flaky `test_f0_53_…[O42]`).
8. A setup file's scenarios are read as `[[scenarios]]` tables, as the change library reads them
   (with the two tests in `test_f0_real_setup.py` that read them); the old `[scenarios] ids` form
   is a problem the setup check names, and never a list of scenarios.
9. No Trace command carries `--config` (it is the path of a `trace.toml`). "Where runs die" asked
   for one scenario of a run that holds several is read through Trace's own filter,
   `--scenario NAME` (poisson-trace 0.3.0 and later); a run that holds the scenario alone is read
   whole.

Real Prove's refusals are played by `prove_as_it_is.py`, beside this file.
"""

from __future__ import annotations

import hashlib
import json
import re
import shlex
import subprocess
import sys
import threading
import urllib.parse
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from f0_cap import reach_cap
from f0_support import Lab, edit_rows, q, shared_support, value_of, wait
from gateway_watch import watch_gateways

HERE = Path(__file__).resolve().parent
SRC = HERE.parents[1] / "src" / "poisson_labs"
UNPRICED_SWEEP = {
    "schema": "poisson-prove.sweep/1", "verdict": "plan", "sentence": "This plan can catch a change of 50 points or more.",
    "run_id": None, "run_name": None,
    "plan": {"rollouts": 6, "cells": 2, "replicates": 3, "backend": "local", "target": "agent/app.py:answer",
             "cost": "your agent's own calls are not priced", "lines": ["6 rollouts"]},
    "cost": {"compute_usd": 0.0, "agent_usd_per_rollout": None, "agent_usd": None, "agent_basis": None,
             "total_usd": None, "cap_usd": None},
    "design_mde": 0.5, "next": [],
}


def as_it_is(lab: Lab, **how: Any) -> None:
    """Put real Prove's refusals in front of the frozen stand-in, for this lab."""
    (lab.tools.folder / "as_it_is.json").write_text(json.dumps(how), encoding="utf-8")
    command = lab.tools.bin / "poisson-prove"
    command.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{HERE / "prove_as_it_is.py"}" "$@"\n', encoding="utf-8")
    command.chmod(0o755)


def sweeps(lab: Lab, *, dry: bool) -> list[list[str]]:
    return [c for c in lab.ran("poisson-prove") if "sweep" in c and ("--dry-run" in c) == dry]


def log_lines(lab: Lab, job: str) -> list[str]:
    return [one["line"] for one in lab.api.items(f"/jobs/{q(job)}/log")]


# ---------------------------------------------------------------- 1. scenarios, and no filter


def spec_scenarios(lab: Lab, job: str) -> list[str]:
    """The scenario axis's values in the Prove spec a job ran on."""
    import tomllib

    spec = tomllib.loads((lab.home / "jobs" / job / "spec" / "prove.toml").read_text(encoding="utf-8"))
    return spec["axes"]["scenario"]["values"]


def spec_words(lab: Lab, command: list[str]) -> list[str]:
    return [a for a in command if a.endswith("prove.toml")]


@pytest.mark.parametrize("which", ["baseline", "compare"])
def test_fix_1_scenarios_on_a_prove_with_no_filter_make_a_plan_that_is_not_ready(labs: Any, which: str) -> None:
    """One scenario (the fixture's baseline plan) or two (its compare plan), on a Prove that has
    no scenario filter: the scenarios are never guessed and never put to Prove as words it would
    refuse. F11.49 puts the plan's scenarios in the job's own spec, so such a plan is made ready,
    with its figures, and its job runs exactly those scenarios. There is no `no_scenario_filter`
    plan; the test keeps an older name, so its id stays."""
    lab = labs()
    as_it_is(lab, no_filter=True)
    asked = lab.fx.plans[which]["scenarios"]
    p = shared_support.plan(lab.api, lab.fx, which)
    assert p["ready"] is True and p["not_ready"] is None, p["not_ready"]
    assert p["scenarios"] == asked and p["covers"] == asked
    assert None not in (p["sweep"], p["estimate_usd"], p["episodes"], p["ran"]), "a ready plan without its figures"
    [dry] = sweeps(lab, dry=True)[-1:]
    assert not [a for a in dry if a.startswith("scenario=") or a in asked], f"the dry run was given the scenarios as words: {dry}"
    assert [Path(a).parent for a in spec_words(lab, dry)] == [lab.home / "jobs" / p["name"] / "spec"], dry
    assert "prove.toml" not in p["ran"] and "scenario=" not in p["ran"], p["ran"]
    job = wait(lab.api, shared_support.start(lab.api, p["name"]).must_be(202).json["name"])
    assert job["status"] == "done", job
    [ran] = sweeps(lab, dry=False)
    assert not [a for a in ran if a.startswith("scenario=") or a in asked], f"the sweep was given the scenarios as words: {ran}"
    assert [Path(a) for a in spec_words(lab, ran)] == [lab.home / "jobs" / job["name"] / "spec" / "prove.toml"], ran
    assert spec_scenarios(lab, job["name"]) == asked, "the job's spec does not hold exactly the plan's scenarios"


def test_fix_1_no_scenario_is_ever_given_to_a_sweep_that_runs_when_prove_refuses_them(labs: Any) -> None:
    """With no filter, the only sweep that ever carries a scenario is a dry run."""
    lab = labs()
    as_it_is(lab, no_filter=True)
    shared_support.plan(lab.api, lab.fx, "compare")
    p, job = shared_support.run_to_end(lab.api, lab.fx, "smoke")
    assert p["ready"] is True and job["status"] == "done", (p["not_ready"], job)
    ran = sweeps(lab, dry=False)
    assert len(ran) == 1 and not [a for a in ran[0] if a.startswith("scenario=")]


def test_fix_1_a_plan_with_no_scenarios_is_ready_as_before(labs: Any) -> None:
    """A Prove with no scenario filter: a plan with no scenarios is ready, with its sweep.
    A plan with no scenarios covers the setup's whole list, so it is planned after a baseline of the
    whole list has run (`baseline_for`), and covers only scenarios its baseline ran."""
    lab = labs()
    as_it_is(lab, no_filter=True)
    shared_support.baseline_for(lab.api, lab.fx, "compare", scenarios=None)
    p = shared_support.plan(lab.api, lab.fx, "compare", scenarios=None)
    assert p["ready"] is True and p["not_ready"] is None and p["sweep"] is not None


def test_fix_1_a_prove_that_takes_the_scenarios_plans_as_before(lab: Lab) -> None:
    """The frozen stand-in takes scenario ids: the plan is ready and its job runs those alone.
    By F11.49 "those alone" is the job's own spec, whose scenario axis holds exactly
    the plan's scenarios; the sweep carries no `scenario=` word, only that spec's path."""
    p, job = shared_support.run_to_end(lab.api, lab.fx, "compare")
    assert p["ready"] is True and job["status"] == "done"
    ran = sweeps(lab, dry=False)[-1]
    asked = lab.fx.plans["compare"]["scenarios"]
    assert not [a for a in ran if a.startswith("scenario=") or a in asked], f"the sweep was given the scenarios as words: {ran}"
    assert [Path(a) for a in spec_words(lab, ran)] == [lab.home / "jobs" / job["name"] / "spec" / "prove.toml"], ran
    assert spec_scenarios(lab, job["name"]) == asked


REFUSED_LINE = "prove.toml, line 3: target is missing"   # prove_as_it_is.py's line for `refuse_all`


def test_fix_1_a_dry_run_prove_refuses_for_another_reason_is_still_tool_failed(labs: Any) -> None:
    """A dry run Prove refuses for a reason that is not the scenarios is Prove's refusal, never
    a scenario problem: with or without scenarios the answer is the same. By F11.5 a refused dry
    run (exit 1) makes the plan, not ready, `prove_refused`, its sentence carrying Prove's own
    last line, with no figures, and it cannot be started; it is not 503 `tool_failed`. The test
    keeps an older name, so its id stays."""
    lab = labs()
    as_it_is(lab, refuse_all=True)
    for which in ("compare", "smoke"):
        p = shared_support.make_plan(lab.api, lab.fx, which).must_be(201).json
        assert p["ready"] is False and p["not_ready"]["reason"] == "prove_refused", (which, p["not_ready"])
        assert REFUSED_LINE in p["not_ready"]["sentence"], (which, p["not_ready"])
        assert (p["sweep"], p["estimate_usd"], p["episodes"]) == (None, None, None), (which, "figures from a refused dry run")
        before = shared_support.names(lab.api, "/jobs")
        shared_support.start(lab.api, p["name"]).must_be_error(409, "refused", "not_ready")
        assert shared_support.names(lab.api, "/jobs") == before
    assert not sweeps(lab, dry=False), "a sweep was started on a plan Prove refused"


def figure_in(text: str, figure: str) -> bool:
    """Whether a document holds `figure` where a figure could have been carried into it: a value
    that is the figure itself (a number, or a string of it), or the figure as a whole word of a
    string that is prose. A string with no space in it (a digest, a key, a URL, a port) is
    never prose, so a figure that happens to be part of one is not a figure carried into the
    document. Text that is not JSON is read as prose."""
    try:
        doc = json.loads(text)
    except ValueError:
        doc = text
    word = re.compile(rf"(?<![0-9A-Za-z.]){re.escape(figure)}(?![0-9A-Za-z]|\.[0-9])")

    def holds(value: object) -> bool:
        if isinstance(value, dict):
            return any(holds(k) or holds(v) for k, v in value.items())
        if isinstance(value, list):
            return any(holds(v) for v in value)
        if isinstance(value, bool) or value is None:
            return False
        if isinstance(value, (int, float)):
            return str(value) == figure
        held = str(value)
        return held == figure or (" " in held and word.search(held) is not None)

    return holds(doc)


@pytest.mark.parametrize("which", ["baseline", "compare"])
def test_fix_1_a_refused_dry_run_quotes_proves_error_line_not_its_next_step(labs: Any, which: str) -> None:
    """Prove's error: line on every kind: when Prove refuses a
    baseline's or a comparison's dry run with its two-line refusal, an `error:` line and then a
    `next:` step, the plan is not ready, `prove_refused`, and its sentence quotes the `error:`
    line, never the `next:` step: no figure of that line is anywhere in the plan, as the demo
    recording's kind already holds (DR.9)."""
    from prove_as_it_is import REFUSED_WITH_NEXT

    lab = labs()
    as_it_is(lab, refuse_with_next=True)
    reply = shared_support.make_plan(lab.api, lab.fx, which).must_be(201)
    p = reply.json
    assert p["ready"] is False and p["not_ready"]["reason"] == "prove_refused", (which, p["not_ready"])
    assert REFUSED_WITH_NEXT[0] in p["not_ready"]["sentence"], (which, p["not_ready"])
    # A figure is looked for where one could have been carried, not inside a digest, a port or
    # a path the plan holds: those are made fresh each run and can hold any run of digits.
    text = reply.raw.decode("utf-8")
    for figure in ("6417", "0.8765"):
        assert not figure_in(text, figure), f"{which}: {figure!r} from Prove's next: line is in the plan"
    assert "next:" not in text, f"{which}: Prove's next: line is in the plan"
    assert (p["sweep"], p["estimate_usd"], p["episodes"]) == (None, None, None), (which, "figures from a refused dry run")


# ---------------------------------------------------------------- 2. --max-cost, and [cost]


def test_fix_2_a_spec_with_no_cost_section_is_never_given_max_cost(labs: Any) -> None:
    """Prove refuses `--max-cost` on a spec that declares no `[cost]`. The plan is made, its job
    runs, and no sweep, dry or not, carried the flag."""
    lab = labs(sweep=json.dumps(UNPRICED_SWEEP, indent=2) + "\n")
    as_it_is(lab, no_cost=True)
    p, job = shared_support.run_to_end(lab.api, lab.fx, "smoke")
    assert p["ready"] is True and p["estimate_usd"] is None and p["cap_usd"] == lab.fx.plans["smoke"]["cap_usd"]
    assert job["status"] == "done", log_lines(lab, job["name"])
    assert sweeps(lab, dry=True) and len(sweeps(lab, dry=False)) == 1
    assert not [c for c in lab.ran("poisson-prove") if value_of(c, "--max-cost")]


def test_fix_2_a_spec_with_a_cost_section_is_given_no_max_cost_either(lab: Lab, monkeypatch: Any) -> None:
    """The frozen stand-in's document prices a rollout, as a spec with `[cost]` does. The plan's
    document is its one dry run, asked without `--max-cost`; the job's sweep carries no
    `--max-cost`; and the job's gateway is given the plan's cap, which it holds."""
    gateways = watch_gateways(monkeypatch)
    p, job = shared_support.run_to_end(lab.api, lab.fx, "smoke")
    assert job["status"] == "done"
    assert Decimal(p["estimate_usd"]) > 0, "the plan is not priced, so this holds nothing of a priced one"
    assert len(sweeps(lab, dry=True)) == 1, "the plan's dry run was asked more than once"
    assert len(sweeps(lab, dry=False)) == 1
    assert not [c for c in lab.ran("poisson-prove") if "--max-cost" in c or value_of(c, "--max-cost")]
    assert "--max-cost" not in p["ran"]
    assert [g["cap_usd"] for g in gateways] == [p["cap_usd"]], "the job's gateway was not given the plan's cap"


# ---------------------------------------------------------------- 3. exit 3 is not the cap


@pytest.mark.parametrize("printed", ["none", "no_key", "max_rollouts"])
def test_fix_3_an_exit_3_is_a_failed_job_with_proves_own_line(labs: Any, printed: str) -> None:
    """Prove's exit 3 with no document, with a document that names no stop, or stopped by
    `--max-rollouts`: the job fails, says what Prove said, and makes no comparison."""
    from prove_as_it_is import ALL_ERRORED_LINE

    lab = labs()
    as_it_is(lab, exit_3=printed)
    _, job = shared_support.run_to_end(lab.api, lab.fx, "compare")
    assert (job["status"], job["stop_reason"], job["result"]) == ("failed", None, None)
    lines = log_lines(lab, job["name"])
    assert lines[-1].endswith(ALL_ERRORED_LINE), lines
    assert not [line for line in lines if "cap" in line.lower()]
    lab.api.get(f"/comparisons/{q(job['name'])}").must_be_error(404, "not_found")
    assert not [c for c in lab.ran("poisson-prove") if "diff" in c or "check" in c]


def test_fix_3_the_cap_stop_is_the_gateways_and_no_document_of_proves(tmp_path: Path) -> None:
    """In place of `test_fix_3_the_cap_stop_is_read_from_proves_document_alone`: the one cap
    stop is the gateway's. Prove is interrupted and prints no document; OT31 and F0.59 hold it
    on F11's fixture system."""
    world, job, _ = reach_cap(tmp_path)
    try:
        assert (job["status"], job["stop_reason"]) == ("stopped", "cap")
    finally:
        world.close()


# ---------------------------------------------------------------- 4. O17 and the registration


def registration(lab: Lab) -> dict:
    return json.loads((lab.folder / ".poisson" / "lab" / "registration.json").read_text(encoding="utf-8"))


def digest_of_setup(lab: Lab) -> str:
    return hashlib.sha256((lab.folder / "poisson.toml").read_bytes()).hexdigest()


def send(lab: Lab, **body: Any) -> Any:
    return lab.api.put(f"/systems/{lab.s}/send", {"send": True, "tool_names": "clear", "key_env": None, "by": "Sam Tester", **body})


def test_fix_4_o17_moves_the_digest_and_not_the_accept_time(lab: Lab) -> None:
    before = registration(lab)
    assert before["setup_sha256"] == digest_of_setup(lab) and before["accepted_at"] is not None
    send(lab).must_be(200)
    after = registration(lab)
    assert digest_of_setup(lab) != before["setup_sha256"], "O17 wrote nothing"
    assert after["setup_sha256"] == digest_of_setup(lab)
    assert after == {**before, "setup_sha256": after["setup_sha256"]}, "something other than the digest moved"
    assert list(after) == list(before)
    assert lab.api.get(f"/systems/{lab.s}/setup").must_be(200).json["accepted_at"] == lab.fx.registration["accepted_at"]
    # A change of tool_names alone writes the file too, and the digest follows it again.
    send(lab, tool_names="keyed").must_be(200)
    assert registration(lab) == {**before, "setup_sha256": digest_of_setup(lab)}


def test_fix_4_o17_that_writes_nothing_moves_nothing(lab: Lab) -> None:
    send(lab).must_be(200)
    held = (lab.folder / ".poisson" / "lab" / "registration.json").stat()
    send(lab).must_be(200)
    now = (lab.folder / ".poisson" / "lab" / "registration.json").stat()
    assert (held.st_ino, held.st_mtime_ns) == (now.st_ino, now.st_mtime_ns)


def test_fix_4_a_file_changed_since_it_was_accepted_is_not_made_to_read_as_accepted(lab: Lab) -> None:
    """The digest follows O17's own write. It never takes in an edit nobody accepted: a file
    that differed from the accepted one before O17 still differs after."""
    setup = lab.folder / "poisson.toml"
    setup.write_bytes(setup.read_bytes() + b"\n# edited by hand, not accepted\n")
    before = registration(lab)
    assert before["setup_sha256"] != digest_of_setup(lab)
    send(lab).must_be(200)
    assert registration(lab) == before


def applied_by_o13(lab: Lab) -> list[dict]:
    return lab.api.get(f"/systems/{lab.s}/setup/changes").must_be(200).json["applied"]


def test_fix_4_o13s_citation_write_moves_the_digest_of_a_file_that_was_as_accepted(labs: Any) -> None:
    lab = labs("setup_pending")
    before = registration(lab)
    assert before["setup_sha256"] == digest_of_setup(lab)
    assert len(applied_by_o13(lab)) == 1
    assert digest_of_setup(lab) != before["setup_sha256"], "O13 wrote nothing"
    assert registration(lab) == {**before, "setup_sha256": digest_of_setup(lab)}


def test_fix_4_o13s_citation_write_never_takes_in_an_edit_nobody_accepted(labs: Any) -> None:
    """The citation still moves in the file. The registration stays byte for byte as it was: a
    file that differed from the accepted one before O13 still differs after."""
    lab = labs("setup_pending")
    setup = lab.folder / "poisson.toml"
    setup.write_bytes(setup.read_bytes() + b"\n# edited by hand, not accepted\n")
    record = lab.folder / ".poisson" / "lab" / "registration.json"
    before, edited = record.read_bytes(), digest_of_setup(lab)
    assert registration(lab)["setup_sha256"] != edited
    assert len(applied_by_o13(lab)) == 1
    assert digest_of_setup(lab) != edited, "O13 did not move the citation"
    assert record.read_bytes() == before
    assert registration(lab)["setup_sha256"] != digest_of_setup(lab)


# ---------------------------------------------------------------- 5. the read-only git list


def test_fix_5_ls_files_is_in_the_servers_git_list() -> None:
    from poisson_labs.server import _tools as tools

    assert "ls-files" in tools.GIT_READS
    assert set(tools.GIT_READS) == {"rev-parse", "status", "diff", "log", "cat-file", "hash-object", "ls-files"}


def test_fix_5_git_answers_ls_files_and_writes_nothing(lab: Lab, tmp_path: Path) -> None:
    from f0_support import stamp
    from poisson_labs.server import _tools as tools

    repo = tmp_path / "checkout"
    repo.mkdir()
    (repo / "kept.txt").write_text("kept\n", encoding="utf-8")
    (repo / "loose.txt").write_text("loose\n", encoding="utf-8")
    quiet = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL, "check": True, "cwd": repo}
    subprocess.run(["git", "init", "-q"], **quiet)
    subprocess.run(["git", "add", "kept.txt"], **quiet)
    before = stamp(repo, skip=())
    assert tools.git(repo, "ls-files") == "kept.txt\n"
    assert stamp(repo, skip=()) == before, "git ls-files wrote under the checkout"


@pytest.mark.parametrize("verb", ["checkout", "stash", "add", "commit", "reset", "clean", "config", "fetch", "worktree", "push"])
def test_fix_5_git_is_asked_nothing_outside_the_list(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, verb: str) -> None:
    """A verb outside the list is the server's own defect: it is refused before git is started,
    with the options that come before a verb read past."""
    from poisson_labs.server import _tools as tools

    started: list[Any] = []
    monkeypatch.setattr(tools.subprocess, "run", lambda *a, **k: started.append(a) or pytest.fail("git was started"))
    for before in ((), ("--literal-pathspecs", "-c", "core.quotepath=false")):
        with pytest.raises(ValueError):
            tools.git(tmp_path, *before, verb, "x")
    assert not started


def test_fix_5_every_git_command_in_the_servers_source_is_in_the_list() -> None:
    from poisson_labs.server import _tools as tools

    asked = set()
    for file in sorted((SRC / "server").glob("*.py")):
        for call in re.findall(r"\bgit\((?:self\.)?folder,([^\n]*)", file.read_text(encoding="utf-8")):
            words = re.findall(r'"([^"]+)"', call)
            verb = next((w for w in words if re.fullmatch(r"[a-z][a-z-]*", w)), None)
            if verb is not None:
                asked.add(verb)
    assert asked and asked <= set(tools.GIT_READS), sorted(asked - set(tools.GIT_READS))


# ---------------------------------------------------------------- 6. F7's three, exported


def test_fix_6_f7_exports_its_sentences_its_core_check_and_its_ran_line() -> None:
    from poisson_labs import downstream
    from poisson_labs.downstream import _sentences

    for name in ("sentences", "core_change_cannot_be_ruled_out", "ran_line"):
        assert name in downstream.__all__ and hasattr(downstream, name), name
    assert downstream.sentences is _sentences
    assert callable(downstream.core_change_cannot_be_ruled_out) and callable(downstream.ran_line)


def test_fix_6_the_server_reaches_into_none_of_f7s_private_names() -> None:
    """The server imports the package and nothing under it, and keeps no copy of the two
    functions."""
    from poisson_labs.server import _tools as tools

    for file in sorted((SRC / "server").glob("*.py")):
        text = file.read_text(encoding="utf-8")
        assert not re.search(r"poisson_labs\.downstream\.\w", text), file.name
        assert not re.search(r"from\s+poisson_labs\.downstream\s+import\s+_|from\s+\.\.downstream\.", text), file.name
    assert not hasattr(tools, "downstream_ran")
    assert "AskWorkingTree(since=None)" not in (SRC / "server" / "_tools.py").read_text(encoding="utf-8")


def test_fix_6_o19s_ran_is_f7s_line(lab: Lab, monkeypatch: pytest.MonkeyPatch) -> None:
    from poisson_labs import downstream

    body = lab.fx.manifest["upstream"]["cases"][0]["request"]
    first = lab.api.post(f"/systems/{lab.s}/downstream", body).must_be(200).json["ran"]
    assert first.startswith("poisson-graph downstream ")
    seen: list[Any] = []
    monkeypatch.setattr(downstream, "ran_line", lambda call: seen.append(call) or "the line F7 gave")
    assert lab.api.post(f"/systems/{lab.s}/downstream", body).must_be(200).json["ran"] == "the line F7 gave"
    assert len(seen) == 1 and seen[0]["setup"] == str(lab.folder / "poisson.toml")


def test_fix_6_a_jobs_core_check_is_f7s(lab: Lab, monkeypatch: pytest.MonkeyPatch) -> None:
    """A job hands the time the core last changed to F7 through F7's own exported entry, once,
    and keeps no copy of F7's logic. The job does not ask F7's working-tree check (that check is
    a question's); it works the time out from the core digests of the runs and passes it to F7's
    `write_runs`. Here the job's run is the newest
    and its digest is the tree's, so the time is that run's start in Prove's store."""
    from poisson_labs import downstream
    from poisson_labs.server import _tools as tools

    checks: list[Any] = []
    seen: list[dict[str, Any]] = []
    real = downstream.write_runs
    monkeypatch.setattr(downstream, "core_change_cannot_be_ruled_out", lambda call: checks.append(call) or False)
    monkeypatch.setattr(downstream, "write_runs", lambda setup, **kw: seen.append({"setup": setup, **kw}) or real(setup, **kw))
    _, job = shared_support.run_to_end(lab.api, lab.fx, "smoke")
    assert job["status"] == "done"
    assert checks == [], "a job asked F7's working-tree check, which is a question's"
    [run] = json.loads((lab.home / "jobs" / job["name"] / "job.json").read_text(encoding="utf-8"))["runs"]
    assert re.fullmatch(r"[0-9a-f]{64}", run["core_sha256"] or ""), run
    started = json.loads((Path(tools.store_of(lab.folder)) / run["prove_run"] / "manifest.json").read_text(encoding="utf-8"))["created_at"]
    assert len(seen) == 1 and Path(seen[0]["setup"]) == lab.folder / "poisson.toml", seen
    assert seen[0]["core_changed_at"] == wire_time(started), (seen[0]["core_changed_at"], started)


def wire_time(text: str) -> Any:
    from datetime import datetime, timezone

    return datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def test_fix_6_a_refusals_sentence_is_f7s(monkeypatch: pytest.MonkeyPatch) -> None:
    from poisson_labs import downstream
    from poisson_labs.server import _tools as tools

    (who, reason), (sentence, _) = next(iter(downstream.sentences.REFUSALS.items()))
    assert tools.refusal_sentence(who, reason) == sentence
    monkeypatch.setitem(downstream.sentences.REFUSALS, (who, reason), ("A sentence put there by the test.", None))
    assert tools.refusal_sentence(who, reason) == "A sentence put there by the test."


# ---------------------------------------------------------------- 7. the log and the ended job


class OneJobLab:
    """What the job runner needs of a lab, with every save and log line kept in order."""

    def __init__(self, kind: str) -> None:
        self.lock = threading.RLock()
        self.jobs = {"job-1": {"job": {"status": "queued", "kind": kind, "progress": {}}, "asks": "x", "plan": None}}
        self.lines: list[str] = []
        self.saved: list[tuple[str, list[str]]] = []
        self.served_when_saved: list[str] = []

    def stamp(self) -> str:
        return "2026-11-25T12:00:00Z"

    def save_job(self, name: str, job: Any = None) -> None:
        """`job` is the job as it is to be written, when that is not yet the job as it is served."""
        written = self.jobs[name]["job"] if job is None else job
        self.saved.append((written["status"], list(self.lines)))
        self.served_when_saved.append(self.jobs[name]["job"]["status"])

    def log(self, name: str, line: str) -> None:
        self.lines.append(line)


@pytest.mark.parametrize("kind", ["propose", "import"])
def test_fix_7_a_jobs_last_line_is_in_its_log_before_it_is_seen_ended(kind: str) -> None:
    """The cause of the flaky F0.53: the job was saved `failed` and its line logged after, so a
    client that saw `failed` could read an empty log. The line now comes first."""
    from poisson_labs.server import _jobs as jobs

    lab = OneJobLab(kind)
    worker = jobs.Worker(lab)
    worker._engine("job-1", lab.jobs["job-1"])
    ended = [(status, lines) for status, lines in lab.saved if status == "failed"]
    assert len(ended) == 1
    assert ended[0][1] == [jobs.PROPOSER_ABSENT if kind == "propose" else jobs.READER_ABSENT]
    # Asked to end again, an ended job gains no second line.
    worker._end("job-1", "failed", line="A second line.")
    assert len(lab.lines) == 1


@pytest.mark.parametrize("kind", ["propose", "import"])
def test_fix_7_an_ended_job_is_whole_on_disk_before_it_is_served_as_ended(kind: str) -> None:
    """The cause of the flaky F0.20: a job was served as ended while its `job.json` was still
    being written, so a client that saw it ended could list the job's folder and find the
    temporary file of that write. The file is written first, and the job served as ended after."""
    from poisson_labs.server import _jobs as jobs

    lab = OneJobLab(kind)
    jobs.Worker(lab)._engine("job-1", lab.jobs["job-1"])
    assert [status for status, _ in lab.saved] == ["failed"]
    assert lab.served_when_saved == ["queued"], "the job was served as ended before its file was written"
    assert lab.jobs["job-1"]["job"]["status"] == "failed" and lab.jobs["job-1"]["job"]["ended_at"]


def test_fix_7_a_job_stopped_while_it_waits_is_written_before_it_is_served_as_stopped() -> None:
    from poisson_labs.server import _jobs as jobs

    lab = OneJobLab("import")
    worker = jobs.Worker(lab)
    worker.queue.append("job-1")
    worker.stop("job-1")
    assert lab.saved == [("stopped", ["Stopped before it started."])] and lab.served_when_saved == ["queued"]
    assert lab.jobs["job-1"]["job"]["status"] == "stopped" and lab.jobs["job-1"]["job"]["stop_reason"] == "person"


def test_fix_7_a_log_read_while_a_line_is_written_loses_nothing(lab: Lab, monkeypatch: pytest.MonkeyPatch) -> None:
    """The second way the same test could read an empty log: a read that found no log in memory
    read the file, and put its empty list over the line a job had written meanwhile."""
    from poisson_labs.server import _files as files

    held = lab.backend._running.lab if hasattr(lab.backend._running, "lab") else None
    assert held is not None, "the served lab is not reachable from the loader"
    name, real = "import-77", files.read_text
    writer: list[threading.Thread] = []

    def slow_read(path: Any) -> Any:
        text = real(path)
        if Path(path).name == "log.jsonl" and not writer:
            # The file is read, and before the reader keeps what it read a job writes a line.
            writer.append(threading.Thread(target=held.log, args=(name, "The one line.")))
            writer[0].start()
            writer[0].join(1.0)          # with the read under the lab's lock, the writer waits its turn
        return text

    monkeypatch.setattr(files, "read_text", slow_read)
    held.read_log(name)
    writer[0].join(10)
    assert [one["line"] for one in held.read_log(name)] == ["The one line."]
    monkeypatch.setattr(files, "read_text", real)
    held.logs.pop(name)
    assert [one["line"] for one in held.read_log(name)] == ["The one line."], "the file lost the line"


# ---------------------------------------------------------------- 8. [[scenarios]] tables

SCENARIO_SENTENCE = "[[scenarios]] is one table for each scenario, each with an id."


def check(lab: Lab, text: str) -> list[dict]:
    return lab.api.post("/setup/check", {"system": lab.fx.system, "text": text}).must_be(200).json["problems"]


def without_scenarios(text: str) -> str:
    """The text with every `[[scenarios]]` table taken out, each with all its keys.

    Each table of the fixture's file (poisson-contract-tests 1.1.7 and later) holds its `input`
    as well as its `id`, as the open harness's loader requires, so the whole table goes."""
    kept = re.sub(r'\[\[scenarios\]\]\n(?:[^\[\n][^\n]*\n)*\n?', "", text)
    assert "[[scenarios]]" not in kept and kept != text
    return kept


def test_fix_8_the_scenarios_cite_is_the_first_tables(lab: Lab) -> None:
    text = lab.fx.setup_text
    first = f'[[scenarios]]\nid = "{lab.fx.scenarios[0]}"\n'
    assert text.count(first) == 1
    cited = text.replace(first, f'[[scenarios]]\nid = "{lab.fx.scenarios[0]}"  # scenarios/first.yaml:3\n')
    from poisson_labs.server import _setup as setups

    parsed = setups.Setup(cited.encode("utf-8")).parsed()
    assert parsed["scenarios"] == {"ids": lab.fx.scenarios, "cite": "scenarios/first.yaml:3"}
    assert setups.Setup(text.encode("utf-8")).parsed()["scenarios"] == {"ids": lab.fx.scenarios, "cite": None}


def test_fix_8_the_old_form_is_a_problem_and_names_no_scenario(lab: Lab) -> None:
    """`[scenarios] ids = [...]` is the form the change library refuses. The check names it at its
    line, and the server reads no scenario from it."""
    from poisson_labs.server import _setup as setups

    old = without_scenarios(lab.fx.setup_text) + '\n[scenarios]\nids = ["refund-simple", "order-status"]\n'
    problems = check(lab, old)
    assert [(p["key"], p["sentence"]) for p in problems] == [("scenarios", SCENARIO_SENTENCE)]
    assert problems[0]["line"] == old.splitlines().index("[scenarios]") + 1
    assert setups.Setup(old.encode("utf-8")).scenarios == []


@pytest.mark.parametrize("table", ['[[scenarios]]\nname = "no-id"\n', '[[scenarios]]\nid = 7\n', '[[scenarios]]\nid = ""\n'])
def test_fix_8_a_scenario_table_with_no_id_is_a_problem(lab: Lab, table: str) -> None:
    text = lab.fx.setup_text + "\n" + table
    problems = check(lab, text)
    # The check's own problem comes first, at the table with no id; the
    # loader a run uses may add its own refusal of the same table after it.
    assert [(p["key"], p["sentence"]) for p in problems[:1]] == [("scenarios", SCENARIO_SENTENCE)]
    assert problems[0]["line"] == len(text.splitlines()) - 1, "the problem is at the table that has no id"
    assert all(p["key"].startswith("scenarios") for p in problems), problems
    assert [p["sentence"] for p in problems].count(SCENARIO_SENTENCE) == 1


def test_fix_8_a_file_with_no_scenarios_has_no_problem_and_no_scenario(lab: Lab) -> None:
    """A file with no scenarios is one a run's loader refuses, so the check
    gives the loader's one problem for it, with no line; it still reads no scenario from it."""
    from poisson_labs.server import _setup as setups

    text = without_scenarios(lab.fx.setup_text)
    assert check(lab, text) == [{"line": None, "key": "scenarios", "sentence": "[scenarios] is missing."}]
    assert setups.Setup(text.encode("utf-8")).scenarios == []
    assert check(lab, lab.fx.setup_text) == []


# ---------------------------------------------------------------- 9. One scenario of a run, through Trace's filter

ONE = "refund-simple"
SWAP = "cs-agents-compare-12"


def only(scenario: str, *runs: str) -> Any:
    """A fixture whose named runs hold that scenario's conversations and no other."""
    def mutate(folder: Path) -> None:
        for run in runs:
            edit_rows(run, lambda rows: rows.__setitem__(slice(None), [r for r in rows if r["scenario"] == scenario]))(folder)

    return mutate


def trace_commands(lab: Lab) -> list[list[str]]:
    return lab.ran("poisson-trace")


def scenario_of(command: list[str]) -> str | None:
    """The name a Trace command gives `--scenario`, or `None` when it reads whole runs."""
    assert "--scenario" not in command, "a name on its own is read as an option when it begins with a dash"
    return next((word.removeprefix("--scenario=") for word in command if word.startswith("--scenario=")), None)


def reached(steps: list[dict]) -> int:
    return steps[0]["reached"]


def test_fix_9_a_trace_read_for_one_scenario_of_many_is_read_through_traces_filter(lab: Lab) -> None:
    """The captured run holds four scenarios. Asked for one, O36 and O37 answer for that one:
    Trace is run with `--scenario`, its document says which scenario it read and how many of the
    run's rows that is, and the server's own counts are of those rows alone.

    Trace has a scenario filter from poisson-trace 0.3.0."""
    run = lab.captured
    rows = lab.rows(run)
    mine = [row for row in rows if row["scenario"] == ONE]
    assert len({row["scenario"] for row in rows}) > 1 and 0 < len(mine) < len(rows)
    one = lab.api.get(f"/runs/{q(run)}/where", query={"scenario": ONE}).must_be(200).json
    assert one["captured"] is True and one["where"]["scenario"] == {"name": ONE, "rows": len(mine), "run_rows": len(rows)}
    assert reached(one["steps"]) == len(mine)
    # `ran` runs as printed in the system's folder, so it names the store the
    # server read, as a command typed there names it.
    from poisson_labs.server import _tools as tools

    words = shlex.split(one["ran"])
    assert f"--scenario={ONE}" in words and words.count("--store") == 1
    assert words[words.index("--store") + 1] == tools.store_shown(lab.folder, str(lab.tools.store))
    (command,) = trace_commands(lab)
    assert command[0] == "where" and scenario_of(command) == ONE and command.count(f"--scenario={ONE}") == 1
    whole = lab.api.get(f"/runs/{q(run)}/where").must_be(200).json
    assert "scenario" not in whole["where"] and reached(whole["steps"]) == len(rows)
    assert scenario_of(trace_commands(lab)[-1]) is None
    both = lab.api.get(f"/comparisons/{SWAP}/where", query={"scenario": ONE}).must_be(200).json
    for side in ("before", "after"):
        assert both[side]["where"]["scenario"]["name"] == ONE and reached(both[side]["steps"]) == both[side]["where"]["scenario"]["rows"]
    assert both["compare"] is None and [scenario_of(c) for c in trace_commands(lab)[-2:]] == [ONE, ONE]
    # A scenario the run did not run is still not found, and Trace is not asked about it.
    before = len(trace_commands(lab))
    lab.api.get(f"/runs/{q(run)}/where", query={"scenario": "sc-costly"}).must_be_error(404, "not_found")
    lab.api.get(f"/comparisons/{SWAP}/where", query={"scenario": "sc-costly"}).must_be_error(404, "not_found")
    assert len(trace_commands(lab)) == before


def test_fix_9_traces_comparison_of_one_scenario_carries_the_filter(lab: Lab) -> None:
    """Asked at a hazard ratio, Trace's compare reads that scenario's conversations alone on
    both sides, and its document says so."""
    both = lab.api.get(f"/comparisons/{SWAP}/where", query={"scenario": ONE, "max_mde_hr": "1.5"}).must_be(200).json
    held = both["compare"]["scenario"]
    assert held["name"] == ONE and held["a"]["rows"] == reached(both["before"]["steps"]) and held["b"]["rows"] == reached(both["after"]["steps"])
    (compare,) = [c for c in trace_commands(lab) if c[0] == "compare"]
    assert scenario_of(compare) == ONE and both["ran"].startswith("poisson-trace compare ") and f"--scenario={ONE}" in both["ran"].split()


def test_fix_9_a_run_that_holds_the_scenario_alone_is_read_whole(labs: Any) -> None:
    """When the run is that scenario and nothing else, the whole run is what was asked for: Trace
    reads it, with no `--config`, and the answer is the same as with no scenario named.

    O37 is asked with `max_mde_hr`, without which contract 1.2 runs no compare."""
    lab = labs(mutate=only(ONE, "cs-agents-arm-12", "cs-agents-base-1"))
    run = lab.captured
    assert {row["scenario"] for row in lab.rows(run)} == {ONE}
    whole = lab.api.get(f"/runs/{q(run)}/where").must_be(200).json
    asked = lab.api.get(f"/runs/{q(run)}/where", query={"scenario": ONE}).must_be(200).json
    assert asked == whole and asked["where"] is not None and asked["steps"]
    both = lab.api.get(f"/comparisons/{SWAP}/where", query={"scenario": ONE, "max_mde_hr": "1.5"}).must_be(200).json
    assert both == lab.api.get(f"/comparisons/{SWAP}/where", query={"max_mde_hr": "1.5"}).must_be(200).json and both["compare"] is not None
    ran = trace_commands(lab)
    assert sorted(c[0] for c in ran).count("compare") == 2 and len(ran) == 8
    assert not [c for c in ran if "--config" in c or [a for a in c if "scenario" in a]], ran


def test_fix_9_one_side_of_a_comparison_holding_other_scenarios_is_read_through_the_filter(labs: Any) -> None:
    """The changed run holds the scenario alone and is read whole; the baseline holds others and
    is read through Trace's filter; Trace's compare, which reads both, carries the filter."""
    lab = labs(mutate=only(ONE, "cs-agents-arm-12"))
    both = lab.api.get(f"/comparisons/{SWAP}/where", query={"scenario": ONE, "max_mde_hr": "1.5"}).must_be(200).json
    assert both["before"]["where"]["scenario"]["name"] == ONE and "scenario" not in both["after"]["where"]
    assert both["compare"]["scenario"]["name"] == ONE
    ran = trace_commands(lab)
    assert [(c[0], scenario_of(c)) for c in ran] == [("where", ONE), ("where", None), ("compare", ONE)], ran


def renamed(run: str, old: str, new: str) -> Any:
    """A fixture in which one scenario of a run is stored under another name."""
    def change(rows: list[dict]) -> None:
        for row in rows:
            if row["scenario"] == old:
                row["scenario"] = new

    def mutate(folder: Path) -> None:
        manifest = json.loads((folder / "fixture.json").read_text(encoding="utf-8"))
        manifest["system"]["scenarios"].append(new)          # the loader keys a stored row's hash by its scenario
        (folder / "fixture.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        edit_rows(run, change)(folder)

    return mutate


def asked_with(lab: Lab, path: str, scenario: str, timings: list[str], ratio: str | None = None) -> Any:
    """A read with several `timings_of` values, each its own query field."""
    from f0_support import send

    fields = [("scenario", scenario), *(("timings_of", value) for value in timings), *([("max_mde_hr", ratio)] if ratio else [])]
    return send("GET", lab.backend.address + path + "?" + urllib.parse.urlencode(fields),
                {"Authorization": f"Bearer {lab.backend.token}", "X-Poisson-Client": "cli", "X-Poisson-Contract": "1.1",
                 "X-Poisson-Install": lab.api.install}, None)


@pytest.mark.parametrize("name", ["", "s" * 81, "two\nlines", "a\x07bell", "line\u2028break"])
def test_fix_9_a_scenario_name_trace_would_not_take_is_refused_before_trace_is_run(labs: Any, name: str) -> None:
    """Trace's `--scenario` takes a name that is not empty, at most 80 characters and one line
    with no control character but the tab. A run that holds such a scenario beside others cannot
    be read for it: 400 `bad_value`, and no Trace command is run."""
    lab = labs(mutate=renamed("cs-agents-arm-12", ONE, name))
    run = lab.captured
    assert run == "cs-agents-arm-12" and name in {row["scenario"] for row in lab.rows(run)}
    lab.api.get(f"/runs/{q(run)}/where", query={"scenario": name}).must_be_error(400, "bad_request", "bad_value")
    lab.api.get(f"/comparisons/{SWAP}/where", query={"scenario": name}).must_be_error(400, "bad_request", "bad_value")
    assert trace_commands(lab) == []


@pytest.mark.parametrize("name", ["s" * 80, "tab\there", "réservation annulée"])
def test_fix_9_a_scenario_name_at_traces_limits_is_passed_as_it_is(labs: Any, name: str) -> None:
    lab = labs(mutate=renamed("cs-agents-arm-12", ONE, name))
    one = lab.api.get(f"/runs/{q(lab.captured)}/where", query={"scenario": name}).must_be(200).json
    assert one["where"]["scenario"]["name"] == name
    assert scenario_of(trace_commands(lab)[-1]) == name


def test_fix_9_timings_of_another_scenarios_conversation_are_not_passed_under_the_filter(lab: Lab) -> None:
    """Under `--scenario` Trace refuses a `--timings-of` name outside that scenario. The server
    passes only the names that scenario's rows hold, on each side and on the comparison."""
    run = lab.captured
    rows = lab.rows(run)
    mine = next(row for row in rows if row["scenario"] == ONE)
    other = next(row for row in rows if row["scenario"] != ONE)
    names = [f"{row['config_hash']}:{row['replicate']}" for row in (mine, other)]
    assert asked_with(lab, f"/runs/{q(run)}/where", ONE, names).status == 200
    assert asked_with(lab, f"/comparisons/{SWAP}/where", ONE, names, "1.5").status == 200
    ran = trace_commands(lab)
    assert len(ran) == 4 and all(scenario_of(c) == ONE for c in ran)
    for command in ran:
        passed = [command[i + 1] for i, word in enumerate(command) if word == "--timings-of"]
        assert passed == names[:1], command
    # With no scenario named the list is passed as given.
    lab.api.get(f"/runs/{q(run)}/where", query={"timings_of": names[1]}).must_be(200)
    assert [w for w in trace_commands(lab)[-1] if w in names] == names[1:]


def refusing_scenarios(lab: Lab, verbs: tuple[str, ...]) -> None:
    """Put in front of the stand-in a Trace that refuses `--scenario` on these commands as real
    Trace refuses a question it can read and cannot answer: exit 1, one `error:` line, nothing
    on standard output."""
    frozen = HERE.parent / "contract" / "standins" / "trace_cli.py"
    script = lab.tools.folder / "trace_refusing.py"
    script.write_text(
        "import json, os, runpy, sys\n"
        f"VERBS = {verbs!r}\n"
        "argv = sys.argv[1:]\n"
        "if any(a.startswith('--scenario=') for a in argv) and argv[0] in VERBS:\n"
        "    with open(os.path.join(os.environ['POISSON_STANDIN_HOME'], 'commands.jsonl'), 'a', encoding='utf-8') as f:\n"
        "        f.write(json.dumps({'tool': 'poisson-trace', 'argv': argv, 'cwd': os.getcwd(), 'refused': 1}) + '\\n')\n"
        "    sys.stderr.write('error: the scenario has no failure this command can place\\n  next: poisson-trace where --help\\n')\n"
        "    sys.exit(1)\n"
        f"sys.argv = [{str(frozen)!r}, *argv]\n"
        f"runpy.run_path({str(frozen)!r}, run_name='__main__')\n", encoding="utf-8")
    command = lab.tools.bin / "poisson-trace"
    command.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n', encoding="utf-8")
    command.chmod(0o755)


def test_fix_9_a_scenario_trace_refuses_is_not_found_and_never_tool_failed(lab: Lab) -> None:
    """Trace's exit code 1 under `--scenario` is its answer that the scenario cannot be read on
    this run. For a run asked alone that is 404 `not_found`; as one side of a comparison the
    side has no document and keeps the server's own counts. It is never 503 `tool_failed`."""
    refusing_scenarios(lab, ("where",))
    run = lab.captured
    lab.api.get(f"/runs/{q(run)}/where", query={"scenario": ONE}).must_be_error(404, "not_found")
    both = lab.api.get(f"/comparisons/{SWAP}/where", query={"scenario": ONE, "max_mde_hr": "1.5"}).must_be(200).json
    for side in ("before", "after"):
        assert both[side]["captured"] is True and both[side]["where"] is None and reached(both[side]["steps"]) > 0
    # the whole run is still read
    assert lab.api.get(f"/runs/{q(run)}/where").must_be(200).json["where"] is not None


def test_fix_9_a_comparison_trace_cannot_make_for_one_scenario_leaves_no_compare(lab: Lab) -> None:
    """Trace's compare refuses two subsets it cannot compare (no failure it can place, no cell in
    common) with exit code 1. The answer then holds each side's own reading and no comparison."""
    refusing_scenarios(lab, ("compare",))
    both = lab.api.get(f"/comparisons/{SWAP}/where", query={"scenario": ONE, "max_mde_hr": "1.5"}).must_be(200).json
    assert both["compare"] is None
    for side in ("before", "after"):
        assert both[side]["where"]["scenario"]["name"] == ONE
    assert both["ran"].startswith("poisson-trace where ")
    assert [c[0] for c in trace_commands(lab)] == ["where", "where", "compare"]


def test_fix_9_the_server_no_longer_holds_the_refusal_of_one_scenario() -> None:
    source = "".join(f.read_text(encoding="utf-8") for f in sorted((SRC / "server").glob("*.py")))
    assert "TRACE_NO_FILTER" not in source and "Trace cannot read one scenario of a run yet" not in source


def test_fix_9_no_trace_command_the_server_builds_carries_config(lab: Lab) -> None:
    """Over every read of "where runs die" a client can make, with a scenario and without, with
    timings and without, and in the server's own source."""
    run = lab.captured
    first = lab.rows(run)[0]
    timing = f"{first['config_hash']}:{first['replicate']}"
    for path in (f"/runs/{q(run)}/where", f"/comparisons/{SWAP}/where"):
        for query in (None, {"scenario": ONE}, {"timings_of": timing}, {"scenario": ONE, "timings_of": timing}):
            lab.api.get(path, query=query)
    ran = trace_commands(lab)
    assert ran and not [c for c in ran if "--config" in c or [a for a in c if a.startswith(("--config", "scenario="))]], ran
    assert "--config" not in "".join(f.read_text(encoding="utf-8") for f in sorted((SRC / "server").glob("*.py")))
    shown = lab.api.get(f"/runs/{q(run)}/where").must_be(200).json["ran"]
    assert shown.startswith("poisson-trace where ") and "--config" not in shown
