"""A scenario's own files in a pull request's check (PR.77). Lanes N and G.

A scenario's `files` patterns are globs relative to the system's folder, the folder
`POISSON_SYSTEMS` names: `*` within one path segment, `**` across segments. A name the diff gives
is taken relative to that folder; a name outside it, another system's included, matches none of
this system's patterns. The diff between the merge base and the head names every file added,
changed, deleted or renamed.

The system here is `cs-billing`, in the folder `billing/` of the checkout, with the fixture's
setup under its own name and `files` on one of its scenarios; GitHub and the local server are
lane N's stand-ins.
"""

from __future__ import annotations

from typing import Any

import pytest

import f10_support as s
import f10_text as t
from test_f10_run import advance_main, declaring, descriptions

pytestmark = [pytest.mark.run, pytest.mark.git]

FOLDER = "billing"
BILLING = "poisson / cs-billing"
AGENTS = s.CONTEXT
STAR = {"order-status": ["scenarios/*.toml"]}
#: Committed on main, inside the system's folder and outside it.
INSIDE = {"scenarios/orders.toml": 'id = "order-status"\n', "scenarios/refunds.toml": 'id = "refund-simple"\n',
          "scenarios/deep/orders.toml": 'id = "order-status"\n', "scenarios/README.md": "The scenario files.\n",
          "agent/tools.py": "# the billing agent's tools\n"}
OUTSIDE = {"scenarios/orders.toml": 'id = "order-status"\n', "scenarios/unlisted.toml": 'id = "never-listed"\n',
           "elsewhere/billing/scenarios/orders.toml": 'id = "order-status"\n'}


def lay(scenes: Any, files: dict[str, list[str]], *, systems: str = FOLDER, top: dict[str, list[str]] | None = None) -> s.Scene:
    """A scene whose workflow names `systems`, with `cs-billing` set up in `billing/` and `files`
    on its scenarios; `top` puts `files` on the scenarios of the system at the checkout's top."""
    scene = scenes(workflow=s.workflow_text(systems=systems), event=False)
    r = scene.runner
    own = (r.ws / "poisson.toml").read_text(encoding="utf-8")
    laid: dict[str, str | None] = {f"{FOLDER}/poisson.toml": declaring(own.replace('"cs-agents"', '"cs-billing"'), files)}
    laid.update({f"{FOLDER}/{rel}": text for rel, text in INSIDE.items()})
    laid.update(OUTSIDE)
    if top is not None:
        laid["poisson.toml"] = declaring(own, top)
    advance_main(scene, laid)
    scene.backend.baseline["sha"] = r.main
    scene.lay(s.REACHED_3)
    return scene


def check(scene: s.Scene, branch: str, files: dict[str, str | None]) -> s.Done:
    """A pull request whose one commit writes (or with `None`, deletes) these files, checked."""
    r = scene.runner
    r.branch(branch, files)
    r.pull_request(branch)
    scene.backend.ending["commit_sha"] = r.head
    scene.lay(s.REACHED_3)
    return scene.run()


def is_setup_changed(done: s.Done, context: str = BILLING) -> None:
    status = done.last(context)
    assert status["description"] == t.note("setup_changed"), f"not `setup_changed`: {status['description']!r}\n{done.out[-800:]}"
    assert status["state"] == t.NOTES["setup_changed"][0]


def not_setup_changed(done: s.Done, context: str = BILLING) -> None:
    said = [one["description"] for one in done.statuses if one["context"] == context]
    assert said, f"no status was posted under {context}:\n{done.out[-800:]}"
    assert t.note("setup_changed") not in said, f"a file no pattern of this system matches stopped its check: {said}"


# ---------------------------------------------------------------- PR.77: relative to the system's folder

def test_pr_77_a_pattern_is_matched_from_the_systems_folder(scenes: Any) -> None:
    """PR.77: "With the system's folder below the checkout's top and `files =
    ["scenarios/*.toml"]` on one scenario, a pull request editing
    `<folder>/scenarios/orders.toml` gets `setup_changed`", and no plan."""
    scene = lay(scenes, STAR)
    done = check(scene, "edit-inside", {f"{FOLDER}/scenarios/orders.toml": 'id = "order-status"\npersona = "in a hurry"\n'})
    is_setup_changed(done)
    assert scene.planned == [] and scene.started == [], f"a plan was made or started: {scene.backend.asked}"
    assert done.code == 0


def test_pr_77_any_file_of_the_folder_the_pattern_names_is_a_scenario_file(scenes: Any) -> None:
    """A file is a scenario file when any scenario's pattern matches it, whichever scenario
    carries the pattern."""
    scene = lay(scenes, STAR)
    done = check(scene, "edit-refunds", {f"{FOLDER}/scenarios/refunds.toml": 'id = "refund-simple"\n# edited\n'})
    is_setup_changed(done)
    assert scene.planned == [] and scene.started == []


@pytest.mark.parametrize("path", sorted(OUTSIDE))
def test_pr_77_a_file_of_that_name_outside_the_systems_folder_is_not_its_scenario_file(scenes: Any, path: str) -> None:
    """PR.77: "One editing `scenarios/orders.toml` at the checkout's top does not end
    `setup_changed`": a name outside the system's folder matches none of its
    patterns, at the top or under another folder that ends in the system's own path. The check is
    planned and started."""
    scene = lay(scenes, STAR)
    done = check(scene, "edit-outside", {path: OUTSIDE[path] + "# edited\n", f"{FOLDER}/agent/tools.py": "# changed\n"})
    not_setup_changed(done)
    assert len(scene.planned) == 1 and len(scene.started) == 1, done.out[-800:]


@pytest.mark.parametrize("path", ["scenarios/deep/orders.toml", "scenarios/README.md"])
def test_pr_77_a_star_does_not_cross_a_folder_of_the_system(scenes: Any, path: str) -> None:
    """PR.77: "and neither does one editing `<folder>/scenarios/deep/orders.toml`": `*` stays
    within one path segment, and within the name it is written in."""
    scene = lay(scenes, STAR)
    done = check(scene, "edit-deeper", {f"{FOLDER}/{path}": INSIDE[path] + "# edited\n"})
    not_setup_changed(done)
    assert len(scene.planned) == 1 and len(scene.started) == 1, done.out[-800:]


@pytest.mark.parametrize("path", ["scenarios/orders.toml", "scenarios/deep/orders.toml"])
def test_pr_77_two_stars_match_across_the_systems_folders(scenes: Any, path: str) -> None:
    """The key is read as F15 reads its patterns: `**` matches across segments, no folder
    between and one."""
    scene = lay(scenes, {"order-status": ["scenarios/**/*.toml"]})
    done = check(scene, "edit-under", {f"{FOLDER}/{path}": INSIDE[path] + "# edited\n"})
    is_setup_changed(done)
    assert scene.planned == [] and scene.started == []


# ---------------------------------------------------------------- PR.77: a deleted file, a renamed one, a new one

@pytest.mark.parametrize("files", [{"order-status": ["scenarios/orders.toml"]}, STAR], ids=["its-path", "a-star"])
def test_pr_77_a_pull_request_deleting_a_declared_file_gets_setup_changed(scenes: Any, files: dict[str, list[str]]) -> None:
    """PR.77: "A pull request deleting a declared file gets `setup_changed`"."""
    scene = lay(scenes, files)
    done = check(scene, "delete-it", {f"{FOLDER}/scenarios/orders.toml": None})
    is_setup_changed(done)
    assert scene.planned == [] and scene.started == []


def test_pr_77_a_pull_request_renaming_a_declared_file_gets_setup_changed(scenes: Any) -> None:
    """The diff between the two commits names every file added, changed, deleted or renamed. A
    declared file moved, its bytes unchanged, to a name no pattern matches."""
    scene = lay(scenes, {"order-status": ["scenarios/orders.toml"]})
    done = check(scene, "rename-it", {f"{FOLDER}/scenarios/orders.toml": None, f"{FOLDER}/notes/order_cards.txt": INSIDE["scenarios/orders.toml"]})
    is_setup_changed(done)
    assert scene.planned == [] and scene.started == []


def test_pr_77_a_pull_request_adding_a_file_a_pattern_matches_gets_setup_changed(scenes: Any) -> None:
    """The diff names every file added: a new file a scenario's pattern matches."""
    scene = lay(scenes, STAR)
    done = check(scene, "add-one", {f"{FOLDER}/scenarios/late.toml": 'id = "order-status"\n'})
    is_setup_changed(done)
    assert scene.planned == [] and scene.started == []


# ---------------------------------------------------------------- PR.77: no files, and two systems

def test_pr_77_a_system_with_files_on_no_scenario_has_no_scenario_files(scenes: Any) -> None:
    """A scenario with no `files` has no files of its own. With the key on no
    scenario, a pull request that edits, deletes and adds files under `<folder>/scenarios/` is
    planned and started."""
    scene = lay(scenes, {})
    done = check(scene, "edit-all", {f"{FOLDER}/scenarios/orders.toml": 'id = "order-status"\n# edited\n', f"{FOLDER}/scenarios/refunds.toml": None,
                                     f"{FOLDER}/scenarios/late.toml": 'id = "late"\n', f"{FOLDER}/agent/tools.py": "# changed\n"})
    not_setup_changed(done)
    assert len(scene.planned) == 1 and len(scene.started) == 1, done.out[-800:]


def test_pr_77_another_systems_file_matches_none_of_this_systems_patterns(scenes: Any) -> None:
    """A name outside the system's folder, another system's included, matches none of this
    system's patterns. Two systems, the one at the top and `billing/`, each with
    `scenarios/*.toml` on a scenario: a pull request editing `billing/scenarios/orders.toml`
    ends `setup_changed` for `cs-billing` and not for `cs-agents`; one editing
    `scenarios/orders.toml` at the top, the other way round."""
    scene = lay(scenes, STAR, systems=f".:{FOLDER}", top=STAR)
    done = check(scene, "edit-billing", {f"{FOLDER}/scenarios/orders.toml": 'id = "order-status"\n# edited\n', "agent/tools.py": "# changed\n"})
    is_setup_changed(done, BILLING)
    not_setup_changed(done, AGENTS)
    assert len(scene.started) == 1, "the system whose files the pull request left alone was not checked"
    done = check(scene, "edit-top", {"scenarios/orders.toml": 'id = "order-status"\n# edited\n', f"{FOLDER}/agent/tools.py": "# changed\n"})
    is_setup_changed(done, AGENTS)
    not_setup_changed(done, BILLING)
    assert len(scene.started) == 2
