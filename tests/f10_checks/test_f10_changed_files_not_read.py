"""A pull request whose changed files git cannot list is not taken for one that changes nothing.

Whether a pull request changes the setup is read from that list. Without it the two sides of a
comparison are not known to have the same setup, so none is planned.
"""

from __future__ import annotations

from typing import Any

import pytest

import f10_support as s
from test_f10_run import final, nothing_planned

pytestmark = [pytest.mark.run, pytest.mark.git]


def failing(scene: s.Scene) -> None:
    """The runner's git answers every question but the one for the changed names."""
    wrapper = scene.runner.bin / "git"
    lines = wrapper.read_text(encoding="utf-8").split("\n")
    lines.insert(2, 'if "--name-only" in sys.argv: sys.exit(128)')
    wrapper.write_text("\n".join(lines), encoding="utf-8")


@pytest.mark.parametrize("files", [{"poisson.toml": None}, {"agent/tools.py": "# changed\n"}], ids=["the setup", "the agent"])
def test_a_check_ends_as_an_error_where_git_cannot_list_what_changed(scene: s.Scene, files: dict[str, Any]) -> None:
    r = scene.runner
    if "poisson.toml" in files:
        files = {"poisson.toml": (r.ws / "poisson.toml").read_text(encoding="utf-8") + "\n# edited\n"}
    r.branch("edit", files)
    r.pull_request("edit")
    scene.backend.ending["commit_sha"] = r.head
    scene.lay(s.REACHED_3)
    failing(scene)
    done = scene.run()
    status = final(done)
    assert status["state"] == "error" and done.code == 1, done.out[-800:]
    assert status["description"] == "did not finish: git could not list the files this pull request changes, so nothing was simulated."
    assert "git could not list the files this pull request changes, so nothing was simulated." in done.summary
    nothing_planned(scene)
