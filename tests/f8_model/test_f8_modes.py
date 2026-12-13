"""F8.16 to F8.18: the three modes at the start of a session, `/model` and what `/doctor` adds,
and the file the choice is kept in.

F8.15 (every slash command prints the same in the three modes) is held with the lab run whole,
in `test_f8_lab.py`.
"""

from __future__ import annotations

import json
import os
import stat
import time
from typing import Any

import pytest
from f8_support import (
    CHANGE_ROWS,
    COST_ROW,
    FORMS,
    HOME_NONE,
    HOME_NOT_RUNNING,
    KEYS,
    MANIFEST,
    MODEL_KEYS,
    MODEL_NONE,
    MODEL_OLLAMA,
    OTHER_DIGEST,
    ROUTE_OK,
    SCHEMA_ID,
    TAG,
    TESTED,
    Box,
    as_json,
    ask,
    doctor,
    key_row,
    leaks,
    lines_of,
    ollama_reply,
    route_request,
)

OTHER = "llama3.2:latest"


def _reads(box: Box) -> None:
    """Everything of F8's that only looks."""
    lines_of(box.step())
    lines_of(box.command())
    box.doctor()
    box.home_line()
    box.choose()
    box.download()


# --- F8.16 ----------------------------------------------------------------------------------------


def test_f8_16_with_nothing_saved_a_pulled_default_and_an_answering_ollama_is_ollama_mode(box: Box) -> None:
    box.ollama.has()
    chosen = box.choose()
    assert chosen is not None
    assert (chosen.name, chosen.where) == (TAG, "on this machine")
    assert TAG in box.home_line() and not box.home_line().startswith("no model")
    assert not box.file.exists(), "looking saved a choice"


def test_f8_16_with_nothing_saved_and_no_model_pulled_there_is_no_model(box: Box) -> None:
    assert box.choose() is None
    assert box.home_line() == HOME_NONE
    assert box.doctor()[2] == "words             no model"


@pytest.mark.parametrize("scene", ["not installed", "not running", "away"])
def test_f8_16_with_nothing_saved_and_no_ollama_there_is_no_model(box: Box, scene: str) -> None:
    if scene == "not installed":
        box.installed(on_path=False)
    elif scene == "not running":
        box.stop_ollama()
    else:
        box.patch.setenv("OLLAMA_HOST", "http://10.0.0.5:11434")
    assert box.choose() is None
    assert box.home_line().startswith("no model")


def test_f8_16_another_model_pulled_is_not_the_default(box: Box) -> None:
    box.ollama.has("qwen3:4b", OTHER_DIGEST)
    box.ollama.has("qwen3:4b-instruct", MANIFEST)
    assert box.choose() is None
    assert box.home_line() == HOME_NONE


def test_f8_16_a_saved_ollama_choice_with_ollama_stopped_gives_no_model_and_one_reason_line(box: Box) -> None:
    before = box.save("ollama")
    box.stop_ollama()
    assert box.choose() is None
    assert box.home_line() == HOME_NOT_RUNNING
    assert box.doctor() == doctor("installed, not running", "not pulled", "no model")
    assert box.file.read_bytes() == before, "the choice did not stay saved"


@pytest.mark.parametrize("scene", ["not installed", "the model is gone", "away"])
def test_f8_16_a_saved_ollama_choice_that_cannot_be_used_says_why_in_one_line(box: Box, scene: str) -> None:
    before = box.save("ollama")
    if scene == "not installed":
        box.installed(on_path=False)
    elif scene == "away":
        box.patch.setenv("OLLAMA_HOST", "http://10.0.0.5:11434")
    assert box.choose() is None
    line = box.home_line()
    assert line.startswith("no model: ") and len(line) > len("no model: ") and line != HOME_NOT_RUNNING
    assert box.file.read_bytes() == before


@pytest.mark.parametrize(("provider", "variable"), [("anthropic", "ANTHROPIC_API_KEY"), ("openai", "OPENAI_API_KEY"), ("url", "LAB_URL_KEY")])
def test_f8_16_a_saved_api_choice_with_its_key_unset_gives_no_model_and_names_the_variable(box: Box, provider: str, variable: str) -> None:
    before = box.save(
        "api",
        provider=provider,
        model="standin-model",
        url="https://llm.example.com/v1" if provider == "url" else None,
        key_env=variable,
    )
    assert box.choose() is None
    line = box.home_line()
    assert line.startswith("no model: ") and variable in line
    assert box.doctor()[2] == "words             no model"
    assert box.file.read_bytes() == before
    assert box.api.seen == [] and box.url.seen == []


def test_f8_16_the_saved_choice_is_used_again_once_it_can_be(box: Box) -> None:
    before = box.save("api", provider="anthropic", model="claude-haiku-5-5")
    assert box.choose() is None
    box.set_keys("ANTHROPIC_API_KEY")
    chosen = box.choose()
    assert chosen is not None and chosen.name == "claude-haiku-5-5"
    assert box.file.read_bytes() == before


def test_f8_16_a_saved_ollama_choice_is_used_again_once_ollama_answers(box: Box) -> None:
    box.ollama.has()
    before = box.save("ollama")
    port = box.stop_ollama()
    assert box.choose() is None and port
    box.patch.setenv("OLLAMA_HOST", f"127.0.0.1:{box.ollama.port}")
    assert box.choose().name == TAG
    assert box.file.read_bytes() == before


def test_f8_16_a_saved_none_is_no_model_even_with_everything_there(box: Box) -> None:
    box.ollama.has()
    box.set_keys()
    box.save("none")
    assert box.choose() is None
    assert box.home_line() == HOME_NONE
    assert box.doctor()[2] == "words             no model"


def test_f8_16_a_saved_api_choice_is_used_and_the_home_prompt_names_it(box: Box) -> None:
    box.ollama.has()
    box.use("anthropic")
    chosen = box.choose()
    assert (chosen.name, chosen.where) == ("claude-haiku-5-5", "through Anthropic's API")
    assert box.home_line() == "words: claude-haiku-5-5 through Anthropic's API · each question's cost is shown"


def test_f8_16_the_home_prompt_names_openai_and_an_address_the_same_way(box: Box) -> None:
    box.use("openai")
    assert box.home_line() == "words: gpt-standin through OpenAI's API · each question's cost is shown"
    box.save("api", provider="url", model="local-standin", url="https://llm.example.com/v1")
    assert box.home_line() == "words: local-standin through llm.example.com · each question's cost is shown"
    assert box.choose().where == "through llm.example.com"


def test_f8_16_a_saved_other_ollama_model_is_the_one_used(box: Box) -> None:
    box.ollama.has()
    box.ollama.has(OTHER, OTHER_DIGEST)
    box.save("ollama", model=OTHER)
    chosen = box.choose()
    assert (chosen.name, chosen.where) == (OTHER, "on this machine")
    box.ollama.script(ollama_reply(as_json(ROUTE_OK)))
    assert ask(chosen, route_request()).command == "/downstream"
    assert box.ollama.calls()[0].json["model"] == OTHER


def test_f8_16_the_home_line_is_one_line_in_every_state(box: Box) -> None:
    for prepare in (
        lambda: None,
        lambda: box.save("ollama"),
        lambda: box.stop_ollama(),
        lambda: box.save("api", provider="anthropic", model="claude-haiku-5-5"),
        lambda: box.set_keys(),
        lambda: box.save("none"),
    ):
        prepare()
        line = box.home_line()
        assert line and "\n" not in line and not leaks(line)


# --- F8.17 ----------------------------------------------------------------------------------------


def test_f8_17_model_with_the_default_model_prints_section_8_2s_four_lines(box: Box) -> None:
    box.ollama.has()
    step = box.command()
    assert lines_of(step) == MODEL_OLLAMA
    assert step.question is None and step.yes is None


def test_f8_17_model_with_an_api_names_the_model_the_key_variable_and_the_cost(box: Box) -> None:
    box.use("anthropic")
    lines = lines_of(box.command())
    assert lines[0] == "model     claude-haiku-5-5 through Anthropic's API"
    assert key_row("ANTHROPIC_API_KEY") in lines and COST_ROW in lines
    assert lines.index(key_row("ANTHROPIC_API_KEY")) < lines.index(COST_ROW)
    assert lines[-2:] == CHANGE_ROWS
    assert not leaks("\n".join(lines))


def test_f8_17_model_with_openai_and_with_an_address(box: Box) -> None:
    box.use("openai")
    lines = lines_of(box.command())
    assert lines[0] == "model     gpt-standin through OpenAI's API"
    assert key_row("OPENAI_API_KEY") in lines and COST_ROW in lines and lines[-2:] == CHANGE_ROWS
    box.set_keys("LAB_URL_KEY")
    box.save("api", provider="url", model="local-standin", url="https://llm.example.com/v1", key_env="LAB_URL_KEY")
    lines = lines_of(box.command())
    assert lines[0] == "model     local-standin through llm.example.com"
    assert key_row("LAB_URL_KEY") in lines and COST_ROW in lines and lines[-2:] == CHANGE_ROWS


def test_f8_17_model_with_an_address_that_takes_no_key_has_no_key_row(box: Box) -> None:
    box.save("api", provider="url", model="local-standin", url="https://llm.example.com/v1")
    lines = lines_of(box.command())
    assert lines[0] == "model     local-standin through llm.example.com"
    assert not any(line.startswith("key ") for line in lines)
    assert COST_ROW in lines and lines[-2:] == CHANGE_ROWS


def test_f8_17_model_with_no_model_prints_the_none_line_and_the_change_rows(box: Box) -> None:
    assert lines_of(box.command()) == (MODEL_NONE, *CHANGE_ROWS)
    box.save("none")
    assert lines_of(box.command()) == (MODEL_NONE, *CHANGE_ROWS)


def test_f8_17_model_with_no_model_gives_the_reason_between_them(box: Box) -> None:
    box.save("ollama")
    box.stop_ollama()
    lines = lines_of(box.command())
    assert lines[0] == MODEL_NONE and lines[-2:] == CHANGE_ROWS
    reason = lines[1:-2]
    assert reason and "not running" in " ".join(reason), lines
    box.save("api", provider="anthropic", model="claude-haiku-5-5")
    lines = lines_of(box.command())
    assert lines[0] == MODEL_NONE and lines[-2:] == CHANGE_ROWS
    assert "ANTHROPIC_API_KEY" in " ".join(lines[1:-2])


def test_f8_17_model_none_is_kept(box: Box) -> None:
    box.ollama.has()
    assert box.choose() is not None
    step = box.command("none")
    assert lines_of(step)[0] == MODEL_NONE
    assert step.question is None
    saved = box.saved()
    assert saved["kind"] == "none" and saved["schema"] == SCHEMA_ID
    assert box.choose() is None, "the next start has a model again"
    assert box.home_line() == HOME_NONE
    assert lines_of(box.command()) == (MODEL_NONE, *CHANGE_ROWS)


def test_f8_17_model_ollama_after_none_brings_the_model_back(box: Box) -> None:
    box.ollama.has()
    box.command("none")
    assert lines_of(box.command("ollama")) == MODEL_OLLAMA
    assert box.saved()["kind"] == "ollama"
    assert box.choose().name == TAG


def test_f8_17_model_ollama_name_with_the_model_pulled_switches_to_it(box: Box) -> None:
    box.ollama.has()
    box.ollama.has(OTHER, OTHER_DIGEST)
    lines = lines_of(box.command("ollama", OTHER))
    assert lines[0] == f"model     {OTHER} through Ollama, on this machine"
    assert box.saved()["model"] == OTHER
    assert box.choose().name == OTHER


OUTSIDE = [
    ["nonsense"],
    ["help"],
    ["--help"],
    ["none", "now"],
    ["ollama", "a", "b"],
    ["OLLAMA"],
    ["None"],
    ["api", "anthropic", "claude-haiku-5-5", "claude-opus-5-5"],
    ["anthropic", "claude-haiku-5-5"],
    ["qwen3:4b-instruct-2507-q4_K_M"],
    [""],
]


@pytest.mark.parametrize("args", OUTSIDE)
@pytest.mark.parametrize("saved", ["nothing", "ollama", "none"])
def test_f8_17_a_form_outside_section_8_1_prints_the_forms_and_changes_nothing(box: Box, args: list[str], saved: str) -> None:
    box.ollama.has()
    box.set_keys()
    before = None if saved == "nothing" else box.save(saved)
    step = box.command(*args)
    text = "\n".join(lines_of(step))
    for form in FORMS:
        assert form in text, f"{form!r} is not among the forms printed"
    assert step.question is None and step.yes is None
    if before is None:
        assert not box.file.exists()
    else:
        assert box.file.read_bytes() == before
    assert box.ollama.calls("/api/pull") == []


def test_f8_17_doctors_three_lines_with_the_default_model_in_use(box: Box) -> None:
    box.ollama.has()
    assert box.doctor() == doctor(
        f"0.12.11 · answering at 127.0.0.1:{box.ollama.port}",
        f"{TAG} · pulled · {TESTED}",
        "ollama",
    )


def test_f8_17_doctor_gives_the_version_ollama_reports(box: Box) -> None:
    box.ollama.version = "0.40.18"
    assert box.doctor()[0] == f"ollama            0.40.18 · answering at 127.0.0.1:{box.ollama.port}"


def test_f8_17_doctors_three_lines_when_ollama_is_not_installed(box: Box) -> None:
    box.installed(on_path=False)
    assert box.doctor() == doctor("not installed", "not pulled", "no model")


def test_f8_17_doctors_three_lines_when_ollama_is_not_running(box: Box) -> None:
    box.stop_ollama()
    assert box.doctor() == doctor("installed, not running", "not pulled", "no model")


def test_f8_17_doctors_three_lines_when_ollama_host_points_away(box: Box) -> None:
    box.patch.setenv("OLLAMA_HOST", "http://10.0.0.5:11434")
    lines = box.doctor()
    assert lines[0] == "ollama            OLLAMA_HOST points away from this machine"
    assert lines[2] == "words             no model"


def test_f8_17_doctors_three_lines_when_the_model_is_not_pulled(box: Box) -> None:
    assert box.doctor() == doctor(f"0.12.11 · answering at 127.0.0.1:{box.ollama.port}", "not pulled", "no model")


@pytest.mark.parametrize(("provider", "words"), [("anthropic", "api anthropic claude-haiku-5-5"), ("openai", "api openai gpt-standin")])
def test_f8_17_doctors_words_line_names_an_api_choice(box: Box, provider: str, words: str) -> None:
    box.ollama.has()
    box.use(provider)
    lines = box.doctor()
    assert lines[2] == f"words             {words}"
    assert lines[1] == f"model             {TAG} · pulled · {TESTED}", "the default model's line is about what is on disk"


def test_f8_17_doctor_holds_no_keys_value_and_no_path(box: Box) -> None:
    box.set_keys()
    for prepare in (lambda: None, lambda: box.use("anthropic"), lambda: box.use("url-key"), lambda: box.stop_ollama()):
        prepare()
        text = "\n".join(box.doctor())
        assert not leaks(text)
        for path in (str(box.home), str(box.state), str(box.tmp), os.path.expanduser("~")):
            assert path not in text, f"a path in /doctor's lines: {path}"
        assert len(box.doctor()) == 3


def test_f8_17_doctor_asks_ollama_only_for_its_version_and_its_models(box: Box) -> None:
    box.ollama.has()
    box.doctor()
    box.command()
    box.home_line()
    assert set(box.ollama.paths()) == {"GET /api/version", "GET /api/tags"}


def test_f8_17_an_ollama_that_does_not_answer_within_2_s_is_not_running(box: Box) -> None:
    box.ollama.stalls = {"/api/version", "/api/tags"}
    began = time.monotonic()
    assert box.doctor()[0] == "ollama            installed, not running"
    took = time.monotonic() - began
    assert 1.5 <= took <= 6.0, f"waited {took:.1f} s"
    (probe, *_rest) = box.ollama.seen
    assert probe.path == "/api/version"


# --- F8.18 ----------------------------------------------------------------------------------------


def _held(box: Box) -> dict[str, Any]:
    saved = box.saved()
    assert saved is not None
    assert set(saved) == MODEL_KEYS, f"keys: {sorted(saved)}"
    assert saved["schema"] == SCHEMA_ID
    assert isinstance(saved["chosen_at"], str) and saved["chosen_at"]
    return {key: saved[key] for key in ("kind", "provider", "model", "url", "key_env")}


def test_f8_18_the_file_holds_exactly_section_8_4s_keys_for_each_kind_of_choice(box: Box) -> None:
    box.ollama.has()
    box.ollama.has(OTHER, OTHER_DIGEST)
    box.set_keys()
    box.command("ollama")
    assert _held(box) == {"kind": "ollama", "provider": None, "model": TAG, "url": None, "key_env": None}
    box.command("ollama", OTHER)
    assert _held(box) == {"kind": "ollama", "provider": None, "model": OTHER, "url": None, "key_env": None}
    box.command("api", "anthropic", "claude-haiku-5-5")
    assert _held(box) == {"kind": "api", "provider": "anthropic", "model": "claude-haiku-5-5", "url": None, "key_env": "ANTHROPIC_API_KEY"}
    box.command("api", "openai", "gpt-standin")
    assert _held(box) == {"kind": "api", "provider": "openai", "model": "gpt-standin", "url": None, "key_env": "OPENAI_API_KEY"}
    box.command("api", "https://llm.example.com/v1", "local-standin", "--key-env", "LAB_URL_KEY")
    assert _held(box) == {"kind": "api", "provider": "url", "model": "local-standin", "url": "https://llm.example.com/v1", "key_env": "LAB_URL_KEY"}
    box.command("api", "https://llm.example.com/v1", "local-standin")
    assert _held(box) == {"kind": "api", "provider": "url", "model": "local-standin", "url": "https://llm.example.com/v1", "key_env": None}
    box.command("none")
    assert _held(box) == {"kind": "none", "provider": None, "model": None, "url": None, "key_env": None}


def test_f8_18_the_file_is_one_json_object_readable_only_by_its_owner(box: Box) -> None:
    box.set_keys()
    box.command("api", "anthropic", "claude-haiku-5-5")
    assert isinstance(json.loads(box.file.read_text(encoding="utf-8")), dict)
    assert stat.S_IMODE(box.file.stat().st_mode) == 0o600
    assert stat.S_IMODE(box.state.stat().st_mode) == 0o700


def test_f8_18_the_file_never_holds_a_keys_value(box: Box) -> None:
    box.set_keys()
    box.patch.setenv("ANTHROPIC_AUTH_TOKEN", "F8PLANT-stray-auth-token-2c4e6a8b0d")
    for args in (
        ["api", "anthropic", "claude-haiku-5-5"],
        ["api", "openai", "gpt-standin"],
        ["api", box.url_base(), "local-standin", "--key-env", "LAB_URL_KEY"],
    ):
        box.command(*args)
        text = box.file.read_text(encoding="utf-8")
        assert not leaks(text), args
        for value in KEYS.values():
            assert value[:12] not in text
        assert set(json.loads(text)) == MODEL_KEYS


def test_f8_18_model_json_is_the_only_file_f8_writes(box: Box) -> None:
    box.ollama.has()
    box.set_keys()
    _reads(box)
    assert box.written() == {}, "looking wrote a file"
    box.command("api", "anthropic", "claude-haiku-5-5")
    box.api.script({"status": 500, "json": {"error": "x"}})
    ask(box.choose(), route_request())
    box.command("ollama")
    box.command("none")
    _reads(box)
    assert set(box.written()) == {"xdg/poisson-labs/model.json"}


def _usable_api(box: Box) -> dict[str, Any]:
    return {
        "schema": SCHEMA_ID,
        "kind": "api",
        "provider": "anthropic",
        "model": "claude-haiku-5-5",
        "url": None,
        "key_env": "ANTHROPIC_API_KEY",
        "chosen_at": "2026-11-24T18:30:00Z",
    }


BROKEN = {
    "not json": b"model: claude-haiku-5-5\n",
    "empty": b"",
    "cut short": b'{"schema": "poisson.chat.model/1", "kind": "api", "provi',
    "not utf-8": b"\xff\xfe{\x00}\x00",
    "a list": b'["api", "anthropic", "claude-haiku-5-5"]',
    "a newer schema": lambda box: json.dumps({**_usable_api(box), "schema": "poisson.chat.model/2", "effort": "low"}).encode(),
    "another schema": lambda box: json.dumps({**_usable_api(box), "schema": "poisson.chat.first_run/1"}).encode(),
    "no schema": lambda box: json.dumps({k: v for k, v in _usable_api(box).items() if k != "schema"}).encode(),
    "a kind it does not know": lambda box: json.dumps({**_usable_api(box), "kind": "cloud"}).encode(),
}


@pytest.mark.parametrize("what", list(BROKEN))
def test_f8_18_a_file_that_cannot_be_read_or_is_newer_is_no_choice_and_is_left_as_it_is(box: Box, what: str) -> None:
    box.ollama.has()
    box.set_keys()
    made = BROKEN[what]
    data = made(box) if callable(made) else made
    box.file.write_bytes(data)
    box.file.chmod(0o600)
    before = box.file.stat().st_mtime_ns
    chosen = box.choose()
    assert chosen is not None and chosen.name == TAG, "the file was taken as a choice"
    assert TAG in box.home_line()
    assert lines_of(box.command()) == MODEL_OLLAMA
    assert box.doctor()[2] == "words             ollama"
    _reads(box)
    assert box.file.read_bytes() == data, "the file was changed"
    assert box.file.stat().st_mtime_ns == before, "the file was written again"
    assert box.api.seen == []


def test_f8_18_a_file_the_lab_may_not_read_is_no_choice_and_is_left_as_it_is(box: Box) -> None:
    box.ollama.has()
    box.set_keys()
    data = json.dumps(_usable_api(box)).encode()
    box.file.write_bytes(data)
    box.file.chmod(0o000)
    try:
        if os.access(box.file, os.R_OK):
            pytest.skip("this user reads every file, whatever its mode")
        assert box.choose().name == TAG
        _reads(box)
        assert stat.S_IMODE(box.file.stat().st_mode) == 0o000, "the file's mode was changed"
    finally:
        box.file.chmod(0o600)
    assert box.file.read_bytes() == data


def test_f8_18_a_newer_file_is_not_used_even_when_its_choice_could_be(box: Box) -> None:
    box.set_keys()
    data = json.dumps({**_usable_api(box), "schema": "poisson.chat.model/2"}).encode()
    box.file.write_bytes(data)
    assert box.choose() is None
    assert box.home_line() == HOME_NONE
    assert box.file.read_bytes() == data
