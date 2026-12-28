"""What a pull request is told of a full run that has no agent version: the chat's own line, in the
summary of the full run and in that of every check against it, and never in the status line."""

from __future__ import annotations

from typing import Any

import f10_support as s
import pytest

LINE = ("This run used 1 file poisson.toml does not name: prompts/&lt;b&gt;.md. Until it is added to the agent's paths there, the lab cannot "
        "tell this agent from one where it differs, so the run has no agent version.")


def unnamed(scene: s.Scene, **fields: Any) -> None:
    """The baseline's own answer, had its run ended this way."""
    whole = scene.backend._O31

    def answered(*asked: Any) -> Any:
        held = whole(*asked)
        held["run"].update(fields)
        return held

    scene.backend._O31 = answered


@pytest.mark.parametrize("kind", ["baseline", "check"])
def test_the_summary_says_it(scene: s.Scene, kind: str) -> None:
    unnamed(scene, agent_version=None, not_versioned="files_not_named", not_versioned_files={"count": 1, "first": ["prompts/<b>.md"]})
    if kind == "baseline":
        scene.runner.dispatch("baseline")
    done = scene.run()
    assert done.summary.count(LINE) == 1
    assert not [one for one in done.statuses if "agent version" in one["description"]]


@pytest.mark.parametrize("reason", ["files_not_read", "not_recorded", None])
def test_nothing_is_said_where_there_is_nothing_to_do(scene: s.Scene, reason: str | None) -> None:
    unnamed(scene, agent_version=None, not_versioned=reason, not_versioned_files=None)
    assert "agent version" not in scene.run().summary
