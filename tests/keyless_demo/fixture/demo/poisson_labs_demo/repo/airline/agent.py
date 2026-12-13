"""A made-up airline support agent. One turn of a conversation: the model is asked, the tools
it names are run, and it is asked again until it answers in words."""

import json
import os
from pathlib import Path

from openai import OpenAI
from opentelemetry import trace

from airline import tools

ROOT = Path(__file__).resolve().parent.parent
MODEL = "gpt-4.1-mini"
MOST_STEPS = 4


def prompt():
    parts = [(ROOT / "prompts" / name).read_text(encoding="utf-8") for name in ("system.md", "refunds.md")]
    return "\n".join(parts)


def turn(history, message):
    client = OpenAI(max_retries=0)
    messages = [{"role": "system", "content": prompt()}, *history, {"role": "user", "content": message}]
    for _ in range(MOST_STEPS):
        answer = client.chat.completions.create(model=os.environ.get("AIRLINE_MODEL", MODEL), messages=messages, tools=tools.SCHEMAS)
        said = answer.choices[0].message
        if not said.tool_calls:
            return said.content or ""
        messages.append({"role": "assistant", "content": said.content,
                         "tool_calls": [{"id": call.id, "type": "function",
                                         "function": {"name": call.function.name, "arguments": call.function.arguments}}
                                        for call in said.tool_calls]})
        for call in said.tool_calls:
            with trace.get_tracer("airline").start_as_current_span(call.function.name, attributes={"tool.name": call.function.name}):
                result = tools.run(call.function.name, json.loads(call.function.arguments or "{}"))
            messages.append({"role": "tool", "tool_call_id": call.id, "content": json.dumps(result, sort_keys=True)})
    return ""
