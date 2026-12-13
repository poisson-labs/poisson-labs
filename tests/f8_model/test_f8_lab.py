"""The lab run whole: `poisson` started in a child process with its chat, its words and its
model access as built, against the local stand-ins. These hold the clauses of F8's invariants
that are worded for the chat: a slash command prints the same in every mode (F8.15), a
free-text turn is one ROUTE and one WORD (F8.19), a pull only on a `y` typed at a terminal
(F8.6), what is printed and what never is.

Two ways in, both the chat's own: lines on a pipe (script mode), and lines typed at a terminal with
the output on a pipe (plain lines). Nothing here reads colours or the screen.

`/downstream` is answered by the real downstream layer in a copy of the downstream sandbox.
"""

from __future__ import annotations

import re
import threading
import time
import tomllib
from decimal import Decimal
from importlib import resources
from typing import Any

import pytest
from f8_support import (
    AWAY,
    HOME_NONE,
    HOME_NOT_RUNNING,
    KEYS,
    LAB_PORT,
    MODEL_NONE,
    MODEL_OLLAMA,
    NOT_RUNNING,
    QUESTION,
    STRAY,
    TAG,
    UNPRICED,
    WORD_OK,
    Box,
    Ran,
    anthropic_reply,
    as_json,
    call_of,
    lab,
    leaks,
    ollama_reply,
    pull_events,
    pulling,
    ready,
    step_lines,
    stopped,
    wait_for,
)

FILE = "python-backend/airline/tools.py"
ASKED = f"what does {FILE} reach?"
TO_FILE = {"command": "/downstream", "args": [FILE]}
MARK = "F8MARK-of-the-models-reply"
NO_MODEL = re.compile(r"^I have no model to read that with\. Closest command: /[a-z]+\. Add one with /model\.$")
NO_ROUTE = re.compile(r"^I could not match that to a command\. Closest command: /[a-z]+\.$")
NOTICE = "captured conversation text and keys never do."


def _count(ran: Ran, pattern: re.Pattern[str]) -> int:
    return sum(1 for line in ran.lines if pattern.match(line.strip()))


def _ok(ran: Ran) -> Ran:
    assert ran.code == 0, f"exit {ran.code}\n{ran.out[-3000:]}\n{ran.err[-3000:]}"
    return ran


def _kinds(fake: Any) -> list[str]:
    return [call_of(call).kind for call in fake.calls()]


# --- F8.15 ----------------------------------------------------------------------------------------

MODES = ("none", "ollama", "api")
COMMANDS = ["/help", "/learn", "/downstream", f"/downstream {FILE}", "/downstream --part faq_lookup_tool", "/doctor", "/exit"]


def _enter(whole: Box, mode: str) -> None:
    whole.ollama.has()
    if mode == "none":
        whole.save("none")
    elif mode == "ollama":
        whole.save("ollama")
    else:
        whole.use("anthropic")
    whole.forget()


def _without_f8s_own_lines(whole: Box, ran: Ran, doctor: bool) -> list[str]:
    """What was printed, with the home prompt's model line taken out, and `/doctor`'s three
    model lines when it was asked. Each must have been there, once."""
    lines = ran.lines
    own = [whole.home_line(), *(whole.doctor() if doctor else ())]
    for line in own:
        found = [at for at, printed in enumerate(lines) if printed.strip() == line.strip()]
        assert len(found) == 1, f"F8's line is printed {len(found)} times: {line!r}\n{ran.out}"
        del lines[found[0]]
    return lines


@pytest.mark.parametrize("command", COMMANDS)
def test_f8_15_a_slash_command_prints_the_same_bytes_in_every_mode(whole: Box, command: str) -> None:
    seen: dict[str, tuple[list[str], str, int]] = {}
    for mode in MODES:
        _enter(whole, mode)
        ran = whole.script(command)
        seen[mode] = (_without_f8s_own_lines(whole, ran, command == "/doctor"), ran.err, ran.code)
    assert seen["ollama"] == seen["none"], "the output differs with the open model in use"
    assert seen["api"] == seen["none"], "the output differs with an API model in use"
    assert len(seen["none"][0]) > 2 or command == "/exit", "nothing was printed"
    assert whole.model_calls() == [], "a slash command sent a model request"
    assert whole.api.seen == [] and whole.url.seen == []


def test_f8_15_a_whole_session_of_slash_commands_is_the_same_in_every_mode(whole: Box) -> None:
    seen = {}
    for mode in MODES:
        _enter(whole, mode)
        ran = whole.script(*COMMANDS[:-1])
        seen[mode] = (_without_f8s_own_lines(whole, ran, True), ran.err, ran.code)
    assert seen["ollama"] == seen["none"] and seen["api"] == seen["none"]
    assert whole.model_calls() == []


def test_f8_15_typed_at_a_terminal_too(whole: Box) -> None:
    seen = {}
    for mode in MODES:
        _enter(whole, mode)
        ran = whole.typed("/help", f"/downstream {FILE}", "/learn")
        seen[mode] = (_without_f8s_own_lines(whole, ran, False), ran.code)
    assert seen["ollama"] == seen["none"] and seen["api"] == seen["none"]
    assert whole.model_calls() == []


def test_f8_15_model_is_not_a_command_whose_output_is_the_same(whole: Box) -> None:
    """`/model` names the mode, so it is F8.17's. Here it is only seen to send no request."""
    for mode in MODES:
        _enter(whole, mode)
        _ok(whole.script("/model"))
    assert whole.model_calls() == [] and whole.api.seen == []


# --- F8.19, F8.20 ---------------------------------------------------------------------------------


def test_f8_19_a_free_text_turn_is_one_route_and_one_word_in_that_order(whole: Box) -> None:
    fake = whole.use("ollama")
    fake.script(ollama_reply(as_json(TO_FILE)), ollama_reply(as_json(WORD_OK)))
    ran = _ok(whole.script(ASKED))
    assert _kinds(fake) == ["ROUTE", "WORD"]
    assert ran.has(f"→ /downstream {FILE}") == 1, ran.out
    route, word = (call_of(call) for call in fake.calls())
    assert route.user.startswith(f"Question: {ASKED}\n")
    assert word.user.startswith(f"Question: {ASKED}\nTool: poisson-graph\nResult:\n")


def test_f8_19_two_free_text_turns_are_two_of_each(whole: Box) -> None:
    fake = whole.use("ollama")
    fake.script(ollama_reply(as_json(TO_FILE)), ollama_reply(as_json(WORD_OK)), ollama_reply(as_json(TO_FILE)), ollama_reply(as_json(WORD_OK)))
    _ok(whole.script(ASKED, ASKED))
    assert _kinds(fake) == ["ROUTE", "WORD", "ROUTE", "WORD"]


def test_f8_19_a_route_that_names_no_command_is_followed_by_no_word(whole: Box) -> None:
    fake = whole.use("ollama")
    fake.script(ollama_reply(as_json({"command": "none", "args": []})), ollama_reply(as_json(WORD_OK)))
    ran = _ok(whole.script("is the weather nice?"))
    assert _kinds(fake) == ["ROUTE"]
    assert _count(ran, NO_ROUTE) == 1, ran.out


def test_f8_19_a_dropped_sentence_is_not_asked_for_again(whole: Box) -> None:
    fake = whole.use("ollama")
    fake.script(ollama_reply(as_json(TO_FILE)), ollama_reply(as_json({"sentences": ["one.", "two.", "three."]})), ollama_reply(as_json(WORD_OK)))
    ran = _ok(whole.script(ASKED))
    assert _kinds(fake) == ["ROUTE", "WORD"]
    assert WORD_OK["sentences"][0] not in ran.out


def test_f8_19_slash_commands_between_questions_send_nothing(whole: Box) -> None:
    fake = whole.use("ollama")
    fake.script(ollama_reply(as_json(TO_FILE)), ollama_reply(as_json(WORD_OK)))
    _ok(whole.script("/help", f"/downstream {FILE}", ASKED, "/doctor", "/model", "/learn", "/downstream"))
    assert _kinds(fake) == ["ROUTE", "WORD"]


def test_f8_19_with_an_api_model_too(whole: Box) -> None:
    fake = whole.use("anthropic")
    fake.script(anthropic_reply(as_json(TO_FILE)), anthropic_reply(as_json(WORD_OK)))
    _ok(whole.script("/help", ASKED, "/doctor"))
    assert _kinds(fake) == ["ROUTE", "WORD"]
    assert [one.path for one in fake.seen] == ["/v1/messages", "/v1/messages"]
    assert whole.ollama.calls() == [] and whole.url.seen == []


def test_f8_20_the_chat_offers_a_model_exactly_stage_2s_four_commands(whole: Box) -> None:
    fake = whole.use("ollama")
    fake.script(ollama_reply(as_json({"command": "none", "args": []})))
    _ok(whole.script(ASKED))
    route = call_of(fake.calls()[0])
    assert sorted(route.schema["properties"]["command"]["enum"]) == sorted(["/downstream", "/learn", "/doctor", "/help", "none"])
    assert route.system.startswith("You choose one command that answers a question about a software system under test.")
    offered = route.system.split("Commands you may choose:\n")[1].split("\n\nRules:")[0].split("\n")
    assert sorted(line.split(":")[0] for line in offered) == ["/doctor", "/downstream", "/help", "/learn"]
    for never in ("/model", "/exit", "/learn off", "/learn on"):
        assert never not in route.system, f"{never} was offered to a model"


# --- F8.21, F8.23: nothing of a bad or unfinished reply is printed --------------------------------


def test_f8_21_a_route_reply_that_does_not_parse_is_not_printed(whole: Box) -> None:
    fake = whole.use("ollama")
    fake.script(ollama_reply(f"Sure. Run /downstream. {MARK}"))
    ran = _ok(whole.script(ASKED, "/help"))
    assert MARK not in ran.out + ran.err
    assert _count(ran, NO_ROUTE) == 1, ran.out
    assert "→" not in ran.out, "a command was echoed as if it had been chosen"
    assert ran.has("none") == 0, "what ROUTE came to was printed"


def test_f8_21_a_route_reply_that_names_model_changes_nothing_and_is_not_printed(whole: Box) -> None:
    fake = whole.use("ollama")
    before = whole.file.read_bytes()
    fake.script(ollama_reply(as_json({"command": "/model", "args": ["none"]})))
    ran = _ok(whole.script("switch the model off"))
    assert _count(ran, NO_ROUTE) == 1, ran.out
    assert MODEL_NONE not in ran.out
    assert ran.has("none") == 0 and ran.has("/model") == 0, "what ROUTE named was printed"
    assert whole.file.read_bytes() == before


def test_f8_21_a_word_reply_that_breaks_its_schema_is_not_printed(whole: Box) -> None:
    fake = whole.use("ollama")
    fake.script(ollama_reply(as_json(TO_FILE)), ollama_reply(as_json({"sentences": ["one.", "two.", f"three {MARK}."]})))
    ran = _ok(whole.script(ASKED))
    assert MARK not in ran.out + ran.err
    assert ran.has(f"→ /downstream {FILE}") == 1
    assert "worded by" not in ran.out


def test_f8_21_a_word_reply_that_matches_is_printed_whole_or_left_out_by_the_guard(whole: Box) -> None:
    """Whether the guard passes these two sentences is F5's. Either they are printed whole
    with the worded-by line, or its note says they were left out."""
    fake = whole.use("ollama")
    fake.script(ollama_reply(as_json(TO_FILE)), ollama_reply(as_json(WORD_OK)))
    ran = _ok(whole.script(ASKED))
    shown = all(sentence in ran.out for sentence in WORD_OK["sentences"])
    if shown:
        assert f"worded by {TAG} on this machine" in ran.out
    else:
        assert not any(sentence in ran.out for sentence in WORD_OK["sentences"]), "one sentence of two was printed"
        assert "the model's sentence was left out: " in ran.out


def test_f8_23_a_route_that_never_finishes_prints_nothing_of_the_models_and_the_chat_goes_on(whole: Box) -> None:
    """This test waits ROUTE's 20 seconds."""
    fake = whole.use("ollama")
    whole_reply = as_json(ollama_reply(as_json({"command": "/downstream", "args": [MARK]}))).encode()
    fake.script({"partial": whole_reply[: whole_reply.index(MARK.encode()) + len(MARK)]})
    began = time.monotonic()
    ran = _ok(whole.script(ASKED, "/help"))
    assert 18 <= time.monotonic() - began <= 40
    assert MARK not in ran.out + ran.err
    assert _count(ran, NO_ROUTE) == 1, ran.out
    assert "/exit" in ran.out, "the chat did not go on to /help"
    assert _kinds(fake) == ["ROUTE"]
    assert wait_for(fake.calls()[0].closed.is_set, within=5)


# --- F8.22 ----------------------------------------------------------------------------------------


def test_f8_22_what_the_chat_sends_a_model_holds_nothing_captured_nothing_read_from_a_file_and_no_key(whole: Box) -> None:
    conversation, contents, earlier = "F8MARK-captured-conversation-text", "F8MARK-a-files-contents", "F8MARK-an-earlier-sessions-line"
    whole.set_keys()
    whole.patch.setenv("ANTHROPIC_AUTH_TOKEN", STRAY["ANTHROPIC_AUTH_TOKEN"])
    target = whole.project / FILE
    target.write_text(target.read_text(encoding="utf-8") + f"\n# {contents}\n", encoding="utf-8")
    captured = whole.project / ".poisson" / "trace"
    captured.mkdir(parents=True, exist_ok=True)
    (captured / "conversation-0001.jsonl").write_text(f'{{"role": "user", "content": "{conversation}"}}\n', encoding="utf-8")
    # an earlier session, with no model: its lines are kept in the chat's own files
    whole.save("none")
    _ok(whole.script(f"remember this {earlier}", f"/downstream {FILE}"))
    kept = "".join(data.decode("utf-8", "replace") for name, data in whole.written().items() if "/chat/" in name)
    assert earlier in kept, "the earlier session's line is not in the chat's files, so nothing was planted"
    # this session, with a model
    fake = whole.use("ollama")
    fake.script(ollama_reply(as_json(TO_FILE)), ollama_reply(as_json(WORD_OK)), ollama_reply(as_json(TO_FILE)), ollama_reply(as_json(WORD_OK)))
    _ok(whole.script(ASKED, "and what else does it reach?"))
    assert _kinds(fake) == ["ROUTE", "WORD", "ROUTE", "WORD"]
    for call in fake.calls():
        for marker in (conversation, contents, earlier):
            assert marker not in call.text, f"{marker} reached the model in a {call_of(call).kind} request"
        assert not leaks(call.text), "a key reached the model"


def test_f8_22_with_an_api_model_the_key_is_in_its_header_and_nowhere_else(whole: Box) -> None:
    whole.set_keys()
    fake = whole.use("anthropic")
    fake.script(anthropic_reply(as_json(TO_FILE)), anthropic_reply(as_json(WORD_OK)))
    ran = _ok(whole.script(ASKED, "/model", "/doctor"))
    assert not leaks(ran.out + ran.err), "a key was printed"
    for call in fake.calls():
        assert leaks(call.text) == [KEYS["ANTHROPIC_API_KEY"]]
        assert not leaks(call.body)
    for name, data in whole.written().items():
        assert not leaks(data), name


# --- F8.13, F8.14 ---------------------------------------------------------------------------------


def _priced() -> dict[str, Any]:
    rows = tomllib.loads(resources.files("poisson_labs.model").joinpath("prices.toml").read_text(encoding="utf-8"), parse_float=Decimal)["price"]
    for row in rows:
        if row["provider"] == "anthropic":
            return {"row": row, "rows": rows}
    raise AssertionError("the shipped price table has no row of Anthropic's")


def test_f8_13_the_line_about_what_goes_to_a_provider_is_printed_at_the_switch_and_not_at_a_question(whole: Box) -> None:
    whole.set_keys("ANTHROPIC_API_KEY")
    whole.save("none")
    route, word = anthropic_reply(as_json(TO_FILE)), anthropic_reply(as_json(WORD_OK))
    whole.api.script(route, word, route, word)
    ran = _ok(whole.script("/model api anthropic claude-haiku-5-5", ASKED, ASKED, "/model", "/help"))
    assert ran.out.count(NOTICE) == 1, ran.out
    assert ran.has("your questions, and the names and counts in each answer, go to Anthropic. " + NOTICE) == 1
    assert len(whole.api.calls()) == 4
    whole.api.script(route, word)
    again = _ok(whole.script(ASKED, "/model"))
    assert NOTICE not in again.out, "printed in a later session with no switch"


def test_f8_14_an_api_worded_answer_gets_the_cost_line_for_both_calls_together(whole: Box) -> None:
    priced = _priced()
    row = priced["row"]
    fake = whole.use("anthropic", model=row["model"])
    fake.script(anthropic_reply(as_json(TO_FILE), tokens=(1_200_000, 40_000)), anthropic_reply(as_json(WORD_OK), tokens=(2_300_000, 260_000)))
    ran = _ok(whole.script(ASKED))
    model = lab()
    choice = model.Choice(kind="api", provider="anthropic", model=row["model"], url=None, key_env="ANTHROPIC_API_KEY")
    both = model.cost_line(model.Usage(input_tokens=3_500_000, output_tokens=300_000), choice, priced["rows"])
    route_only = model.cost_line(model.Usage(input_tokens=1_200_000, output_tokens=40_000), choice, priced["rows"])
    assert both != route_only and both.endswith(f"Anthropic's prices of {row['as_of'].isoformat()}")
    assert ran.has(both) == 1, f"expected {both!r} in\n{ran.out}"
    assert ran.out.count("for this question") == 1


def test_f8_14_a_dropped_sentences_tokens_are_counted_all_the_same(whole: Box) -> None:
    priced = _priced()
    row = priced["row"]
    fake = whole.use("anthropic", model=row["model"])
    fake.script(
        anthropic_reply(as_json(TO_FILE), tokens=(1_200_000, 40_000)),
        anthropic_reply(as_json({"sentences": ["one.", "two.", "three."]}), tokens=(2_300_000, 260_000)),
    )
    ran = _ok(whole.script(ASKED))
    model = lab()
    choice = model.Choice(kind="api", provider="anthropic", model=row["model"], url=None, key_env="ANTHROPIC_API_KEY")
    both = model.cost_line(model.Usage(input_tokens=3_500_000, output_tokens=300_000), choice, priced["rows"])
    assert ran.has(both) == 1, f"expected {both!r} in\n{ran.out}"


def test_f8_14_a_model_with_no_price_gets_its_tokens_and_no_dollar_sign(whole: Box) -> None:
    fake = whole.use("anthropic", model="claude-not-in-the-table")
    fake.script(anthropic_reply(as_json(TO_FILE), tokens=(1_200, 40)), anthropic_reply(as_json(WORD_OK), tokens=(2_300, 260)))
    ran = _ok(whole.script(ASKED))
    assert ran.has(f"3,500 in, 300 out tokens · {UNPRICED}") == 1, ran.out
    assert "$" not in ran.out


def test_f8_14_the_open_model_and_no_model_get_no_cost_line(whole: Box) -> None:
    fake = whole.use("ollama")
    fake.script(ollama_reply(as_json(TO_FILE)), ollama_reply(as_json(WORD_OK)))
    ran = _ok(whole.script(ASKED))
    assert "for this question" not in ran.out and UNPRICED not in ran.out and "$" not in ran.out
    whole.save("none")
    ran = _ok(whole.script(ASKED, f"/downstream {FILE}"))
    assert "for this question" not in ran.out and UNPRICED not in ran.out and "$" not in ran.out


def test_f8_14_a_slash_command_gets_no_cost_line_with_an_api_model(whole: Box) -> None:
    whole.use("anthropic")
    ran = _ok(whole.script(f"/downstream {FILE}", "/help"))
    assert "for this question" not in ran.out and UNPRICED not in ran.out


# --- F8.12 ----------------------------------------------------------------------------------------


def test_f8_12_a_session_with_no_model_or_the_open_model_loads_no_provider_package(whole: Box) -> None:
    whole.set_keys()
    whole.save("none")
    ran = _ok(whole.script("/help", "/model", "/doctor", ASKED))
    assert ran.modules and not ran.loaded("anthropic") and not ran.loaded("openai")
    fake = whole.use("ollama")
    fake.script(ollama_reply(as_json(TO_FILE)), ollama_reply(as_json(WORD_OK)))
    ran = _ok(whole.script(ASKED, "/model", "/doctor"))
    assert ran.modules and not ran.loaded("anthropic") and not ran.loaded("openai")


def test_f8_12_slash_commands_load_no_provider_package_even_with_an_api_model_saved(whole: Box) -> None:
    whole.use("anthropic")
    ran = _ok(whole.script("/help", "/doctor", "/learn", f"/downstream {FILE}"))
    assert ran.modules and not ran.loaded("openai")


# --- F8.16, F8.17 ---------------------------------------------------------------------------------


def test_f8_16_a_saved_choice_that_cannot_be_used_gives_one_reason_line_and_the_chat_goes_on(whole: Box) -> None:
    before = whole.save("ollama")
    whole.stop_ollama()
    ran = _ok(whole.script(ASKED, "/help", f"/downstream {FILE}"))
    assert ran.has(HOME_NOT_RUNNING) == 1, ran.out
    assert _count(ran, NO_MODEL) == 1, ran.out
    assert "/exit" in ran.out and "ran " in ran.out, "the slash commands did not answer"
    assert whole.file.read_bytes() == before
    assert whole.model_calls() == []


def test_f8_16_with_no_model_free_text_gets_f5s_line_and_runs_nothing(whole: Box) -> None:
    whole.save("none")
    ran = _ok(whole.script(ASKED))
    assert ran.has(HOME_NONE) == 1
    assert _count(ran, NO_MODEL) == 1
    assert "ran " not in ran.out, "a command ran"


def test_f8_17_model_and_doctor_print_f8s_lines_as_they_are(whole: Box) -> None:
    whole.ollama.has()
    ran = _ok(whole.script("/model", "/doctor"))
    lines = [line for line in ran.lines]
    at = lines.index(MODEL_OLLAMA[0])
    assert tuple(lines[at : at + 4]) == MODEL_OLLAMA
    doctor = whole.doctor()
    at = lines.index(doctor[0])
    assert tuple(lines[at : at + 3]) == doctor


def test_f8_17_model_none_typed_in_the_chat_is_kept_for_the_next_session(whole: Box) -> None:
    whole.ollama.has()
    ran = _ok(whole.script("/model none", ASKED))
    assert ran.has(MODEL_NONE) == 1 and _count(ran, NO_MODEL) == 1
    later = _ok(whole.script(ASKED))
    assert later.has(HOME_NONE) == 1 and _count(later, NO_MODEL) == 1
    assert whole.model_calls() == []


# --- F8.3 to F8.7: the first run and pulling, at a terminal ---------------------------------------


def _pulls(box: Box) -> int:
    return len(box.ollama.calls("/api/pull"))


def test_f8_3_the_first_run_at_a_terminal_prints_the_step_and_its_question(box: Box) -> None:
    ran = _ok(box.typed(""))
    for line in step_lines("20.0"):
        assert ran.has(line) == 1, f"{line!r} is not in\n{ran.out}"
    assert ran.has(QUESTION) == 1
    assert ran.out.index(step_lines("20.0")[2]) < ran.out.index(QUESTION)
    assert "2.6 GB" not in ran.out and "qwen3:4b " not in ran.out


def test_f8_3_a_first_run_with_ollama_stopped_says_so_asks_nothing_and_starts_nothing(box: Box) -> None:
    box.stop_ollama()
    ran = _ok(box.typed("/help"))
    assert ran.has(NOT_RUNNING) == 1 and QUESTION not in ran.out
    assert "/exit" in ran.out, "the chat did not go on with no model"
    assert not box.ran.exists()


def test_f8_4_a_first_run_with_ollama_host_pointing_away_asks_nothing_of_any_model_address(box: Box) -> None:
    """The first run looks for the lab's own local server, on this machine at its default port.
    That is the one connection allowed here: no model address is asked, and no name is looked up."""
    box.patch.setenv("OLLAMA_HOST", "http://10.0.0.5:11434")
    ran = _ok(box.typed("/help", "/doctor", "is it there?"))
    assert ran.has(AWAY) == 1 and QUESTION not in ran.out
    own_server = [(host, LAB_PORT) for host in ("127.0.0.1", "::1", "localhost")]
    elsewhere = [entry for entry in box.watch.connects if (entry.get("host"), entry.get("port")) not in own_server]
    assert elsewhere == [] and box.watch.lookups == []


@pytest.mark.parametrize("answer", ["", "n", "N", "no", "Y", "yes"])
def test_f8_6_at_the_first_run_only_a_y_pulls(box: Box, answer: str) -> None:
    ran = _ok(box.typed(answer, "/help"))
    assert ran.has(QUESTION) == 1
    time.sleep(0.3)
    assert _pulls(box) == 0, f"{answer!r} started a pull"
    assert pulling() not in ran.out


def test_f8_6_at_the_first_run_a_y_typed_at_a_terminal_pulls_once(box: Box) -> None:
    ran = _ok(box.typed("y", "/help"))
    assert ran.has(pulling()) == 1, ran.out
    assert _pulls(box) == 1
    assert box.ollama.calls("/api/pull")[0].json == {"model": TAG, "stream": True}


@pytest.mark.parametrize("answer", ["", "n"])
def test_f8_6_at_model_ollamas_question_enter_and_n_pull_nothing(box: Box, answer: str) -> None:
    box.opened_before()
    ran = _ok(box.typed("/model ollama", answer, "/help"))
    assert "[y/N]" in ran.out, ran.out
    time.sleep(0.3)
    assert _pulls(box) == 0
    assert pulling() not in ran.out


def test_f8_6_at_model_ollamas_question_a_y_pulls_once(box: Box) -> None:
    box.opened_before()
    ran = _ok(box.typed("/model ollama", "y", "/help"))
    assert ran.has(pulling()) == 1, ran.out
    assert _pulls(box) == 1


def test_f8_6_in_script_mode_nothing_pulls(box: Box) -> None:
    """Script mode is never the first run, and a `y` on a pipe is a line of free text."""
    ran = _ok(box.script("y", "/model ollama", "y", "/model ollama llama3.2:latest", "y"))
    time.sleep(0.3)
    assert _pulls(box) == 0
    assert pulling() not in ran.out and pulling("llama3.2:latest") not in ran.out
    box.opened_before()
    ran = _ok(box.script("/model ollama", "y", "y"))
    time.sleep(0.3)
    assert _pulls(box) == 0


def test_f8_7_the_chat_takes_the_next_line_while_the_pull_goes_on_and_says_so_when_it_ends(box: Box) -> None:
    go = threading.Event()
    total = 2_497_280_480
    layer = "sha256:85e4a5b7b8ef0e48af0e8658f5aaab9c2324c76c1641493f4d1e25fce54b18b9"
    box.ollama.pull = [
        {"status": "pulling manifest"},
        {"status": "pulling 85e4a5b7b8ef", "digest": layer, "total": total, "completed": int(total * 0.404)},
        ("wait", go),
        *pull_events()[2:],
    ]
    box.ollama.script(ollama_reply(as_json({"command": "none", "args": []})))

    def let_go() -> None:
        go.set()
        wait_for(lambda: any(one["name"] == TAG for one in box.ollama.models), within=10)
        time.sleep(0.5)

    ran = _ok(box.typed("y", "/help", "is it ready yet?", let_go, "/help", "/help", "and now?"))
    assert ran.has(pulling()) == 1
    assert ran.out.index(pulling()) < ran.out.index("/exit"), "the chat waited for the pull before it took a line"
    downloading = [line for line in ran.lines if line.startswith("The model is still downloading (")]
    assert len(downloading) == 1 and re.fullmatch(r"The model is still downloading \(40% of 2\.5 GB\)\. Closest command: /[a-z]+\.", downloading[0]), ran.out
    assert ran.has(ready()) == 1, ran.out
    assert ran.out.index(downloading[0]) < ran.out.index(ready())
    assert _pulls(box) == 1
    assert _kinds(box.ollama) == ["ROUTE"], "after the ready line free text did not go to the model"


def test_f8_7_a_pull_that_fails_says_where_it_stopped_once(box: Box) -> None:
    box.ollama.pull = [{"status": "pulling manifest"}, {"error": "pull model manifest: file does not exist"}]
    ran = _ok(box.typed("y", "/help", "/help", "is it there?"))
    assert ran.has(stopped(0)) == 1, ran.out
    assert ready() not in ran.out
    assert _count(ran, NO_MODEL) == 1
    assert not box.ran.exists()
