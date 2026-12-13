"""On the drawn screen: `/model ollama`'s question, and the lines a download hands the chat.

F8's whole-lab tests hold both in plain lines (`tests/f8_model/test_f8_lab.py`, F8.6 and
F8.7), and nothing in the frozen chat tests holds either on a terminal: the frozen stand-in for
F8 never asks the question and its `download` gives nothing. These tests hand the child
`f4_model_pull.py` in its place.

They belong to F4.9's rule (a pull starts only on a `y` typed at a terminal), to the pull in
the background (one dim line when ready; the developer keeps typing meanwhile) and to free text
while the model is still downloading.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import pytest
from f4_model import MODEL_LINES, PULLING, STEP_QUESTION
from f4_support import HEADLINE, MARK, Box, Terminal, answered, in_order, squeeze

HERE = Path(__file__).resolve().parent
TRUE = {"COLORTERM": "truecolor"}
PULL = {"F4_MODEL": str(HERE / "f4_model_pull.py")}
ASK_LINES = (
    "model     qwen3:4b-instruct-2507-q4_K_M through Ollama is not on this machine yet:",
    "          a 2.5 GB download (11.5 GB free here).",
)
READY = f"stand-in-4b is ready · answers are now worded on this machine · {MARK}-ready"
STOPPED = f"the pull stopped at 40% · {MARK}-stopped"
DOWNLOADING = "The model is still downloading (40% of 2.5 GB). Closest command: {}."
HINT_NO_MODEL = "type / for commands · /model adds a model"


def download(box: Box, *lines: str, pct: int | None = None, size: str | None = None) -> dict[str, str]:
    """Write what `download` gives from now on, and give the environment that names the file."""
    file = box.harness / "download.json"
    file.write_text(json.dumps({"lines": list(lines), "pct": pct, "size": size}), encoding="utf-8")
    return {**PULL, "F4_DOWNLOAD": str(file)}


def row_of(term: Terminal, text: str) -> int:
    rows = [at for at, line in enumerate(term.screen.window()) if text in line]
    assert len(rows) == 1, f"{text!r} is on {len(rows)} rows of the window:\n{term.screen.window_text()}"
    return rows[0]


# --- /model ollama's question ---------------------------------------------------------------------


def test_f4_s2_on_a_terminal_model_ollama_prints_f8s_lines_and_asks_its_question(box: Box) -> None:
    with box.terminal(env={**TRUE, **PULL}) as term:
        term.home()
        term.submit("/model ollama")
        term.wait_for("[y/N]")
        term.quiet()
        in_order(squeeze(term.text()), [squeeze(line) for line in (*ASK_LINES, STEP_QUESTION)])
        asked = row_of(term, STEP_QUESTION)
        prompt = term.prompt_row()
        assert prompt is None or prompt < asked, "the prompt is drawn under a question that waits for its answer"
        below = [line for line in term.screen.window()[asked + 1 :] if line.strip()]
        assert below == [], f"something is drawn under the question: {below}"
        assert box.model_asked("pull") == [], "the question was answered before anything was typed"
        term.submit("n")
        term.home()
        assert term.prompt_row() is not None and term.prompt_row() > asked  # type: ignore[operator]
        assert box.model_asked("pull") == [] and squeeze(PULLING) not in squeeze(term.text())
        assert [one["args"] for one in box.model_asked("command")] == [["ollama"]]
        assert term.leave() == 0


ANSWERS = {
    "n": (b"n\r", False),
    "Enter": (b"\r", False),
    "y": (b"y\r", True),
    "Y, which is not y": (b"Y\r", False),
    "yes, which is not y": (b"yes\r", False),
    "Esc": (b"\x1b", False),
    "Ctrl-C": (b"\x03", False),
    "Ctrl-D": (b"\x04", False),
}


@pytest.mark.parametrize("answer", list(ANSWERS))
def test_f4_s2_at_model_ollamas_question_only_a_y_typed_at_the_terminal_pulls(box: Box, answer: str) -> None:
    keys, pulls = ANSWERS[answer]
    with box.terminal(env={**TRUE, **PULL}) as term:
        term.home()
        term.submit("/model ollama")
        term.wait_for("[y/N]")
        term.quiet()
        term.send(keys)
        term.home()
        assert len(box.model_asked("pull")) == (1 if pulls else 0), "only a y typed at a terminal pulls"
        assert squeeze(term.text()).count(squeeze(PULLING)) == (1 if pulls else 0)
        assert term.child.poll() is None, "answering the question left the chat"
        term.submit("/help")
        assert "the commands and the keys" in term.text(), "the next prompt did not follow"
        assert term.leave() == 0


def test_f4_s2_the_answer_to_the_question_is_not_a_turn(box: Box) -> None:
    with box.terminal(env={**TRUE, **PULL}) as term:
        term.home()
        term.submit("/model ollama")
        term.wait_for("[y/N]")
        term.quiet()
        term.submit("y")
        term.home()
        assert "I have no model to read that with" not in term.text(), "the answer was taken as a line of free text"
        assert term.leave() == 0
    assert [turn["typed"] for turn in box.turns() if turn["typed"] != "/exit"] == ["/model ollama"]
    assert [line for line in box.recall() if line != "/exit"] == ["/model ollama"]


def test_f4_s2_the_other_forms_of_model_ask_nothing(box: Box) -> None:
    with box.terminal(env={**TRUE, **PULL}) as term:
        term.home()
        term.submit("/model")
        assert squeeze(MODEL_LINES[0]) in squeeze(term.text()) and "[y/N]" not in term.text()
        assert term.prompt_row() is not None
        assert term.leave() == 0


def test_f4_s2_in_script_mode_the_question_is_not_asked_and_nothing_pulls(box: Box) -> None:
    ran = box.script("/model ollama", "y", "/help", env=PULL)
    assert ran.code == 0, ran.said
    in_order(squeeze(ran.out), [squeeze(line) for line in ASK_LINES])
    assert "[y/N]" not in ran.out, "a question was asked of a pipe"
    assert box.model_asked("pull") == [] and PULLING not in ran.out
    assert "I have no model to read that with" in ran.out, "the line y was not a turn of its own"
    assert "the commands and the keys" in ran.out


@pytest.mark.parametrize("answer,pulls", [("n", False), ("", False), ("y", True)], ids=["n", "an empty line", "y"])
def test_f4_s2_in_plain_lines_the_question_is_a_line_and_the_answer_is_read_as_a_line(box: Box, answer: str, pulls: bool) -> None:
    ran = box.plain("/model ollama", answer, "/help", env=PULL)
    assert ran.code == 0, ran.said
    assert STEP_QUESTION + " " in ran.out
    assert len(box.model_asked("pull")) == (1 if pulls else 0)
    assert ran.out.count(PULLING) == (1 if pulls else 0)
    assert "I have no model" not in ran.out, "the answer to the question was taken as a turn"
    assert "the commands and the keys" in ran.out


# --- the lines a download hands the chat ----------------------------------------------------------


def test_f4_s2_a_line_of_the_download_is_printed_above_the_prompt_while_the_developer_types(box: Box) -> None:
    """The pull in the background: one dim line when ready; the developer keeps typing
    meanwhile. No key is pressed between the line being there to hand out and its being on the
    screen."""
    env = download(box)
    with box.terminal(env={**TRUE, **env}) as term:
        term.home()
        term.type("what does this")
        term.quiet()
        assert READY not in term.text()
        download(box, READY)
        term.wait_for(READY, timeout=10)
        term.quiet()
        assert term.typed() == "what does this", "what was being typed did not stay on the prompt"
        at = row_of(term, READY)
        assert at < term.prompt_row(), "the line is not above the input area"  # type: ignore[operator]
        row = term.screen.grid[at]
        start = "".join(cell.ch for cell in row).index(READY)
        assert all(cell.look.dim for cell in row[start : start + len(READY)] if cell.ch != " "), "the line is not dim"
        term.type(" reach")
        term.quiet(idle=2.5)
        assert term.typed() == "what does this reach"
        assert term.text().count(READY) == 1, "the line was printed again"
        term.key("ctrl-c")
        assert term.leave() == 0


def test_f4_s2_a_line_of_the_download_is_printed_once_before_the_next_prompt(box: Box) -> None:
    env = download(box, STOPPED)
    with box.terminal(env={**TRUE, **env}) as term:
        term.home()
        term.wait_for(STOPPED, timeout=10)
        term.submit("/help")
        term.submit("/help")
        term.quiet(idle=2.5)
        assert term.text().count(STOPPED) == 1
        assert term.leave() == 0


@pytest.mark.parametrize("how", ["a script", "plain lines"])
def test_f4_s2_in_plain_lines_a_line_of_the_download_is_printed_once(box: Box, how: str) -> None:
    env = download(box, READY)
    lines = ("/help", "/help", "what does this reach")
    ran = box.script(*lines, env=env) if how == "a script" else box.plain(*lines, env=env)
    assert ran.code == 0, ran.said
    assert [line.strip() for line in ran.lines].count(READY) == 1, ran.out
    assert ran.out.index(READY) < ran.out.index("the commands and the keys"), "it was not printed before the next line was taken"


def test_f4_s2_free_text_while_the_model_downloads_gets_f5s_line_and_runs_nothing(box: Box) -> None:
    box.setup()
    box.f7(answered())
    env = download(box, pct=40, size="2.5 GB")
    with box.terminal(env={**TRUE, **env}) as term:
        term.home()
        term.submit("what does this reach")
        assert DOWNLOADING.format("/downstream") in squeeze(term.text())
        assert "I have no model to read that with" not in term.text()
        assert box.f7_asked() == [], "the closest command was run"
        assert term.typed() == "Enter runs /downstream", "the closest command did not become next"
        term.key("enter")
        term.quiet()
        assert len(box.f7_asked()) == 1 and squeeze(HEADLINE) in squeeze(term.text())
        assert term.leave() == 0


@pytest.mark.parametrize("how", ["a script", "plain lines"])
def test_f4_s2_in_plain_lines_free_text_while_the_model_downloads_gets_f5s_line(box: Box, how: str) -> None:
    env = download(box, pct=40, size="2.5 GB")
    lines = ("tell me about the model", "did that make it worse")
    ran = box.script(*lines, env=env) if how == "a script" else box.plain(*lines, env=env)
    assert ran.code == 0, ran.said
    said = [line.strip() for line in ran.lines if line.strip()]
    assert DOWNLOADING.format("/model") in said and DOWNLOADING.format("/help") in said
    assert "I have no model to read that with" not in ran.out
    assert box.model_asked("command") == [], "the closest command was run"


def test_f4_s2_when_nothing_downloads_free_text_gets_the_no_model_line(box: Box) -> None:
    env = download(box)
    with box.terminal(env={**TRUE, **env}) as term:
        term.home()
        assert term.typed() == HINT_NO_MODEL
        term.submit("what does this reach")
        assert "I have no model to read that with. Closest command: /downstream." in squeeze(term.text())
        assert "still downloading" not in term.text()
        time.sleep(0.1)
        assert term.leave() == 0
