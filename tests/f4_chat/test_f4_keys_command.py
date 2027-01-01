"""`/keys`: which keys a run of this folder's setup needs, which were found and where, read from
the local server's key report (`GET /keys`), with what each is for and never a value.

- It is listed with the setup commands once the local server answers, and not before. A model
  may name its bare form; nothing a model writes reaches its hidden question.
- Each key the report names is shown by its name, `missing` or where it was found (the shell,
  the folder's `.env`, the keychain, the keys folder), and what it is for.
- A key the report names missing is asked for at the first run's hidden question: what is typed
  goes to the keychain alone, as a generic password whose service is the variable's own name and
  whose account is `poisson-labs`, and is said stored or skipped without its value. Enter skips.
  A key found is never asked for; with no keychain on the machine, nothing is asked.
- A planted key is in no output, no file the chat or the server writes, no transcript or recall
  line, no command line and no request to the local server.

The local server is the stand-in of `f4_run_server.py`, answering the key report too; the keychain
is the stand-in of `f4_keychain.py`, which keeps its items in the test's own folder.
"""

from __future__ import annotations

import copy
import importlib
import json
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from f4_keychain import Keychain, install
from f4_run_server import API, Stand, env_for, home_for
from f4_support import Box, after_home, not_running

OPENAI, ANTHROPIC, OWN = "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "CS_AGENTS_MODEL_KEY"
#: The planted keys. A typed one travels to the keychain hex-encoded.
MARKER = "sk-" + "proj-KCMARKERtyped4Rt8Yw2Nq6Zp"
FOUND_MARKER = "sk-" + "ant-api03-KCMARKERfound3Lm9Vx7Bc"
MODEL_MARKER = "sk-" + "proj-KCMARKERmodel5Hs1Qe8Wd"
ACCOUNT = "poisson-labs"
ONE_LINE = "which keys a run needs, and which were found"
FOR_OPENAI = "for a system that calls OpenAI's models"
WHERE_WORDS = {"shell": "found in your shell", "env_file": "found in this folder's .env", "keychain": "found in the keychain",
               "file": "found in the keys folder"}
REFUSED_SENTENCE = "The key report could not be read here."


def key(name: str, where: str | None) -> dict[str, Any]:
    return {"name": name, "needed_for": "model", "found": where is not None, "where": where}


class KeysStand(Stand):
    """The run screen's stand-in server, answering the key report (O5) as it is told to."""

    def __init__(self, keys: list[dict[str, Any]] | None = None, *, refuse: bool = False, **how: Any) -> None:
        self.keys = [key(OPENAI, None)] if keys is None else keys
        self.refuse = refuse
        super().__init__(**how)

    def route(self, method: str, path: str, query: str, body: Any) -> tuple[int, Any]:
        if path == f"{API}/keys" and method == "GET":
            if self.refuse:
                return 500, {"error": "internal", "reason": None, "sentence": REFUSED_SENTENCE, "next": None}
            return 200, {"schema": "poisson.api.keys/1", "keys": copy.deepcopy(self.keys)}
        return super().route(method, path, query, body)

    def key_reads(self) -> list[Any]:
        return self.asked("GET", f"{API}/keys")


@pytest.fixture
def stands(box: Box) -> Iterator[Any]:
    made: list[KeysStand] = []

    def make(keys: list[dict[str, Any]] | None = None, **how: Any) -> KeysStand:
        stand = KeysStand(keys, **how)
        made.append(stand)
        home_for(box, stand)
        box.setup()
        return stand

    yield make
    for one in made:
        one.close()


def keychain(box: Box) -> Keychain:
    return install(box.bin, box.harness / "keychain")


def forms(value: str) -> tuple[str, ...]:
    return value, value.encode("utf-8").hex()


def asked(name: str) -> re.Pattern[str]:
    return re.compile(rf"(?m)^\s*{name}\b[^\n]*\bhidden\b")


def row(text: str, name: str) -> str:
    """The one line of `/keys`'s answer that names this key."""
    found = [line for line in text.splitlines() if re.search(rf"(?<![\w]){name}(?![\w])", line) and "hidden" not in line
             and "stored" not in line and "skipped" not in line]
    assert len(found) == 1, f"not one line names {name}:\n{text}"
    return found[0]


def at_keys(box: Box, **env: str | None) -> Any:
    term = box.terminal(env=env_for(box, **env))
    term.home()
    term.submit("/keys")
    return term


def answer(term: Any, name: str, typed: str | None, *, keys: tuple[str, ...] = ("enter",)) -> None:
    term.wait_for(lambda screen: asked(name).search("\n".join(screen.logical())) is not None)
    term.quiet()
    if typed:
        term.type(typed)
    for one in keys:
        term.key(one)
    term.quiet()


def files_holding(root: Path, values: tuple[str, ...], *, but: tuple[Path, ...] = ()) -> list[str]:
    left_out = {path.resolve() for path in but}
    found = []
    for path in root.rglob("*"):
        if not path.is_file() or path.is_symlink() or path.resolve() in left_out:
            continue
        try:
            data = path.read_bytes()
        except OSError:
            continue
        if any(value.encode("utf-8") in data for value in values):
            found.append(str(path.relative_to(root)))
    return found


# --- listed --------------------------------------------------------------------------------------


def test_kc_keys_is_listed_with_the_setup_commands_once_the_server_answers(box: Box, stands: Any) -> None:
    stands()
    ran = box.script("/help", env=env_for(box))
    helped = after_home(ran.out)
    line = next((one for one in helped.splitlines() if re.search(r"(?<![\w/])/keys(?![\w-])", one)), None)
    assert line is not None and ONE_LINE in line, helped
    assert helped.index("/setup") < helped.index("/keys"), helped


def test_kc_keys_is_not_listed_while_no_server_answers(box: Box) -> None:
    box.setup()
    ran = box.script("/help", "/keys", env=env_for(box))
    text = after_home(ran.out)
    assert "/keys " not in text.split(not_running("/keys"))[0], text
    assert not_running("/keys") in text, text


def test_kc_a_model_may_name_the_bare_form_once_it_is_listed() -> None:
    text = importlib.import_module("poisson_labs.chat._text")
    assert "/keys" not in text.NAMES and "/keys" not in text.MAY_NAME
    text.list_results(True)
    try:
        assert "/keys" in text.NAMES and text.ONE_LINE["/keys"] == ONE_LINE
        assert tuple(text.MAY_NAME.get("/keys") or ()) == ("/keys",)
    finally:
        text.list_results(False)
    assert "/keys" not in text.NAMES and "/keys" not in text.MAY_NAME


# --- the report ------------------------------------------------------------------------------------


def test_kc_each_key_of_the_report_is_shown_with_where_it_was_found_and_what_it_is_for(box: Box, stands: Any) -> None:
    stand = stands([key(OPENAI, "shell"), key(ANTHROPIC, None), key(OWN, "env_file"), key("PARTNER_API_KEY", "keychain"),
                    key("TEAM_API_KEY", "file")])
    ran = box.script("/keys", env=env_for(box))
    text = after_home(ran.out)
    assert len(stand.key_reads()) == 1, "the key report was not read once"
    assert WHERE_WORDS["shell"] in row(text, OPENAI) and FOR_OPENAI in row(text, OPENAI)
    assert re.search(r"\bmissing\b", row(text, ANTHROPIC)) and "found" not in row(text, ANTHROPIC)
    assert WHERE_WORDS["env_file"] in row(text, OWN) and re.search(r"\bfor\b.*\bmodel", row(text, OWN))
    assert WHERE_WORDS["keychain"] in row(text, "PARTNER_API_KEY")
    assert WHERE_WORDS["file"] in row(text, "TEAM_API_KEY")
    # in script mode nothing is asked
    assert "hidden" not in text, text


def test_kc_a_report_that_names_no_key_says_so_and_asks_nothing(box: Box, stands: Any) -> None:
    keychain(box)
    stands([])
    ran = box.script("/keys", env=env_for(box))
    text = after_home(ran.out)
    assert re.search(r"(?i)\bno key\b", text), text
    assert "hidden" not in text, text


def test_kc_a_report_that_could_not_be_read_is_said_and_nothing_is_asked(box: Box, stands: Any) -> None:
    chain = keychain(box)
    stands(refuse=True)
    with at_keys(box) as term:
        term.quiet(idle=1.0)
        text = term.text()
        assert REFUSED_SENTENCE in text and "hidden" not in text, text
        term.leave()
    assert chain.items() == {}


# --- asked, stored, said -----------------------------------------------------------------------------


def test_kc_a_missing_key_is_asked_at_a_hidden_question_and_stored_under_its_own_name(box: Box, stands: Any) -> None:
    chain = keychain(box)
    stands([key(OPENAI, None), key(ANTHROPIC, None)])
    with at_keys(box) as term:
        answer(term, OPENAI, MARKER)
        answer(term, ANTHROPIC, None)
        text = term.text()
        assert chain.items() == {OPENAI: {"account": ACCOUNT, "value": MARKER}}, "the key is not kept under its own name"
        assert f"{OPENAI} stored in the keychain." in text and f"{ANTHROPIC} skipped." in text, text
        for value in forms(MARKER):
            assert value.encode("utf-8") not in term.raw, "what was typed reached the terminal"
        term.leave()


def test_kc_at_plain_lines_a_missing_key_is_asked_and_stored_and_never_printed(box: Box, stands: Any) -> None:
    chain = keychain(box)
    stands([key(OPENAI, None)])
    ran = box.plain("/keys", MARKER, env=env_for(box))
    assert asked(OPENAI).search(ran.out), ran.out
    assert chain.items() == {OPENAI: {"account": ACCOUNT, "value": MARKER}}, (ran.out, ran.said)
    for value in forms(MARKER):
        assert value not in ran.out and value not in ran.said, "what was typed was printed"


NO_KEYS = ("/downstream", "/plan smoke", "  /exit", "what broke my agent?", "sk-one sk-two")


@pytest.mark.parametrize("typed", NO_KEYS)
def test_kc_a_command_or_a_sentence_at_the_hidden_question_is_not_kept_and_the_question_stays(box: Box, stands: Any, typed: str) -> None:
    """Nothing of it is handed to the keychain, and the same key is asked for again."""
    chain = keychain(box)
    stands([key(OPENAI, None), key(ANTHROPIC, None)])
    with at_keys(box) as term:
        term.wait_for(lambda screen: asked(OPENAI).search("\n".join(screen.logical())) is not None)
        term.quiet()
        drawn = len(term.raw)                       # the chat's own list of commands is above the question
        answer(term, OPENAI, typed)
        assert len(asked(OPENAI).findall(term.text())) == 2, term.text()
        assert not any(line[:1] == ["-i"] for line in chain.command_lines()), "it was handed to the keychain"
        answer(term, OPENAI, MARKER)
        answer(term, ANTHROPIC, None)
        text = term.text()
        assert chain.items() == {OPENAI: {"account": ACCOUNT, "value": MARKER}}, text
        assert text.count(f"{OPENAI} stored in the keychain.") == 1 and f"{OPENAI} skipped." not in text, text
        assert typed.strip().encode("utf-8") not in term.raw[drawn:], "what was typed reached the terminal"
        term.leave()


def test_kc_a_command_is_refused_at_plain_lines_too_and_enter_still_skips(box: Box, stands: Any) -> None:
    chain = keychain(box)
    stands([key(OPENAI, None)])
    ran = box.plain("/keys", "/verdict", "", env=env_for(box))
    assert len(asked(OPENAI).findall(ran.out)) == 2 and f"{OPENAI} skipped." in ran.out, ran.out
    assert chain.items() == {} and not any(line[:1] == ["-i"] for line in chain.command_lines())


@pytest.mark.parametrize("keys", [("enter",), ("esc",), ("ctrl-c",), ("ctrl-d",)], ids=["Enter", "Esc", "Ctrl-C", "Ctrl-D"])
def test_kc_enter_and_the_keys_that_answer_no_skip_a_key_and_say_so(box: Box, stands: Any, keys: tuple[str, ...]) -> None:
    chain = keychain(box)
    stands([key(OPENAI, None)])
    with at_keys(box) as term:
        answer(term, OPENAI, None, keys=keys)
        term.home()
        assert f"{OPENAI} skipped." in term.text(), term.text()
        term.leave()
    assert chain.items() == {}
    assert not any(line[:1] == ["-i"] for line in chain.command_lines()), "something was written for a skipped key"


def test_kc_a_write_the_keychain_refuses_is_said_without_the_value(box: Box, stands: Any) -> None:
    chain = keychain(box)
    chain.refuse()
    stands([key(OPENAI, None)])
    with at_keys(box) as term:
        answer(term, OPENAI, MARKER)
        term.wait_for(f"{OPENAI} was not stored")
        term.home()
        text = term.text()
        assert f"{OPENAI} stored in the keychain." not in text and re.search(rf"{OPENAI} was not stored", text), text
        for value in forms(MARKER):
            assert value.encode("utf-8") not in term.raw
        term.leave()
    assert chain.items() == {}


@pytest.mark.parametrize("where", ["shell", "env_file", "keychain", "file"])
def test_kc_a_key_found_is_never_asked_for(box: Box, stands: Any, where: str) -> None:
    keychain(box)
    stands([key(OPENAI, where)])
    with at_keys(box) as term:
        term.quiet(idle=1.0)
        text = term.text()
        assert WHERE_WORDS[where] in text and "hidden" not in text, text
        term.leave()


def test_kc_with_no_keychain_it_says_where_to_set_a_key_and_asks_nothing(box: Box, stands: Any) -> None:
    assert not (box.bin / "security").exists()
    stands([key(OPENAI, None)])
    with at_keys(box) as term:
        term.quiet(idle=1.0)
        text = term.text()
        assert "hidden" not in text and not asked(OPENAI).search(text), text
        assert re.search(r"(?i)\bset\b[^\n]*\byour shell\b[^\n]*\.env\b", " ".join(text.split())), text
        term.leave()


def test_kc_a_model_may_route_to_keys_but_nothing_it_writes_reaches_the_hidden_question(box: Box, stands: Any) -> None:
    """Free text the model routes to `/keys`: the question is asked of the person, and what the
    model wrote (a key-shaped sentence) is never typed into it nor stored."""
    chain = keychain(box)
    stand = stands([key(OPENAI, None)])
    box.model(route=[{"command": "/keys", "args": []}], word=[{"sentences": [MODEL_MARKER]}])
    with box.terminal(env=env_for(box)) as term:
        term.home()
        term.submit("which keys does a run need")
        answer(term, OPENAI, None)
        term.home()
        assert f"{OPENAI} skipped." in term.text(), term.text()
        term.leave()
    assert stand.key_reads(), "the routed /keys did not read the key report"
    assert chain.items() == {}
    assert not any(line[:1] == ["-i"] for line in chain.command_lines()), "something was written that the person did not type"
    for line in chain.command_lines():
        assert not any(value in " ".join(line) for value in forms(MODEL_MARKER)), line


# --- the planted markers ---------------------------------------------------------------------------


def test_kc_no_key_is_in_any_output_file_log_transcript_recall_command_line_or_request(box: Box, stands: Any) -> None:
    """A key found in the shell, one in the folder's `.env` and one in the keychain, and a key
    typed at the hidden question: after `/keys`, `/help` and leaving, none is in the terminal's
    bytes, in any file under the test's folder but where it was planted, on any command line, or
    in any request the local server was sent."""
    chain = keychain(box)
    chain.plant("PARTNER_API_KEY", FOUND_MARKER, account=ACCOUNT)
    stand = stands([key(OPENAI, None), key(ANTHROPIC, "shell"), key(OWN, "env_file"), key("PARTNER_API_KEY", "keychain")])
    env_file = box.file(".env", f"{OWN}={FOUND_MARKER}\n")
    with at_keys(box, ANTHROPIC_API_KEY=FOUND_MARKER) as term:
        answer(term, OPENAI, MARKER)
        term.home()
        term.submit("/help")
        term.submit("/doctor")
        raw = term.raw
        term.leave()
    assert chain.items()[OPENAI] == {"account": ACCOUNT, "value": MARKER}
    for value in (*forms(MARKER), *forms(FOUND_MARKER)):
        assert value.encode("utf-8") not in raw, "a key reached the terminal"
    assert files_holding(box.root, forms(MARKER), but=(chain.store,)) == []
    assert files_holding(box.root, forms(FOUND_MARKER), but=(chain.store, env_file)) == []
    for line in chain.command_lines():
        assert not any(value in " ".join(line) for value in (*forms(MARKER), *forms(FOUND_MARKER))), line
    for seen in stand.seen:
        said = json.dumps([seen.path, seen.query, seen.body])
        assert not any(value in said for value in (*forms(MARKER), *forms(FOUND_MARKER))), said


def test_kc_the_hidden_question_and_the_write_are_the_keys_steps_own() -> None:
    """`/keys` asks through the first run's hidden question and writes through the files
    module's one write: it builds no keychain command of its own."""
    import ast

    source = Path(importlib.import_module("poisson_labs.chat._keys").__file__ or "").read_text(encoding="utf-8")
    tree = ast.parse(source)
    called = {node.func.attr for node in ast.walk(tree) if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)}
    assert "store_in_keychain" in called
    assert "security" not in {node.value for node in ast.walk(tree) if isinstance(node, ast.Constant) and isinstance(node.value, str)}
    assert not {"run", "Popen", "check_output", "call"} & called, "the chat's keys module starts a process of its own"
