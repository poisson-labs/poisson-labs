"""F7.23 to F7.30: the words."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest

import f7_cases as cases
import f7_support as s
import f7_words as words
from f7_world import ACCEPTED, NOW, World, at, checkout, commit_all, git, lines, wide, write

ALL = sorted(cases.ANSWERS)

#: Every line's about word, in the order the lines come, `layer_empty` included.
ABOUTS = (
    "repo_not_described", "unplaced", "not_looked_at_not_known", "not_looked_at_not_a_checkout",
    "not_looked_at_other_repo",
    "not_on_map_no_match", "not_on_map_other_environment", "core", "reached", "not_seen",
    "unknown_no_runs", "unknown_too_few_runs", "unknown_stale", "unknown_not_observed",
    "unknown_undeclared_tool", "unknown_stale_map", "unknown_dead_end", "unknown_unmatched_path",
    "status_dead_end", "status_pending_only", "status_no_path", "unmatched_in_described",
    "layer_none", "layer_read", "layer_empty", "layer_in_map", "core_time_unknown", "core_time_now",
    "since_home_only", "base_default", "declaration_changed", "setup_changed", "setup_not_accepted",
)  # fmt: skip


def expected(result: Any, case: cases.Case) -> dict[str, Any]:
    return words.expected_words(s.doc_of(result), setup_changed=case.setup_changed)


# --- F7.23 ------------------------------------------------------------------------------------------


def test_f7_23_the_fixture_holds_one_sentence_for_every_about_word_and_every_refusal() -> None:
    assert tuple(words.LINES) == ABOUTS
    assert len(set(ABOUTS)) == len(ABOUTS) == 33
    assert tuple(words.HEADLINES) == ("H1", "H2", "H3", "H4_working_tree", "H4_pull_request", "H5", "H5_no_part", "H6")
    assert len(words.REFUSALS) == 22
    assert sorted(why for who, why in words.REFUSALS if who == "lab") == sorted(s.lab().LAB_REASONS)
    assert tuple(s.lab().LAB_REASONS) == words.LAB_REASONS
    for name, sentence in words.every_template().items():
        assert sentence.isascii() and "\n" not in sentence, name
        assert sentence == sentence.strip() and "  " not in sentence, name
        assert sentence.endswith("."), name


@pytest.mark.parametrize("name", ALL)
def test_f7_23_every_sentence_of_an_answer_is_one_of_the_templates_with_its_slots_filled(name: str, root: Path) -> None:
    case = cases.ANSWERS[name](root)
    result = s.answered(case.ask())
    assert any(words.pattern(text).fullmatch(result.words.headline) for text in words.HEADLINES.values())
    for line in result.words.lines:
        assert line.about in words.LINES, f"{line.about} is not a known about word"
        sentence, then = words.LINES[line.about]
        assert words.pattern(sentence).fullmatch(line.sentence), line.sentence
        assert line.next == then
        assert line.sentence.isascii() and "\n" not in line.sentence
    assert s.abouts(result) == sorted(set(s.abouts(result)), key=ABOUTS.index), "an about word twice, or out of order"
    assert s.words_of(result) == expected(result, case)


@pytest.mark.parametrize("name", sorted(cases.REFUSALS))
def test_f7_23_every_sentence_of_a_refusal_is_the_fixed_one(name: str, root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    builder, who, reason, _ = cases.REFUSALS[name]
    result = s.refused(builder(root, monkeypatch).ask())
    assert (result.error, result.reason) == ("refused", reason)
    assert (result.sentence, result.next) == words.REFUSALS[(who, reason)]


def test_f7_23_between_them_the_cases_say_every_sentence_that_can_occur_at_stage_1(root: Path) -> None:
    """A check on the tests themselves: no headline and no line goes unsaid by the cases."""
    said: set[str] = set()
    rows: set[str] = set()
    for number, name in enumerate(ALL):
        case = cases.ANSWERS[name](root / f"case-{number}")
        result = s.answered(case.ask())
        said.update(s.abouts(result))
        rows.add(words.headline_of(s.doc_of(result))[0])
    assert said == set(ABOUTS) - set(words.NOT_AT_STAGE_1)
    assert rows == {"H1", "H2", "H3", "H4", "H5", "H6"}


# --- F7.24 the marker test --------------------------------------------------------------------------

M = s.MARKER


def marked_world(root: Path) -> tuple[World, dict[str, Path]]:
    """The wide system with the marker as every name the declaration holds, in file names, in
    the tools the runs called, in a branch's name and in where the checkouts are."""
    world = World(root / f"{M} place")
    names = {
        "system": f"{M}-desk",
        "agent_repo": f"{M}-agent",
        "billing_repo": f"{M}-billing",
        "orders_repo": f"{M}-orders",
        "platform_repo": f"{M}-platform",
        "island_repo": f"{M}-island",
        "library_repo": f"{M}-library",
        "billing_tool": f"{M}_quote",
        "orders_tool": f"{M}_order",
        "own_tool": f"{M}_faq",
        "ledger_tool": f"{M}_post",
        "recall_tool": f"{M}_recall",
        "model_alias": f"{M}-model",
        "scenarios": (f"{M}_refund", f"{M}_lookup", f"{M}_talk"),
    }
    files = {
        f"agent/{M} tools.py": lines(12),
        "agent/tools.py": lines(12),
        "agent/agents.py": lines(6),
        "agent/prompts.py": lines(4),
        "agent/memory.py": lines(4),
    }
    world.home = world.machine / f"{M}-folder"
    world.make_home(wide(**names), files=files)
    others = {
        names["billing_repo"]: checkout(world.folder(f"{M}-b"), {"app/routes.py": lines(8), f"app/{M}.py": lines(2)}),
        names["orders_repo"]: checkout(world.folder(f"{M}-o"), {"app/routes.py": lines(8)}),
        names["platform_repo"]: checkout(world.folder(f"{M}-p"), {f"docs/{M}.md": "made up\n", "services/ledger/app.py": lines(2)}),
    }
    s.register(world, here=names["agent_repo"], repos=others)
    s.write_runs(
        world,
        s.run_facts(f"{M}_refund", 30, [f"{M}_quote"])
        + s.run_facts(f"{M}_lookup", 30, [f"{M}_ghost"])
        + s.run_facts(f"{M}_talk", 4, [f"{M}_faq"]),
    )
    return world, others


def marked_questions(world: World, others: dict[str, Path]) -> dict[str, Any]:
    billing = others[f"{M}-billing"]
    return {
        "a part by a marked name": s.node(f"{M}_quote"),
        "the agent by its marked name": s.node(f"{M}-desk"),
        "a marked name that is not on the map": s.node(f"{M} is not there"),
        "a marked file of the agent's": s.files(f"agent/{M} tools.py"),
        "marked files placed, unmatched and unplaced": s.files(
            str(billing / "app" / f"{M}.py"),
            (f"{M}-platform", f"docs/{M}.md"),
            (f"{M}-nowhere", f"src/{M}.py"),
            str(world.root / f"{M}-outside" / f"{M}.txt"),
        ),
        "the working tree": s.working_tree(),
        "a pull request on a marked branch": s.pull_request(repo=f"{M}-billing", base="main", head=f"{M}-feature"),
        "refused: a marked commit name": s.working_tree(since=f"{M}-no-such-commit"),
        "refused: a marked branch with no base": s.pull_request(repo=f"{M}-billing", head=f"{M}-feature"),
        "refused: a marked repo that is not known": s.pull_request(repo=f"{M}-island", base="main"),
    }


MARKED = [
    "a part by a marked name", "the agent by its marked name", "a marked name that is not on the map",
    "a marked file of the agent's", "marked files placed, unmatched and unplaced", "the working tree",
    "a pull request on a marked branch", "refused: a marked commit name",
    "refused: a marked branch with no base", "refused: a marked repo that is not known",
]  # fmt: skip


@pytest.mark.parametrize("which", MARKED)
def test_f7_24_no_marker_is_in_any_sentence_or_next(which: str, root: Path) -> None:
    world, others = marked_world(root)
    billing = others[f"{M}-billing"]
    cases.branch_with_edit(billing, f"{M}-feature", f"app/{M}.py")
    write(billing / f"{M} untracked.py", "x\n")
    write(others[f"{M}-platform"] / "docs" / f"{M} new.md", "x\n")
    result = s.ask(world, marked_questions(world, others)[which])
    if which.startswith("refused"):
        result = s.refused(result)
        assert result.error == "refused"
        assert s.marked(result.ran), "the fixture planted no marker where one must be"
    else:
        result = s.answered(result)
        assert s.marked(result.envelope) and s.marked(result.ran), "the fixture planted no marker"
        assert not s.marked(result.receipt)
        assert not s.marked(s.lab().send_record(result).decode("utf-8"))
    for sentence in s.sentences(result):
        assert not s.marked(sentence), sentence


def test_f7_24_a_file_name_with_quotes_spaces_and_a_line_break_is_in_no_sentence(root: Path) -> None:
    world, others = cases.registered(root)
    odd = f"docs/{M} it's \"odd\"\n name.md"
    result = s.answered(s.ask(world, s.files(("platform", odd), f"agent/{M} $(touch x) `y`.py")))
    for sentence in s.sentences(result):
        assert not s.marked(sentence) and "\n" not in sentence
    assert [item["path"] for item in s.lists_of(result)["unmatched_paths"]["items"]] == [f"platform:{odd}"]
    assert s.run_ran(result.ran, root) == (0, result.envelope + "\n")


def test_f7_24_a_refusals_library_line_is_data_and_its_sentence_holds_none_of_it(root: Path) -> None:
    world, _ = cases.registered(root)
    line = f"{M} said the library, naming the repo {M}-billing"

    def refuse(call: dict[str, Any]) -> Any:
        raise s.dwn().RepoError("git_failed", line)

    s.SPY.force = refuse
    result = s.refused(s.ask(world, s.working_tree()))
    assert result.library == line
    assert (result.sentence, result.next) == words.REFUSALS[("RepoError", "git_failed")]


# --- F7.25 ------------------------------------------------------------------------------------------


def reasons_of(error: type) -> set[str]:
    """The reason words an error of DWN1's carries, as its own text lists them."""
    found = set(re.findall(r"`([a-z_]+)`", error.__doc__ or ""))
    assert found, f"{error.__name__} no longer lists its reasons"
    return found


def test_f7_25_every_closed_word_dwn1_can_return_has_a_sentence() -> None:
    import poisson_graph.map as sysmap

    d = s.dwn()
    assert tuple(sysmap.OUTCOMES) == ("reached", "not_seen", "unknown")
    assert {"reached", "not_seen"} <= set(words.LINES)
    assert {about[len("unknown_"):] for about in words.LINES if about.startswith("unknown_")} == set(sysmap.UNKNOWN_REASONS)
    assert len(sysmap.UNKNOWN_REASONS) == 8
    assert {about[len("status_"):] for about in words.LINES if about.startswith("status_")} | {"connected"} == set(sysmap.STATUSES)
    assert len(sysmap.STATUSES) == 4
    assert {about[len("not_on_map_"):] for about in words.LINES if about.startswith("not_on_map_")} == set(sysmap.NOT_ON_MAP)
    assert len(sysmap.NOT_ON_MAP) == 2
    assert {about[len("not_looked_at_"):] for about in words.LINES if about.startswith("not_looked_at_")} | {"not_asked"} == set(d.NOT_LOOKED_AT)
    assert len(d.NOT_LOOKED_AT) == 4
    assert {f"layer_{state}" for state in d.LAYER_STATES} <= set(words.LINES)
    assert len(d.LAYER_STATES) == 3
    assert "unplaced" in words.LINES
    for error in (d.SetupError, d.RepoError, d.LayerError):
        held = {why for who, why in words.REFUSALS if who == error.__name__}
        assert held == reasons_of(error), error.__name__
    assert {"invalid_map", "newer_format"} <= set(words.LAB_REASONS)
    assert tuple(d.ASKS) == tuple(s.lab().ASKS) == ("node", "files", "working_tree", "pull_request")
    kinds = tuple(one for one in sysmap.NODE_KINDS if one != "scenario")
    assert kinds == tuple(key for key, _, _ in words.KINDS)


def test_f7_25_the_reason_an_unplaced_file_carries_is_the_one_the_line_is_for(root: Path) -> None:
    result = s.answered(cases.files_one_unplaced(root).ask())
    assert {one["reason"] for one in s.doc_of(result)["asked"]["unplaced"]} == {"repo_unknown"}
    assert s.line(result, "unplaced").sentence == words.fill(words.LINES["unplaced"][0], n=1)


def every_refusal() -> list[tuple[str, str]]:
    return sorted((who, why) for who, why in words.REFUSALS if who != "lab")


@pytest.mark.parametrize("who,why", every_refusal())
def test_f7_25_every_reason_of_every_error_gets_its_sentence(who: str, why: str, root: Path) -> None:
    world, _ = cases.registered(root)
    error = getattr(s.dwn(), who)

    def refuse(call: dict[str, Any]) -> Any:
        raise error(why, "one plain line from the library")

    s.SPY.force = refuse
    for asked in (s.node("billing"), s.working_tree()):
        result = s.refused(s.ask(world, asked))
        assert (result.error, result.reason) == ("refused", why)
        assert (result.sentence, result.next) == words.REFUSALS[(who, why)]
        assert result.library == "one plain line from the library"


def test_f7_25_a_scenario_not_known_for_a_link_out_of_date_has_its_sentence(root: Path) -> None:
    world, _ = cases.registered(root)
    s.write_runs(world, s.run_facts("refund_request", 30, ["get_order"]))
    real = s.SPY.real_downstream

    def stale(call: dict[str, Any]) -> Any:
        answer = real(**call)
        if not isinstance(call["ask"], s.dwn().AskNode):
            return answer
        return s.with_a_stale_link(answer, {"billing-service": [("app/routes.py", NOW)], "helpdesk": [("agent/tools.py", NOW)]})

    s.SPY.force = stale
    result = s.answered(s.ask(world, s.node("billing")))
    doc = s.doc_of(result)
    assert doc["counts"]["scenarios"]["unknown_by_reason"]["stale_map"] == 1
    line = s.line(result, "unknown_stale_map")
    assert line.sentence == "1 scenario: not known. A link on the path is marked out of date."
    assert s.words_of(result) == words.expected_words(doc)


def test_f7_25_a_change_that_names_another_environment_has_its_sentence(root: Path) -> None:
    world, _ = cases.registered(root)
    real = s.SPY.real_downstream
    s.SPY.force = lambda call: s.naming_another_environment(real(**call))
    result = s.answered(s.ask(world, s.node("billing")))
    doc = s.doc_of(result)
    assert [one["reason"] for one in doc["walk"]["not_on_map"]] == ["other_environment"]
    line = s.line(result, "not_on_map_other_environment")
    assert line.sentence == "1 change names another environment than this map's."
    assert result.words.headline == words.HEADLINES["H3"]
    assert s.words_of(result) == words.expected_words(doc)


def test_f7_25_run_counts_from_a_map_files_own_rows_have_their_sentence(root: Path) -> None:
    world, _ = cases.registered(root)
    real = s.SPY.real_downstream
    s.SPY.force = lambda call: s.with_rows_in_the_map(real(**call))
    result = s.answered(s.ask(world, s.node("billing")))
    doc = s.doc_of(result)
    assert doc["layer"]["state"] == "in_map"
    assert s.line(result, "layer_in_map").sentence == "Run counts come from the map file's own rows."
    assert "layer_none" not in s.abouts(result) and "layer_read" not in s.abouts(result)
    assert s.words_of(result) == words.expected_words(doc)


# --- F7.26 not known, never nothing -----------------------------------------------------------------

NOT_DESCRIBED = [
    "files_in_a_repo_not_described",
    "files_not_described_and_a_part_with_no_path",
    "files_not_described_and_a_connected_part",
    "files_todays_form_agents_own_code",
]


@pytest.mark.parametrize("name", NOT_DESCRIBED)
def test_f7_26_a_file_in_a_repo_the_setup_file_does_not_describe_is_not_known(name: str, root: Path) -> None:
    result = s.answered(cases.ANSWERS[name](root).ask())
    doc = s.doc_of(result)
    count = doc["counts"]["unmatched_no_node"]
    assert count > 0
    assert result.words.whole is False
    first = result.words.lines[0]
    assert first.about == "repo_not_described"
    assert first.sentence == words.fill(words.LINES["repo_not_described"][0], n=count)
    assert words.headline_of(doc)[0] in ("H2", "H5")
    assert any(words.pattern(words.HEADLINES[row]).fullmatch(result.words.headline) for row in ("H2", "H5", "H5_no_part"))
    assert not words.pattern(words.HEADLINES["H6"]).fullmatch(result.words.headline)
    assert "not known" in result.words.headline or "not known" in first.sentence
    assert [item["repo_described"] for item in s.lists_of(result)["unmatched_paths"]["items"] if not item["repo_described"]]


def test_f7_26_the_agents_own_code_under_todays_setup_file_reads_not_known_word_for_word(root: Path) -> None:
    result = s.answered(cases.files_todays_form_agents_own_code(root).ask())
    assert result.words.headline == (
        "What this file reaches is not known: 1 file changed in a repo that poisson.toml does not describe."
    )
    assert result.words.lines[0].sentence == (
        "What 1 file reaches is not known: it lies in a repo that poisson.toml does not describe."
    )
    assert result.words.whole is False
    assert s.lists_of(result)["unmatched_paths"]["items"] == [
        {"path": "helpdesk:agent/tools.py", "repo_described": False}
    ]


def test_f7_26_the_same_holds_for_the_working_tree_and_a_pull_request(root: Path) -> None:
    from f7_world import today_world

    world, others = today_world(root)
    s.register(world, here="helpdesk", repos=others)
    cases.branch_with_edit(world.home, "feature", "agent/tools.py")
    write(world.home / "agent" / "agents.py", "edited\n")
    write(world.home / "agent" / "prompts.py", "edited\n")
    tree = s.answered(s.ask(world, s.working_tree()))
    assert tree.words.headline == (
        "What the uncommitted changes reach is not known: 2 files changed in a repo that poisson.toml does not describe."
    )
    assert tree.words.lines[0].sentence == (
        "What 2 files reach is not known: they lie in a repo that poisson.toml does not describe."
    )
    pull = s.answered(s.ask(world, s.pull_request(base="main", head="feature")))
    assert pull.words.headline == (
        "What this pull request reaches is not known: 1 file changed in a repo that poisson.toml does not describe."
    )
    assert tree.words.whole is False and pull.words.whole is False
    assert s.abouts(tree)[0] == s.abouts(pull)[0] == "repo_not_described"


@pytest.mark.parametrize("name", ["files_one_unplaced", "files_three_unplaced", "files_one_unplaced_one_placed"])
def test_f7_26_a_file_that_could_not_be_placed_has_its_line_and_the_answer_is_not_whole(name: str, root: Path) -> None:
    result = s.answered(cases.ANSWERS[name](root).ask())
    count = s.doc_of(result)["counts"]["files"]["repo_unknown"]
    assert count > 0 and result.words.whole is False
    line = s.line(result, "unplaced")
    assert line.sentence == words.fill(words.LINES["unplaced"][0], n=count)
    assert line.next == "poisson mcp install --here NAME"
    assert len(s.lists_of(result)["unplaced"]["items"]) == count


@pytest.mark.parametrize(
    "name,about",
    [
        ("tree_nothing_changed_repos_not_known", "not_looked_at_not_known"),
        ("tree_one_repo_not_known", "not_looked_at_not_known"),
        ("tree_a_repo_inside_a_larger_repository", "not_looked_at_not_a_checkout"),
        ("pull_request_in_a_service", "not_looked_at_other_repo"),
        ("pull_request_no_file", "not_looked_at_other_repo"),
    ],
)
def test_f7_26_a_repo_not_looked_at_has_its_reasons_line_and_the_answer_is_not_whole(name: str, about: str, root: Path) -> None:
    result = s.answered(cases.ANSWERS[name](root).ask())
    doc = s.doc_of(result)
    left = [repo for repo in doc["asked"]["repos"] if not repo["looked_at"]]
    count = sum(1 for repo in left if repo["reason"] == about[len("not_looked_at_"):])
    assert count > 0 and result.words.whole is False
    line = s.line(result, about)
    assert (line.sentence, line.next) == (words.fill(words.LINES[about][0], n=count), words.LINES[about][1])
    assert s.lists_of(result)["not_looked_at"]["items"] == [
        {"repo": repo["repo"], "reason": repo["reason"]} for repo in left
    ]


@pytest.mark.parametrize("name", ALL)
def test_f7_26_whole_is_false_exactly_when_one_of_the_five_lines_is_there(name: str, root: Path) -> None:
    result = s.answered(cases.ANSWERS[name](root).ask())
    doc, said = s.doc_of(result), s.abouts(result)
    assert result.words.whole is (not any(about in words.NOT_WHOLE for about in said))
    counts = doc["counts"]
    assert ("repo_not_described" in said) is (counts["unmatched_no_node"] > 0)
    assert ("unplaced" in said) is (counts["files"]["repo_unknown"] > 0)
    if counts["unmatched_no_node"] > 0:
        assert said[0] == "repo_not_described" and result.words.whole is False
    if doc["asked"]["ask"] in ("working_tree", "pull_request"):
        for repo in doc["asked"]["repos"]:
            if not repo["looked_at"]:
                assert f"not_looked_at_{repo['reason']}" in said
    else:
        assert not any(about.startswith("not_looked_at_") for about in said)
    present = [about for about in said if about in words.NOT_WHOLE]
    assert said[: len(present)] == present, "a line that makes `whole` false does not come first"


# --- F7.27 ------------------------------------------------------------------------------------------


@pytest.mark.parametrize("name", ALL)
def test_f7_27_an_answer_not_known_or_not_whole_never_says_nothing(name: str, root: Path) -> None:
    result = s.answered(cases.ANSWERS[name](root).ask())
    doc = s.doc_of(result)
    some_unknown = any(row["outcome"] == "unknown" for row in doc["walk"]["scenarios"])
    if some_unknown or not result.words.whole:
        for sentence in s.sentences(result):
            for phrase in words.NEVER_NOTHING:
                assert phrase not in sentence, f"{phrase!r} in {sentence!r}"
    if words.headline_of(doc)[0] == "H5":
        counts = doc["counts"]["scenarios"]
        said = re.search(r"Of (\d+) scenarios?: (\d+) reached, (\d+) not seen in recorded runs, (\d+) not known\.$", result.words.headline)
        assert said is not None, result.words.headline
        assert tuple(int(n) for n in said.groups()) == (
            counts["total"], counts["reached"], counts["not_seen"], counts["unknown"],
        )  # fmt: skip


def test_f7_27_three_unknown_scenarios_are_three_not_known_and_never_reaches_no_scenario(root: Path) -> None:
    result = s.answered(cases.node_no_runs(root).ask())
    assert result.words.headline == (
        "This part reaches 1 tool. Of 3 scenarios: 0 reached, 0 not seen in recorded runs, 3 not known."
    )
    assert s.line(result, "unknown_no_runs").sentence == "3 scenarios: not known. No run has been recorded."
    assert s.line(result, "layer_none").sentence == (
        "No run has been recorded here, so how often a scenario reaches a part is not known."
    )


def test_f7_27_a_part_with_no_path_beside_unknown_scenarios_is_worded_without_the_word(root: Path) -> None:
    result = s.answered(cases.files_two_one_with_no_path(root).ask())
    assert s.doc_of(result)["counts"]["scenarios"]["unknown"] == 3
    assert s.line(result, "status_no_path").sentence == (
        "1 changed part is on the map, and no part of the agent depends on it."
    )
    assert result.words.headline.startswith("These 2 files reach 1 service and 1 tool. Of 3 scenarios: ")


# --- F7.28 ------------------------------------------------------------------------------------------


@pytest.mark.parametrize("name", ALL)
def test_f7_28_the_headline_is_the_first_row_that_holds_and_the_lines_come_in_the_specs_order(name: str, root: Path) -> None:
    case = cases.ANSWERS[name](root)
    result = s.answered(case.ask())
    doc = s.doc_of(result)
    row, headline = words.headline_of(doc)
    assert row == cases.HEADLINE_ROW[name], "the case no longer gives the row it was written for"
    assert result.words.headline == headline
    want = expected(result, case)
    assert s.abouts(result) == [line["about"] for line in want["lines"]]
    assert s.words_of(result) == want


HEADLINES_WORD_FOR_WORD = {
    "node_by_alias_core": "This part reaches 1 agent and 1 tool. Of 3 scenarios: 3 reached, 0 not seen in recorded runs, 0 not known.",
    "node_three_kinds_reached": "This part reaches 1 service, 1 channel and 1 tool. Of 3 scenarios: 0 reached, 0 not seen in recorded runs, 3 not known.",
    "node_a_tool_reaches_no_other_part": "This part reaches no other part. Of 3 scenarios: 0 reached, 0 not seen in recorded runs, 3 not known.",
    "node_not_on_map": "That name is not on the map.",
    "node_no_path": "This part changes 1 part of the map, and the map shows no path from it to the agent.",
    "runs_reached_not_seen_too_few": "This part reaches 1 tool. Of 3 scenarios: 1 reached, 1 not seen in recorded runs, 1 not known.",
    "files_one_relative_core": "This file reaches 1 tool. Of 3 scenarios: 3 reached, 0 not seen in recorded runs, 0 not known.",
    "files_one_unplaced": "What this file reaches is not known: it lies in no repo Poisson has been told about on this machine.",
    "files_three_unplaced": "What these files reach is not known: they lie in no repo Poisson has been told about on this machine.",
    "files_unmatched_in_a_described_repo": "This file changes no part of the map. Of 3 scenarios: 0 reached, 0 not seen in recorded runs, 3 not known.",
    "files_in_a_repo_not_described": "What these 2 files reach is not known: 2 files changed in a repo that poisson.toml does not describe.",
    "files_not_described_and_a_part_with_no_path": "What these 2 files reach is not known: 1 file changed in a repo that poisson.toml does not describe.",
    "files_not_described_and_a_connected_part": "These 2 files reach 1 tool. Of 3 scenarios: 0 reached, 0 not seen in recorded runs, 3 not known.",
    "tree_nothing_changed": "Nothing has changed in the repos Poisson read.",
    "tree_an_edit_in_a_service": "The uncommitted changes reach 1 tool. Of 3 scenarios: 0 reached, 0 not seen in recorded runs, 3 not known.",
    "tree_an_untracked_file_in_the_agents_repo": "The uncommitted changes reach 1 tool. Of 3 scenarios: 3 reached, 0 not seen in recorded runs, 0 not known.",
    "pull_request_in_a_service": "This pull request reaches 1 tool. Of 3 scenarios: 0 reached, 0 not seen in recorded runs, 3 not known.",
    "pull_request_no_file": "This pull request changes no file.",
}


@pytest.mark.parametrize("name", sorted(HEADLINES_WORD_FOR_WORD))
def test_f7_28_the_headline_word_for_word(name: str, root: Path) -> None:
    result = s.answered(cases.ANSWERS[name](root).ask())
    assert result.words.headline == HEADLINES_WORD_FOR_WORD[name]


LINES_WORD_FOR_WORD = {
    "runs_reached_not_seen_too_few": [
        ("reached", "1 scenario is reached."),
        ("not_seen", "1 scenario was not seen to reach this change, in 30 conversations recorded 2026-11-21. That is what those runs showed, and they may be of older code."),
        ("unknown_too_few_runs", "1 scenario: not known. Fewer than 30 recorded runs, and none reached."),
        ("layer_read", "Run counts come from 65 runs recorded between 2026-11-21T08:00:00Z and 2026-11-21T08:29:00Z. They are history, not runs of this change."),
        ("core_time_unknown", "When the agent last changed is not known, so no recorded run is treated as too old."),
    ],
    "runs_file_with_no_run": [
        ("unknown_no_runs", "3 scenarios: not known. No run has been recorded."),
        ("layer_empty", "The file of recorded runs holds no run, so how often a scenario reaches a part is not known."),
        ("core_time_unknown", "When the agent last changed is not known, so no recorded run is treated as too old."),
    ],
    "runs_not_observed": [
        ("reached", "1 scenario is reached."),
        ("unknown_not_observed", "2 scenarios: not known. The agent uses the changed part in a way recorded runs cannot show; a run records tool calls only."),
    ],
    "runs_dead_end": [
        ("unknown_too_few_runs", "1 scenario: not known. Fewer than 30 recorded runs, and none reached."),
        ("unknown_dead_end", "2 scenarios: not known. The change reaches a worker, and the map does not show what the worker writes."),
    ],
    "runs_undeclared_tool_and_a_time_in_the_file": [
        ("not_seen", "1 scenario was not seen to reach this change, in 30 conversations recorded 2026-11-21. That is what those runs showed, and they may be of older code."),
        ("unknown_no_runs", "1 scenario: not known. No run has been recorded."),
        ("unknown_undeclared_tool", "1 scenario: not known. Recorded runs called a tool the map places on no part."),
    ],
    "node_by_alias_core": [
        ("core", "The change is on every run's path, so every scenario is reached whether or not a run has been recorded."),
        ("reached", "3 scenarios are reached."),
    ],
    "node_dead_end": [
        ("status_dead_end", "1 changed part reaches a worker, and the map does not show what the worker writes."),
    ],
    "node_pending_only": [
        ("status_pending_only", "1 changed part waits on each user's own update before anything of the agent picks it up."),
    ],
    "node_not_on_map": [
        ("not_on_map_no_match", "1 name matches no part of the map. Nearest names are listed where there are any."),
    ],
    "files_unmatched_in_a_described_repo": [
        ("unknown_no_runs", "3 scenarios: not known. No run has been recorded."),
        ("unmatched_in_described", "1 changed file matches no part of the map. No nearest name is offered for a file."),
    ],
    "runs_unmatched_path": [
        ("unknown_too_few_runs", "1 scenario: not known. Fewer than 30 recorded runs, and none reached."),
        ("unknown_unmatched_path", "2 scenarios: not known. A changed file matches no part of the map."),
        ("unmatched_in_described", "1 changed file matches no part of the map. No nearest name is offered for a file."),
    ],
    "files_three_unplaced": [
        ("unplaced", "3 files could not be placed in any repo Poisson knows on this machine, so what they reach is not known."),
    ],
    "tree_nothing_changed_repos_not_known": [
        ("not_looked_at_not_known", "4 declared repos are not on this machine as far as Poisson has been told, so changes there were not seen."),
    ],
    "tree_one_repo_not_known": [
        ("not_looked_at_not_known", "1 declared repo is not on this machine as far as Poisson has been told, so changes there were not seen."),
    ],
    "tree_a_repo_inside_a_larger_repository": [
        ("not_looked_at_not_a_checkout", "1 repo is a folder inside a larger git repository, which Poisson does not read with git, so changes there were not seen. Ask about files there by name."),
    ],
    "tree_since_a_commit": [
        ("since_home_only", "Only the repo that holds poisson.toml was compared from the commit named. Every other repo shows uncommitted changes only."),
    ],
    "pull_request_in_a_service": [
        ("not_looked_at_other_repo", "A pull request covers one repo. 5 other repos were not looked at."),
    ],
    "pull_request_default_base": [
        ("base_default", "The base is the remote's default branch as this clone last recorded it. Nothing was fetched."),
    ],
    "pull_request_changes_the_declaration": [
        ("declaration_changed", "This change edits poisson.toml's own map tables. The answer uses the tables as they are at the pull request's head."),
    ],
    "files_the_setup_file_itself": [
        ("declaration_changed", "This change edits poisson.toml's own map tables. The answer uses the tables as they are on disk."),
    ],
    "runs_stale_after_an_uncommitted_core_edit": [
        ("unknown_stale", "1 scenario: not known. The recorded runs are from before the agent or a core part last changed."),
        ("core_time_now", "The agent or a core part has uncommitted changes, or that could not be checked, so runs recorded before now are not taken as proof of 'not seen'."),
    ],
}


@pytest.mark.parametrize("name", sorted(LINES_WORD_FOR_WORD))
def test_f7_28_the_lines_word_for_word(name: str, root: Path) -> None:
    result = s.answered(cases.ANSWERS[name](root).ask())
    for about, sentence in LINES_WORD_FOR_WORD[name]:
        assert s.line(result, about).sentence == sentence


def test_f7_28_a_working_tree_question_from_a_commit_in_one_repo_has_no_since_line(root: Path) -> None:
    world = World(root)
    world.make_home(wide())
    first = git(world.home, "rev-parse", "HEAD").strip()
    write(world.home / "agent" / "tools.py", lines(14))
    commit_all(world.home, "a second commit")
    s.register(world, here="helpdesk")
    result = s.answered(s.ask(world, s.working_tree(since=first)))
    assert s.doc_of(result)["counts"]["repos"]["looked_at"] == 1
    assert "since_home_only" not in s.abouts(result)


# --- F7.29 ------------------------------------------------------------------------------------------


@pytest.mark.parametrize("name", ["node_by_alias_core", "files_one_relative_core", "tree_an_untracked_file_in_the_agents_repo"])
def test_f7_29_a_scenario_reached_through_core_with_no_runs_has_no_run_count(name: str, root: Path) -> None:
    result = s.answered(cases.ANSWERS[name](root).ask())
    rows = s.doc_of(result)["walk"]["scenarios"]
    assert rows and all((row["reason"], row["runs"], row["reaching"]) == ("core", 0, 0) for row in rows)
    items = s.lists_of(result)["scenarios"]["items"]
    assert len(items) == len(rows)
    for item in items:
        assert (item["outcome"], item["reason"]) == ("reached", "core")
        assert item["runs"] is None and item["reaching"] is None
        assert tuple(item) == ("scenario", "outcome", "reason", "runs", "reaching")
    for sentence in s.sentences(result):
        assert not re.search(r"\b\d+ runs?\b", sentence), sentence
        assert not re.search(r"\b0 of 0\b", sentence), sentence
    assert "core" in s.abouts(result)


def test_f7_29_with_runs_recorded_the_count_is_the_walks(root: Path) -> None:
    result = s.answered(cases.runs_core_with_counts(root).ask())
    items = {item["scenario"]: item for item in s.lists_of(result)["scenarios"]["items"]}
    assert (items["refund_request"]["runs"], items["refund_request"]["reaching"]) == (30, 30)
    assert (items["small_talk"]["runs"], items["small_talk"]["reaching"]) == (5, 5)
    assert all(item["reason"] == "core" for item in items.values())


def test_f7_29_a_scenario_with_no_runs_that_is_not_core_keeps_its_zero(root: Path) -> None:
    result = s.answered(cases.node_no_runs(root).ask())
    for item in s.lists_of(result)["scenarios"]["items"]:
        assert (item["outcome"], item["reason"], item["runs"], item["reaching"]) == ("unknown", "no_runs", 0, 0)


# --- F7.30 ------------------------------------------------------------------------------------------

NEAREST_SENTENCES = (words.LINES["not_on_map_no_match"][0], words.LINES["unmatched_in_described"][0])


@pytest.mark.parametrize("name", ALL)
def test_f7_30_no_sentence_offers_a_nearest_name_for_a_file_or_speaks_of_an_edge(name: str, root: Path) -> None:
    result = s.answered(cases.ANSWERS[name](root).ask())
    for line in [None, *result.words.lines]:
        sentence = result.words.headline if line is None else line.sentence
        lower = sentence.lower()
        if "nearest" in lower:
            assert line is not None and any(words.pattern(text).fullmatch(sentence) for text in NEAREST_SENTENCES)
        for banned in ("only seen in runs", "stale", "out of date", "dashed", "dotted", "edge"):
            assert banned not in lower, sentence
    for item in s.lists_of(result)["unmatched_paths"]["items"]:
        assert tuple(item) == ("path", "repo_described")
    if s.doc_of(result)["asked"]["ask"] != "node":
        assert "not_on_map_no_match" not in s.abouts(result)
        assert s.lists_of(result)["not_on_map"]["items"] == []


def test_f7_30_a_nearest_name_is_listed_for_a_name_and_only_there(root: Path) -> None:
    result = s.answered(cases.node_not_on_map(root).ask())
    assert s.lists_of(result)["not_on_map"]["items"] == [{"name": "billng", "reason": "no_match", "nearest": ["billing"]}]
    assert "billing" not in " ".join(s.sentences(result))
