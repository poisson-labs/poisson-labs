"""A setup file whose only rule tells an answer from no answer.

`poisson init` can start an agent that answers in its own words with that rule. Its results are true
and say little: nothing in them tells a good answer from a bad one. So a full run's answer and a
comparison's say it, wherever they are read, for as long as it is the only rule. A run is told by the
file it ran under, so one made after a rule was added says nothing of it, and one made before still
does.

Through the local server on F11's fixture system, against F11's stand-in provider and stand-in
Prove. Nothing here calls a model or spends.
"""

from __future__ import annotations

import importlib
from collections.abc import Mapping
from typing import Any

import lab_hosts
import pytest

from poisson_labs import _first_rule as first
from poisson_labs import words

SENTENCE = "These results only tell an answer from no answer: poisson.toml has no rule yet for what a good answer is."
SHORT = {"id": "refund-simple", "input": "ask one"}


def world_of(worlds: Any, phrase: str) -> Any:
    """The fixture system with the outcomes and the rule `poisson init` writes for this answer to
    its question."""
    world = worlds(system_options={"instrument": (), "horizon": 4, "scenarios": [SHORT]})
    outcomes(world, phrase)
    return world


def outcomes(world: Any, phrase: str) -> None:
    file = world.folder / "poisson.toml"
    text = file.read_text(encoding="utf-8")
    whole, kept, table = [], True, ""
    for line in text.splitlines():
        if line.startswith("["):
            table = line.strip("[] ").split()[0]
            kept = table not in ("outcomes", "rule")
        if kept:
            whole.append(line)
    file.write_text("\n".join(whole) + "\n\n" + first.begun("[outcomes]\n", phrase) + "\n", encoding="utf-8")
    world._accept(world.folder.parent, file)
    lab_hosts.accept(world.home, world.folder)


def lines(answer: Any) -> list[str]:
    return [line.text for line in answer.lines if line.about == "any_answer"]


def read(world: Any, name: str) -> Mapping[str, Any]:
    return world.api.get(name).must_be(200).json


def test_a_full_run_under_the_start_says_so(worlds: Any) -> None:
    world = world_of(worlds, "")
    job = world.baseline()
    assert job["status"] == "done", (job, world.log(job["name"]))
    assert job["result"]["any_answer"] == SENTENCE
    baseline = read(world, f"/systems/{world.sys}/baseline")
    assert baseline["run"]["any_answer"] is True
    assert lines(words.baseline(baseline, {"name": world.sys})) == lines(words.not_measured(baseline=baseline)) == [SENTENCE]


def test_a_comparison_under_the_start_says_so(worlds: Any) -> None:
    world = world_of(worlds, "")
    world.baseline()
    agent = world.folder / "agent/app.py"
    agent.write_text(agent.read_text(encoding="utf-8") + "# changed\n", encoding="utf-8")
    _, job = world.compare()
    assert job["status"] == "done", (job, world.log(job["name"]))
    assert job["result"]["any_answer"] == SENTENCE
    comparison = read(world, f"/comparisons/{job['result']['name']}")
    assert lines(words.verdict(comparison)) == lines(words.verdict(comparison, names=False)) == [SENTENCE]
    assert importlib.import_module("poisson_labs.words._any_answer").said(comparison) == SENTENCE


@pytest.mark.parametrize("phrase", ["reply", None], ids=["a phrase", "the system's own rules"])
def test_a_run_under_a_rule_for_a_good_answer_says_nothing_of_it(worlds: Any, phrase: str | None) -> None:
    world = worlds(system_options={"instrument": (), "horizon": 4, "scenarios": [SHORT]})
    if phrase is not None:
        outcomes(world, phrase)
    job = world.baseline()
    assert job["status"] == "done" and "any_answer" not in job["result"]
    baseline = read(world, f"/systems/{world.sys}/baseline")
    assert "any_answer" not in baseline["run"] and lines(words.baseline(baseline, None)) == []


def test_a_run_made_before_the_rule_was_added_still_says_so(worlds: Any) -> None:
    world = world_of(worlds, "")
    world.baseline()
    outcomes(world, "reply")
    assert read(world, f"/systems/{world.sys}/baseline")["run"]["any_answer"] is True
    assert "any_answer" not in world.baseline()["result"]
    assert "any_answer" not in read(world, f"/systems/{world.sys}/baseline")["run"]


def test_a_first_run_of_one_conversation_says_nothing_of_it(worlds: Any) -> None:
    world = world_of(worlds, "")
    _, job = world.run(kind="smoke")
    assert "any_answer" not in job["result"]
