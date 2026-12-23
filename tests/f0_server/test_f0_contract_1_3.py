"""The local server at contract 1.3: a record's `pr`, the format that names it, what the server says
of the calls that are made only at a cloud address, and a record asked for through its system.

The shared contract tests hold the same calls for any backend (OT129, OT130, OT133, OT135, LT17).
These hold what is this server's own: how a job's file decides `pr`, the printed format, the list
of features, an older client answered as it was, and a comparison's record with two folders. What
a job says of its record is in `test_f0_job_record.py`.
"""

from __future__ import annotations

import json
import re
import shutil
from typing import Any

import pytest

from f0_support import Lab, holds, q, walk, words_of
from poisson_contract_tests import calls

PR_KEYS = ("number", "branch", "commit", "base_branch", "base_commit", "url")
#: What `GET /contract` and `GET /whoami` list under `features`, as they did at contract 1.2.
FEATURES = ["agent_version_history", "change_runner", "content_sharing", "drift", "gate", "history", "hosted_compute", "memo",
            "node_history", "pull_requests", "results", "setup_pull_request", "share", "shared_setup", "timeline", "where_history"]
#: The calls made only at a cloud address, whose shapes 1.3 gives.
AT_A_CLOUD = ["C1", "C2", "C20", "C22.1", "C22.3", *(f"C{n}" for n in range(25, 38))]


def record_of(lab: Lab, name: str) -> Any:
    return lab.api.get(f"/results/{q(name)}/preview").must_be(200)


def job_file(lab: Lab, name: str) -> Any:
    return lab.home / "jobs" / name / "job.json"


def rewritten(lab: Lab, name: str, change: Any) -> None:
    """The job's file with `change` made to it, read by a server started again."""
    file = job_file(lab, name)
    doc = json.loads(file.read_text(encoding="utf-8"))
    change(doc)
    file.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    lab.backend.restart()


# ---------------------------------------------------------------- F3.41: the record's `pr`


def test_f3_41_a_pull_request_checks_record_carries_six_keys(labs: Any) -> None:
    """F3.41: the record of a comparison a pull request's check started carries `pr` with exactly the
    six keys, as the job holds them; the title and the merge base are nowhere in it, and nothing of
    `started` is but the word `started_by`."""
    lab = labs("pull_request")
    planted = lab.fx.flags["started_by_pull_request"]
    reply = record_of(lab, planted["comparison"])
    body, whole = reply.json, planted["pr"]
    assert "pr" in body, "the record has no `pr`"
    assert body["pr"] == {key: whole[key] for key in PR_KEYS}
    assert not holds(reply.raw, whole["title"]) and not holds(reply.raw, whole["merge_base"])
    for part in (body, body["job"], *body["runs"]):
        assert not set(part) & {"started", "trigger", "client", "title", "merge_base"}, sorted(part)
    assert not {path[-1] for path, _ in walk(body) if path} & {"started", "merge_base"}
    arm = next(run for run in body["runs"] if run["name"] == planted["comparison"].replace("-compare-", "-arm-"))
    assert arm["started_by"] == "action"


@pytest.mark.parametrize("why", ["started by hand", "a check of no pull request", "an empty pull request", "not started here"])
def test_f3_41_any_other_records_pr_is_null(labs: Any, why: str) -> None:
    """F3.41: `pr` is there and `null` for a job whose trigger is `manual`, though it names a pull
    request; for one whose trigger is `ci` and which names none; and for one the lab did not start."""
    lab = labs("pull_request")
    planted = lab.fx.flags["started_by_pull_request"]

    def change(doc: dict) -> None:
        started = doc["job"]["started"]
        if why == "started by hand":
            started.update(trigger="manual", client="cli", by={"id": "local", "name": None})
        elif why == "a check of no pull request":
            del started["pr"]
        elif why == "an empty pull request":
            started["pr"] = None
        else:
            doc["job"]["started"] = None

    assert record_of(lab, planted["comparison"]).json.get("pr") is not None, "the record has no `pr` before the job is changed"
    rewritten(lab, planted["comparison"], change)
    reply = record_of(lab, planted["comparison"])
    assert "pr" in reply.json and reply.json["pr"] is None, reply.json.get("pr")
    for key in ("title", "branch", "url", "merge_base"):
        assert not holds(reply.raw, planted["pr"][key]), f"the record holds the pull request's {key}"


def test_f3_41_the_checks_own_runs_record_carries_it_and_the_baselines_does_not(labs: Any) -> None:
    """F3.41: the record of the run the check made carries the same `pr`, since the same job made it;
    the baseline it was compared with was made by another job, and its record's `pr` is `null`."""
    lab = labs("pull_request")
    planted = lab.fx.flags["started_by_pull_request"]
    comparison = next(c for c in lab.fx.manifest["prove"]["comparisons"] if c["name"] == planted["comparison"])
    assert record_of(lab, comparison["after"]).json.get("pr") == {key: planted["pr"][key] for key in PR_KEYS}
    before = record_of(lab, comparison["before"]).json
    assert "pr" in before and before["pr"] is None


def test_f3_41_a_branchs_name_is_written_as_every_name_of_the_record_is(labs: Any) -> None:
    """F3.41: `branch` and `base_branch` are written as the record writes the branch its system's run
    was made on: the same text in either place reads the same."""
    lab = labs("pull_request")
    planted = lab.fx.flags["started_by_pull_request"]
    odd = f"fix{lab.home}/\u202ereversed\u001b[31m-" + "long-" * 30

    def change(doc: dict) -> None:
        doc["job"]["started"]["pr"].update(branch=odd, base_branch=odd)
        for run in doc["runs"]:
            run["commit"]["branch"] = odd

    rewritten(lab, planted["comparison"], change)
    body = record_of(lab, planted["comparison"]).json
    assert body.get("pr") is not None, "the record has no `pr`"
    assert body["system"]["branch"], "the run's own branch is not in the record"
    assert body["pr"]["branch"] == body["pr"]["base_branch"] == body["system"]["branch"]


# ---------------------------------------------------------------- F3.42: the format says so


def test_f3_42_the_format_names_pr_and_says_a_title_never_leaves(lab: Lab, capsys: pytest.CaptureFixture) -> None:
    """F3.42: the format, as `poisson results format` prints it and as both its pages serve it, has a row
    for `pr` that names its six keys, and its list of what is never in a record names a pull request's
    title."""
    from poisson_labs import cli

    assert cli.main(["results", "format"]) == 0
    printed = capsys.readouterr().out
    served = lab.api.get("/results/format").must_be(200).raw.decode("utf-8")
    page = lab.api.get("/results/format.html").must_be(200).raw.decode("utf-8")
    assert printed == served
    rows = [line for line in printed.splitlines() if line.startswith("| `pr` |")]
    assert len(rows) == 1, "the format has no one row for `pr`"
    assert all(f"`{key}`" in rows[0] for key in PR_KEYS), rows[0]
    assert "null" in rows[0], "the row does not say `pr` may be null"
    never = printed.split("## Never in it", 1)[1]
    said = [line for line in never.splitlines() if "title" in line and "pull request" in line]
    assert said, "the list of what never leaves names no pull request's title"
    assert "<td><code>pr</code></td>" in page
    assert words_of(said[0].removeprefix("- ")) in words_of(page.split("Never in it", 1)[1])


def test_f3_42_a_record_holds_no_top_level_field_the_format_does_not_name(labs: Any) -> None:
    """F3.42: every top-level field of a record, `pr` among them, has its row in the format; and every
    field the format names at the top is in the record."""
    lab = labs("pull_request")
    text = lab.api.get("/results/format").must_be(200).raw.decode("utf-8")
    named = {line.split("`")[1] for line in text.splitlines() if line.startswith("| `")}
    top = {name for name in named if "." not in name and "[" not in name}
    for name in (lab.fx.flags["started_by_pull_request"]["comparison"], lab.captured):
        held = set(record_of(lab, name).json)
        assert "pr" in held and held == top, sorted(held ^ top)


# ---------------------------------------------------------------- F3.43: what is served


def test_f3_43_the_contract_answer_is_1_3_with_a_checkout(lab: Lab) -> None:
    """F3.43: `GET /contract` says contract 1.3 and `limits.checkout` true beside the two limits it had;
    `features` is what it was, there and in `GET /whoami`; and every answer names 1.3 in its header."""
    reply = lab.api.get("/contract", token=None).must_be(200)
    assert reply.json["contract"] == "1.3" and reply.header("X-Poisson-Contract") == "1.3"
    assert reply.json["limits"] == {"tenants": 1, "tokens": 1, "checkout": True}
    assert reply.json["features"] == FEATURES and lab.api.get("/whoami").must_be(200).json["features"] == FEATURES
    assert lab.api.get("/systems").must_be(200).header("X-Poisson-Contract") == "1.3"


@pytest.mark.parametrize("id", AT_A_CLOUD)
def test_f3_43_a_call_made_only_at_a_cloud_address_is_not_served(lab: Lab, id: str) -> None:
    """F3.43: each call that is made only at a cloud address is in `GET /contract` with `served` false, and
    answers 404 `not_in_this_version`, with the token or without it, and never 402."""
    listed = {(c["method"], c["path"]): c["served"] for c in lab.api.get("/contract", token=None).must_be(200).json["calls"] if c["id"] == id}
    mine = [c for c in calls.AT_A_CLOUD_ADDRESS if c.id == id]
    assert mine and {(c.method, c.path) for c in mine} <= set(listed), f"{id}: listed as {sorted(listed)}"
    assert not any(listed.values()), f"{id} is said to be served"
    for call in mine:
        path = re.sub(r"\{\w+\}", "made-up", call.path)
        for token in (lab.api.token, None):
            lab.api.call(call.method, path, token=token).must_be_error(404, "not_in_this_version")


def test_f3_43_a_client_of_contract_1_1_is_answered_as_before(lab: Lab) -> None:
    """F3.43: a client that sends `X-Poisson-Contract: 1.1` or `1.2` is answered the bytes one that sends
    `1.3` is, on every read this lab can answer; and what `GET /whoami` and the send setting say is, key
    for key, what they said at 1.2."""
    s, run = lab.s, q(lab.captured)
    paths = ["/health", "/whoami", "/systems", f"/systems/{s}", f"/systems/{s}/send", f"/systems/{s}/runs", f"/systems/{s}/comparisons",
             f"/systems/{s}/plans", "/jobs", f"/runs/{run}", f"/runs/{run}/rows", f"/comparisons/{q(lab.swap['name'])}",
             f"/results/{run}/preview", "/results/format", "/contract"]
    for path in paths:
        told = {minor: lab.api.call("GET", path, contract=minor).must_be(200).raw for minor in ("1.1", "1.2", "1.3")}
        assert told["1.1"] == told["1.2"] == told["1.3"], f"{path} answers one minor as it does not another"
    assert set(lab.api.get("/whoami").json) == {"schema", "tenant", "workspace", "signed_in", "by", "scopes", "features"}
    assert set(lab.api.get(f"/systems/{s}/send").json) == {"schema", "send", "tool_names", "key_env"}
    assert lab.api.get("/contract", token=None).json["contract"] == "1.3"


# ---------------------------------------------------------------- F3.57: a record asked for through its system


def copied(lab: Lab) -> dict:
    """The system's folder copied beside it and registered under another name and id, its tool names
    keyed: two systems that hold the same Prove runs, with a different file each."""
    folder = lab.root / "copy"
    shutil.copytree(lab.folder, folder, symlinks=True)
    file = folder / "poisson.toml"
    text = file.read_text(encoding="utf-8")
    assert text.count('id = "cs-agents"\nname = "cs-agents"\n') == 1
    file.write_text(text.replace('id = "cs-agents"\nname = "cs-agents"\n', 'id = "cs-copy-prod"\nname = "cs-copy"\n'), encoding="utf-8")
    made = lab.api.post("/systems", {"dir": str(folder)}).must_be(201).json
    lab.api.put(f"/systems/{q(made['name'])}/send", {"send": False, "tool_names": "keyed", "key_env": lab.fx.environ_names["names_key"],
                                                     "by": "A. Tester"}).must_be(200)
    return made


def preview(lab: Lab, record: str, **query: str) -> Any:
    return lab.api.get(f"/results/{q(record)}/preview", query=query or None)


def test_f3_57_a_run_two_systems_hold_is_each_systems_own_record(lab: Lab) -> None:
    """F3.57: two registered folders hold the same Prove runs, one a copy of the other with `tool_names`
    keyed. Asked with `system`, the preview answers each system's record built from its own file, under
    the one id; and by that id with no `system` it answers the system it answered before."""
    first, before = lab.fx.system, preview(lab, lab.captured).must_be(200)
    second = copied(lab)["name"]
    (run,) = [r for r in lab.api.items(f"/systems/{lab.s}/runs") if r["name"] == lab.captured]
    mine = preview(lab, run["id"], system=first).must_be(200)
    theirs = preview(lab, run["id"], system=second).must_be(200)
    assert mine.raw == before.raw
    assert mine.json["id"] == theirs.json["id"] and mine.json["install"] == theirs.json["install"]
    for reply, slug, id, form in ((mine, first, first, "clear"), (theirs, second, "cs-copy-prod", "keyed")):
        body = reply.json
        assert (body["system"]["slug"], body["system"]["id"], body["tool_names"]) == (slug, id, form)
    tools = [{t for row in reply.json["runs"][0]["rows"] for t in row["tools_called"] or []} for reply in (mine, theirs)]
    assert tools[0] and tools[1] and not tools[0] & tools[1], "the two records name the tools in one form"
    assert preview(lab, run["id"]).must_be(200).raw == before.raw, "with no system named, another folder's record is answered"


def test_f3_57_a_record_that_is_not_the_systems_is_not_found(lab: Lab) -> None:
    """F3.57: a comparison and a run of one system, by name or by id, are answered with that system
    named, by its name or its id, as with none; with the other system named each is 404 `not_found`,
    and so is any record of a system the server does not hold."""
    own = lab.api.get(f"/systems/{lab.s}").must_be(200).json
    comparison = lab.swap["name"]
    other = copied(lab)
    cmp_id = lab.api.get(f"/comparisons/{q(comparison)}").must_be(200).json["id"]
    for record in (comparison, cmp_id, lab.captured, lab.fx.baseline["name"]):
        plain = preview(lab, record).must_be(200)
        for named in (own["name"], own["id"]):
            assert preview(lab, record, system=named).must_be(200).raw == plain.raw, f"{record} asked for with {named} is another record"
        for named in (other["name"], other["id"], "no-such-system"):
            preview(lab, record, system=named).must_be_error(404, "not_found")


def test_f3_57_no_other_field_is_taken(lab: Lab) -> None:
    """F3.57: the call takes `system` and no other field: one it does not name is refused as before."""
    assert preview(lab, lab.captured, system=lab.fx.system).must_be(200).raw == preview(lab, lab.captured).must_be(200).raw
    preview(lab, lab.captured, folder="copy").must_be_error(400, "unknown_field")
