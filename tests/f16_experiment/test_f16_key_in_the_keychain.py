"""An experiment calls a model on both its sides (a replay is no side of one), so each side reads its
key from the first place that holds one: with the key in no file, not in the shell and not in
`.env`, that is the keychain.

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
