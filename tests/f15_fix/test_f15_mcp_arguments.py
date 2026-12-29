"""What the `plan` tool tells a coding agent to give is an argument of the tool, never a flag.

A coding agent calls the tool with arguments. A sentence that says "with --detect" or "with
--base" names something it cannot pass, so the tool says `max_mde` and `base`, and a next step
typed in the chat is said as a call of the tool or left to the person.
"""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path
from typing import Any

import pytest

import f15_support as f15
from f15_support import SELECTING

pytestmark = pytest.mark.mcp

FLAG = re.compile(r"(?<![\w-])--[a-z][a-z-]*")
SRC = Path(__file__).resolve().parents[2] / "src" / "poisson_labs"


def flags_in(made: Any) -> list[str]:
    """Every flag in a tool call's result: its structured content and its text block."""
    return FLAG.findall(json.dumps(made.structured, ensure_ascii=False)) + FLAG.findall(made.text)


def test_with_no_size_the_fix_plan_names_max_mde_and_its_form(world: Any, tmp_path: Path) -> None:
    tap = world.tap(tmp_path / "tap-home")
    [made] = f15.mcp_calls(world, tap, ("plan", {"kind": "fix", "failing_from": SELECTING}))
    refusal = made.structured["refusal"]
    assert made.structured["result"] == "bad_request" and refusal["reason"] == "no_detectable_change"
    assert "max_mde" in refusal["sentence"] and "a fraction" in refusal["sentence"] and '"0.10"' in refusal["sentence"]
    assert flags_in(made) == [], made.text


@pytest.mark.git
def test_with_the_old_code_unknown_the_fix_plan_names_base(worlds: Any, tmp_path: Path) -> None:
    """The selecting run ran on no commit. The plan is made, not ready, and every place the
    result says why names the tool's `base`: the answer's lines, `not_ready` and the plan's own
    document. The text block and the structured content still say the same thing."""
    world = worlds(selecting={"commit": None})
    tap = world.tap(tmp_path / "tap-home")
    [made] = f15.mcp_calls(world, tap, ("plan", {"kind": "fix", "failing_from": SELECTING, "max_mde": "0.10", "cap_usd": "5.00"}))
    result = made.structured
    assert result["result"] == "not_ready" and result["not_ready"]["reason"] == "old_commit_unknown"
    wanted = "so the old code is not known. Name it with base, the commit that holds the old code."
    assert result["not_ready"]["sentence"].endswith(wanted)
    assert any(line["sentence"].endswith(wanted) for line in result["answer"]["lines"]), result["answer"]
    assert result["plan"]["not_ready"]["sentence"].endswith(wanted)
    assert flags_in(made) == [], made.text
    assert made.doc == result, "the text block and the structured content differ"
    # The plan the server holds is the lab's own, flag and all: the chat and the terminal read it.
    held = world.api.get(f"/plans/{result['plan']['name']}").must_be(200).json
    assert held["not_ready"]["sentence"] == f15.REASONS["old_commit_unknown"]
    assert {**held, "not_ready": None} == {**result["plan"], "not_ready": None}


@pytest.mark.git
def test_a_fix_plan_made_with_base_says_so_without_a_flag(worlds: Any, tmp_path: Path) -> None:
    world = worlds(selecting={"commit": None})
    tap = world.tap(tmp_path / "tap-home")
    [made] = f15.mcp_calls(world, tap, ("plan", {"kind": "fix", "failing_from": SELECTING, "max_mde": "0.10", "cap_usd": "5.00",
                                                 "base": world.head}))
    assert made.structured["result"] == "planned", made.text
    old_code = [line["sentence"] for line in made.structured["answer"]["lines"] if line["about"] == "old_code"]
    assert len(old_code) == 1 and "the commit given as base" in old_code[0], made.structured["answer"]
    # The commands the lab itself ran are in `ran` and in the plan's document, as data. What the
    # tool says in its own sentences holds no flag.
    assert FLAG.findall(json.dumps(made.structured["answer"])) == [], made.structured["answer"]


def test_a_step_typed_in_the_chat_is_said_as_a_call_or_left_to_the_person() -> None:
    from poisson_labs import mcp_plan

    said = "Prove says the baseline is too small."
    assert mcp_plan.in_arguments("compare", "reaches_none", said, "/plan compare --all") == (said, "plan, kind compare, all true")
    sentence, step = mcp_plan.in_arguments("fix", "baseline_too_small", said, "/plan baseline --replicates 40")
    assert step is None and sentence.startswith(said) and "40 conversations per scenario" in sentence and not FLAG.search(sentence)
    assert mcp_plan.in_arguments("baseline", "over_cap", said, "/plan baseline --cap 9.00") == (said, "plan, kind baseline, cap_usd 9.00")
    assert mcp_plan.in_arguments("compare", "x", said, "/plan compare --all --cap 2.50") == (said, "plan, kind compare, all true, cap_usd 2.50")
    assert mcp_plan.in_arguments("compare", "x", said, "/plan compare --cap") == (said, None)
    # A chat step with a flag this tool has no words for is left out, never passed on.
    assert mcp_plan.in_arguments("fix", "other", said, "/plan fix --from x --detect 10") == (said, None)
    # A step with no flag, and a command for a terminal, are passed on as they are.
    assert mcp_plan.in_arguments("fix", "no_baseline", said, "/plan baseline") == (said, "/plan baseline")
    assert mcp_plan.in_arguments("compare", "no_cap", said, "poisson approve x") == (said, "poisson approve x")
    for kind, reason in (("fix", "no_detectable_change"), ("experiment", "no_detectable_change"), ("fix", "old_commit_unknown"),
                         ("pin", "no_scenario")):
        sentence, _ = mcp_plan.in_arguments(kind, reason, "the lab's own, with --detect", None)
        assert not FLAG.search(sentence), sentence
    assert "max_mde" in mcp_plan.NO_DETECTABLE_CHANGE and "max_mde" in mcp_plan.NO_SIZE_FOR_A_FIX
    assert " base," in mcp_plan.OLD_COMMIT_UNKNOWN and "scenario in pin_of" in mcp_plan.NO_PIN_SCENARIO


#: Modules whose every sentence is printed at a terminal or in the chat, and never by a tool.
TERMINAL_ONLY = ("cli.py", "look.py", "setup_cli.py", "pin_cli.py", "mcp_install.py", "_tools.py", "demo.py", "chat/", "model/",
                 "github/", "runs/_git.py")
#: A whole command for a terminal, or the label of a command the lab itself ran.
COMMAND = re.compile(r"(· |\. run: )?(poisson|poisson-[a-z]+|`poisson-[a-z]+) [a-z].*")


def HELP(text: str) -> bool:  # noqa: N802
    """The help `poisson mcp --help` prints at a terminal."""
    return text.startswith("Serves the lab's tools to a coding agent over standard input and output.")


def sentences_with_a_flag() -> dict[str, str]:
    """Every string in the lab's source, outside the terminal-only modules, that holds a flag:
    {where: the string}. Docstrings are left out."""
    found: dict[str, str] = {}
    for path in sorted(SRC.rglob("*.py")):
        name = path.relative_to(SRC).as_posix()
        if any(name == one or name.startswith(one) for one in TERMINAL_ONLY):
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        docs = {id(node.body[0].value) for node in ast.walk(tree)
                if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.body
                and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant)}
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docs:
                text = " ".join(node.value.split())
                if FLAG.search(text) and " " in text and not text.startswith("--"):
                    found[f"{name}:{node.lineno}"] = text
    return found


def test_every_sentence_of_the_lab_that_holds_a_flag_is_one_the_tools_put_in_their_own_words() -> None:
    """A search of the source, so a new sentence with a flag in it cannot reach a tool unseen.
    Each such string is one of: a whole command for a terminal; a step typed in the chat, which
    the plan tool turns into a call or leaves out and which the words layer writes in its
    reference form for the read tools; or a sentence the plan tool has its own words for."""
    from poisson_labs import mcp_plan
    from poisson_labs.words import _fix, _text

    own_words = {
        "A fix check needs the size of change it has to be able to see. Give it in points with --detect.": mcp_plan.NO_SIZE_FOR_A_FIX,
        "An experiment needs the size of change it has to be able to see. Give it in points with --detect.": mcp_plan.NO_DETECTABLE_CHANGE,
        "The run that found these conversations did not run on a commit, so the old code is not known. Name it with --base.":
            mcp_plan.OLD_COMMIT_UNKNOWN,
        _fix.REASONS["old_commit_unknown_edit"]: mcp_plan.EDIT_NEVER_COMMITTED,
        "Name the scenario whose outcome rule decides this conversation, with --scenario.": mcp_plan.NO_PIN_SCENARIO,
        _fix.OLD_CODE_BASE: _fix.OLD_CODE_BASE_REF,
        _fix.OLD_SIZE: _fix.OLD_SIZE_REF,
    }
    assert not any(FLAG.search(said) for said in own_words.values())
    assert not any(FLAG.search(said) for said in (_fix.NEXT_PIN_REF, _fix.NEXT_PLAN_PIN_REF, _fix.NEXT_PLAN_FIX_REF, _text.NEXT_WHOLE_RUN_REF))
    unseen = {where: text for where, text in sentences_with_a_flag().items()
              if not (COMMAND.fullmatch(text) or text.startswith("/") or text in own_words or where.startswith("mcp_server.py:") and HELP(text))}
    assert unseen == {}, unseen
    # Every chat step with a flag in it is one the plan tool does not pass on as it is.
    for text in sentences_with_a_flag().values():
        if text.startswith("/"):
            assert mcp_plan.in_arguments("compare", None, "said", text)[1] != text, text


def test_a_coding_agents_cap_above_the_files_is_brought_down_in_a_fix_plan(world: Any) -> None:
    """A fix plan too is held to the cap in poisson.toml, and says so. A person's is not."""
    file = world.planned(cap_usd=None)["cap_usd"]
    asked = {"kind": "fix", "failing_from": SELECTING, "max_mde": "0.10", "cap_usd": "5000.00"}
    held = world.api.with_(client="mcp").post(f"/systems/{world.s}/plans", asked).must_be(201).json
    assert held["cap_usd"] == file and held["says"][0].startswith("The cap asked for, $5000.00, is above the $"), held.get("says")
    typed = world.api.post(f"/systems/{world.s}/plans", asked).must_be(201).json
    assert typed["cap_usd"] == "5000.00" and "The cap asked for" not in str(typed.get("says")), typed.get("says")
