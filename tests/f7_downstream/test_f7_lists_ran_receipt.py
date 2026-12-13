"""F7.31 to F7.35: the lists, the `ran` line, what may leave, and the refusals."""

from __future__ import annotations

import ast
import importlib.util
import inspect
import os
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

import f7_cases as cases
import f7_support as s
import f7_words as words
from f7_world import NOW, World, checkout, lines, many, wide_world, write

ALL = sorted(cases.ANSWERS)

# --- F7.31 ------------------------------------------------------------------------------------------


@pytest.mark.parametrize("name", ALL)
def test_f7_31_every_list_is_worked_out_again_from_the_envelope(name: str, root: Path) -> None:
    result = s.answered(cases.ANSWERS[name](root).ask())
    assert tuple(f.name for f in result.lists.__dataclass_fields__.values()) == words.LIST_NAMES
    got = s.lists_of(result)
    assert got == words.expected_lists(s.doc_of(result))
    for held in got.values():
        assert len(held["items"]) <= 40 and held["left_out"] == 0


def many_world(root: Path, **declaration: Any) -> World:
    world = World(root)
    world.make_home(many(**declaration))
    s.register(world, here="helpdesk")
    return world


def capped(result: Any, name: str, total: int) -> None:
    doc = s.doc_of(result)
    every = words.every_item(doc)[name]
    assert len(every) == total, "the fixture does not give the count it was written for"
    held = s.lists_of(result)[name]
    assert held["items"] == every[:40], "not the first 40 in the walk's own order"
    assert held["left_out"] == total - 40
    assert s.lists_of(result) == words.expected_lists(doc)
    assert s.lab().LIST_CAP == 40 and s.lab().ITEM_STRING_CAP == 256


def test_f7_31_more_than_40_scenarios_are_capped_and_the_rest_counted(root: Path) -> None:
    world = many_world(root, services=2, scenarios=47)
    capped(s.answered(s.ask(world, s.node("svc-0"))), "scenarios", 47)


def test_f7_31_more_than_40_parts_reached_are_capped_and_the_rest_counted(root: Path) -> None:
    world = many_world(root, services=1, tools_each=45)
    result = s.answered(s.ask(world, s.node("svc-0")))
    capped(result, "reaches", 45)
    assert result.words.headline.startswith("This part reaches 45 tools. ")


def test_f7_31_more_than_40_changed_parts_and_where_they_are_declared(root: Path) -> None:
    world = many_world(root, services=44)
    result = s.answered(s.ask(world, s.files(*[(f"svc-{n}", "app/x.py") for n in range(44)])))
    capped(result, "changed", 44)
    capped(result, "declared", 44)
    assert result.words.headline.startswith("These 44 files reach 44 tools. ")


def test_f7_31_more_than_40_unmatched_paths(root: Path) -> None:
    world = many_world(root, services=1)
    result = s.answered(s.ask(world, s.files(*[("nowhere", f"src/file_{n:02}.py") for n in range(43)])))
    capped(result, "unmatched_paths", 43)
    assert result.words.lines[0].sentence == (
        "What 43 files reach is not known: they lie in a repo that poisson.toml does not describe."
    )


def test_f7_31_more_than_40_files_that_could_not_be_placed(root: Path) -> None:
    world = many_world(root, services=1)
    result = s.answered(s.ask(world, s.files(*[str(root / "elsewhere" / f"{n}.py") for n in range(42)])))
    capped(result, "unplaced", 42)
    assert [item["position"] for item in s.lists_of(result)["unplaced"]["items"]] == list(range(40))


def test_f7_31_more_than_40_repos_not_looked_at(root: Path) -> None:
    world = many_world(root, services=46)
    result = s.answered(s.ask(world, s.working_tree()))
    capped(result, "not_looked_at", 46)
    assert s.line(result, "not_looked_at_not_known").sentence.startswith("46 declared repos are not on this machine")


def test_f7_31_an_item_with_a_string_over_256_characters_is_left_out_and_counted(root: Path) -> None:
    world = many_world(root, services=3, long_cited=True)
    long_path = "docs/" + "x" * 252
    just_fits = "d/" + "y" * (256 - len("nowhere:d/"))
    asked = s.files(("svc-0", "app/a.py"), ("svc-1", "app/b.py"), ("nowhere", long_path), ("nowhere", just_fits), ("nowhere", "short.py"))
    result = s.answered(s.ask(world, asked))
    doc = s.doc_of(result)
    got = s.lists_of(result)
    assert len(f"nowhere:{long_path}") > 256 and len(f"nowhere:{just_fits}") == 256
    assert [item["path"] for item in got["unmatched_paths"]["items"]] == [f"nowhere:{just_fits}", "nowhere:short.py"]
    assert got["unmatched_paths"]["left_out"] == 1
    assert max(len(text) for text in doc["declared"]["service:svc-0"]) > 256
    assert [item["node"] for item in got["declared"]["items"]] == ["service:svc-1"]
    assert got["declared"]["left_out"] == 1
    assert [item["node"] for item in got["changed"]["items"]] == ["service:svc-0", "service:svc-1"]
    assert got == words.expected_lists(doc)
    assert f"nowhere:{long_path}" in doc["walk"]["input"]["unmatched_paths"], "everything is still in the envelope"
    for sentence in s.sentences(result):
        assert "xxxx" not in sentence and "yyyy" not in sentence


def test_f7_31_the_items_hold_exactly_the_keys_of_section_7_1(root: Path) -> None:
    result = s.answered(cases.files_two_one_with_no_path(root).ask())
    got = s.lists_of(result)
    assert got["changed"]["items"] == [
        {"node": "service:billing", "status": "connected"},
        {"node": "service:island", "status": "no_path"},
    ]
    assert got["reaches"]["items"] == [
        {"node": "service:reef", "kind": "service"},
        {"node": "tool:quote_refund", "kind": "tool"},
    ]
    assert got["declared"]["items"] == [
        {"node": "service:billing", "cited": ["billing-service:app/routes.py:4"]},
        {"node": "service:island", "cited": ["island-service:app/main.py:1"]},
    ]
    assert [tuple(item) for item in got["scenarios"]["items"]] == [("scenario", "outcome", "reason", "runs", "reaching")] * 3
    tree = s.answered(s.ask(cases.tree_one_repo_not_known(root / "second").world, s.working_tree()))
    assert s.lists_of(tree)["not_looked_at"]["items"] == [{"repo": "authlib", "reason": "not_known"}]


def test_f7_31_a_node_or_files_question_lists_no_repo_as_not_looked_at(root: Path) -> None:
    result = s.answered(cases.node_no_runs(root).ask())
    assert all(repo["reason"] == "not_asked" for repo in s.doc_of(result)["asked"]["repos"])
    assert s.lists_of(result)["not_looked_at"] == {"items": [], "left_out": 0}


# --- F7.32 ------------------------------------------------------------------------------------------


def moment(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def check_options(ran: str, call: dict[str, Any]) -> None:
    """Every path is absolute and every default is written out, against what was passed."""
    assert "\x00" not in ran
    found = s.options(ran)
    for name in ("--setup", "--environment", "--as-of", "--min-runs"):
        assert len(found.get(name, [])) == 1, f"{name} is not written out"
    assert found["--setup"] == [os.fspath(call["setup"])] and os.path.isabs(found["--setup"][0])
    assert found["--environment"] == ["local"]
    assert moment(found["--as-of"][0]) == call["as_of"]
    assert found["--min-runs"] == ["30"]
    assert ("--layer" in found) != ("--no-layer" in found), "one of --layer and --no-layer, never neither"
    if call["layer"] is None:
        assert "--no-layer" in found
    else:
        assert found["--layer"] == [os.fspath(call["layer"])] and os.path.isabs(found["--layer"][0])
    assert found.get("--here", []) == ([] if call["home"] is None else [call["home"]])
    repos = dict(entry.split("=", 1) for entry in found.get("--repo", []))
    assert repos == {name: os.fspath(folder) for name, folder in call["repos"].items()}
    assert all(os.path.isabs(folder) for folder in repos.values())
    if call["core_changed_at"] is None:
        assert "--core-changed-at" not in found
    else:
        assert moment(found["--core-changed-at"][0]) == call["core_changed_at"]
    assert "--map" not in found
    assert all(os.path.isabs(path) for path in found.get("--file", []))
    asked = call["ask"]
    d = s.dwn()
    if isinstance(asked, d.AskNode):
        assert found[""] == [asked.name]
        assert found.get("--kind", []) == ([] if asked.change_kind is None else [asked.change_kind])
    else:
        assert found[""] == []
    if isinstance(asked, d.AskFiles):
        assert found.get("--file", []) == list(asked.paths)
        assert found.get("--path", []) == [f"{repo}:{path}" for repo, path in asked.repo_paths]
    if isinstance(asked, d.AskWorkingTree):
        assert "--working-tree" in found
        assert found.get("--since", []) == ([] if asked.since is None else [asked.since])
    if isinstance(asked, d.AskPullRequest):
        assert "--pr" in found
        for option, value in (("--base", asked.base), ("--head", asked.head), ("--in", asked.repo)):
            assert found.get(option, []) == ([] if value is None else [value])


@pytest.mark.parametrize("name", ALL)
def test_f7_32_the_ran_line_prints_exactly_the_envelope_from_any_folder(name: str, root: Path) -> None:
    case = cases.ANSWERS[name](root)
    result = s.answered(case.ask())
    doc = s.doc_of(result)
    call = s.SPY.calls[-1]
    elsewhere = root / "somewhere else"
    elsewhere.mkdir()
    not_on_map = doc["asked"]["ask"] == "node" and doc["counts"]["not_on_map"] > 0
    for folder in (elsewhere, case.others.get("billing-service", root)):
        code, printed = s.run_ran(result.ran, folder)
        assert printed == result.envelope + "\n"
        assert code == s.ran_code(1 if not_on_map else 0)
    check_options(result.ran, call)


@pytest.mark.parametrize("name", sorted(cases.REFUSALS))
def test_f7_32_for_a_refusal_the_ran_line_exits_with_that_refusals_code(
    name: str, root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    builder, _, reason, code = cases.REFUSALS[name]
    case = builder(root, monkeypatch)
    result = s.refused(case.ask())
    assert result.reason == reason
    assert isinstance(result.ran, str)
    assert s.run_ran(result.ran, root) == (code, "")
    check_options(result.ran, s.SPY.calls[-1])


def test_f7_32_as_of_is_written_out_even_when_it_is_the_1970_stand_in(root: Path) -> None:
    result = s.answered(cases.node_not_accepted(root).ask())
    assert s.options(result.ran)["--as-of"] and moment(s.options(result.ran)["--as-of"][0]).year == 1970
    assert "--here" not in s.options(result.ran) and "--repo" not in s.options(result.ran)


def test_f7_32_the_time_passed_for_a_core_change_is_in_the_line_and_the_check_is_not(root: Path) -> None:
    case = cases.runs_stale_after_an_uncommitted_core_edit(root)
    result = s.answered(case.ask())
    found = s.options(result.ran)
    assert moment(found["--core-changed-at"][0]) == NOW
    assert found["--layer"] == [str(case.world.runs_file)]
    assert "--working-tree" not in found
    assert s.run_ran(result.ran, root) == (0, result.envelope + "\n")
    later = NOW.replace(year=2027)
    again = s.answered(s.ask(case.world, case.question, now=later))
    assert again.ran != result.ran and again.envelope != result.envelope
    assert moment(s.options(again.ran)["--core-changed-at"][0]) == later


def test_f7_32_the_same_question_asked_twice_gives_the_same_bytes_and_the_same_line(root: Path) -> None:
    case = cases.runs_reached_not_seen_too_few(root)
    first = s.answered(case.ask())
    second = s.answered(s.ask(case.world, case.question, now=NOW.replace(year=2030)))
    assert (first.envelope, first.ran, first.receipt) == (second.envelope, second.ran, second.receipt)
    assert s.words_of(first) == s.words_of(second) and s.lists_of(first) == s.lists_of(second)


@pytest.mark.parametrize(
    "name",
    ["-billing", "--working-tree", "bil ling", "it's", 'say "billing"', "two\nlines", "$(touch planted)", "`touch planted`", "a;b|c&d>e", "*", "~", ""],
)
def test_f7_32_a_name_is_quoted_so_the_line_is_one_command_that_asks_the_same(name: str, root: Path) -> None:
    world, _ = cases.registered(root)
    result = s.answered(s.ask(world, s.node(name)))
    assert s.run_ran(result.ran, root) == (s.ran_code(1), result.envelope + "\n")
    assert s.options(result.ran)[""] == [name]
    import subprocess

    shell = subprocess.run(
        ["/bin/sh", "-c", f"set -- {result.ran}; printf '%s\\0' \"$@\""], capture_output=True, cwd=root, check=True
    )
    assert shell.stdout.decode("utf-8").split("\x00")[:-1] == __import__("shlex").split(result.ran)
    assert not (root / "planted").exists()


def test_f7_32_file_names_with_spaces_quotes_and_a_line_break_are_quoted(root: Path) -> None:
    world, others = cases.registered(root)
    odd = others["billing-service"] / "app" / "it's a \"file\"\n name $(x).py"
    result = s.answered(s.ask(world, s.files(str(odd), ("platform", "docs/a b 'c'.md"), "agent/-dash first.py")))
    assert s.run_ran(result.ran, root / "machine") == (0, result.envelope + "\n")
    found = s.options(result.ran)
    assert found["--file"] == [str(odd), str(world.home / "agent" / "-dash first.py")]
    assert found["--path"] == ["platform:docs/a b 'c'.md"]


def test_f7_32_a_refusal_that_did_not_come_from_dwn1_has_no_ran_line(root: Path) -> None:
    world, _ = cases.registered(root)
    assert s.refused(s.ask(world, s.question("node"))).ran is None
    empty = World(root / "nothing-here")
    empty.home.mkdir(parents=True)
    assert s.refused(s.ask(empty, s.node("billing"))).ran is None


# --- F7.33 ------------------------------------------------------------------------------------------


@pytest.mark.parametrize("name", ALL)
def test_f7_33_the_receipt_is_the_envelopes_own_and_send_record_returns_exactly_it(name: str, root: Path) -> None:
    import poisson_graph.map as sysmap

    result = s.answered(cases.ANSWERS[name](root).ask())
    assert result.receipt == s.member(result.envelope, "receipt")
    answer = s.dwn().from_json(result.envelope)
    assert result.receipt == answer.receipt == sysmap.receipt(answer.walk, m=answer.map)
    assert result.receipt.startswith('{"schema": "poisson.walk_receipt/1", "id": "')
    sent = s.lab().send_record(result)
    assert isinstance(sent, bytes)
    assert sent == result.receipt.encode("utf-8")
    assert sent != result.envelope.encode("utf-8") and len(sent) < len(result.envelope)


def test_f7_33_the_receipt_holds_no_name_no_path_and_no_citation(root: Path) -> None:
    case = cases.files_two_one_with_no_path(root)
    result = s.answered(case.ask())
    sent = s.lab().send_record(result).decode("utf-8")
    for name in ("helpdesk", "billing", "island", "quote_refund", "refund_request", "routes.py", "app/", str(root), "gpt-4.1-mini", "local"):
        assert name not in sent, name
    assert "billing" in result.envelope and "routes.py" in result.envelope


def test_f7_33_a_refusal_has_no_receipt(root: Path) -> None:
    result = s.refused(cases.refused_repo_unknown(root, None).ask())
    assert not hasattr(result, "receipt") and not hasattr(result, "envelope")
    assert tuple(result.__dataclass_fields__) == ("error", "reason", "sentence", "next", "library", "ran")


# --- F7.34 ------------------------------------------------------------------------------------------

NETWORK_MODULES = {
    "socket", "socketserver", "ssl", "http", "urllib.request", "urllib.error", "urllib3", "requests",
    "httpx", "httpcore", "aiohttp", "websockets", "websocket", "httplib2", "pycurl", "grpc", "ftplib",
    "smtplib", "poplib", "imaplib", "telnetlib", "xmlrpc",
}  # fmt: skip


def own_files() -> list[Path]:
    """The source of `poisson_labs.downstream`: one file, or every file of the package."""
    spec = importlib.util.find_spec(s.LAB_MODULE)
    assert spec is not None and spec.origin is not None
    origin = Path(spec.origin)
    if spec.submodule_search_locations:
        return sorted(path for place in spec.submodule_search_locations for path in Path(place).rglob("*.py"))
    return [origin]


def imported(tree: ast.AST) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names.add(node.module)
            names.update(f"{node.module}.{alias.name}" for alias in node.names)
        elif isinstance(node, ast.Call) and getattr(node.func, "id", getattr(node.func, "attr", "")) in ("__import__", "import_module"):
            names.update(arg.value for arg in node.args if isinstance(arg, ast.Constant) and isinstance(arg.value, str))
    return names


def test_f7_34_the_module_imports_no_network_module_and_no_http_client() -> None:
    s.lab()
    for path in own_files():
        for name in imported(ast.parse(path.read_text(encoding="utf-8"))):
            for banned in NETWORK_MODULES:
                assert name != banned and not name.startswith(banned + "."), f"{path.name} imports {name}"


def test_f7_34_the_module_depends_only_on_poisson_graph_and_the_standard_library() -> None:
    import sys

    s.lab()
    allowed = ("poisson_graph", "poisson_labs")
    # The change library's two packages, since renamed: its core, now
    # `poisson_graph`, and its downstream package, now `poisson_graph.downstream`. Its git,
    # setup and otel packages were never allowed, and are not now that they sit under one name.
    def under(name: str, package: str) -> bool:
        return name == package or name.startswith(package + ".")

    others = ("poisson_graph.git", "poisson_graph.setup", "poisson_graph.otel")
    for path in own_files():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for name in imported(tree):
            top = name.split(".")[0]
            assert top in allowed or top in sys.stdlib_module_names, f"{path.name} imports {name}"
            assert not any(under(name, other) for other in others), f"{path.name} imports {name}"
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                top = node.module.split(".")[0]
                if top == "poisson_graph" and not under(node.module, "poisson_graph.downstream"):
                    assert node.module in ("poisson_graph", "poisson_graph.map"), node.module


def test_f7_34_only_send_record_is_for_sending() -> None:
    lab = s.lab()
    sending = ("send", "post", "upload", "transmit", "publish", "deliver")
    functions = {
        name: held
        for name, held in vars(lab).items()
        if inspect.isfunction(held) and not name.startswith("_") and held.__module__.startswith("poisson_labs")
    }
    assert {"answer", "send_record", "find_setup", "read_registration", "write_registration", "write_runs"} <= set(functions)
    for name, function in functions.items():
        if name == "send_record":
            continue
        assert not any(word in name.lower() for word in sending), f"{name} is named for sending"
        doc = (function.__doc__ or "").lower()
        assert "to be sent" not in doc and "for sending" not in doc and "a sender" not in doc, name
    signature = inspect.signature(lab.send_record)
    assert list(signature.parameters) == ["answered"]


def test_f7_34_the_public_names_are_the_ones_of_section_11() -> None:
    lab = s.lab()
    assert lab.ENVIRONMENT == "local"
    assert lab.MIN_RUNS == 30
    assert lab.LIST_CAP == 40
    assert lab.ITEM_STRING_CAP == 256
    assert lab.REGISTRATION_FORMAT == "poisson.lab.registration/1"
    assert tuple(lab.ASKS) == ("node", "files", "working_tree", "pull_request")
    assert tuple(lab.LAB_REASONS) == ("no_setup", "invalid_map", "newer_format", "lab_folder_not_own")
    shapes = {
        "Question": ("ask", "node", "change_kind", "files", "since", "base", "head", "repo"),
        "Line": ("about", "sentence", "next"),
        "Words": ("whole", "headline", "lines"),
        "Lists": words.LIST_NAMES,
        "Answered": ("envelope", "receipt", "words", "lists", "ran"),
        "Refused": ("error", "reason", "sentence", "next", "library", "ran"),
        "Registration": ("here", "repos", "setup_sha256", "accepted_at"),
        "RunFact": ("scenario", "at", "tools"),
    }
    for name, fields in shapes.items():
        held = getattr(lab, name)
        assert tuple(held.__dataclass_fields__) == fields, name
        assert held.__dataclass_params__.frozen, f"{name} is not frozen"
    with pytest.raises(TypeError):
        lab.Line("core", "a sentence", None)
    line = lab.Line(about="core", sentence="a sentence", next=None)
    with pytest.raises(Exception):
        line.sentence = "another"  # type: ignore[misc]
    for name, parameters in {
        "answer": ["project", "setup", "question", "now"],
        "send_record": ["answered"],
        "find_setup": ["project", "setup"],
        "read_registration": ["setup"],
        "write_registration": ["setup", "here", "repos", "accept", "now"],
        "write_runs": ["setup", "core_changed_at", "runs"],
    }.items():
        assert list(inspect.signature(getattr(lab, name)).parameters) == parameters, name


# --- F7.35 ------------------------------------------------------------------------------------------


@pytest.mark.parametrize("name", sorted(cases.REFUSALS))
def test_f7_35_every_error_dwn1_raises_comes_back_as_a_refusal(name: str, root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from poisson_graph import NewerFormat
    from poisson_graph.map import InvalidMap

    builder, who, reason, _ = cases.REFUSALS[name]
    case = builder(root, monkeypatch)
    result = s.refused(case.ask())
    d = s.dwn()
    with pytest.raises((d.DownstreamError, InvalidMap, NewerFormat)) as raised:
        s.SPY.real_downstream(**s.SPY.calls[-1])
    error = raised.value
    if isinstance(error, d.DownstreamError):
        assert type(error).__name__ == who
        assert result.reason == error.reason == reason, "DWN1's reason word, unchanged"
    else:
        assert who == "lab" and reason == ("invalid_map" if isinstance(error, InvalidMap) else "newer_format")
        assert result.reason == reason
    assert result.error == "refused"
    assert (result.sentence, result.next) == words.REFUSALS[(who, reason)]
    assert result.library == str(error), "DWN1's own line, only in `library`"
    assert str(error) not in result.sentence


def raising(error: BaseException) -> Any:
    def refuse(call: dict[str, Any]) -> Any:
        raise error

    return refuse


@pytest.mark.parametrize("kind", ["node", "files", "working_tree", "pull_request"])
def test_f7_35_the_declaration_refused_is_the_labs_word_invalid_map(kind: str, root: Path) -> None:
    from poisson_graph.map import InvalidMap

    world, _ = cases.registered(root)
    s.SPY.force = raising(InvalidMap("[depends.billing]: kind is not a word this format knows"))
    asked = {"node": s.node("billing"), "files": s.files("a.py"), "working_tree": s.working_tree(), "pull_request": s.pull_request()}[kind]
    result = s.refused(s.ask(world, asked))
    assert (result.error, result.reason) == ("refused", "invalid_map")
    assert (result.sentence, result.next) == words.REFUSALS[("lab", "invalid_map")]
    assert result.library == "[depends.billing]: kind is not a word this format knows"


@pytest.mark.parametrize("kind", ["node", "files", "working_tree", "pull_request"])
def test_f7_35_a_newer_format_is_the_labs_word_newer_format(kind: str, root: Path) -> None:
    from poisson_graph import NewerFormat

    world, _ = cases.registered(root)
    s.SPY.force = raising(NewerFormat("a file is written in a newer format than this reader knows"))
    asked = {"node": s.node("billing"), "files": s.files("a.py"), "working_tree": s.working_tree(), "pull_request": s.pull_request()}[kind]
    result = s.refused(s.ask(world, asked))
    assert (result.error, result.reason) == ("refused", "newer_format")
    assert (result.sentence, result.next) == words.REFUSALS[("lab", "newer_format")]
    assert result.library == "a file is written in a newer format than this reader knows"


def test_f7_35_one_word_with_two_sentences_is_told_apart_by_the_errors_class(root: Path) -> None:
    world, _ = cases.registered(root)
    d = s.dwn()
    got = {}
    for error in (d.SetupError("not_found", "x"), d.LayerError("not_found", "x"), d.LayerError("other_environment", "x")):
        s.SPY.force = raising(error)
        got[type(error).__name__, error.reason] = s.refused(s.ask(world, s.node("billing"))).sentence
    assert got["SetupError", "not_found"] == "poisson.toml could not be found."
    assert got["LayerError", "not_found"].startswith("The file of recorded runs is damaged")
    assert got["LayerError", "other_environment"] == "The file of recorded runs belongs to another environment."


def test_f7_35_the_three_refusals_flag_f13_names_word_for_word(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    unknown = s.refused(cases.refused_repo_unknown(root / "a", monkeypatch).ask())
    assert unknown.sentence == (
        "Poisson does not know which repo this checkout is, so it will not answer from the working tree "
        "or a pull request. It does not guess from a folder's name."
    )
    assert unknown.next == "poisson mcp install --here NAME"
    partial = s.refused(cases.refused_partial_clone(root / "b", monkeypatch).ask())
    assert partial.sentence == (
        "This is a partial clone, made without its full contents. Reading it could send git to the "
        "network, which Poisson never does. Use a full clone. git 2.44 or later reads a partial clone "
        "only as far as it is already on disk."
    )
    world, _ = wide_world(root / "c")
    write(world.runs_folder / "theirs.txt", "x")
    folder = s.refused(s.lab().write_runs(str(world.setup), core_changed_at=None, runs=[]))
    assert folder.sentence == (
        "The folder .poisson/upstream/ holds files that are not Poisson's, so the recorded runs were not "
        "written there. Poisson keeps that folder to itself, because it hides everything in it from git."
    )


def test_f7_35_on_a_git_new_enough_a_partial_clone_is_read_as_far_as_it_is_on_disk(root: Path) -> None:
    from f7_world import git

    world, others = cases.registered(root)
    git(others["billing-service"], "config", "extensions.partialclone", "origin")
    result = s.answered(s.ask(world, s.working_tree()))
    assert result.words.headline == words.HEADLINES["H4_working_tree"]
