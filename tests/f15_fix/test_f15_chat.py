"""The chat: FP.43 and FP.44.

`poisson` runs in script mode as a child process in the developer's folder, with a lab home whose
address is a tap in front of the real local server, and with the chat tests' own stand-in model
where a test puts a model in use.
"""

from __future__ import annotations

import importlib
import json
import re
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

import f15_support as f15
from f15_support import REASONS, SELECTING

pytestmark = pytest.mark.chat

QUESTION = "did my change help the refund conversations that did not resolve"
ONLY_A_PERSON = "a run starts only on a y typed at a terminal."


def after_banner(out: str) -> str:
    """What the chat printed after its banner. The chat prints its banner before anything else,
    in script mode too, so "the answer leads
    with Trace's word" is held of the first text after the banner's blank line."""
    return out.partition("\n\n")[2].lstrip()


def nothing_started(world: Any, tap: Any) -> None:
    assert tap.named("O24", "O28") == [], "the chat sent a start or a stop"
    assert world.sweeps(dry_run=False) == [], "a sweep ran"
    assert [j for j in world.api.items("/jobs") if j["kind"] == "fix"] == []


# ---------------------------------------------------------------- FP.43

@pytest.mark.parametrize("line", ["/plan fix", f"/plan fix --from {SELECTING}", f"/plan fix --from {SELECTING} --cap 2.00",
                                  f"/plan fix --from {SELECTING} --scenario refund-simple"])
def test_fp_43_plan_fix_without_detect_makes_no_plan_and_says_what_to_give(world: Any, tmp_path: Path, line: str) -> None:
    """The server refuses a fix plan with no size, 400, and makes no plan. The chat prints the
    sentence that says what to give and how, and starts nothing."""
    tap = world.tap(tmp_path / "tap-home")
    said = f15.chat(world, tap, tmp_path, line, "y")
    assert said.code == 0, said.err
    asked = tap.named("O20")
    assert len(asked) == 1 and asked[0].client == "chat" and asked[0].status == 400
    assert asked[0].json["kind"] == "fix" and "max_mde" not in asked[0].json, "the chat put a size in a request that had none"
    assert REASONS["no_detectable_change"] in said.flat, said.out
    assert [p for p in world.api.items(f"/systems/{world.s}/plans") if p["kind"] == "fix"] == [], "a plan was made"
    assert "--detect" in said.flat, "the line does not leave --detect for the person to fill"
    assert not re.search(r"--detect\s+\d", said.flat), "a size was filled in for the person"
    assert "Run it?" not in said.out, "a plan that is not ready asks to be run"
    nothing_started(world, tap)


@pytest.mark.parametrize("points,max_mde", [("10", "0.10"), ("12.5", "0.125"), ("5", "0.05"), ("100", "1")])
def test_fp_43_detect_is_the_plans_max_mde_in_points(world: Any, tmp_path: Path, points: str, max_mde: str) -> None:
    tap = world.tap(tmp_path / "tap-home")
    said = f15.chat(world, tap, tmp_path, f"/plan fix --from {SELECTING} --detect {points} --cap 5.00", "y")
    body = tap.named("O20")[0].json
    assert isinstance(body["max_mde"], str) and Decimal(body["max_mde"]) == Decimal(max_mde)
    if points == "10":
        assert body["max_mde"] == "0.10"
    plan = world.api.get("/plans/cs-agents-fix-1").must_be(200).json
    assert plan["ready"] is True, plan["not_ready"]
    assert f"a drop of {points} points on those 2 scenarios, as you asked" in said.flat
    assert "a fix check of cs-agents on this machine, 6 + 24 conversations, ~$1.20, cap $5.00" in said.flat
    # In script mode the question is answered no whatever the next line says.
    assert ONLY_A_PERSON in said.out
    nothing_started(world, tap)


@pytest.mark.parametrize("routed", [["fix", "--detect", "20"], ["fix", "--from", SELECTING, "--detect", "10"], ["fix", "--detect", "0.2"]])
def test_fp_43_route_never_carries_a_size_the_question_does_not_hold(world: Any, tmp_path: Path, routed: list[str]) -> None:
    """The stand-in model answers ROUTE with `/plan fix` and a `--detect` of its own. The question
    holds no number, so the size is not the person's: the request holds none, and the answer is
    the same as with no `--detect` typed. No plan is made."""
    tap = world.tap(tmp_path / "tap-home")
    said = f15.chat(world, tap, tmp_path, QUESTION, route=[{"command": "/plan", "args": routed}])
    assert not re.search(r"\d", QUESTION)
    asked = tap.named("O20")
    assert len(asked) == 1, f"the routed command did not make one plan: {said.out}"
    assert "max_mde" not in asked[0].json, f"a size was invented: {asked[0].json}"
    assert REASONS["no_detectable_change"] in said.flat
    assert not re.search(r"--detect\s+\d", said.out), "the routed command is shown with a size nobody gave"
    assert asked[0].status == 400
    assert [p for p in world.api.items(f"/systems/{world.s}/plans") if p["kind"] == "fix"] == [], "a plan was made"
    nothing_started(world, tap)


def test_fp_43_route_copies_a_size_the_question_holds(world: Any, tmp_path: Path) -> None:
    tap = world.tap(tmp_path / "tap-home")
    question = "did my change help the refund conversations, enough to see a drop of 15 points"
    f15.chat(world, tap, tmp_path, question, route=[{"command": "/plan", "args": ["fix", "--from", SELECTING, "--detect", "15"]}])
    assert Decimal(tap.named("O20")[0].json["max_mde"]) == Decimal("0.15")
    nothing_started(world, tap)


def test_fp_43_route_does_not_swap_the_questions_number_for_another(world: Any, tmp_path: Path) -> None:
    tap = world.tap(tmp_path / "tap-home")
    question = "did my change help the 2 refund scenarios"
    f15.chat(world, tap, tmp_path, question, route=[{"command": "/plan", "args": ["fix", "--from", SELECTING, "--detect", "20"]}])
    assert "max_mde" not in tap.named("O20")[0].json, "a number the question does not hold was used as the size"
    nothing_started(world, tap)


# ---------------------------------------------------------------- FP.44

def expected(world: Any, name: str) -> list[str]:
    """The answer for a fix record, as the lab's own words module words it from the server's own
    documents. FP.34 to FP.38 hold those words to the expected text."""
    words = importlib.import_module("poisson_labs.words")
    fix = world.fix(name).must_be(200).json
    comparison = world.api.get(f"/comparisons/{fix['comparison']}").must_be(200).json if fix["comparison"] else None
    broke = world.api.get(f"/comparisons/{fix['failing_from']['name']}").must_be(200).json if comparison else None
    return [line.text for line in words.fix_check(fix, comparison, broke=broke).lines]


def opening_calls(world: Any, tap: Any, tmp_path: Path) -> set[tuple[str, str]]:
    """What the chat asks when it is given no line at all."""
    f15.chat(world, tap, tmp_path)
    asked = {(s.method, s.path) for s in tap.calls()}
    tap.clear()
    return asked


@pytest.mark.parametrize("document", ["different_less.json", "too_small.json", "no_difference.json"])
@pytest.mark.parametrize("named", [False, True])
def test_fp_44_fixcheck_prints_the_answer_and_asks_only_for_it(worlds: Any, tmp_path: Path, document: str, named: bool) -> None:
    world = worlds(trace={"document": f"trace/{document}", "exit": 0})
    plan, job = world.run()
    name = job["name"]
    tap = world.tap(tmp_path / "tap-home")
    opening = opening_calls(world, tap, tmp_path)
    said = f15.chat(world, tap, tmp_path, f"/fixcheck {name}" if named else "/fixcheck")
    assert said.code == 0, said.err
    for line in expected(world, name):
        assert re.sub(r"\s+", " ", line) in said.flat, f"a line of the fix check's answer is not printed: {line}"
    fix = world.fix(name).json
    assert after_banner(said.out).startswith(fix["verdict"]), "the answer does not lead with Trace's word"
    assert "Trace" in said.out and "Prove" in said.out, "the two parts are not marked with their tools"
    assert not re.search(r"\bfixed\b", said.out, re.I)
    asked = [s for s in tap.calls() if (s.method, s.path) not in opening]
    assert asked, "the chat asked the server nothing"
    for s in asked:
        assert s.method == "GET" and s.client == "chat", f"{s.method} {s.path} as {s.client}"
        assert s.call in ("O47", "O48", "O33"), f"/fixcheck asked {s.method} {s.path}"
    # The fix's own comparison, and the one of the change the fix is for: whether what it made worse is back.
    theirs = [f"/comparisons/{fix['comparison']}", f"/comparisons/{fix['failing_from']['name']}"]
    assert [s.path for s in asked if s.call == "O33"] in ([], theirs), "another comparison was read"
    assert any(s.call == "O48" for s in asked)
    if named:
        assert [s.path for s in asked if s.call == "O48"] == [f"/fixes/{name}"]
    else:
        assert any(s.call == "O47" for s in asked), "the newest fix check was not looked for"


def test_fp_44_fixcheck_with_no_name_is_the_newest(world: Any, tmp_path: Path) -> None:
    world.run()
    world.trace(document="trace/too_small.json", exit=0)
    plan, job = world.run()
    tap = world.tap(tmp_path / "tap-home")
    said = f15.chat(world, tap, tmp_path, "/fixcheck")
    assert after_banner(said.out).startswith("too small to tell")
    assert [s.path for s in tap.named("O48")] == [f"/fixes/{job['name']}"]
    first = f15.chat(world, tap, tmp_path, "/fixcheck cs-agents-fix-1")
    assert after_banner(first.out).startswith("different")


def test_fp_44_a_fix_that_is_not_there(world: Any, tmp_path: Path) -> None:
    tap = world.tap(tmp_path / "tap-home")
    said = f15.chat(world, tap, tmp_path, "/fixcheck cs-agents-fix-99")
    assert world.fix("cs-agents-fix-99").json["sentence"] in said.flat, "the contract's sentence is not printed"
    assert all(s.method == "GET" for s in tap.calls())


def test_fp_40_stats_after_fixcheck_prints_what_trace_cannot_say(world: Any, tmp_path: Path) -> None:
    """FP.40's half for the chat: whole under `/stats`, and in none of `/fixcheck`'s lines."""
    import f15_documents as docs

    world.run()
    tap = world.tap(tmp_path / "tap-home")
    first = f15.chat(world, tap, tmp_path, "/fixcheck")
    both = f15.chat(world, tap, tmp_path, "/fixcheck", "/stats")
    for sentence in docs.CANNOT_SAY:
        assert sentence not in first.flat and sentence[:40] not in first.flat
        assert sentence in both.flat, f"not whole under /stats: {sentence[:50]}"
    assert all(s.method == "GET" for s in tap.calls())
