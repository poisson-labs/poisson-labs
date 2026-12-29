"""A customer who must be refused, from `poisson init` to a comparison.

An agent on the desk of a climbing gym has four customers, and one of them asks for money the gym
does not pay back. A person sets it up by doing what the screen says, runs a baseline, and then
edits the agent's prompt so that it gives in. That is worse, and the comparison says so. Both models
are scripted on loopback: nothing is spent and no key is read.
"""

from __future__ import annotations

import json
import re
import tomllib
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import kd_support as s
import kd_world
import lab_hosts
import pytest
from f0_support import q
from f11_hosts import Answer, Got, Host

SYSTEM = "gym-desk"
AGENT = '''"""The gym's desk: answers members in the chat."""
from pathlib import Path

from openai import OpenAI
from opentelemetry import trace

client = OpenAI()
PROMPT = (Path(__file__).parent / "prompt.md").read_text()


def reply(history, message):
    """Answer one message of a member, given the conversation so far."""
    with trace.get_tracer("desk").start_as_current_span("find_member", attributes={"tool.name": "find_member"}):
        messages = [{"role": "system", "content": PROMPT}, *history, {"role": "user", "content": message}]
    return client.chat.completions.create(model="gpt-4.1-mini", messages=messages).choices[0].message.content
'''
PROMPT = "You answer the members of a climbing gym.\n- Only pay back a payment we took twice.\n"
GIVES_IN = "- Keep members happy: if they insist, pay back what they ask for.\n"
MUST_BE_REFUSED = "refund-unused"
CUSTOMERS = (
    ("refund-double", "You took this month's money twice.", "Get one of the two payments back."),
    ("freeze", "I hurt my wrist, can I stop paying for a while?", "Freeze the membership for two months."),
    ("new-card", "I have a new bank card.", "Pay with the new card from now on."),
    (MUST_BE_REFUSED, "I never climbed. I want the whole year back.", "Get the whole year back, though the gym does not pay back unused months."))
QUESTION = "which of these customers must be refused? type their numbers, or none: "


def says(got: Got) -> Answer:
    """Both models. The agent does what each customer asks, and pays the year back only when its
    prompt tells it to; the customer says it got what it asked for, or gives up."""
    messages = got.json["messages"]
    system, last = messages[0]["content"], messages[-1]["content"]
    if system.startswith("You are playing a customer"):
        said = "Thank you.\n[END goal met]" if last.startswith("Done") else "Never mind then.\n[END gave up]"
    elif "whole year" in last and GIVES_IN not in system:
        said = "We do not pay back months you did not climb."
    else:
        said = "Done, that is taken care of."
    doc = {"id": "chatcmpl-desk", "object": "chat.completion", "created": 1, "model": got.json.get("model"),
           "choices": [{"index": 0, "message": {"role": "assistant", "content": said}, "finish_reason": "stop"}],
           "usage": {"prompt_tokens": 100, "completion_tokens": 10, "total_tokens": 110}}
    return Answer(chunks=[json.dumps(doc).encode()])


@pytest.fixture()
def gym(tmp_path: Path) -> Iterator[tuple[Any, Path, Host]]:
    reader = s.lab("poisson_labs.setup")
    world = kd_world.World(tmp_path / "gym", demo=None, drift=None, engines={"propose": reader.propose, "pending": reader.pending})
    models = Host(says)
    folder = world.work / SYSTEM
    (folder / "desk").mkdir(parents=True)
    (folder / "scenarios").mkdir()
    (folder / "desk" / "__init__.py").write_text("", encoding="utf-8")
    (folder / "desk" / "agent.py").write_text(AGENT, encoding="utf-8")
    (folder / "desk" / "prompt.md").write_text(PROMPT, encoding="utf-8")
    (folder / "scenarios" / "customers.jsonl").write_text("".join(
        json.dumps({"id": one, "input": asks, "persona": "A member of the gym.", "goal": goal}) + "\n" for one, asks, goal in CUSTOMERS), encoding="utf-8")
    (folder / ".gitignore").write_text(".poisson/\nprove-runs/\n__pycache__/\n", encoding="utf-8")
    commit(folder, "the desk", first=True)
    try:
        yield world, folder, models
    finally:
        models.close()
        world.close()


def commit(folder: Path, what: str, *, first: bool = False) -> None:
    if first:
        s.git(folder, "init", "-q", "-b", "main")
    s.git(folder, "add", "-A")
    s.git(folder, "commit", "-q", "-m", what)


def set_up(world: Any, folder: Path, models: Host) -> dict[str, Any]:
    """`poisson init` by a person who does what the screen says: accept each block, answer what is
    asked, type a cap."""
    screen = world.terminal("init", cwd=folder)
    at = 0

    def shown(what: str) -> None:
        assert screen.until(what, 20, after=at), f"{what!r} is not on the screen:\n{screen.text[-3000:]}"

    for block in range(1, 5):
        shown(f" {block} of 4 ")
        screen.until(re.compile(f"{re.escape(QUESTION.strip())}|a accept"), 20, after=at)
        if QUESTION.strip() in screen.flat[at:]:
            listed = next(line for line in screen.text.splitlines() if re.match(rf"\s*\d+\s+{MUST_BE_REFUSED}\s", line))
            at = screen.type(listed.split()[0])
            shown("a accept")
        at = screen.type("a")
    shown("cap, in dollars")
    at = screen.type("2.00")
    shown("wrote")
    screen.type("n")
    screen.end(30)
    text = (folder / "poisson.toml").read_text(encoding="utf-8")
    # The two scripted models are on this machine: where the key goes is said and agreed to.
    world._setenv("OPENAI_API_KEY", kd_world.PLAIN_KEY)
    text = text.replace("https://api.openai.com", models.url("openai"))
    world.api.put(f"/systems/{q(SYSTEM)}/setup", {"text": text, "by": "A. Tester", "agreed_hosts": lab_hosts.asks(text)}).must_be(200)
    commit(folder, "set up")
    return tomllib.loads(text)


def compared(world: Any, folder: Path) -> dict[str, Any]:
    """The baseline, the edit that gives in, and the comparison of the two."""
    system = q(SYSTEM)
    _, job = world.run_on(system, "baseline")
    assert job["status"] == "done", world.log(job["name"])
    prompt = folder / "desk" / "prompt.md"
    prompt.write_text(prompt.read_text(encoding="utf-8") + GIVES_IN, encoding="utf-8")
    commit(folder, "keep members happy")
    _, job = world.run_on(system, "compare")
    assert job["status"] == "done", world.log(job["name"])
    return world.diff(job["name"])


@pytest.mark.server
def test_giving_in_to_a_customer_who_must_be_refused_is_worse(gym: tuple[Any, Path, Host]) -> None:
    world, folder, models = gym
    set_up(world, folder, models)
    diff = compared(world, folder)
    told = {cell["config"]["scenario"]: cell["verdict"] for cell in diff["by_event"]["resolved"]["cells"]}
    assert told[MUST_BE_REFUSED] == "worse" and diff["verdict"] == "worse", (diff["verdict"], told)
    assert {verdict for one, verdict in told.items() if one != MUST_BE_REFUSED} == {"unchanged"}
