"""`poisson approve NAME --cap AMOUNT`: the step a plan held back for its cap names.

A plan held back because its estimate is over its cap (`over_cap`), or because its cap cannot
hold one call (`cap_under_hold`), names `poisson approve NAME --cap <amount>` as its next step.
At a terminal that line makes the plan again under the cap typed, shows it and asks the plan's
one question; only a `y` starts it. Away from a terminal (a script, a coding agent's shell) the
cap is not sent: a cap is raised by a person, at a terminal.

The cap a person gives at `poisson approve` is the cap the run holds. When `poisson approve`
walks a file no person accepted, the cap typed there is the one the plan made again carries,
whatever cap the plan was first asked for.
"""

from __future__ import annotations

import ast
import json
import re
import shlex
from pathlib import Path
from typing import Any

import pytest

import f9_repos as repos
import f9_support as s

SRC = Path(__file__).resolve().parents[2] / "src" / "poisson_labs"


def _over_cap(lab: Any, tmp_path: Path) -> tuple[repos.Repo, dict[str, Any]]:
    """An accepted repo, and a smoke plan on it held back because its estimate is over its cap."""
    repo = repos.chat(tmp_path / repos.SYSTEM)
    lab.up(repo.folder)
    plan = lab.plan(repos.SYSTEM, cap_usd="0.0001").must_be(201).json
    told = plan["not_ready"] or {}
    assert told.get("reason") == "over_cap", told
    assert told["next"] == f"poisson approve {plan['name']} --cap <amount>", told["next"]
    return repo, plan


def _o23_bodies(lab: Any, since: int) -> list[dict[str, Any]]:
    return [json.loads(c["body"] or "{}") for c in lab.proxy.seen[since:] if s.call_id(c["method"], c["path"]) == "O23"]


def test_the_step_an_over_cap_plan_names_makes_it_again_under_the_cap_typed_and_asks(served, tmp_path: Path) -> None:
    lab = served()
    repo, plan = _over_cap(lab, tmp_path)
    mark = lab.mark()
    term = s.Term(["approve", plan["name"], "--cap", "5.00"], env=lab.environ(), cwd=repo.folder)
    term.wait_for(s.RUN_IT)
    shown = s.plain(term.out)
    assert "cap $5.00" in shown, shown[-1500:]
    sent = lab.calls(since=mark)
    assert "O24" not in sent, sent
    assert [body.get("cap_usd") for body in _o23_bodies(lab, mark)] == ["5.00"], sent
    term.key("n")
    term.end()
    assert "O24" not in lab.calls(since=mark), "a plan started without a y"


def test_a_cap_is_not_sent_away_from_a_terminal(served, tmp_path: Path) -> None:
    """In a script or a coding agent's shell, `--cap` sends nothing and says it is a person's to
    give, at a terminal."""
    lab = served()
    repo, plan = _over_cap(lab, tmp_path)
    mark = lab.mark()
    done = s.poisson("approve", plan["name"], "--cap", "5.00", env=lab.environ(), cwd=repo.folder)
    assert done.returncode == 1, (done.returncode, done.stdout, done.stderr)
    assert "terminal" in done.stdout, done.stdout
    sent = lab.calls(since=mark)
    assert "O23" not in sent and "O24" not in sent, sent


@pytest.mark.parametrize("line", ["approve {name} --cap", "approve {name} --cap -1", "approve {name} --cap lots",
                                  "approve {name} 5.00", "approve --cap 5.00 {name}"])
def test_a_line_with_no_amount_or_a_word_out_of_place_is_the_command_line_refused(served, tmp_path: Path, line: str) -> None:
    lab = served()
    repo, plan = _over_cap(lab, tmp_path)
    mark = lab.mark()
    done = s.poisson(*shlex.split(line.format(name=plan["name"])), env=lab.environ(), cwd=repo.folder)
    assert done.returncode == 2, (done.returncode, done.stdout, done.stderr)
    assert "O23" not in lab.calls(since=mark)


def _next_steps() -> list[str]:
    """Every next step naming `poisson approve` that the lab's code writes, as written."""
    found: list[str] = []
    for path in SRC.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.JoinedStr):
                text = "".join(part.value if isinstance(part, ast.Constant) else "{x}" for part in node.values)
                if text.startswith("poisson approve "):
                    found.append(text)
    return found


def test_every_approve_step_the_lab_prints_is_a_line_the_command_takes() -> None:
    """Each `poisson approve …` step, with its plan's name and an amount put in, is read by the
    command's own parser as a plan's name and, where it names one, a cap."""
    import importlib

    setup_cli = importlib.import_module("poisson_labs.setup_cli")
    steps = _next_steps()
    assert any("--cap <amount>" in step for step in steps), steps
    for step in steps:
        words = shlex.split(re.sub(r"\{x\}", "a-plan-1", step).replace("<amount>", "5.00"))[2:]
        name, cap = setup_cli.approve_line(words)
        assert name == "a-plan-1", step
        assert cap == ("5.00" if "--cap" in step else None), step


def test_the_cap_typed_in_the_walk_is_the_cap_of_the_plan_made_again(served, tmp_path: Path) -> None:
    """A plan was asked for under one cap on a file no person accepted. `poisson approve` walks
    the file, the person types 2.00: the plan made again, and asked about, holds 2.00."""
    lab = served()
    repo = repos.chat(tmp_path / repos.SYSTEM)
    proposal = s.propose(repo.folder)
    (repo.folder / "poisson.toml").write_text(proposal["text"], encoding="utf-8")
    name = lab.register(repo.folder)["name"]
    plan = lab.plan(name, cap_usd="50.00").must_be(201).json
    assert plan["not_ready"]["reason"] == "setup_unaccepted"
    mark = lab.mark()
    term = s.Term(["approve", plan["name"]], env=lab.environ(), cwd=repo.folder)
    term.read(quiet=1.5, limit=60)
    for _ in s.BLOCKS[:3]:
        term.key("a")
    term.key("a")
    term.wait_for(s.CAP_PROMPT)
    term.line("2.00")
    term.wait_for(s.RUN_IT)
    shown = s.plain(term.out)
    asked = shown[shown.rindex("cap $"):]
    assert asked.startswith("cap $2.00"), shown[-1500:]
    assert [body.get("cap_usd") for body in _o23_bodies(lab, mark)] == ["2.00"], lab.calls(since=mark)
    term.key("n")
    term.end()


#: A `[cap] usd` in each spelling TOML reads, and the cap the server reads from it. The walk does
#: not ask for a cap when the file holds one, so the cap the plan made again carries is the one the
#: file holds as the server reads it, however it is spelled.
CAP_SPELLINGS = [
    ("[cap]\nusd = 3\n", "3"),
    ("[cap]\nusd = 2.50  # the most one run may spend\n", "2.50"),
    ("[ cap ]\nusd=4.00\n", "4.00"),
    ("[cap]\nusd = 1_000\n", "1000"),
    ("[cap]\nusd = 1_0.00\n", "10"),
    ('[cap]\n"usd" = 2.00\n', "2"),
    ("[cap]\n'usd' = 2.00\n", "2"),
    ("[cap]\nusd = +2.00\n", "2"),
    ("[cap]\nusd = 2e0\n", "2"),
    ("[cap]\nusd = 2.0000000\n", "2"),
    ("TOP:cap = { usd = 2.00 }\n", "2"),
    ("TOP:cap.usd = 2.00\n", "2"),
]

#: A `[cap] usd` TOML reads that the money rule refuses: the file does not validate, so the plan is
#: held back for that, and no plan is made again under any cap.
REFUSED_CAPS = ["[cap]\nusd = 0\n", "[cap]\nusd = -1.00\n", '[cap]\nusd = "2.00"\n', "[cap]\nusd = true\n",
                "[cap]\nusd = 0.0000001\n", "[cap]\nusd = inf\n", "[cap]\nusd = nan\n"]


def _with_cap_block(text: str, block: str) -> str:
    """The proposal's text with its bare `[cap]` table replaced by `block`; a block marked `TOP:`
    is written before the first table instead, where a top-level key stands."""
    lines = text.splitlines(keepends=True)
    start = next(i for i, one in enumerate(lines) if one.strip() == "[cap]")
    end = next((i for i in range(start + 1, len(lines)) if lines[i].lstrip().startswith("[")), len(lines))
    rest = lines[:start] + lines[end:]
    if not block.startswith("TOP:"):
        return "".join(rest).rstrip("\n") + "\n\n" + block
    first = next(i for i, one in enumerate(rest) if one.lstrip().startswith("["))
    return "".join(rest[:first]) + block[len("TOP:"):] + "\n" + "".join(rest[first:])


def _walk_all_four(lab: Any, tmp_path: Path, block: str, *, held: str = "setup_unaccepted") -> tuple[s.Term, dict[str, Any], int]:
    """A file no person accepted, holding `block` as its cap, and a plan asked for under $50.00 on
    it, held back for `held`; `poisson approve` started and every block accepted."""
    import tomllib

    repo = repos.chat(tmp_path / repos.SYSTEM)
    text = _with_cap_block(s.propose(repo.folder)["text"], block)
    tomllib.loads(text)
    (repo.folder / "poisson.toml").write_text(text, encoding="utf-8")
    name = lab.register(repo.folder)["name"]
    plan = lab.plan(name, cap_usd="50.00").must_be(201).json
    assert plan["not_ready"]["reason"] == held, plan["not_ready"]
    mark = lab.mark()
    term = s.Term(["approve", plan["name"]], env=lab.environ(), cwd=repo.folder)
    term.read(quiet=1.5, limit=60)
    for _ in s.BLOCKS:
        term.key("a")
    return term, plan, mark


@pytest.mark.parametrize(("block", "cap"), CAP_SPELLINGS, ids=[b for b, _ in CAP_SPELLINGS])
def test_the_cap_the_file_holds_in_any_spelling_is_the_cap_of_the_plan_made_again(served, tmp_path: Path, block: str,
                                                                                    cap: str) -> None:
    """The file holds its cap, spelled as TOML allows; the plan was asked for under $50.00. After
    the walk, the plan made again holds the file's cap, never the $50.00."""
    from decimal import Decimal

    lab = served()
    term, plan, mark = _walk_all_four(lab, tmp_path, block)
    try:
        term.wait_for(s.RUN_IT)
        sent = [body.get("cap_usd") for body in _o23_bodies(lab, mark)]
        assert len(sent) == 1 and sent[0] is not None and Decimal(sent[0]) == Decimal(cap), (sent, lab.calls(since=mark))
        shown = s.plain(term.out)
        asked = shown[shown.rindex("cap $") + len("cap $"):].split()[0].replace(",", "")
        assert Decimal(asked) == Decimal(cap), shown[-1500:]
    finally:
        term.key("n")
        term.end()
    assert "O24" not in lab.calls(since=mark), "a plan started without a y"


@pytest.mark.parametrize("block", REFUSED_CAPS)
def test_a_cap_the_money_rule_refuses_makes_no_plan_again(served, tmp_path: Path, block: str) -> None:
    """The file's `[cap] usd` is one the server reads as no cap: the plan is held back because the
    file does not validate, and `poisson approve` neither makes it again under the cap it was first
    asked for nor starts it."""
    lab = served()
    term, plan, mark = _walk_all_four(lab, tmp_path, block, held="setup_invalid")
    code = term.end()
    sent = lab.calls(since=mark)
    assert code == 1, (code, s.plain(term.out)[-1500:])
    assert "O23" not in sent and "O24" not in sent, sent
