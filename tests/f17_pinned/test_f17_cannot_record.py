"""A pin plan on a system that cannot be recorded is held back as every other plan is.

A model client that does not take its address from the variable a run sets would call wherever
its code says, past the gateway. Every plan on such a system is `cannot_record`, and its
`not_ready` names the line the address is read at (`cite`), says why (`why`) and carries one
sentence. A pin plan, whose job records, says the same: the same keys, the same word, the same
line and the same sentence as a plan of another kind on the same folder.
"""

from __future__ import annotations

from typing import Any

import pytest

import f17_gateway as gw
from f17_support import SCENARIO

pytestmark = [pytest.mark.server]

LOCAL = "http://127.0.0.1:4000/v1"

#: A file of the system's folder with a model client whose address a run does not set, the line
#: to cite marked `# HERE`, and its word.
CLIENTS = {
    "fixed_address": f'''"""A check against a model server on this machine. Made up."""

from openai import OpenAI

client = OpenAI(base_url="{LOCAL}", api_key="made-up")  # HERE
''',
    "unset_address": '''"""A check against a model server on this machine. Made up."""

import os

from anthropic import Anthropic


def ask(text):
    client = Anthropic(base_url=os.environ["LLM_BASE_URL"])  # HERE
    return client.messages.create(model="claude-sonnet-4-5", max_tokens=64, messages=[{"role": "user", "content": text}])
''',
}


def lay(world: Any, why: str) -> str:
    text = CLIENTS[why]
    (world.folder / "local_check.py").write_text(text, encoding="utf-8")
    number = next(n for n, line in enumerate(text.splitlines(), start=1) if line.rstrip().endswith("# HERE"))
    return f"local_check.py:{number}"


def other_plan(world: Any) -> dict:
    """A plan of another kind on the same folder: a baseline of the same scenario."""
    reply = world.api.post(f"/systems/{world.s}/plans", {"kind": "baseline", "scenarios": [SCENARIO], "cap_usd": "1.00"})
    return reply.must_be(201).json


@pytest.mark.parametrize("why", sorted(CLIENTS))
def test_a_pin_plan_names_the_line_and_the_word_of_a_client_that_cannot_be_recorded(worlds: Any, why: str) -> None:
    """A pin plan on a folder with a model client on an address a run does not set:
    `cannot_record`, with `cite` (the file and line), `why` and a sentence that names the line,
    each the same as a baseline plan's on that folder; and it does not start."""
    world = worlds()
    cite = lay(world, why)
    plan = world.planned()
    not_ready = plan["not_ready"]
    assert plan["ready"] is False and not_ready["reason"] == "cannot_record", not_ready
    assert (not_ready.get("cite"), not_ready.get("why")) == (cite, why), not_ready
    assert cite in not_ready["sentence"], not_ready
    other = other_plan(world)["not_ready"]
    assert other["reason"] == "cannot_record", other
    assert {key: not_ready.get(key) for key in ("reason", "sentence", "cite", "why", "next")} == \
        {key: other.get(key) for key in ("reason", "sentence", "cite", "why", "next")}
    world.start(plan["name"]).must_be_error(409, "refused", "not_ready")
    assert world.calls() == []


def test_a_pin_plan_the_recorder_cannot_record_says_the_other_plans_sentence(worlds: Any) -> None:
    """A pin plan on a system only the recorder says it cannot record: `cannot_record`, with a
    `cite` key and the sentence the other plans say when no line is known."""
    import importlib

    world = worlds(recorder=gw.Recorder(can=False, reason="cannot_record"))
    not_ready = world.planned()["not_ready"]
    assert not_ready["reason"] == "cannot_record" and "cite" in not_ready, not_ready
    said = importlib.import_module("poisson_labs.server._runs").SENTENCES
    cite = not_ready["cite"]
    assert not_ready["sentence"] == (said["cannot_record"].format(cite=cite) if cite else said["cannot_record_unread"]), not_ready
