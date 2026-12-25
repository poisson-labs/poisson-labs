"""A fix check's comparison keeps the edit its new side ran, as a comparison does."""

from __future__ import annotations

from typing import Any

import pytest
from f15_support import git

pytestmark = [pytest.mark.server, pytest.mark.git]


def test_a_fix_checks_edit_is_its_own_after_the_folder_moves_on(world: Any) -> None:
    _, job = world.run()
    assert job["status"] == "done", world.log(job["name"])
    [name] = [one["name"] for one in world.api.items(f"/systems/{world.s}/comparisons") if one["name"] == job["name"]]
    first = world.api.get(f"/comparisons/{name}/diff").must_be(200).json["files"]
    base = world.api.get(f"/comparisons/{name}").must_be(200).json["runs"]["before"]["commit"]["sha"]
    texts = {one["path"]: one["text"] for one in first}
    assert texts and all(text.strip() == git(world.folder, "diff", base, "--", path) for path, text in texts.items()), first
    path = world.folder / first[0]["path"]
    path.write_text(path.read_text(encoding="utf-8") + "\n# another edit\n", encoding="utf-8")
    assert world.api.get(f"/comparisons/{name}/diff").must_be(200).json["files"] == first
