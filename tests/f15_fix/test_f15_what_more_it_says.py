"""What a fix check's result says beside its two verdicts: that its results only tell an answer from
no answer, and that a conversation was stopped at the limit on its model calls, in the sentences
every other result has."""

from __future__ import annotations

from typing import Any

import f15_support as f15
import first_rule
import pytest

pytestmark = pytest.mark.server


def about(answer: Any) -> list[str]:
    return [line.text for line in answer.lines if line.about == "any_answer"]


@pytest.mark.parametrize("phrase", ["", "sent"], ids=["any answer", "a phrase"])
def test_under_the_start_that_takes_any_answer_it_says_so(worlds: Any, phrase: str) -> None:
    from poisson_labs import words

    # The run the plan is of, and both sides, end in the outcomes the start declares, and the
    # file with them is committed: a change to it would be a change to what is simulated.
    good, bad = first_rule.outcomes(phrase)

    def renamed(rows: list[dict[str, Any]]) -> None:
        for row in rows:
            row["outcome"] = good if row["outcome"] == f15.RESOLVED else bad

    def begun(built: Any) -> None:
        repo = built / "repo"
        was = f15.head(repo)
        first_rule.write(repo, phrase)
        f15.git(repo, "-c", "user.name=Fixture Author", "-c", "user.email=fixture@example.invalid", "commit", "-q", "-m",
                "start with one rule", "--", "poisson.toml")
        f15._accept(built, repo / "poisson.toml")
        f15.edit_rows(built, f15.SELECTING_RUN, renamed)

        def moved(manifest: dict[str, Any]) -> None:
            for run in manifest["prove"]["runs"]:
                if run["commit"]["sha"] == was:
                    run["commit"]["sha"] = f15.head(repo)

        f15.edit_manifest(built, moved)

    world = worlds(mutate=begun, control={"outcomes": {side: {"default": good} for side in ("old", "new")}})
    _, job = world.run()
    assert job["status"] == "done", world.log(job["name"])
    said = [words.ANY_ANSWER] if not phrase else []
    assert [job["result"][key] for key in ("any_answer",) if key in job["result"]] == said
    record = world.fix(job["name"]).must_be(200).json
    comparison = world.api.get(f"/comparisons/{record['comparison']}").must_be(200).json
    assert about(words.fix_check(record, comparison)) == about(words.fix_check(record, comparison, names=False)) == said


@pytest.mark.parametrize("side", ["old", "new", None])
def test_a_side_with_a_conversation_stopped_at_the_limit_says_so(worlds: Any, side: str | None) -> None:
    from poisson_labs import words

    world = worlds(control={"outcomes": {side: {"default": f15.RESOLVED, "scenarios": {f15.FAILING[0]: "call_cap"}}}} if side is not None else {})
    _, job = world.run()
    assert job["status"] == "done", world.log(job["name"])
    assert job["result"].get("call_limit") == (words.call_limit(12) if side is not None else None)
