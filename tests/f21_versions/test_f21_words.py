"""The lines that say why a run has no agent version: each word for word, where a full run's own
answer prints it, and which reasons it prints (the lines of AV.76 and AV.118)."""

from __future__ import annotations

import copy
from collections.abc import Iterator
from types import SimpleNamespace
from typing import Any

import f5_support as f5
import pytest
from f21_repos import NOBODYS
from f21_world import none_for, said

from poisson_labs import words
from poisson_labs.chat import _results, _session
from poisson_labs.server import _versions as versions

FIVE = ["agent/a.md", "agent/b.md", "agent/c.md", "agent/d.md", "agent/e.md"]


@pytest.fixture(scope="module")
def answer(shared: Any) -> Iterator[Any]:
    """The server's own answer of a full run whose agent opened a file nobody named."""
    world = shared(steps={"one": f"read {NOBODYS}"})
    record = world.full_run(["one"])
    assert said(record) == none_for("files_not_named", NOBODYS)
    yield SimpleNamespace(document=world.answered(), system={"name": world.sys})


def lines(answer: Any, reason: str | None, files: list[str], count: int | None = None, **more: Any) -> list[str]:
    """The lines of that answer, had its run ended for this reason, with these files."""
    document = copy.deepcopy(answer.document)
    document["run"].update(not_versioned=reason, not_versioned_files={"count": count or len(files), "first": files} if files else None, **more)
    return [line.text for line in words.baseline(document, answer.system).lines]


#: Each reason with its files, and the whole line.
LINES = {
    "one file nobody named": ("files_not_named", ["agent/a.md"], 1, (
        "This run used 1 file poisson.toml does not name: agent/a.md. Until it is added to the agent's paths there, the lab cannot tell this "
        "agent from one where it differs, so the run has no agent version.")),
    "two": ("files_not_named", FIVE[:2], 2, (
        "This run used 2 files poisson.toml does not name: agent/a.md and agent/b.md. Until they are added to the agent's paths there, the lab "
        "cannot tell this agent from one where they differ, so the run has no agent version.")),
    "three": ("files_not_named", FIVE[:3], 3, (
        "This run used 3 files poisson.toml does not name: agent/a.md, agent/b.md and agent/c.md. Until they are added to the agent's paths "
        "there, the lab cannot tell this agent from one where they differ, so the run has no agent version.")),
    "more than three": ("files_not_named", FIVE, 25, (
        "This run used 25 files poisson.toml does not name: agent/a.md, agent/b.md, agent/c.md and 22 more. Until they are added to the agent's "
        "paths there, the lab cannot tell this agent from one where they differ, so the run has no agent version.")),
    "one file changed": ("version_changed", ["agent/a.md"], 1, "agent/a.md changed while this run went on, so the run has no agent version."),
    "two changed": ("version_changed", FIVE[:2], 2, "agent/a.md and agent/b.md changed while this run went on, so the run has no agent version."),
    "more than three changed": ("version_changed", FIVE, 5, (
        "agent/a.md, agent/b.md, agent/c.md and 2 more changed while this run went on, so the run has no agent version.")),
}


def test_the_line_a_real_run_prints(answer: Any) -> None:
    """A full run whose agent opened a file nobody named says so in its own answer, naming the file."""
    said_ = [line.text for line in words.baseline(answer.document, answer.system).lines]
    assert [line for line in said_ if NOBODYS in line and line.endswith("so the run has no agent version.")], said_


@pytest.mark.parametrize("which", LINES)
def test_a_line_word_for_word(answer: Any, which: str) -> None:
    """Each line is these words, once, and holds none of the words a fixed line may not."""
    reason, files, count, line = LINES[which]
    assert lines(answer, reason, files, count).count(line) == 1, lines(answer, reason, files, count)
    assert f5.forbidden_in(line) == []


@pytest.mark.parametrize("which", LINES)
def test_the_chat_says_it_as_a_full_run_ends(answer: Any, which: str) -> None:
    """What the chat shows once a full run has ended, with no change measured yet, has the same line
    after its own. The next step stays the one that measures a change: no command names a file."""
    reason, files, count, line = LINES[which]
    document = copy.deepcopy(answer.document)
    document["run"].update(not_versioned=reason, not_versioned_files={"count": count, "first": files})
    told = words.not_measured(baseline=document, system=answer.system)
    assert [one.text for one in told.lines].count(line) == 1, told.lines
    assert told.lines[0].text != line
    document["run"].update(not_versioned=None, not_versioned_files=None)
    assert told.next == words.not_measured(baseline=document, system=answer.system).next
    assert words.baseline(document, answer.system).next is None


def test_what_prints_no_line(answer: Any) -> None:
    """A run with a version prints no such line, nor does one whose reason a person cannot act on."""
    assert any("no agent version" in line for line in lines(answer, "files_not_named", ["agent/a.md"]))
    for reason in (None, "files_not_read", "not_a_checkout", "repo_unknown", "setup_unreadable", "not_recorded"):
        assert not any("agent version" in line for line in lines(answer, reason, [])), reason


def test_the_line_comes_after_what_the_run_measured(answer: Any) -> None:
    """The line stands after the count the run measured."""
    document = copy.deepcopy(answer.document)
    document["prove"] = {**(document.get("prove") or {}), "rows": 8, "outcomes": {**((document.get("prove") or {}).get("outcomes") or {}), "successes": 6}}
    told = [line.text for line in words.baseline(document, answer.system).lines]
    counted = next(n for n, line in enumerate(told) if "resolved 6 of 8 conversations" in line)
    assert counted < next(n for n, line in enumerate(told) if "no agent version" in line), told


def test_a_files_name_is_text(answer: Any) -> None:
    """A name that holds a line break or a terminal's control letters is cleaned as every name in a
    line is."""
    (line,) = [one for one in lines(answer, "files_not_named", ["agent/a\nb\x1b[31m.md"]) if "no agent version" in one]
    assert "\n" not in line and "\x1b" not in line


def test_no_file_is_named_where_names_are_kept_back(answer: Any) -> None:
    """Where an answer names nothing of the repository, for a model to read, the line holds no path."""
    document = copy.deepcopy(answer.document)
    document["run"]["not_versioned_files"] = {"count": 2, "first": FIVE[:2]}
    told = [line.text for line in words.baseline(document, answer.system, names=False).lines]
    assert [line for line in told if "no agent version" in line], told
    assert not [line for line in told if "agent/" in line or ".md" in line], told


def test_every_reason_has_its_sentence() -> None:
    """Each reason a run may have for having no version has its words."""
    assert versions.SENTENCES["repo_unknown"] == (
        "The setup does not say which repo this checkout is, or the agent's entry is not in it, so its runs have no agent version.")
    assert versions.SENTENCES["files_not_read"] == "The lab could not read every file this run used, so the run has no agent version."
    assert {"files_not_named", "files_not_read", "version_changed", "repo_unknown", "not_a_checkout", "setup_unreadable",
            "not_recorded"} <= set(versions.NOT_VERSIONED)
    assert not {word for reason in ("repo_unknown", "files_not_read") for word in f5.forbidden_in(versions.SENTENCES[reason])}


@pytest.mark.parametrize(("kind", "compared", "count"), [("baseline", True, 1), ("baseline", False, 1), ("compare", True, 0)])
def test_the_chat_says_it_once_as_a_full_run_ends(answer: Any, monkeypatch: pytest.MonkeyPatch, kind: str, compared: bool, count: int) -> None:
    """Also where a change was measured before, and the verdict the chat answers with is that one's."""
    printed: list[Any] = []
    chat = SimpleNamespace(system=answer.system["name"], words=words, emit=printed.extend, next=None, model=None,
                           files=SimpleNamespace(learn=lambda: ([], [])))
    results = chat.results = _results.Results(chat)

    def verdict(api: Any, change: Any, question: Any) -> None:
        if compared:
            results.last_verdict = "the-one-before"
        else:
            printed.extend(_results.under(line.text) for line in words.not_measured(baseline=answer.document, system=answer.system).lines)

    monkeypatch.setattr(results, "_verdict", verdict)
    monkeypatch.setattr(results, "_api", lambda: SimpleNamespace(
        baseline=lambda system: SimpleNamespace(status=200, ok=True, doc=answer.document, get=answer.document.get)))
    _session.Session.ended(chat, None, None, kind)
    told = [one.text for one in printed if one.text and "agent version" in one.text]
    assert len(told) == count and all(NOBODYS in one for one in told)
