"""Checks the list of this folder's tests that `f6r_plan_tools.py` takes out of a run."""

from __future__ import annotations

import pytest

pytest_plugins = ("f6r_plan_tools",)


def test_f6r_stage_6_every_listed_test_is_still_in_the_frozen_files() -> None:
    """A listed test that has gone from the frozen files, or been renamed, is a list to mend."""
    from f6r_plan_tools import FOUND, LOOKED, SUPERSEDED  # here, so pytest loads it as a plugin first

    files = {name.split("::")[0] for name in SUPERSEDED}
    if not files <= LOOKED:
        pytest.skip("the frozen files were not part of this run")
    assert set(SUPERSEDED) - FOUND == set()
    assert len(SUPERSEDED) == 4
