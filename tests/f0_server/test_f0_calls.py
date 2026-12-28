"""F0.42 to F0.55 and F0.76: the calls, and the keys contract 1.1 leaves unnamed."""

from __future__ import annotations

import json
import urllib.parse
from pathlib import Path
from typing import Any

import pytest

from f0_support import (LIST_KEYS, PROPOSER_LINE, RECORD_KEYS, Lab, Shared, edit_rows, ids, loads_exact, local_server, q, same_document,
                        shared_support, value_of, wait)

CONTRACT = Path(local_server.HERE)
STEPS = CONTRACT / "trace_layout"

#: The table of calls: a call's `schema`, and the keys it answers after `schema` (and, on a
#: record, after the six record keys). Only `schema`'s place is held. The keys contract 1.2 adds
#: are in the table, each on the line it joins, and the tests hold exactly these. The runs layer
#: gives a plan its fixed lines `says` and answers back `record` and `recording`.
SYSTEM = {"state", "problem", "baseline", "latest", "changed_parts", "setup_behind", "project",
          "branch"}                                                        # contract 1.2
PLAN = {"system", "kind", "arm", "from_node", "scenarios", "where", "does", "calls", "episodes", "estimate_usd",
        "estimate_source", "cap_usd", "covers", "leaves_out", "sweep", "keys", "ready", "not_ready", "approve_with",
        "expires_at", "made_by", "replaced_by", "job", "ran",
        "made_by_name", "setup_behind", "same_conversations",              # contract 1.2
        "says", "record", "recording",                                     # the runs layer's lines
        "measure",                                                         # what the estimate was measured from
        "hosts",                                                           # every host the run calls
        "not_seen"}                                                        # what recorded runs did not show, and when
JOB = {"system", "kind", "status", "started", "started_at", "ended_at", "progress", "result", "stop_reason", "queued_behind", "where",
       "record"}                                                           # contract 1.3: the result record the job made
RUN = {"system", "role", "episodes", "cost_usd", "captured", "started", "commit", "prove",
       "agent_version", "not_versioned", "not_versioned_files",            # contract 1.2: the agent version
       "tree", "setup_sha256", "pinned_date", "repos", "repeats"}          # what the run measured
COMPARISON = {"runs", "arm", "started", "label", "files", "verdict", "sentence", "prove", "tested", "setup_behind", "stopped",
              "ran", "not_read"}
ROW = {"id", "config_hash", "replicate", "seed", "scenario", "outcome", "ended_at", "tools_called", "rule", "error_type", "cost_usd",
       "steps", "ended_at_step"}                                           # contract 1.2
SIDE = {"captured", "setting", "where", "steps"}
DOCUMENTS = {
    "O1": ("poisson.api.health/1", {"ok", "started_at"}),
    "O3": ("poisson.api.whoami/1", {"tenant", "workspace", "signed_in", "by", "scopes", "features"}),
    "O4": ("poisson.api.doctor/1", {"backend", "contract", "tools", "wording"}),
    "O5": ("poisson.api.keys/1", {"keys"}),
    "O9": ("poisson.api.setup/1", {"text", "sha256", "parsed", "problems", "accepted_at", "accepted_sha256", "checked_at",
                                   "behind"}),                             # `accepted_sha256`: the file the home accepted
    "O10": ("poisson.api.setup_check/1", {"problems"}),
    "O16": ("poisson.api.send/1", {"send", "tool_names", "key_env"}),
    "O17": ("poisson.api.send/1", {"send", "tool_names", "key_env"}),
    "O18": ("poisson.api.map/1", {"map", "declared", "nodes", "checkout", "ran"}),
    "O31": ("poisson.api.baseline/1", {"run", "comparisons", "prove", "ran"}),                  # `ran`: contract 1.2
    "O34": ("poisson.api.diff_text/1", {"files"}),
    "O35": ("poisson.api.check/1", {"check", "fail_on"}),
    "O36": ("poisson.api.where/1", SIDE | {"ran"}),
    "O37": ("poisson.api.where/1", {"before", "after", "compare", "compare_not_read", "ran"}),  # `compare_not_read`: 1.2.14
    "O40": ("poisson.api.content/1", {"captured", "items", "setting"}),                         # contract 1.2
    "O41": ("poisson.api.wording/1", {"sentence", "worded_by", "checked", "lines", "offer", "kept"}),
    "O45": ("poisson.api.session_code/1", {"code", "url", "expires_at"}),
}
RECORDS = {"O7": SYSTEM, "O8": SYSTEM, "O20": PLAN, "O22": PLAN, "O23": PLAN, "O24": JOB, "O26": JOB, "O30": RUN, "O33": COMPARISON}
LISTS = {"O6": ("system", SYSTEM), "O21": ("plan", PLAN), "O25": ("job", JOB), "O29": ("run", RUN),
         "O27": ("log_line", None), "O38": ("row", None), "O13": ("setup_change", None)}


def test_f0_42_holds_the_shared_tests_of_the_rules_every_call_follows(shared: Shared) -> None:
    """F0.42: the shared OT3 to OT7, OT9 to OT12, OT14, OT67 to OT76, OT87, OT89, OT91, OT92."""
    shared.holds(*ids("OT", 3, 7), *ids("OT", 9, 12), "OT14", *ids("OT", 67, 76), "OT87", "OT89", "OT91", "OT92")


@pytest.fixture
def made(labs: Any) -> Any:
    """The scripted session in the `setup_pending` scene. The shared `Session`
    (poisson-contract-tests 1.2.3) plans its `slow` comparison after a baseline of its scenario
    has run."""
    lab = labs("setup_pending")
    return (lab, lab.session()) if lab is not None else None


def body_of(session: Any, id: str) -> list[Any]:
    out = [r.json for r in session.replies(id) if r.status < 300]
    assert out, f"{id} answered nothing to look at"
    return out


@pytest.mark.parametrize("call", sorted(DOCUMENTS, key=lambda c: int(c[1:])))
def test_f0_43_a_document_has_exactly_the_keys_of_the_table(made: Any, call: str) -> None:
    """F0.43: each call of the table that answers a document of its own answers `schema`
    first, with the id the table gives, and exactly the keys named there."""
    _, session = made
    schema, keys = DOCUMENTS[call]
    for reply in [r for r in session.replies(call) if r.status < 300]:
        body = reply.json
        if call == "O36" and body.get("captured") is False:
            assert set(body) - {"schema"} == keys
            continue
        assert reply.first_key == "schema" and body["schema"] == schema, (call, body.get("schema"))
        assert set(body) - {"schema"} == keys, (call, sorted(set(body) - {"schema"} ^ keys))


@pytest.mark.parametrize("call", sorted(RECORDS, key=lambda c: int(c[1:])))
def test_f0_43_a_record_has_the_record_keys_then_exactly_the_tables(made: Any, call: str) -> None:
    """F0.43: a system, a plan, a job, a run and a comparison answer `schema`, the six record
    keys, and exactly the keys the table names for it."""
    _, session = made
    for body in body_of(session, call):
        assert list(body)[0] == "schema" and body["schema"].startswith("poisson.api.")
        assert set(body) - {"schema"} - set(RECORD_KEYS) == RECORDS[call], (call, sorted((set(body) - {"schema"} - set(RECORD_KEYS)) ^ RECORDS[call]))
        assert set(RECORD_KEYS) <= set(body)


@pytest.mark.parametrize("call", sorted(LISTS, key=lambda c: int(c[1:])))
def test_f0_43_a_list_has_the_list_keys_and_its_kind(made: Any, call: str) -> None:
    """F0.43: each list is `poisson.api.list/1` with exactly the list's keys (O13's also
    `applied`), the `kind` the table gives, and each item the table's keys. A job whose file
    holds no `record`, ended by a server older than contract 1.3, may be listed without it."""
    lab, session = made
    kind, keys = LISTS[call]
    for body in body_of(session, call):
        assert body["schema"] == "poisson.api.list/1" and body["kind"] == kind, (call, body.get("kind"))
        assert set(body) == LIST_KEYS | ({"applied"} if call == "O13" else set()) | ({"ran"} if call == "O38" else set())  # `ran`: contract 1.2
        for item in body["items"]:
            if keys is not None:
                got = set(item) - set(RECORD_KEYS) - {"schema"}
                if call == "O25" and "record" not in json.loads((lab.home / "jobs" / item["name"] / "job.json").read_text(encoding="utf-8"))["job"]:
                    got |= {"record"}
                assert got == keys, (call, sorted(item))


def test_f0_43_the_keys_inside_the_documents(made: Any) -> None:
    """F0.43: the objects inside a document: O4's tools, O5's keys, O10's problems,
    O13's changes, O18's nodes, O19, O27's lines, O29's `captured`, O34's files, O37's sides,
    O38's rows, O39, O40's items, O44's sides."""
    lab, session = made
    one = lambda call: body_of(session, call)[0]
    doctor = one("O4")
    assert set(doctor["backend"]) == {"name", "version"}
    assert [t["name"] for t in doctor["tools"]] == ["prove", "trace", "graph", "git"]
    assert all(set(t) == {"name", "version", "ok", "problem"} for t in doctor["tools"])
    keys = one("O5")["keys"]
    assert keys and all(set(k) == {"name", "needed_for", "found", "where"} for k in keys)
    assert all(k["where"] in ("shell", "env_file", "keychain", None) for k in keys)
    broken = lab.api.post("/setup/check", {"system": lab.fx.system, "text": lab.fx.setup_text + "\n[not a table\n"}).must_be(200).json
    assert broken["problems"] and all(set(p) == {"line", "key", "sentence"} for p in broken["problems"])
    changes = one("O13")
    assert isinstance(changes["applied"], list)
    for item in changes["items"]:
        assert set(item) - set(RECORD_KEYS) - {"schema"} == {"hunk", "evidence", "alters"} and item["alters"] in ("graph", "meaning")
        assert item["id"].startswith("chg_")
    for call in ("O14", "O15"):
        for body in body_of(session, call):
            assert set(body) - set(RECORD_KEYS) - {"schema"} == {"hunk", "evidence", "alters", "status"}
            assert body["status"] == ("accepted" if call == "O14" else "skipped")
    map_ = one("O18")
    node_ids = {n["id"] for n in lab.fx.plain(lab.fx.manifest["upstream"]["map"])["nodes"]}
    assert set(map_["nodes"]) == node_ids
    assert all(set(v) == {"changed_since_baseline", "ended_here", "changes", "commits"} for v in map_["nodes"].values())
    downstream = one("O19")
    assert downstream["schema"] == "poisson.api.downstream/1" and downstream["name"] is None
    assert set(downstream) - {"schema"} == set(RECORD_KEYS) | {"ran", "downstream"}
    lines = one("O27")["items"]
    assert lines and all(set(l) == {"n", "at", "line"} for l in lines)
    assert [l["n"] for l in lines] == sorted(l["n"] for l in lines)
    assert all(set(r["captured"]) == {"steps", "text"} for r in one("O29")["items"])
    assert all(set(f) == {"path", "text"} for f in one("O34")["files"])
    both = one("O37")
    assert set(both["before"]) == SIDE and set(both["after"]) == SIDE
    rows = one("O38")["items"]
    assert rows and all(set(r) == ROW for r in rows)
    row = one("O39")
    assert row["schema"] == "poisson.api.row/1" and set(row) - {"schema"} == ROW | {"spans", "pair"}
    assert all(set(s) == {"name", "kind"} for s in row["steps"])
    assert row["pair"] is None or set(row["pair"]) == {"row", "run", "first_difference"}
    items = one("O40")["items"]
    assert items and all(set(i) == {"step", "span_id", "role", "content"} for i in items)
    assert all(set(i["content"]) == {"untrusted", "text", "truncated"} for i in items)
    pairs = one("O44")
    assert pairs["kind"] and all(set(i) == {"scenario", "seed", "before", "after"} for i in pairs["items"])
    for item in pairs["items"]:
        for side in ("before", "after"):
            assert item[side] is None or set(item[side]) == {"row", "outcome", "ended_at", "config_hash", "replicate"}
    whoami = one("O3")
    assert (whoami["tenant"], whoami["workspace"], whoami["signed_in"]) == ("local", None, False)


def test_f0_43_o8_on_a_registered_folder_answers_the_same_system_200(lab: Lab) -> None:
    """F0.43: O8 answers 201 with the system; for a folder already registered it answers
    the same system with 200, and no second pointer."""
    folder = str(lab.root / "second")
    first = lab.api.post("/systems", {"dir": folder}).must_be(201).json
    again = lab.api.post("/systems", {"dir": folder}).must_be(200).json
    assert again == first
    assert len(list((lab.home / "systems").iterdir())) == 2


def test_f0_44_holds_the_shared_tests_of_the_local_server(shared: Shared) -> None:
    shared.holds("LT1", "LT2", "LT3", "LT5", "LT15")


def test_f0_45_holds_the_shared_tests_of_where_rows_and_content(shared: Shared) -> None:
    shared.holds(*ids("OT", 47, 50), "OT80", "OT81", "OT82")


# ---------------------------------------------------------------- F0.46 to F0.48: timings_of


@pytest.fixture
def steps_lab(lab: Lab) -> Lab:
    """A lab whose Trace prints its documents with `steps` and `timings`."""
    if lab is not None:
        lab.tools.trace_layout("steps")
    return lab


def timings_url(lab: Lab, path: str, *values: str) -> str:
    return lab.backend.address + path + ("?" + "&".join("timings_of=" + urllib.parse.quote(v, safe="") for v in values) if values else "")


def ask(lab: Lab, url: str) -> Any:
    from f0_support import Reply, send

    reply: Reply = send("GET", url, {"Authorization": f"Bearer {lab.backend.token}", "X-Poisson-Client": "cli",
                                     "X-Poisson-Contract": "1.1", "X-Poisson-Install": lab.api.install}, None)
    return reply


def trace_runs(lab: Lab) -> list[list[str]]:
    return lab.ran("poisson-trace")


def conversation(lab: Lab, run: str, scenario: str = "refund-simple", replicate: int = 0) -> tuple[str, dict]:
    row = lab.row(run, scenario, replicate)
    return f"{row['config_hash']}:{replicate}", row


def test_f0_46_timings_of_is_passed_to_trace_and_its_document_comes_back_as_printed(steps_lab: Lab) -> None:
    """F0.46: O36 with `timings_of=<hash>:<n>` runs Trace with `--timings-of` for that value
    and returns its document as printed, `timings` included."""
    lab = steps_lab
    run = lab.captured
    name, row = conversation(lab, run)
    before = len(trace_runs(lab))
    reply = ask(lab, timings_url(lab, f"/runs/{q(run)}/where", name))
    reply.must_be(200)
    ran = trace_runs(lab)[before:]
    assert len(ran) == 1 and "where" in ran[0], ran
    assert value_of(ran[0], "--timings-of") == [name]
    printed = loads_exact((STEPS / "where" / "prove-run-arm-12.json").read_bytes())
    item = loads_exact((STEPS / "timings" / "prove-run-arm-12.json").read_bytes())["items"][name]
    where = reply.exact["where"]
    assert list(where) == [k for k in printed if k != "cannot_say"][:-1] + ["timings", "cannot_say", "next"], list(where)
    assert same_document({k: v for k, v in where.items() if k != "timings"}, printed)
    assert same_document(where["timings"]["items"], [item])
    assert [dict(a) for a in where["timings"]["asked"]] == [{"config_hash": row["config_hash"], "replicate_index": "0"}]
    spans = {s["id"] for s in lab.one_row(run, row["id"])["spans"]}
    listed = {s["span_id"] for s in reply.json["where"]["timings"]["items"][0]["steps"]} | {p["span_id"] for p in reply.json["where"]["timings"]["items"][0]["parents"]}
    assert listed == spans, "Trace's span ids and O39's are not the same strings"


def test_f0_46_without_the_field_trace_is_run_without_it(steps_lab: Lab) -> None:
    """F0.46: without the field, Trace is run without `--timings-of` and without `--timings`,
    and the document has no `timings`; it has Trace's own `steps`."""
    lab = steps_lab
    reply = lab.api.get(f"/runs/{q(lab.captured)}/where").must_be(200)
    ran = trace_runs(lab)
    assert ran and all(not value_of(c, "--timings-of") and "--timings" not in c for c in ran)
    printed = loads_exact((STEPS / "where" / "prove-run-arm-12.json").read_bytes())
    assert same_document(reply.exact["where"], printed) and "timings" not in reply.json["where"]
    assert reply.json["where"]["steps"][0]["reached"] == 12


def test_f0_46_the_field_repeats(steps_lab: Lab) -> None:
    """F0.46: the field is repeatable; each value reaches Trace."""
    lab = steps_lab
    one, _ = conversation(lab, lab.captured, "refund-simple", 0)
    two, _ = conversation(lab, lab.captured, "order-status", 1)
    reply = ask(lab, timings_url(lab, f"/runs/{q(lab.captured)}/where", one, two)).must_be(200)
    assert sorted(value_of(trace_runs(lab)[-1], "--timings-of")) == sorted([one, two])
    assert reply.json["where"]["timings"]["listed"] == 2


def test_f0_46_the_field_is_not_a_call(steps_lab: Lab) -> None:
    """F0.46: `GET /contract` lists no call for the field. It says contract
    1.3."""
    doc = steps_lab.api.get("/contract", token=None).must_be(200).json
    assert doc["contract"] == "1.3" and "timings_of" not in json.dumps(doc)


def test_f0_47_one_value_serves_both_sides_of_a_comparison(steps_lab: Lab) -> None:
    """F0.47: O37 with one `timings_of` value returns that conversation on both sides."""
    lab = steps_lab
    name, row = conversation(lab, lab.swap["after"])
    reply = ask(lab, timings_url(lab, f"/comparisons/{q(lab.swap['name'])}/where", name)).must_be(200)
    body = reply.json
    ran = [c for c in trace_runs(lab) if value_of(c, "--timings-of")]
    assert ran and all(value_of(c, "--timings-of") == [name] for c in ran)

    def listed(tree: Any) -> list[dict]:
        from f0_support import walk

        return [i for _, v in walk(tree) if isinstance(v, dict) and isinstance(v.get("items"), list) and "asked" in v for i in v["items"]]

    compare_timings = (body.get("compare") or {}).get("timings") or {}
    for side, letter in (("before", "a"), ("after", "b")):
        found = listed(body[side]) + listed(compare_timings.get(letter))
        assert any((i["config_hash"], i["replicate_index"]) == (row["config_hash"], 0) for i in found), f"{side} does not hold the conversation"


@pytest.mark.parametrize("values", [("abc",), ("abc:",), (":0",), ("abc:-1",), ("abc:1.5",), ("abc:x",), ("",),
                                    tuple(f"14b9f816b0d902c4:{n}" for n in range(21))],
                         ids=["abc", "abc:", ":0", "abc:-1", "abc:1.5", "abc:x", "empty", "21 values"])
@pytest.mark.parametrize("call", ["O36", "O37"])
def test_f0_48_a_bad_timings_of_is_refused_and_runs_nothing(steps_lab: Lab, call: str, values: tuple[str, ...]) -> None:
    """F0.48: `timings_of=abc`, `abc:`, `:0`, `abc:-1` and 21 values each answer
    `bad_request` (a badly formed value with reason `timings_of`) and run no tool."""
    lab = steps_lab
    path = f"/runs/{q(lab.captured)}/where" if call == "O36" else f"/comparisons/{q(lab.swap['name'])}/where"
    before = len(lab.tools.records())
    reply = ask(lab, timings_url(lab, path, *values))
    reply.must_be_error(400, "bad_request", "timings_of" if len(values) == 1 else None)
    assert len(lab.tools.records()) == before, lab.tools.records()[before:]


def test_f0_48_twenty_values_are_taken(steps_lab: Lab) -> None:
    """F0.48: at most 20 values a call: 20 well-formed ones are passed to Trace."""
    lab = steps_lab
    rows = lab.rows(lab.captured)
    names = [f"{r['config_hash']}:{r['replicate']}" for r in rows][:12] + [f"{rows[0]['config_hash']}:{rows[0]['replicate']}"] * 8
    ask(lab, timings_url(lab, f"/runs/{q(lab.captured)}/where", *names)).must_be(200)
    assert len(value_of(trace_runs(lab)[-1], "--timings-of")) in (12, 20)


# ---------------------------------------------------------------- F0.49, F0.50


def first_difference(mine: list[str], theirs: list[str]) -> int | None:
    """The first index where two lists of step names differ; `None` when they are equal."""
    for i in range(max(len(mine), len(theirs))):
        if i >= len(mine) or i >= len(theirs) or mine[i] != theirs[i]:
            return i
    return None


def test_f0_49_pairs_are_by_config_hash_and_replicate(lab: Lab) -> None:
    """F0.49: O44's sides each carry `config_hash` and `replicate`, equal to that row's in O38;
    O39's `pair` is the other side's row with the same two, and `first_difference` is the first
    index where the two rows' step names differ, `null` when none does. A step on one side
    and none on the other is a difference at that index: when one list is the start of the
    other, it is the length of the shorter. Every pair of the fixture
    is of that kind."""
    before, after = lab.swap["before"], lab.swap["after"]
    rows = {run: {r["id"]: r for r in lab.rows(run)} for run in (before, after)}
    by_key = {run: {(r["config_hash"], r["replicate"]): r for r in rows[run].values()} for run in (before, after)}
    for item in lab.api.items(f"/comparisons/{q(lab.swap['name'])}/rows"):
        for side, run in (("before", before), ("after", after)):
            if item[side] is not None:
                row = rows[run][item[side]["row"]]
                assert (item[side]["config_hash"], item[side]["replicate"]) == (row["config_hash"], row["replicate"])
    seen = set()
    for row in rows[after].values():
        one = lab.one_row(after, row["id"])
        other = by_key[before].get((row["config_hash"], row["replicate"]))
        assert other is not None
        assert one["pair"]["row"] == other["id"] and one["pair"]["run"] == before
        mine = [s["name"] for s in one["steps"]]
        theirs = [s["name"] for s in lab.one_row(before, other["id"])["steps"]]
        assert one["pair"]["first_difference"] == first_difference(mine, theirs), (row["scenario"], row["seed"])
        back = lab.one_row(before, other["id"])["pair"]
        assert (back["row"], back["run"], back["first_difference"]) == (row["id"], after, first_difference(mine, theirs))
        seen.add("same" if mine == theirs else ("one is longer" if mine[:len(theirs)] == theirs or theirs[:len(mine)] == mine else "differs"))
    assert seen == {"one is longer"}, seen


def test_f0_49_equal_steps_have_no_difference_and_a_renamed_step_is_one(labs: Any) -> None:
    """F0.49: with one pair's steps made equal, its `first_difference` is `null`; with one
    step of another pair renamed, it is that step's index, though later steps differ too."""
    def change(rows: list[dict]) -> None:
        same, renamed = rows[0], rows[1]          # refund-simple 101 and 102
        same["spans"] = [s for s in same["spans"] if s["name"] not in ("policy_check", "refund")]
        same["steps"] = [s for s in same["steps"] if s["name"] not in ("policy_check", "refund")]
        same["tools_called"], same["ended_at"] = ["lookup_order"], "lookup_order"
        for part in (renamed["spans"], renamed["steps"]):
            for step in part:
                if step["name"] == "find_order":
                    step["name"] = "search_orders"
        renamed["tools_called"] = ["search_orders" if t == "lookup_order" else t for t in renamed["tools_called"]]

    lab = labs(mutate=edit_rows("cs-agents-arm-12", change))
    before, after = lab.swap["before"], lab.swap["after"]
    found = {}
    for row in lab.rows(after):
        if row["scenario"] == "refund-simple" and row["seed"] in (101, 102):
            one = lab.one_row(after, row["id"])
            theirs = [s["name"] for s in lab.one_row(before, one["pair"]["row"])["steps"]]
            found[row["seed"]] = ([s["name"] for s in one["steps"]], theirs, one["pair"]["first_difference"])
    assert found[101][0] == found[101][1] == ["greet", "find_order"] and found[101][2] is None, found[101]
    assert found[102][0][:2] == ["greet", "search_orders"] and found[102][1][:2] == ["greet", "find_order"], found[102]
    assert found[102][2] == 1, found[102]


def test_f0_49_a_row_of_a_run_in_no_comparison_has_no_pair(lab: Lab) -> None:
    """F0.49: a row of a run that is no side of a listed comparison has `pair: null`."""
    _, job = shared_support.run_to_end(lab.api, lab.fx, "baseline")
    run = job["name"]
    rows = lab.rows(run)
    assert rows and lab.one_row(run, rows[0]["id"])["pair"] is None


def test_f0_50_content_items_name_their_step_span_and_role(lab: Lab) -> None:
    """F0.50: O40's items each carry `step`, `span_id` and `role` (`prompt`, `output` or
    `error`) beside the wrapped string, `content`; an
    error's text has `role` `error` and the id of the span that failed."""
    run = lab.captured
    roles = set()
    for row in lab.rows(run):
        one = lab.one_row(run, row["id"])
        spans = {s["id"]: s for s in one["spans"]}
        items = lab.api.get(f"/runs/{q(run)}/rows/{q(row['id'])}/content", headers={"X-Poisson-Content": "yes"}).must_be(200).json["items"]
        assert items
        for item in items:
            assert item["role"] in ("prompt", "output", "error")
            assert item["span_id"] in spans
            assert item["step"] is None or (isinstance(item["step"], int) and 0 <= item["step"] < len(one["steps"]))
            assert item["content"]["untrusted"] is True
            roles.add(item["role"])
            if item["role"] == "prompt":
                assert lab.fx.markers["prompt"] in item["content"]["text"]
        errors = [i for i in items if i["role"] == "error"]
        failed = [s["id"] for s in one["spans"] if s["status"] == "error"]
        assert [i["span_id"] for i in errors] == failed, (row["scenario"], row["seed"])
        for item in errors:
            text = item["content"]["text"]
            assert lab.fx.markers["output"] in text and text.startswith(row["error_type"] + ":")
    assert roles == {"prompt", "output", "error"}


# ---------------------------------------------------------------- F0.51 to F0.54: the engines


def test_f0_51_holds_ot54_and_ot55(shared: Shared) -> None:
    shared.holds("OT54", "OT55")


def test_f0_51_with_no_drift_check_nothing_is_pending_and_behind_is_not_known(labs: Any) -> None:
    """F0.51: with the drift check absent, in the scene where the repo has changed since the
    setup was accepted, O13 answers an empty list and `applied: []`; `behind` on O9, and
    `setup_behind` on O6, O7 and O33, are `null`, not 0."""
    lab = labs("setup_pending", drift=None)
    page = lab.api.get(f"/systems/{lab.s}/setup/changes").must_be(200).json
    assert page["items"] == [] and page["applied"] == []
    setup = lab.api.get(f"/systems/{lab.s}/setup").must_be(200).json
    assert "behind" in setup and setup["behind"] is None
    assert lab.api.get(f"/systems/{lab.s}").must_be(200).json["setup_behind"] is None
    assert all(s["setup_behind"] is None for s in lab.api.items("/systems"))
    _, job = shared_support.run_to_end(lab.api, lab.fx)
    assert lab.api.get(f"/comparisons/{q(job['result']['name'])}").must_be(200).json["setup_behind"] is None
    assert setup["text"] == lab.fx.setup_text, "a citation was moved with no drift check to say so"


def test_f0_51_with_a_drift_check_and_nothing_pending_behind_is_zero(labs: Any) -> None:
    """F0.51: `null` means not known. With a drift check that finds nothing, `behind` is 0."""
    from engines import Drift

    lab = labs("base", drift=Drift())
    assert lab.api.get(f"/systems/{lab.s}/setup").must_be(200).json["behind"] == 0
    assert lab.api.get(f"/systems/{lab.s}").must_be(200).json["setup_behind"] == 0


def test_f0_52_holds_ot56_ot57_and_ot58_through_the_stand_in(shared: Shared) -> None:
    """F0.52: with the stand-in drift check giving two graph changes and one citation-only
    change, the shared OT56, OT57 and OT58."""
    shared.holds("OT56", "OT57", "OT58")


def test_f0_52_a_changes_id_is_the_same_on_every_ask_and_after_a_restart(labs: Any) -> None:
    """F0.52: a change's id is derived from the install, `chg` and the engine's own key, so it
    is the same on every ask and after `restart()`; `behind` counts the pending changes."""
    lab = labs("setup_pending")
    path = f"/systems/{lab.s}/setup/changes"
    first = lab.api.items(path)
    assert lab.api.items(path) == first
    keys = [c["key"] for c in lab.backend.drift.changes if not c["citation_only"]]
    assert sorted(c["id"] for c in first) == sorted(local_server.derived_id(lab.fx.install, "chg", k) for k in keys)
    assert len({c["name"] for c in first}) == 2
    assert lab.api.get(f"/systems/{lab.s}/setup").must_be(200).json["behind"] == 2
    assert lab.api.get(f"/systems/{lab.s}").must_be(200).json["setup_behind"] == 2
    lab.backend.restart()
    assert lab.api.items(path) == first
    assert lab.backend.drift.calls and all(folder == str(lab.folder) for folder, _ in lab.backend.drift.calls)


def test_f0_52_the_engine_is_given_the_folder_and_the_accepted_digest(labs: Any) -> None:
    """F0.52: the drift check is asked `pending(folder, accepted_sha256)` with the
    registration's digest."""
    lab = labs("setup_pending")
    lab.api.get(f"/systems/{lab.s}/setup/changes").must_be(200)
    folder, digest = lab.backend.drift.calls[0]
    assert Path(folder) == lab.folder and digest == lab.fx.registration["setup_sha256"]


@pytest.mark.parametrize("call", ["O11", "O42"])
def test_f0_53_an_absent_engine_is_a_job_that_fails_with_the_fixed_line(lab: Lab, call: str) -> None:
    """F0.53: while its engine is absent, O11 and O42 each answer 202 with a job that ends
    `failed`, its log one fixed line."""
    if call == "O11":
        reply = lab.api.post(f"/systems/{lab.s}/setup/proposals")
    else:
        reply = lab.api.post("/imports", {"path": str(lab.root / "result.zip")})
    job = reply.must_be(202).json
    assert job["kind"] == ("propose" if call == "O11" else "import")
    ended = wait(lab.api, job["name"])
    assert ended["status"] == "failed" and ended["result"] is None
    lines = [l["line"] for l in lab.api.items(f"/jobs/{q(job['name'])}/log")]
    assert len(lines) == 1 and lines[0].endswith("is not in this version.")
    if call == "O11":
        assert lines == [PROPOSER_LINE]


@pytest.mark.parametrize("call", ["O11", "O42"])
def test_f0_53_with_a_stand_in_engine_the_job_ends_done(labs: Any, call: str) -> None:
    """F0.53: with a stand-in engine, each job ends `done`, and the engine was asked."""
    from engines import Proposer, ResultReader

    proposer, reader = Proposer(), ResultReader()
    lab = labs(engines={"propose": proposer.propose, "read_result": reader.read_result})
    if call == "O11":
        reply = lab.api.post(f"/systems/{lab.s}/setup/proposals")
    else:
        reply = lab.api.post("/imports", {"path": str(lab.root / "result.zip")})
    ended = wait(lab.api, reply.must_be(202).json["name"])
    assert ended["status"] == "done", ended
    if call == "O11":
        assert proposer.calls == [str(lab.folder)]
    else:
        assert reader.calls == [str(lab.root / "result.zip")]


def test_f0_54_doctor_names_tools_and_no_path(labs: Any) -> None:
    """F0.54: O4 names each tool's version and health, the wording model or `null`, and no
    path on the machine."""
    lab = labs()
    body = lab.api.get("/doctor").must_be(200).json
    assert [t["name"] for t in body["tools"]] == ["prove", "trace", "graph", "git"]
    for tool in body["tools"]:
        assert isinstance(tool["ok"], bool) and (tool["version"] is None or isinstance(tool["version"], str))
        assert (tool["problem"] is None) == tool["ok"]
    assert {t["name"]: t["ok"] for t in body["tools"]}["git"] is True
    # The server speaks contract 1.3.
    assert body["wording"] is None and body["contract"] == "1.3" and "home" not in body
    text = json.dumps(body)
    for path in (str(lab.root), str(lab.home), str(lab.tools.folder), str(Path.home()), str(local_server.HERE)):
        assert path not in text
    from f0_support import walk

    assert not [v for _, v in walk(body) if isinstance(v, str) and (v.startswith(("/", "~")) or ":\\" in v)]
    worded = labs("wording_faithful").api.get("/doctor").must_be(200).json["wording"]
    assert worded == {"model": "standin-wording-model", "where": "on this machine"}


# ---------------------------------------------------------------- F0.55, F0.76: wording


#: Planted sentences: what a wording model might say of the model-swap
#: comparison. Whether each may be shown is F5's guard's to say, and the test asks it.
PLANTED = [
    ("resolved was higher in 1 of 4 scenarios.",),
    ("The verdict is higher.",),
    ("resolved was higher in 1 of 4 scenarios.", "The verdict is higher."),
    ("resolved was higher in 2 of 4 scenarios.",),
    ("resolved was higher in 1 of 5 scenarios.",),
    ("That is a 97.5% improvement and clearly safer.",),
    ("The change is worse.",),
    ("resolved was higher in about 1 of 4 scenarios.",),
    ("Every scenario was higher.",),
    ("resolved was higher in 1 of 4 scenarios.", "That is a 97.5% improvement and clearly safer."),
    ("That is a 97.5% improvement and clearly safer.", "resolved was higher in 1 of 4 scenarios."),
    ("One.", "Two.", "Three."),
    ("resolved was higher in 1 of 4 scenarios, which proves the change is better.",),
    ("resolved was higher in 1 of 4 scenarios\nand nothing else moved.",),
    ("The run could not have seen a change smaller than 1 point.",),
    ("x" * 300,),
]


def wording(lab: Lab, record: str | None = None) -> dict:
    return lab.api.post("/wording", {"record": record or lab.swap["name"], "part": "verdict"}).must_be(200).json


def test_f0_55_holds_ot70_and_ot71(shared: Shared) -> None:
    shared.holds("OT70", "OT71")


def test_f0_55_with_no_model_the_sentence_is_null_and_checked_is_null(lab: Lab) -> None:
    """F0.55: with no model O41 answers 200 with `sentence: null`, `checked: null` and no
    `worded_by`."""
    body = wording(lab)
    assert body["sentence"] is None and body["checked"] is None and body["worded_by"] is None


def test_f0_55_the_unfaithful_model_is_dropped_whole(labs: Any) -> None:
    """F0.55: with the unfaithful stand-in, `sentence` is `null` and `checked` is `false`."""
    lab = labs("wording_unfaithful")
    body = wording(lab)
    assert body["sentence"] is None and body["checked"] is False
    assert "97.5" not in json.dumps(body)


@pytest.mark.parametrize("sentences", PLANTED, ids=[f"planted {i + 1}" for i in range(len(PLANTED))])
def test_f0_55_the_decision_is_f5s_guard(labs: Any, sentences: tuple[str, ...]) -> None:
    """F0.55: O41 gives a sentence exactly when F5's `guard` passes what the model said, with
    the allowed set F5 builds for that comparison; then it is all of it, and never part."""
    from poisson_labs import words

    lab = labs(wording=list(sentences))
    comparison = lab.api.get(f"/comparisons/{q(lab.swap['name'])}").must_be(200).json
    guarded = words.guard(tuple(sentences), words.verdict(comparison))
    body = wording(lab)
    assert len(lab.backend.wording.requests) == 1, "the model was asked more than once (a dropped sentence is never repaired)"
    if guarded.shown is None:
        assert body["sentence"] is None and body["checked"] is False
    else:
        assert body["sentence"] == " ".join(guarded.shown) and body["checked"] is True
        assert body["worded_by"] == {"model": "standin-wording-model", "where": "on this machine"}
    assert body["sentence"] in (None, " ".join(sentences)), "part of what the model said was shown"


def test_f0_55_the_faithful_model(labs: Any) -> None:
    """F0.55: with the faithful stand-in, which copies the tool's own sentence, the answer is
    what the guard says of that sentence: the sentence with `checked: true`, or `null`."""
    from poisson_labs import words

    lab = labs("wording_faithful")
    comparison = lab.api.get(f"/comparisons/{q(lab.swap['name'])}").must_be(200).json
    body = wording(lab)
    said = tuple(lab.backend.wording.word(lab.backend.wording.requests[0]).sentences)
    guarded = words.guard(said, words.verdict(comparison))
    assert body["sentence"] == (None if guarded.shown is None else " ".join(guarded.shown))
    assert body["checked"] is (guarded.shown is not None)


def with_limit(value: float) -> Any:
    def mutate(folder: Path) -> None:
        file = folder / "prove" / "comparisons" / "cs-agents-compare-12" / "diff.json"
        doc = json.loads(file.read_text(encoding="utf-8"))
        for event in doc["by_event"].values():
            event["max_mde_unchanged"] = value
        file.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")

    return mutate


def test_f0_76_lines_are_f5s_fixed_lines_with_no_model(labs: Any) -> None:
    """F0.76: O41's `lines` for a comparison's verdict equal F5's fixed lines for that document
    and the ones before it, which say what is back, the limit sentence among them with L rounded
    up; they are present with no model."""
    from poisson_labs import words

    lab = labs(mutate=with_limit(0.1231))
    comparison = lab.api.get(f"/comparisons/{q(lab.swap['name'])}").must_be(200).json
    listed = [one["name"] for one in lab.api.get(f"/systems/{lab.s}/comparisons").must_be(200).json["items"]]
    earlier = [lab.api.get(f"/comparisons/{q(name)}").must_be(200).json for name in listed[listed.index(comparison["name"]) + 1:]]
    body = wording(lab)
    assert body["sentence"] is None
    assert body["lines"] == [line.text for line in words.change(comparison, earlier=earlier, whole=True).lines]
    assert [line for line in body["lines"] if line in {one.text for one in words.verdict(comparison).lines}] == [
        line.text for line in words.verdict(comparison).lines]
    assert words.limit_sentence(0.1231) in body["lines"]
    assert words.points_up(0.1231) in words.limit_sentence(0.1231)


def test_f0_76_lines_are_the_same_with_a_model(labs: Any) -> None:
    """F0.76: the lines do not depend on the model: they are the same under a wording model
    whose sentence is dropped."""
    plain = wording(labs(mutate=with_limit(0.1231)))["lines"]
    assert wording(labs("wording_unfaithful", mutate=with_limit(0.1231)))["lines"] == plain


@pytest.mark.parametrize("scene, role, reason", [("base", "schema_2", "tool_too_new"), ("base", "bad_word", "verdict_word"),
                                                 ("schema_other", "schema_2", "schema")])
def test_f0_76_a_comparison_that_is_not_read_has_no_lines(labs: Any, scene: str, role: str, reason: str) -> None:
    """F0.76: `lines` is `null` for a `not_read` comparison, and so is the sentence, whatever the
    reason: Prove's `diff/2`, of the family the lab reads at a higher major (`tool_too_new`); a
    word outside the eight (`verdict_word`); and, in the `schema_other` scene, `acme.diff/2`, of no
    family the lab reads (`schema`)."""
    lab = labs(scene)
    name = lab.fx.comparison(role)["name"]
    assert lab.api.get(f"/comparisons/{q(name)}").must_be(200).json["not_read"]["reason"] == reason
    body = wording(lab, name)
    assert body["lines"] is None and body["sentence"] is None
