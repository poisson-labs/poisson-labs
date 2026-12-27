"""A system whose reach is worked out from runs the lab itself recorded.

The folder is a real git repo with one declared repo, so an answer for it is the whole answer.
The local server is the lab's own, the change library is the real one, and a baseline job of the
server's writes the runs file, thirty conversations of each scenario. Prove alone is stood in: it
runs no model, and says of each conversation which tools it called (`CALLS`).

The agent (`agent/app.py`) uses two services, each a file of its own: `orders-api`
(`agent/tools.py`) and `refunds-api` (`agent/refunds.py`).
"""

from __future__ import annotations

import hashlib
import importlib
import json
import os
import re
import subprocess
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import f6p_world as w
from f0_support import q

STANDIN = Path(__file__).resolve().parent / "standins" / "prove_calls.py"
EIGHT = ("refund-simple", "refund-partial", "order-status", "address-change", "sc-slow", "sc-flaky", "sc-flaky-2", "sc-costly")
EACH = 30
#: What the conversations of each scenario called. `null`: their steps were not captured.
CALLS: dict[str, list[str] | None] = {
    "refund-simple": ["lookup_order", "issue_refund"], "refund-partial": ["lookup_order", "issue_refund"],
    "order-status": ["lookup_order"], "address-change": ["lookup_order"], "sc-slow": ["lookup_order"],
    "sc-flaky": None, "sc-flaky-2": ["lookup_order"], "sc-costly": ["lookup_order"],
}
#: With an edit to `agent/refunds.py`, what those runs show of each scenario.
REACHED = tuple(one for one in EIGHT if CALLS[one] is not None and "issue_refund" in (CALLS[one] or ()))
NOT_KNOWN = tuple(one for one in EIGHT if CALLS[one] is None)
NOT_SEEN = tuple(one for one in EIGHT if one not in (*REACHED, *NOT_KNOWN))

#: Recorded runs laid on days of their own: each scenario's tools, how many conversations, and the
#: day of the first and of the last. Not one figure of a scenario that is reached, or not known, is
#: a figure of those not seen: theirs come from earlier, from later, or are too few.
DATED: dict[str, tuple[list[str], int, str, str]] = {
    "refund-simple": (["lookup_order", "issue_refund"], 45, "2026-11-02", "2026-12-20"),
    "refund-partial": (["lookup_order", "issue_refund"], 45, "2026-11-02", "2026-12-20"),
    "sc-flaky": (["lookup_order"], 7, "2026-11-01", "2026-12-21"),
    "order-status": (["lookup_order"], 30, "2026-12-11", "2026-12-14"),
    "address-change": (["lookup_order"], 31, "2026-12-10", "2026-12-12"),
    "sc-slow": (["lookup_order"], 32, "2026-12-12", "2026-12-15"),
    "sc-flaky-2": (["lookup_order"], 33, "2026-12-12", "2026-12-13"),
    "sc-costly": (["lookup_order"], 34, "2026-12-11", "2026-12-12"),
}
#: The day the agent's code is committed, before every recorded run.
AGENT_WRITTEN = "2026-10-01T12:00:00Z"
#: The conversations of the five not seen, and their first day and last.
OF_NOT_SEEN = (160, "2026-12-10", "2026-12-15")

REFUNDS = '''"""The example agent's refunds. Made up."""


def issue_refund(order):
    order["refunded"] = True
    return order
'''
REFUNDS_TABLE = '''
[depends.refunds-api]
kind = "service"
repo = "cs-agents"
paths = ["agent/refunds.py"]
tools = ["issue_refund"]
version_from = "git"
deploys = "branch"
cited = ["cs-agents:agent/refunds.py:4"]
'''
ENV = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
       **{f"GIT_{who}_{what}": value for who in ("AUTHOR", "COMMITTER")
          for what, value in (("NAME", "A. Tester"), ("EMAIL", "a.tester@example.invalid"))}}


def git(folder: Path, *args: str, at: str | None = None) -> str:
    env = ENV if at is None else {**ENV, "GIT_AUTHOR_DATE": at, "GIT_COMMITTER_DATE": at}
    return subprocess.run(["git", "-c", "commit.gpgsign=false", *args], cwd=folder, env=env, check=True, capture_output=True, text=True).stdout


def commit(folder: Path, message: str, at: str | None = None) -> None:
    git(folder, "add", "-A")
    git(folder, "commit", "-q", "-m", message, at=at)


def once(text: str, old: str, new: str) -> str:
    assert text.count(old) == 1, f"the fixture holds {old!r} {text.count(old)} times"
    return text.replace(old, new)


def lay(folder: Path, more: Sequence[str] = ()) -> None:
    """Make the fixture's repo the two-service system above, with `more` scenarios after its
    eight, committed and accepted as it stands, and its clock the real one: the runs a job makes
    are dated by the real clock."""
    repo = folder / "repo"
    setup = repo / "poisson.toml"
    text = setup.read_text(encoding="utf-8")
    text = re.sub(r"\n\[depends\.notifier\]\n(?:.+\n)+", "\n", text)
    text = once(text, 'calls = ["orders-api", "policy-store", "notifier"]', 'calls = ["orders-api", "policy-store"]')
    text = once(text, 'tools = ["lookup_order", "check_policy", "issue_refund"]', 'tools = ["lookup_order", "check_policy"]')
    text = once(text, "replicates = 3", f"replicates = {EACH}")
    text = once(text, "\n[cloud]\n", REFUNDS_TABLE + "\n[cloud]\n")
    for name in more:
        text = once(text, '\n[[scenarios]]\nid = "sc-costly"\n', f'\n[[scenarios]]\nid = "{name}"\ninput = {{ order_id = "7" }}\n\n[[scenarios]]\nid = "sc-costly"\n')
        text = once(text, '"sc-flaky-2", ', f'"sc-flaky-2", "{name}", ') if name == more[0] else once(text, ', "sc-costly"]', f', "{name}", "sc-costly"]')
    setup.write_text(text, encoding="utf-8")
    tools = repo / "agent" / "tools.py"
    tools.write_text(tools.read_text(encoding="utf-8").split("\n\ndef issue_refund")[0].rstrip() + "\n", encoding="utf-8")
    (repo / "agent" / "refunds.py").write_text(REFUNDS, encoding="utf-8")
    app = repo / "agent" / "app.py"
    app.write_text(app.read_text(encoding="utf-8").replace("from agent import tools", "from agent import refunds, tools")
                   .replace("tools.issue_refund", "refunds.issue_refund"), encoding="utf-8")
    commit(repo, "refunds in a file of their own", at=AGENT_WRITTEN)
    record = repo / ".poisson" / "lab" / "registration.json"
    held = json.loads(record.read_text(encoding="utf-8"))
    now = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    held.update(repos={}, setup_sha256=hashlib.sha256(setup.read_bytes()).hexdigest(), accepted_at=now)
    record.write_text(json.dumps(held, indent=2) + "\n", encoding="utf-8")
    manifest = folder / "fixture.json"
    doc = json.loads(manifest.read_text(encoding="utf-8"))
    doc["clock"]["now"] = now
    manifest.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")


class Recorded(w.World):
    """The world above, with the baseline run to its end and committed as it then stands."""

    def __init__(self, tmp: Path, *, calls: Mapping[str, list[str] | None] = CALLS, more: Sequence[str] = (),
                 mutate: Callable[[Path], None] | None = None) -> None:
        def both(folder: Path) -> None:
            lay(folder, more)
            if mutate is not None:
                mutate(folder)

        super().__init__(tmp, mutate=both, script={**w.FAST, "replicates": EACH}, sweep=w.dry_run(cells=len(EIGHT) + len(more), replicates=EACH))
        self.backend.library.remove()
        git(self.folder, "status")   # the loader copied the repo: git looks at each file again
        tools = self.backend.tools
        (tools.data / "calls.json").write_text(json.dumps(dict(calls)), encoding="utf-8")
        tools.command("poisson-prove", str(STANDIN))
        self.first_day = datetime.now(UTC)
        self.baseline = self.run("baseline")
        self.last_day = datetime.now(UTC)

    def made(self, kind: str, **body: Any) -> dict[str, Any]:
        return self.api.post(f"/systems/{q(self.system)}/plans", {"kind": kind, **body}).must_be(201).json

    def run(self, kind: str, **body: Any) -> dict[str, Any]:
        plan = self.made(kind, **body)
        assert plan["ready"] is True, plan["not_ready"]
        job = self.wait(self.start(plan["name"]).must_be(202).json["name"])
        assert job["status"] == "done", job
        return job

    def edit(self, path: str, line: str) -> None:
        with (self.folder / path).open("a", encoding="utf-8") as file:
            file.write(line + "\n")

    def dated(self, held: Mapping[str, tuple[list[str], int, str, str]] = DATED) -> None:
        """Put runs of these days in the runs file, in the place of the baseline job's own: the
        first conversation of a scenario on its first day, and the rest on its last."""
        f7 = importlib.import_module("poisson_labs.downstream")
        facts = []
        for name, (tools, count, first, last) in held.items():
            for n in range(count):
                at = datetime.strptime(first if n == 0 else last, "%Y-%m-%d").replace(hour=9, minute=n % 60, tzinfo=UTC)
                facts.append(f7.RunFact(scenario=name, at=at, tools=tuple(tools)))
        written = f7.write_runs(str(self.folder / "poisson.toml"), core_changed_at=None, runs=facts)
        assert isinstance(written, str), written

    def outcomes(self) -> dict[str, str]:
        found = self.downstream()
        assert found.words.whole, found.words
        return {row["scenario"]: row["outcome"] for row in found.lists.scenarios.items}
