"""An agent that answers in its own words: `poisson init` asks one question and can finish.

Such an agent has no fixed reply, so its code does not say which answers are good, and a setup file
needs at least one rule for that. At block 3 the person is asked for a word or phrase every good
answer holds. With one, an answer that holds it, in any capitals, is the success. With Enter, any
answer at all is, and the person is told what that start cannot tell, with the rule that can, ready to copy.

Every repo here is made up, and nothing of one is run.
"""

from __future__ import annotations

import re
import sys
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import f9_support as s
import pytest
from test_f9_a_reply_on_giving_up import CREATE, HEAD, LOOP, MODEL_ONLY, RAISES, desk, pending

from poisson_labs import _first_rule as first
from poisson_labs.harness import rules
from poisson_labs.setup_cli import with_cap

HEARD = "your agent answers in its own words, so its code does not say which answers are good."
ASKED = "a word or phrase that every good answer holds, or Enter to start with any answer at all:"
UNDER = ("this start tells an answer from no answer. it does not tell a good answer from a bad one. when you know what a good one holds, "
         "add it to poisson.toml:")
IN_A_DICT = HEAD + f'''def answer(message):
    messages = [{{"role": "user", "content": message}}]
    return {{"reply": {CREATE}.choices[0].message.content}}
'''
AGENTS = {"text": MODEL_ONLY, "text, and an exception": RAISES, "a dict": IN_A_DICT}


def loads(folder: Path) -> Any:
    """The file as a run's loader reads it: its outcomes, and its rules beside them."""
    held = s.lab("poisson_labs.harness.setup").load_setup(folder / "poisson.toml", repo=folder)
    return SimpleNamespace(success=held.outcomes.success, default=held.outcomes.default, rules=held.rules)


def counted(held: Any, output: Any, exception: str | None = None) -> str:
    """The outcome a conversation of this answer has under the file's rules."""
    sample = SimpleNamespace(output=output, exception=exception, scenario="late-parcel", ended=None, replies=(), forbidden_tools=())
    return rules.evaluate(held.rules, sample, judges={}, custom={}, default=held.default)


def asked(lab: Any, folder: Path, **extra: str) -> s.Term:
    """`poisson init` at a terminal, up to the first block's keys."""
    term = s.Term(["init", "--dir", str(folder)], env=lab.environ(extra), cwd=folder)
    term.wait_for("a accept")
    return term


def third(term: s.Term) -> str:
    """The screen from the third block on, as printed."""
    said = s.plain(term.out)
    return said[said.index(" 3 of 4"):]


def finished(term: s.Term, folder: Path) -> None:
    """Blocks 3 and 4 accepted, the cap typed, and the file there."""
    term.key("a")
    term.key("a")
    term.wait_for(s.CAP_PROMPT)
    term.line("2.00")
    term.wait_for("wrote poisson.toml")
    term.process.terminate()
    term.end()
    assert (folder / "poisson.toml").is_file()


# ---------------------------------------------------------------- the walk

@pytest.mark.parametrize("shape", sorted(AGENTS))
def test_a_phrase_makes_an_answer_that_holds_it_the_success(served, tmp_path: Path, shape: str) -> None:
    lab, folder = served(), desk(tmp_path / "desk", AGENTS[shape]).folder
    term = asked(lab, folder)
    term.key("a")
    term.key("a")
    term.wait_for(ASKED)
    assert third(term).index(HEARD) < third(term).index(ASKED)
    assert "a accept" not in third(term), "the block is offered before the question is answered"
    term.line('  we\'ve "sent" a café voucher ')
    term.wait_for("a accept")
    assert UNDER not in s.plain(term.out)
    finished(term, folder)
    held = loads(folder)
    wrap = (lambda text: {"reply": text}) if shape == "a dict" else str
    assert held.success == "resolved"
    for good in ('Done: we\'ve "sent" a café voucher.', 'WE\'VE "SENT" A CAFÉ VOUCHER', 'We\'ve "Sent" a Café voucher'):
        assert counted(held, wrap(good)) == "resolved", good
    for other in ("We have sent nothing.", ""):
        assert counted(held, wrap(other)) == held.default == "unresolved"
    assert counted(held, None) == "unresolved"
    if shape == "text, and an exception":
        assert counted(held, None, "LookupError") == "app_error"
    assert pending(folder) == [], "poisson setup proposes over what the person said"


@pytest.mark.parametrize("shape", sorted(AGENTS))
def test_enter_starts_with_any_answer_and_says_what_that_does_not_tell(served, tmp_path: Path, shape: str) -> None:
    lab, folder = served(), desk(tmp_path / "desk", AGENTS[shape]).folder
    term = asked(lab, folder)
    term.key("a")
    term.key("a")
    term.wait_for(ASKED)
    term.line("")
    term.wait_for(UNDER)
    shown = third(term)
    copied = shown[shown.index(UNDER) + len(UNDER):shown.index("  a accept")]
    finished(term, folder)
    held = loads(folder)
    wrap = (lambda text: {"reply": text, "tokens": 12}) if shape == "a dict" else str
    assert (held.success, held.default) == ("answered", "answered")
    assert counted(held, wrap("Your parcel is on its way.")) == "answered"
    for empty in (wrap(""), wrap("   "), None):
        assert counted(held, empty) == "no_answer"
    if shape == "text, and an exception":
        assert counted(held, None, "LookupError") == "app_error"
    assert pending(folder) == [], "poisson setup proposes over the start the person chose"

    # The rule to copy, put as printed where it says: the loader takes it.
    file = folder / "poisson.toml"
    text = file.read_text(encoding="utf-8")
    at, end = text.index("[outcomes]"), text.index("[cap]")
    file.write_text(text[:at] + copied + text[end:], encoding="utf-8")
    held = loads(folder)
    assert (held.success, held.default) == ("resolved", "unresolved")
    assert counted(held, wrap(f"So: {first.EXAMPLE}.")) == counted(held, wrap(first.EXAMPLE.upper())) == "resolved" and counted(held, wrap("Anything else.")) == "unresolved"


def test_accept_all_still_asks_and_the_file_is_written(served, tmp_path: Path) -> None:
    """`A` at the first block accepts what remains. What a good answer is cannot be accepted, only
    said, so it is asked, as the cap is."""
    lab, folder = served(), desk(tmp_path / "desk", MODEL_ONLY).folder
    term = asked(lab, folder)
    term.key("A")
    term.wait_for(ASKED)
    term.line("on its way")
    term.wait_for(s.CAP_PROMPT)
    term.line("2.00")
    term.wait_for("wrote poisson.toml")
    term.process.terminate()
    term.end()
    assert loads(folder).success == "resolved"


def test_the_end_of_input_at_the_question_writes_nothing(served, tmp_path: Path) -> None:
    lab, folder = served(), desk(tmp_path / "desk", MODEL_ONLY).folder
    term = asked(lab, folder)
    term.key("A")
    term.wait_for(ASKED)
    term.close_input()
    assert term.end(10) == 0
    assert "nothing was written" in s.plain(term.out) and not (folder / "poisson.toml").exists()


def test_the_end_of_input_at_a_blocks_keys_ends_the_walk(served, tmp_path: Path) -> None:
    lab, folder = served(), desk(tmp_path / "desk", MODEL_ONLY).folder
    term = asked(lab, folder)
    term.close_input()
    assert term.end(10) == 0
    assert "nothing was written" in s.plain(term.out) and not (folder / "poisson.toml").exists()


def test_e_opens_on_worked_lines_and_not_an_empty_table(served, tmp_path: Path) -> None:
    given = tmp_path / "given.toml"
    program = tmp_path / "editor.py"
    program.write_text(f"import shutil, sys\nshutil.copy(sys.argv[1], {str(given)!r})\n", encoding="utf-8")
    lab, folder = served(), desk(tmp_path / "desk", MODEL_ONLY).folder
    term = asked(lab, folder, EDITOR=f"{sys.executable} {program}")
    term.key("a")
    term.key("a")
    term.wait_for(ASKED)
    term.line("")
    term.wait_for(UNDER)
    term.key("e")
    held = s.toml(given.read_text(encoding="utf-8"))
    assert held["outcomes"]["success"] == "answered" and len(held["rule"]) == 1
    finished(term, folder)


# ---------------------------------------------------------------- what is said, and when

def test_nothing_is_said_to_be_missing_for_what_the_question_answers(served, tmp_path: Path) -> None:
    lab, folder = served(), desk(tmp_path / "desk", MODEL_ONLY).folder
    term = asked(lab, folder)
    said = s.plain(term.out)
    assert "what is missing" not in said and "no success" not in said and "press e" not in said
    term.process.terminate()
    term.end()


def test_the_other_missing_parts_are_said_at_the_start(served, tmp_path: Path) -> None:
    repo = desk(tmp_path / "desk", MODEL_ONLY)
    (repo.folder / "scenarios/desk.jsonl").unlink()
    lab = served()
    term = asked(lab, repo.folder)
    said = s.plain(term.out)
    assert "no scenarios" in said and said.index("no scenarios") < said.index(" 1 of 4") and "no success" not in said
    term.process.terminate()
    term.end()


def test_an_agent_with_a_fixed_reply_is_not_asked(served, tmp_path: Path) -> None:
    lab, folder = served(), desk(tmp_path / "desk", LOOP).folder
    term = asked(lab, folder)
    assert "no success" in s.plain(term.out)
    term.key("A")
    term.end()
    assert ASKED not in s.plain(term.out)


def test_through_a_pipe_it_prints_what_to_add_and_writes_nothing(tmp_path: Path) -> None:
    folder = desk(tmp_path / "desk", MODEL_ONLY).folder
    done = s.poisson("init", "--dir", str(folder), env={"PATH": "/usr/bin:/bin", "POISSON_LAB_HOME": str(tmp_path / "home"), "HOME": str(tmp_path)},
                     cwd=folder)
    assert done.returncode == 0, done.stderr
    assert "nothing was written" in done.stdout and not (folder / "poisson.toml").exists()
    said = done.stdout[done.stdout.index("what is missing"):]
    assert HEARD in said and "press e" not in said
    held = s.toml(said[said.index("    # in the place of"):said.index("  or give the setup")])
    assert held["outcomes"]["success"] == "resolved" and held["rule"][0]["when"] == "result_regex"


# ---------------------------------------------------------------- the phrase, as a rule

#: What a person types, a good answer, and one that is not: what a pattern reads otherwise, such as
#: a dot, stands for itself.
PHRASES = [
    ("order", "Order B20 is on its way.", "Your parcel is on its way."),
    ("on its way", "It is On Its Way.", "It is on itsXway."),
    ("$4.50", "That is $4.50 back.", "That is $4x50 back."),
    ("[sent]", "Status: [SENT]", "Status: sent"),
    ("(sent)", "Status: (Sent)", "Status: sent"),
    ('"sent"', 'We marked it "Sent".', "We marked it sent."),
    ("we've sent", "We've sent it.", "We have sent it."),
    ("Café Zoë", "The CAFÉ ZOË voucher", "The Cafe Zoe voucher"),
    ("заказ", "Ваш ЗАКАЗ в пути", "Ваш груз в пути"),
    ("c:\\new", "See C:\\New for it.", "See c:new for it."),
    ("what? yes*+{2}|^", "So WHAT? YES*+{2}|^ it is", "what yes"),
    ("50%, sold & paid-up #1", "50%, SOLD & paid-up #1", "50% sold"),
]


@pytest.mark.parametrize("shape", ["text", "a dict"])
@pytest.mark.parametrize(("phrase", "good", "bad"), PHRASES)
def test_a_phrase_is_found_in_any_capitals_and_means_only_itself(tmp_path: Path, shape: str, phrase: str, good: str, bad: str) -> None:
    folder = desk(tmp_path / "desk", AGENTS[shape]).folder
    (folder / "poisson.toml").write_text(with_cap(first.begun(s.propose(folder)["text"], phrase), "2.00"), encoding="utf-8")
    held = loads(folder)
    wrap = (lambda text: {"reply": text}) if shape == "a dict" else str
    for answer in (phrase, good, phrase.upper(), phrase.lower(), f"{good} {bad}"):
        assert counted(held, wrap(answer)) == "resolved", (answer, held.rules)
    assert counted(held, wrap(bad)) == "unresolved", held.rules


@pytest.fixture(scope="module")
def of_a_dict(tmp_path_factory: pytest.TempPathFactory) -> Any:
    """The outcome of a dict under the first rule for a phrase, for an agent that returns one."""
    text = s.propose(desk(tmp_path_factory.mktemp("dict") / "desk", IN_A_DICT).folder)["text"]

    def outcome(phrase: str, answer: Any) -> str:
        table = s.toml(first.begun(text, phrase))
        said = next(one for one in table["rule"] if one["when"] == "result_regex")
        return str(said["outcome"] if re.search(said["value"], rules.output_text(answer)) else table["outcomes"]["default"])

    return outcome


@pytest.mark.parametrize(("phrase", "answer"), [
    ("order", {"order": "B20", "reply": ""}),
    ("order", {"order_id": 7, "reply": "It is on its way."}),
    ("order", {"rows": [{"my order": "B20"}], "reply": "yes", "order": None}),
    ("id\": \"B", {"id": "B20"}),
    ("B20, ", {"a": "B20", "b": "C"}),
    ("2014", {"reply": "It left \u2014 yes."}),
    ("u2014", {"reply": "It left \u2014 yes."}),
    ("new", {"reply": "Hello.\new days"}),
    ("true", {"true": "no", "reply": "yes"}),
    ("7", {"7": "no", "reply": "yes"}),
])
def test_a_word_that_is_only_a_keys_name_or_how_a_dict_is_written_is_not_in_the_answer(of_a_dict: Any, phrase: str, answer: Any) -> None:
    assert of_a_dict(phrase, answer) == "unresolved"


@pytest.mark.parametrize(("phrase", "answer"), [
    ("order", {"order": "none", "reply": "Your ORDER is on its way."}),
    ("order", {"rows": [{"order": ""}, {"x": ["a", "my order"]}]}),
    ("order", {"reply": "an \"order\": sent"}),
    ("new", {"reply": "See C:\\New for it."}),
    ("\u2014 yes", {"reply": "It left \u2014 YES."}),
    ("\u00c9t\u00e9", {"reply": "l'\u00e9T\u00c9"}),
    ("\U0001f4e6", {"reply": "sent \U0001f4e6"}),
    ("true", {"approved": True, "reply": ""}),
    ("42.5", {"total": 42.5}),
    ("42", {"order": 1, "total": 42}),
])
def test_a_word_in_a_value_is_wherever_the_value_is(of_a_dict: Any, phrase: str, answer: Any) -> None:
    assert of_a_dict(phrase, answer) == "resolved"


@pytest.mark.parametrize("space", ["\u00a0", "\u2003", "\u3000", "\u2028", "\x0b", "\x1c", "\x1f", "\x85", " \t\r\n\f"])
def test_a_space_of_any_kind_is_no_answer_in_a_dict_as_it_is_none_as_text(of_a_dict: Any, space: str) -> None:
    assert re.search(first.EMPTY, space)
    assert of_a_dict("", {"reply": space, "tokens": 3}) == "no_answer"
    assert of_a_dict("", {"reply": space + "yes"}) == "answered"


def test_a_long_dict_is_searched_at_once(of_a_dict: Any) -> None:
    for answer in ({"rows": [{"order": 1}] * 20_000, "z": "no"}, {"z": "orde" * 50_000}, {"order " * 2_000: "no"}, {"z": "\\" * 100_000}):
        began = time.perf_counter()
        assert of_a_dict("order", answer) == "unresolved"
        assert time.perf_counter() - began < 1.0


def test_a_dicts_text_has_its_letters_as_they_are() -> None:
    """What `result_contains`, `result_regex` and a metric read of it."""
    from poisson_labs.harness import adapters

    answer = {"b": "It left \u2014 caf\u00e9 \U0001f4e6", "a": 1}
    assert rules.output_text(answer) == '{"a": 1, "b": "It left \u2014 caf\u00e9 \U0001f4e6"}' == adapters._text(answer)


@pytest.mark.parametrize(("phrase", "line"), [
    ("on its way", "value = '(?i)on its way'   # (?i): in any capitals"),
    ("$4.50", r"value = '(?i)\$4\.50'   # (?i): in any capitals"),
    ("we've sent", 'value = "(?i)we\'ve sent"   # (?i): in any capitals'),
    ("50%, sold & paid-up #1]", "value = '(?i)50%, sold & paid-up #1]'   # (?i): in any capitals"),
    ("Café", "value = '(?i)Café'   # (?i): in any capitals"),
])
def test_the_rule_in_the_file_reads_as_the_phrase_does(phrase: str, line: str) -> None:
    """Only what a pattern would read otherwise is written another way."""
    assert line in first.block(["[outcomes]"], phrase)


# ---------------------------------------------------------------- the start, known again

@pytest.mark.parametrize("shape", sorted(AGENTS))
def test_the_start_is_known_for_as_long_as_it_is_the_only_rule(tmp_path: Path, shape: str) -> None:
    proposal = s.propose(desk(tmp_path / "desk", AGENTS[shape]).folder)
    assert first.needed(proposal)
    any_answer, said = first.begun(proposal["text"], ""), first.begun(proposal["text"], "on its way")
    assert first.any_answer(s.toml(any_answer)) and not first.any_answer(s.toml(said))
    own = '\n[[rule]]\noutcome = "no_answer"\nwhen = "result_contains"\nvalue = "I cannot help"\n'
    assert not first.any_answer(s.toml(any_answer.replace("\n[cap]", own + "\n[cap]")))
    assert not first.any_answer({}) and not first.any_answer({"outcomes": 3, "rule": "x"})


def test_a_first_block_the_person_left_unfinished_does_not_stop_the_question(tmp_path: Path) -> None:
    """What is wrong with that block is said before the cap, with its line."""
    text = s.propose(desk(tmp_path / "desk", RAISES).folder)["text"].replace('kind = "call"', "kind = ")
    copied = s.toml("\n".join(first.to_copy(text)))
    assert copied["outcomes"]["success"] == "resolved" and [one["when"] for one in copied["rule"]] == ["exception", "result_regex"]
    assert 'success = "answered"' in first.begun(text, "")


@pytest.mark.parametrize("answer", [{"reply": "yes"}, {"lines": ["a", ""]}, {"reply": '":"'}, {"reply": "\\"}, {"reply": "", "sources": [{"title": "Parcels"}]}, {"a": 'say "hi": now'}])
def test_a_dict_with_text_anywhere_is_an_answer(tmp_path: Path, answer: Any) -> None:
    held = s.toml(first.begun(s.propose(desk(tmp_path / "desk", IN_A_DICT).folder)["text"], ""))
    assert not re.search(held["rule"][0]["value"], rules.output_text(answer))


@pytest.mark.parametrize("answer", [{"reply": ""}, {}, {"reply": None, "tokens": 3}, {"reply": " ", "sources": []}, {"reply": "\n\t"}, {'say "hi"': ""}, {"a": {"b": ""}}])
def test_a_dict_with_no_text_is_none(tmp_path: Path, answer: Any) -> None:
    held = s.toml(first.begun(s.propose(desk(tmp_path / "desk", IN_A_DICT).folder)["text"], ""))
    assert re.search(held["rule"][0]["value"], rules.output_text(answer))


@pytest.mark.parametrize("last", ["", "yes"], ids=["no text at the end", "text at the end"])
def test_an_answer_with_many_empty_keys_is_read_at_once(tmp_path: Path, last: str) -> None:
    """Each piece of the pattern is read one way only: with two, every empty key doubled the time."""
    pattern = re.compile(s.toml(first.begun(s.propose(desk(tmp_path / "desk", IN_A_DICT).folder)["text"], ""))["rule"][0]["value"])
    for many in (18, 20, 22, 20_000):
        answer = rules.output_text({"rows": [{"": 1}] * many, "z": last})
        began = time.perf_counter()
        found = pattern.search(answer)
        took = time.perf_counter() - began
        assert took < 0.5, f"{many} empty keys took {took:.1f} s"
        assert (found is None) is (last != "")
