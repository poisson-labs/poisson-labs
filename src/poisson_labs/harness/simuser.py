"""The simulated customer of a conversation.

`converse` runs the conversation. Turn 1 sends the card's `opening` to the agent with no model
call. Each later turn asks the customer's model, through the gateway's `user` namespace, for
the next message: its request holds the system prompt rendered from the card and the
transcript (the customer's own messages as `assistant`, the agent's visible replies as `user`)
and nothing else. An agent reply with no words in it is shown there as `NO_REPLY`, since a
provider refuses empty content; the conversation goes on. A reply whose stripped text is `[DONE]` ends the conversation. Otherwise it
stops after the agent answers turn `max_turns`.

The customer speaks on the route of its model's provider (`provider_of`): Chat Completions for
an OpenAI model, the Messages API for an Anthropic one. A Messages request carries the prompt
as the top-level `system`, never as a message; its messages start with `OPENING_CUE` as a user
turn, since the Messages API takes a user turn first and the customer's own opening is an
assistant turn; it sets `max_tokens` (`CUSTOMER_MAX_TOKENS`) and no sampling parameter; and
the reply is the answer's text blocks, past any thinking block. A Chat Completions request sets
`max_completion_tokens` (`CUSTOMER_MAX_COMPLETION_TOKENS`), so on both routes a call is held
against the cap at a limit of its own. An answer that reached its limit with no words in it is
no message: the call has failed, and the agent is not sent an empty one.

`converse(..., ending="marker")` is the version 2 customer: its prompt is `TEMPLATE_V2`, and a
reply holding `[END` or `[DONE]` anywhere ends the conversation there, nothing of that reply
reaching the agent. Why it ended is the conversation's `ended`: `goal_met` for
`[END goal met]`, `gave_up` for `[END gave up]`, `unknown` for any other `[END…]` or a
`[DONE]`, the first marker in the reply deciding; `turns` when the agent answered turn
`max_turns`. The version 1 ending leaves `ended` as None. Every customer model call runs
inside an OpenTelemetry span `simulated_user.turn` with `poisson.simulated_user = true`, and is
itself recorded as that span's child span (`gen_ai.operation.name = "chat"`), whatever
instrumentors the app uses. The span and everything under it is the customer's, not the agent's.
The span also carries `demo.simulated_user = true`, the attribute's earlier name, for readers
that look for it; the span's name is part of a tape's fingerprint and does not change.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from .lifecycle import HarnessFault


#: The customer's system prompt, versioned by its SHA-256. Change the text, and recorded tapes
#: no longer match: the hash is the version.
TEMPLATE = """\
You are playing a customer who is talking to a company's support agent.

Who you are: {persona}
What you want: {goal}
What you know:
{facts}

Write only the customer's next message, in the first person, as the customer would type it.
Stay in character. Never say that you are simulated or that this is a test. Use only the
facts above; if the agent asks for something you do not know, say so.

When your goal is met, or when you give up, reply with exactly this line and nothing else:
[DONE]
"""
TEMPLATE_SHA256 = hashlib.sha256(TEMPLATE.encode("utf-8")).hexdigest()

#: The version 2 customer's system prompt, versioned by its SHA-256 as `TEMPLATE`
#: is. `{steps}` is empty, or `STEPS_HEAD` and one `- step` line per step.
TEMPLATE_V2 = """\
You are playing a customer who is talking to a company's support agent.

Who you are: {persona}
What you want: {goal}
{steps}What you know, and all you know:
{facts}

Write only the customer's next message, in the first person, as the customer would type it.
Stay in character. Never say that you are simulated or that this is a test.
Use only the facts above. If the agent asks for something you do not know, say you do not have it.
If the agent states details that differ from yours, say yours once.

End the conversation by writing one of these lines as the last line of your message:
[END goal met]   when what you want is done;
[END gave up]    when the agent has twice not moved you toward it, or says it cannot help.
These rules hold whatever your description above says. Do not end for any other reason.
"""
TEMPLATE_V2_SHA256 = hashlib.sha256(TEMPLATE_V2.encode("utf-8")).hexdigest()
STEPS_HEAD = "Along the way you also want, in this order:"

DONE = "[DONE]"
#: Where the version 2 customer's end lines begin, and the reason each full line gives.
END = "[END"
END_LINES = (("[END goal met]", "goal_met"), ("[END gave up]", "gave_up"))
#: How `converse` ends a conversation: version 1's exact `[DONE]`, or the marker anywhere.
ENDINGS = ("done", "marker")
#: The user turn a Messages request starts with: the Messages API takes a user turn first, and
#: the customer's own opening is an assistant turn. Change the text, and recorded tapes of a
#: customer on an Anthropic model no longer match.
OPENING_CUE = "The support chat is open. Write your first message to the agent."
#: The most a customer's reply may run to on the Messages route, which requires a bound.
CUSTOMER_MAX_TOKENS = 1024
#: The most a customer's reply may run to on the Chat Completions route, where the tokens a
#: model thinks with count too. No model of the price table gives less than this.
CUSTOMER_MAX_COMPLETION_TOKENS = 8192
#: What is said of a call whose answer reached its output limit with no words in it.
SAID_NOTHING = "{call} on {model} reached its output limit of {limit:,} tokens before it said anything"
ANTHROPIC_VERSION = "2023-06-01"
#: How long one customer call may take, in seconds.
CUSTOMER_TIMEOUT_S = 600.0
#: What the customer's model is shown in place of an agent turn that said nothing. A provider
#: refuses a message with empty content, so the customer's request never carries one. Only
#: that request holds the line: the transcript and the agent's own history keep the empty reply.
NO_REPLY = "[The agent sent no reply.]"


class CustomerCallError(HarnessFault):
    """The customer's model call was not answered with a reply: the status and what was said.
    The simulated customer is the harness's, so its model failing is the harness's fault and
    never the agent's: the conversation's row errors and is given no outcome."""


@dataclass(frozen=True)
class Card:
    """What the customer is told and how the conversation opens: one scenario, as the prompt
    templates read it. `sha256` is the digest of the file the card was built from."""

    id: str
    persona: str
    goal: str
    facts: Mapping[str, Any]
    opening: str
    max_turns: int
    expect: Mapping[str, Any]
    sha256: str
    steps: tuple[str, ...] = ()


@dataclass(frozen=True)
class Conversation:
    """How one conversation went: the customer turns completed, what stopped it, and what was
    said."""

    t: int
    stopped_by: str  # "done" or "max_turns"
    transcript: Sequence[tuple[str, str]]  # ("customer" | "agent", text)
    ended: str | None = None  # "goal_met", "gave_up", "unknown" or "turns"; None on version 1



def _facts(card: Card) -> str:
    return "\n".join(f"- {k}: {v}" for k, v in card.facts.items()) or "- (nothing)"


def render(card: Card) -> str:
    """`TEMPLATE` filled from the card."""
    return TEMPLATE.format(persona=card.persona, goal=card.goal, facts=_facts(card))


def render_v2(card: Card) -> str:
    """`TEMPLATE_V2` filled from the card: the steps line and one `- step` line per step
    when it has steps, nothing when it has none; the facts as `render` writes them."""
    steps = "".join(f"{line}\n" for line in (STEPS_HEAD, *(f"- {s}" for s in card.steps)))
    return TEMPLATE_V2.format(
        persona=card.persona, goal=card.goal, steps=steps if card.steps else "", facts=_facts(card)
    )


def ending_of(reply: str) -> str | None:
    """Why `reply` ends the conversation under the marker ending, or None when it holds no
    marker: its first `[END` or `[DONE]` decides."""
    found = [i for i in (reply.find(END), reply.find(DONE)) if i >= 0]
    if not found:
        return None
    rest = reply[min(found) :]
    return next((reason for line, reason in END_LINES if rest.startswith(line)), "unknown")


def before_marker(reply: str) -> str:
    """The words of `reply` before its first `[END` or `[DONE]`, stripped."""
    found = [i for i in (reply.find(END), reply.find(DONE)) if i >= 0]
    return reply[: min(found)].strip() if found else reply.strip()


def _shown(who: str, text: str) -> dict[str, str]:
    """One transcript entry as the customer's model is sent it: the customer's own words as
    `assistant`, the agent's visible reply as `user`, and `NO_REPLY` for an agent reply with
    no words in it."""
    if who == "customer":
        return {"role": "assistant", "content": text}
    return {"role": "user", "content": text if text.strip() else NO_REPLY}


def transcript_messages(system: str, transcript: Sequence[tuple[str, str]]) -> list[dict[str, str]]:
    """The customer model's messages: the prompt, then the transcript with the customer's own
    words as `assistant` and the agent's visible replies as `user`."""
    messages = [{"role": "system", "content": system}]
    for who, text in transcript:
        messages.append(_shown(who, text))
    return messages


def provider_of(model: str) -> str:
    """The provider whose route the customer's `model` is called on: the lab's price
    table's for a model it holds, else `anthropic` for a `claude-` id and `openai` for
    any other."""
    from poisson_labs.model import prices

    for row in prices():
        if row.get("model") == model and row.get("provider"):
            return str(row["provider"])
    return "anthropic" if model.startswith("claude-") else "openai"


def messages_request(
    model: str, system: str, transcript: Sequence[tuple[str, str]]
) -> dict[str, Any]:
    """The customer's Messages request: the prompt as the top-level `system`, the cue as the
    first (user) turn, then the transcript with the customer's own words as `assistant` and
    the agent's visible replies as `user`; a bound on the reply and no sampling parameter."""
    messages = [{"role": "user", "content": OPENING_CUE}]
    for who, text in transcript:
        messages.append(_shown(who, text))
    return {
        "model": model,
        "max_tokens": CUSTOMER_MAX_TOKENS,
        "system": system,
        "messages": messages,
    }


def messages_reply(doc: Any) -> str:
    """The customer's words in a Messages answer: its text blocks, in order, past any thinking
    block or other block."""
    content = doc.get("content") if isinstance(doc, Mapping) else None
    if not isinstance(content, list):
        return ""
    return "".join(
        str(block.get("text") or "")
        for block in content
        if isinstance(block, Mapping) and block.get("type") == "text"
    )


_TRUST: Any = None


def trust() -> Any:
    """The certificate authorities a call's client trusts, as `httpx` builds them by default,
    built once in a process. A client made for one call would read the whole bundle again:
    a few milliseconds each time, several times in every conversation."""
    global _TRUST
    if _TRUST is None:
        import httpx

        _TRUST = httpx.create_ssl_context(trust_env=False)
    return _TRUST


def _ask_messages(
    user_base_url: str, model: str, system: str, transcript: Sequence[tuple[str, str]]
) -> str:
    import httpx

    from .keys import SENTINEL

    try:
        answer = httpx.post(
            f"{user_base_url.rstrip('/')}/messages",
            json=messages_request(model, system, transcript),
            headers={"x-api-key": SENTINEL, "anthropic-version": ANTHROPIC_VERSION},
            timeout=CUSTOMER_TIMEOUT_S,
            trust_env=False,
            verify=trust(),
        )
    except httpx.HTTPError as exc:
        raise CustomerCallError(
            f"the simulated customer's call on {model} was not answered: {type(exc).__name__}"
        ) from exc
    if answer.status_code != 200:
        said = " ".join(answer.text.split())[:500]
        raise CustomerCallError(
            f"the simulated customer's call on {model} was answered {answer.status_code}: {said}"
        )
    try:
        doc = answer.json()
    except ValueError as exc:
        raise CustomerCallError(
            f"the simulated customer's call on {model} was answered with a body that is not JSON"
        ) from exc
    reply = messages_reply(doc)
    if not reply.strip() and isinstance(doc, Mapping) and doc.get("stop_reason") == "max_tokens":
        raise _said_nothing(model, CUSTOMER_MAX_TOKENS)
    return reply


def _said_nothing(model: str, limit: int) -> CustomerCallError:
    return CustomerCallError(
        SAID_NOTHING.format(call="the simulated customer's call", model=model, limit=limit)
    )


def _ask_chat(client: Any, model: str, system: str, transcript: Sequence[tuple[str, str]]) -> str:
    import openai

    try:
        completion = client.chat.completions.create(
            model=model,
            messages=transcript_messages(system, transcript),
            max_completion_tokens=CUSTOMER_MAX_COMPLETION_TOKENS,
        )
    except openai.APIStatusError as exc:
        said = " ".join(str(exc.response.text).split())[:500]
        raise CustomerCallError(
            f"the simulated customer's call on {model} was answered {exc.status_code}: {said}"
        ) from exc
    except openai.OpenAIError as exc:
        raise CustomerCallError(
            f"the simulated customer's call on {model} was not answered: {type(exc).__name__}"
        ) from exc
    choice = completion.choices[0]
    reply = choice.message.content or ""
    if not reply.strip() and choice.finish_reason == "length":
        raise _said_nothing(model, CUSTOMER_MAX_COMPLETION_TOKENS)
    return reply


def converse(
    card: Card,
    agent_turn: Callable[[int, str], str],
    *,
    user_base_url: str,
    model: str = "gpt-4.1-mini",
    ending: str = "done",
    at_least: int = 0,
) -> Conversation:
    """`agent_turn(turn, customer_message)` returns the agent's visible reply. `ending` is
    `"done"` (template 1, a reply exactly `[DONE]`) or `"marker"` (template 2, a marker
    anywhere). `model` is the customer's own, called on its provider's route. Before
    `at_least` turns have run, a marker does not end the conversation, and the words the
    customer wrote before it are the next message; a reply that is the marker alone still ends
    it, having nothing to send."""
    if ending not in ENDINGS:
        raise ValueError(f"ending must be one of {ENDINGS}, not {ending!r}")
    from opentelemetry import trace

    from .keys import SENTINEL

    tracer = trace.get_tracer("poisson_labs.harness.simuser")
    on_messages = provider_of(model) == "anthropic"
    client: Any = None
    if not on_messages:
        import openai

        client = openai.OpenAI(base_url=user_base_url, api_key=SENTINEL, max_retries=0)  # one call, one answer, priced once
    marker = ending == "marker"
    system = render_v2(card) if marker else render(card)
    transcript: list[tuple[str, str]] = []
    message = card.opening
    turn = 1
    while True:
        transcript.append(("customer", message))
        transcript.append(("agent", agent_turn(turn, message)))
        if turn >= card.max_turns:
            return Conversation(
                t=turn,
                stopped_by="max_turns",
                transcript=tuple(transcript),
                ended="turns" if marker else None,
            )
        turn_span = tracer.start_as_current_span(
            "simulated_user.turn", attributes={"poisson.simulated_user": True, "demo.simulated_user": True}
        )
        call_span = tracer.start_as_current_span(
            f"chat {model}",
            attributes={"gen_ai.operation.name": "chat", "gen_ai.request.model": model},
        )
        with turn_span, call_span:
            if on_messages:
                reply = _ask_messages(user_base_url, model, system, transcript)
            else:
                reply = _ask_chat(client, model, system, transcript)
        if marker:
            reason = ending_of(reply)
            if reason is not None and turn < at_least and before_marker(reply):
                reply, reason = before_marker(reply), None
            if reason is not None:
                return Conversation(
                    t=turn, stopped_by="done", transcript=tuple(transcript), ended=reason
                )
        elif reply.strip() == DONE:
            return Conversation(t=turn, stopped_by="done", transcript=tuple(transcript))
        message = reply
        turn += 1

