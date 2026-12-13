"""F11.37 for an Agents SDK app whose agent is given a model object.

`can_record` answers from the setup read. An agent given LiteLLM's `LitellmModel` makes its own
calls and never reads the base-address variable the lab sets, so its calls would pass the
gateway by: not recorded, not counted, not held by the cap. Such a system cannot be recorded,
and the citation is the line that gives the model. The SDK's OpenAI model built on an OpenAI
client that reads its address from the environment calls through that client and can be.
"""

from __future__ import annotations

from pathlib import Path

import pytest

import f11_support as s

pytestmark = pytest.mark.unit

APP = '''"""The shop's agent, on the OpenAI Agents SDK. Made up."""

{imports}

{bound}
shop = Agent(name="shop", instructions="Help with orders.", model={model})


def answer(message):
    """Answer one customer message."""
    result = Runner.run_sync(shop, message)
    return {{"status": "resolved" if result.final_output else "escalated"}}
'''


def lay(folder: Path, *, imports: str, bound: str, model: str) -> tuple[Path, str]:
    """A made-up Agents SDK system, and the citation of its agent's line."""
    text = APP.format(imports=imports, bound=bound, model=model)
    (folder / "agent").mkdir(parents=True)
    (folder / "agent" / "__init__.py").write_text("", encoding="utf-8")
    (folder / "agent" / "app.py").write_text(text, encoding="utf-8")
    (folder / "scenarios").mkdir()
    (folder / "scenarios" / "cases.jsonl").write_text('{"id": "order-status", "input": "Where is order 7?"}\n', encoding="utf-8")
    line = next(n for n, row in enumerate(text.splitlines(), 1) if row.startswith("shop = Agent("))
    return folder, f"agent/app.py:{line}"


def test_f11_37_an_agent_on_litellm_cannot_be_recorded(tmp_path: Path) -> None:
    """F11.37: a system whose Agents SDK agent is given `LitellmModel(...)` is `cannot_record`,
    cited at the agent's line, where the model object is given."""
    folder, agent_line = lay(tmp_path / "shop", bound="",
                             imports="from agents import Agent, Runner\nfrom agents.extensions.models.litellm_model import LitellmModel",
                             model='LitellmModel(model="anthropic/claude-sonnet-4-5")')
    recorder = s.recorder()
    assert recorder.can_record(folder) == (False, "cannot_record")
    assert recorder.cited(folder) == agent_line


def test_f11_37_an_agent_on_the_sdks_openai_model_over_a_known_client_can_be_recorded(tmp_path: Path) -> None:
    """F11.37: the SDK's `OpenAIChatCompletionsModel` built on an `AsyncOpenAI` client that reads
    its address from the environment can be recorded."""
    folder, _ = lay(tmp_path / "shop", bound="client = AsyncOpenAI()\n",
                    imports="from openai import AsyncOpenAI\nfrom agents import Agent, OpenAIChatCompletionsModel, Runner",
                    model='OpenAIChatCompletionsModel(model="gpt-4.1", openai_client=client)')
    recorder = s.recorder()
    assert recorder.can_record(folder) == (True, None)
    assert recorder.cited(folder) is None
