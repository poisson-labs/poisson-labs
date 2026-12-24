"""A run on recorded replies asks no place for the value of a key, on a machine that holds one.

KD.63 holds that a key in the environment goes nowhere. Here no key is in the environment, so a
run that looked for one would go on to the places after it: a file of the keys folder, the
folder's `.env`, the macOS keychain. The keychain is a stand-in `security`, first on `PATH`, that
writes down how it is asked and answers a made-up word.
"""

from __future__ import annotations

import json
import re
import shutil
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

import conftest
import kd_demo as kd
import kd_support as s
from test_kd_demo_yes import holding

stages = kd.make_fixture()

KEY = "OPENAI_API_KEY"
IN_KEYCHAIN, IN_FILE, IN_ENV_FILE = "kd-made-up-word-in-the-keychain", "kd-made-up-word-in-a-key-file", "kd-made-up-word-in-dot-env"
WORDS = (IN_KEYCHAIN, IN_FILE, IN_ENV_FILE)

ANSWERS = '''#!{python}
import json, sys, time
with open({log!r}, "a", encoding="utf-8") as f:
    f.write(json.dumps({{"at": time.time(), "argv": sys.argv[1:]}}) + "\\n")
if "-w" in sys.argv:
    print({word!r})
'''


def keychain_that_answers(file: Path, log: Path) -> None:
    file.write_text(ANSWERS.format(python=sys.executable, log=str(log), word=IN_KEYCHAIN), encoding="utf-8")
    file.chmod(0o755)


def value_asks(log: Path) -> list[list[str]]:
    """How the keychain was asked for a value: `-w` prints one, and `-g` does too."""
    lines = log.read_text(encoding="utf-8").splitlines() if log.is_file() else []
    return [argv for argv in (json.loads(line)["argv"] for line in lines) if "-w" in argv or "-g" in argv]


# ---------------------------------------------------------------- the whole command

@pytest.mark.parametrize("how", ["at a terminal", "with no terminal"])
def test_with_no_key_set_the_whole_command_never_asks_the_keychain_for_a_value(stages: Any, story_demo: Any, how: str) -> None:
    """No key in the environment, no `.env`, no keys folder: the command runs to exit 0, both its
    runs are made, and the keychain, which holds an item of the key's name, is not asked for it."""
    stage = stages(story_demo)
    keychain_that_answers(stage.looker.bin / "security", stage.security_log)
    env = stage.env()
    assert [name for name in env if re.search(r"KEY|TOKEN|SECRET", name)] == [], "the test's own environment holds a key's name"
    assert list(stage.home.rglob(".env")) == []
    assert shutil.which("security", path=env["PATH"]) == str(stage.looker.bin / "security")
    if how == "at a terminal":
        code, shown = stage.run("--no-open", env=env)
        text = shown.text
    else:
        done = stage.piped(env=env)
        code, text = done.code, done.text
    assert code == 0, text[-2500:]
    assert len(stage.jobs()) == 2
    assert value_asks(stage.security_log) == []
    assert IN_KEYCHAIN not in text and holding(stage.home, [IN_KEYCHAIN]) == []


# ---------------------------------------------------------------- each job that runs on the demo's recorded replies

@pytest.fixture
def world(tmp_path: Path, gated_demo: Any) -> Iterator[Any]:
    """The demo laid on the local server, with a word in every place a key is read from but the
    environment, and the installed Prove."""
    if not conftest.built():
        yield None
        return
    import kd_world

    assert shutil.which("poisson-prove"), "Prove is not installed: a pin needs its one-conversation call"
    keys = tmp_path / "keys"
    keys.mkdir()
    (keys / KEY).write_text(IN_FILE + "\n", encoding="utf-8")
    made = kd_world.World(tmp_path / "places", demo=gated_demo, real_prove=True, environ={"POISSON_LAB_KEYS_DIR": str(keys)})
    made.keychain_log = tmp_path / "keychain.jsonl"
    keychain_that_answers(made.tools.bin / "security", made.keychain_log)
    made.lay()
    (made.folder / ".env").write_text(f"{KEY}={IN_ENV_FILE}\n", encoding="utf-8")
    yield made
    made.close()


def gateways(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """Every gateway a job starts from here on: its mode, and what its environment holds."""
    import poisson_labs.tape as tape

    seen: list[dict[str, Any]] = []
    real = tape.gateway

    def watched(**named: Any) -> Any:
        seen.append({"mode": named["mode"], "environ": dict(named["environ"])})
        return real(**named)

    monkeypatch.setattr(tape, "gateway", watched)
    return seen


def test_the_demos_conversation_and_its_pin_are_handed_no_key_from_any_place(world: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """The demo's one conversation and a pin of it: each is a replay, each ends `done`, neither
    asks the keychain, and no gateway is handed a word from any place. (The demo's baseline and
    its comparison are the whole command's two runs, above.)"""
    seen = gateways(monkeypatch)
    _, smoke = world.done("smoke")
    run = world.job_file(smoke["name"])["runs"][0]["name"]
    row = next(r for r in world.rows(smoke["name"]) if r["outcome"] == "resolved")
    pin_of = {"run": run, "scenario": row["config"]["scenario"], "seed": int(row["seed"])}
    before = len(seen)
    world.done("pin", pin_of=pin_of)
    assert before == 1 and len(seen) > before, "a job was not seen to start its gateway"
    assert {one["mode"] for one in seen} == {"replay"}
    held = [(n, name) for n, one in enumerate(seen) for name, value in one["environ"].items() if value in WORDS]
    assert held == [], f"a replay's gateway was handed a key: {held}"
    assert value_asks(world.keychain_log) == []
    assert s.read_json(world.job_folder(smoke["name"]) / "replay.json")["misses"] == []
