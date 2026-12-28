"""One comparison, one answer: the chat, the terminal, the page, a pull request and the coding
agent's tool say what a change found in the same words.

The documents are the local server's own, for three changes of one agent measured one after the
other: the first made a scenario worse, the second put it back, the third made two others worse.
Each surface is asked as a person or a program asks it: `/verdict N` in the chat, the end of
`poisson approve`, `POST /wording` for the page, the summary of a pull request's check, and `verdict`
of the tool that a coding agent calls. The tool gives a scenario by its number in its own list, so
that no name from the repo is in a sentence of the lab's; its lines are read with the names put back.
"""

from __future__ import annotations

import contextlib
import io
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

import f4_verdict_where as v
import f5_documents as d
import f6r_backend as backend
import prove_documents as proves
from f4_verdict_where import labs  # noqa: F401 - a fixture

SYSTEM = d.SYSTEM
CHANGES = ("1", "2", "3")
#: What each found, whole, up to the line that says when it was measured.
FOUND = {
    "1": ["1 of 4 scenarios got worse: heating-credit",
          "heating-credit: resolved fell from 144 of 182 to 72 of 182. How sure: very sure.",
          "The other 3 showed no significant change. A run this size can miss a small one."],
    "2": ["heating-credit is back: resolved 147 of 182, as many as the baseline. It was 72 of 182 in change #1.",
          "4 scenarios showed no significant change",
          "This run catches a change of 17.2 points or more at least 4 times in 5, and can miss a smaller one."],
    "3": ["2 of 4 scenarios got worse: dripping-tap and no-heat-tonight",
          "dripping-tap: resolved fell from 175 of 182 to 75 of 182. How sure: very sure.",
          "no-heat-tonight: resolved fell from 173 of 182 to 89 of 182. How sure: very sure.",
          "The other 2 showed no significant change. A run this size can miss a small one."],
}
LIMIT = re.compile(r"at least 4 times in 5")


def held(change: str) -> dict[str, Any]:
    """The server's documents for one change, for a system of this folder's name."""
    return dict(json.loads(json.dumps(proves.rent_desk(f"compare-{change}")).replace("rent-desk", SYSTEM)))


def world() -> backend.World:
    made = backend.World()
    made.add_system(d.system(SYSTEM, "measured", verdict="worse", changed_parts=[], behind=0), baseline=d.baseline())
    for change in CHANGES:
        one = held(change)
        made.add_comparison(SYSTEM, one["comparison"], check=one["check"])
    return made


@pytest.fixture
def lab(labs: Any) -> Any:  # noqa: F811
    made = labs(world())
    made.quiet()
    return made


def plain(lines: list[str]) -> str:
    return re.sub(r"\s+", " ", " ".join(lines))


def of_the_chat(lab: Any, change: str) -> str:
    return plain(v.answer(lab.script(f"/verdict {change}")))


def of_the_terminal(lab: Any, change: str) -> str:
    return of_the_terminal_job(lab, "comparison", f"{SYSTEM}-compare-{change}")


def of_the_terminal_job(lab: Any, kind: str, name: str) -> str:
    """What `poisson approve` ends on when the run it started is done: the command's own following
    of that run, whose record says what it made as the server's does."""
    from poisson_labs import setup_cli
    from poisson_labs.server import client

    record = (lab.world.comparison(name) or {}) if kind == "comparison" else {}
    job = {"name": name, "status": "done", "system": SYSTEM, "progress": None,
           "result": {"kind": kind, "name": name, "verdict": record.get("verdict"), "sentence": record.get("sentence")}}

    class At(client.Lab):
        def get(self, path: str, **options: Any) -> Any:
            return client.Reply(200, job) if path == f"/jobs/{name}" else super().get(path, **options)

    said = io.StringIO()
    with contextlib.redirect_stdout(said):
        at = At(int(lab.backend.address.split(":")[2].split("/")[0]), lab.backend.token, d.INSTALL, "cli", lab.home)
        assert setup_cli._follow(at, name) == 0
    return plain(said.getvalue().splitlines())


def of_the_page(monkeypatch: pytest.MonkeyPatch, folder: Path, change: str, listed: list[dict[str, Any]] | None = None, kept: Any = None) -> str:
    """What the change's page is given to say: the server's own answer, for the folder it measured."""
    from poisson_labs.server import _calls as calls

    listed = listed if listed is not None else [held(one)["comparison"] for one in reversed(CHANGES)]
    records = {one["name"]: one for one in listed}
    asked = f"{SYSTEM}-compare-{change}"

    class Lab:
        home, plans, jobs = folder, {}, {}

        def comparison(self, key: str) -> tuple[str, dict[str, Any]]:
            return SYSTEM, {"job": {"name": key}, "comparison": {"edit": kept}, "plan": None}

        def folders(self) -> dict[str, Path]:
            return {SYSTEM: folder}

        def listed(self, slug: str) -> list[dict[str, Any]]:
            return [{"job": {"name": name}} for name in records]

        def verdict_of(self, one: dict[str, Any]) -> dict[str, Any]:
            return {"verdict": records[one["job"]["name"]]["verdict"]}

    class Request:
        client = "mcp"          # asks no model to word it

        def fields(self, *_: Any) -> dict[str, Any]:
            return {"record": asked, "part": "verdict"}

    monkeypatch.setattr(calls, "comparison_record", lambda lab, slug, folder, one: records[one["job"]["name"]])
    monkeypatch.setattr(calls, "server_log", lambda lab, line, *_: pytest.fail(line))
    status, answer = calls.o41(Lab(), Request())  # type: ignore[arg-type]
    assert status == 200 and answer["lines"], answer
    return plain(answer["lines"])


def of_a_pull_request(change: str) -> str:
    """The summary's words. It is Markdown, so each name from the repo stands in backticks."""
    from poisson_labs import words

    one = held(change)
    line = words.status_line(one["comparison"])
    report = {"system": SYSTEM, "kind": "change", "comparison": one["comparison"], "check": one["check"], "ran": [],
              "ending": {"state": "success", "description": line, "reason": None}, "started": {"event": "pull_request", "run": "1", "attempt": "1"}}
    return plain(words.summary(report).replace("`", "").splitlines())


def of_the_tool(lab: Any, change: str) -> str:
    return asked_of_the_tool(lab, "verdict", {"change": change})


def asked_of_the_tool(lab: Any, tool: str, given: dict[str, Any]) -> str:
    """What a coding agent is told, with each reference read back as the name it stands for."""
    frames = [{"jsonrpc": "2.0", "id": 1, "method": "initialize",
               "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "a-test", "version": "1"}}},
              {"jsonrpc": "2.0", "method": "notifications/initialized"},
              {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": tool, "arguments": given}}]
    env = {**lab.box.environ(), "POISSON_LAB_HOME": str(lab.home), "PYTHONPATH": str(Path(__file__).resolve().parents[2] / "src")}
    child = subprocess.Popen([sys.executable, "-m", "poisson_labs", "mcp", "--dir", str(lab.box.project)], stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env, cwd=lab.box.project)
    assert child.stdin is not None and child.stdout is not None
    try:
        child.stdin.write("".join(json.dumps(one) + "\n" for one in frames))
        child.stdin.flush()
        answers = (json.loads(line) for line in child.stdout)
        got = next(one for one in answers if one.get("id") == 2)["result"]["structuredContent"]
    finally:
        child.kill()
        child.wait()
    refs = got["lists"].get("names") or [{**one, "name": one["scenario"]} for one in got["lists"]["scenarios"]["items"]]
    named = {one["ref"]: one["name"] for one in refs if str(one["ref"]).startswith("scenario ")}
    told = got["answer"]
    lines = [told["headline"], *(one["sentence"] for one in told["lines"])]
    assert not any(name in line for line in lines for name in named.values()), "a name from the repo is in a sentence of the tool"
    return plain([re.sub(r"\bscenario (\d+)\b", lambda found: named[found.group()], line) for line in lines])


def test_every_surface_says_what_a_change_found_in_the_same_words(lab: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    for change in CHANGES:
        said = {"chat": of_the_chat(lab, change), "terminal": of_the_terminal(lab, change), "tool": of_the_tool(lab, change),
                "page": of_the_page(monkeypatch, tmp_path, change)}
        for surface, text in said.items():
            missing = [line for line in FOUND[change] if line not in text]
            assert not missing, (change, surface, missing, text)
        # A check on a pull request measures one change against the baseline: it knows no change before it.
        of_the_pull_request = of_a_pull_request(change)
        assert not [line for line in FOUND[change] if " is back: " not in line and line not in of_the_pull_request], (change, of_the_pull_request)
        for surface in ("chat", "terminal", "tool"):
            assert bool(LIMIT.search(said[surface])) is (change == "2"), (change, surface, "the limit is behind /stats where something moved")


def test_every_surface_that_offers_a_next_step_offers_the_same(lab: Any) -> None:
    for change, step in (("1", "/where heating-credit"), ("2", "/plan compare"), ("3", "/where dripping-tap")):
        assert f"next {step}" in of_the_chat(lab, change)
        assert f"next poisson, then {step}" in of_the_terminal(lab, change)


def test_a_baseline_ends_at_the_terminal_as_it_does_in_the_chat(labs: Any) -> None:  # noqa: F811
    """There is a baseline and no change yet: what is known of it, and the plan that comes after."""
    alone = backend.World()
    alone.add_system(d.system(SYSTEM, "measured", verdict=None, changed_parts=[], behind=0), baseline=d.baseline())
    made = labs(alone)
    made.quiet()
    chat, terminal = plain(v.answer(made.script("/verdict"))), of_the_terminal_job(made, "baseline", d.baseline()["run"]["name"])
    told, _, step = chat.partition(" next ")
    assert told.startswith("not measured ") and step.startswith("/plan compare"), chat
    assert told.partition(" open ")[0] in terminal and f"next poisson, then {step}" in terminal, (chat, terminal)
