"""PR.60 to PR.69 and PR.73's lane N half: the summary a reviewer reads, and the result file a run
leaves.

Each summary is read off a run: how `words.summary` is called is not held. F7's sentences are
worked out by `tests/f7_downstream/f7_words.py` from the very answer the stand-in server gave.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import socket
from pathlib import Path
from typing import Any

import pytest

import f7_words
import f10_backend as b
import f10_support as s
import f10_text as t
from test_f10_run import ALL, REFUSALS, descriptions, final

pytestmark = pytest.mark.run
NOT_WHOLE = ("repo_not_described", "unplaced", "not_looked_at_not_known", "not_looked_at_not_a_checkout", "not_looked_at_other_repo")


def words() -> Any:
    import poisson_labs.words as module

    return module


def parts(summary: str) -> dict[str, str]:
    """The summary's first block and its four parts, by their headings."""
    marks = [summary.index(heading) for heading in t.PARTS]
    assert marks == sorted(marks), "the four parts are not in order"
    out = {"first": summary[:marks[0]]}
    for i, heading in enumerate(t.PARTS):
        out[str(i + 1)] = summary[marks[i]:marks[i + 1] if i + 1 < len(marks) else len(summary)]
    return out


def flat(text: str) -> str:
    return re.sub(r"\s+", " ", text)


def unspanned(text: str) -> str:
    """The text with its Markdown code spans taken out: what a renderer reads as Markdown."""
    return re.sub(r"(`+)(?:(?!\1).)+?\1", " ", text)


def comparison_of(scene: s.Scene) -> dict[str, Any]:
    return b.plain(scene.backend.comparison(list(scene.backend.jobs)[0]))


# ---------------------------------------------------------------- PR.60

@pytest.mark.parametrize("word", t.VERDICT_WORDS)
def test_pr_60_the_first_block_is_words_verdicts_lines_each_with_its_tools_name(scene: s.Scene, word: str) -> None:
    """PR.60: the summary's first block is the system's heading, the verdict word in bold, and
    F5's `verdict` lines in F5's order, each ending with its tool's name.

    `words.verdict` has lines of the lab's own with no tool, so each line ends with its tool's
    name where it has one; the lines that are a tool's still name it, and at least one line is a
    tool's."""
    scene.backend.label = None
    scene.verdict(word, True)
    done = scene.run()
    told = words().verdict(comparison_of(scene))
    assert told.word == word and told.lines
    block = parts(done.summary)["first"]
    assert block.lstrip().startswith("## poisson / cs-agents")
    assert f"**{word}**" in block
    lines = [flat(line.replace("`", "")) for line in block.splitlines()]
    at = 0
    for line in told.lines:
        found = next((i for i in range(at, len(lines)) if flat(line.text) in lines[i]), None)
        assert found is not None, f"the first block does not hold, in F5's order: {line.text!r}\n{block}"
        if line.tool:
            assert lines[found].rstrip().endswith(line.tool), f"the line does not name its tool: {lines[found]!r}"
        at = found + 1
    assert any(line.tool for line in told.lines), f"no line of {word!r} is a tool's"


@pytest.mark.parametrize(("limit", "printed"), [("0.1684", "16.9"), ("0.2", "20.0"), ("0.07001", "7.1")])
def test_pr_60_the_limit_sentence_is_limit_sentences(scene: s.Scene, limit: str, printed: str) -> None:
    """The limit is in part 4 whatever moved, and in the first block only where nothing did."""
    scene.verdict("worse", False, limit=limit)
    done = scene.run()
    sentence = words().limit_sentence(json.loads(limit))
    assert f"catches a change of {printed} points or more" in sentence
    assert sentence not in flat(parts(done.summary)["first"])
    assert flat(parts(done.summary)["4"]).count(sentence) == 1, "part 4 gives the limit sentence"
    assert len(set(re.findall(r"catches a change of ([0-9.]+) points or more", done.summary))) == 1


def test_pr_60_where_nothing_moved_the_limit_is_in_the_first_block_too(scene: s.Scene) -> None:
    scene.verdict("no significant change", True, limit="0.1684")
    done = scene.run()
    sentence = words().limit_sentence(0.1684)
    assert flat(parts(done.summary)["first"]).count(sentence) == 1 and flat(parts(done.summary)["4"]).count(sentence) == 1


def test_pr_60_with_every_scenario_moved_the_summary_says_no_limit_at_all(scene: s.Scene) -> None:
    scene.verdict("worse", False, all_moved=True)
    done = scene.run()
    assert words().limit_sentence(None) is None
    assert not re.search(r"catches a change of|smaller than|state a limit|limit to state", done.summary), done.summary


def test_pr_60_no_number_in_the_first_block_is_the_labs_own(scene: s.Scene) -> None:
    done = scene.run()
    told = " ".join(line.text for line in words().verdict(comparison_of(scene)).lines)
    block = unspanned(parts(done.summary)["first"]).replace("## poisson / cs-agents", "")
    assert set(re.findall(r"\d+(?:\.\d+)?", block)) <= set(re.findall(r"\d+(?:\.\d+)?", told)), "a number that is not in F5's lines"


def test_pr_60_the_four_parts_and_what_follows_them(scene: s.Scene) -> None:
    done = scene.run()
    held = parts(done.summary)
    assert t.SAME_CONVERSATIONS.format(n=72) in flat(held["2"])
    assert "$0.61 of the $2.00 cap" in flat(held["2"]) and "3 of 8 scenarios" in flat(held["2"])
    assert f"{t.STARTED_BY} · pull_request · run {scene.runner.run_id}, attempt 1" in flat(held["4"])
    assert t.OPEN_IT in done.summary and "poisson-result" in done.summary
    assert "poisson-prove diff" in done.summary and "poisson-prove sweep" in done.summary


def test_pr_60_a_hand_started_check_says_a_person_started_it_and_not_who(scene: s.Scene) -> None:
    scene.runner.dispatch("check", pr=7)
    done = scene.run()
    assert f"{t.STARTED_BY} · workflow_dispatch" in flat(done.summary) and t.BY_HAND in done.summary
    assert "planted-sender-login" not in done.summary


# ---------------------------------------------------------------- PR.61

def spoilt(scene: s.Scene, outcomes: dict[str, str] | None = None, *, files: int = 0, **how: Any) -> dict[str, Any]:
    doc = scene.lay(outcomes or s.REACHED_3, **how)
    if files:
        doc["counts"]["unmatched_no_node"] = doc["counts"]["unmatched_paths"] = files
        doc["walk"]["input"]["unmatched_paths"] = [f"cs-billing:billing/PLANTED-PATH-{i}.py" for i in range(files)]
        doc["walk"]["input"]["unmatched_count"] = files
    scene.backend.envelope = doc
    return doc


@pytest.mark.parametrize("how", [dict(whole=True), dict(whole=False), dict(whole=False, files=2), dict(whole=True, files=1),
                                 dict(whole=True, outcomes={name: "not_seen" for name in ALL}), dict(whole=True, outcomes={name: "unknown" for name in ALL})])
def test_pr_61_part_1_holds_f7s_headline_and_every_not_the_whole_answer_line_first(scene: s.Scene, how: dict[str, Any]) -> None:
    doc = spoilt(scene, **how)
    done = scene.run()
    told = f7_words.expected_words(doc)
    part = flat(parts(done.summary)["1"])
    assert told["headline"] in part, f"F7's headline is not in part 1: {told['headline']!r}"
    assert told["headline"].startswith(("This pull request ", "What this pull request "))
    first = [line["sentence"] for line in told["lines"] if line["about"] in NOT_WHOLE]
    assert bool(first) is not told["whole"]
    at = 0
    for sentence in first:
        assert sentence in part, f"a line that means the answer is not whole is missing: {sentence!r}"
        assert part.index(sentence) >= at and part.index(sentence) < part.index(told["headline"]), "it does not come first"
        at = part.index(sentence)
    assert "poisson-graph" in parts(done.summary)["1"]


def test_pr_61_the_subject_is_this_pull_request(scene: s.Scene) -> None:
    done = scene.run()
    part = flat(parts(done.summary)["1"])
    assert "This pull request reaches 1 agent and 3 tools. Of 8 scenarios: 3 reached, 5 not seen in recorded runs, 0 not known." in part
    assert "The uncommitted changes" not in done.summary and "These files" not in done.summary


def test_pr_61_a_refusal_of_f7s_is_the_checks_error_with_its_sentence(scene: s.Scene) -> None:
    sentence = "Which commit to compare against is not known. Give a base."
    scene.backend.refuse_downstream = (409, "refused", "base_unknown", sentence, None)
    done = scene.run()
    assert final(done)["state"] == "error" and final(done)["description"] == t.DID_NOT_FINISH + sentence
    assert sentence in done.summary and scene.planned == []


# ---------------------------------------------------------------- PR.62

def rows_naming(summary: str, name: str) -> list[str]:
    return [line for line in summary.splitlines() if name in line.replace("`", "")]


def test_pr_62_a_recorded_run_count_that_is_null_prints_not_known_never_0(scene: s.Scene) -> None:
    outcomes = {name: ("unknown" if i in (0, 4) else "reached" if i == 1 else "not_seen") for i, name in enumerate(ALL)}
    scene.lay(outcomes)
    done = scene.run()
    part = parts(done.summary)["1"]
    for name in (ALL[0], ALL[4]):
        rows = rows_naming(part, name)
        assert rows, f"part 1's scenarios do not list {name}"
        assert any("not known" in row for row in rows), rows
        assert not any(re.search(r"(?<![\d.$])0(?![\d.])", row.replace(name, "")) for row in rows), f"a count that is not known is printed as 0: {rows}"
    assert any(re.search(r"\b39\b", row) for row in rows_naming(part, ALL[2])), "a known count is not printed"


def test_pr_62_a_scenario_reached_through_a_core_part_has_no_run_count(scene: s.Scene) -> None:
    doc = scene.lay(s.REACHED_3, runs={ALL[0]: None})
    doc["walk"]["scenarios"][0]["reason"] = "core"
    scene.backend.envelope = doc
    done = scene.run()
    rows = rows_naming(parts(done.summary)["1"], ALL[0])
    assert any("not known" in row for row in rows) and not any("0 of 0" in row for row in rows)


def test_pr_62_every_scenario_not_run_is_listed_with_f7s_outcome_for_it(scene: s.Scene) -> None:
    done = scene.run()
    part = parts(done.summary)["2"]
    assert flat(part).count(t.left_out(5, 195, "2026-11-03", "2026-11-15")) == 1
    for name in ALL[3:]:
        rows = rows_naming(part, name)
        assert rows and any("not seen in recorded runs" in row for row in rows), f"{name} is not listed as not run, with why: {rows}"
    for name in ALL[:3]:
        assert not any("not seen in recorded runs" in row for row in rows_naming(part, name))


def test_pr_62_when_every_scenario_ran_none_is_listed_as_not_run(scene: s.Scene) -> None:
    scene.lay({name: "reached" for name in ALL})
    scene.verdict("worse", False, scenarios=ALL)
    done = scene.run()
    assert "not run" not in parts(done.summary)["2"] and "8 of 8 scenarios" in flat(parts(done.summary)["2"])


# ---------------------------------------------------------------- PR.63

NASTY = ["](http://evil.example/a)", "<img src=x onerror=PLANTED1>", "tick`tock`PLANTED2", "@planted-mention", "line\nPLANTED3-break",
         "# PLANTED4-heading", "[click](http://evil.example/b)", "![i](http://evil.example/i.png)"]
TOKENS = ("evil.example", "PLANTED1", "PLANTED2", "@planted-mention", "PLANTED3", "PLANTED4", "PLANTED5", "PLANTED6", "PLANTED7")


def nasty(scene: s.Scene) -> None:
    """A scenario, a part, a change's label and a branch, each named with Markdown and HTML in it."""
    scene.backend.scenarios = list(NASTY)
    doc = scene.lay({name: ("reached" if i < 4 else "not_seen") for i, name in enumerate(NASTY)})
    doc["walk"]["changed"][0]["node"] = "service:<b>PLANTED5</b>](http://evil.example/c)"
    if doc["walk"]["downstream"]:
        doc["walk"]["downstream"][0]["node"] = "tool:`PLANTED6`<script>x</script>"
    scene.backend.envelope = doc
    scene.backend.label = "<a href=http://evil.example/d>PLANTED7</a> [x](http://evil.example/e)"
    scene.verdict("trade", False, scenarios=NASTY[:4])
    r = scene.runner
    branch = "fix-](evil.example/f)-<img>-@planted-mention"
    r.branch(branch, {"agent/tools.py": "# changed\n"})
    r.pull_request(branch)
    scene.backend.ending["commit_sha"] = r.head


@pytest.mark.unit
def test_pr_63_no_name_becomes_a_link_an_image_a_heading_a_mention_or_a_tag(scene: s.Scene) -> None:
    nasty(scene)
    done = scene.run()
    assert final(done)["description"].startswith("trade: "), done.out[-600:]
    summary = done.summary
    assert "PLANTED1" in summary and "PLANTED5" in summary, "the names are not in the summary at all: the case holds nothing"
    outside = unspanned(summary)
    for token in TOKENS:
        assert token not in outside, f"`{token}` is outside a code span"
    assert "](" not in outside and "![" not in outside, "a link or an image the template did not write"
    assert not re.search(r"<[A-Za-z/!]", outside), "a tag outside a code span"
    headings = [line for line in outside.splitlines() if line.lstrip().startswith("#")]
    assert all(line.startswith(("## poisson / ", "### ")) for line in headings), headings
    assert not [line for line in summary.splitlines() if line.lstrip("`| ").startswith("PLANTED3")], "a line break in a name starts a line"


@pytest.mark.unit
def test_pr_63_a_backtick_in_a_name_is_replaced(scene: s.Scene) -> None:
    nasty(scene)
    done = scene.run()
    assert "tick`tock`PLANTED2" not in done.summary and "`PLANTED6`<script>" not in done.summary
    assert "PLANTED2" in done.summary


@pytest.mark.unit
def test_pr_63_the_status_holds_a_name_as_plain_text_and_within_140(scene: s.Scene) -> None:
    nasty(scene)
    done = scene.run()
    for one in done.statuses:
        assert len(one["description"]) <= t.LIMIT and "\n" not in one["description"]


@pytest.mark.unit
def test_pr_63_the_pull_requests_title_and_body_are_never_read(scene: s.Scene) -> None:
    done = scene.run()
    for text in (done.summary, done.out, json.dumps(done.statuses), *[v.decode("utf-8", "replace") for v in done.files().values()]):
        assert "PLANTED-TITLE" not in text and "PLANTED-BODY" not in text


# ---------------------------------------------------------------- PR.64

def test_pr_64_the_summary_holds_no_path_no_citation_no_text_no_person_and_no_cloud_line(scene: s.Scene) -> None:
    scene.backend.text = True
    spoilt(scene, whole=False, files=2)
    done = scene.run()
    summary = done.summary
    for path in ("agent/tools.py", "agent/app.py", "policies/refunds.md", "PLANTED-PATH", "billing/"):
        assert path not in summary, f"a path of a changed file: {path}"
    assert not re.search(r"[\w/.-]+\.(py|md|toml):\d+", summary), "a citation"
    for text in (b.MARK_PROMPT, b.MARK_OUTPUT, b.MARK_ERROR):
        assert text not in summary
    for person in ("planted-sender-login", "planted-author-login", s.USER, "A Developer", "dev@example.test"):
        assert person not in summary, f"a person is named: {person}"
    assert not re.search(r"Poisson Cloud|poisson login|sign in|signed in|upgrade|hosted report|poisson\.(dev|com|ai|io)", summary, re.I)


def test_pr_64_the_summary_holds_no_folder_of_the_runner(scene: s.Scene) -> None:
    done = scene.run()
    for folder in (str(scene.runner.ws), str(scene.runner.home), str(scene.runner.temp), str(scene.runner.tmp)):
        assert folder not in done.summary, f"an absolute path of the runner: {folder}"


@pytest.mark.parametrize("how", ["verdict", "no_baseline", "over_cap", "reaches_none"])
def test_pr_64_no_ending_names_a_poisson_cloud_feature(scene: s.Scene, how: str) -> None:
    if how == "reaches_none":
        scene.lay({name: "not_seen" for name in ALL})
    elif how != "verdict":
        REFUSALS[how](scene)
    done = scene.run()
    for text in (done.summary, " ".join(descriptions(done))):
        assert not re.search(r"Poisson Cloud|poisson login|history across|upgrade", text, re.I)


# ---------------------------------------------------------------- PR.65

def test_pr_65_with_every_way_to_a_model_raising_a_check_runs_to_its_verdict(scene: s.Scene) -> None:
    done = scene.run(env={"F10_MODEL_RAISES": "1", "POISSON_MODEL": "ollama", "OLLAMA_HOST": "http://127.0.0.1:9"})
    assert final(done)["description"].startswith("worse: ") and done.code == 0, done.out[-600:]
    assert scene.backend.of("O41") == [], "the run asked the server to word a sentence"
    log = scene.runner.connections.read_text(encoding="utf-8") if scene.runner.connections.is_file() else ""
    assert '"kind": "model"' not in log, "the run tried to load the model access"


def test_pr_65_no_line_says_worded_by(scene: s.Scene) -> None:
    done = scene.run()
    for text in (done.summary, done.out, " ".join(descriptions(done))):
        assert "worded by" not in text.lower() and "Worded by" not in text


def test_pr_65_the_summary_in_the_result_file_is_the_one_on_the_run(scene: s.Scene) -> None:
    done = scene.run()
    assert done.files()["summary.md"].decode("utf-8").strip() == done.summary.strip()


# ---------------------------------------------------------------- PR.66

def test_pr_66_a_summary_over_900_000_bytes_is_cut_with_the_fixed_line(scene: s.Scene) -> None:
    huge = [f"scenario-{i:02d}-" + "x" * 120_000 for i in range(12)]
    scene.backend.scenarios = list(huge)
    scene.lay({name: "reached" for name in huge})
    scene.verdict("worse", False, scenarios=huge, all_moved=True)
    done = scene.run(timeout=180)
    assert final(done)["description"].startswith("worse: 12 of 12 scenarios"), done.out[-600:]
    raw = scene.runner.summary_file.read_bytes()
    assert len(raw) <= t.SUMMARY_LIMIT, f"{len(raw):,} bytes"
    lines = [line for line in raw.decode("utf-8").splitlines() if line.strip()]
    assert t.REST_IN_FILE in lines, "the fixed line is missing"
    after = lines[lines.index(t.REST_IN_FILE) + 1:]
    assert not [line for line in after if line.startswith("|")], "rows of a list follow the cut"
    assert all(line.rstrip().endswith("|") for line in lines if line.startswith("|")), "a list was cut inside a row"


def test_pr_66_a_summary_under_the_limit_is_not_cut(scene: s.Scene) -> None:
    done = scene.run()
    assert t.REST_IN_FILE not in done.summary and len(done.summary.encode("utf-8")) < 20_000


def test_pr_66_each_list_shows_at_most_40_items_and_counts_the_rest(scene: s.Scene) -> None:
    many = [f"scenario-{i:03d}" for i in range(55)]
    scene.backend.scenarios = list(many)
    scene.lay({name: "not_seen" if i else "reached" for i, name in enumerate(many)})
    scene.verdict("worse", False, scenarios=many[:1], all_moved=True)
    done = scene.run()
    shown = {name for name in many if name in parts(done.summary)["2"]}
    assert 1 <= len(shown) <= 40, f"{len(shown)} of the 54 scenarios not run are listed"
    assert re.search(r"\b1[45]\b", parts(done.summary)["2"]), "the rest are not counted"


@pytest.mark.parametrize("how", ["fork", "no_baseline", "over_cap", "no_estimate", "not_paired", "stopped_cap", "no_key", "reaches_none", "failed_job"])
def test_pr_66_the_summary_is_written_for_every_ending_from_starting_on(scene: s.Scene, how: str) -> None:
    if how == "reaches_none":
        scene.lay({name: "not_seen" for name in ALL})
    elif how == "failed_job":
        scene.backend.statuses = ["failed"]
        scene.backend.ending["log"] = ["Queued.", "Prove's sweep stopped with an error. Its error line: error: PLANTED-LAST-LOG-LINE"]
    else:
        REFUSALS[how](scene)
    done = scene.run()
    assert t.note("starting") in descriptions(done)
    assert done.summary.lstrip().startswith("## poisson / cs-agents")
    assert final(done)["description"] in flat(done.summary), "the summary's first block is not the ending's line"
    if how == "failed_job":
        assert "PLANTED-LAST-LOG-LINE" in done.summary, "the job's last log line is in the run's summary"
    if how in ("no_baseline",):
        assert t.BASELINE_COMMAND in done.summary


# ---------------------------------------------------------------- PR.67

BASE = {"manifest.json", "comparison.json", "check.json", "runs/before.json", "runs/after.json", "rows/before.jsonl", "rows/after.jsonl",
        "pairs.jsonl", "where.json", "downstream.json", "summary.md"}
MANIFEST = ["schema", "made_at", "lab_version", "contract", "system", "comparison", "status", "pr", "run", "started_by", "text", "files"]


def test_pr_67_a_finished_checks_result_folder_holds_exactly_5_3s_files(scene: s.Scene) -> None:
    done = scene.run()
    files = done.files()
    name = list(scene.backend.jobs)[0]
    before, after = scene.backend._names(name)
    broke = [r for r in scene.backend._rows(name, after) if r["outcome"] != "resolved"]
    twins = [r for r in scene.backend._rows(name, before) if (r["scenario"], r["seed"]) in {(x["scenario"], x["seed"]) for x in broke}]
    assert len(broke) == 1 and len(twins) == 1
    spans = {f"spans/{r['id']}.json" for r in broke + twins}
    assert set(files) == BASE | spans, sorted(set(files) ^ (BASE | spans))
    assert sorted(p.name for p in done.result.iterdir()) == ["cs-agents"]


def test_pr_67_the_manifest(scene: s.Scene) -> None:
    done = scene.run()
    manifest = done.manifest()
    import poisson_labs

    assert sorted(manifest) == sorted(MANIFEST)
    assert manifest["schema"] == "poisson.result_file/1" and manifest["contract"] == "1.1" and manifest["lab_version"] == poisson_labs.__version__
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", manifest["made_at"])
    assert manifest["system"] == {"slug": "cs-agents", "name": "cs-agents"}
    assert manifest["comparison"] == list(scene.backend.jobs)[0]
    assert manifest["status"] == {"state": "failure", "description": final(done)["description"], "reason": None}
    assert manifest["run"] == {"event": "pull_request", "id": scene.runner.run_id, "attempt": 1}
    assert manifest["started_by"] == "action" and manifest["text"] is False


@pytest.mark.git
def test_pr_67_the_manifests_pr_has_local_products_keys(scene: s.Scene) -> None:
    """The manifest's `pr` is `{number, branch, commit, base_branch, base_commit, merge_base}`."""
    done = scene.run()
    r = scene.runner
    assert done.manifest()["pr"] == {"number": 7, "branch": s.BRANCH, "commit": scene.head, "base_branch": "main", "base_commit": r.main,
                                     "merge_base": s.git(r.ws, "merge-base", r.main, scene.head)}


def test_pr_67_every_file_but_the_manifest_is_listed_with_its_true_digest(scene: s.Scene) -> None:
    done = scene.run()
    files = done.files()
    listed = {entry["path"]: entry for entry in done.manifest()["files"]}
    assert set(listed) == set(files) - {"manifest.json"}
    for path, entry in listed.items():
        assert sorted(entry) == ["bytes", "path", "sha256"]
        assert entry["sha256"] == hashlib.sha256(files[path]).hexdigest() and entry["bytes"] == len(files[path]), path


def test_pr_67_each_tool_document_is_the_servers_bytes(scene: s.Scene) -> None:
    done = scene.run()
    files = done.files()
    name = list(scene.backend.jobs)[0]
    before, after = scene.backend._names(name)
    runs = scene.backend._runs(name)
    assert files["comparison.json"] == b.dumps(scene.backend.comparison(name)).encode("utf-8")
    assert files["check.json"] == b.dumps({"schema": "poisson.api.check/1", "check": scene.backend.check, "fail_on": scene.backend.fail_on}).encode("utf-8")
    assert files["runs/before.json"] == b.dumps(runs[before]).encode("utf-8") and files["runs/after.json"] == b.dumps(runs[after]).encode("utf-8")
    assert b'"0.1684"' not in files["comparison.json"] and b"0.1684" in files["comparison.json"], "Prove's number was written again"
    where = json.loads(files["where.json"])
    assert where["before"]["where"]["schema"] == "poisson-trace.where/1" and where["compare"]["schema"] == "poisson-trace.compare/1"


def test_pr_67_the_rows_and_the_pairs_one_a_line(scene: s.Scene) -> None:
    done = scene.run()
    files = done.files()
    for side in ("before", "after"):
        rows = [json.loads(line) for line in files[f"rows/{side}.jsonl"].decode("utf-8").splitlines()]
        assert len(rows) == 9
        for row in rows:
            assert {"seed", "outcome", "ended_at", "tools_called", "rule", "error_type"} <= set(row), sorted(row)
    pairs = [json.loads(line) for line in files["pairs.jsonl"].decode("utf-8").splitlines()]
    assert len(pairs) == 9 and all(pair["before"] and pair["after"] and {"scenario", "seed"} <= set(pair) for pair in pairs)


def test_pr_67_the_downstream_answer_is_brief_and_holds_no_citation_and_no_path(scene: s.Scene) -> None:
    spoilt(scene, whole=False, files=2)
    done = scene.run()
    raw = done.files()["downstream.json"].decode("utf-8")
    doc = json.loads(raw)
    assert "PLANTED-PATH" not in raw and "agent/app.py:12" not in raw and "agent/tools.py" not in raw
    assert '"map"' not in raw.replace(" ", "")[:400] and not _has_key(doc, "map") and not _has_key(doc, "walk"), "not the brief form"
    told = f7_words.expected_words(scene.backend.envelope)
    assert told["headline"] in raw
    assert str(scene.runner.ws) not in raw


def _has_key(value: Any, key: str) -> bool:
    if isinstance(value, dict):
        return key in value and isinstance(value[key], dict) and "schema" in value[key] or any(_has_key(v, key) for v in value.values())
    if isinstance(value, list):
        return any(_has_key(v, key) for v in value)
    return False


def test_pr_67_a_baselines_result_has_no_pull_request(scene: s.Scene) -> None:
    scene.runner.dispatch("baseline")
    done = scene.run()
    manifest = done.manifest()
    assert manifest["pr"] is None and manifest["comparison"] is None
    assert manifest["run"]["event"] == "workflow_dispatch" and manifest["status"]["state"] == "success"


# ---------------------------------------------------------------- PR.68

def everything(scene: s.Scene, done: s.Done) -> dict[str, bytes | str]:
    """Everything a run left: the result folder, every status, the summary, what it printed, and
    every file under the runner's homes and temp folder."""
    out: dict[str, bytes | str] = {f"result/{name}": data for name, data in done.files().items()}
    out.update({name: data for name, data in scene.runner.everything_written(done).items() if not name.startswith("runner-temp/poisson-result/")})
    out["statuses"] = json.dumps([r["body"] for r in scene.github.calls("status")])
    out["output"] = done.out
    return out


def secrets(scene: s.Scene) -> dict[str, str]:
    return {**s.planted(), "the server's token": scene.backend.token, "the runner's home": str(scene.runner.home),
            "the user's home": str(scene.runner.user_home), "the workspace": str(scene.runner.ws)}


def test_pr_68_none_of_the_planted_strings_is_in_anything_a_run_leaves(scene: s.Scene) -> None:
    scene.backend.text = True
    done = scene.run()
    assert final(done)["description"].startswith("worse: ")
    left = everything(scene, done)
    for what, text in {**secrets(scene), "a prompt": b.MARK_PROMPT, "an output": b.MARK_OUTPUT, "an error's message": b.MARK_ERROR}.items():
        if len(text) < 6:
            continue
        assert s.holding(left, text) == [], f"{what} is in {s.holding(left, text)}"
    assert not [name for name in done.files() if name.startswith("content/")]
    assert done.manifest()["text"] is False
    assert scene.backend.of("O40") == [], "captured text was asked for with the setting off"


@pytest.mark.git
def test_pr_68_with_text_turned_on_in_the_base_copy_the_prompt_and_the_output_are_in_content_and_nowhere_else(scenes: Any) -> None:
    scene = scenes(workflow=s.workflow_text(text="yes"))
    scene.backend.text = True
    done = scene.run()
    left = everything(scene, done)
    content = [name for name in left if name.startswith("result/content/")]
    assert content, "no content file was written with POISSON_RESULT_TEXT yes"
    for what, text in (("a prompt", b.MARK_PROMPT), ("an output", b.MARK_OUTPUT)):
        found = s.holding(left, text)
        assert found and set(found) <= set(content), f"{what} is in {sorted(set(found) - set(content))}"
    for what, text in {**secrets(scene), "an error's message": b.MARK_ERROR}.items():
        if len(text) >= 6:
            assert s.holding(left, text) == [], f"{what} is in {s.holding(left, text)}"
    assert done.manifest()["text"] is True
    listed = {entry["path"] for entry in done.manifest()["files"]}
    assert {name.removeprefix("result/") for name in content} <= listed
    last = [line for line in done.summary.splitlines() if line.strip()][-1]
    assert "prompts and outputs" in last, f"the summary's last line does not say the file holds text: {last!r}"


def test_pr_68_text_in_the_process_and_not_in_the_base_copy_writes_no_content(scene: s.Scene) -> None:
    scene.backend.text = True
    done = scene.run(env={"POISSON_RESULT_TEXT": "yes"})
    assert not [name for name in done.files() if name.startswith("content/")] and done.manifest()["text"] is False
    assert s.holding(everything(scene, done), b.MARK_PROMPT) == []


@pytest.mark.parametrize("how", ["status_fails", "run_unknown", "server_refuses", "job_failed"])
def test_pr_68_no_token_and_no_key_is_echoed_when_something_fails(scene: s.Scene, how: str) -> None:
    if how == "status_fails":
        scene.github.fail_statuses = 99
    elif how == "run_unknown":
        scene.github.run = None
    elif how == "server_refuses":
        scene.backend.fail["O8"] = (401, "bad_token", None, "The token is not this server's.", None)
    else:
        scene.backend.statuses = ["failed"]
    done = scene.run(timeout=180)
    left = everything(scene, done)
    for what, text in secrets(scene).items():
        if len(text) >= 6:
            assert s.holding(left, text) == [], f"{what} is in {s.holding(left, text)}"


def test_pr_68_a_ran_lines_paths_are_not_the_runners(scene: s.Scene) -> None:
    """F7's `ran` line holds this machine's folders; the result file writes them relative to the
    system's folder."""
    done = scene.run()
    assert str(scene.runner.ws) in scene.backend.of("O19")[0].json.get("head", "") + json.dumps(scene.backend.systems), "the scene no longer plants the folder"
    for name, data in done.files().items():
        assert str(scene.runner.ws).encode() not in data, f"{name} holds the runner's folder"
        assert not re.search(rb"--(setup|layer|store)[ =]/", data), f"{name} holds an absolute path in a command"


# ---------------------------------------------------------------- PR.69

@pytest.mark.parametrize(("how", "reason", "extra"), [
    ("no_baseline", "no_baseline", {"downstream.json"}), ("fork", "fork", set()), ("over_cap", "over_cap", {"downstream.json"}),
    ("no_estimate", "no_estimate", {"downstream.json"}), ("no_key", "no_key", {"downstream.json"}),
    ("reaches_none", "reaches_none", {"downstream.json"}),
])
def test_pr_69_a_no_verdict_ending_writes_a_manifest_its_summary_and_no_comparison(scene: s.Scene, how: str, reason: str, extra: set[str]) -> None:
    if how == "reaches_none":
        scene.lay({name: "not_seen" for name in ALL})
    else:
        REFUSALS[how](scene)
    done = scene.run()
    files = done.files()
    assert set(files) == {"manifest.json", "summary.md"} | extra, sorted(files)
    manifest = done.manifest()
    assert manifest["status"] == {"state": final(done)["state"], "description": final(done)["description"], "reason": reason}
    assert manifest["comparison"] is None
    assert {entry["path"] for entry in manifest["files"]} == set(files) - {"manifest.json"}
    assert files["summary.md"].decode("utf-8").strip() == done.summary.strip()


def test_pr_69_not_paired_keeps_the_comparison_it_made(scene: s.Scene) -> None:
    REFUSALS["not_paired"](scene)
    done = scene.run()
    manifest = done.manifest()
    assert manifest["status"]["reason"] == "not_paired" and manifest["comparison"] == list(scene.backend.jobs)[0]
    assert "comparison.json" in done.files()


def test_pr_69_the_check_that_broke_writes_a_result_too(scene: s.Scene) -> None:
    scene.backend.statuses = ["failed"]
    done = scene.run()
    manifest = done.manifest()
    assert manifest["status"]["state"] == "error" and manifest["comparison"] is None and "summary.md" in done.files()


# ---------------------------------------------------------------- PR.73 (lane N)

def test_pr_73_a_run_connects_to_nothing_but_loopback(scene: s.Scene) -> None:
    done = scene.run()
    hosts = set(scene.runner.hosts())
    assert hosts and hosts <= {"127.0.0.1", "::1", "localhost"}, hosts
    assert done.code == 0 and "no connection beyond loopback" not in done.out


def test_pr_73_the_run_asks_the_server_for_nothing_of_the_cloud(scene: s.Scene) -> None:
    (scene.runner.home / "cloud.token").write_text("PLANTED-CLOUD-TOKEN\n", encoding="utf-8")
    done = scene.run(env={"POISSON_TOKEN": "PLANTED-CLOUD-TOKEN", "POISSON_CLOUD_URL": "http://127.0.0.1:9"})
    assert [seen.call.id for seen in scene.backend.requests if seen.call is not None and seen.call.id in b.NEVER] == []
    assert [seen for seen in scene.backend.requests if seen.call is None] == [], "a path that is no open call was asked"
    assert not [seen for seen in scene.backend.requests if seen.call is not None and seen.call.state != "open"], "a cloud call was made"
    assert "PLANTED-CLOUD-TOKEN" not in json.dumps([r["headers"] for r in scene.github.requests]) + done.out


@pytest.mark.unit
def test_pr_73_the_two_modules_hold_no_cloud_address_and_import_no_http_package_but_the_standard_librarys() -> None:
    import poisson_labs

    root = Path(os.path.dirname(poisson_labs.__file__))
    sources = list((root / "github").rglob("*")) + [root / "result_file.py"] + list((root / "result_file").rglob("*"))
    sources = [p for p in sources if p.is_file() and p.suffix != ".pyc"]
    assert any(p.suffix == ".py" for p in sources)
    for file in sources:
        text = file.read_text(encoding="utf-8", errors="replace")
        assert not re.search(r"^\s*(import|from)\s+(requests|httpx|aiohttp|urllib3|pycurl|httplib2|websockets|grpc|boto3)\b", text, re.M), file.name
        assert not re.search(r"https?://(?!127\.0\.0\.1|localhost|docs\.github\.com|github\.com)[A-Za-z0-9.-]*poisson", text, re.I), f"a Poisson address in {file.name}"
        assert not re.search(r"/api/v1/(results|pull-requests|projects|gates)\b|ci-runs|poisson-ci-verdict", text), f"a cloud call in {file.name}"
        assert not re.search(r"\b(gh|curl)\b\s+(api|-[sXH])", text), file.name


@pytest.mark.unit
def test_pr_73_report_returns_none_and_makes_no_call(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import poisson_labs.github as module

    folder = tmp_path / "poisson-result" / "cs-agents"
    folder.mkdir(parents=True)
    (folder / "manifest.json").write_text(json.dumps({"schema": "poisson.result_file/1", "files": []}), encoding="utf-8")
    before = s.tree(tmp_path)

    def refuse(*a: Any, **k: Any) -> Any:
        raise AssertionError("report() opened a socket")

    monkeypatch.setattr(socket, "socket", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    monkeypatch.setenv("POISSON_TOKEN", "PLANTED-CLOUD-TOKEN")
    assert module.report(folder) is None
    assert module.report(tmp_path / "poisson-result") is None
    assert module.report(tmp_path / "no-such-folder") is None
    assert s.tree(tmp_path) == before, "report() wrote a file"
