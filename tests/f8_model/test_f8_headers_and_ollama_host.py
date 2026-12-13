"""Three things the lab holds beside the frozen files, each in its own group of tests:

- **Custom headers** (`test_f8_r1_*`). The lab also shuts out `ANTHROPIC_CUSTOM_HEADERS` and
  `OPENAI_CUSTOM_HEADERS`: what a provider's package reads from them never leaves the machine,
  and cannot stand in the key's place. (So for the organisation and project variables OpenAI's
  package reads.)
- **`OLLAMA_HOST=0.0.0.0`** (`test_f8_r2_*`) is this machine. Ollama's own FAQ sets it so to
  share Ollama, and it is on this machine all the same; the lab asks it at its loopback address,
  on the port named. This takes the one case `0.0.0.0:11434` out of the frozen list of addresses
  that point away (`test_f8_ollama.py`).
- **Started programs** (`test_f8_r3_*`). F8.5's "any program" covers the `uname -p` and the
  `file -b` that OpenAI's package has Python start. The watch still refuses them; here they are
  counted.
"""

from __future__ import annotations

import pytest
from f8_support import (
    ALREADY,
    API_PROVIDERS,
    AWAY,
    KEYS,
    NOT_RUNNING,
    QUESTION,
    ROUTE_OK,
    TAG,
    WORD_OK,
    Box,
    as_json,
    ask,
    credential,
    lines_of,
    ollama_reply,
    pulling,
    ready,
    reply,
    route_request,
    wait_for,
    word_request,
)

PLANT = "F8PLANT-custom-header-3e5a7c9b1d"


def _wire(provider: str) -> str:
    return "openai" if provider.startswith("url") else provider


def _both(box: Box, provider: str) -> list:
    fake = box.use(provider)
    before = len(fake.calls())
    fake.script(reply(_wire(provider), as_json(ROUTE_OK)), reply(_wire(provider), as_json(WORD_OK)))
    chosen = box.choose()
    assert ask(chosen, route_request()).command == "/downstream"
    assert ask(chosen, word_request()).sentences == tuple(WORD_OK["sentences"])
    made = fake.calls()[before:]
    assert len(made) == 2
    return made


# --- custom headers ------------------------------------------------------------------------------

CUSTOM = {"anthropic": "ANTHROPIC_CUSTOM_HEADERS", "openai": "OPENAI_CUSTOM_HEADERS", "url-key": "OPENAI_CUSTOM_HEADERS", "url": "OPENAI_CUSTOM_HEADERS"}


@pytest.mark.parametrize("provider", ["anthropic", "openai", "url-key", "url"])
def test_f8_r1_a_header_planted_in_the_custom_headers_variable_is_not_sent(box: Box, provider: str) -> None:
    box.patch.setenv(CUSTOM[provider], f"X-Planted: {PLANT}\nX-Other: {PLANT}-two")
    for call in _both(box, provider):
        assert "x-planted" not in call.headers and "x-other" not in call.headers
        assert PLANT not in call.text


@pytest.mark.parametrize("provider", ["anthropic", "openai", "url-key"])
def test_f8_r1_a_planted_header_cannot_stand_in_the_keys_place(box: Box, provider: str) -> None:
    box.patch.setenv(CUSTOM[provider], f"Authorization: Bearer {PLANT}\nx-api-key: {PLANT}\nX-Api-Key: {PLANT}")
    key = None
    for call in _both(box, provider):
        key = KEYS[box.saved()["key_env"]]
        assert credential(call) == key, "the request did not carry the lab's key"
        assert PLANT not in call.text
        assert sum(1 for value in call.headers.values() if key in value) == 1
    assert key is not None


def test_f8_r1_an_address_given_no_key_is_sent_none_whatever_is_planted(box: Box) -> None:
    box.patch.setenv("OPENAI_CUSTOM_HEADERS", f"Authorization: Bearer {PLANT}\nApi-Key: {PLANT}")
    for call in _both(box, "url"):
        assert PLANT not in call.text
        assert "authorization" not in call.headers and "x-api-key" not in call.headers and "api-key" not in call.headers


@pytest.mark.parametrize("provider", ["openai", "url-key"])
def test_f8_r1_openais_organisation_and_project_variables_are_not_sent(box: Box, provider: str) -> None:
    box.patch.setenv("OPENAI_ORG_ID", f"org-{PLANT}")
    box.patch.setenv("OPENAI_PROJECT_ID", f"proj-{PLANT}")
    for call in _both(box, provider):
        assert PLANT not in call.text
        assert "openai-organization" not in call.headers and "openai-project" not in call.headers


def test_f8_r1_one_providers_variable_does_not_touch_the_other(box: Box) -> None:
    box.patch.setenv("OPENAI_CUSTOM_HEADERS", f"X-Planted: {PLANT}")
    box.patch.setenv("ANTHROPIC_CUSTOM_HEADERS", f"X-Planted: {PLANT}")
    for provider in ("anthropic", "openai"):
        for call in _both(box, provider):
            assert PLANT not in call.text


@pytest.mark.parametrize("provider", ["anthropic", "openai"])
def test_f8_r1_the_request_still_says_what_the_package_needs_it_to(box: Box, provider: str) -> None:
    """Shutting the variable out takes nothing of the package's own away."""
    box.patch.setenv(CUSTOM[provider], f"X-Planted: {PLANT}")
    for call in _both(box, provider):
        assert call.headers["content-type"].startswith("application/json")
        assert call.headers["user-agent"]
        if provider == "anthropic":
            assert call.headers["anthropic-version"]


def test_f8_r1_the_harness_sees_a_package_left_to_read_the_variable(box: Box) -> None:
    """The plant is one Anthropic's package does send when it is left to."""
    import anthropic
    from f8_support import anthropic_reply

    box.patch.setenv("ANTHROPIC_CUSTOM_HEADERS", f"X-Planted: {PLANT}")
    box.patch.setenv("ANTHROPIC_BASE_URL", box.url.address)
    box.url.script(anthropic_reply("{}"))
    client = anthropic.Anthropic(api_key="not-a-key", max_retries=0, timeout=5)
    client.messages.create(model="claude-haiku-5-5", max_tokens=8, messages=[{"role": "user", "content": "hello"}])
    client.close()
    (call,) = box.url.calls()
    assert call.headers["x-planted"] == PLANT
    box.url.seen.clear()


# --- OLLAMA_HOST=0.0.0.0 -------------------------------------------------------------------------

ANY = ["0.0.0.0:{port}", "http://0.0.0.0:{port}", "http://0.0.0.0:{port}/"]


@pytest.mark.parametrize("form", ANY)
def test_f8_r2_an_ollama_host_of_0_0_0_0_is_this_machine(box: Box, form: str) -> None:
    box.ollama.has()
    box.patch.setenv("OLLAMA_HOST", form.format(port=box.ollama.port))
    assert lines_of(box.step())[-1] == ALREADY
    line = box.doctor()[0]
    assert line.startswith("ollama            0.12.11 · answering at ") and line.endswith(f":{box.ollama.port}"), line
    chosen = box.choose()
    assert chosen is not None and chosen.name == TAG
    box.ollama.script(ollama_reply(as_json(ROUTE_OK)))
    assert ask(chosen, route_request()).command == "/downstream"


def test_f8_r2_it_is_asked_at_the_loopback_address_and_no_other(box: Box) -> None:
    box.ollama.has()
    box.patch.setenv("OLLAMA_HOST", f"0.0.0.0:{box.ollama.port}")
    lines_of(box.step())
    lines_of(box.command())
    box.doctor()
    box.home_line()
    box.ollama.script(ollama_reply(as_json(ROUTE_OK)))
    ask(box.choose(), route_request())
    assert box.watch.connects, "nothing was asked"
    assert {(entry["host"], entry["port"]) for entry in box.watch.connects} == {("127.0.0.1", box.ollama.port)}
    assert box.watch.refused == [] and box.watch.lookups == []
    assert AWAY not in "\n".join([*lines_of(box.step()), *box.doctor(), box.home_line()])


def test_f8_r2_with_no_port_it_is_ollamas_own(box: Box) -> None:
    box.patch.setenv("OLLAMA_HOST", "0.0.0.0")
    assert lines_of(box.step())[-1] == NOT_RUNNING
    assert {(entry["host"], entry["port"]) for entry in box.watch.connects} == {("127.0.0.1", 11434)}
    assert box.ollama.seen == []


def test_f8_r2_a_pull_goes_to_it(box: Box) -> None:
    box.patch.setenv("OLLAMA_HOST", f"0.0.0.0:{box.ollama.port}")
    step = box.step()
    assert step.question == QUESTION
    assert step.yes() == (pulling(),)
    assert wait_for(lambda: ready() in box.download().lines)
    assert len(box.ollama.calls("/api/pull")) == 1


@pytest.mark.parametrize("host", ["0.0.0.1:11434", "0.0.0.0.example.com:11434", "http://0.0.0.0@10.0.0.5:11434", "10.0.0.0:11434", "255.255.255.255:11434"])
def test_f8_r2_nothing_else_that_looks_like_it_is(box: Box, host: str) -> None:
    box.patch.setenv("OLLAMA_HOST", host)
    assert lines_of(box.step())[-1] == AWAY
    assert box.doctor()[0] == "ollama            OLLAMA_HOST points away from this machine"
    assert box.choose() is None
    assert box.watch.connects == [] and box.watch.lookups == []


# --- started programs ----------------------------------------------------------------------------


def _every_start(box: Box) -> list:
    """Every program something tried to start, the two `platform` probes too."""
    return box.watch.of("start")


@pytest.mark.parametrize("provider", API_PROVIDERS)
def test_f8_r3_an_api_call_starts_no_program_not_even_pythons_own_probes(box: Box, provider: str) -> None:
    _both(box, provider)
    assert _every_start(box) == [], "a program was started while a provider was asked"


@pytest.mark.parametrize("provider", API_PROVIDERS)
def test_f8_r3_in_a_fresh_python_too(box: Box, provider: str) -> None:
    """The package asks about the machine the first time it is used in a process, so the first
    use is held in a process of its own."""
    box.set_keys()
    fake = box.use(provider)
    fake.script(reply(_wire(provider), as_json(ROUTE_OK)))
    ran = box.child(
        """
m = M.choose(environ=environ, state_dir=state)
commands = (M.Command(name="/downstream", forms=("/downstream PATH",), line="what a change can reach"),)
r = m.route(M.RouteRequest(question="what does prompts/refunds.md reach?", commands=commands, last=None), cancel=Event())
out["route"] = r.command
"""
    )
    assert ran.result == {"route": "/downstream"}, ran.err[-2000:]
    assert _every_start(box) == [], "a program was started in the child"


def test_f8_r3_choosing_and_showing_an_api_starts_none(box: Box) -> None:
    box.set_keys()
    for args in (["api", "anthropic", "claude-haiku-5-5"], ["api", "openai", "gpt-standin"], ["api", box.url_base(), "local-standin"], []):
        lines_of(box.command(*args))
        box.doctor()
        box.home_line()
        box.choose()
    assert _every_start(box) == []


def test_f8_r3_the_harness_sees_openais_package_start_them_when_left_to(box: Box) -> None:
    """Left to itself in a fresh Python, OpenAI's package has Python try to start a program to
    describe the machine. The watch refuses it and writes it down."""
    from f8_support import openai_reply

    box.url.script(openai_reply("{}"))
    ran = box.child(
        f"""
import openai
client = openai.OpenAI(api_key="not-a-key", base_url={box.url_base()!r}, max_retries=0, timeout=5)
client.chat.completions.create(model="local-standin", messages=[{{"role": "user", "content": "hello"}}])
out["ok"] = True
"""
    )
    assert ran.result == {"ok": True}, ran.err[-2000:]
    started = [entry.get("argv") for entry in _every_start(box)]
    assert any(argv and argv[0] in ("uname", "file") for argv in started), started
    box.watch.seen.clear()
    box.url.seen.clear()
