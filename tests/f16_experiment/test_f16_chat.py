"""EX.26 to EX.28: the chat's `/plan experiment` and `/verdict`, in script mode, in the chat
tests' own box, with a stand-in for the local server, the lab's real words layer and the chat
tests' stand-in for the model."""

from __future__ import annotations

import importlib
from decimal import Decimal
from typing import Any

import pytest

import f16_documents as documents
import f16_text as text
from f16_support import chat, shown

QUESTION = "would gpt-4.1-mini be worse on refunds by 10 points or more?"
NO_NUMBER = "would the smaller model be worse on refunds?"


def starts(backend: Any) -> list[tuple[str, str]]:
    return [(m, p) for m, p in backend.asked() if m != "GET" and (p.endswith("/start") or p.endswith("/stop"))]


def one_plan(backend: Any) -> dict:
    sent = backend.plans_sent()
    assert len(sent) == 1, f"O20 was asked {len(sent)} times, not once"
    assert sent[0].headers["x-poisson-client"] == "chat"
    return sent[0].json


def kind_of(arm: dict | None) -> tuple[str, str | None]:
    assert arm is not None
    return arm["kind"], arm.get("model") or arm.get("ref")


def squeezed(line: str) -> str:
    return " ".join(line.split())


def holds(lines: list[str], wanted: str) -> bool:
    return any(squeezed(wanted) in line for line in lines)


# ---------------------------------------------------------------- EX.26

def test_ex_26_plan_experiment_with_one_arm_is_the_working_tree_against_it(box: Any, backends: Any) -> None:
    """EX.26: `/plan experiment model:gpt-4.1-mini --detect 10` makes a plan with side `a` the
    working tree and side `b` that model, and `max_mde` `"0.10"`. It starts nothing."""
    backend = backends()
    ran = chat(box, backend, "/plan experiment model:gpt-4.1-mini --detect 10")
    body = one_plan(backend)
    assert body["kind"] == "experiment"
    assert kind_of(body["arms"]["b"]) == ("model", "gpt-4.1-mini")
    assert "a" not in body["arms"] or kind_of(body["arms"]["a"]) == ("working_tree", None)
    assert body["max_mde"] == "0.10"
    assert body.get("question") is None, "a typed /plan experiment has no question"
    assert starts(backend) == [], "the chat started a plan in script mode"
    plan = next(iter(backend.made.values()))
    words = importlib.import_module(text.WORDS_MODULE)
    lines = shown(ran)
    assert holds(lines, words.plan(plan).lines[0].text), ran.out
    assert holds(lines, "your working tree against the model gpt-4.1-mini, side by side")
    assert holds(lines, "a change of 10 points, as you asked")
    assert not any(line.startswith("asked") for line in lines), "a typed command has no asked row"


@pytest.mark.parametrize("typed, a, b", [
    ("ref:main vs model:gpt-4.1-mini", ("ref", "main"), ("model", "gpt-4.1-mini")),
    ("working-tree vs local:qwen3:4b", ("working_tree", None), ("local", "qwen3:4b")),
    ("model:gpt-4.1 vs working-tree", ("model", "gpt-4.1"), ("working_tree", None)),
    ("ref:release-2.3", ("working_tree", None), ("ref", "release-2.3")),
], ids=["ref-vs-model", "tree-vs-local", "model-vs-tree", "one-ref"])
def test_ex_26_the_arms_are_read_as_section_8_2_writes_them(box: Any, backends: Any, typed: str, a: tuple, b: tuple) -> None:
    """EX.26: ARM is `working-tree`, `ref:REF`, `model:NAME` or `local:NAME`; one ARM means
    `working-tree vs ARM`."""
    backend = backends()
    chat(box, backend, f"/plan experiment {typed} --detect 5")
    body = one_plan(backend)
    assert kind_of(body["arms"]["b"]) == b
    if "a" in body["arms"]:
        assert kind_of(body["arms"]["a"]) == a
    else:
        assert a == ("working_tree", None)
    assert body["max_mde"] == "0.05"


def test_ex_26_the_other_flags_reach_o20(box: Any, backends: Any) -> None:
    """EX.26: `--scenario NAME` (repeated), `--cap USD`; and `--part NAME` on its own."""
    backend = backends()
    chat(box, backend, "/plan experiment model:gpt-4.1-mini --detect 20 --scenario refund-simple --scenario order-status --cap 3.00")
    body = one_plan(backend)
    assert body["scenarios"] == ["refund-simple", "order-status"] and body["cap_usd"] == "3.00" and body["max_mde"] == "0.20"
    assert body.get("from_node") is None
    other = backends()
    chat(box, other, "/plan experiment model:gpt-4.1-mini --detect 10 --part orders-api")
    assert one_plan(other)["from_node"] == "orders-api" and one_plan(other).get("scenarios") is None


def test_ex_26_without_detect_it_shows_the_sentence_and_starts_nothing(box: Any, backends: Any) -> None:
    """EX.26: without `--detect` it shows `no_detectable_change`'s sentence and starts nothing;
    nothing is put in the size's place."""
    backend = backends()
    ran = chat(box, backend, "/plan experiment model:gpt-4.1-mini")
    assert holds(shown(ran), text.SENTENCES["no_detectable_change"]), ran.out
    for seen in backend.plans_sent():
        assert seen.json.get("max_mde") is None, "a size of change was put in the request"
    assert backend.made == {}, "a plan was made for a request with no size"
    assert starts(backend) == []


@pytest.mark.parametrize("typed", ["/plan experiment model:gpt-4.1-mini --detect ten", "/plan experiment --detect 10",
                                   "/plan experiment replay:run-7 --detect 10", "/plan experiment model:a vs model:b vs model:c --detect 10"])
def test_ex_26_a_line_that_is_no_form_of_it_plans_nothing(box: Any, backends: Any, typed: str) -> None:
    """EX.26: a line that is not one of the command's forms makes no plan with a size of
    change in it, and starts nothing."""
    backend = backends()
    chat(box, backend, typed)
    for seen in backend.plans_sent():
        assert seen.json.get("max_mde") is None, seen.json
    assert starts(backend) == []


# ---------------------------------------------------------------- EX.27

def routed(*args: str) -> list[dict]:
    return [{"command": "/plan", "args": ["experiment", *args]}]


def test_ex_27_a_routed_question_is_kept_as_the_question(box: Any, backends: Any) -> None:
    """EX.27: a free-text question routed to `/plan experiment` keeps the typed text as
    `question`."""
    backend = backends()
    ran = chat(box, backend, QUESTION, route=routed("model:gpt-4.1-mini", "--detect", "10"))
    body = one_plan(backend)
    assert body["question"] == QUESTION
    assert body["max_mde"] == "0.10" and kind_of(body["arms"]["b"]) == ("model", "gpt-4.1-mini")
    assert starts(backend) == [], "a routed command started a plan"
    assert holds(shown(ran), f'"{QUESTION}"'), "the plan's asked row is not shown"
    asked = box.model_asked("route")
    assert len(asked) == 1 and asked[0]["request"]["question"] == QUESTION


def test_ex_27_a_question_with_no_number_never_carries_detect(box: Any, backends: Any) -> None:
    """EX.27 (a planted mistake): ROUTE's result for a question holding no number
    never carries `--detect`: a size the model made up reaches no plan."""
    backend = backends()
    ran = chat(box, backend, NO_NUMBER, route=routed("model:gpt-4.1-mini", "--detect", "20"))
    for seen in backend.plans_sent():
        assert seen.json.get("max_mde") is None, f"a size the question does not hold reached O20: {seen.json}"
    assert starts(backend) == []
    assert not holds(shown(ran), "a change of 20 points")


def test_ex_27_a_number_the_question_does_not_hold_is_not_copied(box: Any, backends: Any) -> None:
    """EX.27: a number is copied only from the question: with `10` asked and `20`
    routed, no plan is sized at 20."""
    backend = backends()
    chat(box, backend, QUESTION, route=routed("model:gpt-4.1-mini", "--detect", "20"))
    for seen in backend.plans_sent():
        given = seen.json.get("max_mde")
        assert given is None or Decimal(given) != Decimal("0.20"), "a size the question does not hold reached O20"
    assert starts(backend) == []


def test_ex_27_the_chat_reads_no_size_out_of_the_question_itself(box: Any, backends: Any) -> None:
    """EX.27 and EX.10 (a planted mistake): with no `--detect` from ROUTE, the number in the
    question sets nothing: the plan is asked for with no size, and the line that says what to
    give is shown."""
    backend = backends()
    ran = chat(box, backend, QUESTION, route=routed("model:gpt-4.1-mini"))
    body = one_plan(backend)
    assert body.get("max_mde") is None, "the chat read a size of change out of the question"
    assert body["question"] == QUESTION
    assert holds(shown(ran), text.SENTENCES["no_detectable_change"])


# ---------------------------------------------------------------- EX.28

@pytest.mark.parametrize("verdict", ["worse", "safer", "no significant change"])
def test_ex_28_verdict_with_an_experiments_name_prints_section_7s_answer(box: Any, backends: Any, verdict: str) -> None:
    """EX.28: `/verdict NAME` with an experiment's name prints the experiment's answer: the words
    layer's lines for the record, in order."""
    record = documents.record(verdict, question=QUESTION)
    backend = backends(records=[record])
    ran = chat(box, backend, f"/verdict {record['name']}")
    words = importlib.import_module(text.WORDS_MODULE)
    answer = words.experiment(documents.plain(record))
    lines = shown(ran)
    wanted = [f'"{QUESTION}"', *[line.text for line in answer.lines if QUESTION not in line.text], "/stats", record["ran"]]
    at = -1
    for one in wanted:
        found = next((i for i, line in enumerate(lines) if i >= at and squeezed(one) in line), None)
        assert found is not None, f"{one!r} is not printed, or not in its place:\n{ran.out}"
        at = found
    assert any(line.startswith(verdict) for line in lines), "Prove's verdict word does not lead a line"


def test_ex_28_it_makes_no_request_but_o50(box: Any, backends: Any) -> None:
    """EX.28: and makes no request but O50. (O1 and O2, which any client may ask of a server it
    has just found, are not counted.)"""
    record = documents.record("worse", question=QUESTION)
    backend = backends(records=[record])
    chat(box, backend, f"/verdict {record['name']}")
    assert backend.asked() == [("GET", f"/experiments/{record['name']}")], backend.asked()
    assert not box.model_asked("route") and not box.model_asked("word"), "a slash command called a model"


# ---------------------------------------------------------------- what stands behind an experiment's answer

@pytest.mark.parametrize("verdict", ["worse", "no significant change"])
def test_stats_after_an_experiment_is_that_experiments(box: Any, backends: Any, verdict: str) -> None:
    """The answer ends `more /stats`. Typed next, it prints the figures behind this experiment, the
    two runs of its sides, and what it can miss where the answer left that out; it reads no change."""
    record = documents.record(verdict, question=QUESTION)
    backend = backends(records=[record])
    ran = chat(box, backend, f"/verdict {record['name']}", "/stats")
    asked = [path for _, path in backend.asked()]
    assert asked.count(f"/experiments/{record['name']}") == 2 and not any(path.startswith("/comparisons/") for path in asked), asked
    lines = shown(ran)
    limit = squeezed(text.limit_line("0.0951"))
    assert [limit in line for line in lines].count(True) == 1, f"the limit is not said once:\n{ran.out}"
    for side in ("a", "b"):
        assert holds(lines, record["runs"][side]["run"]), f"the run of side {side} is not named:\n{ran.out}"
    assert not holds(lines, "Upgrade poisson-labs"), ran.out


@pytest.mark.parametrize("verdict", ["worse", "no significant change"])
def test_an_experiment_ends_at_the_terminal_as_it_does_in_the_chat(box: Any, backends: Any, monkeypatch: Any, capsys: Any, verdict: str) -> None:
    """`poisson approve` ends on the answer the chat gives for it, and on the chat's next step."""
    from poisson_labs import setup_cli
    from poisson_labs.server import client

    record = documents.record(verdict, question=QUESTION)
    backend = backends(records=[record])
    job = {"name": record["name"], "status": "done", "system": backend.fx.system, "progress": None,
           "result": {"kind": "experiment", "name": record["name"], "verdict": verdict, "sentence": "Prove's own."}}

    class At(client.Lab):
        def get(self, path: str, **options: Any) -> Any:
            return client.Reply(200, job) if path == f"/jobs/{record['name']}" else super().get(path, **options)

    port = int(backend.address.split(":")[2].split("/")[0])
    assert setup_cli._follow(At(port, backend.token, backend.fx.install, "cli", box.home), record["name"]) == 0
    ended = " ".join(capsys.readouterr().out.split())
    answer = importlib.import_module(text.WORDS_MODULE).experiment(record)
    for line in answer.lines:
        assert " ".join(line.text.split()) in ended, (line.text, ended)
    assert "Prove's own." not in ended and (answer.next is None or f"next poisson, then {answer.next}" in ended), ended
