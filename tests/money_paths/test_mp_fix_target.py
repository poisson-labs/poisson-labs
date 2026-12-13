"""A fix check's old side runs the old code, and that is settled before anything is spent.

The old side runs in an export of the old commit. Whether it runs that commit's code is read
from the setup's own entry point as the export resolves it: the module of `[entry] target`,
looked for under each `[entry] pythonpath` and then in the export itself, as the rollout's
import finds it. A module the export does not hold, and one it reaches through a link to a
folder outside it, is code from somewhere else.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

import f11_system as system


def laid(tmp_path: Path) -> Path:
    export = tmp_path / "jobs" / "fix-1" / "old"
    export.mkdir(parents=True)
    system.lay(export, provider="http://127.0.0.1:9", orders="http://127.0.0.1:9", commit=False)
    return export


def outside(export: Path) -> bool:
    from poisson_labs.fix import _plan as plans

    return bool(plans.entry_outside(export))


def test_an_entry_point_the_export_holds_is_inside_it(tmp_path: Path) -> None:
    assert outside(laid(tmp_path)) is False


def test_an_entry_point_reached_through_a_link_out_of_the_export_is_outside_it(tmp_path: Path) -> None:
    export = laid(tmp_path)
    elsewhere = tmp_path / "working-tree"
    (export / "agent").rename(elsewhere)
    (export / "agent").symlink_to(elsewhere, target_is_directory=True)
    assert outside(export) is True


def test_one_linked_file_out_of_the_export_is_outside_it(tmp_path: Path) -> None:
    export = laid(tmp_path)
    kept = tmp_path / "app.py"
    (export / "agent" / "app.py").rename(kept)
    (export / "agent" / "app.py").symlink_to(kept)
    assert outside(export) is True


def test_an_entry_point_the_export_does_not_hold_is_outside_it(tmp_path: Path) -> None:
    export = laid(tmp_path)
    (export / "agent" / "app.py").unlink()
    assert outside(export) is True


def test_an_entry_point_under_the_setups_pythonpath_is_inside_it(tmp_path: Path) -> None:
    """The module is found where the rollout's import finds it: under `[entry] pythonpath`."""
    export = laid(tmp_path)
    (export / "src").mkdir()
    (export / "agent").rename(export / "src" / "agent")
    setup = export / "poisson.toml"
    text = setup.read_text(encoding="utf-8")
    assert text.count("[entry]\n") == 1
    setup.write_text(text.replace("[entry]\n", '[entry]\npythonpath = ["src"]\n'), encoding="utf-8")
    assert outside(export) is False


def test_a_setup_that_cannot_be_read_is_not_judged(tmp_path: Path) -> None:
    """The run itself refuses such a file; this check does not call it code from elsewhere."""
    export = laid(tmp_path)
    (export / "poisson.toml").write_text("[not a table\n", encoding="utf-8")
    assert outside(export) is False


@pytest.mark.parametrize("named", ["the export itself", "a file in the export"])
def test_a_target_file_prove_names_inside_the_export_is_inside(tmp_path: Path, named: str) -> None:
    from poisson_labs.fix import _job as fix_job

    export = laid(tmp_path)
    held = export if named == "the export itself" else export / "agent" / "app.py"
    assert fix_job.target_outside({"target_file": str(held)}, export) is False


def test_a_target_file_prove_names_in_another_tree_is_outside(tmp_path: Path) -> None:
    from poisson_labs.fix import _job as fix_job

    export = laid(tmp_path)
    other = tmp_path / "working-tree" / "agent" / "app.py"
    other.parent.mkdir(parents=True)
    other.write_text("", encoding="utf-8")
    assert fix_job.target_outside({"target_file": str(other)}, export) is True


def test_the_rollouts_own_file_says_nothing_and_the_setups_entry_point_is_read(tmp_path: Path) -> None:
    """The rollout's file sits in the job's folder beside the export. Named as the target's
    file it is no answer: the setup's entry point is, inside the export and then linked out."""
    from poisson_labs.fix import _job as fix_job

    export = laid(tmp_path)
    rollout = export.parent / "spec-old" / "rollout.py"
    rollout.parent.mkdir()
    rollout.write_text("", encoding="utf-8")
    doc: dict[str, Any] = {"target_file": str(rollout)}
    assert fix_job.target_outside(doc, export) is False
    elsewhere = tmp_path / "working-tree"
    (export / "agent").rename(elsewhere)
    (export / "agent").symlink_to(elsewhere, target_is_directory=True)
    assert fix_job.target_outside(doc, export) is True
