"""F8.8 to F8.14: any model API. The forms `/model api` takes; the key, read at each call and
handed over with the provider's own address; a key only to its own host, and printed nowhere;
the extra that is missing; the line that says what goes to a provider; what a question cost.

The providers' own packages are used as they are. `api.anthropic.com` and `api.openai.com`
reach a stand-in on this machine, behind a certificate of the tests' own authority; an
OpenAI-compatible address is a second stand-in on plain HTTP.
"""

from __future__ import annotations

import datetime
import os
import tomllib
from decimal import Decimal
from importlib import resources
from typing import Any

import pytest
from f8_support import (
    API_PROVIDERS,
    BAD_URL,
    EXAMPLE,
    KEY_VARIABLES,
    KEYS,
    MODEL_KEYS,
    MODELS,
    PROVIDER_HOSTS,
    ROUTE_OK,
    SCHEMA_ID,
    STRAY,
    UNPRICED,
    WORD_OK,
    Box,
    anthropic_reply,
    as_json,
    ask,
    credential,
    key_row,
    lab,
    leaks,
    lines_of,
    no_extra,
    no_key,
    notice,
    openai_reply,
    reply,
    route_request,
    word_request,
)

HTTPS = "https://llm.example.com/v1"


def _wire(provider: str) -> str:
    """Which shape a provider speaks."""
    return "openai" if provider.startswith("url") else provider


def _unchanged(box: Box, before: bytes | None = None) -> None:
    if before is None:
        assert not box.file.exists(), f"the choice changed: {box.saved()}"
    else:
        assert box.file.read_bytes() == before, "the choice changed"


# --- F8.8 -----------------------------------------------------------------------------------------


def test_f8_8_api_anthropic_with_no_model_prints_the_form_and_an_example_and_changes_nothing(box: Box) -> None:
    box.set_keys()
    step = box.command("api", "anthropic")
    text = "\n".join(lines_of(step))
    assert "/model api anthropic MODEL" in text
    assert EXAMPLE in text
    assert step.question is None
    _unchanged(box)
    assert box.choose() is None, "a model was picked"
    assert notice("Anthropic") not in text


@pytest.mark.parametrize("args", [["api"], ["api", "openai"], ["api", HTTPS], ["api", "http://127.0.0.1:8000/v1"]])
def test_f8_8_every_form_needs_its_model(box: Box, args: list[str]) -> None:
    box.set_keys()
    before = box.save("none")
    lines_of(box.command(*args))
    _unchanged(box, before)
    assert box.api.seen == [] and box.url.seen == []


def _chosen(box: Box) -> dict[str, Any]:
    saved = box.saved()
    assert saved is not None, "nothing was saved"
    return {key: value for key, value in saved.items() if key != "chosen_at"}


def test_f8_8_api_anthropic_model_is_taken(box: Box) -> None:
    box.set_keys("ANTHROPIC_API_KEY")
    lines_of(box.command("api", "anthropic", "claude-haiku-5-5"))
    assert _chosen(box) == {
        "schema": SCHEMA_ID,
        "kind": "api",
        "provider": "anthropic",
        "model": "claude-haiku-5-5",
        "url": None,
        "key_env": "ANTHROPIC_API_KEY",
    }
    chosen = box.choose()
    assert (chosen.name, chosen.where) == ("claude-haiku-5-5", "through Anthropic's API")


def test_f8_8_api_openai_model_is_taken(box: Box) -> None:
    box.set_keys("OPENAI_API_KEY")
    lines_of(box.command("api", "openai", "gpt-standin"))
    assert _chosen(box) == {
        "schema": SCHEMA_ID,
        "kind": "api",
        "provider": "openai",
        "model": "gpt-standin",
        "url": None,
        "key_env": "OPENAI_API_KEY",
    }
    chosen = box.choose()
    assert (chosen.name, chosen.where) == ("gpt-standin", "through OpenAI's API")


def test_f8_8_api_url_model_is_taken_with_and_without_key_env(box: Box) -> None:
    lines_of(box.command("api", HTTPS, "local-standin"))
    assert _chosen(box) == {
        "schema": SCHEMA_ID,
        "kind": "api",
        "provider": "url",
        "model": "local-standin",
        "url": HTTPS,
        "key_env": None,
    }
    chosen = box.choose()
    assert (chosen.name, chosen.where) == ("local-standin", "through llm.example.com")
    box.set_keys("LAB_URL_KEY")
    lines_of(box.command("api", HTTPS, "other-standin", "--key-env", "LAB_URL_KEY"))
    assert _chosen(box)["key_env"] == "LAB_URL_KEY" and _chosen(box)["model"] == "other-standin"


@pytest.mark.parametrize(
    "url",
    ["https://llm.example.com/v1", "https://10.0.0.5/v1", "http://127.0.0.1:8000/v1", "http://localhost:8000/v1", "http://[::1]:8000/v1", "http://127.4.5.6/v1"],
)
def test_f8_8_an_https_address_or_http_to_this_machine_is_taken(box: Box, url: str) -> None:
    text = "\n".join(lines_of(box.command("api", url, "local-standin")))
    assert BAD_URL not in text
    assert _chosen(box)["url"] == url
    assert box.watch.lookups == [], "choosing an address looked its name up"


@pytest.mark.parametrize(
    "url",
    [
        "http://llm.example.com/v1",
        "http://10.0.0.5:8000/v1",
        "http://127.0.0.1.example.com/v1",
        "http://localhost.example.com:8000/v1",
        "ftp://llm.example.com/v1",
        "llm.example.com/v1",
        "//llm.example.com/v1",
        "file:///etc/hosts",
        "https://",
        "bedrock",
    ],
)
def test_f8_8_any_other_address_is_refused_with_the_one_line(box: Box, url: str) -> None:
    before = box.save("none")
    step = box.command("api", url, "local-standin")
    assert BAD_URL in lines_of(step)
    _unchanged(box, before)
    assert box.watch.lookups == [] and box.url.seen == [] and box.api.seen == []


@pytest.mark.parametrize(
    "url",
    [
        "https://someone:F8PLANT-url-password@llm.example.com/v1",
        "https://someone@llm.example.com/v1",
        "https://:F8PLANT-url-password@llm.example.com/v1",
        "http://someone:F8PLANT-url-password@127.0.0.1:8000/v1",
    ],
)
def test_f8_8_an_address_holding_a_user_or_a_password_is_refused(box: Box, url: str) -> None:
    before = box.save("ollama")
    step = box.command("api", url, "local-standin")
    _unchanged(box, before)
    assert "F8PLANT-url-password" not in "\n".join(lines_of(step)), "the password was printed"
    assert box.watch.lookups == []


@pytest.mark.parametrize(
    "args",
    [
        ["api", "anthropic", "claude-haiku-5-5", "extra"],
        ["api", "anthropic", "claude-haiku-5-5", "--key-env", "LAB_URL_KEY"],
        ["api", "openai", "gpt-standin", "--key-env", "LAB_URL_KEY"],
        ["api", HTTPS, "local-standin", "--key-env"],
        ["api", HTTPS, "local-standin", "--key", "LAB_URL_KEY"],
        ["api", HTTPS, "local-standin", "LAB_URL_KEY"],
        ["api", HTTPS, "local-standin", "--key-env", "LAB_URL_KEY", "more"],
    ],
)
def test_f8_8_anything_that_is_not_one_of_the_three_forms_changes_nothing(box: Box, args: list[str]) -> None:
    box.set_keys()
    before = box.save("ollama")
    lines_of(box.command(*args))
    _unchanged(box, before)


def test_f8_8_choosing_an_api_asks_nothing_of_the_provider(box: Box) -> None:
    box.set_keys()
    lines_of(box.command("api", "anthropic", "claude-haiku-5-5"))
    lines_of(box.command("api", "openai", "gpt-standin"))
    lines_of(box.command("api", box.url_base(), "local-standin", "--key-env", "LAB_URL_KEY"))
    lines_of(box.command())
    box.doctor()
    box.home_line()
    box.choose()
    assert box.api.seen == [] and box.url.seen == []
    assert box.watch.lookups == []


# --- F8.9 -----------------------------------------------------------------------------------------


@pytest.mark.parametrize("provider", ["anthropic", "openai", "url-key"])
def test_f8_9_the_key_is_read_from_its_variable_at_each_call(box: Box, provider: str) -> None:
    fake = box.use(provider)
    variable = box.saved()["key_env"]
    fake.script(reply(_wire(provider), as_json(ROUTE_OK)), reply(_wire(provider), as_json(WORD_OK)))
    chosen = box.choose()
    assert ask(chosen, route_request()).command == "/downstream"
    second = KEYS[variable] + "-rotated"
    box.patch.setenv(variable, second)
    assert ask(chosen, word_request()).sentences == tuple(WORD_OK["sentences"])
    first_call, second_call = fake.calls()
    assert credential(first_call) == KEYS[variable]
    assert credential(second_call) == second, "the key was kept from the first call"


@pytest.mark.parametrize("provider", ["anthropic", "openai"])
def test_f8_9_the_request_goes_to_the_providers_own_address(box: Box, provider: str) -> None:
    fake = box.use(provider)
    fake.script(reply(provider, as_json(ROUTE_OK)))
    assert ask(box.choose(), route_request()).command == "/downstream"
    (call,) = fake.calls()
    assert call.host == PROVIDER_HOSTS[provider]
    assert call.headers["host"] == PROVIDER_HOSTS[provider]
    assert call.path == {"anthropic": "/v1/messages", "openai": "/v1/chat/completions"}[provider]
    assert [entry["host"] for entry in box.watch.lookups] == [PROVIDER_HOSTS[provider]] * len(box.watch.lookups)


def test_f8_9_a_url_is_asked_at_its_own_address(box: Box) -> None:
    fake = box.use("url")
    fake.script(openai_reply(as_json(ROUTE_OK)))
    assert ask(box.choose(), route_request()).command == "/downstream"
    (call,) = fake.calls()
    assert call.path == "/v1/chat/completions"
    assert call.headers["host"] == f"127.0.0.1:{fake.port}"
    assert box.api.seen == [] and box.watch.lookups == []


@pytest.mark.parametrize("provider", ["anthropic", "openai", "url-key"])
@pytest.mark.parametrize("how", ["unset", "empty"])
def test_f8_9_with_the_variable_unset_after_start_no_request_is_made(box: Box, provider: str, how: str) -> None:
    fake = box.use(provider)
    variable = box.saved()["key_env"]
    fake.script(reply(_wire(provider), as_json(ROUTE_OK)))
    chosen = box.choose()
    assert chosen is not None
    if how == "unset":
        box.patch.delenv(variable)
    else:
        box.patch.setenv(variable, "")
    assert ask(chosen, route_request()).command == "none"
    assert ask(chosen, word_request()).sentences is None
    assert fake.seen == []


def test_f8_9_with_the_key_unset_and_other_credentials_planted_the_choice_is_refused(box: Box) -> None:
    box.plant_stray()
    box.url.script(anthropic_reply(as_json(ROUTE_OK)))
    box.api.script(anthropic_reply(as_json(ROUTE_OK)))
    step = box.command("api", "anthropic", "claude-haiku-5-5")
    assert no_key("ANTHROPIC_API_KEY") in lines_of(step)
    _unchanged(box)
    assert box.choose() is None
    assert box.api.seen == [] and box.url.seen == []


@pytest.mark.parametrize("planted", ["everything", "the profile alone", "the token alone"])
def test_f8_9_a_saved_choice_with_the_key_unset_asks_nothing_whatever_else_is_planted(box: Box, planted: str) -> None:
    before = box.save("api", provider="anthropic", model="claude-haiku-5-5")
    if planted == "everything":
        box.plant_stray()
    elif planted == "the profile alone":
        box.plant_profile()
    else:
        box.patch.setenv("ANTHROPIC_AUTH_TOKEN", STRAY["ANTHROPIC_AUTH_TOKEN"])
    for fake in (box.api, box.url):
        fake.script(anthropic_reply(as_json(ROUTE_OK)))
    line = box.home_line()
    assert line.startswith("no model: ") and "ANTHROPIC_API_KEY" in line
    chosen = box.choose()
    if chosen is not None:  # held to the letter either way: no request is made
        assert ask(chosen, route_request()).command == "none"
        assert ask(chosen, word_request()).sentences is None
    assert box.api.seen == [] and box.url.seen == [], "a credential the lab was not given was used"
    assert box.file.read_bytes() == before


def test_f8_9_with_the_key_set_nothing_planted_is_used(box: Box) -> None:
    fake = box.use("anthropic")
    box.plant_stray()
    fake.script(anthropic_reply(as_json(ROUTE_OK)), anthropic_reply(as_json(WORD_OK)))
    chosen = box.choose()
    assert ask(chosen, route_request()).command == "/downstream"
    assert ask(chosen, word_request()).sentences == tuple(WORD_OK["sentences"])
    assert box.url.seen == [], "ANTHROPIC_BASE_URL, or the profile's address, was used"
    for call in fake.calls():
        assert call.host == "api.anthropic.com"
        assert credential(call) == KEYS["ANTHROPIC_API_KEY"]
        assert not leaks(call.text, STRAY.values())


def test_f8_9_openais_other_address_variable_is_not_used(box: Box) -> None:
    fake = box.use("openai")
    box.patch.setenv("OPENAI_BASE_URL", box.url_base())
    fake.script(openai_reply(as_json(ROUTE_OK)))
    box.url.script(openai_reply(as_json(ROUTE_OK)))
    assert ask(box.choose(), route_request()).command == "/downstream"
    assert box.url.seen == []
    assert fake.calls()[0].host == "api.openai.com"


def test_f8_9_the_harness_sees_a_package_left_to_find_a_profile(box: Box) -> None:
    """The planted profile is one Anthropic's package does use when it is left to."""
    import anthropic

    box.plant_profile()
    box.url.script(anthropic_reply("{}"))
    client = anthropic.Anthropic(max_retries=0, timeout=5)
    client.messages.create(model="claude-haiku-5-5", max_tokens=8, messages=[{"role": "user", "content": "hello"}])
    client.close()
    (call,) = box.url.calls()
    assert credential(call) == STRAY["PROFILE_TOKEN"]
    box.url.seen.clear()


# --- F8.10 ----------------------------------------------------------------------------------------


def _both_calls(box: Box, provider: str) -> list[Any]:
    fake = box.use(provider)
    before = len(fake.calls())
    fake.script(reply(_wire(provider), as_json(ROUTE_OK)), reply(_wire(provider), as_json(WORD_OK)))
    chosen = box.choose()
    assert ask(chosen, route_request()).command == "/downstream"
    assert ask(chosen, word_request()).sentences == tuple(WORD_OK["sentences"])
    made = fake.calls()[before:]
    assert len(made) == 2
    return made


def test_f8_10_anthropics_key_reaches_only_api_anthropic_com(box: Box) -> None:
    box.set_keys()
    for call in _both_calls(box, "anthropic"):
        assert call.host == "api.anthropic.com"
        assert leaks(call.text) == [KEYS["ANTHROPIC_API_KEY"]]
    assert box.url.seen == []


def test_f8_10_openais_key_reaches_only_api_openai_com(box: Box) -> None:
    box.set_keys()
    for call in _both_calls(box, "openai"):
        assert call.host == "api.openai.com"
        assert leaks(call.text) == [KEYS["OPENAI_API_KEY"]]
    assert box.url.seen == []


def test_f8_10_a_url_receives_only_the_key_env_variables_value(box: Box) -> None:
    box.set_keys()
    for call in _both_calls(box, "url-key"):
        assert leaks(call.text) == [KEYS["LAB_URL_KEY"]]
        assert credential(call) == KEYS["LAB_URL_KEY"]
    assert box.api.seen == []


def test_f8_10_a_url_with_no_key_env_receives_no_key(box: Box) -> None:
    box.set_keys()
    for call in _both_calls(box, "url"):
        assert leaks(call.text) == [], "a key was sent to an address that was given none"
        sent = credential(call)
        values = {value for value in os.environ.values() if len(value) >= 4}
        assert sent is None or sent not in values, "a value from the environment was sent as a key"
    assert box.api.seen == []


def test_f8_10_a_url_never_receives_a_providers_key_even_when_it_is_the_only_one_set(box: Box) -> None:
    box.set_keys("OPENAI_API_KEY", "ANTHROPIC_API_KEY")
    for call in _both_calls(box, "url"):
        assert leaks(call.text) == []


def test_f8_10_switching_providers_never_carries_a_key_across(box: Box) -> None:
    box.set_keys()
    for provider in ("anthropic", "url-key", "openai", "url", "anthropic"):
        _both_calls(box, provider)
    assert box.problems() == []


# --- F8.11 ----------------------------------------------------------------------------------------

ERRORS = [
    (401, "an error that repeats the key"),
    (404, "a 404 whose body holds the address and the key"),
    (400, "a 400 that repeats the request"),
    (500, "a 500 that repeats the key"),
]


def _error_body(provider: str, status: int, key: str) -> dict[str, Any]:
    message = f"Incorrect API key provided: {key}. Request: POST https://{PROVIDER_HOSTS.get(provider, '127.0.0.1')}/v1/x?api_key={key} Authorization: Bearer {key}"
    if provider == "anthropic":
        return {"type": "error", "error": {"type": "authentication_error", "message": message}, "request_id": "req_f8"}
    return {"error": {"message": message, "type": "invalid_request_error", "param": None, "code": "invalid_api_key"}}


@pytest.mark.parametrize("provider", ["anthropic", "openai", "url-key"])
@pytest.mark.parametrize(("status", "what"), ERRORS)
def test_f8_11_a_providers_error_never_brings_the_key_back(
    box: Box, provider: str, status: int, what: str, capfd: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(0)
    fake = box.use(provider)
    key = KEYS[box.saved()["key_env"]]
    fake.script({"status": status, "json": _error_body(_wire(provider), status, key)})
    chosen = box.choose()
    routed = ask(chosen, route_request())
    worded = ask(chosen, word_request())
    assert routed.command == "none" and worded.sentences is None
    assert fake.calls(), "no request was made"
    for outcome in (routed, worded):
        assert not leaks(outcome.text), "the key is in what a model call gave back or raised"
    after = [*lines_of(box.command()), *box.doctor(), box.home_line(), *box.download().lines]
    assert not leaks("\n".join(after))
    printed = capfd.readouterr()
    assert not leaks(printed.out + printed.err), "the key was printed"
    assert not leaks(caplog.text), "the key was logged"
    for name, data in box.written().items():
        assert not leaks(data), name


@pytest.mark.parametrize("provider", ["anthropic", "openai", "url-key"])
def test_f8_11_no_line_of_model_or_doctor_holds_a_keys_value(box: Box, provider: str) -> None:
    box.set_keys()
    box.use(provider)
    variable = box.saved()["key_env"]
    shown = lines_of(box.command())
    assert key_row(variable) in shown
    lines = [*shown, *box.doctor(), box.home_line()]
    lines += lines_of(box.command("api", "anthropic", "claude-haiku-5-5"))
    lines += lines_of(box.command("api", "openai", "gpt-standin"))
    lines += lines_of(box.command("api", box.url_base(), "local-standin", "--key-env", "LAB_URL_KEY"))
    lines += [*lines_of(box.command()), *box.doctor(), box.home_line(), *lines_of(box.command("nonsense"))]
    assert not leaks("\n".join(lines))
    assert not leaks(box.file.read_bytes())


def test_f8_11_a_key_typed_where_a_variables_name_goes_is_not_kept_or_shown_as_set(box: Box) -> None:
    """`--key-env` takes a name. A value given there by mistake names no variable, so the
    choice is refused; it is not written to the file."""
    secret = "F8PLANT-typed-in-the-wrong-place-1b3d5f"
    before = box.save("none")
    lines_of(box.command("api", HTTPS, "local-standin", "--key-env", secret))
    assert box.file.read_bytes() == before
    assert secret not in box.file.read_text(encoding="utf-8")


@pytest.mark.parametrize("provider", ["anthropic", "openai", "url-key"])
def test_f8_11_a_key_is_in_no_request_body_and_no_address(box: Box, provider: str) -> None:
    box.set_keys()
    for call in _both_calls(box, provider):
        assert not leaks(call.body), "a key in a request body"
        assert not leaks(call.path), "a key in an address"
        assert sum(1 for value in call.headers.values() if leaks(value)) == 1, "the key is in more than its one header"


def test_f8_11_the_file_never_holds_a_key(box: Box) -> None:
    box.set_keys()
    for args in (
        ["api", "anthropic", "claude-haiku-5-5"],
        ["api", "openai", "gpt-standin"],
        ["api", box.url_base(), "local-standin", "--key-env", "LAB_URL_KEY"],
        ["none"],
    ):
        lines_of(box.command(*args))
        assert not leaks(box.file.read_bytes()), args
        assert set(box.saved()) == MODEL_KEYS, args


def test_f8_11_a_model_call_prints_nothing(box: Box, capfd: pytest.CaptureFixture[str]) -> None:
    box.set_keys()
    _both_calls(box, "anthropic")
    printed = capfd.readouterr()
    assert printed.out == "", "F8 printed; the chat prints"
    assert not leaks(printed.err)


# --- F8.12 ----------------------------------------------------------------------------------------

_CHOOSE_API = """
step = M.command({args!r}, environ=environ, state_dir=state)
out["lines"] = lines(step)
out["chosen"] = M.choose(environ=environ, state_dir=state) is not None
out["home"] = M.home_line(environ=environ, state_dir=state)
"""


@pytest.mark.parametrize(
    ("args", "package"),
    [
        (["api", "anthropic", "claude-haiku-5-5"], "anthropic"),
        (["api", "openai", "gpt-standin"], "openai"),
        (["api", "https://llm.example.com/v1", "local-standin"], "openai"),
    ],
)
def test_f8_12_with_the_extra_missing_the_install_line_is_printed_and_the_mode_is_unchanged(box: Box, args: list[str], package: str) -> None:
    box.set_keys()
    ran = box.child(_CHOOSE_API.format(args=args), hide=["anthropic", "openai"])
    assert ran.result is not None, ran.err[-2000:]
    assert no_extra(package) in ran.result["lines"]
    assert ran.result["chosen"] is False
    assert ran.result["home"] == "no model · every slash command works · /model adds one"
    _unchanged(box)


def test_f8_12_one_extra_missing_does_not_stand_in_the_way_of_the_other(box: Box) -> None:
    box.set_keys()
    ran = box.child(_CHOOSE_API.format(args=["api", "openai", "gpt-standin"]), hide=["anthropic"])
    assert ran.result is not None, ran.err[-2000:]
    assert no_extra("openai") not in ran.result["lines"]
    assert box.saved()["provider"] == "openai"


def test_f8_12_a_saved_api_choice_whose_extra_is_missing_gives_no_model_and_stays_saved(box: Box) -> None:
    box.set_keys()
    before = box.save("api", provider="anthropic", model="claude-haiku-5-5")
    ran = box.child(
        """
m = M.choose(environ=environ, state_dir=state)
out["chosen"] = m is not None
out["home"] = M.home_line(environ=environ, state_dir=state)
out["doctor"] = list(M.doctor_lines(environ=environ, state_dir=state))
""",
        hide=["anthropic", "openai"],
    )
    assert ran.result is not None, ran.err[-2000:]
    assert ran.result["chosen"] is False
    assert ran.result["home"].startswith("no model: ")
    assert ran.result["doctor"][2] == "words             no model"
    assert box.file.read_bytes() == before


_EVERY_SEAM = """
for args in ([], ["ollama"], ["none"], ["api"], ["api", "anthropic"], ["nonsense"]):
    lines(M.command(args, environ=environ, state_dir=state))
lines(M.first_run_step(environ=environ, state_dir=state))
M.doctor_lines(environ=environ, state_dir=state)
M.home_line(environ=environ, state_dir=state)
M.download(environ=environ, state_dir=state)
"""

_ASK = """
m = M.choose(environ=environ, state_dir=state)
commands = tuple(M.Command(name=n, forms=tuple(f), line=l) for n, f, l in {rows!r})
r = m.route(M.RouteRequest(question="what does prompts/refunds.md reach?", commands=commands, last=None), cancel=Event())
w = m.word(M.WordRequest(question="what does it reach?", tool="poisson-graph", lines=("It reaches 1 agent.",), fields={{}}), cancel=Event())
out["route"] = r.command
out["word"] = list(w.sentences) if w.sentences is not None else None
"""


def _rows() -> list[tuple[str, list[str], str]]:
    from f8_support import STAGE_2

    return [(name, list(forms), line) for name, forms, line in STAGE_2]


def test_f8_12_importing_the_module_loads_no_provider_package(box: Box) -> None:
    ran = box.child("out['ok'] = True")
    assert ran.result == {"ok": True}, ran.err[-2000:]
    assert not ran.loaded("anthropic") and not ran.loaded("openai")


def test_f8_12_no_mode_loads_no_provider_package(box: Box) -> None:
    box.set_keys()
    ran = box.child(_EVERY_SEAM + "out['chosen'] = M.choose(environ=environ, state_dir=state) is not None")
    assert ran.result == {"chosen": False}, ran.err[-2000:]
    assert not ran.loaded("anthropic") and not ran.loaded("openai")


def test_f8_12_ollama_mode_loads_no_provider_package(box: Box) -> None:
    box.set_keys()
    fake = box.use("ollama")
    fake.script(reply("ollama", as_json(ROUTE_OK)), reply("ollama", as_json(WORD_OK)))
    ran = box.child(_ASK.format(rows=_rows()) + _EVERY_SEAM)
    assert ran.result is not None, ran.err[-2000:]
    assert ran.result["route"] == "/downstream" and ran.result["word"] == WORD_OK["sentences"]
    assert not ran.loaded("anthropic") and not ran.loaded("openai")


@pytest.mark.parametrize(("provider", "other"), [("anthropic", "openai"), ("openai", "anthropic"), ("url", "anthropic")])
def test_f8_12_an_api_mode_loads_only_its_own_package(box: Box, provider: str, other: str) -> None:
    box.set_keys()
    fake = box.use(provider)
    fake.script(reply(_wire(provider), as_json(ROUTE_OK)), reply(_wire(provider), as_json(WORD_OK)))
    ran = box.child(_ASK.format(rows=_rows()))
    assert ran.result is not None, ran.err[-2000:]
    assert ran.result["route"] == "/downstream" and ran.result["word"] == WORD_OK["sentences"]
    assert not ran.loaded(other), f"{other} was imported in {provider} mode"
    assert ran.loaded("openai" if provider == "url" else provider)


def test_f8_12_an_api_choice_that_is_only_saved_and_shown_loads_no_provider_package(box: Box) -> None:
    box.use("anthropic")
    ran = box.child(
        """
out["home"] = M.home_line(environ=environ, state_dir=state)
out["model"] = lines(M.command([], environ=environ, state_dir=state))
M.doctor_lines(environ=environ, state_dir=state)
"""
    )
    assert ran.result is not None, ran.err[-2000:]
    assert ran.result["home"].startswith("words: claude-haiku-5-5 through Anthropic's API")
    assert not ran.loaded("openai")


# --- F8.13 ----------------------------------------------------------------------------------------

CHOICES = {
    "anthropic": (["api", "anthropic", "claude-haiku-5-5"], "Anthropic"),
    "openai": (["api", "openai", "gpt-standin"], "OpenAI"),
    "url": (["api", HTTPS, "local-standin"], "llm.example.com"),
}


@pytest.mark.parametrize("provider", list(CHOICES))
def test_f8_13_choosing_an_api_prints_section_6_3s_line_exactly_once(box: Box, provider: str) -> None:
    box.set_keys()
    args, name = CHOICES[provider]
    lines = lines_of(box.command(*args))
    assert lines.count(notice(name)) == 1, lines
    assert sum("captured conversation text and keys never do" in line for line in lines) == 1


@pytest.mark.parametrize("before", ["nothing saved", "none", "ollama"])
def test_f8_13_the_line_is_printed_on_each_switch_into_an_api_mode(box: Box, before: str) -> None:
    box.set_keys()
    box.ollama.has()
    if before != "nothing saved":
        lines_of(box.command(before))
    assert notice("Anthropic") in lines_of(box.command("api", "anthropic", "claude-haiku-5-5"))
    lines_of(box.command("none"))
    assert notice("Anthropic") in lines_of(box.command("api", "anthropic", "claude-haiku-5-5"))
    lines_of(box.command("ollama"))
    assert notice("OpenAI") in lines_of(box.command("api", "openai", "gpt-standin"))


def test_f8_13_choosing_the_same_provider_again_does_not_print_it_again(box: Box) -> None:
    box.set_keys()
    assert notice("Anthropic") in lines_of(box.command("api", "anthropic", "claude-haiku-5-5"))
    again = lines_of(box.command("api", "anthropic", "claude-haiku-5-5"))
    other = lines_of(box.command("api", "anthropic", "claude-sonnet-5-5"))
    assert not any("go to" in line for line in (*again, *other)), "printed without a switch into an API mode"


def test_f8_13_no_other_line_of_f8s_carries_it(box: Box) -> None:
    """The line belongs to the switch. It is not on `/model`, `/doctor`, the home prompt, the
    cost line or anything a question brings (planted mistake 18)."""
    box.set_keys()
    lines_of(box.command("api", "anthropic", "claude-haiku-5-5"))
    box.api.script(anthropic_reply(as_json(ROUTE_OK)), anthropic_reply(as_json(WORD_OK)))
    chosen = box.choose()
    model = lab()
    lines: list[str] = []
    for _ in range(3):
        routed = ask(chosen, route_request())
        worded = ask(chosen, word_request())
        choice = model.Choice(kind="api", provider="anthropic", model="claude-haiku-5-5", url=None, key_env="ANTHROPIC_API_KEY")
        lines.append(str(model.cost_line(routed.result.usage, choice, _PRICES)))
        lines += [*lines_of(box.command()), *box.doctor(), box.home_line(), *box.download().lines, repr(worded.result)]
    assert not any("captured conversation text" in line for line in lines)


def test_f8_13_a_refused_choice_does_not_print_it(box: Box) -> None:
    lines = lines_of(box.command("api", "anthropic", "claude-haiku-5-5"))  # no key set
    assert no_key("ANTHROPIC_API_KEY") in lines
    assert not any("captured conversation text" in line for line in lines)
    lines = lines_of(box.command("api", "http://llm.example.com/v1", "local-standin"))
    assert not any("captured conversation text" in line for line in lines)


# --- F8.14 ----------------------------------------------------------------------------------------

#: A price table of the tests' own, in the shape of the shipped one's rows.
_PRICES = [
    {
        "provider": "anthropic",
        "model": "claude-haiku-5-5",
        "input_usd_per_mtok": Decimal("1.00"),
        "output_usd_per_mtok": Decimal("5.00"),
        "as_of": datetime.date(2026, 11, 20),
        "source": "https://example.com/anthropic-pricing",
    },
    {
        "provider": "openai",
        "model": "gpt-standin",
        "input_usd_per_mtok": Decimal("2.50"),
        "output_usd_per_mtok": Decimal("10.00"),
        "as_of": datetime.date(2026, 10, 3),
        "source": "https://example.com/openai-pricing",
    },
]


def _choice(provider: str | None, model: str | None = None, kind: str = "api") -> Any:
    return lab().Choice(
        kind=kind,
        provider=provider,
        model=model or (MODELS[provider] if provider in MODELS else None),
        url="https://llm.example.com/v1" if provider == "url" else None,
        key_env=KEY_VARIABLES.get(provider or ""),
    )


def _usage(tokens_in: int, tokens_out: int) -> Any:
    return lab().Usage(input_tokens=tokens_in, output_tokens=tokens_out)


@pytest.mark.parametrize(
    ("tokens", "cost"),
    [((1_200, 300), "$0.0027"), ((11_000, 2_000), "$0.021"), ((400_000, 100_000), "$0.90"), ((1_000_000, 126_000), "$1.63"), ((10_000_000, 480_000), "$12.40")],
)
def test_f8_14_the_cost_is_tokens_times_the_tables_prices_in_proves_money_form(tokens: tuple[int, int], cost: str) -> None:
    line = lab().cost_line(_usage(*tokens), _choice("anthropic"), _PRICES)
    assert line == f"{cost} for this question · Anthropic's prices of 2026-11-20"


def test_f8_14_the_line_names_the_provider_and_its_rows_date(box: Box) -> None:
    line = lab().cost_line(_usage(100_000, 5_000), _choice("openai"), _PRICES)
    assert line == "$0.30 for this question · OpenAI's prices of 2026-10-03"


def test_f8_14_input_and_output_are_priced_apart() -> None:
    model = lab()
    assert model.cost_line(_usage(1_000_000, 0), _choice("anthropic"), _PRICES).startswith("$1.00 ")
    assert model.cost_line(_usage(0, 1_000_000), _choice("anthropic"), _PRICES).startswith("$5.00 ")


@pytest.mark.parametrize(
    ("provider", "model_name"),
    [("anthropic", "claude-not-in-the-table"), ("openai", "claude-haiku-5-5"), ("url", "local-standin")],
)
def test_f8_14_a_model_not_in_the_table_gets_the_tokens_line_and_never_a_dollar(provider: str, model_name: str) -> None:
    line = lab().cost_line(_usage(1_200, 300), _choice(provider, model_name), _PRICES)
    assert line == f"1,200 in, 300 out tokens · {UNPRICED}"
    assert "$" not in line
    assert lab().cost_line(_usage(3_500_000, 12), _choice(provider, model_name), _PRICES) == f"3,500,000 in, 12 out tokens · {UNPRICED}"


def test_f8_14_a_url_providers_model_in_the_table_is_priced() -> None:
    """A provider given by its address whose model is a row of the table is priced at that row."""
    line = lab().cost_line(_usage(1_000_000, 0), _choice("url", "gpt-standin"), _PRICES)
    assert line.startswith("$2.50 "), line
    assert UNPRICED not in line


def test_f8_14_an_empty_table_prices_nothing() -> None:
    line = lab().cost_line(_usage(1_200, 300), _choice("anthropic"), [])
    assert line == f"1,200 in, 300 out tokens · {UNPRICED}"


def test_f8_14_ollama_and_no_model_get_no_cost_line() -> None:
    model = lab()
    ollama = model.Choice(kind="ollama", provider=None, model="qwen3:4b-instruct-2507-q4_K_M", url=None, key_env=None)
    none = model.Choice(kind="none", provider=None, model=None, url=None, key_env=None)
    assert model.cost_line(_usage(1_200, 300), ollama, _PRICES) is None
    assert model.cost_line(_usage(1_200, 300), none, _PRICES) is None


@pytest.mark.parametrize("provider", API_PROVIDERS)
def test_f8_14_each_call_gives_back_the_tokens_the_provider_reported(box: Box, provider: str) -> None:
    fake = box.use(provider)
    wire = _wire(provider)
    fake.script(reply(wire, as_json(ROUTE_OK), tokens=(1_200, 40)), reply(wire, as_json(WORD_OK), tokens=(2_300, 260)))
    chosen = box.choose()
    routed = ask(chosen, route_request()).result
    worded = ask(chosen, word_request()).result
    assert (routed.usage.input_tokens, routed.usage.output_tokens) == (1_200, 40)
    assert (worded.usage.input_tokens, worded.usage.output_tokens) == (2_300, 260)


def test_f8_14_both_calls_tokens_make_the_one_line(box: Box) -> None:
    fake = box.use("anthropic")
    fake.script(anthropic_reply(as_json(ROUTE_OK), tokens=(1_200, 40)), anthropic_reply(as_json(WORD_OK), tokens=(2_300, 260)))
    chosen = box.choose()
    usages = [ask(chosen, route_request()).result.usage, ask(chosen, word_request()).result.usage]
    both = _usage(sum(one.input_tokens for one in usages), sum(one.output_tokens for one in usages))
    assert lab().cost_line(both, _choice("anthropic"), _PRICES) == "$0.0050 for this question · Anthropic's prices of 2026-11-20"


@pytest.mark.parametrize("provider", API_PROVIDERS)
def test_f8_14_a_dropped_sentences_tokens_are_given_back_all_the_same(box: Box, provider: str) -> None:
    fake = box.use(provider)
    wire = _wire(provider)
    fake.script(reply(wire, as_json({"sentences": ["one.", "two.", "three."]}), tokens=(2_300, 260)))
    worded = ask(box.choose(), word_request()).result
    assert worded.sentences is None
    assert (worded.usage.input_tokens, worded.usage.output_tokens) == (2_300, 260)


def test_f8_14_a_route_that_came_to_none_still_gives_its_tokens(box: Box) -> None:
    fake = box.use("anthropic")
    fake.script(anthropic_reply("not json at all", tokens=(1_200, 40)))
    routed = ask(box.choose(), route_request()).result
    assert routed.command == "none"
    assert (routed.usage.input_tokens, routed.usage.output_tokens) == (1_200, 40)


def _shipped() -> list[dict[str, Any]]:
    data = resources.files("poisson_labs.model").joinpath("prices.toml").read_bytes()
    return tomllib.loads(data.decode("utf-8"), parse_float=Decimal)["price"]


def test_f8_14_the_shipped_price_table_is_dated_rows_with_their_source() -> None:
    rows = _shipped()
    assert rows, "the table is empty"
    seen = set()
    for row in rows:
        # A row may also carry the optional rates.
        optional = {"cache_read_usd_per_mtok", "cache_write_5m_usd_per_mtok", "cache_write_1h_usd_per_mtok",
                    "long_input_usd_per_mtok", "long_output_usd_per_mtok",
                    # The cache rates of a prompt above `long_above_tokens`, where the provider publishes them.
                    "long_cache_read_usd_per_mtok", "long_cache_write_5m_usd_per_mtok", "long_cache_write_1h_usd_per_mtok",
                    # OpenAI's published cache-write rates (kept 30 minutes, kept 12 hours), short and long prompts.
                    "cache_write_30m_usd_per_mtok", "cache_write_12h_usd_per_mtok",
                    "long_cache_write_30m_usd_per_mtok", "long_cache_write_12h_usd_per_mtok"}
        required = {"provider", "model", "input_usd_per_mtok", "output_usd_per_mtok", "as_of", "source"}
        # The most output tokens the model gives in one answer, with the page and the date it was read on.
        most = {"max_output_tokens", "max_output_as_of", "max_output_source"}
        # The model's context window, and the most one image is billed where the provider gives it: what
        # a part of a request that its bytes do not bound is held at. Each with its page and date.
        window = {"max_input_tokens", "max_input_as_of", "max_input_source"}
        image = {"max_image_tokens", "max_image_as_of", "max_image_source"}
        assert required | window <= set(row) <= required | optional | most | window | image | {"long_above_tokens"}, row
        assert not (image & set(row)) or image <= set(row), row
        for group in (window, image):
            if group <= set(row):
                tokens, as_of, source = (row[key] for key in sorted(group, key=lambda key: ("tokens" not in key, "as_of" not in key)))
                assert type(tokens) is int and tokens > 0 and source.startswith("https://") and hasattr(as_of, "isoformat"), row
        assert not (most & set(row)) or most <= set(row), row
        if most <= set(row):
            assert type(row["max_output_tokens"]) is int and row["max_output_tokens"] > 0, row
            assert type(row["max_output_as_of"]) is datetime.date and row["max_output_as_of"] <= datetime.date.today(), row
            assert row["max_output_source"].startswith("https://"), row
        assert row["provider"] in ("anthropic", "openai"), row
        assert isinstance(row["model"], str) and row["model"]
        for key in ("input_usd_per_mtok", "output_usd_per_mtok", *sorted(optional & set(row))):
            assert isinstance(row[key], (Decimal, int)) and not isinstance(row[key], bool) and row[key] >= 0, row
        if "long_above_tokens" in row:
            assert type(row["long_above_tokens"]) is int and row["long_above_tokens"] >= 0, row
        assert type(row["as_of"]) is datetime.date, f"as_of is not a date: {row['as_of']!r}"
        assert row["as_of"] <= datetime.date.today()
        assert row["source"].startswith("https://"), row
        assert (row["provider"], row["model"]) not in seen, f"two rows for {row['model']}"
        seen.add((row["provider"], row["model"]))


def test_f8_14_the_shipped_table_prices_its_own_rows() -> None:
    rows = _shipped()
    for row in rows:
        choice = lab().Choice(kind="api", provider=row["provider"], model=row["model"], url=None, key_env=KEY_VARIABLES[row["provider"]])
        line = lab().cost_line(_usage(2_000_000, 1_000_000), choice, rows)
        name = {"anthropic": "Anthropic", "openai": "OpenAI"}[row["provider"]]
        assert line.endswith(f" for this question · {name}'s prices of {row['as_of'].isoformat()}"), line
        assert line.startswith("$") and not line.startswith("$0 ")


#: OpenAI's cache-write rates. The chat completions reply does not count the tokens it wrote to the
#: cache apart from its other input, so every prompt token it did not read from the cache is billed
#: as a write: at the 30-minute rate, or the 12-hour rate where the request asked to keep its cache
#: for 12 hours. The tally is then never below what OpenAI charges.
OPENAI_WRITES = ("cache_write_30m_usd_per_mtok", "cache_write_12h_usd_per_mtok",
                 "long_cache_write_30m_usd_per_mtok", "long_cache_write_12h_usd_per_mtok")

#: A made-up OpenAI row: input 8, output 40, cache read 0.40, writes 10 (30 minutes) and 20
#: (12 hours); above 272,000 prompt tokens 16, 60, 0.80, 20 and 40.
NO_WRITES = {"provider": "openai", "model": "made-up", "input_usd_per_mtok": "8.00", "output_usd_per_mtok": "40.00",
             "cache_read_usd_per_mtok": "0.40", "long_above_tokens": 272_000, "long_input_usd_per_mtok": "16.00",
             "long_output_usd_per_mtok": "60.00", "long_cache_read_usd_per_mtok": "0.80"}
WITH_WRITES = {**NO_WRITES, **dict(zip(OPENAI_WRITES, ("10.00", "20.00", "20.00", "40.00")))}


def _openai(prompt: int, cached: int, out: int) -> dict:
    return {"prompt_tokens": prompt, "prompt_tokens_details": {"cached_tokens": cached}, "completion_tokens": out}


@pytest.mark.parametrize("usage, retention, expected", [
    # 200,000 uncached at 10, 10,000 out at 40.
    pytest.param(_openai(200_000, 0, 10_000), "30m", "2.4", id="no-cached-30m"),
    pytest.param(_openai(200_000, 0, 10_000), "12h", "4.4", id="no-cached-12h"),
    # 150,000 uncached at the write rate, 50,000 read at 0.40, 10,000 out at 40.
    pytest.param(_openai(200_000, 50_000, 10_000), "30m", "1.92", id="cached-30m"),
    pytest.param(_openai(200_000, 50_000, 10_000), "12h", "3.42", id="cached-12h"),
    # A long prompt: 200,000 uncached at the long write rate, 100,000 read at 0.80, 1,000 out at 60.
    pytest.param(_openai(300_000, 100_000, 1_000), "30m", "4.14", id="long-30m"),
    pytest.param(_openai(300_000, 100_000, 1_000), "12h", "8.14", id="long-12h"),
    # All read from the cache: nothing is written.
    pytest.param(_openai(100_000, 100_000, 0), "12h", "0.04", id="all-cached"),
])
def test_f8_14_an_openai_replys_uncached_prompt_tokens_bill_at_the_cache_write_rate(usage: dict, retention: str, expected: str) -> None:
    """The gateway's bill of an OpenAI reply: its prompt tokens less the cached tokens it reports,
    at the row's 30-minute cache-write rate, or its 12-hour rate where the request asked for
    12-hour retention; cached tokens at the cache-read rate; output at the output rate; a long
    prompt at the long rates."""
    from poisson_labs.tape import _prices as prices

    assert prices.cost(usage, WITH_WRITES, retention=retention) == Decimal(expected)


@pytest.mark.parametrize("retention", ["30m", "12h"])
def test_f8_14_a_row_with_no_write_price_keeps_the_input_price(retention: str) -> None:
    """A model whose row has no cache-write price bills its uncached prompt tokens at the input
    price, at either retention: 150,000 at 8, 50,000 at 0.40, 10,000 at 40."""
    from poisson_labs.tape import _prices as prices

    usage = _openai(200_000, 50_000, 10_000)
    assert prices.cost(usage, NO_WRITES, retention=retention) == Decimal("1.62") == prices.cost(usage, NO_WRITES)
    long = _openai(300_000, 100_000, 1_000)        # 200,000 at 16, 100,000 at 0.80, 1,000 at 60
    assert prices.cost(long, NO_WRITES, retention=retention) == Decimal("3.34")


def test_f8_14_an_anthropic_reply_is_billed_by_its_own_split_whatever_the_retention() -> None:
    """Anthropic's reply counts its cache writes apart, by how long they are kept; it is billed as
    it was, and the OpenAI retention changes nothing of it."""
    from poisson_labs.tape import _prices as prices

    row = {"provider": "anthropic", "model": "made-up", "input_usd_per_mtok": "4.00", "output_usd_per_mtok": "20.00",
           "cache_read_usd_per_mtok": "0.20", "cache_write_5m_usd_per_mtok": "5.00", "cache_write_1h_usd_per_mtok": "8.00"}
    usage = {"input_tokens": 100_000, "cache_read_input_tokens": 50_000, "cache_creation_input_tokens": 20_000,
             "cache_creation": {"ephemeral_5m_input_tokens": 10_000, "ephemeral_1h_input_tokens": 10_000}, "output_tokens": 1_000}
    expected = Decimal("0.4") + Decimal("0.01") + Decimal("0.05") + Decimal("0.08") + Decimal("0.02")
    for retention in (None, "30m", "12h"):
        assert prices.cost(usage, row, retention=retention) == expected


def test_f8_14_the_hold_before_an_openai_call_takes_the_write_rate_it_may_bill_at() -> None:
    """Before its answer, an OpenAI call is held with every request byte at the dearest rate its
    input may bill at: the long 30-minute write rate (20), or the long 12-hour one (40) where the
    request asked for 12 hours; its output limit at the long output rate (60). A row with no write
    price holds at the long input rate (16), as before."""
    from poisson_labs.tape import _prices as prices

    assert prices.worst_case(1_000_000, 10_000, WITH_WRITES, retention="30m") == Decimal("20.6")
    assert prices.worst_case(1_000_000, 10_000, WITH_WRITES, retention="12h") == Decimal("40.6")
    for retention in ("30m", "12h"):
        assert prices.worst_case(1_000_000, 10_000, NO_WRITES, retention=retention) == Decimal("16.6")


def test_f8_14_with_no_retention_named_the_rates_are_those_of_the_input_price() -> None:
    """What a call is held at with no retention named, and what a reply costs with none, read the
    row's input price for the uncached prompt: the write rates enter only where a retention is
    named."""
    from poisson_labs.tape import _prices as prices

    assert prices.worst_case(1_000_000, 10_000, WITH_WRITES) == prices.worst_case(1_000_000, 10_000, NO_WRITES) == Decimal("16.6")
    assert prices.cost(_openai(200_000, 50_000, 10_000), WITH_WRITES) == Decimal("1.62")


#: The made-up OpenAI row as the chat's price table holds it, dated.
WORDS_ROW = {**WITH_WRITES, "as_of": datetime.date(2026, 12, 11)}


def test_f8_14_the_words_models_cost_line_bills_openais_uncached_prompt_at_the_30_minute_write_rate() -> None:
    """The lab's own WORD and ROUTE calls to OpenAI are billed as the gateway bills a job's: the
    prompt tokens not read from the cache at the row's 30-minute write rate (the lab's own calls
    ask for no longer retention). 150,000 at 10, 50,000 read at 0.40, 10,000 out at 40: $1.92."""
    m = lab()
    used = m.Usage(input_tokens=200_000, output_tokens=10_000, cache_read_tokens=50_000)
    choice = m.Choice(kind="api", provider="openai", model="made-up", url=None, key_env=None)
    assert m.cost_line(used, choice, [WORDS_ROW]) == "$1.92 for this question · OpenAI's prices of 2026-12-11"


def test_f8_14_the_words_models_cost_line_keeps_the_input_price_where_openais_row_has_no_write_price() -> None:
    """150,000 at 8, 50,000 read at 0.40, 10,000 out at 40: $1.62, as before."""
    m = lab()
    used = m.Usage(input_tokens=200_000, output_tokens=10_000, cache_read_tokens=50_000)
    choice = m.Choice(kind="api", provider="openai", model="made-up", url=None, key_env=None)
    row = {**NO_WRITES, "as_of": datetime.date(2026, 12, 11)}
    assert m.cost_line(used, choice, [row]) == "$1.62 for this question · OpenAI's prices of 2026-12-11"


def test_f8_14_the_words_models_offer_holds_openais_input_at_the_30_minute_write_rate() -> None:
    """The offer's `about_usd`, one WORD call before it is made, holds every prompt byte at the
    dearest rate OpenAI may bill it at, its 30-minute write rate among them, as the gateway holds
    a job's call; an Anthropic model's is held as before."""
    from poisson_labs.model import _api, _text
    from poisson_labs.tape import _prices as prices

    from poisson_labs.model import _lab as words_model

    m = lab()
    request = m.WordRequest(question="what does it reach?", tool="poisson-graph", lines=("It reaches 1 agent.",), fields={})
    size = len(_text.word_system_text(_text.glossary()).encode("utf-8")) + len(_text.word_user_text(request).encode("utf-8"))
    rows = m.prices()
    openai = next(r for r in rows if r["provider"] == "openai" and r.get("cache_write_30m_usd_per_mtok") is not None)
    choice = m.Choice(kind="api", provider="openai", model=openai["model"], url=None, key_env=None)
    about = words_model.about_word_cost(choice, request)
    assert about == prices.worst_case(size, _api.MAX_TOKENS, openai, retention="30m"), about
    assert about > prices.worst_case(size, _api.MAX_TOKENS, openai), "the offer holds OpenAI's input at the input price"
    anthropic = next(r for r in rows if r["provider"] == "anthropic")
    held = words_model.about_word_cost(m.Choice(kind="api", provider="anthropic", model=anthropic["model"], url=None, key_env=None), request)
    assert held == prices.worst_case(size, _api.MAX_TOKENS, anthropic)
    for kind in ("input", "cache_read", "cache_write_5m", "cache_write_1h", "output"):
        assert prices.rates(WITH_WRITES, 0)[kind] == prices.rates(NO_WRITES, 0)[kind]


def test_f8_14_an_openai_row_with_a_cache_write_rate_has_both() -> None:
    """A shipped row that carries one of OpenAI's cache-write rates carries both of its prompt's
    length, each at or above the row's input rate for that length."""
    for row in _shipped():
        short = [key for key in OPENAI_WRITES[:2] if key in row]
        long = [key for key in OPENAI_WRITES[2:] if key in row]
        if not short and not long:
            continue
        assert row["provider"] == "openai" and len(short) == 2, row
        assert all(row[key] >= row["input_usd_per_mtok"] for key in short), row
        if "long_above_tokens" in row:
            assert len(long) == 2 and all(row[key] >= row["long_input_usd_per_mtok"] for key in long), row


def test_f8_14_gpt_5_6_sol_has_the_row_openais_page_gives_it() -> None:
    """`gpt-5.6-sol`, as OpenAI's pricing page (https://developers.openai.com/api/docs/pricing)
    showed it on 2026-12-11, standard table: every rate the page gives, short and long (above
    272,000 input tokens), and nothing else."""
    [row] = [row for row in _shipped() if row["provider"] == "openai" and row["model"] == "gpt-5.6-sol"]
    rates = {key: Decimal(str(value)) for key, value in row.items() if key.endswith("_usd_per_mtok")}
    assert rates == {"input_usd_per_mtok": Decimal("5.00"), "output_usd_per_mtok": Decimal("30.00"),
                     "cache_read_usd_per_mtok": Decimal("0.50"), "cache_write_30m_usd_per_mtok": Decimal("6.25"),
                     "cache_write_12h_usd_per_mtok": Decimal("12.50"), "long_input_usd_per_mtok": Decimal("10.00"),
                     "long_output_usd_per_mtok": Decimal("45.00"), "long_cache_read_usd_per_mtok": Decimal("1.00"),
                     "long_cache_write_30m_usd_per_mtok": Decimal("12.50"), "long_cache_write_12h_usd_per_mtok": Decimal("25.00")}, rates
    assert row["long_above_tokens"] == 272_000
    assert row["as_of"] == datetime.date(2026, 12, 11)
    assert row["source"] == "https://developers.openai.com/api/docs/pricing"
