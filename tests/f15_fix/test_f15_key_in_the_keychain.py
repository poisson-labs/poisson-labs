"""A fix check calls a model on both its sides (neither side is a replay), so each side reads its
key from the first place that holds one: with the key in no file, not in the shell and not in
`.env`, that is the keychain.

A line a tool ends with is kept in the job's log only when it holds no key of any of those places.

The keychain is the loader's stand-in `security` command, which writes down how it is asked and
answers the word in its file.
"""

from __future__ import annotations

from typing import Any

import pytest

pytestmark = pytest.mark.server

WORD = "made-up-word-in-the-keychain"


def test_both_sides_are_given_the_key_the_keychain_holds(world: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from poisson_labs.server import _jobs as jobs

    seen: list[bool] = []
    real = jobs.Worker._environment

    def watched(self: Any, *given: Any, **named: Any) -> dict[str, str]:
        env = real(self, *given, **named)
        seen.append(env.get(name) == WORD)
        return env

    monkeypatch.setattr(jobs.Worker, "_environment", watched)
    name = world.fx.environ_names["key"]
    world.backend._setenv(name, None)
    (world.folder / ".env").unlink(missing_ok=True)
    (world.tools.data / "keychain").write_text(WORD + "\n", encoding="utf-8")
    plan, job = world.run()
    assert [key["where"] for key in plan["keys"] if key["name"] == name] == ["keychain"], plan["keys"]
    assert job["status"] == "done", job
    assert seen == [True, True], "a side was not given the keychain's key"
    asks = (world.tools.folder / "keychain.log").read_text(encoding="utf-8").splitlines()
    assert len([line for line in asks if "-w" in line.split()]) == 2, "each side reads the keychain once"


@pytest.mark.parametrize("tool", ["Prove's comparison", "Trace's fix check"])
def test_no_failed_line_with_the_env_files_key_is_kept(world: Any, monkeypatch: pytest.MonkeyPatch, tool: str) -> None:
    """The key is in the system's `.env` alone. The line the tool ends with holds it, and the
    fixed line stands in its place. It is looked for under every name the plan lists."""
    from poisson_labs.server import _jobs as jobs
    from poisson_labs.server import _tools as tools

    looked: list[tuple[Any, list[str]]] = []
    look = jobs.key_values

    def looking(setup: Any, folder: Any = None, more: Any = (), **named: Any) -> list[str]:
        looked.append((folder, list(more or ())))
        return look(setup, folder, more, **named)

    monkeypatch.setattr(jobs, "key_values", looking)
    name = world.fx.environ_names["key"]
    world.backend._setenv(name, None)
    (world.folder / ".env").write_text(f"{name}={WORD}\n", encoding="utf-8")
    said = f"error: refused {WORD}"
    if tool == "Prove's comparison":
        real = tools.run

        def run(command: str, args: list[str], *more: Any, **named: Any) -> Any:
            ran = real(command, args, *more, **named)
            return tools.Ran(ran.argv, 1, "", said + "\n") if args[:1] == ["diff"] else ran

        monkeypatch.setattr(tools, "run", run)
        fixed = "Prove's diff stopped with an error."
    else:
        world.trace(document=None, exit=1, stderr=said + "\n")
        fixed = "Trace's fix-check stopped with an error."
    plan, job = world.run()
    assert [key["where"] for key in plan["keys"] if key["name"] == name] == ["env_file"], plan["keys"]
    log = world.log(job["name"])
    assert job["status"] == "failed" and fixed in log, log
    assert WORD not in "\n".join(log)
    assert looked and all(names == [key["name"] for key in plan["keys"]] != [] for _, names in looked), looked
