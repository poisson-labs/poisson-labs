"""F7.1 to F7.9: how the lab calls DWN1."""

from __future__ import annotations

import os
import shutil
import socket
from pathlib import Path
from typing import Any

import pytest

import f7_cases as cases
import f7_support as s
import f7_words as words
from f7_world import ACCEPTED, NOW, STAND_IN, World, lines, today_world, wide, wide_world, write

ARGUMENTS = (
    "setup", "map_file", "ask", "environment", "home", "repos", "layer", "core_changed_at",
    "min_runs", "as_of",
)  # fmt: skip


def same_folder(one: Any, other: Any) -> bool:
    return os.path.realpath(os.fspath(one)) == os.path.realpath(os.fspath(other))


# --- F7.1 -------------------------------------------------------------------------------------------


@pytest.mark.parametrize("name", sorted(cases.ANSWERS))
def test_f7_1_the_envelope_is_dwn1s_text_for_the_arguments_passed(name: str, root: Path) -> None:
    case = cases.ANSWERS[name](root)
    result = s.answered(case.ask())
    passed = s.SPY.calls[-1]
    again = s.dwn().to_json(s.SPY.real_downstream(**passed))
    assert result.envelope == again
    assert s.dwn().from_json(result.envelope).id == s.doc_of(result)["id"]


def test_f7_1_the_envelope_is_not_parsed_and_written_again(root: Path) -> None:
    """DWN1 writes one line, ASCII with escapes, `, ` and `: ` between things. An answer that
    holds a name outside ASCII comes back with those bytes, not another writer's."""
    result = s.answered(cases.files_a_name_that_is_not_ascii(root).ask())
    assert "caf\\u00e9 notes.md" in result.envelope
    assert "\n" not in result.envelope
    assert result.envelope.startswith('{"schema": "poisson.downstream/1", "id": "')
    for key in ("receipt", "walk", "map"):
        assert f', "{key}": {{"schema": ' in result.envelope


# --- F7.2 -------------------------------------------------------------------------------------------


@pytest.mark.parametrize("kind", ["node", "files", "working_tree", "pull_request"])
def test_f7_2_the_arguments_are_exactly_the_table_of_section_5(kind: str, root: Path) -> None:
    world, others = cases.registered(root)
    asked = {
        "node": s.node("billing", "config"),
        "files": s.files("agent/tools.py", ("billing-service", "app/core.py")),
        "working_tree": s.working_tree(),
        "pull_request": s.pull_request(repo="billing-service", base="main", head="main"),
    }[kind]
    s.answered(s.ask(world, asked))
    assert len(s.SPY.calls) == 1
    call = s.SPY.calls[0]
    assert sorted(call) == sorted(ARGUMENTS)
    assert os.fspath(call["setup"]) == str(world.setup)
    assert call["map_file"] is None
    assert call["ask"] == s.dwn_ask(asked, world)
    assert call["environment"] == "local"
    assert call["home"] == "helpdesk"
    assert sorted(call["repos"]) == sorted(others)
    for repo, folder in call["repos"].items():
        assert os.path.isabs(os.fspath(folder)) and same_folder(folder, others[repo])
    assert call["layer"] is None
    assert call["core_changed_at"] is None
    assert call["min_runs"] == 30 and call["min_runs"] is not True
    assert call["as_of"] == ACCEPTED


def test_f7_2_with_no_record_home_is_none_repos_are_empty_and_as_of_is_1970(root: Path) -> None:
    world, _ = wide_world(root)
    result = s.answered(s.ask(world, s.node("billing")))
    call = s.SPY.calls[0]
    assert call["home"] is None
    assert dict(call["repos"]) == {}
    assert call["as_of"] == STAND_IN
    assert call["as_of"] != NOW
    assert s.doc_of(result)["asked"]["as_of"] == "1970-01-01T00:00:00Z"


def test_f7_2_with_a_record_that_was_never_accepted_as_of_is_1970(root: Path) -> None:
    world, others = wide_world(root)
    s.register(world, here="helpdesk", repos=others, accept=False)
    s.answered(s.ask(world, s.node("billing")))
    call = s.SPY.calls[0]
    assert call["home"] == "helpdesk"
    assert call["as_of"] == STAND_IN


def test_f7_2_the_answer_itself_says_local_30_and_the_accept_time(root: Path) -> None:
    result = s.answered(cases.node_no_runs(root).ask())
    asked = s.doc_of(result)["asked"]
    assert asked["environment"] == "local"
    assert asked["min_runs"] == 30
    assert asked["as_of"] == "2026-11-20T09:30:00Z"
    assert asked["declaration_from"] == "file"
    assert asked["home"] == "helpdesk" and asked["home_from"] == "home"
    assert s.doc_of(result)["map"]["environment"] == "local"


# --- F7.3 -------------------------------------------------------------------------------------------


def test_f7_3_a_relative_file_is_read_against_the_project_folder(root: Path) -> None:
    world, _ = cases.registered(root)
    s.answered(s.ask(world, s.files("agent/tools.py")))
    (path,) = s.SPY.calls[0]["ask"].paths
    assert os.path.isabs(path)
    assert os.path.normpath(path) == str(world.home / "agent" / "tools.py")


def test_f7_3_a_project_folder_below_the_setup_file_is_the_folder_paths_are_read_against(root: Path) -> None:
    world, _ = cases.registered(root)
    s.answered(s.ask(world, s.files("tools.py"), project=world.home / "agent"))
    (path,) = s.SPY.calls[0]["ask"].paths
    assert os.path.normpath(path) == str(world.home / "agent" / "tools.py")


def test_f7_3_from_another_checkouts_folder_the_answer_is_the_same_bytes(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    world, others = cases.registered(root)
    elsewhere = others["billing-service"]
    write(elsewhere / "agent" / "tools.py", lines(3))
    monkeypatch.chdir(root)
    first = s.answered(s.ask(world, s.files("agent/tools.py")))
    monkeypatch.chdir(elsewhere)
    second = s.answered(s.ask(world, s.files("agent/tools.py")))
    assert first.envelope == second.envelope
    assert first.ran == second.ran
    assert [one["node"] for one in s.doc_of(second)["walk"]["changed"]] == ["agent:helpdesk"]


def test_f7_3_no_relative_path_reaches_dwn1(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    world, others = cases.registered(root)
    monkeypatch.chdir(others["orders-service"])
    absolute = str(others["billing-service"] / "app" / "core.py")
    s.answered(s.ask(world, s.files("agent/tools.py", "./poisson.toml", "new/not-there.py", absolute)))
    paths = s.SPY.calls[0]["ask"].paths
    assert len(paths) == 4
    assert all(os.path.isabs(path) for path in paths)
    assert paths[3] == absolute
    assert all(os.path.normpath(path).startswith(str(world.home) + os.sep) for path in paths[:3])


# --- F7.4 -------------------------------------------------------------------------------------------


def test_f7_4_a_pair_reaches_dwn1_as_a_pair(root: Path) -> None:
    world, _ = cases.registered(root)
    s.answered(s.ask(world, s.files(("billing-service", "app/core.py"), "agent/tools.py", ("nowhere", "not/on/disk.py"))))
    asked = s.SPY.calls[0]["ask"]
    assert tuple(tuple(pair) for pair in asked.repo_paths) == (
        ("billing-service", "app/core.py"),
        ("nowhere", "not/on/disk.py"),
    )
    assert len(asked.paths) == 1


def test_f7_4_a_pair_is_answered_the_same_with_the_repo_absent_from_the_machine(root: Path) -> None:
    world, others = wide_world(root)
    s.register(world, here="helpdesk")
    asked = s.files(("billing-service", "app/core.py"))
    with_it = s.answered(s.ask(world, asked))
    shutil.rmtree(others["billing-service"])
    without = s.answered(s.ask(world, asked))
    assert with_it.envelope == without.envelope
    doc = s.doc_of(without)
    assert [one["node"] for one in doc["walk"]["changed"]] == ["service:billing"]
    assert doc["counts"]["files"] == {"given": 1, "placed": 1, "repo_unknown": 0}
    assert s.words_of(with_it) == s.words_of(without)


def test_f7_4_a_registered_repo_that_has_gone_changes_nothing_of_a_pairs_answer(root: Path) -> None:
    world, others = cases.registered(root)
    asked = s.files(("billing-service", "app/core.py"))
    with_it = s.answered(s.ask(world, asked))
    shutil.rmtree(others["billing-service"])
    without = s.answered(s.ask(world, asked))
    assert with_it.envelope == without.envelope


# --- F7.5 -------------------------------------------------------------------------------------------

WRONG_QUESTIONS: dict[str, tuple[dict[str, Any], str, str]] = {
    # a field of another kind of question
    "node with since": ({"ask": "node", "node": "billing", "since": "main"}, "wrong_field", "since"),
    "node with files": ({"ask": "node", "node": "billing", "files": ("a.py",)}, "wrong_field", "files"),
    "node with base": ({"ask": "node", "node": "billing", "base": "main"}, "wrong_field", "base"),
    "node with head": ({"ask": "node", "node": "billing", "head": "main"}, "wrong_field", "head"),
    "node with repo": ({"ask": "node", "node": "billing", "repo": "billing-service"}, "wrong_field", "repo"),
    "files with since": ({"ask": "files", "files": ("a.py",), "since": "main"}, "wrong_field", "since"),
    "files with node": ({"ask": "files", "files": ("a.py",), "node": "billing"}, "wrong_field", "node"),
    "files with change_kind": ({"ask": "files", "files": ("a.py",), "change_kind": "config"}, "wrong_field", "change_kind"),
    "files with repo": ({"ask": "files", "files": ("a.py",), "repo": "billing-service"}, "wrong_field", "repo"),
    "working_tree with node": ({"ask": "working_tree", "node": "billing"}, "wrong_field", "node"),
    "working_tree with files": ({"ask": "working_tree", "files": ("a.py",)}, "wrong_field", "files"),
    "working_tree with base": ({"ask": "working_tree", "base": "main"}, "wrong_field", "base"),
    "working_tree with head": ({"ask": "working_tree", "head": "main"}, "wrong_field", "head"),
    "pull_request with since": ({"ask": "pull_request", "since": "main"}, "wrong_field", "since"),
    "pull_request with node": ({"ask": "pull_request", "node": "billing"}, "wrong_field", "node"),
    "pull_request with files": ({"ask": "pull_request", "files": ("a.py",)}, "wrong_field", "files"),
    # a required field that is missing
    "node with no name": ({"ask": "node"}, "missing_field", "node"),
    "files with no file": ({"ask": "files"}, "missing_field", "files"),
    # an ask outside the four
    "ask everything": ({"ask": "everything", "node": "billing"}, "bad_value", "ask"),
    "ask empty": ({"ask": ""}, "bad_value", "ask"),
    "ask in capitals": ({"ask": "NODE", "node": "billing"}, "bad_value", "ask"),
    "ask diff": ({"ask": "diff"}, "bad_value", "ask"),
}


@pytest.mark.parametrize("name", sorted(WRONG_QUESTIONS))
def test_f7_5_a_wrong_question_is_a_bad_request_and_dwn1_is_not_called(name: str, root: Path) -> None:
    given, reason, key = WRONG_QUESTIONS[name]
    world, _ = cases.registered(root)
    result = s.refused(s.ask(world, s.question(**given)))
    assert s.SPY.calls == []
    assert result.error == "bad_request"
    assert result.reason == reason
    assert result.sentence == words.fill(words.BAD_REQUEST[reason], key=key)
    assert (result.next, result.library, result.ran) == (None, None, None)


def test_f7_5_a_question_has_eight_fields_and_takes_no_other(root: Path) -> None:
    lab = s.lab()
    fields = {
        "ask": "node", "node": "billing", "change_kind": None, "files": (), "since": None,
        "base": None, "head": None, "repo": None,
    }  # fmt: skip
    assert tuple(lab.Question(**fields).__dataclass_fields__) == s.QUESTION_FIELDS
    with pytest.raises(TypeError):
        lab.Question(**fields, brief=True)
    with pytest.raises(TypeError):
        lab.Question(**fields, path="agent/tools.py")
    for missing in fields:
        with pytest.raises(TypeError):
            lab.Question(**{key: value for key, value in fields.items() if key != missing})
    assert s.SPY.calls == []


BAD_VALUES: dict[str, tuple[dict[str, Any], str]] = {
    "a change kind outside the record's": ({"ask": "node", "node": "billing", "change_kind": "banana"}, "change_kind"),
    "since begins with a dash": ({"ask": "working_tree", "since": "--output=x"}, "since"),
    "since is empty": ({"ask": "working_tree", "since": ""}, "since"),
    "base holds a line break": ({"ask": "pull_request", "base": "main\nx"}, "base"),
    "head begins with a dash": ({"ask": "pull_request", "head": "-x"}, "head"),
    "a repo name in capitals": ({"ask": "pull_request", "repo": "Billing Service"}, "repo"),
    "a pair whose repo breaks the name rule": ({"ask": "files", "files": (("Billing", "a.py"),)}, "files"),
    "a pair whose path climbs out": ({"ask": "files", "files": (("billing-service", "../a.py"),)}, "files"),
    "a pair whose path is absolute": ({"ask": "files", "files": (("billing-service", "/a.py"),)}, "files"),
    "an entry that is neither a path nor a pair": ({"ask": "files", "files": (("a", "b", "c"),)}, "files"),
    "an entry that is a number": ({"ask": "files", "files": (7,)}, "files"),
}


@pytest.mark.parametrize("name", sorted(BAD_VALUES))
def test_f7_5_a_value_the_question_cannot_take_is_a_bad_request_never_an_error_raised(name: str, root: Path) -> None:
    given, key = BAD_VALUES[name]
    world, _ = cases.registered(root)
    result = s.refused(s.ask(world, s.question(**given)))
    assert result.error == "bad_request"
    assert result.reason == "bad_value"
    assert result.sentence == words.fill(words.BAD_REQUEST["bad_value"], key=key)
    assert (result.next, result.library) == (None, None)


def test_f7_5_one_call_asks_one_question(root: Path) -> None:
    world, _ = cases.registered(root)
    for asked in (s.node("billing"), s.files("agent/tools.py"), s.working_tree()):
        s.SPY.reset()
        s.answered(s.ask(world, asked))
        assert len(s.SPY.calls) == 1


# --- F7.6 -------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "name",
    ["Billing", " billing", "billing ", "BILLING", "billng", "billing\n", "bïllïng", "bill ing", "'billing'", "-billing"],
)
def test_f7_6_a_nodes_name_reaches_dwn1_as_given_and_nothing_is_matched_by_likeness(name: str, root: Path) -> None:
    world, _ = cases.registered(root)
    result = s.answered(s.ask(world, s.node(name)))
    (call,) = s.SPY.calls
    assert call["ask"] == s.dwn().AskNode(name=name, change_kind=None)
    doc = s.doc_of(result)
    assert doc["asked"]["name"] == name
    assert doc["counts"]["changed"] == 0 and doc["counts"]["not_on_map"] == 1
    assert result.words.headline == words.HEADLINES["H3"]
    assert s.lists_of(result)["not_on_map"] == words.expected_lists(doc)["not_on_map"]


def test_f7_6_a_name_that_is_also_a_file_is_still_asked_as_a_name(root: Path) -> None:
    world, _ = cases.registered(root)
    result = s.answered(s.ask(world, s.node("agent/tools.py")))
    assert s.SPY.asks() == ["AskNode"]
    assert result.words.headline == words.HEADLINES["H3"]


def test_f7_6_a_file_named_like_a_part_is_still_asked_as_a_file(root: Path) -> None:
    world, _ = cases.registered(root)
    result = s.answered(s.ask(world, s.files("billing")))
    assert s.SPY.asks() == ["AskFiles"]
    assert [one["node"] for one in s.doc_of(result)["walk"]["changed"]] == ["agent:helpdesk"]


@pytest.mark.parametrize("name", ["refused_repo_unknown", "refused_repo_unknown_pull_request", "refused_base_unknown"])
def test_f7_6_a_refused_question_is_never_asked_again_as_another_kind(
    name: str, root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    builder, who, reason, _ = cases.REFUSALS[name]
    case = builder(root, monkeypatch)
    result = s.refused(case.ask())
    assert result.error == "refused" and result.reason == reason
    kind = type(s.dwn_ask(case.question, case.world)).__name__
    assert s.SPY.asks() == [kind]


# --- F7.7 -------------------------------------------------------------------------------------------


def test_f7_7_the_setup_file_the_caller_gives_is_the_one_used(root: Path) -> None:
    world = World(root)
    world.make_home(wide())
    other = write(world.home / "config" / "poisson.toml", wide(system="elsewhere", agent_repo="elsewhere"))
    assert s.lab().find_setup(project=str(world.home), setup=str(other)) == other
    s.answered(s.lab().answer(project=str(world.home), setup=str(other), question=s.node("billing"), now=NOW))
    assert os.fspath(s.SPY.calls[0]["setup"]) == str(other)


def test_f7_7_with_none_given_it_is_poisson_toml_in_the_project_folder(root: Path) -> None:
    world, _ = wide_world(root)
    assert s.lab().find_setup(project=str(world.home), setup=None) == world.setup


def test_f7_7_or_the_nearest_one_above_up_to_the_top_of_the_checkout(root: Path) -> None:
    world, _ = wide_world(root)
    deep = world.home / "agent" / "deep" / "deeper"
    deep.mkdir(parents=True)
    assert s.lab().find_setup(project=str(deep), setup=None) == world.setup
    nearer = write(world.home / "agent" / "poisson.toml", wide())
    assert s.lab().find_setup(project=str(deep), setup=None) == nearer
    s.answered(s.lab().answer(project=str(deep), setup=None, question=s.node("billing"), now=NOW))
    assert os.fspath(s.SPY.calls[0]["setup"]) == str(nearer)


def test_f7_7_a_setup_file_above_the_top_of_the_checkout_is_never_taken(root: Path) -> None:
    world = World(root)
    world.make_home(wide())
    world.setup.rename(world.machine / "poisson.toml")
    assert s.lab().find_setup(project=str(world.home / "agent"), setup=None) is None
    assert s.lab().find_setup(project=str(world.home), setup=None) is None


def test_f7_7_with_no_checkout_only_the_project_folder_is_looked_in(root: Path) -> None:
    plain = root / "plain"
    write(plain / "poisson.toml", wide())
    (plain / "below").mkdir()
    assert s.lab().find_setup(project=str(plain), setup=None) == plain / "poisson.toml"
    assert s.lab().find_setup(project=str(plain / "below"), setup=None) is None


@pytest.mark.parametrize("kind", ["node", "files", "working_tree", "pull_request"])
def test_f7_7_with_no_setup_file_the_result_is_not_here_and_dwn1_is_not_called(kind: str, root: Path) -> None:
    world = World(root)
    from f7_world import AGENT_FILES, checkout

    checkout(world.home, AGENT_FILES)
    asked = {
        "node": s.node("billing"),
        "files": s.files("agent/tools.py"),
        "working_tree": s.working_tree(),
        "pull_request": s.pull_request(),
    }[kind]
    result = s.refused(s.ask(world, asked))
    assert s.SPY.calls == []
    assert (result.error, result.reason) == ("not_here", "no_setup")
    assert (result.sentence, result.next) == words.REFUSALS[("lab", "no_setup")]
    assert (result.library, result.ran) == (None, None)


def test_f7_7_a_setup_path_the_caller_gives_that_names_no_file_is_dwn1s_refusal(root: Path) -> None:
    world, _ = cases.registered(root)
    missing = world.home / "config" / "poisson.toml"
    result = s.refused(s.lab().answer(project=str(world.home), setup=str(missing), question=s.node("billing"), now=NOW))
    assert (result.error, result.reason) == ("refused", "not_found")
    assert (result.sentence, result.next) == words.REFUSALS[("SetupError", "not_found")]
    assert os.fspath(s.SPY.calls[-1]["setup"]) == str(missing)
    assert result.ran is not None and s.run_ran(result.ran, root) == (s.ran_code(3), "")


def test_f7_7_the_record_and_the_runs_file_sit_beside_a_setup_file_in_a_subfolder(root: Path) -> None:
    world = World(root)
    world.make_home(wide())
    setup = world.home / "config" / "poisson.toml"
    setup.parent.mkdir()
    world.setup.rename(setup)
    lab = s.lab()
    lab.write_registration(str(setup), here="helpdesk", repos={}, accept=True, now=ACCEPTED)
    lab.write_runs(str(setup), core_changed_at=None, runs=s.run_facts("refund_request", 2, ["quote_refund"]))
    assert (setup.parent / ".poisson" / "lab" / "registration.json").is_file()
    assert (setup.parent / ".poisson" / "upstream" / "layer.json").is_file()
    assert not (world.home / ".poisson").exists()
    s.SPY.reset()
    s.answered(lab.answer(project=str(world.home), setup=str(setup), question=s.node("billing"), now=NOW))
    call = s.SPY.calls[-1]
    assert call["home"] == "helpdesk" and call["as_of"] == ACCEPTED
    assert os.fspath(call["layer"]) == str(setup.parent / ".poisson" / "upstream" / "layer.json")


def test_f7_7_a_project_folder_that_is_not_absolute_is_the_callers_mistake(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    world, _ = cases.registered(root)
    monkeypatch.chdir(world.home.parent)
    with pytest.raises((ValueError, TypeError)):
        s.lab().answer(project="helpdesk", setup=None, question=s.node("billing"), now=NOW)
    assert s.SPY.calls == []


# --- F7.8 -------------------------------------------------------------------------------------------


@pytest.mark.parametrize("name", sorted(cases.ANSWERS))
def test_f7_8_a_question_makes_changes_and_removes_nothing_anywhere(name: str, root: Path, system_tmp: Path) -> None:
    case = cases.ANSWERS[name](root)
    setup_before = case.world.setup.read_bytes()
    before = s.tree(root)
    with s.watch() as seen:
        s.answered(case.ask())
    assert seen.changes() == []
    assert s.tree(root) == before
    assert list(system_tmp.iterdir()) == []
    assert case.world.setup.read_bytes() == setup_before


@pytest.mark.parametrize("name", sorted(cases.REFUSALS))
def test_f7_8_a_refused_question_makes_changes_and_removes_nothing_either(
    name: str, root: Path, system_tmp: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case = cases.REFUSALS[name][0](root, monkeypatch)
    before = s.tree(root)
    with s.watch() as seen:
        s.refused(case.ask())
    assert seen.changes() == []
    assert s.tree(root) == before
    assert list(system_tmp.iterdir()) == []


def test_f7_8_no_function_of_the_module_changes_poisson_toml(root: Path) -> None:
    """Flag F11 too: the lab reads the setup file and never writes it, whatever keys it holds."""
    extra = '\n[capture]\ninstrument = "openai"\n\n[depends.billing.versions.config]\nfrom = "setup"\nfiles = ["config/rates.toml"]\nread = "hash"\n'
    world, others = wide_world(root, extra=extra)
    before = world.setup.read_bytes()
    stamp = world.setup.stat().st_mtime_ns
    lab = s.lab()
    lab.find_setup(project=str(world.home), setup=None)
    lab.read_registration(str(world.setup))
    s.register(world, here="helpdesk", repos=others)
    lab.read_registration(str(world.setup))
    cases.usual_runs(world)
    for asked in (s.node("billing"), s.files("poisson.toml"), s.working_tree()):
        result = s.answered(s.ask(world, asked))
        lab.send_record(result)
    s.register(world, accept=True, now=NOW)
    assert world.setup.read_bytes() == before
    assert world.setup.stat().st_mtime_ns == stamp
    assert s.doc_of(result)["declared"]["service:billing"] == ["billing-service:app/routes.py:4"]


# --- F7.9 -------------------------------------------------------------------------------------------


@pytest.fixture
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*args: Any, **kwargs: Any) -> Any:
        raise OSError("the network is not there in a test")

    class NoSocket:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            refuse()

    monkeypatch.setattr(socket, "socket", NoSocket)
    for name in ("create_connection", "create_server", "getaddrinfo", "gethostbyname", "gethostbyaddr", "socketpair"):
        monkeypatch.setattr(socket, name, refuse)


@pytest.mark.parametrize("name", sorted(cases.ANSWERS))
def test_f7_9_with_the_network_made_to_raise_every_question_works(name: str, root: Path, no_network: None) -> None:
    case = cases.ANSWERS[name](root)
    with s.watch() as seen:
        result = s.answered(case.ask())
    assert seen.network == []
    assert s.words_of(result) == words.expected_words(s.doc_of(result), setup_changed=case.setup_changed)


@pytest.mark.parametrize("name", sorted(cases.ANSWERS))
def test_f7_9_the_module_starts_no_program_of_its_own(name: str, root: Path) -> None:
    case = cases.ANSWERS[name](root)
    with s.watch() as seen:
        s.answered(case.ask())
    assert all(by_dwn1 for _, by_dwn1 in seen.programs), seen.programs
    assert all(os.path.basename(program) == "git" for program, _ in seen.programs)
    reads_git = case.question.ask in ("working_tree", "pull_request") or case.world.runs_file.exists()
    assert bool(seen.programs) == reads_git


def test_f7_9_the_writers_start_no_program_and_open_no_connection(root: Path, no_network: None) -> None:
    world, others = wide_world(root)
    with s.watch() as seen:
        s.register(world, here="helpdesk", repos=others)
        cases.usual_runs(world)
        s.lab().read_registration(str(world.setup))
        s.lab().find_setup(project=str(world.home), setup=None)
    assert seen.programs == [] and seen.network == []
