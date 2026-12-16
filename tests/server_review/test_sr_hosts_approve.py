"""Where a person agrees to the addresses a setup file's `[[hosts]]` rows send keys to: the one
question of `poisson approve`, at a terminal. And what the other ways of looking at the plan
say: a pipe, and a coding agent's `plan` tool, neither of which can agree."""

from __future__ import annotations

import json
import subprocess
import sys
import types
from pathlib import Path
from typing import Any

import f11_system as system
import lab_hosts
import pp_support as pp

SEND_THEM = "Send them? [y/N]"
RUN_IT = "Run it? [y/N]"
HEAD = "poisson.toml would send a key to an address nobody has agreed to:"


def _env(world: Any, tmp_path: Path) -> dict[str, str]:
    # Where a command finds the server that is running: the loader serves it without this file.
    (world.home / "service.address").write_text(world.api.address + "\n", encoding="utf-8")
    return {**world.backend.environment(), "TERM": "dumb", "NO_COLOR": "1", "PYTHONUTF8": "1", "BROWSER": "true",
            "XDG_STATE_HOME": str(tmp_path / "terminal-state")}


def _terminal(world: Any, tmp_path: Path, *args: str) -> Any:
    import f6p_world

    return f6p_world.Terminal(args, world.folder, _env(world, tmp_path))


def _kept(world: Any) -> list[dict]:
    import importlib

    return importlib.import_module("poisson_labs.server._setup").read_hosts_agreed(world.home, world.folder)


def _held_back(world: Any) -> dict:
    lab_hosts.forget(world.home, world.folder)
    plan = world.planned(kind="smoke")
    assert plan["not_ready"]["reason"] == "hosts_unagreed", plan["not_ready"]
    return plan


def _no_key_value(world: Any, text: str) -> None:
    assert all(value not in text for value in world.keys.values()), "a key's value was printed"


def test_approve_shows_each_address_and_asks_once_and_anything_but_y_agrees_to_nothing(worlds: Any, tmp_path: Path) -> None:
    world = worlds(system_options={"scenarios": pp.scenarios(pp.A)})
    plan = _held_back(world)
    term = _terminal(world, tmp_path, "approve", plan["name"])
    assert term.until(SEND_THEM), term.text
    shown = term.text
    assert HEAD in shown and shown.count(SEND_THEM) == 1 and RUN_IT not in shown
    for row in plan["not_ready"]["hosts"]:
        assert row["env"] in shown and row["url"] in shown, (row, shown)
    assert "not OpenAI's own address" in shown and "the tool host orders" in shown
    term.type("n")
    done = term.end(30)
    assert done.code == 1 and "nothing was agreed and nothing was started." in done.out, done.out
    assert RUN_IT not in done.out
    _no_key_value(world, done.out)
    assert _kept(world) == []
    assert world.api.get(f"/plans/{plan['name']}").must_be(200).json["job"] is None
    assert world.provider.count() == 0 and world.tools_host.count() == 0


def test_approve_on_y_keeps_the_agreement_and_then_asks_to_run_the_plan_made_again(worlds: Any, tmp_path: Path) -> None:
    world = worlds(system_options={"scenarios": pp.scenarios(pp.A)})
    plan = _held_back(world)
    accepted_before = world.api.get(f"/systems/{world.sys}/setup").must_be(200).json
    term = _terminal(world, tmp_path, "approve", plan["name"])
    assert term.until(SEND_THEM), term.text
    at = term.type("y")
    assert term.until(RUN_IT, after=at), term.text[at:]
    after = term.text[at:]
    assert "agreed" in after and f"keys      {system.KEY_ENV} goes to " in after, after
    assert [(row["name"], row["env"]) for row in _kept(world)] == [(row["name"], row["env"]) for row in plan["not_ready"]["hosts"]]
    assert world.provider.count() == 0, "a request left before the run was approved"
    term.type("n")
    done = term.end(30)
    _no_key_value(world, done.out)
    # The file was accepted as it stood: its text is the same, and it is still accepted.
    accepted = world.api.get(f"/systems/{world.sys}/setup").must_be(200).json
    assert accepted["text"] == accepted_before["text"] and accepted["accepted_at"] is not None
    newer = world.api.get(f"/plans/{plan['name']}").must_be(200).json["replaced_by"]
    assert world.api.get(f"/plans/{newer}").must_be(200).json["ready"] is True


def test_approve_away_from_a_terminal_agrees_to_nothing(worlds: Any, tmp_path: Path) -> None:
    """With its input on a pipe nothing typed can agree: a `y` on the pipe is not read, the
    command says where to run it, and nothing is kept or started."""
    world = worlds(system_options={"scenarios": pp.scenarios(pp.A)})
    plan = _held_back(world)
    done = subprocess.run([sys.executable, "-m", "poisson_labs", "approve", plan["name"]], cwd=str(world.folder), env=_env(world, tmp_path),
                          input=b"y\ny\ny\n", capture_output=True, timeout=120)
    out = done.stdout.decode("utf-8", "replace") + done.stderr.decode("utf-8", "replace")
    assert done.returncode == 1, out
    assert HEAD in out and "is agreed to at a terminal" in out and SEND_THEM not in out and RUN_IT not in out, out
    _no_key_value(world, out)
    assert _kept(world) == [] and world.api.get(f"/plans/{plan['name']}").must_be(200).json["job"] is None


def test_a_coding_agents_plan_tool_says_what_is_asked_and_cannot_agree(worlds: Any, tmp_path: Path) -> None:
    """The `plan` tool of `poisson mcp`, on a file with a row nobody agreed to: its answer is
    not ready, names each variable and address and the command a person runs, and holds no
    key's value. Nothing the agent's client can call keeps an agreement."""
    import f6p_support

    world = worlds(system_options={"scenarios": pp.scenarios(pp.A)})
    lab_hosts.forget(world.home, world.folder)
    harness = tmp_path / "mcp-harness"
    harness.mkdir()
    box = types.SimpleNamespace(project=world.folder, harness=harness)
    (made,) = f6p_support.ask(box, _env(world, tmp_path), ("plan", {"kind": "smoke"}), client_name="Sr Agent")
    held = made.doc["not_ready"]
    assert made.doc["result"] != "planned" and held["reason"] == "hosts_unagreed", made.doc
    said = json.dumps(made.doc)
    for name in (system.KEY_ENV, system.ANTHROPIC_ENV, system.ORDERS_ENV):
        assert name in said, (name, said)
    assert "not OpenAI's own address" in said and "poisson approve" in said
    _no_key_value(world, said)
    assert _kept(world) == []
    assert world.provider.count() == 0 and world.tools_host.count() == 0
