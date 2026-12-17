"""F11.37 for a model client the setup read does not follow.

The setup read follows clients bound to a name at a module's top. A client built inside a
function, handed straight to another call, or given to the Agents SDK as its default client or
provider is not read; when the read finds another client that reads its own variable, it says
the system is recordable. So the recorder also looks at every `OpenAI`, `AsyncOpenAI`,
`Anthropic`, `AsyncAnthropic` and `OpenAIProvider` built anywhere in the folder, by the same rule,
and a plan is held back when it finds one on an address a run does not set, with its line. A
file the agent never runs (a test, a script) is looked at too: such a plan is held back until
that line reads the variable or gives no address, which spends nothing.
"""

from __future__ import annotations

from typing import Any

import pytest

import f11_support as s
from f11_hosts import LocalServer

pytestmark = pytest.mark.server

ONE = ["order-status"]
LOCAL = "http://127.0.0.1:4000/v1"

#: A module the read follows: a top-level client that reads its own variable, and a function
#: that calls through it. Each case adds code after it; `# HERE` marks the line to cite.
READ = '''"""A second model call of the shop's agent. Made up."""

import os

from openai import OpenAI

client = OpenAI()


def summarize(text):
    """One line about a conversation."""
    reply = client.chat.completions.create(model="gpt-4.1-mini", messages=[{"role": "user", "content": text}])
    return reply.choices[0].message.content
'''

SDK = '''"""A helper agent of the shop's, on the Agents SDK. Made up."""

import os

from agents import Agent, OpenAIProvider, RunConfig, Runner, set_default_openai_client
from openai import AsyncOpenAI

helper = Agent(name="helper", instructions="One line.", model="gpt-4.1-mini")
'''

CASES = {
    "function-local-client": ("agent/summary.py", READ + '''

def translate(text):
    """The same line in French."""
    local = OpenAI(base_url=os.getenv("LLM_BASE_URL", "http://127.0.0.1:8000/v1"))  # HERE
    return local.chat.completions.create(model="gpt-4.1-mini", messages=[{"role": "user", "content": text}])
''', "unset_address"),
    "sdk-default-client-written": ("agent/helper.py", SDK + f'''
set_default_openai_client(AsyncOpenAI(base_url="{LOCAL}"))  # HERE


def summarize(text):
    """One line about a conversation."""
    return Runner.run_sync(helper, text).final_output
''', "fixed_address"),
    "sdk-default-client-other-variable": ("agent/helper.py", SDK + '''
set_default_openai_client(AsyncOpenAI(base_url=os.environ["LLM_BASE_URL"]))  # HERE


def summarize(text):
    """One line about a conversation."""
    return Runner.run_sync(helper, text).final_output
''', "unset_address"),
    "sdk-provider": ("agent/helper.py", SDK + f'''

def summarize(text):
    """One line about a conversation."""
    config = RunConfig(model_provider=OpenAIProvider(base_url="{LOCAL}"))  # HERE
    return Runner.run_sync(helper, text, run_config=config).final_output
''', "fixed_address"),
    "a-test-file": ("tests/test_smoke.py", f'''"""A smoke test against a model server on this machine. Made up."""

from openai import OpenAI


def test_the_local_model_answers():
    client = OpenAI(base_url="{LOCAL}", api_key="made-up")  # HERE
    assert client.models.list()
''', "fixed_address"),
    "a-script": ("scripts/eval_locally.py", '''"""Runs the scenarios against a model server on this machine. Made up."""

import os

from openai import OpenAI

client = OpenAI(base_url=os.getenv("EVAL_BASE_URL", "http://127.0.0.1:11434/v1"))  # HERE
''', "unset_address"),
}


def lay(world: Any, case: str, also_read: bool) -> str:
    """Lay a case's file into the world's system (with the module the read follows, when the
    case's file is not that module), commit it, and give back the line to cite."""
    path, text, _ = CASES[case]
    if also_read and path != "agent/summary.py":
        (world.folder / "agent" / "summary.py").write_text(READ, encoding="utf-8")
    target = world.folder / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    world.commit(f"add {path}")
    number = next(n for n, line in enumerate(text.splitlines(), start=1) if line.rstrip().endswith("# HERE"))
    return f"{path}:{number}"


@pytest.mark.parametrize("case", sorted(CASES))
def test_f11_37_a_client_the_read_does_not_follow_holds_back_a_plan(world: Any, case: str) -> None:
    """F11.37: beside a client the read follows and finds recordable, a client the read does not
    follow, on an address a run does not set, holds back a live plan: `cannot_record`, its word,
    and its line; the recorder says the same."""
    cite = lay(world, case, also_read=True)
    plan = world.planned(kind="baseline", scenarios=ONE)
    not_ready = plan["not_ready"]
    assert plan["ready"] is False and not_ready["reason"] == "cannot_record", not_ready
    assert (not_ready.get("why"), not_ready.get("cite")) == (CASES[case][2], cite), not_ready
    assert cite in not_ready["sentence"], not_ready
    assert s.recorder().can_record(world.folder) == (False, "cannot_record")


def test_f11_37_clients_on_their_own_variable_everywhere_stay_ready(world: Any) -> None:
    """F11.37: the look holds nothing back when every client it finds reads its own variable."""
    (world.folder / "agent" / "summary.py").write_text(READ + '''

def translate(text):
    """The same line in French."""
    local = OpenAI(base_url=os.getenv("OPENAI_BASE_URL", "http://127.0.0.1:8000/v1"))
    return local.chat.completions.create(model="gpt-4.1-mini", messages=[{"role": "user", "content": text}])
''', encoding="utf-8")
    world.commit("a second call on the run's variable")
    plan = world.planned(kind="baseline", scenarios=ONE)
    assert plan["ready"] is True, plan["not_ready"]
    assert s.recorder().can_record(world.folder) == (True, None)


def test_f11_37_a_local_arm_is_still_ready(worlds: Any) -> None:
    """F11.37 with F11.10: a `local` arm on a system whose clients read their own variable, the
    whole folder looked at, is ready and runs on the local model server."""
    local = LocalServer("llama3.2:latest")
    try:
        world = worlds(environ={"OLLAMA_HOST": f"127.0.0.1:{local.port}"})
        (world.folder / "agent" / "summary.py").write_text(READ, encoding="utf-8")
        world.commit("a second call on the run's variable")
        world.baseline(scenarios=ONE)
        plan, job = world.compare(arm={"kind": "local", "model": "llama3.2:latest"}, scenarios=ONE)
        assert plan["ready"] is True and job["status"] == "done", world.log(job["name"])
        assert [g for g in local.got if g.method == "POST"], "the local arm's calls did not reach the local server"
    finally:
        local.close()
