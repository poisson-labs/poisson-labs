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
    assert shutil.which("poisson-prove"), "Prove is not installed: a pin needs its one-conversation call"
    yield from laid(tmp_path, gated_demo, real_prove=True)


@pytest.fixture
def standin(tmp_path: Path, fixture_demo: Any) -> Iterator[Any]:
    """The same, with this folder's stand-in Prove, which runs a baseline of the small fixture."""
    yield from laid(tmp_path, fixture_demo, real_prove=False)


def laid(tmp_path: Path, demo: Any, *, real_prove: bool) -> Iterator[Any]:
    if not conftest.built():
        yield None
        return
    import kd_world

    keys = tmp_path / "keys"
    keys.mkdir()
    (keys / KEY).write_text(IN_FILE + "\n", encoding="utf-8")
    made = kd_world.World(tmp_path / "places", demo=demo, real_prove=real_prove, environ={"POISSON_LAB_KEYS_DIR": str(keys)})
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


# ---------------------------------------------------------------- a plan on recorded replies whose recording is gone

NO_RECORDING = "of this plan's conversations have no recording to replay."


def the_record_goes(world: Any, how: str) -> None:
    """The folder stops being a system of the installed demo: its record is deleted, or names a
    version that is not the one installed."""
    record = world.folder / ".poisson" / "lab" / "demo.json"
    if how == "deleted":
        record.unlink()
    else:
        record.write_text(json.dumps({**json.loads(record.read_text(encoding="utf-8")), "version": "99.0.0"}), encoding="utf-8")


def pin_plan(world: Any) -> dict:
    _, smoke = world.done("smoke")
    row = next(r for r in world.rows(smoke["name"]) if r["outcome"] == "resolved")
    run = world.job_file(smoke["name"])["runs"][0]["name"]
    return world.planned("pin", pin_of={"run": run, "scenario": row["config"]["scenario"], "seed": int(row["seed"])})


@pytest.mark.parametrize("how", ["deleted", "another version"])
@pytest.mark.parametrize("kind", ["smoke", "baseline", "compare", "pin"])
def test_a_plan_that_says_it_replays_never_runs_live(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch, kind: str, how: str) -> None:
    """The plan says it replays recorded replies, that no key is used and that no model is called.
    Before its job starts the folder's demo record goes. The job fails, says why, starts no
    gateway, and reads a key from no place."""
    world = request.getfixturevalue("world" if kind == "pin" else "standin")
    if kind == "compare":
        world.done("baseline")
    plan = pin_plan(world) if kind == "pin" else world.planned(kind)
    assert plan["ready"] is True and plan["keys"] == [] and any("no key is used" in line for line in plan["says"]), plan
    the_record_goes(world, how)
    seen = gateways(monkeypatch)
    read = keys_read(monkeypatch)
    job = world.wait(world.start(plan["name"]).must_be(202).json["name"])
    assert [one["mode"] for one in seen] == [], "a gateway was started"
    assert read == [] and value_asks(world.keychain_log) == [], f"a key was read: {read}"
    assert job["status"] == "failed", (job, world.log(job["name"]))
    assert world.job_file(job["name"])["failed"]["reason"] == "no_recording", world.job_file(job["name"])["failed"]
    assert NO_RECORDING in world.log(job["name"])[-1], world.log(job["name"])


def test_a_pin_plan_that_waited_is_not_ready_once_its_recording_is_gone(world: Any) -> None:
    """One that was ready leaves it to its job, above. One that waited is asked for its recording."""
    plan = pin_plan(world)
    world.backend._running.lab.plans[plan["name"]]["plan"].update(
        ready=False, not_ready={"reason": "key_missing", "sentence": "A key was not found.", "next": None, "names": None})
    assert world.api.get(f"/plans/{plan['name']}").must_be(200).json["ready"] is True, "it waits for nothing now"
    the_record_goes(world, "deleted")
    now = world.api.get(f"/plans/{plan['name']}").must_be(200).json
    assert now["ready"] is False and now["not_ready"]["reason"] == "no_recording", now["not_ready"]
    world.start(plan["name"]).must_be_error(409, "refused", "not_ready")


def keys_read(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Every read of a key's value from the keys folder, a `.env` or the keychain, from here on."""
    from poisson_labs.server import _files as files
    from poisson_labs.server import _setup as setups

    read: list[str] = []
    for module, name, at in ((files, "read_key", 0), (files, "read_keychain", 0), (setups, "env_file_value", 1)):
        real = getattr(module, name)

        def watched(*given: Any, _real: Any = real, _name: str = name, _at: int = at) -> Any:
            read.append(f"{_name} {given[_at]}")
            return _real(*given)

        monkeypatch.setattr(module, name, watched)
    return read
