"""The `plan` tool: F6.42, F6.44 to F6.48, F6.50 to F6.54, and F6.115 for it.

`poisson mcp` runs as a child process against the stand-in local server, which answers O20 with
a plan in the built server's shape, written in a layout a second writer would not reproduce.
F6.43, F6.49 and F6.55 are lane S (`test_f6p_served.py`).
"""

from __future__ import annotations

import json
from typing import Any

import jsonschema
import pytest

import f6p_backend as b
import f6p_support as s
from f6p_support import Lab, members

pytestmark = pytest.mark.unit

NO_KEY = {"reason": "key_missing", "sentence": "This plan is not ready: the key OPENAI_API_KEY was not found.", "next": None,
          "names": ["OPENAI_API_KEY"]}


def planned(lab: Lab, given: dict[str, Any] | None = None, **spec: Any) -> Any:
    lab.backend.plan_spec = spec
    return lab.one("plan", given if given is not None else {"kind": "compare"})


def the_plan(lab: Lab) -> dict[str, Any]:
    (held,) = lab.backend.plans.values()
    return json.loads(lab.backend.sent[held["name"]])


# --- F6.42 --------------------------------------------------------------------------------------------

VALID = [
    {"kind": "smoke"},
    {"kind": "baseline"},
    {"kind": "compare"},
    {"kind": "compare", "arm": {"kind": "working_tree", "ref": None, "model": None}},
    {"kind": "compare", "arm": {"kind": "ref", "ref": "release", "model": None}},
    {"kind": "compare", "from_node": "refunds-prompt"},
    {"kind": "compare", "scenarios": ["refund_request", "seat_change"]},
    {"kind": "compare", "all": True},
    {"kind": "baseline", "cap_usd": "2.50"},
    {"kind": "baseline", "where": "this_machine"},
    {"kind": "baseline", "where": "own_cloud"},
    {"kind": "baseline", "system": b.SYSTEM},
]


@pytest.mark.parametrize("given", VALID, ids=[json.dumps(g, sort_keys=True) for g in VALID])
def test_f6_42_a_valid_input_reaches_o20_once_as_the_mcp_client(lab: Lab, given: dict[str, Any]) -> None:
    """F6.42: each valid input reaches O20 once with the client word `mcp`, an `Idempotency-Key`,
    the install's id and a body of the keys it was given."""
    made = lab.one("plan", given)
    assert made.is_error is False and made.doc["result"] == "planned"
    (seen,) = lab.backend.of("O20")
    assert seen.method == "POST" and seen.path == f"/systems/{b.SYSTEM}/plans"
    assert seen.headers["x-poisson-client"] == "mcp" and seen.headers["x-poisson-contract"] == "1.1"
    assert seen.headers["authorization"] == f"Bearer {lab.backend.token}"
    assert seen.headers.get("idempotency-key"), "O20 carries no Idempotency-Key"
    assert seen.headers.get("x-poisson-install") == b.INSTALL
    body = seen.json
    wanted = {key: held for key, held in given.items() if key != "system"}
    arm = body.pop("arm", None)
    if "arm" in wanted:
        assert arm == wanted.pop("arm")
    elif given["kind"] == "compare":
        assert arm is None or arm.get("kind") == "working_tree", "a comparison's default arm is the working tree"
    else:
        assert arm is None, "an arm was sent for a kind that takes none"
    if "where" not in wanted:
        assert body.pop("where", "this_machine") == "this_machine"
    if "all" not in wanted:
        assert body.pop("all", False) is False
    assert body == wanted
    assert [seen.call.id for seen in lab.backend.requests if seen.method != "GET"] == ["O20"]


def test_f6_42_every_call_has_a_fresh_idempotency_key(lab: Lab) -> None:
    """A fresh `Idempotency-Key` per call, so the same question asked twice is two plans."""
    lab.ask(("plan", {"kind": "baseline"}), ("plan", {"kind": "baseline"}))
    keys = [seen.headers.get("idempotency-key") for seen in lab.backend.of("O20")]
    assert len(keys) == 2 and all(keys) and keys[0] != keys[1]


def test_f6_42_the_cap_is_sent_only_when_given(lab: Lab) -> None:
    """With no `cap_usd` the cap is the setup file's, which the local server reads. The
    tool sends none of its own."""
    without, given = lab.ask(("plan", {"kind": "baseline"}), ("plan", {"kind": "baseline", "cap_usd": "0.75"}))
    first, second = lab.backend.of("O20")
    assert "cap_usd" not in first.json
    assert second.json["cap_usd"] == "0.75" and given.doc["cost"]["cap_usd"] == "0.75"
    assert without.doc["cost"]["cap_usd"] == "5.00"


BAD = [
    ({}, "missing_field", "kind"),
    ({"scenarios": ["refund_request"]}, "missing_field", "kind"),
    ({"kind": "compare", "start": True}, "unknown_field", "start"),
    ({"kind": "compare", "yes": True}, "unknown_field", "yes"),
    ({"kind": "compare", "brief": True}, "unknown_field", "brief"),
    ({"kind": "smoke", "arm": {"kind": "working_tree", "ref": None, "model": None}}, "wrong_field", "arm"),
    ({"kind": "baseline", "arm": {"kind": "ref", "ref": "release", "model": None}}, "wrong_field", "arm"),
    ({"kind": "start"}, "bad_value", "kind"),
    ({"kind": 7}, "bad_value", "kind"),
    ({"kind": "compare", "scenarios": "refund_request"}, "bad_value", "scenarios"),
    ({"kind": "compare", "scenarios": [7]}, "bad_value", "scenarios"),
    ({"kind": "compare", "all": "yes"}, "bad_value", "all"),
    ({"kind": "compare", "from_node": 7}, "bad_value", "from_node"),
    ({"kind": "baseline", "cap_usd": 2.5}, "bad_value", "cap_usd"),
    ({"kind": "baseline", "cap_usd": "-1"}, "bad_value", "cap_usd"),
    ({"kind": "baseline", "where": "the moon"}, "bad_value", "where"),
    ({"kind": "baseline", "system": 7}, "bad_value", "system"),
    ({"kind": "compare", "arm": "working_tree"}, "bad_value", "arm"),
]


@pytest.mark.parametrize("given,reason,key", BAD, ids=[f"{r}:{json.dumps(g, sort_keys=True)}" for g, r, _ in BAD])
def test_f6_42_a_bad_input_makes_no_call_and_says_which_key(lab: Lab, given: dict[str, Any], reason: str, key: str) -> None:
    """F6.42: an unknown key, a missing `kind`, a key that belongs to another kind, or a
    value of the wrong type is `bad_request` with one of the four reason words, and no call is
    made. The sentence names the key and never its value."""
    made = lab.one("plan", given)
    doc = made.doc
    assert made.is_error is True and doc["result"] == "bad_request"
    assert doc["refusal"]["error"] == "bad_request" and doc["refusal"]["reason"] == reason
    assert key in doc["refusal"]["sentence"]
    for value in ("the moon", "release", "-1", "2.5"):
        assert value not in doc["refusal"]["sentence"]
    assert doc["answer"] is None and doc["plan"] is None and doc["approve_with"] is None and doc["started"] is False
    assert lab.backend.requests == [], "a bad request reached the local server"


# --- F6.44, F6.115 ------------------------------------------------------------------------------------


def every_result(labs: Any) -> list[tuple[str, Any]]:
    """One result of each kind the tool gives, each from a machine of its own."""
    out = []
    lab = labs()
    out.append(("planned", planned(lab)))
    lab = labs()
    out.append(("not_ready", planned(lab, {"kind": "baseline"}, not_ready=NO_KEY, estimate=None, mde=None)))
    lab = labs(fail={"O20": (409, "refused", "lab_folder_not_own", "The folder .poisson/lab holds files that are not the lab's, so nothing was written there.", None)})
    out.append(("refused", lab.one("plan", {"kind": "baseline"})))
    lab = labs(system=None)
    out.append(("not_here", lab.one("plan", {"kind": "baseline"})))
    lab = labs()
    out.append(("bad_request", lab.one("plan", {})))
    lab = labs(fail={"O20": (503, "unavailable", "prove_missing", "poisson-prove was not found on this machine.", None)})
    out.append(("unavailable", lab.one("plan", {"kind": "baseline"})))
    return out


def test_f6_44_one_text_block_holding_the_same_document_with_the_keys_in_order(labs: Any) -> None:
    """F6.44, F6.115: structured content and one text block holding the same document, with the
    read tools' keys in their order, the plan's named keys between `lists` and `refusal`, and the
    plan last. Every key is present in every result."""
    for wanted, made in every_result(labs):
        assert made.blocks == 1 and made.kinds == ("text",), wanted
        assert json.loads(made.text) == made.structured, wanted
        assert tuple(members(made.text)) == s.KEYS["plan"], wanted
        assert tuple(made.structured) == s.KEYS["plan"], wanted
        doc = made.doc
        assert doc["schema"] == s.SCHEMAS["plan"] and doc["untrusted"] == s.UNTRUSTED and doc["worded_by"] == s.worded_by()
        assert doc["result"] == wanted
        assert doc["started"] is False
        assert made.is_error is (wanted == "bad_request"), wanted
        if wanted in ("planned", "not_ready"):
            assert tuple(doc["answer"]) == s.ANSWER_KEYS and doc["refusal"] is None
            assert all(tuple(line) == s.LINE_KEYS for line in doc["answer"]["lines"])
            assert doc["answer"]["word"] is None
        else:
            assert doc["answer"] is None and doc["lists"] is None and doc["plan"] is None
            assert tuple(doc["refusal"]) == s.REFUSAL_KEYS
            for key in ("conversations", "cost", "can_catch", "same_conversations", "approve_with", "not_ready", "setup_behind",
                        "expires_at"):
                assert doc[key] is None, (wanted, key)


def test_f6_44_every_result_validates_against_the_published_output_schema(labs: Any) -> None:
    lab = labs()
    (tool,) = [one for one in lab.tools() if one["name"] == "plan"]
    for wanted, made in every_result(labs):
        jsonschema.validate(made.structured, tool["outputSchema"])
        jsonschema.validate(made.doc, tool["outputSchema"])


def test_f6_44_the_sentences_are_sent_before_any_name(lab: Lab) -> None:
    """In the structured content as sent, no string read from the
    repo is written before the end of `answer`."""
    lab.backend.plan_spec = {"scenarios": ("PCT-MARK-a", "PCT-MARK-b", "PCT-MARK-c")}
    (made,) = lab.ask(("plan", {"kind": "compare"}), sent=True)
    for text in (made.text, made.sent):
        assert "PCT-MARK" in text
        assert tuple(members(text)) == s.KEYS["plan"]
        assert text.index("PCT-MARK") > members(text)["answer"].end


def test_f6_44_a_servers_refusal_reaches_the_result_verbatim(labs: Any) -> None:
    """As for the read tools, a contract error document reaches `refusal` with its `error`,
    `reason`, `sentence` and `next` as they were; 503 is `unavailable`; neither is an error of
    the tool."""
    said = (409, "refused", "name_taken", "Another folder is already registered under this system's name.", "poisson up")
    lab = labs(fail={"O20": said})
    made = lab.one("plan", {"kind": "baseline"})
    assert made.is_error is False and made.doc["result"] == "refused"
    assert made.doc["refusal"] == {"error": "refused", "reason": "name_taken", "sentence": said[3], "next": "poisson up"}
    assert len(lab.backend.of("O20")) == 1, "a refused call was sent again"


def test_f6_44_with_no_setup_file_there_is_nothing_to_plan_on(labs: Any) -> None:
    """No `poisson.toml` and no `system` is `not_here`, `no_setup`, and O20 is
    not sent."""
    lab = labs(system=None)
    made = lab.one("plan", {"kind": "baseline"})
    assert made.doc["result"] == "not_here" and made.doc["refusal"]["reason"] == "no_setup"
    assert lab.backend.of("O20") == []


# --- F6.45 --------------------------------------------------------------------------------------------


@pytest.mark.parametrize("kind", ["smoke", "baseline", "compare"])
def test_f6_45_the_plan_is_carried_byte_for_byte(lab: Lab, kind: str) -> None:
    """F6.45: `plan` in the result equals O20's response byte for byte."""
    (made,) = lab.ask(("plan", {"kind": kind}), sent=True)
    (held,) = lab.backend.plans.values()
    sent = lab.backend.sent[held["name"]].decode("utf-8")
    assert members(made.text)["plan"].text(made.text) == sent
    assert made.structured["plan"] == json.loads(sent)
    assert json.loads(members(made.sent)["plan"].text(made.sent)) == json.loads(sent)


def test_f6_45_every_other_field_is_the_plans_own(lab: Lab) -> None:
    """F6.45: every other field equals the plan's field it is copied from."""
    doc = planned(lab, setup_behind=2, leaves_out=("lost_bag", "irregular_ops"), asked=b.SCENARIOS).doc
    plan = the_plan(lab)
    assert doc["approve_with"] == plan["approve_with"]
    assert doc["expires_at"] == plan["expires_at"] and doc["made_by"] == plan["made_by"] == "mcp"
    assert doc["setup_behind"] == plan["setup_behind"] == 2
    assert doc["not_ready"] is None
    assert doc["ran"] == plan["ran"]
    lists = doc["lists"]
    assert lists["name"] == plan["name"] and lists["kind"] == plan["kind"] and lists["arm"] == plan["arm"] and lists["where"] == plan["where"]
    assert lists["calls"] == plan["calls"]
    assert s.names_in(lists["covers"]["items"]) == plan["covers"] and lists["covers"]["left_out"] == 0
    assert s.names_in(lists["leaves_out"]["items"]) == plan["leaves_out"] and lists["leaves_out"]["left_out"] == 0
    assert doc["cost"]["estimate_usd"] == plan["estimate_usd"] and doc["cost"]["cap_usd"] == plan["cap_usd"]
    assert doc["cost"]["source"] == plan["estimate_source"] and doc["cost"]["basis"] == plan["sweep"]["cost"]["agent_basis"]
    assert doc["conversations"]["total"] == plan["episodes"]


def test_f6_45_a_name_in_a_list_is_carried_by_a_reference(lab: Lab) -> None:
    """As for the read tools, each scenario in `covers` and `leaves_out` is an item with a
    `ref`, `scenario N`, and no two items share one."""
    doc = planned(lab, leaves_out=("lost_bag", "irregular_ops")).doc
    items = [*doc["lists"]["covers"]["items"], *doc["lists"]["leaves_out"]["items"]]
    refs = [item["ref"] for item in items]
    assert len(refs) == 5 and len(set(refs)) == 5
    assert all(ref.startswith("scenario ") and ref.removeprefix("scenario ").isdigit() for ref in refs), refs


# --- F6.46 --------------------------------------------------------------------------------------------


def test_f6_46_a_comparison_has_two_sides_of_the_same_conversations(lab: Lab) -> None:
    """F6.46: `total` is the plan's `episodes`; a comparison has a `baseline` side, already
    recorded, and a `change` side of the same scenarios and replicates; the sides sum to `total`
    plus `reused`."""
    held = planned(lab).doc["conversations"]
    plan = the_plan(lab)
    assert tuple(held) == ("total", "new", "reused", "sides")
    assert held["total"] == plan["episodes"] == 72
    assert [side["side"] for side in held["sides"]] == ["baseline", "change"]
    baseline, change = held["sides"]
    for side in held["sides"]:
        assert tuple(side) == ("side", "scenarios", "per_scenario", "conversations", "new")
    assert change["scenarios"] == baseline["scenarios"] == len(plan["covers"]) == 3
    assert change["per_scenario"] == baseline["per_scenario"] == plan["sweep"]["plan"]["replicates"] == 24
    assert change["conversations"] == baseline["conversations"] == 72
    assert baseline["new"] is False and change["new"] is True
    assert held["new"] == 72 and held["reused"] == 72
    assert sum(side["conversations"] for side in held["sides"]) == held["total"] + held["reused"]


@pytest.mark.parametrize("kind,scenarios,each", [("smoke", 1, 1), ("baseline", 3, 24)])
def test_f6_46_a_smoke_or_a_baseline_has_one_side_all_new(lab: Lab, kind: str, scenarios: int, each: int) -> None:
    """One side; a smoke is one conversation of one scenario, a baseline every scenario at
    the setup's replicates. Nothing is reused."""
    held = planned(lab, {"kind": kind}).doc["conversations"]
    plan = the_plan(lab)
    (side,) = held["sides"]
    assert side["scenarios"] == scenarios == len(plan["covers"]) and side["per_scenario"] == each
    assert side["conversations"] == held["total"] == held["new"] == plan["episodes"] == scenarios * each
    assert side["new"] is True and held["reused"] == 0
    assert sum(one["conversations"] for one in held["sides"]) == held["total"] + held["reused"]


def test_f6_46_the_size_sentence_is_the_plans_own_count(lab: Lab) -> None:
    """The size sentence: "{total} conversations: {per side}, on the same scenarios and seeds as the
    baseline." For a baseline or a single conversation the second half is left out."""
    made = lab.ask(("plan", {"kind": "compare"}), ("plan", {"kind": "baseline"}), ("plan", {"kind": "smoke"}))
    compare, baseline, smoke = (s.sentences(one.doc["answer"])[1] for one in made)
    assert compare.startswith("72 conversations: ") and compare.endswith(s.SAME_AS_BASELINE)
    assert "24" in compare and "3" in compare
    for line, total in ((baseline, "72"), (smoke, "1")):
        assert line.startswith(f"{total} conversation") and "baseline" not in line and "seeds" not in line and line.endswith(".")


def test_f6_46_a_large_count_is_written_as_f5_writes_it(lab: Lab) -> None:
    doc = planned(lab, {"kind": "baseline"}, replicates=400).doc
    assert doc["conversations"]["total"] == 1200
    assert s.sentences(doc["answer"])[1].startswith(f"{s.count(1200)} conversations: ")


# --- F6.47 --------------------------------------------------------------------------------------------


def test_f6_47_the_estimate_and_the_cap_are_the_plans_money_strings(lab: Lab) -> None:
    """F6.47: the estimate and the cap are the plan's own money strings. (It catches
    `estimate_usd` parsed from Prove's plan string, which here says another amount.)"""
    doc = planned(lab, estimate="1.630", cap="5.00").doc
    # `measured_at` is the day of the conversation the estimate was measured from; this plan
    # carries no measure, so it is null.
    assert set(doc["cost"]) == {"estimate_usd", "source", "cap_usd", "basis", "measured_at"}
    assert tuple(key for key in doc["cost"] if key != "measured_at") == ("estimate_usd", "source", "cap_usd", "basis")
    assert doc["cost"] == {"estimate_usd": "1.630", "source": "spec", "cap_usd": "5.00", "basis": "spec", "measured_at": None}
    assert s.ESTIMATED.format(estimate=s.money("1.630"), cap=s.money("5.00")) in s.sentences(doc["answer"])
    assert "9.99" not in json.dumps({key: held for key, held in doc.items() if key != "plan"})


def test_f6_47_an_unknown_estimate_is_not_priced_and_never_zero(lab: Lab) -> None:
    """F6.47: with no estimate from Prove the field is `null`, the sentence reads "Not priced",
    and the string "$0" appears nowhere in the result."""
    made = planned(lab, estimate=None)
    doc = made.doc
    assert doc["result"] == "planned"
    assert doc["cost"]["estimate_usd"] is None and doc["cost"]["source"] is None and doc["cost"]["basis"] is None
    assert doc["cost"]["cap_usd"] == "5.00"
    said = s.sentences(doc["answer"])
    assert s.NOT_PRICED.format(cap=s.money("5.00")) in said
    assert not any(line.startswith("Estimated") for line in said)
    assert "$0" not in made.text and "$0" not in json.dumps(made.structured, ensure_ascii=False)


def test_f6_47_recorded_replies_read_zero_because_prove_says_so(lab: Lab) -> None:
    """A run on recorded replies reads $0 because Prove's document says so,
    and the plan adds the recorded replies sentence."""
    doc = planned(lab, estimate="0", calls="recorded replies", arm={"kind": "replay", "ref": None, "model": None}).doc
    assert doc["cost"]["estimate_usd"] == "0" and doc["lists"]["calls"] == "recorded replies"
    said = s.sentences(doc["answer"])
    assert s.RECORDED in said
    assert not any(line.startswith("Not priced") for line in said)


# --- F6.48 --------------------------------------------------------------------------------------------


def test_f6_48_the_limit_is_proves_design_figure_worded_about(lab: Lab) -> None:
    """F6.48: `points` is Prove's `design_mde.mde` as Prove wrote it, `source`
    names the field, and the sentence says "about", in points rounded up."""
    (made,) = lab.ask(("plan", {"kind": "compare"}), sent=True)
    held = made.doc["can_catch"]
    assert tuple(held) == ("points", "about", "source", "per_scenario")
    assert held["per_scenario"] is None
    assert "design_mde" in held["source"]
    assert held["points"] == 0.2812 and held["points"] == made.doc["plan"]["sweep"]["design_mde"]["mde"]
    assert s.CAN_CATCH.format(points=s.points("0.28120")) in s.sentences(made.doc["answer"])
    assert s.points("0.28120") == "28.2"


def test_f6_48_with_no_figure_the_row_is_there_and_says_not_known(lab: Lab) -> None:
    """F6.48: with none, `points` is `null`, `reason` is `not_in_plan`, the limit sentence is
    the one that says the limit is not known, and the plan is still ready. (It catches
    `can_catch` left out.)"""
    doc = planned(lab, {"kind": "smoke"}, mde=None).doc
    assert doc["result"] == "planned" and doc["not_ready"] is None
    assert doc["can_catch"] == {"points": None, "reason": "not_in_plan"}
    said = s.sentences(doc["answer"])
    assert s.NOT_KNOWN in said and not any("could catch a change of about" in line for line in said)


@pytest.mark.parametrize("given,spec", [({"kind": "compare"}, {}), ({"kind": "baseline"}, {}), ({"kind": "smoke"}, {"mde": None}),
                                        ({"kind": "baseline"}, {"not_ready": NO_KEY}), ({"kind": "compare"}, {"estimate": None})])
def test_f6_48_can_catch_is_in_every_result_that_has_a_plan(lab: Lab, given: dict[str, Any], spec: dict[str, Any]) -> None:
    doc = planned(lab, given, **spec).doc
    assert isinstance(doc["can_catch"], dict) and "points" in doc["can_catch"]
    assert doc["plan"] is not None


def test_f6_48_no_per_scenario_figure_is_on_a_plan(lab: Lab) -> None:
    """F6.48, KT14: no per-scenario figure appears before a comparison."""
    doc = planned(lab).doc
    assert doc["can_catch"]["per_scenario"] is None
    outside = json.dumps({key: held for key, held in doc.items() if key != "plan"})
    assert "per scenario" not in outside and "in each scenario" not in outside
    limits = [line for line in s.sentences(doc["answer"]) if "points" in line]
    assert limits == [s.CAN_CATCH.format(points="28.2")]


def test_f6_48_a_plan_has_no_same_conversations_for_one_side(lab: Lab) -> None:
    """For `smoke` and `baseline`, `same_conversations` is `null`."""
    smoke, baseline = lab.ask(("plan", {"kind": "smoke"}), ("plan", {"kind": "baseline"}))
    assert smoke.doc["same_conversations"] is None and baseline.doc["same_conversations"] is None


# --- F6.50, F6.115 ------------------------------------------------------------------------------------

MARK = "pct9mark"


def marked(lab: Lab, **spec: Any) -> Any:
    """A plan with a marker planted as every scenario id, the part's name, a path and each
    model's name."""
    scenarios = tuple(f"{MARK}-scenario-{n}" for n in range(4))
    return planned(lab, {"kind": "compare", "from_node": f"{MARK}-part", "scenarios": list(scenarios[:2])},
                   scenarios=scenarios[:2], leaves_out=scenarios[2:], asked=scenarios[:2], from_node=f"{MARK}-part",
                   calls={"client": f"{MARK}-client", "model": f"{MARK}-model", "simulated_customer": f"{MARK}-customer"},
                   arm={"kind": "model", "ref": None, "model": f"{MARK}-model"}, **spec)


@pytest.mark.parametrize("spec", [{}, {"not_ready": {"reason": "no_baseline", "sentence": "This system has no baseline to compare against.",
                                                     "next": "/plan baseline", "names": [f"{MARK}-name"]}},
                                  {"estimate": None, "mde": None}, {"setup_behind": 3}])
def test_f6_50_no_sentence_holds_a_name(lab: Lab, spec: dict[str, Any]) -> None:
    """F6.50, F6.115: no sentence in `answer` holds a scenario id, a part's name, a path or a
    model's name, whole or in part, with markers planted in each. The names are in the lists and
    in `plan`. (It catches a plan line that holds the changed file's name.)"""
    made = marked(lab, **spec)
    doc = made.doc
    assert MARK not in s.lab_words(doc)
    assert MARK not in json.dumps([doc["conversations"], doc["cost"], doc["can_catch"], doc["approve_with"]["command"].split()[:2]])
    lists = json.dumps(doc["lists"])
    for planted in (f"{MARK}-scenario-0", f"{MARK}-scenario-3", f"{MARK}-model"):
        assert planted in lists, planted
    assert f"{MARK}-part" in json.dumps(doc["plan"])
    assert made.text.index(MARK) > members(made.text)["answer"].end


def test_f6_50_a_marker_as_the_systems_own_name_stays_out_of_the_sentences(labs: Any) -> None:
    """The plan's name holds the system's, so the approve command and the page's address hold it
    as data: `answer.next` and `answer.open` point at them and the sentences name nothing."""
    lab = labs(system=f"{MARK}-agents", systems=(f"{MARK}-agents",))
    doc = lab.one("plan", {"kind": "baseline"}).doc
    assert doc["result"] == "planned"
    assert MARK not in "\n".join(s.sentences(doc["answer"]))
    assert doc["answer"]["next"] == doc["approve_with"]["command"] and doc["answer"]["open"] == doc["approve_with"]["url"]
    assert MARK in doc["approve_with"]["command"]


# --- the sentences, in order --------------------------------------------------------------------


def test_3_4_the_sentences_of_a_ready_comparison_in_order(lab: Lab) -> None:
    """The headline, the size, the cost, the limit, what is left out, when behind, the
    approval, in that order, each a line with `about`, `sentence` and `next`."""
    doc = planned(lab, leaves_out=("lost_bag", "irregular_ops"), setup_behind=2).doc
    said = s.sentences(doc["answer"])
    assert said[0] == s.PLANNED == doc["answer"]["headline"]
    assert said[1].startswith("72 conversations: ") and said[1].endswith(s.SAME_AS_BASELINE)
    assert said[2] == s.ESTIMATED.format(estimate="$1.63", cap="$5.00")
    assert said[3] == s.CAN_CATCH.format(points="28.2")
    assert said[4].startswith("2 scenarios are left out")
    assert said[5] == s.BEHIND.format(n=2)
    assert said[6] == s.APPROVAL
    assert len(said) == 7
    assert doc["answer"]["next"] == doc["approve_with"]["command"] and doc["answer"]["open"] == doc["approve_with"]["url"]


def test_3_4_lines_that_do_not_apply_are_not_there(lab: Lab) -> None:
    """Nothing left out and nothing behind, so neither line."""
    said = s.sentences(planned(lab).doc["answer"])
    assert len(said) == 5 and said[-1] == s.APPROVAL
    assert not any("left out" in line or "behind" in line for line in said)


def test_3_4_a_plan_that_is_not_ready_says_so_then_its_own_sentence_then_the_approval(lab: Lab) -> None:
    """"A plan was made and it is not ready.", then the plan's own sentence, then the approval
    sentence, because a plan exists."""
    doc = planned(lab, {"kind": "baseline"}, not_ready=NO_KEY).doc
    assert s.sentences(doc["answer"]) == [s.NOT_READY, NO_KEY["sentence"], s.APPROVAL]


def test_3_4_with_no_plan_there_is_no_approval_sentence(labs: Any) -> None:
    """"No plan was made." and no approval sentence; the server's own sentence is the
    refusal's."""
    lab = labs(fail={"O20": (409, "refused", "no_setup", "That folder holds no poisson.toml.", None)})
    made = lab.one("plan", {"kind": "baseline"})
    assert made.doc["answer"] is None and made.doc["approve_with"] is None
    assert "approve_with" not in made.doc["refusal"]["sentence"]
    assert made.doc["refusal"]["sentence"] == "That folder holds no poisson.toml."


# --- F6.51, F6.115 ------------------------------------------------------------------------------------


def big(lab: Lab, **spec: Any) -> Any:
    covers = tuple(f"scenario-with-a-long-enough-name-{n:03d}" for n in range(400))
    lab.backend.plan_spec = {"scenarios": covers, "leaves_out": tuple(f"left-out-scenario-{n:03d}" for n in range(60)),
                             "asked": covers, **spec}
    (made,) = lab.ask(("plan", {"kind": "compare"}), sent=True)
    return made


def test_f6_51_a_plan_of_400_scenarios_is_under_the_limit_and_says_what_it_left_out(lab: Lab) -> None:
    """F6.51: the larger of the two copies is under 30,000 bytes; `plan` is left out
    first, then `covers` and `leaves_out` are cut to their first 40 with `left_out` counts; what
    was left out is said."""
    made = big(lab)
    doc = made.doc
    assert len(lab.backend.sent[doc["lists"]["name"]]) > s.LIMIT, "the plan is not large enough to show anything"
    assert made.measured < s.LIMIT, f"{made.measured} bytes"
    assert doc["plan"] is None
    assert isinstance(doc["trimmed"], dict) and "plan" in json.dumps(doc["trimmed"]["left_out"])
    covers, leaves_out = doc["lists"]["covers"], doc["lists"]["leaves_out"]
    assert len(covers["items"]) == s.LIST_CAP and covers["left_out"] == 360
    assert s.names_in(covers["items"]) == [f"scenario-with-a-long-enough-name-{n:03d}" for n in range(40)]
    assert len(leaves_out["items"]) == s.LIST_CAP and leaves_out["left_out"] == 20
    assert json.loads(made.sent) == made.structured and tuple(members(made.sent)) == s.KEYS["plan"]


def test_f6_51_the_facts_a_person_approves_on_are_whole(lab: Lab) -> None:
    """F6.51, F6.115: `conversations`, `cost`, `can_catch`, `same_conversations`, `approve_with`
    and `not_ready` survive the size rule, and so does every sentence. (It catches a trimmed
    form that drops `can_catch`.)"""
    doc = big(lab, setup_behind=2).doc
    plan = json.loads(lab.backend.sent[doc["lists"]["name"]])
    assert doc["trimmed"] is not None
    assert doc["conversations"]["total"] == plan["episodes"] == 9600
    assert [side["scenarios"] for side in doc["conversations"]["sides"]] == [400, 400]
    assert doc["cost"] == {"estimate_usd": "1.63", "source": "spec", "cap_usd": "5.00", "basis": "spec", "measured_at": None}
    assert doc["can_catch"]["points"] == 0.2812 and doc["can_catch"]["per_scenario"] is None
    assert doc["approve_with"] == plan["approve_with"] and doc["not_ready"] is None
    assert "same_conversations" in doc
    said = s.sentences(doc["answer"])
    assert said[0] == s.PLANNED and said[-1] == s.APPROVAL and s.CAN_CATCH.format(points="28.2") in said
    assert said[1].startswith(f"{s.count(9600)} conversations: ")
    assert any(line.startswith("60 scenarios are left out") for line in said)


def test_f6_51_a_trimmed_plan_that_is_not_ready_keeps_its_reason_whole(lab: Lab) -> None:
    held = {"reason": "no_baseline", "sentence": "This system has no baseline to compare against.", "next": "/plan baseline",
            "names": None}
    doc = big(lab, not_ready=held).doc
    assert doc["trimmed"] is not None and doc["result"] == "not_ready"
    assert doc["not_ready"] == held


def test_f6_51_a_small_plan_is_whole_and_says_nothing_was_left_out(lab: Lab) -> None:
    (made,) = lab.ask(("plan", {"kind": "compare"}), sent=True)
    assert made.doc["trimmed"] is None and made.doc["plan"] is not None
    assert made.measured < s.LIMIT


# --- F6.52 --------------------------------------------------------------------------------------------


def test_f6_52_the_approve_command_names_the_plan_and_the_address_holds_no_code(lab: Lab) -> None:
    """F6.52, OT20: `approve_with.command` is `poisson approve <the plan's name>` and
    `approve_with.url` is the plan's page, as the plan gave it, with no code in it."""
    doc = planned(lab).doc
    plan = the_plan(lab)
    assert tuple(doc["approve_with"]) == ("command", "url")
    assert doc["approve_with"]["command"] == f"poisson approve {plan['name']}" == f"poisson approve {doc['lists']['name']}"
    assert doc["approve_with"]["url"] == plan["approve_with"]["url"] == f"{lab.backend.origin}/{b.SYSTEM}/runs/{plan['name']}"
    assert "?" not in doc["approve_with"]["url"] and "code" not in doc["approve_with"]["url"]


def test_f6_52_no_one_time_code_and_no_token_is_in_a_result(lab: Lab) -> None:
    """F6.52: the tool asks for no code (O45 is never sent), and neither a code nor the token is
    anywhere in the result or on standard error."""
    (made,) = lab.ask(("plan", {"kind": "compare"}), sent=True)
    assert lab.backend.of("O45") == []
    for text in (made.text, made.sent, lab.stderr()):
        assert "pct-one-time-code" not in text and "code=" not in text
        assert lab.backend.token not in text


# --- F6.53 --------------------------------------------------------------------------------------------

NOT_READY = [
    {"reason": "key_missing", "sentence": "This plan is not ready: the key OPENAI_API_KEY was not found.", "next": None, "names": ["OPENAI_API_KEY"]},
    {"reason": "setup_unaccepted", "sentence": "poisson.toml has not been accepted by a person as it stands.",
     "next": f"poisson approve {b.SYSTEM}-base-3", "names": None},
    {"reason": "arm_not_here", "sentence": "This kind of comparison runs from a later version of the lab.", "next": None, "names": None},
    {"reason": "where_not_here", "sentence": "Running on your own cloud comes with a later version of the lab.", "next": None, "names": None},
    {"reason": "over_cap", "sentence": "This plan's estimate is over its cap.", "next": "/plan baseline --cap 9.00", "names": None},
    {"reason": "a_reason_no_version_knows", "sentence": "Something a later server says.", "next": None, "names": None},
]


@pytest.mark.parametrize("held", NOT_READY, ids=[one["reason"] for one in NOT_READY])
def test_f6_53_a_plan_that_is_not_ready_says_the_plans_own_reason_and_is_no_error(lab: Lab, held: dict[str, Any]) -> None:
    """F6.53: `not_ready` with the plan's reason, sentence and `next`, and not an error. The
    reason list is open: a word this version does not know is passed on with its sentence."""
    made = planned(lab, {"kind": "baseline"}, not_ready=held)
    doc = made.doc
    assert made.is_error is False and doc["result"] == "not_ready" and doc["started"] is False
    # A next step typed in the chat with a flag in it is given as a call of this tool: an MCP
    # client passes arguments, never a flag. Everything else is the plan's own.
    said = {**held, "next": "plan, kind baseline, cap_usd 9.00"} if held["reason"] == "over_cap" else held
    assert doc["not_ready"] == said and tuple(doc["not_ready"]) == ("reason", "sentence", "next", "names")
    assert s.sentences(doc["answer"])[:2] == [s.NOT_READY, held["sentence"]]
    assert doc["plan"] is not None and doc["approve_with"] is not None
    assert [seen.call.id for seen in lab.backend.requests if seen.method != "GET"] == ["O20"]


def test_f6_53_a_missing_key_is_named_and_its_value_is_nowhere(lab: Lab) -> None:
    """F6.53: it names the variable and never its value. The value is planted in the server's
    own environment and in the project's `.env`."""
    secret = "sk-pct-PLANTED-0123456789"
    (lab.box.project / ".env").write_text(f"OPENAI_API_KEY={secret}\n", encoding="utf-8")
    lab.backend.plan_spec = {"not_ready": NOT_READY[0]}
    (made,) = lab.ask(("plan", {"kind": "baseline"}), sent=True, env={"OPENAI_API_KEY": secret})
    assert "OPENAI_API_KEY" in json.dumps(made.doc["not_ready"])
    for text in (made.text, made.sent, lab.stderr()):
        assert secret not in text
    assert all(secret not in seen.text for seen in lab.backend.requests)


def test_f6_53_own_cloud_is_passed_through_and_comes_back_not_ready(lab: Lab) -> None:
    """`where: "own_cloud"` is passed through and comes back not ready."""
    made = planned(lab, {"kind": "baseline", "where": "own_cloud"}, not_ready=NOT_READY[3], where="own_cloud", estimate=None, mde=None)
    (seen,) = lab.backend.of("O20")
    assert seen.json["where"] == "own_cloud"
    assert made.doc["result"] == "not_ready" and made.doc["lists"]["where"] == "own_cloud"


# --- F6.54 --------------------------------------------------------------------------------------------


@pytest.mark.parametrize("where", ["hosted", "cheapest"])
def test_f6_54_a_hosted_place_is_the_cloud_feature_sentence_once(lab: Lab, where: str) -> None:
    """F6.54, KT3: a `hosted` or `cheapest` place returns the cloud-feature sentence once, makes
    no plan, and the call is not sent again. It is not an error."""
    made = lab.one("plan", {"kind": "baseline", "where": where})
    doc = made.doc
    (seen,) = lab.backend.of("O20")
    assert seen.status == 402 and seen.json["where"] == where
    assert made.is_error is False and doc["result"] not in ("planned", "not_ready", "bad_request")
    assert doc["plan"] is None and doc["approve_with"] is None and doc["started"] is False and doc["answer"] is None
    said = "Hosted compute is a Poisson Cloud feature."
    assert doc["refusal"]["sentence"] == said and doc["refusal"]["next"] == "https://poissonlabs.ai/platform/"
    assert made.text.count(said) == 1
    assert lab.backend.plans == {}
