"""F4.14 to F4.22: the loop. Which lines are commands; the menu; the first six commands
listed; free text with no model and with one; when a model is called; Enter on an empty prompt; the
keys that cancel and leave; and a failure inside a turn."""

from __future__ import annotations

import json
import os
import re
import time

import pytest
from f4_model import MODEL_LINES, NO_MODEL_HOME
from f4_support import (
    CLOSEST,
    CTRL_C_AGAIN,
    HEADLINE,
    HERE_COMMAND,
    LATER,
    LISTED,
    MARK,
    MAY_NAME,
    NO_SUCH,
    ONE_LINES,
    RAN,
    SENTENCES,
    SERVED,
    Box,
    Terminal,
    after_home,
    answered,
    closest,
    controls,
    in_order,
    mode_of,
    no_command,
    refused,
    said,
    slash_words,
    squeeze,
    unlisted,
    with_no_server,
)

TRUE = {"COLORTERM": "truecolor"}
NO_MODEL = "I have no model to read that with. Closest command: {}. Add one with /model."
NO_ROUTE = "I could not match that to a command. Closest command: {}."
WORDED_BY = "worded by stand-in-4b on this machine · the sentences and counts above are poisson-graph's and the lab's"


def ready(box: Box, *entries: object) -> Box:
    box.setup()
    box.file("prompts/refunds.md")
    box.f7(*(entries or (answered(),)))
    return box


def did_nothing(box: Box) -> None:
    """Nothing was asked of F7, of a model, or of F8's `/model`."""
    assert box.f7_asked() == [], "the downstream question was asked"
    assert box.model_asked("command") == [] and box.model_asked("route") == [] and box.model_asked("word") == []


# --- F4.14 ----------------------------------------------------------------------------------------


def test_f4_14_each_listed_command_runs_when_it_is_the_first_word_exactly(box: Box) -> None:
    ready(box)
    ran = box.script("/help", "/learn", "/doctor", "/model", "/downstream", "/exit", "/help")
    assert ran.code == 0, ran.said
    in_order(squeeze(ran.out), ["/exit leave the chat", "coding agents", squeeze(MODEL_LINES[0]), squeeze(HEADLINE)])
    # /doctor asks the downstream layer once what this checkout is called, when no name is recorded.
    assert len(box.f7_asked()) == 2 and len(box.model_asked("command")) == 1
    assert [one["question"]["ask"] for one in box.f7_asked()] == ["files", "working_tree"]
    assert ran.out.count(ONE_LINES["/exit"]) == 1, "the chat went on after /exit"


#: A word that is not a command, with whether the no-command line shows it.
NOT_COMMANDS = {
    # prefixes
    "/d": True,
    "/do": True,
    "/down": True,
    "/downstrea": True,
    "/h": True,
    "/hel": True,
    "/e": True,
    "/exi": True,
    "/mod": True,
    "/doc": True,
    "/lear": True,
    # likenesses
    "/helps": True,
    "/downstreams": True,
    "/quit": True,
    "/q": True,
    "/models": True,
    "/doctors": True,
    "/Help": False,
    "/HELP": False,
    "/Exit": False,
    "/exit!": False,
    "/?": False,
    "//help": False,
    "/help/": False,
    "/": False,
    # the rule for showing the word: 1 to 32 lowercase letters, digits or hyphens
    "/up": True,
    "/0": True,
    "/9-9": True,
    "/" + "a" * 32: True,
    "/" + "a" * 33: False,
    "/under_score": False,
    "/dot.ted": False,
    "/naïve": False,
    "/$HOME": False,
    '/qu"ote': False,
    # the front door's reserved names are not commands of the chat
    "/login": True,
    "/approve": True,
    "/init": True,
    "/github": True,
}


@pytest.mark.parametrize("word", list(NOT_COMMANDS))
def test_f4_14_a_prefix_or_a_likeness_gets_the_one_line_and_nothing_else_happens(box: Box, word: str) -> None:
    ready(box)
    before = box.picture(box.project)
    ran = box.script(word, "")
    assert ran.code == 0, ran.said
    assert said(after_home(ran.out)) == [no_command(word) if NOT_COMMANDS[word] else NO_SUCH]
    assert ran.err == ""
    did_nothing(box)
    assert box.picture(box.project) == before and box.programs() == []


@pytest.mark.parametrize("command", list(LATER))
def test_f4_14_a_later_stages_command_gets_the_same_line(box: Box, command: str) -> None:
    ready(box)
    ran = box.script(command, "", f"{command} 3", "/help")
    assert ran.code == 0, ran.said
    lines = said(after_home(ran.out))
    assert lines[:2] == [with_no_server(command)] * 2, "what follows the word changed the line, or something else was said"
    assert ONE_LINES["/exit"] in ran.out, "the chat did not go on to the next line"
    assert box.f7_asked() == [] and box.model_asked("command") == []


@pytest.mark.parametrize("line", ["/cloud send on", "/plan smoke", "/verdict 3", "/where irregular_ops", "/exit!", "/exi"])
def test_f4_14_an_unlisted_command_does_not_leave_or_write(box: Box, line: str) -> None:
    ready(box)
    before = box.picture(box.project)
    ran = box.script(line, "/learn")
    assert ran.code == 0, ran.said
    assert "downstream" in ran.out.split("for the commands.")[-1], "the chat left"
    assert box.picture(box.project) == before
    did_nothing(box)


@pytest.mark.parametrize("word", ["/ev\x1b[31mil", "/be\x07ll", "/de\x7fl"])
def test_f4_14_a_word_with_a_control_character_is_not_shown(box: Box, word: str) -> None:
    ran = box.script(word)
    assert said(after_home(ran.out)) == [NO_SUCH]
    assert controls(ran.out) == []


# --- F4.15 ----------------------------------------------------------------------------------------


def menu(term: Terminal) -> list[str]:
    """The commands the menu shows, each on a row with its one line."""
    rows = term.screen.window()
    return [command for command in (*LISTED, *LATER) if any(re.search(rf"(?<![\w/]){command}(?![\w-])\s+\S", row) and ONE_LINES.get(command, "\0") in row for row in rows)]


def test_f4_15_typing_a_slash_shows_the_listed_commands_with_their_one_lines(box: Box) -> None:
    ready(box)
    with box.terminal(env=TRUE) as term:
        term.home()
        assert menu(term) == []
        term.type("/")
        term.quiet()
        assert menu(term) == list(LISTED), term.screen.window_text()
        assert unlisted(term.screen.window_text()) == []
        did_nothing(box)


NARROWED = {
    "/d": ["/downstream", "/doctor"],
    "/do": ["/downstream", "/doctor"],
    "/dow": ["/downstream"],
    "/doc": ["/doctor"],
    "/m": ["/model"],
    "/l": ["/learn"],
    "/h": ["/help"],
    "/e": ["/exit"],
    "/x": [],
    "/v": [],
    "/ownstream": [],
}


@pytest.mark.parametrize("typed", list(NARROWED))
def test_f4_15_typing_more_narrows_them_by_prefix(box: Box, typed: str) -> None:
    ready(box)
    with box.terminal(env=TRUE) as term:
        term.home()
        term.type(typed)
        term.quiet()
        assert menu(term) == NARROWED[typed], term.screen.window_text()


@pytest.mark.parametrize("key", ["tab", "right"])
@pytest.mark.parametrize("typed,whole", [("/dow", "/downstream"), ("/he", "/help"), ("/ex", "/exit")])
def test_f4_15_completing_never_runs_anything(box: Box, typed: str, whole: str, key: str) -> None:
    ready(box)
    with box.terminal(env=TRUE) as term:
        term.home()
        term.type(typed)
        term.quiet()
        term.key(key)
        term.quiet()
        assert term.typed().split() == [whole], "the highlighted command was not completed on the line"
        assert term.child.poll() is None, "completing /exit left the chat"
        did_nothing(box)
        assert HEADLINE not in squeeze(term.text()) and term.text().count(ONE_LINES["/exit"]) <= 1
        term.key("enter")
        term.quiet()
        if whole == "/downstream":
            assert len(box.f7_asked()) == 1 and squeeze(HEADLINE) in squeeze(term.text())
        elif whole == "/exit":
            assert term.left() == 0


def test_f4_15_enter_runs_exactly_what_is_on_the_line(box: Box) -> None:
    ready(box)
    with box.terminal(env=TRUE) as term:
        term.home()
        term.type("/d")
        term.quiet()
        assert menu(term) == ["/downstream", "/doctor"]
        term.key("enter")
        term.quiet()
        assert no_command("/d") in term.text()
        did_nothing(box)
        assert "coding agents" not in term.text() and HEADLINE not in squeeze(term.text())


# --- F4.16 ----------------------------------------------------------------------------------------

EVERY_LINE = (
    "/help",
    "/learn",
    "/doctor",
    "/model",
    "/downstream",
    "/downstream prompts/refunds.md",
    "/downstream --pr",
    "/learn off",
    "/learn on",
    "",
    *(f"tell me about {word}" for row, _ in CLOSEST for word in row),
    "",
    "something else entirely",
)


def test_f4_16_the_listed_commands_at_stage_2_are_exactly_six() -> None:
    assert LISTED == ("/downstream", "/model", "/learn", "/doctor", "/help", "/exit")
    assert not set(LISTED) & set(LATER) and len(LATER) == 12
    assert set(MAY_NAME) == {"/downstream", "/learn", "/doctor", "/help"}


def test_f4_16_help_lists_exactly_the_six(box: Box) -> None:
    ran = box.script("/help")
    assert sorted(set(slash_words(after_home(ran.out)))) == sorted(LISTED)


@pytest.mark.parametrize("first", [True, False], ids=["a first run", "a later launch"])
@pytest.mark.parametrize("model", [False, True], ids=["no model", "a model"])
def test_f4_16_no_line_of_a_session_names_anything_unlisted(new: Box, first: bool, model: bool) -> None:
    box = ready(new, answered(), refused(), answered(whole=False, lines=[{"sentence": SENTENCES[0], "next": HERE_COMMAND}]))
    if not first:
        box.seen()
    if model:
        box.model(
            route=[{"command": "/verdict", "args": []}, {"command": "/history", "args": []}, {"command": "/downstream", "args": []}, {"command": "none", "args": []}],
            word=[{"sentences": ["1 scenario is reached."]}],
        )
    with box.terminal(env=TRUE, rows=50, cols=100) as term:
        if first:
            term.home()
        term.home()
        seen = [term.screen.window_text()]
        for line in EVERY_LINE:
            term.type(line)
            term.quiet(idle=0.15)
            seen.append(term.screen.window_text())
            term.key("enter")
            term.quiet(idle=0.25)
            seen.append(term.screen.window_text())
        term.type("/")
        term.quiet()
        seen.append(term.screen.window_text())
        term.key("ctrl-c")
        term.leave()
        seen.append(term.text())
    for text in seen:
        assert unlisted(text) == [], text


@pytest.mark.parametrize("how", ["a script", "plain lines"])
def test_f4_16_nor_in_plain_lines(new: Box, how: str) -> None:
    box = ready(new, answered(), refused())
    lines = [*EVERY_LINE, *LATER]
    ran = box.script(*lines) if how == "a script" else box.plain("n", *lines)
    assert ran.code == 0, ran.said
    typed = {with_no_server(command) for command in LATER} | set(LATER)
    kept = "\n".join(line for line in ran.out.splitlines() if line.strip() not in typed)
    assert unlisted(kept) == []
    assert ran.out.count("in this version. type / for the commands.") == len(set(LATER) - set(SERVED))
    assert ran.out.count("run poisson up, then type it again.") == len(set(LATER) & set(SERVED))


# --- F4.17 ----------------------------------------------------------------------------------------

LISTED_ROWS = [(word, command) for row, command in CLOSEST if command in LISTED for word in row]
UNLISTED_ROWS = [word for row, command in CLOSEST if command not in LISTED for word in row]
LINES = {
    # a word with a question mark after it is that word
    "what does refunds.md reach?": "/downstream",
    "What Does It REACH": "/downstream",
    "reach": "/downstream",
    # the first row that matches wins, wherever its word stands in the line
    "which model does this touch": "/downstream",
    "how do I pick the model": "/model",
    "what is the api key": "/model",
    "teach me how": "/learn",
    # a row whose command is not listed is passed over, and matching goes on down the table
    "did that make it worse": "/help",
    "what changed": "/learn",
    "did the model get better": "/model",
    "where does the plan reach": "/downstream",
    "where did it die": "/help",
    "show me the map": "/help",
    "run the baseline": "/help",
    # whole words only
    "unreachable": "/help",
    "models": "/help",
    "relearn": "/help",
    "howl": "/help",
    "something else entirely": "/help",
    "y": "/help",
}


def test_f4_17_the_table_is_section_7_3s() -> None:
    assert [command for _, command in CLOSEST] == ["/downstream", "/verdict", "/where", "/plan", "/setup", "/map", "/model", "/learn"]
    assert CLOSEST[0][0] == ("downstream", "reach", "reaches", "affect", "affects", "touch", "touches", "depend", "depends", "impact")
    assert CLOSEST[6][0] == ("model", "ollama", "qwen", "api", "key")
    assert CLOSEST[7][0] == ("learn", "teach", "how", "what")
    assert sum(len(row) for row, _ in CLOSEST) == 56
    for line, command in LINES.items():
        assert closest(re.findall(r"[a-z0-9]+", line.lower())) == command, line


def no_model_turns(box: Box, lines: dict[str, str]) -> None:
    ready(box)
    ran = box.script(*lines)
    assert ran.code == 0, ran.said
    assert said(after_home(ran.out)) == [NO_MODEL.format(command) for command in lines.values()]
    did_nothing(box)


def test_f4_17_free_text_with_no_model_gets_the_command_of_each_word_of_a_listed_row(box: Box) -> None:
    no_model_turns(box, {f"tell me about {word} please": command for word, command in LISTED_ROWS})
    no_model_turns(box, {word: command for word, command in LISTED_ROWS})


def test_f4_17_a_word_of_a_row_whose_command_is_not_listed_gets_help(box: Box) -> None:
    no_model_turns(box, {f"tell me about {word} please": "/help" for word in UNLISTED_ROWS})


def test_f4_17_the_first_row_that_matches_wins_and_only_whole_lowercase_words_match(box: Box) -> None:
    no_model_turns(box, LINES)


@pytest.mark.parametrize("line,command", [("what does refunds.md reach?", "/downstream"), ("tell me about the model", "/model"), ("teach me", "/learn"), ("did that make it worse", "/help")])
def test_f4_17_it_runs_nothing_and_the_command_becomes_next(box: Box, line: str, command: str) -> None:
    ready(box)
    before = box.picture(box.project)
    alone = box.script(line)
    assert said(after_home(alone.out)) == [NO_MODEL.format(command)]
    did_nothing(box)
    assert box.programs() == [] and box.picture(box.project) == before
    ran = box.script(line, "")
    assert ran.code == 0, ran.said
    lines = said(after_home(ran.out))
    assert lines[0] == NO_MODEL.format(command)
    assert lines[1] == f"› {command}", "Enter did not run the command the line gave"
    then = squeeze(ran.out)
    expected = {"/downstream": squeeze(HEADLINE), "/model": squeeze(MODEL_LINES[0]), "/learn": "/downstream", "/help": "/exit leave the chat"}[command]
    assert expected in then.split(f"› {command}", 1)[1]


def test_f4_17_on_a_terminal_and_in_plain_lines_too(box: Box) -> None:
    ready(box)
    assert NO_MODEL.format("/downstream") in box.plain("what does it reach").out
    did_nothing(box)
    with box.terminal(env=TRUE) as term:
        term.home()
        term.submit("what does it reach")
        assert NO_MODEL.format("/downstream") in squeeze(term.text())
        did_nothing(box)
        term.leave()


# --- F4.18 ----------------------------------------------------------------------------------------


def routed(box: Box, command: str, args: list[str], *more: dict[str, object]) -> None:
    box.model(route=[{"command": command, "args": args}, *more], word=[{"sentences": None}])


@pytest.mark.parametrize(
    "args",
    [["prompts/refunds.md"], [], ["booking-service"], ["--file", "prompts/refunds.md"], ["--part", "booking-service"], ["--pr"], ["--pr", "main"]],
    ids=" ".join,
)
def test_f4_18_the_chosen_command_is_echoed_and_runs_as_if_typed(box: Box, args: list[str]) -> None:
    typed = " ".join(["/downstream", *args])
    ready(box, answered())
    by_hand = box.script(typed)
    asked_by_hand = [one["question"] for one in box.f7_asked()]
    ready(box, answered())
    routed(box, "/downstream", args)
    box.script("/learn off")
    ran = box.script("what does this reach")
    assert ran.code == 0, ran.said
    assert len(box.model_asked("route")) == 1, "not one ROUTE call"
    assert box.model_asked("route")[0]["request"]["question"] == "what does this reach"
    assert [one["question"] for one in box.f7_asked()] == asked_by_hand, "it did not run through the same parser"
    lines = said(after_home(ran.out))
    assert lines[0] == f"→ {typed}", "the chosen command was not echoed first"
    was = [line for line in said(after_home(by_hand.out)) if "learn" not in line.split()[0] and "learned 1 of 1" not in line]
    assert lines[1:] == was, "the routed answer is not the typed answer"


@pytest.mark.parametrize("command,mark", [("/help", "/exit leave the chat"), ("/doctor", "coding agents"), ("/learn", "/downstream")])
def test_f4_18_a_model_may_name_help_doctor_and_bare_learn(box: Box, command: str, mark: str) -> None:
    ready(box)
    routed(box, command, [])
    ran = box.script("show me that")
    lines = said(after_home(ran.out))
    assert lines[0] == f"→ {command}" and mark in squeeze(ran.out)
    assert len(box.model_asked("route")) == 1


REFUSED_CHOICES = {
    "/model, outside what a model may name": {"command": "/model", "args": []},
    "/model api, which would switch the model": {"command": "/model", "args": ["api", "openai", "gpt-x"]},
    "/model none": {"command": "/model", "args": ["none"]},
    "/exit, which would leave": {"command": "/exit", "args": []},
    "/learn off, not its bare form": {"command": "/learn", "args": ["off"]},
    "/learn on, not its bare form": {"command": "/learn", "args": ["on"]},
    "/verdict, a later stage's": {"command": "/verdict", "args": []},
    "/plan, a later stage's": {"command": "/plan", "args": ["smoke"]},
    "/history": {"command": "/history", "args": []},
    "/login": {"command": "/login", "args": []},
    "a word that is no command": {"command": "/frobnicate", "args": []},
    "a prefix": {"command": "/down", "args": []},
    "arguments the parser refuses, an unknown flag": {"command": "/downstream", "args": ["--bogus"]},
    "arguments the parser refuses, --part with no name": {"command": "/downstream", "args": ["--part"]},
    "arguments the parser refuses, --file with no path": {"command": "/downstream", "args": ["--file"]},
    "none": {"command": "none", "args": []},
    "nothing": {"command": "", "args": []},
    "a timeout": {"raise": "TimeoutError"},
    "a failure": {"raise": "RuntimeError"},
    "a connection that fails": {"raise": "ConnectionError"},
}


@pytest.mark.parametrize("why", list(REFUSED_CHOICES))
@pytest.mark.parametrize("line", ["what does the refunds prompt reach", "did that make it worse"])
def test_f4_18_any_other_choice_prints_the_no_route_line_and_runs_nothing(box: Box, why: str, line: str) -> None:
    ready(box)
    box.model(route=[REFUSED_CHOICES[why]], word=[{"sentences": ["F4MARK a sentence nobody asked for."]}])
    before = box.picture(box.project)
    command = closest(line.split())
    ran = box.script(line, "/learn")
    assert ran.code == 0, ran.said
    lines = said(after_home(ran.out))
    assert lines[0] == NO_ROUTE.format(command), "F5's no-route line was not what was printed"
    assert "→" not in ran.out and MARK not in ran.said
    assert len(box.model_asked("route")) == 1 and box.model_asked("word") == []
    assert box.f7_asked() == [] and box.model_asked("command") == [], "the choice was run"
    assert "downstream" in lines[-1] and "learn" in lines[-1], "the chat left, or did not go on"
    assert "notes are off" not in ran.out and not (box.state / "learn.json").exists(), "/learn off was run"
    assert box.picture(box.project) == before


def test_f4_18_the_no_route_lines_command_becomes_next(box: Box) -> None:
    ready(box)
    box.model(route=[{"command": "none", "args": []}])
    ran = box.script("what does the refunds prompt reach", "")
    lines = said(after_home(ran.out))
    assert lines[:2] == [NO_ROUTE.format("/downstream"), "› /downstream"]
    assert len(box.f7_asked()) == 1 and len(box.model_asked("route")) == 1


def test_f4_18_one_route_call_for_each_line_of_free_text(box: Box) -> None:
    ready(box, answered(), answered(), answered())
    box.model(route=[{"command": "/downstream", "args": []}, {"command": "none", "args": []}, {"command": "/help", "args": []}], word=[{"sentences": None}])
    box.script("first question", "/help", "second question", "", "third question")
    assert [one["request"]["question"] for one in box.model_asked("route")] == ["first question", "second question", "third question"]


# --- F4.19 ----------------------------------------------------------------------------------------

SLASH_LINES = (
    "/help",
    "/learn",
    "/learn off",
    "/learn on",
    "/doctor",
    "/model",
    "/downstream",
    "/downstream prompts/refunds.md",
    "/downstream booking-service",
    "/downstream --file prompts/refunds.md",
    "/downstream --part booking-service",
    "/downstream --pr",
    "/verdict",
    "/down",
    "/exit",
)


@pytest.mark.parametrize("how", ["a script", "plain lines", "a terminal"])
def test_f4_19_a_slash_command_never_makes_a_model_call(box: Box, how: str) -> None:
    ready(box)
    box.model(route=[{"command": "/downstream", "args": []}], word=[{"sentences": ["F4MARK a sentence."]}])
    if how == "a terminal":
        with box.terminal(env=TRUE) as term:
            term.home()
            for line in SLASH_LINES[:-1]:
                term.submit(line)
            term.leave()
            text = term.text()
    else:
        ran = box.script(*SLASH_LINES) if how == "a script" else box.plain(*SLASH_LINES)
        assert ran.code == 0, ran.said
        text = ran.out
    assert box.model_asked("route") == [] and box.model_asked("word") == []
    # /doctor asks the downstream layer once what this checkout is called, when no name is recorded.
    assert len(box.f7_asked()) == 7
    assert MARK not in text and "worded by" not in text


def test_f4_19_nor_does_the_next_command_run_by_an_empty_line(box: Box) -> None:
    ready(box)
    box.model(route=[{"command": "none", "args": []}], word=[{"sentences": ["F4MARK a sentence."]}])
    ran = box.script("what does this reach", "")
    assert squeeze(HEADLINE) in squeeze(ran.out)
    assert len(box.model_asked("route")) == 1 and box.model_asked("word") == []
    assert MARK not in ran.out


def test_f4_19_word_is_called_once_for_free_text_after_the_fixed_lines_are_printed(box: Box) -> None:
    ready(box)
    sentence = "1 scenario reaches a changed part, and 24 runs were recorded for it."
    box.model(route=[{"command": "/downstream", "args": ["prompts/refunds.md"]}], word=[{"sentences": [sentence], "mark": "[F4 WORD IS CALLED]"}])
    ran = box.script("what does the refunds prompt reach")
    assert ran.code == 0, ran.said
    assert [one["what"] for one in box.model_asked() if one["what"] in ("route", "word")] == ["route", "word"]
    in_order(
        squeeze(ran.out),
        ["→ /downstream prompts/refunds.md", "downstream prompts/refunds.md, as a file", squeeze(HEADLINE), *SENTENCES, "[F4 WORD IS CALLED]", squeeze(sentence), WORDED_BY, RAN],
    )
    asked = box.model_asked("word")[0]["request"]
    assert asked["question"] == "what does the refunds prompt reach"


def test_f4_19_two_sentences_are_printed_whole_under_the_fixed_lines_before_the_next_row(box: Box) -> None:
    ready(box, answered(whole=False, lines=[{"sentence": SENTENCES[0], "next": HERE_COMMAND}]))
    two = ["1 scenario reaches a changed part.", "24 runs were recorded for it."]
    box.model(route=[{"command": "/downstream", "args": []}], word=[{"sentences": two}])
    ran = box.script("what does this reach")
    in_order(squeeze(ran.out), [squeeze(HEADLINE), SENTENCES[0], *two, WORDED_BY, HERE_COMMAND, RAN])
    assert ran.out.count(two[0]) == 1 and ran.out.count("worded by") == 1


def test_f4_19_a_dropped_sentence_is_not_printed_and_word_is_not_called_again(box: Box) -> None:
    ready(box)
    box.model(route=[{"command": "/downstream", "args": []}], word=[{"sentences": ["F4DROP 99 scenarios are reached."]}, {"sentences": ["A second try."]}])
    ran = box.script("what does this reach")
    assert ran.code == 0, ran.said
    assert len(box.model_asked("word")) == 1, "WORD was called again to mend a dropped sentence"
    assert "F4DROP" not in ran.out and "99 scenarios" not in ran.out and "A second try" not in ran.out
    assert "the model's sentence was left out: it held a number the tool did not give." in ran.out
    assert "worded by" not in ran.out
    in_order(squeeze(ran.out), [squeeze(HEADLINE), *SENTENCES, RAN])


@pytest.mark.parametrize("word", [{"sentences": None}, {"raise": "TimeoutError"}, {"raise": "RuntimeError"}], ids=["no sentence", "a timeout", "a failure"])
def test_f4_19_when_word_gives_nothing_the_fixed_lines_stand_alone(box: Box, word: dict[str, object]) -> None:
    ready(box)
    box.model(route=[{"command": "/downstream", "args": []}], word=[word])
    ran = box.script("what does this reach", "/help")
    assert ran.code == 0, ran.said
    in_order(squeeze(ran.out), [squeeze(HEADLINE), *SENTENCES, RAN, "/exit leave the chat"])
    assert "worded by" not in ran.out and MARK not in ran.out and "error:" not in ran.out
    assert len(box.model_asked("word")) == 1


def test_f4_19_word_is_not_called_when_no_command_was_chosen(box: Box) -> None:
    ready(box)
    box.model(route=[{"command": "none", "args": []}], word=[{"sentences": ["F4MARK a sentence."]}])
    ran = box.script("what does this reach", "something else", "/downstream")
    assert box.model_asked("word") == [] and MARK not in ran.out


# --- F4.20 ----------------------------------------------------------------------------------------


def test_f4_20_an_empty_line_runs_the_last_answers_next_echoed_first(box: Box) -> None:
    ready(box)
    ran = box.script("what does this reach", "")
    lines = said(after_home(ran.out))
    assert lines[:2] == [NO_MODEL.format("/downstream"), "› /downstream"]
    assert lines[2].startswith("downstream") and len(box.f7_asked()) == 1


def test_f4_20_with_no_next_an_empty_line_does_nothing(box: Box) -> None:
    ready(box)
    box.script("/learn off")
    for lines in (("",), ("", "", ""), ("/help", ""), ("/doctor", ""), ("/learn", ""), ("/verdict", ""), ("/downstream", "")):
        with_empty = box.script(*lines)
        asked = len(box.f7_asked())
        without = box.script(*[line for line in lines if line])
        assert with_empty.code == 0, with_empty.said
        assert said(with_empty.out) == said(without.out), f"an empty line after {lines[0] or 'nothing'!r} did something"
        assert asked == len(box.f7_asked())
        assert "›" not in with_empty.out


def test_f4_20_it_is_the_last_answers_next_and_no_older_one(box: Box) -> None:
    ready(box)
    ran = box.script("what does this reach", "/help", "")
    assert "› /downstream" not in ran.out and box.f7_asked() == []
    ran = box.script("what does this reach", "tell me about the model", "")
    assert said(after_home(ran.out))[2] == "› /model"
    assert box.f7_asked() == [] and len(box.model_asked("command")) == 1


def test_f4_20_a_next_that_is_no_slash_command_is_printed_and_never_run(box: Box) -> None:
    """F7's next step can be a shell command. The row is printed; Enter does
    nothing; nothing is started."""
    ready(box, refused(), answered(whole=False, lines=[{"sentence": SENTENCES[0], "next": HERE_COMMAND}]))
    box.git(None)
    trap = box.bin / "poisson"
    trap.write_text(f"#!/bin/sh\necho ran >> '{box.harness / 'ran.log'}'\n", encoding="utf-8")
    trap.chmod(0o755)
    ran = box.script("/downstream", "", "/downstream prompts/refunds.md", "", "")
    assert ran.code == 0, ran.said
    assert len([line for line in ran.lines if re.fullmatch(rf"\s*next\s+{re.escape(HERE_COMMAND)}", line)]) == 2, "the next row was not printed"
    assert len(box.f7_asked()) == 2
    assert "› poisson" not in ran.out
    assert box.programs() == [] and not (box.harness / "ran.log").exists(), "Enter started a program"


def test_f4_20_on_a_terminal_enter_on_an_empty_prompt_runs_next(box: Box) -> None:
    ready(box)
    with box.terminal(env=TRUE) as term:
        term.home()
        term.key("enter")
        term.quiet()
        assert box.f7_asked() == [] and "›" not in "\n".join(term.screen.lines()[:-4]).replace("› type", "")
        term.submit("what does this reach")
        assert box.f7_asked() == []
        term.key("enter")
        term.quiet()
        assert len(box.f7_asked()) == 1
        in_order(squeeze(term.text()), [NO_MODEL.format("/downstream"), "› /downstream", squeeze(HEADLINE)])
        term.key("enter")
        term.quiet()
        assert len(box.f7_asked()) == 1, "an answer with no next was run again"
        term.leave()


# --- F4.21 ----------------------------------------------------------------------------------------

LATE = "F4MARK a sentence that came too late."


def until(test: object, term: Terminal, timeout: float = 20) -> None:
    deadline = time.monotonic() + timeout
    while not test():  # type: ignore[operator]
        assert time.monotonic() < deadline, "the model was never called:\n" + term.text()
        term.quiet(idle=0.05, timeout=0.3)


@pytest.mark.parametrize("key", ["esc", "ctrl-c"])
def test_f4_21_esc_or_ctrl_c_during_route_prints_nothing_of_the_models(box: Box, key: str) -> None:
    ready(box)
    box.model(route=[{"command": "/downstream", "args": ["prompts/refunds.md"], "wait": 30}], word=[{"sentences": [LATE]}])
    with box.terminal(env=TRUE) as term:
        term.home()
        term.submit("what does the refunds prompt reach")
        until(lambda: box.model_asked("route"), term)
        started = time.monotonic()
        term.key(key)
        until(lambda: box.model_asked("route waited"), term)
        term.home()
        assert time.monotonic() - started < 10, "the call was not cancelled"
        assert box.model_asked("route waited")[0]["cancelled"] is True
        term.quiet(idle=1.0)
        assert "→" not in term.text() and MARK not in term.text(), "the model's late choice was shown"
        assert box.f7_asked() == [] and box.model_asked("word") == [], "the model's late choice was run"
        term.submit("/help")
        assert ONE_LINES["/exit"] in term.text(), "the next prompt did not follow"
        assert term.leave() == 0


@pytest.mark.parametrize("key", ["esc", "ctrl-c"])
def test_f4_21_esc_or_ctrl_c_during_word_keeps_the_fixed_lines_and_prints_nothing_of_the_models(box: Box, key: str) -> None:
    ready(box)
    box.model(route=[{"command": "/downstream", "args": ["prompts/refunds.md"]}], word=[{"sentences": [LATE], "wait": 30}])
    with box.terminal(env=TRUE, rows=40) as term:
        term.home()
        term.submit("what does the refunds prompt reach")
        until(lambda: box.model_asked("word"), term)
        term.quiet()
        in_order(squeeze(term.text()), ["→ /downstream prompts/refunds.md", squeeze(HEADLINE), *SENTENCES])
        started = time.monotonic()
        term.key(key)
        until(lambda: box.model_asked("word waited"), term)
        term.home()
        assert time.monotonic() - started < 10, "the call was not cancelled"
        assert box.model_asked("word waited")[0]["cancelled"] is True
        term.quiet(idle=1.0)
        text = term.text()
        in_order(squeeze(text), ["→ /downstream prompts/refunds.md", squeeze(HEADLINE), *SENTENCES])
        assert MARK not in text and "worded by" not in text and "left out" not in text
        assert len(box.model_asked("word")) == 1
        term.submit("/help")
        assert ONE_LINES["/exit"] in term.text(), "the next prompt did not follow"
        assert term.leave() == 0


def test_f4_21_ctrl_c_twice_on_an_empty_line_within_2_s_exits_130(box: Box) -> None:
    with box.terminal(env=TRUE) as term:
        term.home()
        term.key("ctrl-c")
        term.wait_for(CTRL_C_AGAIN)
        assert term.child.poll() is None, "one Ctrl-C left the chat"
        term.key("ctrl-c")
        assert term.left() == 130
        assert "Traceback" not in term.text() and "KeyboardInterrupt" not in term.text()


def test_f4_21_a_second_ctrl_c_after_2_s_does_not_leave(box: Box) -> None:
    with box.terminal(env=TRUE) as term:
        term.home()
        term.key("ctrl-c")
        term.wait_for(CTRL_C_AGAIN)
        term.quiet(idle=2.6, timeout=10)
        term.key("ctrl-c")
        term.quiet(idle=0.6)
        assert term.child.poll() is None, "a second Ctrl-C more than 2 s after the first left the chat"
        assert term.text().count(CTRL_C_AGAIN) == 2
        term.key("ctrl-c")
        assert term.left() == 130


def test_f4_21_ctrl_c_on_a_line_that_holds_something_clears_it(box: Box) -> None:
    ready(box)
    with box.terminal(env=TRUE) as term:
        term.home()
        term.type("/downstream prompts/refunds.md")
        term.quiet()
        term.key("ctrl-c")
        term.quiet()
        assert term.child.poll() is None and CTRL_C_AGAIN not in term.text()
        assert term.typed() in ("", "type / for commands · /model adds a model"), "the line was not cleared"
        term.key("enter")
        term.quiet()
        assert box.f7_asked() == [], "the cleared line was run"
        term.key("ctrl-c")
        term.wait_for(CTRL_C_AGAIN)
        term.submit("/help")
        term.key("ctrl-c")
        term.quiet(idle=0.6)
        assert term.child.poll() is None, "a Ctrl-C from before the last line counted"
        term.key("ctrl-c")
        assert term.left() == 130


@pytest.mark.parametrize("how", ["/exit", "Ctrl-D"])
def test_f4_21_exit_and_ctrl_d_exit_0_and_print_nothing_after_the_last_answer(box: Box, how: str) -> None:
    ready(box)
    with box.terminal(env=TRUE) as term:
        term.home()
        term.submit("/learn")
        last = max(at for at, line in enumerate(term.screen.lines()) if "/downstream" in line and "learn" in line)
        if how == "/exit":
            term.type("/exit")
            term.key("enter")
        else:
            term.key("ctrl-d")
        assert term.left() == 0
        after = [line for line in term.screen.lines()[last + 1 :] if line.strip()]
        left_over = [line for line in after if not line.lstrip().startswith(("›", ">")) and set(line.strip()) != {"─"}]
        assert left_over == [], f"something was printed after the last answer: {left_over}"


@pytest.mark.parametrize("lines", [("/learn", "/exit"), ("/learn",), ("/help", "/learn", "/exit", "/help")])
def test_f4_21_into_a_pipe_leaving_prints_one_line_break_and_no_more(box: Box, lines: tuple[str, ...]) -> None:
    ran = box.script(*lines)
    assert ran.code == 0 and ran.err == ""
    last = [line for line in ran.lines if line.strip()][-1]
    assert "downstream" in last, "something was printed after the last answer"
    assert re.fullmatch(r"\n{1,2}", ran.out[ran.out.rindex(last) + len(last) :]), "more than a line break follows the last answer"


def test_f4_21_ctrl_d_on_an_empty_line_in_plain_lines_exits_0(box: Box) -> None:
    ran = box.plain("/learn", leave=b"\x04")
    assert ran.code == 0, ran.said


# --- F4.22 ----------------------------------------------------------------------------------------

ERROR = re.compile(r"error: an unexpected failure inside poisson \((\w+)\); the details are in (\S+)")


def log_of(box: Box) -> str:
    return (box.state / "errors.log").read_text(encoding="utf-8", errors="replace")


@pytest.mark.parametrize("failure", ["RuntimeError", "ValueError", "KeyError", "OSError", "ZeroDivisionError"])
def test_f4_22_a_failure_inside_a_turn_prints_one_line_and_the_next_prompt_follows(box: Box, failure: str) -> None:
    ready(box, {"raise": failure, "text": "F4MARK what went wrong, in /etc/a-path/of-its-own.txt"}, answered())
    ran = box.script("/downstream", "/downstream prompts/refunds.md", "/help")
    assert ran.code == 0, ran.said
    lines = said(after_home(ran.out))
    found = ERROR.fullmatch(lines[0])
    assert found, f"the line is not cli-look's one line: {lines[0]!r}"
    assert found.group(1) == failure
    assert os.path.expanduser(found.group(2)) == str(box.state / "errors.log"), "the path is not the log's"
    for leaked in ("Traceback", MARK, "what went wrong", "/etc/a-path", "File \"", ".py"):
        assert leaked not in ran.said, f"{leaked!r} was printed"
    assert ran.err == ""
    in_order(squeeze(ran.out), [lines[0], squeeze(HEADLINE), "/exit leave the chat"])
    assert len(ERROR.findall(ran.out)) == 1


def test_f4_22_the_traceback_is_written_only_to_the_log(box: Box) -> None:
    ready(box, {"raise": "RuntimeError", "text": "F4MARK what went wrong"})
    before = box.picture(box.project)
    ran = box.script("/downstream")
    log = box.state / "errors.log"
    assert mode_of(log) == 0o600
    held = log_of(box)
    assert "Traceback (most recent call last)" in held and "RuntimeError: F4MARK what went wrong" in held
    assert box.picture(box.project) == before
    everywhere_else = "\n".join(
        path.read_text(encoding="utf-8", errors="replace") for path in box.xdg.rglob("*") if path.is_file() and path != log
    )
    assert "Traceback" not in everywhere_else + ran.said and "what went wrong" not in everywhere_else


def test_f4_22_a_failure_in_another_command_and_two_failures_newest_last(box: Box) -> None:
    ready(box, {"raise": "RuntimeError", "text": "F4MARK the first"}, {"raise": "LookupError", "text": "F4MARK the second"})
    ran = box.script("/model", "/downstream", "/downstream", "/learn", env={"F4_FAIL": "command"})
    assert ran.code == 0, ran.said
    assert [name for name, _ in ERROR.findall(ran.out)] == ["ZeroDivisionError", "RuntimeError", "LookupError"]
    held = log_of(box)
    in_order(held, ["ZeroDivisionError", "F4MARK the first", "F4MARK the second"])
    assert held.count("Traceback (most recent call last)") == 3
    assert "downstream" in said(ran.out)[-1], "the chat did not go on"


def test_f4_22_the_log_keeps_its_newest_megabyte(box: Box) -> None:
    ready(box, {"raise": "RuntimeError", "text": "F4MARK the newest"})
    log = box.state / "errors.log"
    log.write_text("OLDEST-LINE\n" + "an older traceback\n" * 70_000, encoding="utf-8")
    log.chmod(0o600)
    assert log.stat().st_size > 1_300_000
    box.script("/downstream")
    held = log_of(box)
    assert log.stat().st_size <= 1_048_576, "the log grew past 1 MB"
    assert "OLDEST-LINE" not in held and held.rstrip().endswith("RuntimeError: F4MARK the newest")
    assert "an older traceback" in held, "the older lines were thrown away whole"


def test_f4_22_on_a_terminal_too(box: Box) -> None:
    ready(box, {"raise": "RuntimeError", "text": "F4MARK what went wrong"}, answered())
    with box.terminal(env=TRUE, cols=200) as term:
        term.home()
        term.submit("/downstream")
        assert ERROR.search(term.text()) and MARK not in term.text() and "Traceback" not in term.text()
        term.submit("/downstream prompts/refunds.md")
        assert squeeze(HEADLINE) in squeeze(term.text())
        assert term.leave() == 0
    assert json.dumps("Traceback")[1:-1] in log_of(box)


def test_f4_22_the_home_line_is_still_the_stand_ins(box: Box) -> None:
    """The harness check for this file: with no script, the stand-in for F8 says there is no
    model, and the chat prints that line."""
    assert NO_MODEL_HOME in box.script().out
