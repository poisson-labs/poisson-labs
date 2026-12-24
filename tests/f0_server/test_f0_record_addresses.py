"""An address in a result record holds no user name, no password and nothing after `?` or `#`.

It holds for every name, for the tools' documents and for a downstream answer's receipt. Two names
that would be written alike because of it are kept apart within their record.
"""

from __future__ import annotations

import copy
import json
import time
from typing import Any

import pytest

import f0_planted as planted
from f0_support import Lab, holds, q
from test_f0_record_names import cleaned, hmac_of, home  # noqa: F401

USER, PASSWORD, KEY, MARK = "zquser", "zqpass", "zqkey", "zqmark"
SECRETS = (USER, PASSWORD, KEY, MARK)
#: An address with a marked user name, password, key and fragment, and what is left of it.
ADDRESS, LEFT = f"https://{USER}:{PASSWORD}@tools.example/v1/refund?key={KEY}#{MARK}", "https://tools.example/v1/refund"


@pytest.mark.parametrize("name, written", [
    ("https://user:secret@host/x", "https://host/x"),
    ("https://user@host/x", "https://host/x"),
    ("https://:secret@host/x", "https://host/x"),
    ("https://user:@host", "https://host"),
    ("https://host/x?key=secret", "https://host/x"),
    ("https://host/x#secret", "https://host/x"),
    ("https://host?key=secret", "https://host"),
    ("https://host/x?key=a b secret", "https://host/x"),
    ('https://host/x?key="a secret"', "https://host/x"),
    ("https://user:secret@host:8443/x?key=secret#secret", "https://host:8443/x"),
    ("https://user:secret@[::1]:8443/x", "https://[::1]:8443/x"),
    ("HTTPS://user:secret@host/x", "HTTPS://host/x"),
    ("postgresql+asyncpg://user:secret@db.example:5432/desk?sslkey=secret", "postgresql+asyncpg://db.example:5432/desk"),
    ("mongodb://user:secret@a.example:1,b.example:2/desk", "mongodb://a.example:1,b.example:2/desk"),
    ("model:https://user:secret@host/x", "model:https://host/x"),
    ("GET https://user:secret@host/x", "GET https://host/x"),
    ("https://proxy.example/https://user:secret@host/x", "https://proxy.example/https://host/x"),
    ("https://proxy.example/https://user:secret@host/x?key=secret", "https://proxy.example/https://host/x"),
    ("https://a.example/x https://user:secret@b.example/y", "https://a.example/x https://b.example/y"),
    ("https://user:secret@host/x@2", "https://host/x@2"),
    ("https://user:secret@tools.example/x?to=me@there.example", "https://tools.example/x"),
    # A password as it should be written, and as people write it.
    ("https://user:se%2Fcr%3Aet%40x@host/x", "https://host/x"),
    ("https://user:se/cret@host/x", "https://host/x"),
    ("https://user:se:cret@host/x", "https://host/x"),
    ("https://user:se@cret@host/x", "https://host/x"),
    ("https://user:s/e:c@ret@host/x", "https://host/x"),
    ("https://user:/secret@host/x", "https://host/x"),
    ("https://user:12/secret@host.example/x", "https://host.example/x"),
    ("https://me@corp.example:se/cret@host/x", "https://host/x"),
    ("https://user:a://b@host/x", "https://host/x"),
    ("https://user:se cret@host/x", "https://host/x"),
    ("https://user:se\\cret@host/x", "https://host/x"),
    ("https://user:/se cret@host/x@2", "https://host/x@2"),
    ("https://user: se/cret@host/x", "https://host/x"),
    ("https://user:12\\secret@host/x", "https://host/x"),
    ("https://me@corp.example:se/c ret@host/x", "https://host/x"),
    ("https://user:se@c ret@host/x", "https://host/x"),
    ("https://user:12,se/cret@host/x", "https://host/x"),
    # Where the password hides which part is the host, the scheme alone is left.
    ("https://user:se?cret@host/x", "https://"),
    ("https://user:se#cret@host/x", "https://"),
    ("https://user:s@e?cret@host/x", "https://"),
    ("https://me@corp.example:se?cret@host/x", "https://"),
    # An unseen character does not hide one.
    ("https://us\u200ber:secret@host/x", "https://host/x"),
    ("https:/\u202e/user:secret@host/x", "https://host/x"),
])
def test_an_address_is_written_without_what_may_be_secret(cleaned: Any, name: str, written: str) -> None:  # noqa: F811
    assert cleaned(name) == written
    assert cleaned(written) == written


@pytest.mark.parametrize("name", [
    "https://host/x", "https://host/x@2", "https://host", "https://host:8443/x", "http://localhost:3000/npm/pkg@1.2.3",
    "http://registry:4873/@scope/pkg", "http://registry:5000/team/agent@sha256:0a1b", "https://[::1]:8443/x", "https://social.example/@me",
    "me@host.example", "a?b#c", "what now? me@host.example", "https://host/a:b", "ssh://", "://", "user:secret@host", "a://b c@d",
    "git@host.example:desk/agent", "mongodb://a.example:1,b.example:2/desk", "https://host:8443/x mail me@host", "https://host/x mail me@host.example", "é https://host/x",
])
def test_a_text_with_none_of_them_is_as_it_was(cleaned: Any, name: str) -> None:  # noqa: F811
    assert cleaned(name) == name


@pytest.mark.parametrize("text", ["https://", "https://a:", "https://a@", "://", "@", "a", "https://u:p@h ", "https://a:1/", "?", "https://a/@1"])
def test_a_long_text_of_addresses_is_cleaned_in_time(cleaned: Any, text: str) -> None:  # noqa: F811
    began = time.perf_counter()
    cleaned(text * 40_000)
    assert time.perf_counter() - began < 2


# ---------------------------------------------------------------- in a record


def none_held(raw: bytes) -> None:
    for secret in (*SECRETS, "\\u0000"):
        assert not holds(raw, secret), secret


@pytest.mark.parametrize("form", ["clear", "keyed"])
def test_no_address_in_any_part_of_a_record_holds_one(labs: Any, form: str) -> None:
    """The marked address is planted as a tool's name and inside every name a person chose. In a clear
    record what is left of it is read in each place; no form of the record holds a mark."""
    lab: Lab = labs()
    planted.plant(lab, ADDRESS)
    if form == "keyed":
        key = planted.keyed(lab)
    for name in (lab.swap["name"], lab.swap["before"], lab.swap["after"]):
        none_held(planted.record(lab, name).raw)
    body = planted.record(lab, lab.swap["name"]).json
    want = LEFT if form == "clear" else hmac_of(ADDRESS, key)
    for path in planted.PLACES:
        if path != "runs[].rows[].error_type":      # the type of an error is an identifier, and holds no address
            assert any(want in text for text in planted.at(body, path) if isinstance(text, str)), path
    assert holds(body["comparison"]["sentence"], want)


def test_a_pull_requests_address_holds_none(labs: Any) -> None:
    lab: Lab = labs("pull_request")
    check = lab.fx.flags["started_by_pull_request"]["comparison"]
    planted.edit_json(planted.job_file(lab, check), lambda doc: doc["job"]["started"]["pr"].update(url=ADDRESS))
    lab.backend.restart()
    reply = planted.record(lab, check)
    assert reply.json["pr"]["url"] == LEFT
    none_held(reply.raw)


def test_a_downstream_records_receipt_holds_none(lab: Lab) -> None:
    """The receipt goes into the record as the change library gave it, but for the addresses in it."""
    made = lab.api.post(f"/systems/{lab.s}/downstream", lab.fx.downstream("node")["request"]).must_be(200).json
    path = f"/results/{q(made['id'])}/preview"
    before = lab.api.get(path).must_be(200)
    held = lab.backend.lab.answers if hasattr(lab.backend, "lab") else None
    if held is None:
        import gc

        from poisson_labs.server import _lab

        held = next(one for one in gc.get_objects() if isinstance(one, _lab.Lab) and made["id"] in one.answers).answers
    kept = held[made["id"]]["receipt"]
    held[made["id"]]["receipt"] = {**copy.deepcopy(kept), "keys": [f"tool:{ADDRESS}", {ADDRESS: 1}], ADDRESS: "x"}
    reply = lab.api.get(path).must_be(200)
    none_held(reply.raw)
    assert reply.json["receipt"] == {**before.json["receipt"], "keys": [f"tool:{LEFT}", {LEFT: 1}], LEFT: "x"}
    held[made["id"]]["receipt"] = {ONE: 1, TWO: 2, PLAIN: 3, "at": [TWO, ONE]}
    assert lab.api.get(path).must_be(200).json["receipt"] == {f"{PLAIN} (2)": 1, f"{PLAIN} (3)": 2, PLAIN: 3, "at": [f"{PLAIN} (3)", f"{PLAIN} (2)"]}
    held[made["id"]]["receipt"] = kept
    assert lab.api.get(path).must_be(200).raw == before.raw


# ---------------------------------------------------------------- two names that would become one


ONE, TWO, PLAIN = "https://ann:zqpass@tools.example/x", "https://bob:zqpass@tools.example/x", "https://tools.example/x"


def with_tools(lab: Lab, *tools: str) -> None:
    for run in planted.RUNS:
        planted.edit_rows(lab, run, lambda index, row: row["meta"].setdefault("trace", {"spans": []})["spans"].extend(
            {**planted.tool_span(tool), "span_id": f"planted-{place}"} for place, tool in enumerate(tools)))
    lab.backend.restart()


@pytest.mark.parametrize("tools", [(ONE, TWO), (ONE, PLAIN), (PLAIN, ONE, TWO), (ONE, TWO, PLAIN)])
def test_two_tools_that_would_be_written_alike_are_kept_apart(labs: Any, tools: tuple[str, ...]) -> None:
    """Each has one text in the whole record, a name with nothing taken out keeps its own, and the record
    is the same the next time."""
    lab: Lab = labs()
    with_tools(lab, *tools)
    reply = planted.record(lab, lab.swap["name"])
    none_held(reply.raw)
    called = [row["tools_called"][:len(tools)] for run in reply.json["runs"] for row in run["rows"]]
    assert all(one == called[0] for one in called) and len(set(called[0])) == len(tools)
    assert set(called[0]) == {PLAIN, *(f"{PLAIN} ({number})" for number in range(2, len(tools) + 1))}
    if PLAIN in tools:
        assert called[0][tools.index(PLAIN)] == PLAIN
    for run in reply.json["runs"]:
        steps = run["manifest"]["declared"]["steps"]
        assert set(called[0]) <= set(steps) and len(set(steps)) == len(steps)
    assert planted.record(lab, lab.swap["name"]).raw == reply.raw


def test_a_name_that_already_ends_so_is_not_taken(labs: Any) -> None:
    lab: Lab = labs()
    with_tools(lab, f"{PLAIN} (2)", ONE, TWO)
    called = planted.record(lab, lab.swap["after"]).json["runs"][0]["rows"][0]["tools_called"][:3]
    assert called == [f"{PLAIN} (2)", PLAIN, f"{PLAIN} (3)"]


def test_counts_axes_and_events_of_two_such_names_are_not_added_together(labs: Any) -> None:
    """A map's keys: a run's span kinds, a row's axes, and Prove's document, which holds a table by event."""
    lab: Lab = labs()

    def row(index: int, held: dict) -> None:
        spans = held["meta"].setdefault("trace", {"spans": []})["spans"]
        spans.extend({**planted.tool_span("x"), "kind": kind, "span_id": f"planted-{place}"} for place, kind in enumerate((ONE, TWO, TWO)))
        held["config"].update({ONE: 1, TWO: 2})
        held["outcome"] = {"resolved": ONE, "refund_wrong": TWO}.get(held["outcome"], held["outcome"])

    for run in planted.RUNS:
        planted.edit_rows(lab, run, row)
    file = lab.folder / "poisson.toml"
    file.write_text(file.read_text(encoding="utf-8") + "".join(
        f'\n[axes.{json.dumps(axis)}]\ntype = "categorical"\nvalues = [1, 2]\n' for axis in (ONE, TWO)), encoding="utf-8")
    diff = planted.job_file(lab, lab.swap["name"]).parent / "diff.json"
    doc = json.loads(diff.read_text(encoding="utf-8"))
    (event, table), *_ = doc["by_event"].items()
    doc.update(events=[ONE, TWO], by_event={ONE: table, TWO: {**table, "verdict": "planted"}})
    diff.write_text(json.dumps(doc) + "\n", encoding="utf-8")
    lab.backend.restart()
    reply = planted.record(lab, lab.swap["name"])
    none_held(reply.raw)
    body, second = reply.json, f"{PLAIN} (2)"
    for held in body["runs"][0]["rows"]:
        apart = {held["config"][PLAIN], held["config"][second]}
        assert apart == {1, 2}
        first = PLAIN if held["config"][PLAIN] == 1 else second
        other = second if first == PLAIN else PLAIN
        assert (held["span_kinds"][first], held["span_kinds"][other]) == (1, 2)
        assert body["comparison"]["prove"]["by_event"][other]["verdict"] == "planted"
    assert body["comparison"]["prove"]["events"] == [first, other] and set(body["comparison"]["prove"]["by_event"]) == {first, other}


def test_under_keyed_names_two_such_tools_have_two_keyed_names(labs: Any) -> None:
    lab: Lab = labs()
    with_tools(lab, ONE, TWO)
    key = planted.keyed(lab)
    reply = planted.record(lab, lab.swap["name"])
    none_held(reply.raw)
    assert reply.json["runs"][0]["rows"][0]["tools_called"][:2] == [hmac_of(ONE, key), hmac_of(TWO, key)]
    assert not holds(reply.raw, "tools.example")


# ---------------------------------------------------------------- a tool's document


def names_of(monkeypatch: pytest.MonkeyPatch, form: str) -> Any:
    from poisson_labs.server import _names
    from poisson_labs.server import _setup as setups
    from test_f0_record_names import KEYED, NAMES_KEY, SETUP

    monkeypatch.setenv("DESK_NAMES_KEY", NAMES_KEY)
    return _names.Names(setups.Setup(SETUP + (KEYED if form == "keyed" else b"")))


@pytest.mark.parametrize("said, written", [
    (f"GET {ADDRESS} rose\n\tfrom 1 to 2 (why? #3)", f"GET {LEFT} rose\n\tfrom 1 to 2 (why? #3)"),
    (f"({ONE}) and '{ONE}', then {ONE}.", f"({PLAIN}) and '{PLAIN}', then {PLAIN}."),
    # A known name is looked for only in what is left of an address: the run is called `desk`, and a tool `ONE`.
    ("https://zquser:desk@tools.example/x?key=desk-zqkey rose", "https://tools.example/x rose"),
    (f"{ONE}?key=zqkey rose", f"{PLAIN} rose"),
    (f"{ONE}/zqkey@tools.example/y rose", "https://tools.example/y rose"),
])
def test_a_documents_sentence_is_cut_to_the_next_space_and_keeps_the_rest(monkeypatch: pytest.MonkeyPatch, said: str, written: str) -> None:
    names = names_of(monkeypatch, "clear")
    names.own("desk")
    names.tool(ONE)
    assert names.settle(names.document({"sentence": said})) == {"sentence": written}


def test_a_keyed_documents_sentence_names_an_addressed_tool_as_the_rows_do(monkeypatch: pytest.MonkeyPatch) -> None:
    names = names_of(monkeypatch, "keyed")
    names.learn([{"meta": {"trace": {"spans": [planted.tool_span(ONE), planted.tool_span(TWO)]}}}])
    first, second = names.tool(ONE), names.tool(TWO)
    assert first == hmac_of(ONE) != second == hmac_of(TWO)
    assert names.settle(names.document({"by": {ONE: 1, TWO: 2}, "sentence": f"{TWO} rose, {ONE} fell"})) == {
        "by": {first: 1, second: 2}, "sentence": f"{second} rose, {first} fell"}


# ---------------------------------------------------------------- every kind of record


@pytest.mark.parametrize("form", ["clear", "keyed"])
def test_a_smokes_a_baselines_and_a_hunts_record_hold_no_mark(labs: Any, form: str) -> None:
    """A smoke and a baseline run by the lab, and a run whose rows are a Break hunt's, with the marked
    address as a tool, an outcome, a case, a condition and a model, and under keyed names a marked tool."""
    from f0_support import run_to_end
    from test_f0_record_names import hunted

    lab: Lab = labs()
    tool = "zq_cancel_flight"
    made = {kind: run_to_end(lab.api, lab.fx, kind)[1]["name"] for kind in ("smoke", "baseline")}
    planted.edit_rows(lab, planted.RUNS[1], lambda index, row: row["meta"].update(
        hunted(ADDRESS, None, tool, ADDRESS)["meta"]) or row.update(config={"case": ADDRESS, "condition": f"tool:{ADDRESS}#{index}=lost_reply"}))
    for folder in lab.tools.store.iterdir():
        if (folder / "rows.jsonl").is_file():
            planted.edit_rows(lab, folder.name, lambda index, row: row.update(outcome=row["outcome"] and ADDRESS, meta={
                **(row["meta"] or {}), "lab": {"mode": "live", "model": ADDRESS, "pinned_date": ADDRESS},
                "trace": {"spans": [planted.tool_span(ADDRESS), {**planted.tool_span(tool), "span_id": "planted-1"}]}}))
    lab.backend.restart()
    want = LEFT if form == "clear" else hmac_of(ADDRESS, planted.keyed(lab))
    for kind, name in {**made, "a hunt": lab.swap["after"]}.items():
        reply = planted.record(lab, name)
        assert reply.json["kind"] == {"smoke": "run", "baseline": "baseline", "a hunt": "run"}[kind], kind
        (run,) = reply.json["runs"]
        assert run["rows"] and want in (run["pinned_date"] or ""), kind
        none_held(reply.raw)
        assert holds(reply.raw, tool) is (form == "clear"), kind


def test_the_format_says_how_an_address_is_written(lab: Lab) -> None:
    for path in ("/results/format", "/results/format.html"):
        text = lab.api.get(path).must_be(200).raw.decode("utf-8")
        said = text.split("How a name is written", 1)[1].split("Never in it", 1)[0]
        for word in ("address", "password", "path", "(2)", "receipt"):
            assert word in said, word
