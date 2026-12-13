"""F7.15 to F7.18: when the agent or a core part last changed."""

from __future__ import annotations

import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

import f7_cases as cases
import f7_support as s
import f7_words as words
from f7_world import ACCEPTED, NOW, World, at, checkout, git, lines, today_world, wide_world, write


def asks(world: World) -> dict[str, Any]:
    return {
        "node": s.node("billing"),
        "files": s.files(("billing-service", "app/core.py")),
        "working_tree": s.working_tree(),
        "working_tree_since": s.working_tree(since="HEAD"),
        "pull_request": s.pull_request(repo="billing-service", base="main", head="main"),
    }


KINDS = ["node", "files", "working_tree", "working_tree_since", "pull_request"]


def scenario(result: Any, name: str) -> tuple[str, str | None]:
    row = next(one for one in s.doc_of(result)["walk"]["scenarios"] if one["scenario"] == name)
    return row["outcome"], row["reason"]


# --- F7.15 ------------------------------------------------------------------------------------------


@pytest.mark.parametrize("kind", KINDS)
def test_f7_15_with_no_runs_file_dwn1_is_called_once_with_no_time(kind: str, root: Path) -> None:
    world, _ = cases.registered(root)
    write(world.home / "agent" / "tools.py", lines(20, "an uncommitted core edit"))
    result = s.answered(s.ask(world, asks(world)[kind]))
    assert len(s.SPY.calls) == 1
    assert s.SPY.calls[0]["core_changed_at"] is None
    assert s.SPY.calls[0]["layer"] is None
    assert "core_time_now" not in s.abouts(result)
    assert "core_time_unknown" not in s.abouts(result)


# --- F7.16 ------------------------------------------------------------------------------------------


@pytest.mark.parametrize("kind", KINDS)
def test_f7_16_with_a_runs_file_the_working_tree_is_asked_first_with_no_since_no_layer_and_no_time(
    kind: str, root: Path
) -> None:
    world, others = cases.registered(root)
    cases.usual_runs(world)
    asked = asks(world)[kind]
    s.answered(s.ask(world, asked))
    assert len(s.SPY.calls) == 2
    first, real = s.SPY.calls
    assert first["ask"] == s.dwn().AskWorkingTree(since=None)
    assert first["layer"] is None and first["core_changed_at"] is None
    assert real["ask"] == s.dwn_ask(asked, world)
    assert os.fspath(real["layer"]) == str(world.runs_file)
    for key in ("setup", "map_file", "environment", "home", "min_runs", "as_of"):
        assert first[key] == real[key], key
    assert dict(first["repos"]) == dict(real["repos"])
    assert (first["environment"], first["min_runs"], first["home"], first["as_of"]) == ("local", 30, "helpdesk", ACCEPTED)
    assert real["core_changed_at"] is None


def test_f7_16_with_nothing_uncommitted_no_time_is_passed(root: Path) -> None:
    world, others = cases.registered(root)
    cases.usual_runs(world)
    result = s.answered(s.ask(world, s.node("billing")))
    assert s.SPY.calls[-1]["core_changed_at"] is None
    assert "core_time_now" not in s.abouts(result)


def test_f7_16_an_uncommitted_edit_outside_every_core_part_passes_no_time(root: Path) -> None:
    world, others = cases.registered(root)
    cases.usual_runs(world)
    write(others["billing-service"] / "app" / "core.py", "edited\n")
    write(others["platform"] / "services" / "ledger" / "app.py", "edited\n")
    write(others["platform"] / "docs" / "notes.md", "edited\n")
    result = s.answered(s.ask(world, s.node("billing")))
    assert s.SPY.calls[-1]["core_changed_at"] is None
    assert "core_time_now" not in s.abouts(result)


def passes_now(world: World, now: datetime = NOW) -> Any:
    s.SPY.reset()
    result = s.answered(s.ask(world, s.node("billing"), now=now))
    assert len(s.SPY.calls) == 2
    assert s.SPY.calls[-1]["core_changed_at"] == now
    line = s.line(result, "core_time_now")
    assert (line.sentence, line.next) == words.LINES["core_time_now"]
    layer = s.doc_of(result)["layer"]
    assert layer["core_changed_at_from"] == "given" and layer["core_changed_at_known"] is True
    return result


def test_f7_16_now_is_passed_when_the_walks_core_is_not_empty(root: Path) -> None:
    world, _ = cases.registered(root)
    cases.usual_runs(world)
    write(world.home / "agent" / "tools.py", lines(13, "edited"))
    passes_now(world)


def test_f7_16_an_untracked_file_in_the_agents_own_repo_counts(root: Path) -> None:
    world, _ = cases.registered(root)
    cases.usual_runs(world)
    write(world.home / ".mcp.json", "{}\n")
    passes_now(world)


def test_f7_16_now_is_passed_when_a_changed_file_lies_in_a_repo_the_map_does_not_describe(root: Path) -> None:
    world, others = today_world(root)
    s.register(world, here="helpdesk", repos=others)
    s.write_runs(world, s.run_facts("refund_request", 30, ["quote_refund"]))
    s.answered(s.ask(world, s.node("billing")))
    assert s.SPY.calls[-1]["core_changed_at"] is None
    write(world.home / "agent" / "tools.py", lines(13, "edited"))
    passes_now(world)


def test_f7_16_now_is_passed_when_a_known_repo_is_not_a_checkout(root: Path) -> None:
    world, others = wide_world(root)
    mono = checkout(world.folder("mono"), {"island-service/app/main.py": lines(3)})
    s.register(world, here="helpdesk", repos={**others, "island-service": mono / "island-service"})
    cases.usual_runs(world)
    passes_now(world)


def test_f7_16_now_is_passed_when_the_check_is_refused_because_the_checkout_has_no_name(root: Path) -> None:
    world, others = wide_world(root)
    s.register(world, repos=others)
    cases.usual_runs(world)
    passes_now(world)


def test_f7_16_now_is_passed_when_the_check_is_refused_because_git_is_not_there(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    world, _ = cases.registered(root)
    cases.usual_runs(world)
    empty = root / "no-programs"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))
    passes_now(world)


def test_f7_16_the_time_passed_is_the_callers_now_and_no_clock_of_the_labs(root: Path) -> None:
    world, _ = cases.registered(root)
    cases.usual_runs(world)
    write(world.home / "agent" / "tools.py", lines(13, "edited"))
    for now in (datetime(2031, 5, 6, 7, 8, 9, 101112, tzinfo=UTC), datetime(2026, 11, 22, tzinfo=UTC)):
        result = passes_now(world, now)
        assert s.doc_of(result)["layer"]["core_changed_at"] == now.replace(tzinfo=None).isoformat() + "Z"


def test_f7_16_a_working_tree_question_with_no_since_is_still_asked_in_two_steps(root: Path) -> None:
    world, _ = cases.registered(root)
    cases.usual_runs(world)
    write(world.home / "agent" / "tools.py", lines(13, "edited"))
    result = s.answered(s.ask(world, s.working_tree()))
    assert s.SPY.asks() == ["AskWorkingTree", "AskWorkingTree"]
    first, real = s.SPY.calls
    assert first["layer"] is None and first["core_changed_at"] is None
    assert real["layer"] is not None and real["core_changed_at"] == NOW
    assert "core_time_now" in s.abouts(result)


# --- F7.17 ------------------------------------------------------------------------------------------


def test_f7_17_an_uncommitted_core_edit_turns_not_seen_into_not_known_and_back(root: Path) -> None:
    world, _ = cases.registered(root)
    cases.usual_runs(world)
    file = world.home / "agent" / "tools.py"
    original = file.read_bytes()

    clean = s.answered(s.ask(world, s.node("billing")))
    assert scenario(clean, "order_lookup") == ("not_seen", None)
    assert "not_seen" in s.abouts(clean) and "core_time_now" not in s.abouts(clean)

    file.write_bytes(original + b"# an uncommitted edit to the agent's own code\n")
    edited = s.answered(s.ask(world, s.node("billing")))
    assert scenario(edited, "order_lookup") == ("unknown", "stale")
    assert scenario(edited, "refund_request") == ("reached", None)
    assert "core_time_now" in s.abouts(edited)
    assert "not_seen" not in s.abouts(edited)
    stale = s.line(edited, "unknown_stale")
    assert stale.sentence == words.fill(words.LINES["unknown_stale"][0], n=1)
    item = next(one for one in s.lists_of(edited)["scenarios"]["items"] if one["scenario"] == "order_lookup")
    assert (item["outcome"], item["reason"]) == ("unknown", "stale")

    # Reverted with git, which is what makes the file read as unchanged again. A file saved
    # again by hand with its old bytes may still be listed as changed, on purpose (flag F7).
    git(world.home, "checkout", "--", "agent/tools.py")
    assert file.read_bytes() == original
    reverted = s.answered(s.ask(world, s.node("billing")))
    assert scenario(reverted, "order_lookup") == ("not_seen", None)
    assert reverted.envelope == clean.envelope
    assert s.words_of(reverted) == s.words_of(clean)


# --- F7.18 ------------------------------------------------------------------------------------------


def test_f7_18_with_a_runs_file_read_and_no_time_known_the_answer_says_so(root: Path) -> None:
    world, _ = cases.registered(root)
    cases.usual_runs(world)
    result = s.answered(s.ask(world, s.node("billing")))
    layer = s.doc_of(result)["layer"]
    assert (layer["state"], layer["core_changed_at_known"], layer["core_changed_at_from"]) == ("read", False, None)
    line = s.line(result, "core_time_unknown")
    assert (line.sentence, line.next) == words.LINES["core_time_unknown"]


def test_f7_18_a_time_in_the_file_is_a_time_known(root: Path) -> None:
    world, _ = cases.registered(root)
    cases.usual_runs(world, core_changed_at=at(-60))
    result = s.answered(s.ask(world, s.node("billing")))
    assert s.SPY.calls[-1]["core_changed_at"] is None
    assert s.doc_of(result)["layer"]["core_changed_at_from"] == "file"
    assert "core_time_unknown" not in s.abouts(result)
    assert "core_time_now" not in s.abouts(result)


def test_f7_18_a_time_from_the_check_is_a_time_known(root: Path) -> None:
    result = s.answered(cases.runs_stale_after_an_uncommitted_core_edit(root).ask())
    assert "core_time_unknown" not in s.abouts(result)
    assert "core_time_now" in s.abouts(result)


def test_f7_18_with_no_runs_file_there_is_nothing_to_say_about_the_time(root: Path) -> None:
    result = s.answered(cases.node_no_runs(root).ask())
    assert "core_time_unknown" not in s.abouts(result)
    assert "layer_none" in s.abouts(result)
