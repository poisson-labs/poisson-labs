"""The first run of six ordinary systems, each as a person has it after `poisson init`: which have
an agent version, which have none, and the line that says what to do (AV.74, AV.76, AV.115).

The setup is the lab's own proposal for the files, with what `init` leaves a person to type: the
scenarios, the outcomes and the cap. The lab's record of the checkout names no repository, as
`init` leaves it. The agent's one call goes to a stand-in host on this machine.
"""

from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Any

import f21_repos as repos
import f21_rules as rules
import pytest
from f21_world import kept, none_for, said

from poisson_labs import setup, words

AGENT = '''from openai import OpenAI
from opentelemetry import trace
%s

client = OpenAI()


def answer(question: str) -> str:
    with trace.get_tracer("desk").start_as_current_span("look_up", attributes={"tool.name": "look_up"}):
        pass
    out = client.chat.completions.create(
        model="gpt-4.1", messages=[{"role": "system", "content": %s}, {"role": "user", "content": question}])
    return out.choices[0].message.content
'''
BRIEF = AGENT % ("", '"Be brief."')
#: Each shape: the system's folder in its repository, its files, the files its version covers, and
#: the file its first run finds nobody named.
SHAPES: dict[str, tuple[str, dict[str, str], tuple[str, ...], str | None]] = {
    "one file": ("", {"main.py": BRIEF}, ("main.py",), None),
    "a file with prompts beside it": ("", {
        "main.py": AGENT % ("from pathlib import Path\n\nSAID = (Path(__file__).parent / 'prompts/refunds.md').read_text()", "SAID"),
        "prompts/refunds.md": "Be kind.\n"}, ("main.py", "prompts/refunds.md"), None),
    "a file with a prompt named at run time": ("", {
        "main.py": AGENT % ("import os\nfrom pathlib import Path\n\nWHICH = os.environ.get('DESK_PROMPT', 'refunds')\n"
                            "SAID = (Path(__file__).parent / f'prompts/{WHICH}.md').read_text()", "SAID"),
        "prompts/refunds.md": "Be kind.\n"}, ("main.py",), "prompts/refunds.md"),
    "a file with a helper beside it": ("", {
        "main.py": AGENT % ("from helper import SAID", "SAID"), "helper.py": 'SAID = "Be kind."\n'}, ("helper.py", "main.py"), None),
    "a package under src": ("", {
        "src/desk/__init__.py": "", "src/desk/agent.py": AGENT % ("from desk.text import SAID", "SAID"), "src/desk/text.py": 'SAID = "Be kind."\n',
        "pyproject.toml": '[project]\nname = "desk"\nversion = "0"\n'}, ("src/desk/__init__.py", "src/desk/agent.py", "src/desk/text.py"), None),
    "a package with prompts beside it": ("", {
        "desk/__init__.py": "", "desk/agent.py": AGENT % ("from pathlib import Path\n\nSAID = Path('prompts/refunds.md').read_text()", "SAID"),
        "prompts/refunds.md": "Be kind.\n"}, ("desk/__init__.py", "desk/agent.py", "prompts/refunds.md"), None),
    "a folder of a larger repository": ("app", {"main.py": BRIEF, "../main.py": "print('another program')\n", "../README.md": "Two programs.\n"},
                                        ("app/main.py",), None),
}


def as_init_leaves_it(folder: Path) -> dict[str, Any]:
    """The lab's proposal for a folder, with what a person types into it."""
    doc = tomllib.loads(setup.propose(folder)["text"])
    named = doc["system"]["name"]                     # the folder's, where the test's server has a name for it already
    doc["system"]["name"] = repos.SYSTEM
    doc["depends"] = {repos.SYSTEM if part == named else part: held for part, held in doc["depends"].items()}
    doc["cap"] = {"usd": 1.0}
    doc["scenarios"] = [{"id": "refund", "input": "I want a refund."}]
    doc["axes"]["scenario"]["values"] = ["refund"]
    doc["outcomes"] = {"success": "resolved", "failure": ["unresolved"], "default": "unresolved"}
    doc["rule"] = [{"outcome": "resolved", "when": "result_contains", "value": "reply to"}]
    return doc


@pytest.mark.parametrize("shape", SHAPES)
def test_av_74_the_first_run_of(worlds: Any, shape: str) -> None:
    """AV.74 and AV.76: a first run has a version when the agent opens only what `init` named. When it
    opens another file the run has none, one line says which file, and the next run has a version
    once the file is named."""
    place, files, code, unnamed = SHAPES[shape]
    world = worlds(place=place, files=files, proposed=as_init_leaves_it, here=None)
    assert world.desk.agent["paths"] in (["src"], ["desk", "prompts/refunds.md"], ["main.py"], ["main.py", "prompts/refunds.md"], ["helper.py", "main.py"],
                                         ["app/main.py"]), "init named something else"
    record = world.full_run(["refund"])
    lines = [line.text for line in words.baseline(world.answered(), {"name": world.sys}).lines]
    if unnamed is not None:
        assert said(record) == none_for("files_not_named", unnamed)
        assert [line for line in lines if unnamed in line and "no agent version" in line], lines
        world.change(lambda doc: world.desk.agent["paths"].append(unnamed))
        record, code = world.full_run(["refund"]), (*code, unnamed)
        lines = [line.text for line in words.baseline(world.answered(), {"name": world.sys}).lines]
    held = kept(world, record)
    assert held["identity"] == rules.expected(world.top, world.desk.doc, code)
    assert held["at_commit"] is (unnamed is None), "an edit to `poisson.toml` that is not committed is not the commit's"
    assert not [line for line in lines if "no agent version" in line], lines
