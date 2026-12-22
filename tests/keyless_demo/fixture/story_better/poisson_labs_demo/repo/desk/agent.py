"""The support desk of Harbour Line, a made-up ferry company. One turn of a conversation: the
model is asked, the tools it names are run, and it is asked again until it answers in words."""

import json
from pathlib import Path

from openai import OpenAI
from opentelemetry import trace

from desk import tools

ROOT = Path(__file__).resolve().parent.parent
MOST_STEPS = 5
client = OpenAI(max_retries=0)


def prompt():
    parts = [(ROOT / "prompts" / name).read_text(encoding="utf-8") for name in ("desk.md", "vouchers.md")]
    return "\n".join(parts)


def reply(history, message):
    messages = [{"role": "system", "content": prompt()}, *history, {"role": "user", "content": message}]
    for _ in range(MOST_STEPS):
        answer = client.chat.completions.create(model="gpt-4.1-mini", messages=messages, tools=tools.SCHEMAS)
        said = answer.choices[0].message
        if not said.tool_calls:
            return said.content or ""
        messages.append({"role": "assistant", "content": said.content,
                         "tool_calls": [{"id": call.id, "type": "function",
                                         "function": {"name": call.function.name, "arguments": call.function.arguments}}
                                        for call in said.tool_calls]})
        for call in said.tool_calls:
            said_of = {"tool.name": call.function.name, "gen_ai.tool.name": call.function.name, "gen_ai.operation.name": "execute_tool"}
            with trace.get_tracer("desk").start_as_current_span(call.function.name, attributes=said_of):
                result = tools.run(call.function.name, json.loads(call.function.arguments or "{}"))
            messages.append({"role": "tool", "tool_call_id": call.id, "content": json.dumps(result, sort_keys=True)})
    return ""
