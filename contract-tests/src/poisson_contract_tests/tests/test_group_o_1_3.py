"""Group O, the tests contract 1.3 adds: OT129 to OT135."""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

import pytest

from .. import calls
from ..loader import need
from ..wire import ID, WORD, holds, q, walk
from . import at_cloud
from . import support
from .support import bare

PR_KEYS = {"number", "branch", "commit", "base_branch", "base_commit", "url"}


def test_OT129_health_is_ok_or_unavailable(api, backend):
    """O1 answers 200 with `ok: true`; after the loader's `unhealthy`, by which a part the backend needs stops answering, it answers 503 `unavailable` with the error document, whose `reason` is `null` or one plain word and which names no path; it never answers 200 with `ok: false`."""
    assert api.get("/health", token=None).must_be(200).json["ok"] is True
    need(backend, "unhealthy")()
    reply = api.get("/health", token=None)
    assert reply.status == 503, f"with a part of it gone, O1 answers {reply.status}: {reply.raw[:200]!r}"
    reply.must_be_error(503, "unavailable")
    assert reply.reason is None or WORD.match(reply.reason), reply.reason
    root = getattr(backend, "root", None)
    assert root is None or not holds(reply.raw, str(root)), "O1's refusal names a folder"


@pytest.mark.scene("pull_request")
def test_OT130_result_pr_is_six_keys_or_null(api, fx):
    """O43 for the comparison a pull request's check made carries `pr` with exactly `number`, `branch`, `commit`, `base_branch`, `base_commit` and `url`, as its job's `started.pr` holds them, and neither the title nor the merge base; every other record's `pr` is there and `null`; and no record holds `started` or another key of it but `started_by`."""
    planted = fx.flags["started_by_pull_request"]
    name, whole = planted["comparison"], planted["pr"]
    for record in [c["name"] for c in fx.comparisons_newest_first[:10]] + [fx.baseline["name"], fx.captured_run["name"]]:
        reply = api.get(f"/results/{q(record)}/preview").must_be(200)
        body = reply.json
        assert "pr" in body, f"{record}: the record has no `pr`"
        if record == name:
            assert body["pr"] == {k: whole[k] for k in PR_KEYS}, f"{record}: `pr` is {body['pr']!r}"
        else:
            assert body["pr"] is None, f"{record}: no pull request made it, and `pr` is {body['pr']!r}"
        for left_out in ("title", "merge_base"):
            assert not holds(reply.raw, whole[left_out]), f"{record} holds the pull request's {left_out}"
        for held in (body, *(body.get("runs") or [])):
            kept_back = set(held) & {"started", "trigger", "client", "title", "merge_base"}
            assert not kept_back, f"{record} holds {sorted(kept_back)}"
        anywhere = {path[-1] for path, _ in walk(body) if path} & {"started", "merge_base"}
        assert not anywhere, f"{record} holds {sorted(anywhere)}"


def test_OT131_records_backend_says_what_it_serves(api, fx, contract_document):
    """Where `limits.checkout` is `false`, O1, O2, O3 and O46 are served, and each open call `GET /contract` says is not served answers 404 `not_in_this_version`."""
    have = at_cloud.served(contract_document)
    assert {"O1", "O2", "O3", "O46"} <= have, sorted(have)
    for path in ("/health", "/contract", "/results/format", "/results/format.html"):
        api.get(path, token=None).must_be(200)
    api.get("/whoami").must_be(200)
    left = [c for c in calls.OPEN if c.id not in have]
    assert left, "a backend with no checkout says it serves every open call"
    for call in left:
        bare(api, call, fx).must_be_error(404, "not_in_this_version")


def set_send(api, system: str, send: bool, **more) -> None:
    """O17: the system's send setting, which its `poisson.toml` holds."""
    api.put(f"/systems/{q(system)}/send", {"send": send, "tool_names": "clear", "key_env": None, "by": "Sam Tester", **more}).must_be(200)


def edited(file: Path, key: str, value: str, table: str) -> None:
    """One line of a setup file's table given another value, as a person's editor writes it."""
    text = file.read_text(encoding="utf-8")
    head, mark, rest = text.partition(f"\n[{table}]\n")
    assert mark, f"the setup file has no [{table}]"
    body, end, after = rest.partition("\n[")
    body, n = re.subn(rf"(?m)^{key} = .*$", f"{key} = {value}", body)
    assert n == 1, f"[{table}] has {n} lines of `{key}`"
    file.write_text(head + mark + body + end + after, encoding="utf-8")


def test_OT132_job_names_its_record(api, fx, backend):
    """A job's `record` is `null` while it runs, and once it has ended it is `null` or exactly `{id, send, system_id}`: `id` the one O43 answers for the record the job made, and asked by it with the job's system O43 answers that record; `send` and `system_id` the setup file's `[cloud] send` and `[system] id` as they stood when the job ended, not as they stood when it started, the setting changed while it ran by O17 and by an edit of the file, and the id by an edit. Neither moves when the file changes afterwards, in O25 or in O26, nor when the backend starts again. A baseline, a smoke and a comparison that ended `done` have one, and so has a comparison the cap stopped; `null` for a baseline, a smoke and a comparison that failed, and a baseline and a comparison a person stopped, each with part of a run kept, for a job that proposes a setup, and for an import."""
    system, file = fx.system, support.system_folder(backend) / "poisson.toml"
    jobs: dict[str, dict | None] = {}

    def ended(name: str, status: str = "done", reason: str | None = None) -> dict | None:
        job = support.wait(api, name)
        assert (job["status"], job["stop_reason"]) == (status, reason), f"{name} ended {job['status']}, {job['stop_reason']}"
        assert "record" in job, f"{name}: the job has no `record`"
        jobs[name] = job["record"]
        return job["record"]

    def begun(which: str, **over) -> str:
        return support.start(api, support.plan(api, fx, which, **over)["name"]).must_be(202).json["name"]

    def under_way(name: str) -> dict:
        job = support.wait(api, name, until=lambda j: j["status"] in support.TERMINAL or (j["progress"]["episodes_done"] or 0) >= 1)
        assert job["status"] == "running", f"{name} is {job['status']}, with nothing changed while it ran"
        assert "record" in job and job["record"] is None, f"{name} runs, and its `record` is {job.get('record')!r}"
        return job

    def is_of(record: dict | None, made: str, send: bool, id: str) -> None:
        """`record` is that of the comparison or run named `made`."""
        assert record is not None, f"{made} was made, and its job's `record` is null"
        assert set(record) == {"id", "send", "system_id"}, sorted(record)
        asked = {"system": system}
        served = api.get(f"/results/{q(made)}/preview", query=asked).must_be(200)
        assert ID.match(record["id"]) and served.json["id"] == record["id"], f"{made}: O43 answers {served.json['id']}, the job says {record['id']}"
        assert api.get(f"/results/{q(record['id'])}/preview", query=asked).must_be(200).raw == served.raw, f"{made}: not the record asked for by its id"
        assert (record["send"], record["system_id"]) == (send, id), f"{made}: {record}, and the file said {(send, id)} when the job ended"

    baseline = support.baseline_for(api, fx, "slow")
    is_of(ended(baseline["name"]), baseline["result"]["name"], False, system)
    smoke = begun("smoke")
    is_of(ended(smoke), support.job_of(api, smoke)["result"]["name"], False, system)

    # turned on, and turned off again while the job runs, by the call
    set_send(api, system, True)
    off = begun("slow")
    under_way(off)
    set_send(api, system, False)
    is_of(ended(off), off, False, system)
    # turned on while the job runs, and the id changed with it, by an edit of the file
    on = begun("slow")
    under_way(on)
    edited(file, "send", "true", "cloud")
    edited(file, "id", '"cs-another"', "system")
    is_of(ended(on), on, True, "cs-another")
    # changed again, by both ways: no ended job's record moves
    edited(file, "id", f'"{system}"', "system")
    edited(file, "send", "false", "cloud")
    set_send(api, system, True)

    def unmoved() -> None:
        listed = {j["name"]: j.get("record") for j in api.items("/jobs")}
        for name, record in jobs.items():
            assert support.job_of(api, name)["record"] == record and listed[name] == record, f"{name}: its `record` moved"

    unmoved()

    # what has none
    assert ended(api.post(f"/systems/{q(system)}/setup/proposals").must_be(202).json["name"]) is None
    assert ended(api.post("/imports", {"path": str(Path(need(backend, "root")) / support.RESULT_FILE)}).must_be(202).json["name"]) is None
    for which, over in (("slow", {}), ("baseline", {"scenarios": ["sc-slow"]})):
        stopped = begun(which, **over)
        under_way(stopped)
        api.post(f"/jobs/{q(stopped)}/stop").must_be(200)
        assert ended(stopped, "stopped", "person") is None, f"a {which} job stopped partway has a record"
    failing = need(backend, "fail_after")
    failing(1)
    for which in ("compare", "baseline", "smoke"):
        failed = begun(which)
        assert ended(failed, "failed") is None, f"a {which} job that failed partway has a record"
        assert support.job_of(api, failed)["progress"]["episodes_done"] == 1, "the job failed with no part of a run kept"
    failing(None)

    # a comparison the cap stopped has one
    support.baseline_for(api, fx, "reaches_cap", cap_usd="5.00")
    capped = begun("reaches_cap")
    is_of(ended(capped, "stopped", "cap"), capped, True, system)

    backend.restart()
    unmoved()


@pytest.mark.scene("no_key")
def test_OT133_keys_answer_for_the_system_asked(api, fx, backend):
    """Two systems need one key, and one's `.env` alone holds it: O5 with `?system=` calls it found, in the `.env`, for that system and missing for the other, each in the shape O5 answers with no system named; with none named it is missing; a system there is none of answers 404 `not_found`; and no answer holds the key."""
    root, name = Path(need(backend, "root")), fx.environ_names["key"]
    second = api.post("/systems", {"dir": str(root / "second")}).must_be(201).json["name"]
    (root / "second" / ".env").write_text(f"{name}={fx.markers['key']}\n", encoding="utf-8")
    answers = {asked: api.get("/keys", query={"system": asked} if asked else None).must_be(200) for asked in (second, fx.system, None)}
    rows = {}
    for asked, reply in answers.items():
        assert reply.first_key == "schema" and reply.json["schema"] == "poisson.api.keys/1" and set(reply.json) == {"schema", "keys"}
        assert not holds(reply.raw, fx.markers["key"]) and not holds(reply.raw, str(root)), "O5 answers a key or a path"
        (rows[asked],) = [k for k in reply.json["keys"] if k["name"] == name]
    assert rows[second]["found"] is True and rows[second]["where"] == "env_file", rows[second]
    for asked in (fx.system, None):
        assert rows[asked]["found"] is False and rows[asked]["where"] is None, f"asked for {asked}: {rows[asked]}"
    assert set(rows[second]) == set(rows[fx.system]) == set(rows[None])
    api.get("/keys", query={"system": "no-such-system"}).must_be_error(404, "not_found")


def test_OT134_record_consent_lines_hold_eight_keys(api, fx, backend):
    """With a line in the consent file that carries a ninth key, and one with a wrong type, O43's `consent` holds neither, for a comparison and for a run; the good line beside them is there once; and each line it holds has exactly the eight keys."""
    keys = {"schema", "install", "system_ids", "switch", "value", "at", "format", "by"}
    set_send(api, fx.system, True)
    records = (fx.comparison("model_swap")["name"], fx.captured_run["name"])
    line = api.get(f"/results/{q(records[0])}/preview").must_be(200).json["consent"][-1]
    assert set(line) == keys
    good, mark = {**line, "value": False, "by": "Alex Other"}, "planted-consent-mark"
    wrong = [{**line, "note": mark}, {**line, "by": {"name": mark}}, {**line, "system_ids": mark}, {**line, "value": mark},
             {**line, "by": mark * 11}, {k: v for k, v in line.items() if k != "format"}]
    file = Path(need(backend, "root")) / "repo" / ".poisson" / "lab" / "consent.jsonl"
    with open(file, "a", encoding="utf-8") as lines:
        lines.writelines(json.dumps(one) + "\n" for one in (*wrong[:3], good, *wrong[3:]))
    for record in records:
        reply = api.get(f"/results/{q(record)}/preview").must_be(200)
        consent = reply.json["consent"]
        assert not holds(reply.raw, mark), f"{record}: the record holds a line that is not the format's"
        assert all(set(one) == keys for one in consent), f"{record}: a line has other keys than the eight"
        assert consent.count(good) == 1 and line in consent, f"{record}: a good line is not in the record"


def test_OT135_preview_answers_for_the_system_asked(api, fx, backend):
    """Two systems whose folders hold the same Prove runs, one a copy of the other with `tool_names` keyed: O43 with `?system=`, a name or an id, answers each system's own record of one run under the one `id`, with that system's own slug, `[system] id` and form of tool names; asked with a system, a name of the other's is 404 `not_found`, and so are a downstream answer, a system there is none of, and a record there is none of; and with no `system` O43 answers what it answered before the copy was there."""
    first, root = fx.system, Path(need(backend, "root"))
    run = fx.captured_run["name"]
    before = api.get(f"/results/{q(run)}/preview").must_be(200)
    (known,) = [r["id"] for r in api.items(f"/systems/{q(first)}/runs") if r["name"] == run]

    folder = root / "copy"
    shutil.copytree(support.system_folder(backend), folder, symlinks=True)
    edited(folder / "poisson.toml", "id", '"cs-copy"', "system")
    edited(folder / "poisson.toml", "name", '"cs-copy"', "system")
    made = api.post("/systems", {"dir": str(folder)}).must_be(201).json
    second = made["name"]
    set_send(api, second, False, tool_names="keyed", key_env=fx.environ_names["names_key"])
    (copied,) = [r["name"] for r in api.items(f"/systems/{q(second)}/runs") if r["id"] == known]
    assert copied != run

    def asked(record: str, system: str):
        return api.get(f"/results/{q(record)}/preview", query={"system": system})

    records = {}
    for system, own, text, form in ((first, run, first, "clear"), (second, copied, "cs-copy", "keyed")):
        reply = asked(own, system).must_be(200)
        records[system] = body = reply.json
        assert (body["system"]["slug"], body["system"]["id"], body["tool_names"]) == (system, text, form), f"asked for {system}'s: {body['system']}, {body['tool_names']}"
        for other_way in (known, body["id"]):
            assert asked(other_way, system).must_be(200).raw == reply.raw, f"{system}'s record asked for by {other_way} is another"
    assert records[first]["id"] == records[second]["id"]
    assert asked(copied, made["id"]).must_be(200).json == records[second]
    assert api.get(f"/results/{q(run)}/preview", query={"system": first}).raw == before.raw

    answer = api.post(f"/systems/{q(first)}/downstream", fx.manifest["upstream"]["cases"][0]["request"]).must_be(200).json
    for record, system in ((run, second), (copied, first), (answer["id"], first), (run, "no-such-system"), ("no-such-record", first)):
        asked(record, system).must_be_error(404, "not_found")
    assert api.get(f"/results/{q(run)}/preview").must_be(200).raw == before.raw
    assert api.get(f"/results/{q(known)}/preview").must_be(200).raw == before.raw
