"""After a change is measured: the files edited since, a second change that puts it back, and a fix.

The answer is read against the folder as it stands. An edit made after the change was measured is
named, and what to type next measures it. A scenario that an earlier change made worse is said to be
back, or still worse, before anything else. The chat, the terminal and the coding agent's tool say
each of these in the same words, over the local server's own documents and a real git checkout.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

import f4_verdict_where as v
import f6r_backend as backend
import prove_documents as proves
import test_f4_same_words_everywhere as same
from f4_verdict_where import labs  # noqa: F401 - a fixture

SYSTEM = same.SYSTEM
SINCE = "prompts/desk.md has changed since, and that is not measured"
BACK = "heating-credit is back: resolved 151 of 182, as many as the baseline. It was 72 of 182 in change #1."
STILL = "heating-credit is still worse: resolved 77 of 182, against the baseline's 144. It was 72 of 182 in change #1."


class Backend(backend.Backend):
    """The stand-in, with the edit kept with each change and the system's fix checks."""

    def _O34(self, s: Any, m: Any, b: Any) -> Any:
        return {"schema": "poisson.api.diff_text/1", "files": self.world.kept.get(m["comparison"], [])}

    def _O47(self, s: Any, m: Any, b: Any) -> Any:
        return {"schema": "poisson.api.list/1", "kind": "fix", "items": self.world.fixes, "next_cursor": None}

    def _O48(self, s: Any, m: Any, b: Any) -> Any:
        return next((one for one in self.world.fixes if one["name"] == m["fix"]), None) or self._not_found()


class Desk:
    """The folder the lab is asked about: a checkout whose prompt was edited, and the server that
    measured the edit."""

    def __init__(self, labs: Any, changes: tuple[str, ...], monkeypatch: pytest.MonkeyPatch, fix: str | None = None) -> None:  # noqa: F811
        self.monkeypatch = monkeypatch
        world = same.backend.World()
        world.add_system(same.d.system(SYSTEM, "measured", verdict="worse", changed_parts=[], behind=0), baseline=same.d.baseline())
        world.kept, world.fixes = {}, []
        for change in changes:
            one = same.held(change)
            world.add_comparison(SYSTEM, one["comparison"], check=one["check"])
        if fix is not None:
            text = json.dumps([proves.rent_desk(fix), proves.rent_desk_fix(fix)]).replace("rent-desk", SYSTEM)
            made, record = json.loads(text)
            world.add_comparison(SYSTEM, made["comparison"], check=made["check"])
            world.fixes = [record]
        self.lab = labs(world)
        self.lab.quiet()
        git = shutil.which("git")
        assert git is not None
        (self.lab.box.bin / "git").unlink(missing_ok=True)
        (self.lab.box.bin / "git").symlink_to(git)
        self.folder = self.lab.box.project
        self.write("You are the desk.\nBook a repair.\n")
        self.git("init", "-q", "-b", "main")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "the desk")
        self.before = self.git("rev-parse", "HEAD").strip()
        pointers = self.lab.home / "systems"
        pointers.mkdir()
        (pointers / f"{SYSTEM}.json").write_text(json.dumps({"folder": str(self.folder)}), encoding="utf-8")

    def git(self, *args: str) -> str:
        who = ["-c", "user.name=a", "-c", "user.email=a@example.com", "-c", "commit.gpgsign=false"]
        return subprocess.run(["git", *who, *args], cwd=self.folder, check=True, capture_output=True, text=True).stdout

    def write(self, text: str) -> None:
        self.lab.box.file("prompts/desk.md", text)

    def measured(self, at: int = 0) -> None:
        """The change at this place in the list, the newest first, is of the folder as it stands: its
        run and its edit are kept as a run of the lab's keeps them."""
        from poisson_labs.server import _edits as edits
        from poisson_labs.server import _tools as tools
        from poisson_labs.runs import _identity as identities

        change = self.lab.world.comparisons[SYSTEM][at]
        change["runs"]["before"]["commit"] = {"sha": self.before, "branch": "main", "dirty": False}
        change["runs"]["after"].update(commit=tools.commit(self.folder), tree=tools.tree_digest(self.folder),
                                       setup_sha256=identities.file_digest(self.folder / "poisson.toml"), repeats={"heating-credit": 182})
        self.lab.world.kept[change["name"]] = edits.taken(self.folder, {"sha": self.before}, None, tools.changed_files(self.folder), ())

    def said(self, ask: str) -> dict[str, str]:
        """The answer to one question, from the chat, the terminal and the tool, and for a change
        from its page, which has no line for what to type next."""
        kind, change = ("fix", None) if ask == "/fixcheck" else ("comparison", ask.split()[1])
        name = self.lab.world.fixes[0]["name"] if kind == "fix" else f"{SYSTEM}-compare-{change}"
        listed = self.lab.world.comparisons[SYSTEM]
        page = {} if change is None else {"page": same.of_the_page(self.monkeypatch, self.folder, change, listed, self.lab.world.kept.get(name))}
        return {**page, "chat": same.plain(v.answer(self.lab.script(ask))), "terminal": same.of_the_terminal_job(self.lab, kind, name),
                "tool": same.of_the_tool(self.lab, change) if kind != "fix" else same.asked_of_the_tool(self.lab, "fix_check", {})}


@pytest.fixture
def desk(labs: Any, monkeypatch: pytest.MonkeyPatch) -> Any:  # noqa: F811
    monkeypatch.setattr(backend, "READ_CALLS", (*backend.READ_CALLS, "O34", "O47", "O48"))
    monkeypatch.setattr(backend, "Backend", Backend)

    def make(*changes: str, fix: str | None = None) -> Desk:
        made = Desk(labs, changes, monkeypatch, fix)
        monkeypatch.setenv("POISSON_LAB_HOME", str(made.lab.home))
        return made

    return make


def test_a_file_edited_since_is_named_and_what_is_next_measures_it(desk: Any) -> None:
    """The verdict of a change stands beside an edit nobody measured: it says so, everywhere."""
    made = desk("1")
    made.write("You are the desk.\nBook a repair. Be generous.\n")
    made.measured()
    for surface, text in made.said("/verdict 1").items():
        assert "has changed since" not in text and "scenarios got worse: heating-credit" in text, (surface, text)
    made.write("You are the desk.\nBook a repair. Be fair.\n")
    for surface, text in made.said("/verdict 1").items():
        first = "1 of 4 scenarios got worse: heating-credit. "
        assert first + (SINCE if surface != "tool" else "1 file has changed since, and that is not measured") in text, (surface, text)
        if surface in ("chat", "terminal"):
            assert "/plan compare" in text.partition("next ")[2] and "/where" not in text, (surface, text)


def test_the_edit_committed_as_it_was_measured_is_the_same_edit(desk: Any) -> None:
    """The files are compared and not the commit, and one put back to what was measured is no edit."""
    made = desk("1")
    made.write("You are the desk.\nBook a repair. Be generous.\n")
    made.measured()
    made.git("commit", "-q", "-a", "-m", "as it was measured")
    assert "has changed since" not in made.said("/verdict 1")["chat"]
    made.write("You are the desk.\nBook a repair. Be fair.\n")
    assert SINCE in made.said("/verdict 1")["chat"]
    made.write("You are the desk.\nBook a repair. Be generous.\n")
    assert "has changed since" not in made.said("/verdict 1")["chat"]


def test_a_scenario_mended_in_two_steps_is_back_everywhere(desk: Any) -> None:
    """Change 1 broke it, change 2 mended half of it and change 3 the rest."""
    made = desk("1", "2")
    world = made.lab.world
    halfway = world.comparisons[SYSTEM][0]
    whole = json.loads(json.dumps(same.held("2")).replace(f"{SYSTEM}-compare-2", f"{SYSTEM}-compare-3").replace(f"{SYSTEM}-arm-2", f"{SYSTEM}-arm-3"))
    for event, now in (("resolved", 81), ("unresolved", 101)):
        for cell in halfway["prove"]["by_event"].get(event, {"cells": []})["cells"]:
            if cell["config"]["scenario"] == "heating-credit":
                cell.update(events_b=now, rate_b=now / 182, share_b={"value": now / 182})
    world.add_comparison(SYSTEM, whole["comparison"], check=whole["check"])
    for surface, text in made.said("/verdict 2").items():
        assert "heating-credit is not clearly back: resolved 81 of 182" in text, (surface, text)
    for surface, text in made.said("/verdict 3").items():
        assert "heating-credit is back: resolved 147 of 182, as many as the baseline. It was 72 of 182 in change #1." in text, (surface, text)


def test_an_older_changes_answer_says_nothing_of_later_edits(desk: Any) -> None:
    """Only the newest change is one the folder can have moved on from."""
    made = desk("1", "2")
    made.write("You are the desk.\nBook a repair. Be quick.\n")
    made.measured(1)
    made.write("You are the desk.\nBook a repair. Be generous.\n")
    made.measured()
    made.write("You are the desk.\nBook a repair. Be fair.\n")
    assert SINCE in made.said("/verdict 2")["chat"]
    for text in made.said("/verdict 1").values():
        assert "changed since" not in text


@pytest.mark.parametrize(("fix", "first", "step"), [("fix-2", BACK, "/pin"), ("fix-3", STILL, "/where heating-credit")])
def test_a_fix_check_says_first_whether_the_scenario_is_back(desk: Any, fix: str, first: str, step: str) -> None:
    made = desk("1", fix=fix)
    for surface, text in made.said("/fixcheck").items():
        assert first in text, (surface, text)
        assert text.index(first) < text.index("resolved more often"), (surface, "Trace's sentence comes after it")
        if surface != "tool":
            assert step in text.partition("next ")[2], (surface, text)


def test_a_fix_check_names_what_was_edited_after_it(desk: Any) -> None:
    made = desk("1", fix="fix-2")
    made.write("You are the desk.\nBook a repair. A fair part.\n")
    made.measured()
    made.write("You are the desk.\nBook a repair. A smaller part.\n")
    for surface, text in made.said("/fixcheck").items():
        assert f"{BACK} {SINCE if surface != 'tool' else '1 file has changed since, and that is not measured'}" in text, (surface, text)
        if surface != "tool":
            assert "/plan compare" in text.partition("next ")[2], (surface, text)


# ---------------------------------------------------------------- as a run ends

@pytest.mark.parametrize(("kind", "asks"), [("compare", ("/verdict", [])), ("fix", ("/fixcheck", [])), ("experiment", ("/verdict", ["shop-experiment-4"]))])
def test_a_run_that_ended_is_followed_by_its_own_answer(kind: str, asks: tuple[str, list[str]]) -> None:
    """A fix's run ends on its fix check and an experiment's on that experiment, and neither on the
    newest change, which is another measurement's answer."""
    from types import SimpleNamespace

    from poisson_labs.chat._run import Runs
    from poisson_labs.chat._session import Session

    asked: list[tuple[str, list[str]]] = []
    session = SimpleNamespace(results=SimpleNamespace(run=lambda name, args, question: asked.append((name, args)), last_verdict=None),
                              aside=lambda items, after=None: after(), send_results=lambda: None)
    session.ended = lambda *given: Session.ended(session, *given)
    runs = Runs(session)
    runs.job = f"shop-{kind}-4"
    lab = SimpleNamespace(get=lambda *a, **k: SimpleNamespace(ok=False, body=None))
    runs._ended(lab, {"name": runs.job, "kind": kind, "status": "done", "progress": None, "result": {"kind": kind, "name": f"shop-{kind}-4"}})
    assert asked == [asks]
