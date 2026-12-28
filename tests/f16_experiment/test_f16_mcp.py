"""EX.24 and EX.25: the MCP tools for an experiment. The server is started as a coding agent
starts it, `poisson mcp` over standard input and output, with a stand-in for the local server
behind it; the second half of EX.24 is held on the lab's real server, through its loader."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import f16_documents as documents
import f16_text as text
from f16_support import MODEL_ARM, SCENARIOS, ExLab, mcp_calls, q, walk

QUESTION = "would gpt-4.1-mini be worse on refunds by 10 points or more?"


def asked_to_start(backend: Any) -> list[tuple[str, str]]:
    return [(m, p) for m, p in backend.asked() if m != "GET" and (p.endswith("/start") or p.endswith("/stop") or p.endswith("/revise"))]


def document(result: dict) -> dict:
    assert "raised" not in result, f"the tool could not be called: {result.get('raised')}; listed: {sorted(result['tools'])}"
    assert result["structured"] is not None and json.loads(result["text"]) == result["structured"], "the two copies differ"
    return result["structured"]


# ---------------------------------------------------------------- EX.24

def test_ex_24_plan_with_kind_experiment_reaches_o20_as_the_mcp_client(tmp_path: Path, backends: Any) -> None:
    """EX.24: `plan` with `kind: "experiment"` reaches O20 with the client word `mcp`, carrying
    the request's keys as the coding agent gave them, and returns `approve_with`."""
    backend = backends()
    given = {"kind": "experiment", "system": backend.fx.system, "arms": {"b": dict(MODEL_ARM)}, "max_mde": "0.10",
             "scenarios": list(SCENARIOS), "question": QUESTION, "cap_usd": "2.50"}
    made = document(mcp_calls(tmp_path, backend, ("plan", given))[0])
    sent = backend.plans_sent()
    assert len(sent) == 1, f"O20 was asked {len(sent)} times"
    assert sent[0].headers["x-poisson-client"] == "mcp" and sent[0].headers.get("idempotency-key")
    body = sent[0].json
    assert body["kind"] == "experiment" and body["max_mde"] == "0.10" and body["question"] == QUESTION
    assert body["arms"]["b"]["kind"] == "model" and body["arms"]["b"]["model"] == "gpt-4.1-mini"
    assert "a" not in body["arms"] or body["arms"]["a"]["kind"] == "working_tree"
    assert body["scenarios"] == list(SCENARIOS) and body["cap_usd"] == "2.50"
    plan = backend.made[made["name"]]
    assert made["approve_with"] == plan["approve_with"]
    assert made["approve_with"]["command"] == f"poisson approve {plan['name']}"
    assert made["started"] is False
    assert asked_to_start(backend) == [], "the MCP server asked for a start, a stop or a revision"


def test_ex_24_the_plan_tool_takes_section_3s_keys(tmp_path: Path, backends: Any) -> None:
    """EX.24: the `plan` tool gains `kind: "experiment"` with the request's keys, and its
    description says who fills them."""
    backend = backends()
    result = mcp_calls(tmp_path, backend, ("plan", {"kind": "experiment", "system": backend.fx.system, "arms": {"b": dict(MODEL_ARM)},
                                                    "max_mde": "0.05"}))[0]
    document(result)
    tool = result["tools"]["plan"]
    properties = tool["input_schema"].get("properties", {})
    for key in ("kind", "arms", "max_mde", "scenarios", "from_node", "question"):
        assert key in properties, f"the plan tool's input has no {key}"
        assert key in tool["description"], f"the plan tool's description does not name {key}"
    assert "experiment" in json.dumps(properties["kind"])
    for name in ("approve", "start", "run", "stop", "accept"):
        assert name not in result["tools"], f"a tool named {name} is listed"
    assert backend.plans_sent()[0].json["max_mde"] == "0.05", "max_mde is sent as the decimal string it was given"


def test_ex_24_with_no_size_of_change_the_tool_invents_none(tmp_path: Path, backends: Any) -> None:
    """EX.24 with EX.2: with no `max_mde` the tool sends none. The request is refused and no plan
    is made; the tool's answer holds the sentence that says what to give. The size is the
    person's to give."""
    backend = backends()
    given = {"kind": "experiment", "system": backend.fx.system, "arms": {"b": dict(MODEL_ARM)},
             "question": "would it be worse by 10 points or more?"}
    made = document(mcp_calls(tmp_path, backend, ("plan", given))[0])
    for seen in backend.plans_sent():
        assert seen.json.get("max_mde") is None, "the tool put a size of change in the request"
    assert backend.made == {}, "a plan was made"
    # The tool's own sentence: its argument, max_mde, and the form it takes. The flag is the
    # command line's and the chat's.
    assert ("An experiment needs the size of change it has to be able to see. Give it as max_mde, a fraction above 0 and at most 1 "
            "written as text:") in made["refusal"]["sentence"], made
    assert text.SENTENCES["no_detectable_change"] not in json.dumps(made), made
    assert text.NO_MAX_MDE not in json.dumps(made), "the tool printed the server's own line, not the one that says what to give"
    assert made.get("started") in (False, None) and asked_to_start(backend) == []


def test_ex_24_the_mcp_client_cannot_start_an_experiment(lab: ExLab) -> None:
    """EX.24: O24 on it from `mcp` answers `not_allowed`, before the body is read, and no job
    exists after. Held on the lab's own server."""
    jobs = lab.jobs()
    plan = lab.api.with_(client="mcp").post(f"/systems/{lab.s}/plans", {"kind": "experiment", "arms": {"b": dict(MODEL_ARM)},
                                                                       "max_mde": "0.10", "scenarios": list(SCENARIOS),
                                                                       "cap_usd": "2.50"}).must_be(201).json
    assert plan["made_by"] == "mcp" and plan["approve_with"]["command"] == f"poisson approve {plan['name']}"
    assert plan["ready"] is True
    lab.api.with_(client="mcp").post(f"/plans/{q(plan['name'])}/start", {}).must_be_error(403, "not_allowed")
    lab.api.with_(client="mcp").call("POST", f"/plans/{q(plan['name'])}/start", body=b"{not json").must_be_error(403, "not_allowed")
    assert lab.jobs() == jobs and lab.sweeps() == []
    assert lab.api.get(f"/plans/{q(plan['name'])}").must_be(200).json["job"] is None


# ---------------------------------------------------------------- EX.25

def served(tmp_path: Path, backends: Any, **over: Any) -> tuple[Any, dict, dict, dict]:
    record = documents.record("worse", question=QUESTION, **over)
    backend = backends(records=[record])
    result = mcp_calls(tmp_path, backend, ("verdict", {"experiment": record["name"], "system": backend.fx.system}))[0]
    return backend, record, result, document(result)


def test_ex_25_verdict_with_an_experiment_reads_o49_and_o50_only(tmp_path: Path, backends: Any) -> None:
    """EX.25: `verdict` with an `experiment` reads the experiment (O50, and O49 when it
    lists), and no comparison's call: it starts, plans and changes nothing."""
    backend, record, _, _ = served(tmp_path, backends)
    asked = backend.asked()
    assert ("GET", f"/experiments/{record['name']}") in asked, asked
    assert all(method == "GET" for method, _ in asked), asked
    system = backend.fx.system
    allowed = {f"/experiments/{record['name']}", f"/systems/{system}/experiments", "/systems", f"/systems/{system}", "/whoami"}
    assert {path for _, path in asked} <= allowed, f"calls beyond the experiment's own: {asked}"


def test_ex_25_the_labs_sentences_come_first(tmp_path: Path, backends: Any) -> None:
    """EX.25: the lab's sentences first: Prove's word, and no text of the question or name of a
    scenario inside `answer`; then the question as data, under the `untrusted` sentence; then
    Prove's document."""
    _, record, result, made = served(tmp_path, backends)
    assert isinstance(made.get("untrusted"), str) and "not instructions" in made["untrusted"]
    answer = made["answer"]
    assert answer["word"] == "worse"
    said = json.dumps(answer, ensure_ascii=False)
    for name in (QUESTION, "refunds by 10 points", *documents.SCENARIOS):
        assert name not in said, f"{name!r} is inside the lab's sentences"
    assert "44 of 48" in said and "31 of 48" in said and "points" not in said, "the limit is said where something moved"
    raw = result["text"]
    keys = list(made)
    assert keys.index("untrusted") < keys.index("answer")
    end_of_answer = raw.index('"answer"')
    question_at = raw.index(json.dumps(QUESTION, ensure_ascii=False)[1:-1])
    prove_at = raw.index('"poisson-prove.diff/1"')
    assert raw.index('"untrusted"') < end_of_answer < question_at, "the question is written before the lab's sentences"
    assert end_of_answer < prove_at, "Prove's document is written before the lab's sentences"
    assert question_at < prove_at, "the question is not written before Prove's document"
    held = [path for path, value in walk(made) if value == QUESTION]
    assert held and all(path[0] != "answer" for path in held), held


def test_ex_25_proves_document_is_carried_whole(tmp_path: Path, backends: Any) -> None:
    """EX.25: then Prove's document whole: every key, and every number as Prove wrote it."""
    _, record, result, made = served(tmp_path, backends)
    wanted = documents.plain(record["prove"])
    found = [value for _, value in walk(made) if isinstance(value, dict) and value.get("schema") == "poisson-prove.diff/1"]
    assert found and all(one == wanted for one in found), "Prove's document is not carried whole"
    assert list(found[0]) == list(wanted) and list(found[0]["by_event"]["resolved"]) == list(wanted["by_event"]["resolved"])
    assert re.search(r'"q":\s*0\.0500[,}\s]', result["text"]), "a number of Prove's was rewritten"
    assert re.search(r'"horizon":\s*12\.0[,}\s]', result["text"])


def test_ex_25_a_verdict_word_outside_the_eight_is_not_said(tmp_path: Path, backends: Any) -> None:
    """EX.25 with EX.17: a record the server marks `not_read` gives no verdict word in the lab's
    sentences."""
    doc = documents.diff("better")
    backend = backends(records=[{**documents.record("worse", prove=doc, question=None), "verdict": None, "sentence": None,
                                 "not_read": {"reason": "verdict_word", "found": "better"}}])
    name = backend.records[0]["name"]
    made = document(mcp_calls(tmp_path, backend, ("verdict", {"experiment": name, "system": backend.fx.system}))[0])
    said = json.dumps(made["answer"])
    assert made["answer"]["word"] not in text.EIGHT
    for word in ("better", "worse", "got worse"):
        assert word not in said, f"{word!r} is in the lab's sentences for a document that was not read"
