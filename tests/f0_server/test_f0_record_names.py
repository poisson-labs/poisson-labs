"""The names in a result record: what a row's `config` holds, how a name is written, and that under
keyed tool names no tool's name stands in clear in any part of a record.

A planted word is written into every source a record is built from (`f0_planted.py`). Each test
that says a record does not hold it first shows that the plant is read where it was put.
"""

from __future__ import annotations

import copy
import hashlib
import hmac
import json
import time
from pathlib import Path
from typing import Any

import pytest

import f0_planted as planted
from f0_support import Lab, holds
from test_f0_result_handoffs import ROW, SETUP, _Lab, span

NAMES_KEY = "f0-record-names-key"
KEYED = b'[cloud]\ntool_names = "keyed"\nkey_env = "DESK_NAMES_KEY"\n'
RUN = {"name": "desk-run-1", "role": None, "started": None, "captured": {"steps": False},
       "prove": {"run_id": "run-1", "status": "complete"}}


def hmac_of(name: str, key: str = NAMES_KEY) -> str:
    return hmac.new(key.encode("utf-8"), name.encode("utf-8"), hashlib.sha256).hexdigest()


def run_part(monkeypatch: pytest.MonkeyPatch, folder: Path, stored: list[dict[str, Any]], setup: bytes = SETUP, **prove: Any) -> dict[str, Any]:
    """One run of a record, from the record's own builder, its rows given as Prove's reader gives them."""
    from poisson_labs.server import _result as results
    from poisson_labs.server import _setup as setups
    from poisson_labs.server import _tools as tools

    monkeypatch.setenv("DESK_NAMES_KEY", NAMES_KEY)
    monkeypatch.setattr(tools, "rows", lambda folder, run_id: copy.deepcopy(stored))
    held = setups.Setup(setup)
    run = copy.deepcopy(RUN)
    run["prove"].update(prove)
    return results.run_part(_Lab(), folder, held, run, results.Names(held))


# ---------------------------------------------------------------- a row's `config`


def hunted(case: str, condition: str | None, *tools: str) -> dict[str, Any]:
    """A stored row of a Break hunt, as Break 0.3.6 writes one: a search row's cell is the case and the
    condition by name, any other stage's is the case alone."""
    changes = [{"applied": True, "applied_call": 1, "call": "#1", "fault": "lost_reply", "surface": "tool", "tool": tool} for tool in tools]
    return {"run_id": "desk-1-search", "config_hash": "0299c1d35f8b504b", "config": {"case": case, **({} if condition is None else {"condition": condition})},
            "seed": 1995755379, "replicate_index": 0, "outcome": "failed", "t": 0.5, "horizon": 120.0, "error": None,
            "meta": {"case_id": case, "poisson_break": {
                "schema": "poisson_break.run/1", "case": case, "condition": {"name": condition or "", "changes": changes},
                "calls": [{"tool": tool, "call": 1, "change": None, "real_ran": True} for tool in tools]}}}


@pytest.mark.parametrize("form", ["clear", "keyed"])
@pytest.mark.parametrize("condition", [None, "tool:issue_refund#1=lost_reply"], ids=["an arm's row", "a search row"])
def test_a_break_row_holds_its_case_under_scenario_and_no_condition(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, form: str,
                                                                    condition: str | None) -> None:
    part = run_part(monkeypatch, tmp_path, [hunted("lost-4825", condition, "issue_refund")], SETUP + (KEYED if form == "keyed" else b""))
    assert part["rows"][0]["config"] == {"scenario": "lost-4825"}
    assert not holds(part, "issue_refund") and not holds(part, "lost_reply")


def test_a_row_holds_the_axes_the_setup_declares_and_no_other(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    row = {**copy.deepcopy(ROW), "config": {"scenario": "refund", "retries": 2, "case": "c-1", "condition": "a note", "budget": 5}}
    declared = SETUP + b'[axes.scenario]\ntype = "categorical"\nvalues = ["refund"]\n[axes.retries]\ntype = "categorical"\nvalues = [1, 2]\n'
    assert run_part(monkeypatch, tmp_path, [row], declared)["rows"][0]["config"] == {"scenario": "refund", "retries": 2}
    assert run_part(monkeypatch, tmp_path, [row])["rows"][0]["config"] == {"scenario": "refund"}


def test_a_break_case_does_not_take_the_place_of_a_declared_axis(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    row = hunted("lost-4825", None)
    row["config"]["scenario"] = "refund"
    declared = SETUP + b'[axes.case]\ntype = "categorical"\nvalues = ["lost-4825"]\n'
    assert run_part(monkeypatch, tmp_path, [row], declared)["rows"][0]["config"] == {"case": "lost-4825", "scenario": "refund"}


def test_an_axis_value_that_is_no_plain_value_is_left_out(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """A scenario's input is a table or a list; an axis value in a record is a name, a number, true or false."""
    row = {**copy.deepcopy(ROW), "config": {"scenario": "refund", "input": {"order": "A1"}}}
    declared = SETUP + b'[axes.input]\ntype = "categorical"\nvalues = []\n'
    assert run_part(monkeypatch, tmp_path, [row], declared)["rows"][0]["config"] == {"scenario": "refund", "input": None}


def test_a_tally_holds_the_six_counts_and_nothing_else(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    counts = {"rows": 3, "with_outcome": 2, "no_outcome": 1, "timed_out": 0, "infra": 0, "other": 0}
    assert run_part(monkeypatch, tmp_path, [ROW], tally=counts)["tally"] == counts
    assert run_part(monkeypatch, tmp_path, [ROW], tally={**counts, "by_tool": {"issue_refund": 1}, "other": "issue_refund"})["tally"] == {
        **{key: value for key, value in counts.items() if key != "other"}}
    assert run_part(monkeypatch, tmp_path, [ROW])["tally"] is None


# ---------------------------------------------------------------- keyed tool names


@pytest.mark.parametrize("word", ["zq_cancel_flight", "zqrefund", "zqCancel.flight"])
def test_under_keyed_names_a_tools_name_is_nowhere_in_the_record(labs: Any, word: str) -> None:
    """The word is planted in every source; in clear it is read in each of `PLACES`, and under keyed names
    in no byte of the comparison's record or of either run's."""
    lab = labs()
    names = {**planted.plant(lab, word), "tool": word}
    made = lab.swap
    clear = planted.record(lab, made["name"]).json
    places = {path: which for path, which in planted.PLACES.items() if path != "runs[].rows[].error_type" or word.isidentifier()}
    for path, which in places.items():
        assert names[which] in planted.at(clear, path), f"{path}: the plant is not read here"
    assert holds(clear["comparison"]["sentence"], names["outcome"])
    key = planted.keyed(lab)
    for name in (made["name"], made["before"], made["after"]):
        reply = planted.record(lab, name)
        assert reply.json["tool_names"] == "keyed"
        assert not holds(reply.raw, word), [text for text in planted.texts(reply.json) if word in text][:5]
        assert not holds(reply.raw, key)
    body = planted.record(lab, made["name"]).json
    for path, which in places.items():
        written = planted.renamed(names[which], {tool: hmac_of(tool, key) for tool in ("refund", word)})
        assert written in planted.at(body, path), f"{path}: not the tool's keyed form"


def test_under_keyed_names_the_pull_requests_branches_hold_no_tools_name(labs: Any) -> None:
    lab = labs("pull_request")
    word = "zq_cancel_flight"
    check = lab.fx.flags["started_by_pull_request"]["comparison"]

    def branches(doc: dict) -> None:
        doc["job"]["started"]["pr"].update(branch=f"fix/{word}", base_branch=f"{word}-next")
        doc["runs"][0]["commit"]["branch"] = f"fix/{word}"

    planted.edit_json(planted.job_file(lab, check), branches)
    made = next(one for one in lab.fx.comparisons_newest_first if one["name"] == check)
    after = next(run["tool_id"] for run in lab.fx.runs if run["name"] == made["after"])
    planted.edit_rows(lab, after, lambda index, row: row["meta"].setdefault("trace", {"spans": []})["spans"].append(planted.tool_span(word)))
    lab.backend.restart()
    assert planted.record(lab, check).json["pr"]["base_branch"] == f"{word}-next"
    key = planted.keyed(lab)
    reply = planted.record(lab, check)
    assert reply.json["pr"]["branch"] == reply.json["system"]["branch"] == f"fix/{hmac_of(word, key)}"
    assert not holds(reply.raw, word)


def test_a_keyed_record_still_joins(labs: Any) -> None:
    """One name is one text in the whole record: the rows' outcomes and scenarios are the setup's and
    Prove's document's, and the sentence is the document's own."""
    lab = labs()
    planted.plant(lab, "zqrefund")
    planted.keyed(lab)
    body = planted.record(lab, lab.swap["name"]).json
    prove = body["comparison"]["prove"]
    declared = {body["setup"]["outcomes"]["success"], body["setup"]["outcomes"]["default"], *body["setup"]["outcomes"]["failure"]}
    assert {row["outcome"] for run in body["runs"] for row in run["rows"]} - {None} <= declared
    assert set(prove["events"]) == set(prove["by_event"]) <= declared
    scenarios = {cell["config"]["scenario"] for event in prove["by_event"].values() for cell in event["cells"]}
    assert scenarios <= set(body["setup"]["scenario_ids"])
    assert body["comparison"]["sentence"] == prove["sentence"] and body["comparison"]["verdict"] == prove["verdict"]


def test_under_keyed_names_proves_document_is_whole_but_for_the_names(labs: Any) -> None:
    """Everything in the document that is no name is as Prove printed it, every number in its own characters."""
    from poisson_contract_tests.wire import same_document

    lab = labs()
    planted.plant(lab, "zq_cancel_flight")
    clear = planted.record(lab, lab.swap["name"]).exact["comparison"]["prove"]
    key = planted.keyed(lab)
    hidden = planted.record(lab, lab.swap["name"]).exact["comparison"]["prove"]
    # The fixture's conversations call a tool named `refund`, which stands in names of its own.
    tools = {tool: hmac_of(tool, key) for tool in ("refund", "zq_cancel_flight")}
    assert not same_document(clear, hidden) and same_document(planted.renamed(clear, tools), hidden)


@pytest.mark.parametrize("tool", ["higher", "scenario", "events", "live", "calls"])
def test_a_tool_named_as_a_word_of_the_format_moves_no_word_of_the_format(labs: Any, tool: str) -> None:
    """A tool may be named `higher` or `events`. Prove's verdicts, the documents' keys and the record's own
    words are not that tool's name, and stay."""
    lab = labs()
    planted.keyed(lab)
    before = planted.record(lab, lab.swap["name"]).json
    for run in planted.RUNS:
        planted.edit_rows(lab, run, lambda index, row: row["meta"].setdefault("trace", {"spans": []})["spans"].append(planted.tool_span(tool)))
    lab.backend.restart()
    after = planted.record(lab, lab.swap["name"]).json
    assert after["comparison"]["prove"] == before["comparison"]["prove"]
    assert after["comparison"]["sentence"] == before["comparison"]["sentence"]
    assert after["setup"]["sweep"] == before["setup"]["sweep"] and after["job"] == before["job"]
    assert {tuple(row["config"]) for run in after["runs"] for row in run["rows"]} == {("scenario",)}
    called = {name for run in after["runs"] for row in run["rows"] for name in row["tools_called"] or []}
    assert hmac_of(tool, lab.fx.markers["names_key"]) in called and tool not in called


def test_the_systems_own_name_and_id_are_never_keyed(labs: Any) -> None:
    """Poisson Cloud finds a record's project by its system's id, and the run's and the record's names are
    made from the system's name: a tool that shares a word with them does not change them."""
    lab = labs()
    for send in (True, False):
        lab.api.put(f"/systems/{lab.s}/send", {"send": send, "tool_names": "clear", "key_env": None, "by": None}).must_be(200)
    before = planted.record(lab, lab.swap["name"]).json
    planted.edit_rows(lab, planted.RUNS[1], lambda index, row: row["meta"]["trace"]["spans"].append(planted.tool_span("agents")))
    lab.backend.restart()
    planted.keyed(lab)
    after = planted.record(lab, lab.swap["name"]).json
    assert (after["system"]["id"], after["system"]["slug"], after["name"], after["job"]["name"]) == (
        before["system"]["id"], before["system"]["slug"], before["name"], before["job"]["name"])
    assert [run["name"] for run in after["runs"]] == [run["name"] for run in before["runs"]]
    assert after["consent"][-1]["system_ids"] == [before["system"]["id"]]


@pytest.mark.parametrize("error, clear, keyed", [
    ("ValueError: no such order", "ValueError", "ValueError"),
    ("issue_refund: the reply was lost", "issue_refund", hmac_of("issue_refund")),
    ("a_tool_no_span_names: lost", "a_tool_no_span_names", hmac_of("a_tool_no_span_names")),
])
def test_an_errors_type_that_may_be_a_tools_name_is_keyed(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, error: str, clear: str,
                                                          keyed: str) -> None:
    row = {**copy.deepcopy(ROW), "error": error}
    assert run_part(monkeypatch, tmp_path, [row])["rows"][0]["error_type"] == clear
    assert run_part(monkeypatch, tmp_path, [row], SETUP + KEYED)["rows"][0]["error_type"] == keyed


# ---------------------------------------------------------------- how a name is written


@pytest.fixture
def home(monkeypatch: pytest.MonkeyPatch) -> str:
    """A person's own home folder, whatever account the tests run under: a hosted machine's shared one
    (`runner`) names no one, and is cleaned only where a path starts."""
    monkeypatch.setenv("HOME", "/Users/samtester")
    return "/Users/samtester"


@pytest.fixture
def cleaned(home: str) -> Any:
    """The record's one cleaner on a machine whose home folder is `/Users/samtester`."""
    from poisson_labs.server import _names

    return _names.Cleaner(Path("/srv-agents/teams/desk")).clean


@pytest.mark.parametrize("name", [
    "main", "fix/refund-again", "feature/home-page", "fix/home/page", "fix/tmp", "samtester/fix-refund", "release/2026.11", "openai/gpt-5.2",
    "ft:gpt-4.1:desk::A1b2", "GET /api/orders/{id}", "https://github.com/desk/agent/pull/7", "refund (retry ~2/3)", "a:b", "HEAD~1/x",
    "Remboursement é", "退款", "\U0001f468\u200d\U0001f4bb", "سفر", "issue_refund", "two  spaces ", "teams/desk", "",
])
def test_a_name_that_needs_no_cleaning_is_as_it_was(cleaned: Any, name: str) -> None:
    assert cleaned(name) == name


@pytest.mark.parametrize("name, written", [
    ("/Users/samtester/code/agent", "[path]"),
    ("run of /Users/samtester/code/agent, again", "run of [path], again"),
    ("fix/Users/samtester/agent", "fix[path]"),
    ("/users/SamTester/agent", "[path]"),
    ("-Users-samtester-code", "[path]-code"),
    ("Users/samtester/agent", "[path]"),
    ("/home/other/agent.py", "[path]"),
    ("model:/models/llama-3", "model:[path]"),
    ("/private/tmp/run-1/out", "[path]"),
    ("/srv-agents/teams/desk/agent", "[path]"),
    ("~/agent/main.py", "[path]"),
    ("file:///Users/samtester/a", "[path]"),
    ("C:\\Users\\samtester\\agent", "[path]"),
    ("\\\\desk\\share\\agent", "[path]"),
    ("/Users/samtester/My Agent/main.py", "[path]"),
    ("a\nb", "a\ufffdb"),
    ("a\x1b[31mb", "a\ufffdb"),
    ("a\u202eb\u2066c\u200fd", "a\ufffdb\ufffdc\ufffdd"),
    ("a\u2028b\x7f", "a\ufffdb\ufffd"),
    ("/Users/sam\u202etester/agent", "[path]"),
    ("/Us\u200bers/samtester/agent", "[path]"),
])
def test_a_path_and_a_control_or_direction_character_are_cleaned(cleaned: Any, name: str, written: str) -> None:
    assert cleaned(name) == written


@pytest.mark.parametrize("text", ["/", "\\", "/Users/a ", "/home/a", "~a", "-Users-", "\x1b]", "C:\\", "a b/"])
def test_a_long_text_is_cleaned_in_time(cleaned: Any, text: str) -> None:
    """Every text of a record goes through the cleaner, and none may hold a record up."""
    began = time.perf_counter()
    cleaned(text * 40_000)
    assert time.perf_counter() - began < 2


def test_a_home_folder_with_a_common_name_cleans_no_ordinary_name(monkeypatch: pytest.MonkeyPatch) -> None:
    from poisson_labs.server import _names

    for home in ("/root", "/home/user", "/home/runner"):
        monkeypatch.setenv("HOME", home)
        clean = _names.Cleaner().clean
        for name in ("fix/root/cause", "root", "home-user", "feature/home/user-profile", "fix/home/runner/x"):
            assert clean(name) == name, (home, name)
        assert clean(f"{home}/agent/main.py") == "[path]"


@pytest.mark.parametrize("form", ["clear", "keyed"])
def test_every_name_field_is_cleaned_the_same_way(home: str, labs: Any, form: str) -> None:
    """A path under the home folder, a path of the system's folder and characters no name should hold are
    planted in every name: none is in the record, and every field writes the same text the same way."""
    lab = labs("pull_request")
    word = f"x{home}/agents \u202e\x1b[31m{lab.folder}/y"
    names = planted.plant(lab, word)
    if form == "keyed":
        planted.keyed(lab)
    for name in (lab.swap["name"], lab.swap["before"], lab.swap["after"]):
        reply = planted.record(lab, name)
        body = reply.json
        for text in planted.texts(body):
            assert home not in text and str(lab.folder) not in text and str(lab.home) not in text, text
            assert not set(text) & {"\u202e", "\x1b"}, ascii(text)
    if form == "clear":
        body = planted.record(lab, lab.swap["name"]).json
        for path, which in planted.PLACES.items():
            if path == "runs[].rows[].error_type":
                continue                        # the type of an error is an identifier, and holds no path
            before = word.split(home)[0] if which == "tool" else names[which].split(home)[0]
            assert any(text.startswith(before + "[path]") for text in planted.at(body, path) if isinstance(text, str)), path


def test_a_pull_requests_branches_are_cleaned_as_the_systems_branch_is(home: str, labs: Any) -> None:
    lab = labs("pull_request")
    check = lab.fx.flags["started_by_pull_request"]["comparison"]
    branch = f"fix{home}/agent\u202e"

    def branches(doc: dict) -> None:
        doc["job"]["started"]["pr"].update(branch=branch, base_branch=branch)
        doc["runs"][0]["commit"]["branch"] = branch

    planted.edit_json(planted.job_file(lab, check), branches)
    lab.backend.restart()
    body = planted.record(lab, check).json
    assert body["pr"]["branch"] == body["pr"]["base_branch"] == body["system"]["branch"] == "fix[path]"


def test_a_fixtures_record_is_written_as_its_sources_are(labs: Any) -> None:
    """No name of the fixture needs cleaning: each is in the record as its source holds it, and Prove's and
    Trace's documents are the ones the tools printed."""
    from poisson_contract_tests.wire import same_document

    lab = labs()
    reply = planted.record(lab, lab.swap["name"])
    body = reply.json
    kept = lab.api.get(f"/comparisons/{lab.swap['name']}").must_be(200)
    assert same_document(reply.exact["comparison"]["prove"], kept.exact["prove"])
    where = lab.api.get(f"/runs/{lab.swap['after']}/where").must_be(200)
    assert same_document(reply.exact["runs"][1]["where"], where.exact["where"])
    assert body["setup"]["scenario_ids"] == lab.fx.scenarios
    for run in body["runs"]:
        served = lab.rows(run["name"])
        assert [(r["config"]["scenario"], r["outcome"], r["tools_called"]) for r in run["rows"]] == [
            (r["scenario"], r["outcome"], r["tools_called"]) for r in served]


@pytest.mark.parametrize("form", ["clear", "keyed"])
def test_a_documents_own_line_breaks_stay_and_a_names_do_not(monkeypatch: pytest.MonkeyPatch, form: str) -> None:
    """Prove's `headline` is two lines. The break between them is Prove's; one inside an event's name is not."""
    from poisson_labs.server import _names
    from poisson_labs.server import _setup as setups

    monkeypatch.setenv("DESK_NAMES_KEY", NAMES_KEY)
    names = _names.Names(setups.Setup(SETUP + (KEYED if form == "keyed" else b"")))
    plain = {"events": ["settled"], "headline": "settled: 0 safer, 1 worse\n(paired,\tBH q<0.05)"}
    assert names.document(plain) == plain
    assert names.document({"events": ["set\ntled"], "headline": "set\ntled: 1 worse\n(paired)"}) == {
        "events": ["set\ufffdtled"], "headline": "set\ufffdtled: 1 worse\n(paired)"}


# ---------------------------------------------------------------- the format says so


def test_the_format_says_how_a_name_is_written(lab: Lab) -> None:
    printed = lab.api.get("/results/format").must_be(200).raw.decode("utf-8")
    page = lab.api.get("/results/format.html").must_be(200).raw.decode("utf-8")
    for text in (printed, page):
        assert "How a name is written" in text
        said = text.split("How a name is written", 1)[1].split("Never in it", 1)[0]
        for word in ("[path]", "U+FFFD", "home folder", "byte for byte", "keyed", "id"):
            assert word in said, word
    row = next(line for line in printed.splitlines() if line.startswith("| `runs[].rows[].config` |"))
    assert "declares" in row and "Break" in row and "condition" in row


def test_the_unit_rows_here_are_told_apart() -> None:
    """The handoff tests' row, which the unit tests above take, holds two tool calls and a handoff."""
    assert json.dumps(ROW).count('"kind": "tool"') == 3 and span("x", None, "tool", "t", 1, {})["kind"] == "tool"
