"""An experiment calls a model on both its sides (a replay is no side of one), so each side reads its
key from the first place that holds one: with the key in no file, not in the shell and not in
`.env`, that is the keychain.

A line Prove ends with is kept in the job's log only when it holds no key of any of those places.

The keychain is the loader's stand-in `security` command, which writes down how it is asked and
answers the word in its file.
"""

from __future__ import annotations

from typing import Any

import pytest

WORD = "made-up-word-in-the-keychain"


def test_both_sides_are_given_the_key_the_keychain_holds(lab: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from poisson_labs.server import _jobs as jobs

    seen: list[bool] = []
    real = jobs.Worker._environment

    def watched(self: Any, *given: Any, **named: Any) -> dict[str, str]:
        env = real(self, *given, **named)
        seen.append(env.get(name) == WORD)
        return env

    monkeypatch.setattr(jobs.Worker, "_environment", watched)
    name = lab.fx.environ_names["key"]
    lab.backend._setenv(name, None)
    (lab.folder / ".env").unlink(missing_ok=True)
    (lab.tools.data / "keychain").write_text(WORD + "\n", encoding="utf-8")
    plan, job = lab.run()
    assert [key["where"] for key in plan["keys"] if key["name"] == name] == ["keychain"], plan["keys"]
    assert job["status"] == "done", job
    assert seen == [True, True], "a side was not given the keychain's key"
    asks = (lab.tools.folder / "keychain.log").read_text(encoding="utf-8").splitlines()
    assert len([line for line in asks if "-w" in line.split()]) == 2, "each side reads the keychain once"


def test_no_failed_line_with_the_env_files_key_is_kept(lab: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """The key is in the system's `.env` alone. Prove's comparison of the two sides ends with a
    line that holds it, and the fixed line stands in its place. It is looked for under every name
    the plan lists."""
    from poisson_labs.server import _jobs as jobs
    from poisson_labs.server import _tools as tools

    looked: list[tuple[Any, list[str]]] = []
    look = jobs.key_values

    def looking(setup: Any, folder: Any = None, more: Any = (), **named: Any) -> list[str]:
        looked.append((folder, list(more or ())))
        return look(setup, folder, more, **named)

    monkeypatch.setattr(jobs, "key_values", looking)
    name = lab.fx.environ_names["key"]
    lab.backend._setenv(name, None)
    (lab.folder / ".env").write_text(f"{name}={WORD}\n", encoding="utf-8")
    real = tools.run

    def run(command: str, args: list[str], *more: Any, **named: Any) -> Any:
        ran = real(command, args, *more, **named)
        return tools.Ran(ran.argv, 1, "", f"error: refused {WORD}\n") if args[:1] == ["diff"] else ran

    monkeypatch.setattr(tools, "run", run)
    plan, job = lab.run()
    assert [key["where"] for key in plan["keys"] if key["name"] == name] == ["env_file"], plan["keys"]
    log = [item["line"] for item in lab.api.items(f"/jobs/{job['name']}/log")]
    assert job["status"] == "failed" and "Prove's diff stopped with an error." in log, log
    assert WORD not in "\n".join(log)
    assert looked and all(names == [key["name"] for key in plan["keys"]] != [] for _, names in looked), looked
