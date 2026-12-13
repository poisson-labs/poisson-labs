"""The chat's setup walk shows the setup check's problems with the proposed file, each at the
block it belongs to.

A proposal in which the read found no entry kind, or no scenario, is one a run's loader refuses;
the walk asks the setup check about the proposed text and shows each problem under its block
(`[entry]` and `[system]` under the system block, `[[scenarios]]` and `[axes]` under the
scenarios block, `[outcomes]` and `[[rule]]` under the outcomes block, `[cap]` under the cap's),
with its line when it has one. A proposal with no problem shows none, and the walk is otherwise
unchanged. Nothing here runs a server: the lab is a stand-in that answers the walk's calls.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import pytest

TEXT = (
    'schema = "poisson.setup/2"\n\n[system]\nname = "shop-agent"\nid = "shop-agent"\n\n'
    '[[scenarios]]  # confirm\nid = "refund-simple"\ninput = "I want my money back."\n\n'
    '[outcomes]  # confirm\nsuccess = "resolved"\nfailure = ["escalated"]\ndefault = "escalated"\n\n[cap]\n'
)


@dataclass
class Reply:
    status: int
    body: Any

    @property
    def ok(self) -> bool:
        return 200 <= self.status < 300


@dataclass
class StandInLab:
    problems: list[dict[str, Any]]
    calls: list[tuple[str, str, Any]] = field(default_factory=list)

    def post(self, path: str, body: Any = None) -> Reply:
        self.calls.append(("POST", path, body))
        if path.endswith("/setup/proposals"):
            return Reply(202, {"name": "read-1"})
        if path == "/setup/check":
            return Reply(200, {"schema": "poisson.api.setup_check/1", "problems": self.problems})
        return Reply(404, {})

    def get(self, path: str) -> Reply:
        self.calls.append(("GET", path, None))
        blocks = [{"block": name, "findings": [], "not_found": []} for name in ("system", "scenarios", "outcomes", "cap")]
        return Reply(200, {"status": "done", "result": {"proposal": {"text": TEXT, "blocks": blocks}}})


@dataclass
class Out:
    script: bool = True


@dataclass
class Session:
    out: Out = field(default_factory=Out)
    said: list[Any] = field(default_factory=list)

    def emit(self, items: list[Any]) -> None:
        self.said.extend(items)


def _walk(problems: list[dict[str, Any]]) -> tuple[list[str], StandInLab]:
    from poisson_labs.chat._review import Review

    session, lab = Session(), StandInLab(problems)
    Review(session).propose(lab, "shop-agent")
    return [f"{item.prefix}{item.text}" for item in session.said], lab


def _block_of(lines: list[str], line: str) -> int:
    """The number of the block (1 to 4) under whose title a printed line stands."""
    at = lines.index(line)
    titles = [n for n, one in enumerate(lines[: at + 1]) if " of 4  " in one]
    return int(lines[titles[-1]].split(" of 4")[0].strip())


@pytest.mark.parametrize(("key", "block"), [("entry", 1), ("entry.kind", 1), ("hosts", 1), ("scenarios", 2),
                                            ("axes.scenario", 2), ("rule.when", 3), ("cap.usd", 4)])
def test_a_problem_is_shown_at_the_block_its_table_belongs_to(key: str, block: int) -> None:
    sentence = f"[{key.split('.')[0]}] is missing."
    lines, lab = _walk([{"line": None, "key": key, "sentence": sentence}])
    shown = [one for one in lines if sentence in one]
    assert len(shown) == 1, lines
    assert _block_of(lines, shown[0]) == block, lines
    assert ("POST", "/setup/check", {"system": "shop-agent", "text": TEXT}) in lab.calls


def test_a_problem_with_a_line_names_it() -> None:
    lines, _ = _walk([{"line": 7, "key": "scenarios.id", "sentence": "[scenarios] id: the value at this line is given twice."}])
    shown = [one for one in lines if "given twice" in one]
    assert shown == ["    problem  line 7  [scenarios] id: the value at this line is given twice."], lines


def test_a_proposal_with_no_problem_shows_none() -> None:
    lines, lab = _walk([])
    assert not any("problem" in one for one in lines), lines
    assert sum(1 for one in lines if " of 4  " in one) == 4


def test_the_walk_writes_nothing_in_script_mode() -> None:
    _, lab = _walk([{"line": None, "key": "entry", "sentence": "[entry] is missing."}])
    assert not any(method == "PUT" for method, _, _ in lab.calls)
