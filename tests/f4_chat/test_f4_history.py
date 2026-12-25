"""F4.33 to F4.35: session history. Where the chat's files are, with which modes, and how many
are kept; what is never written; and recall, which is this folder's alone."""

from __future__ import annotations

import json
import os
import time
from datetime import datetime
from pathlib import Path

import pytest
from f4_model import PROMPT_MARK, RAW_MARK
from f4_support import (
    HEADLINE,
    KEY_NOT_KEPT,
    MARK,
    RAN,
    Box,
    Terminal,
    answered,
    mode_of,
    not_running,
    squeeze,
)

TRUE = {"COLORTERM": "truecolor"}
SESSION = ("/help", "/downstream prompts/refunds.md", "what does this reach", "/learn off", "/model", "/doctor", "/verdict")


def ready(box: Box, *entries: object) -> Box:
    box.setup()
    box.file("prompts/refunds.md")
    box.f7(*(entries or (answered(),)))
    return box


def answer_text(turn: dict[str, object]) -> str:
    held = turn["answer"]
    assert isinstance(held, (str, list)), "a turn's answer is neither text nor a list of lines"
    return held if isinstance(held, str) else "\n".join(str(line) for line in held)


def files_under(top: Path) -> list[Path]:
    return sorted(path for path in top.rglob("*") if path.is_file())


# --- F4.33 ----------------------------------------------------------------------------------------


@pytest.mark.parametrize("how", ["a script", "plain lines", "a terminal"])
def test_f4_33_the_chats_files_are_written_only_under_the_state_folder(box: Box, how: str) -> None:
    ready(box)
    (box.project / ".poisson" / "lab").mkdir(parents=True)
    before = box.picture()
    if how == "a script":
        assert box.script(*SESSION).code == 0
    elif how == "plain lines":
        assert box.plain(*SESSION).code == 0
    else:
        with box.terminal(env=TRUE) as term:
            term.home()
            for line in SESSION:
                term.submit(line)
            assert term.leave() == 0
    assert box.picture() == before, "something was written in the home folder, the project or the temporary folder"
    outside = [path for path in box.writes() if not box.inside(box.state, path)]
    assert outside == [], f"the chat wrote outside its state folder: {outside}"
    held = box.chat_folder()
    assert (held / "folder.json").is_file() and (held / "recall.txt").is_file() and len(box.transcripts()) == 1
    assert (box.state / "learn.json").is_file()


def test_f4_33_the_folder_is_0700_and_every_file_0600(box: Box) -> None:
    ready(box, {"raise": "RuntimeError", "text": "made up"}, answered())
    os.umask(0o022)
    assert box.script("/downstream", *SESSION).code == 0
    assert mode_of(box.state) == 0o700
    files = files_under(box.state)
    names = {path.name for path in files}
    assert {"first-run", "learn.json", "folder.json", "recall.txt", "errors.log"} <= names and any(name.endswith(".jsonl") for name in names)
    for path in files:
        assert mode_of(path) == 0o600, f"{path.relative_to(box.state)} is {oct(mode_of(path))}"


@pytest.mark.parametrize("where", ["XDG_STATE_HOME", "unset", "not absolute", "empty"])
def test_f4_33_the_state_folder_is_xdg_state_home_or_the_default(box: Box, where: str) -> None:
    ready(box)
    default = box.home / ".local" / "state" / "poisson-labs"
    box.seen(default)
    env = {"XDG_STATE_HOME": {"XDG_STATE_HOME": str(box.xdg), "unset": None, "not absolute": "state/here", "empty": ""}[where]}
    ran = box.script("/learn off", env=env)
    assert ran.code == 0, ran.said
    used, unused = (box.state, default) if where == "XDG_STATE_HOME" else (default, box.state)
    assert (used / "learn.json").is_file() and (used / "chat").is_dir()
    assert not (unused / "learn.json").exists() and not (unused / "chat").exists()
    assert not (box.project / "state").exists(), "a state folder that is not absolute was taken"


def test_f4_33_a_folders_files_are_under_the_first_16_hex_of_its_paths_sha_256(box: Box) -> None:
    ready(box)
    other = box.outside / "another-system"
    other.mkdir()
    box.script("/help")
    box.script("/learn", cwd=other)
    box.script("/doctor", args=("--dir", str(box.project / "prompts")), cwd=box.outside)
    ids = sorted(path.name for path in (box.state / "chat").iterdir())
    assert ids == sorted(box.folder_id(folder) for folder in (box.project, other, box.project / "prompts"))
    for folder in (box.project, other, box.project / "prompts"):
        held = json.loads((box.chat_folder(folder) / "folder.json").read_text(encoding="utf-8"))
        assert str(folder) in held.values(), "folder.json does not hold the folder's absolute path"
        assert box.recall(folder) == [{box.project: "/help", other: "/learn"}.get(folder, "/doctor")]


def test_f4_33_a_transcript_is_one_json_object_a_turn(box: Box) -> None:
    ready(box)
    before = time.time()
    assert box.script(*SESSION).code == 0
    (file,) = box.transcripts()
    turns = [json.loads(line) for line in file.read_text(encoding="utf-8").splitlines()]
    assert [turn["typed"] for turn in turns] == list(SESSION), "a turn's typed is not the line as typed"
    for turn in turns:
        assert sorted(turn) == ["answer", "at", "typed"]
        at = datetime.fromisoformat(str(turn["at"]).replace("Z", "+00:00"))
        assert at.tzinfo is not None and before - 5 <= at.timestamp() <= time.time() + 5
        assert "\x1b" not in answer_text(turn), "an escape sequence was kept"
    answers = [squeeze(answer_text(turn)) for turn in turns]
    assert "/exit leave the chat" in answers[0]
    assert "downstream prompts/refunds.md, as a file" in answers[1] and squeeze(HEADLINE) in answers[1] and RAN in answers[1]
    assert "I have no model to read that with. Closest command: /downstream." in answers[2]
    assert "coding agents" in answers[5] and not_running("/verdict") in answers[6]


def test_f4_33_on_a_terminal_the_transcript_holds_the_answers_plain(box: Box) -> None:
    ready(box)
    with box.terminal(env=TRUE) as term:
        term.home()
        for line in SESSION[:3]:
            term.submit(line)
        assert term.leave() == 0
    turns = box.turns()
    assert [turn["typed"] for turn in turns][:3] == list(SESSION[:3])
    assert squeeze(HEADLINE) in squeeze(answer_text(turns[1]))
    assert "\x1b" not in box.written() and "\x9b" not in box.written()


def test_f4_33_each_session_has_its_own_transcript_and_recall_grows_newest_last(box: Box) -> None:
    ready(box)
    for line in ("/help", "/learn", "/doctor"):
        assert box.script(line, "/verdict").code == 0
        time.sleep(1.05)
    assert len(box.transcripts()) == 3
    assert box.recall() == ["/help", "/verdict", "/learn", "/verdict", "/doctor", "/verdict"]


def test_f4_33_the_1000_newest_recall_lines_are_kept(box: Box) -> None:
    held = box.chat_folder()
    held.mkdir(parents=True)
    (held / "recall.txt").write_text("".join(f"an older line {n}\n" for n in range(1005)), encoding="utf-8")
    (held / "recall.txt").chmod(0o600)
    assert box.script("the newest line", "/help").code == 0
    lines = box.recall()
    assert len(lines) == 1000
    assert lines[-2:] == ["the newest line", "/help"] and lines[0] == "an older line 7"


def test_f4_33_the_50_newest_sessions_are_kept(box: Box) -> None:
    """53 sessions, each started in a second of its own."""
    for n in range(53):
        assert box.script(f"session {n}").code == 0
        time.sleep(1.02)
    files = box.transcripts()
    assert len(files) == 50, f"{len(files)} transcripts are kept"
    kept = sorted(int(str(turn["typed"]).split()[1]) for turn in box.turns())
    assert kept == list(range(3, 53)), "the sessions kept are not the 50 newest"
    assert len(box.recall()) == 53


# --- F4.34 ----------------------------------------------------------------------------------------

KEYS = {
    "OPENAI_API_KEY": "sk-F4MARK-openai-0123456789",
    "ANTHROPIC_API_KEY": "sk-ant-F4MARK-anthropic-0123456789",
    "SOME_SERVICE_TOKEN": "tok-F4MARK-service-0123456789",
    "DATABASE_SECRET": "sec-F4MARK-database-0123456789",
}
OWN_KEY = {"LAB_CRED": "cred-F4MARK-gateway-0123456789"}


def model_file(box: Box) -> None:
    """F8's file, saying the key is read from a variable whose name ends in none of the three."""
    box.state.mkdir(parents=True, exist_ok=True)
    file = box.state / "model.json"
    file.write_text(
        json.dumps(
            {
                "schema": "poisson.chat.model/1",
                "kind": "api",
                "provider": "url",
                "model": "some-model",
                "url": "https://gateway.example.invalid/v1",
                "key_env": "LAB_CRED",
                "chosen_at": "2026-11-20T10:00:00Z",
            }
        )
        + "\n",
        encoding="utf-8",
    )
    file.chmod(0o600)


def key_lines(values: dict[str, str]) -> list[str]:
    lines = []
    for value in values.values():
        lines += [f"/downstream {value}", f"my key is {value} what does it reach", f"/downstream --part {value}", f"/{value}", f"/model api https://x.example.invalid some-model {value}"]
    return lines


@pytest.mark.parametrize("how", ["a script", "plain lines", "a terminal"])
def test_f4_34_a_line_holding_a_key_variables_value_is_in_no_file(box: Box, how: str) -> None:
    ready(box, answered())
    model_file(box)
    values = {**KEYS, **OWN_KEY}
    lines = ["/help", *key_lines(values), "/learn"]
    if how == "a terminal":
        lines = ["/help", *key_lines({"OPENAI_API_KEY": KEYS["OPENAI_API_KEY"], **OWN_KEY}), "/learn"]
        with box.terminal(env={**TRUE, **values}, cols=120) as term:
            term.home()
            for line in lines:
                term.submit(line)
            assert term.leave() == 0
    else:
        ran = box.script(*lines, env=values) if how == "a script" else box.plain(*lines, env=values)
        assert ran.code == 0, ran.said
    written = box.written()
    for name, value in values.items():
        assert value not in written, f"the value of {name} was written to a file"
    typed = [turn["typed"] for turn in box.turns() if turn["typed"] != "/exit"]
    assert typed[0] == "/help" and typed[-1] == "/learn"
    assert typed[1:-1] == [KEY_NOT_KEPT] * (len(lines) - 2), "a line holding a key is not kept as the fixed words"
    recall = [line for line in box.recall() if line != "/exit"]
    assert recall[0] == "/help" and recall[-1] == "/learn" and set(recall[1:-1]) == {KEY_NOT_KEPT}


def test_f4_34_nor_in_the_log_of_a_failure(box: Box) -> None:
    secret = KEYS["OPENAI_API_KEY"]
    ready(box, {"raise": "RuntimeError", "text": f"the provider said: bad key {secret}"})
    ran = box.script("/downstream", env=KEYS)
    assert ran.code == 0 and "error: an unexpected failure" in ran.out
    assert secret not in ran.said, "the key was printed"
    assert "Traceback" in (box.state / "errors.log").read_text(encoding="utf-8")
    assert secret not in box.written(), "the key was written to the log"


def test_f4_34_a_variable_that_is_set_to_nothing_hides_no_line(box: Box) -> None:
    ready(box)
    ran = box.script("/help", "what does this reach", env={"EMPTY_API_KEY": "", "OTHER_TOKEN": ""})
    assert ran.code == 0, ran.said
    assert [turn["typed"] for turn in box.turns()] == ["/help", "what does this reach"]
    assert KEY_NOT_KEPT not in box.written()


def test_f4_34_a_line_that_holds_no_key_is_kept_as_typed(box: Box) -> None:
    ready(box)
    box.script("sk-not-a-key what does this reach", "/downstream OPENAI_API_KEY", env=KEYS)
    assert [turn["typed"] for turn in box.turns()] == ["sk-not-a-key what does this reach", "/downstream OPENAI_API_KEY"]
    assert KEY_NOT_KEPT not in box.written()


@pytest.mark.parametrize("how", ["a script", "a terminal"])
def test_f4_34_a_models_prompt_and_a_providers_raw_reply_are_in_no_file(box: Box, how: str) -> None:
    ready(box, answered(), answered(), {"raise": "RuntimeError", "text": "made up"})
    box.model(
        route=[{"command": "/downstream", "args": ["prompts/refunds.md"]}, {"command": "none", "args": []}, {"command": "/downstream", "args": []}, {"raise": "RuntimeError"}],
        word=[{"sentences": ["1 scenario is reached."]}, {"sentences": ["F4DROP 99."]}],
    )
    lines = ("what does the refunds prompt reach", "and what else", "", "once more what does it reach", "and again")
    if how == "a script":
        assert box.script(*lines).code == 0
    else:
        with box.terminal(env=TRUE) as term:
            term.home()
            for line in lines:
                term.submit(line)
            assert term.leave() == 0
    assert len(box.model_asked("route")) == 4 and len(box.model_asked("word")) >= 1
    written = box.written()
    assert PROMPT_MARK not in written, "a model's prompt was written to a file"
    assert RAW_MARK not in written, "a provider's raw reply was written to a file"
    assert "1 scenario is reached." in written, "the sentence that was shown is not in the transcript"
    assert "F4DROP" not in written, "a sentence the guard dropped was written to a file"


# --- F4.35 ----------------------------------------------------------------------------------------

HERE = ("/downstream prompts/refunds.md", "what does the booking tool reach", "/learn")
THERE = ("F4MARK typed in another folder", "/downstream F4MARK-elsewhere", "F4MARK the newest line there")


def seeded(box: Box) -> Path:
    """Recall for this folder, and for another one."""
    other = box.outside / "another-system"
    other.mkdir(exist_ok=True)
    for folder, lines in ((box.project, HERE), (other, THERE)):
        held = box.chat_folder(folder)
        held.mkdir(parents=True, exist_ok=True)
        (held / "recall.txt").write_text("".join(line + "\n" for line in lines), encoding="utf-8")
        (held / "recall.txt").chmod(0o600)
    return other


def press(term: Terminal, key: str) -> str:
    term.key(key)
    term.quiet(idle=0.25)
    return term.typed()


def test_f4_35_up_and_down_recall_the_lines_typed_in_this_folder(box: Box) -> None:
    seeded(box)
    with box.terminal(env=TRUE) as term:
        term.home()
        assert press(term, "up") == HERE[2]
        assert press(term, "up") == HERE[1]
        assert press(term, "up") == HERE[0]
        assert press(term, "down") == HERE[1]
        assert press(term, "down") == HERE[2]
        for _ in range(8):
            assert MARK not in press(term, "up"), "a line typed in another folder was recalled"
        assert MARK not in term.text()


def test_f4_35_a_recalled_line_runs_on_enter(box: Box) -> None:
    seeded(box)
    box.setup()
    box.file("prompts/refunds.md")
    box.f7(answered())
    with box.terminal(env=TRUE) as term:
        term.home()
        for _ in range(3):
            term.key("up")
            term.quiet(idle=0.2)
        assert box.f7_asked() == [], "recalling a line ran it"
        term.key("enter")
        term.quiet()
        assert len(box.f7_asked()) == 1 and squeeze(HEADLINE) in squeeze(term.text())


def test_f4_35_ctrl_r_searches_this_folders_lines_only(box: Box) -> None:
    seeded(box)
    with box.terminal(env=TRUE) as term:
        term.home()
        term.key("ctrl-r")
        term.type("booking")
        term.quiet()
        assert HERE[1] in term.screen.window_text(), "Ctrl-R did not find a line typed in this folder"
    with box.terminal(env=TRUE) as term:
        term.home()
        term.key("ctrl-r")
        term.type("elsewhere")
        term.quiet()
        assert THERE[1] not in term.screen.window_text() and "another folder" not in term.screen.window_text()


def test_f4_35_what_is_typed_in_one_folder_is_not_recalled_in_another(box: Box) -> None:
    other = box.outside / "another-system"
    other.mkdir()
    with box.terminal(env=TRUE) as term:
        term.home()
        term.submit("/learn")
        term.submit("F4MARK a line of this folder")
        assert press(term, "up") == "F4MARK a line of this folder", "a line typed in this session is not recalled"
        assert press(term, "up") == "/learn"
    with box.terminal(env=TRUE, cwd=other) as term:
        term.home()
        for _ in range(4):
            assert press(term, "up") in ("", "type / for commands · /model adds a model"), "another folder's line was recalled"
    with box.terminal(env=TRUE) as term:
        term.home()
        assert press(term, "up") == "F4MARK a line of this folder", "the lines of an earlier session here are not recalled"


def test_f4_35_recall_is_never_sent_to_a_model_or_to_any_address(box: Box) -> None:
    seeded(box)
    box.setup()
    box.file("prompts/refunds.md")
    box.f7(answered(), answered())
    box.model(route=[{"command": "/downstream", "args": []}], word=[{"sentences": ["1 scenario is reached."]}])
    with box.terminal(env=TRUE) as term:
        term.home()
        press(term, "up")
        press(term, "up")
        term.key("ctrl-c")
        term.quiet()
        term.submit("what does this reach")
        term.submit("and what about now")
        assert term.leave() == 0
    asked = box.model_asked("route") + box.model_asked("word")
    assert len(asked) == 4
    sent = json.dumps(asked)
    for line in (*HERE[:2], *THERE):
        assert line not in sent, f"a recalled line was given to the model: {line!r}"
    assert MARK not in sent.replace(PROMPT_MARK, "")
    away = [event for event in box.calls_out() if event["event"] == "f4.refused" or (isinstance(event["whom"], list) and event["whom"] and not str(event["whom"][0]).startswith(("127.", "/", "localhost", "::1")))]
    assert away == [], f"something was sent to {away}"
