"""The plan and the job find a key in the same places.

A plan that found its model's key in the macOS keychain is ready, and says `keychain`. Its job
reads the key from the keychain too, so the run a person approved is the run that starts: the
key reaches the provider on the gateway's request, and neither the server's environment nor
Prove's holds it.

The keychain is the tests' stand-in `security` command, which answers a planted word.
"""

from __future__ import annotations

import json
import os
from typing import Any

import f11_system as system
import pp_support as pp

PLANTED = "mp-planted-keychain-word-41c7"


def in_keychain_only(worlds: Any) -> Any:
    """A world whose model key is in no file, not in the shell and not in `.env`: only the
    stand-in keychain answers it."""
    world = no_key_in_the_shell(worlds)
    (world.tools.data / "keychain").write_text(PLANTED + "\n", encoding="utf-8")
    return world


def no_key_in_the_shell(worlds: Any) -> Any:
    world = worlds(system_options={"scenarios": pp.scenarios(pp.A)})
    world._setenv(system.KEY_ENV, None)
    assert in_the_shell() is False
    from poisson_labs.server import _setup as setups

    if setups.in_env_file(world.folder, system.KEY_ENV):
        (world.folder / ".env").unlink()
    assert setups.in_env_file(world.folder, system.KEY_ENV) is False
    return world


def in_the_shell() -> bool:
    """Whether the key's variable is set here. Only the answer is given: no assert reads the
    environment itself, so a failure never prints it."""
    return bool(os.environ.get(system.KEY_ENV))


def test_a_key_found_in_the_keychain_is_the_key_the_job_sends(worlds: Any) -> None:
    world = in_keychain_only(worlds)
    plan = world.planned(kind="smoke")
    found = {key["name"]: key for key in plan["keys"]}
    assert found[system.KEY_ENV]["where"] == "keychain", found
    assert plan["ready"] is True, plan["not_ready"]
    job = pp.ended(world, plan)
    assert job["status"] == "done", (job, world.log(job["name"]))
    with world.provider._lock:
        sent = [got.headers.get("authorization") for got in world.provider.got if "/openai" in got.path]
    assert sent and set(sent) == {f"Bearer {PLANTED}"}, f"{len(sent)} requests, not each under the keychain's key"
    assert in_the_shell() is False, "the key was put in the server's own environment"
    for path in world.job_folder(job["name"]).rglob("*"):
        if path.is_file() and path.suffix in (".json", ".jsonl", ".log", ".toml", ".py", ".txt"):
            assert PLANTED not in path.read_text(encoding="utf-8", errors="replace"), f"the key is in the job's {path.name}"
    assert PLANTED not in json.dumps(world.job(job["name"]))


def test_with_no_key_anywhere_the_plan_is_not_ready(worlds: Any) -> None:
    world = no_key_in_the_shell(worlds)
    (world.tools.data / "keychain").unlink(missing_ok=True)
    plan = world.planned(kind="smoke")
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "key_missing", plan["not_ready"]
