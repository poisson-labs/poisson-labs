"""The pull request check reads Prove's documents as Prove prints them.

Prove's `diff/1` says what an event is with `kind` (`failure`, `success` or null). Every panel
carries all five counts: `n_safer` and `n_worse` are null when `kind` is null, and `n_higher`,
`n_lower` and `n_unchanged` are always whole numbers. Prove's `check` takes no command without
`--event`, so the command the summary shows names the events the gate was asked about.

The panels below are written out key by key, as `poisson-prove diff --json` prints them, so that
these tests do not lean on the folder's own document maker.
"""

from __future__ import annotations

import json
import os
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

import f10_backend as b
import f10_support as s


def words() -> Any:
    import poisson_labs.words as module

    return module


def cell(scenario: str, verdict: str, a: int, b_: int, n: int = 24) -> dict[str, Any]:
    return {"config_hash": f"{abs(hash(scenario)) % 16 ** 16:016x}", "config": {"scenario": scenario}, "n_a": n, "n_b": n,
            "events_a": a, "events_b": b_, "rate_a": a / n, "rate_b": b_ / n, "p": 0.0004, "q": 0.0012, "verdict": verdict,
            "mde": 0.1684, "pairs": n, "holm": verdict != "unchanged", "ci_lo": -0.31, "ci_hi": -0.05, "ci_level": 0.95}


def panel(kind: str | None, cells: list[dict[str, Any]], *, limit: float | None = 0.1684) -> dict[str, Any]:
    """One event's panel, in Prove's keys and Prove's order."""
    n = {word: sum(c["verdict"] == word for c in cells) for word in ("safer", "worse", "higher", "lower", "unchanged")}
    return {"event": "handoff" if kind is None else "resolved",
            "n_safer": None if kind is None else n["safer"], "n_worse": None if kind is None else n["worse"],
            "n_unchanged": n["unchanged"], "max_mde": 0.1684, "max_mde_unchanged": limit if n["unchanged"] else None,
            "kind": kind, "n_higher": n["higher"], "n_lower": n["lower"], "cells": cells}


def comparison(word: str, held: dict[str, Any]) -> dict[str, Any]:
    """O33's document around a `diff/1` whose one panel is `held`."""
    event = held["event"]
    prove = {"schema": "poisson-prove.diff/1", "verdict": word, "sentence": f"{event}: {word} (paired test on shared seeds)",
             "method": "mcnemar_bh", "method_chosen": "default", "seed_identity_match": True, "unpaired_analysis": False, "q": 0.05,
             "n_tests": len(held["cells"]), "events": [event], "by_event": {event: held}, "next": []}
    out = b.record("comparison", "cmp", f"{b.SYSTEM}-compare-8")
    out.update(runs={"before": {"name": f"{b.SYSTEM}-base-7"}, "after": {"name": f"{b.SYSTEM}-arm-8"}},
               arm={"kind": "working_tree", "ref": None, "model": None}, started=b.started(plan=out["name"]), label=None, files=[],
               verdict=word, sentence=prove["sentence"], prove=prove,
               tested={"scenarios": len(held["cells"]), "conversations": 24 * len(held["cells"]), "cost_usd": "0.61", "not_run": []},
               setup_behind=0, stopped=None, ran="poisson-prove diff a b --json", not_read=None)
    return out


# ---------------------------------------------------------------- the status line

@pytest.mark.unit
def test_an_event_with_no_kind_gets_its_line_from_n_higher_and_n_lower() -> None:
    """`kind` null: `n_safer` and `n_worse` are there and null, and the line counts the
    scenarios by `n_higher`, `n_lower` and `n_unchanged`."""
    held = panel(None, [cell("irregular_ops", "higher", 4, 14), cell("seat_change", "unchanged", 9, 9), cell("refund", "unchanged", 7, 8)])
    assert held["n_worse"] is None and held["n_safer"] is None and "kinded" not in held
    line = words().status_line(comparison("higher", held))
    assert line == "higher: handoff rate in 1 of 3 scenarios (irregular_ops 4 → 14 of 24)"


@pytest.mark.unit
def test_lower_and_mixed_on_an_event_with_no_kind() -> None:
    lower = panel(None, [cell("irregular_ops", "lower", 14, 4), cell("seat_change", "unchanged", 9, 9)])
    assert words().status_line(comparison("lower", lower)) == (
        "lower: handoff rate in 1 of 2 scenarios (irregular_ops 14 → 4 of 24)")
    mixed = panel(None, [cell("irregular_ops", "higher", 4, 14), cell("seat_change", "lower", 15, 5), cell("refund", "unchanged", 7, 7)])
    assert words().status_line(comparison("mixed", mixed)) == (
        "mixed: handoff rate higher in 1 and lower in 1 of 3 scenarios")


@pytest.mark.unit
@pytest.mark.parametrize("word", ["no significant change", "too small to tell"])
def test_a_word_about_no_movement_on_an_event_with_no_kind(word: str) -> None:
    """Prove gives these two words to an event with no kind too; the count is still the panel's."""
    held = panel(None, [cell("irregular_ops", "unchanged", 4, 5), cell("seat_change", "unchanged", 9, 9)])
    line = words().status_line(comparison(word, held))
    assert isinstance(line, str) and line.startswith(word + ": ") and "2 scenarios" in line, line


@pytest.mark.unit
@pytest.mark.parametrize("kind", ["failure", "success"])
def test_an_event_with_a_kind_is_counted_by_n_safer_and_n_worse(kind: str) -> None:
    """A kinded panel also carries `n_higher` and `n_lower`; the scenarios are counted once, by
    `n_safer`, `n_worse` and `n_unchanged`. A document whose one event is a failure declares no
    success, and the line ends by saying so."""
    held = panel(kind, [cell("irregular_ops", "worse", 23, 13), cell("seat_change", "unchanged", 9, 9), cell("refund", "unchanged", 7, 8)])
    held["n_higher" if kind == "failure" else "n_lower"] = 1  # the same scenario, by direction
    line = words().status_line(comparison("worse", held))
    undeclared = "; no success outcome declared" if kind == "failure" else ""
    assert line == "worse: 1 of 3 scenarios (irregular_ops 23 → 13 of 24)" + undeclared


@pytest.mark.unit
def test_a_panel_with_no_kind_key_and_null_counts_is_read_as_having_no_kind() -> None:
    """A document that leaves `kind` out is read by its counts: null `n_worse` is not a count."""
    held = panel(None, [cell("irregular_ops", "higher", 4, 14), cell("seat_change", "unchanged", 9, 9)])
    del held["kind"]
    line = words().status_line(comparison("higher", held))
    assert isinstance(line, str) and line.startswith("higher: handoff rate in 1 of 2 scenarios"), line


# ---------------------------------------------------------------- the status posted, and the command shown

def final(done: s.Done) -> dict[str, Any]:
    return done.last(s.CONTEXT)


@pytest.mark.run
@pytest.mark.parametrize("word", ["higher", "lower", "mixed"])
def test_a_comparison_of_an_event_with_no_kind_is_not_posted_as_an_error(scene: s.Scene, word: str) -> None:
    """Prove's check passed: the status is `success` with the comparison's own line."""
    scene.verdict(word, True)
    held = next(iter(b.plain(scene.backend.prove)["by_event"].values()))
    assert held["kind"] is None and held["n_worse"] is None
    done = scene.run()
    assert final(done)["state"] == "success" and final(done)["description"].startswith(word + ": "), final(done)


@pytest.mark.run
def test_the_check_command_shown_names_the_events_the_gate_was_asked_about(scene: s.Scene) -> None:
    """`poisson-prove check A B --json` alone is a command Prove refuses. The line shown is the
    command with each event of the check's document, as the job ran it."""
    scene.verdict("worse", False)
    scene.backend.check["events"] = ["did_not_resolve", "app_error"]
    done = scene.run()
    lines = [line.split("`")[1] for line in done.summary.splitlines() if line.startswith("ran ") and "poisson-prove check" in line]
    assert lines == ["poisson-prove check prove-run-base-7 prove-run-arm-3 --event=did_not_resolve --event=app_error --json"], done.summary
    words_ = shlex.split(lines[0])
    assert [word for word in words_ if word.startswith("--event")] == ["--event=did_not_resolve", "--event=app_error"] and words_[-1] == "--json"


@pytest.mark.run
def test_the_check_command_shown_holds_a_name_that_begins_with_a_dash_in_one_word(scene: s.Scene) -> None:
    """Prove reads a word that begins with a dash as an option, so the name is one word with its own."""
    scene.verdict("worse", False)
    scene.backend.check["events"] = ["-late", "gave up"]
    done = scene.run()
    lines = [line.split("`")[1] for line in done.summary.splitlines() if line.startswith("ran ") and "poisson-prove check" in line]
    assert [shlex.split(line) for line in lines] == [
        ["poisson-prove", "check", "prove-run-base-7", "prove-run-arm-3", "--event=-late", "--event=gave up", "--json"]], done.summary


@pytest.mark.run
@pytest.mark.parametrize("word, said", [("worse", ""), ("any", " --fail-on any"), ("lower", " --fail-on lower")])
def test_the_check_command_shown_has_the_rule_it_ran_under(scene: s.Scene, word: str, said: str) -> None:
    """Under `worse`, which is what Prove takes with no `--fail-on`, the command is as short as it was."""
    scene.verdict("worse", False)
    scene.backend.check.update(events=["did_not_resolve"], fail_on=word)
    done = scene.run()
    lines = [line.split("`")[1] for line in done.summary.splitlines() if line.startswith("ran ") and "poisson-prove check" in line]
    assert lines == [f"poisson-prove check prove-run-base-7 prove-run-arm-3 --event=did_not_resolve{said} --json"], done.summary


@pytest.mark.run
def test_the_check_command_of_a_document_with_no_runs_takes_them_from_the_comparison(scene: s.Scene) -> None:
    """Prove 0.5.0's `check/1` has no `runs`: the two runs are the ones the comparison's own
    command names."""
    scene.verdict("worse", False)
    del scene.backend.check["runs"]
    done = scene.run()
    lines = [line.split("`")[1] for line in done.summary.splitlines() if line.startswith("ran ") and "poisson-prove check" in line]
    assert lines == ["poisson-prove check prove-run-base-7 prove-run-arm-8 --event=did_not_resolve --json"], done.summary


@pytest.mark.run
def test_no_check_command_is_shown_when_the_document_names_no_event(scene: s.Scene) -> None:
    """A command with no `--event` is one Prove refuses, so it is not shown as what ran."""
    scene.verdict("worse", False)
    scene.backend.check["events"] = []
    done = scene.run()
    assert "poisson-prove check" not in done.summary, done.summary


#: A rollout that ends as its scenario says, on the side the environment names.
ROLLOUT = """import os
from poisson_prove import Episode

def rollout(cfg, seed):
    fell = os.environ["SIDE"] == "after" and cfg["scenario"] == "refund"
    return Episode(outcome="unresolved" if fell else "resolved", t=1.0, horizon=30.0)
"""
SPEC = """target = "ends:rollout"
target_id = "desk"
t_unit = "turns"
replicates = 12

[axes.scenario]
type = "categorical"
values = ["cancel", "refund"]

[declare]
outcomes = ["resolved", "unresolved", "app_error"]
failures = ["unresolved", "app_error"]
successes = ["resolved"]
"""


def proves(words_: list[str], folder: Path, side: str = "before") -> Any:
    """What the installed Prove prints for a command typed in `folder`, with no store named in the environment."""
    env = {key: held for key, held in os.environ.items() if not key.startswith("POISSON_")}
    assert words_[0] == "poisson-prove"
    ran = subprocess.run([str(Path(sys.executable).parent / "poisson-prove"), *words_[1:]], cwd=folder, capture_output=True, text=True, timeout=120,
                         env={**env, "PYTHONPATH": str(folder), "SIDE": side, "PYTHONDONTWRITEBYTECODE": "1"})
    assert ran.returncode in (0, 4), f"{shlex.join(words_)} ended {ran.returncode}: {ran.stdout[-600:]}{ran.stderr[-600:]}"
    return json.loads(ran.stdout) if "--json" in words_ else None


def commands(done: s.Done) -> dict[str, str]:
    """The `diff` and the `check` the summary shows, by verb."""
    lines = [line.split("`")[1] for line in done.summary.splitlines() if line.startswith("ran ") and "`poisson-prove " in line]
    return {line.split()[1]: line for line in lines if line.split()[1] in ("diff", "check")}


def compared_by(scene: s.Scene, monkeypatch: pytest.MonkeyPatch, ran: str) -> None:
    """The comparison is served with `ran`, as the server writes it: with the store Prove read."""
    made = scene.backend.comparison
    monkeypatch.setattr(scene.backend, "comparison", lambda name: {**made(name), "ran": ran})


@pytest.mark.run
def test_the_check_command_shown_finds_the_runs_in_a_store_that_is_not_proves_own(scene: s.Scene, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Typed in the system's folder as it is shown, it prints the document the check was read from."""
    folder = tmp_path / "desk"
    folder.mkdir()
    (folder / "ends.py").write_text(ROLLOUT, encoding="utf-8")
    (folder / "prove.toml").write_text(SPEC, encoding="utf-8")
    sweep = ["poisson-prove", "sweep", "prove.toml", "--yes", "--max-mde", "1", "--store", "kept runs"]
    proves([*sweep, "--name", "before"], folder)
    proves([*sweep, "--name", "after", "--pair-with", "before"], folder, "after")
    asked = ["--event=unresolved", "--event=app_error", "--event=resolved"]
    scene.backend.prove = proves(["poisson-prove", "diff", "before", "after", "--json", "--store", "kept runs"], folder)
    scene.backend.check = proves(["poisson-prove", "check", "before", "after", *asked, "--json", "--store", "kept runs"], folder)
    runs = scene.backend.check["runs"]
    compared_by(scene, monkeypatch, shlex.join(["poisson-prove", "diff", runs["a"], runs["b"], "--json", "--store", "kept runs"]))
    shown = commands(scene.run())
    assert shown["check"] == shlex.join(["poisson-prove", "check", runs["a"], runs["b"], *asked, "--json", "--store", "kept runs"])
    assert proves(shlex.split(shown["check"]), folder) == scene.backend.check
    assert proves(shlex.split(shown["diff"]), folder) == scene.backend.prove


@pytest.mark.run
@pytest.mark.parametrize("inside", [True, False], ids=["in the system's folder", "kept elsewhere on the runner"])
@pytest.mark.parametrize("typed", ["--store {}", "--store={}"], ids=["two words", "one word"])
def test_the_check_command_shown_names_the_store_as_the_diff_beside_it_does(scene: s.Scene, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                                            typed: str, inside: bool) -> None:
    """A store in the folder is a path from there; of any other the line says that there is one, and not where."""
    store = (scene.runner.ws if inside else tmp_path / "home" / "stores") / "prove-runs"
    scene.verdict("worse", False)
    compared_by(scene, monkeypatch, f"poisson-prove diff prove-run-base-7 prove-run-arm-8 --json {typed.format(store)}")
    done = scene.run()
    shown = {verb: shlex.split(line) for verb, line in commands(done).items()}
    named = typed.format("prove-runs" if inside else "<path>").split()
    assert shown["diff"][-len(named):] == shown["check"][-len(named):] == named
    assert str(store) not in done.summary
