"""Where a run reads its key's value, and that a run on recorded replies reads none.

A run that calls a model reads its key from the first place that holds one, in the order its
plan names them: a file of the keys folder, the shell, the system's `.env`, the macOS keychain.
A comparison that replays a recording calls no model, and asks none of those places.

The keychain is the loader's stand-in `security` command: it writes down how it is asked and
answers the word in its file. Every word here is made up.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

import f11_system as system

ONE = ["order-status"]
PLACES = ("file", "shell", "env_file", "keychain")
WORDS = {place: f"f11-made-up-word-in-the-{place.replace('_', '-')}" for place in PLACES}

pytestmark = pytest.mark.server


def lay(world: Any, tmp: Path, *places: str) -> None:
    """The model's key in these places and in no other, each holding a word of its own."""
    keys = tmp / "keys"
    keys.mkdir(exist_ok=True)
    (keys / system.KEY_ENV).unlink(missing_ok=True)
    if "file" in places:
        (keys / system.KEY_ENV).write_text(WORDS["file"] + "\n", encoding="utf-8")
    world._setenv("POISSON_LAB_KEYS_DIR", str(keys))
    world._setenv(system.KEY_ENV, WORDS["shell"] if "shell" in places else None)
    dot_env = world.folder / ".env"
    dot_env.unlink(missing_ok=True)
    if "env_file" in places:
        dot_env.write_text(f"{system.KEY_ENV}={WORDS['env_file']}\n", encoding="utf-8")
    item = world.tools.data / "keychain"
    item.unlink(missing_ok=True)
    if "keychain" in places:
        item.write_text(WORDS["keychain"] + "\n", encoding="utf-8")
    keychain_log(world).unlink(missing_ok=True)


def keychain_log(world: Any) -> Path:
    return world.tools.folder / "keychain.log"


def value_asks(world: Any) -> list[str]:
    log = keychain_log(world)
    lines = log.read_text(encoding="utf-8").splitlines() if log.is_file() else []
    return [line for line in lines if "-w" in line.split()]


def recording(world: Any) -> str:
    """A recorded comparison to replay: the name of its job."""
    world.baseline(scenarios=ONE)
    _, recorded = world.compare(scenarios=ONE, record=True)
    assert recorded["status"] == "done", world.log(recorded["name"])
    return recorded["name"]


def replay_plan(world: Any, recorded: str) -> dict:
    plan = world.planned(kind="compare", arm={"kind": "replay"}, recording=recorded, scenarios=ONE)
    assert plan["ready"] is True, plan["not_ready"]
    return plan


def ended(world: Any, plan: dict) -> dict:
    return world.wait(world.start(plan["name"]).must_be(202).json["name"])


# ---------------------------------------------------------------- a replay

@pytest.mark.parametrize("place", ["file", "env_file", "keychain"])
def test_a_replayed_comparison_is_handed_no_key_from_any_place(world: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, place: str) -> None:
    import poisson_labs.tape as tape

    recorded = recording(world)
    lay(world, tmp_path, place)
    seen: list[tuple[str, list[str]]] = []
    real = tape.gateway

    def watched(**named: Any) -> Any:
        seen.append((named["mode"], sorted(name for name, value in named["environ"].items() if value in WORDS.values())))
        return real(**named)

    monkeypatch.setattr(tape, "gateway", watched)
    job = ended(world, replay_plan(world, recorded))
    assert job["status"] == "done", world.log(job["name"])
    assert seen == [("replay", [])], "the replay's gateway was handed a key"
    assert value_asks(world) == []


@pytest.mark.parametrize("reach", ["the system's .env", "a key-shaped variable of the shell"])
def test_a_failed_replays_last_line_is_cleaned_of_a_key_in_reach_and_the_keychain_is_not_asked(world: Any, tmp_path: Path, reach: str) -> None:
    """Prove ends the replay with a line that holds a key within reach: the line is not kept.
    A line that holds none is kept. The keychain holds the model's key, and is asked for neither
    line, whether or not another place holds that key too."""
    recorded = recording(world)
    if reach == "the system's .env":
        lay(world, tmp_path, "env_file", "keychain")
        word = WORDS["env_file"]
    else:
        lay(world, tmp_path, "keychain")
        word = "f11-made-up-word-of-another-vendor"
        world._setenv("MADE_UP_VENDOR_API_KEY", word)
    for said, kept in ((f"error: the target refused {word}", False), ("error: the target could not be imported", True)):
        plan = replay_plan(world, recorded)
        world.how(exit={"sweep": 3}, stderr=said)
        job = ended(world, plan)
        assert job["status"] == "failed", (job["status"], world.log(job["name"]))
        log = world.log(job["name"])
        assert word not in json.dumps([log, world.job(job["name"])])
        assert any(said in line for line in log) is kept, log
        world.how()
    assert value_asks(world) == []


@pytest.mark.parametrize("verb", ["diff", "check"])
def test_a_replay_whose_comparison_prove_refuses_asks_the_keychain_for_nothing(world: Any, tmp_path: Path, verb: str) -> None:
    """The replay ran, and Prove's reading of the two runs failed: its error line is kept, and
    the keychain is not asked for a key to look for in it."""
    recorded = recording(world)
    lay(world, tmp_path, "keychain")
    plan = replay_plan(world, recorded)
    said = f"error: {verb} could not read the two runs"
    world.how(exit={verb: 1}, stderr=said)
    job = ended(world, plan)
    assert job["status"] == "failed", (job["status"], world.log(job["name"]))
    assert any(said in line for line in world.log(job["name"])), world.log(job["name"])
    assert value_asks(world) == []


# ---------------------------------------------------------------- a run that calls a model

@pytest.mark.parametrize("first", PLACES)
def test_a_live_run_reads_its_key_from_the_first_place_that_holds_one(world: Any, tmp_path: Path, first: str) -> None:
    """With the key in one place and in every place after it, the provider is sent the first
    one's word, as the plan said it would be, and the keychain is asked only when no other
    place holds the key."""
    lay(world, tmp_path, *PLACES[PLACES.index(first):])
    plan = world.planned(kind="smoke", scenarios=ONE)
    assert plan["ready"] is True, plan["not_ready"]
    assert [key["where"] for key in plan["keys"] if key["name"] == system.KEY_ENV] == [first]
    since = world.provider.count()
    job = ended(world, plan)
    assert job["status"] == "done", world.log(job["name"])
    sent = {got.headers.get("authorization") for got in world.provider.got[since:]}
    assert sent == {f"Bearer {WORDS[first]}"}, f"{len(sent)} different keys were sent, not the one from {first}"
    assert bool(value_asks(world)) is (first == "keychain"), value_asks(world)


@pytest.mark.parametrize("verb", ["diff", "check"])
def test_a_live_comparisons_failed_reading_keeps_no_line_with_the_env_files_key(world: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                                                          verb: str) -> None:
    """The model's key is in the system's `.env` alone, and Prove's reading of the two runs ends
    with a line: one that holds the key is not kept, one that holds none is, and the keychain is
    not asked, as the key was found before it. It is looked for under every name the plan lists."""
    from poisson_labs.server import _jobs as jobs

    looked: list[tuple[Any, list[str]]] = []
    look = jobs.key_values

    def looking(setup: Any, folder: Any = None, more: Any = (), **named: Any) -> list[str]:
        looked.append((folder, list(more or ())))
        return look(setup, folder, more, **named)

    monkeypatch.setattr(jobs, "key_values", looking)
    world.baseline(scenarios=ONE)
    lay(world, tmp_path, "env_file")
    word = WORDS["env_file"]
    for said, kept in ((f"error: {verb} was refused {word}", False), (f"error: {verb} could not read the two runs", True)):
        world.how()
        plan = world.planned(kind="compare", scenarios=ONE)
        assert plan["ready"] is True, plan["not_ready"]
        world.how(exit={verb: 1}, stderr=said)
        job = ended(world, plan)
        assert job["status"] == "failed", (job["status"], world.log(job["name"]))
        log = world.log(job["name"])
        assert word not in json.dumps([log, world.job(job["name"])])
        assert any(said in line for line in log) is kept, log
        assert looked and all(names == [key["name"] for key in plan["keys"]] != [] for _, names in looked), looked
    assert value_asks(world) == []
