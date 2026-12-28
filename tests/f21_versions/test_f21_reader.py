"""What the lab reads back out of the versions its runs keep: where a version can be run again from
(AV.20), and whether two runs were measured alike (AV.17).

Each test makes its runs for real and then, where it asks what a record without a part of it
would say, writes the job's own file as an earlier or a poorer run would have left it.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import f21_repos as repos
import f21_rules as rules
import pytest
from f21_world import World, digest_of, kept

BOTH = ["one", "two"]


def runnable(world: World, digest: str) -> dict[str, Any]:
    return dict(world.version(rules.id_of(digest))["runnable"])


def test_av_20_where_a_version_can_be_run_again_from(worlds: Any) -> None:
    """AV.20: the folder while it holds the version, with the model named when the folder asks for
    another; then the newest commit that is its home; then nothing, and why."""
    world = worlds()
    folder = {"from": "working_tree", "commit": None, "model": None, "reason": None}
    first = digest_of(world, world.full_run(BOTH))
    old = world.desk.head()
    assert runnable(world, first) == folder
    swapped = world.job_of("compare", arm={"kind": "model", "model": repos.OTHER_MODEL}, scenarios=BOTH)
    other = digest_of(world, world.records(swapped["name"])[-1])
    assert other != first
    assert runnable(world, other) == {**folder, "model": repos.OTHER_MODEL}
    repos.put(world.top, repos.NOBODYS, "Another line nobody named.\n")
    newest = world.desk.commit()
    assert digest_of(world, world.smoke()) == first
    world.edits("desk/words.py", "# an edit\n")
    edited = digest_of(world, world.smoke())
    assert runnable(world, edited) == folder
    assert runnable(world, first) == {"from": "commit", "commit": newest, "model": None, "reason": None}
    assert runnable(world, other) == {"from": "commit", "commit": old, "model": repos.OTHER_MODEL, "reason": None}
    world.edits("desk/words.py", "# another\n")
    assert runnable(world, edited) == {"from": None, "commit": None, "model": None, "reason": "only_uncommitted"}


def test_av_20_a_commit_that_is_gone(worlds: Any) -> None:
    """AV.20: a version whose only home is a commit this checkout no longer holds cannot be run again."""
    world = worlds()
    keep = world.desk.head()
    world.edits("desk/words.py", "# the second commit\n")
    world.desk.commit()
    lost = digest_of(world, world.smoke())
    repos.git(world.top, "reset", "-q", "--hard", keep)
    repos.git(world.top, "reflog", "expire", "--expire=now", "--all")
    repos.git(world.top, "gc", "-q", "--prune=now")
    assert runnable(world, lost) == {"from": None, "commit": None, "model": None, "reason": "commit_not_here"}


def test_av_81_an_entry_that_does_not_say_has_no_home(worlds: Any) -> None:
    """AV.81 and AV.82: a kept version that does not say whether the commit is its home names none,
    whatever git said of the tree."""
    world = worlds()
    held = kept(world, world.smoke())
    assert held["at_commit"] is True
    (job,) = {file.parent.name for file in (world.home / "jobs").glob("*smoke*/job.json")}
    world.edits("desk/words.py", "# an edit\n")
    assert runnable(world, held["digest"])["from"] == "commit"
    world.rewrite(job, lambda run: run["agent_version"].pop("at_commit"))
    assert runnable(world, held["digest"])["from"] is None
    assert [one["dirty"] for one in world.version(rules.id_of(held["digest"]))["commits"]] == [True]


Change = Callable[[dict[str, Any]], Any]
#: What one of two runs of one setup has kept of how it was measured, and what the lab then says:
#: alike, or not and how, or not known.
MEASURED: dict[str, tuple[Change, bool | None, dict[str, Any] | None]] = {
    "the same": (lambda held: None, True, None),
    "a scenario edited": (lambda held: held["scenarios"].update(one="0" * 64), False, {"rules": True, "scenarios_edited": 1}),
    "both edited": (lambda held: held["scenarios"].update(one="0" * 64, two="1" * 64), False, {"rules": True, "scenarios_edited": 2}),
    "other rules": (lambda held: held.update(rules="0" * 64), False, {"rules": False, "scenarios_edited": 0}),
    "no scenario": (lambda held: held.update(scenarios={}), None, None),
    "a scenario left out": (lambda held: held["scenarios"].pop("one"), None, None),
    "a scenario not read": (lambda held: held["scenarios"].update(one=None), None, None),
    "rules not read": (lambda held: held.update(rules=None), None, None),
}


@pytest.fixture(scope="module")
def pair(shared: Any) -> Any:
    """A full run and a comparison of one setup, and what each kept of how it was measured."""
    world = shared()
    first = world.full_run(BOTH)
    job = world.job_of("compare", arm={"kind": "working_tree"}, scenarios=BOTH)
    digest = digest_of(world, world.records(job["name"])[-1])
    assert digest == digest_of(world, first)
    kept_as = {run["name"]: run["agent_version"]["measured_with"] for run in world.job_file(job["name"])["runs"]}
    return world, job["name"], digest, kept_as


@pytest.mark.parametrize("both", [False, True], ids=["one run", "both runs"])
@pytest.mark.parametrize("what", MEASURED)
def test_av_17_measured_alike(pair: Any, what: str, both: bool) -> None:
    """AV.17: two runs were measured alike when their rules and each scenario both ran are the same.
    Where a digest is missing on either side it is not known, also when it is missing on both."""
    import copy

    world, job, digest, kept_as = pair
    change, alike, differs = MEASURED[what]
    if both and alike is False:
        alike, differs = True, None                   # the same edit on both sides is no difference
    first = next(file.parent.name for file in (world.home / "jobs").glob("*base-1/job.json"))

    def lay(run: dict[str, Any], edit: Change) -> None:
        held = copy.deepcopy(next(iter(kept_as.values())))
        edit(held)
        run["agent_version"]["measured_with"] = held

    world.rewrite(first, lambda run: lay(run, change if both else lambda held: None))
    world.rewrite(job, lambda run: lay(run, change))
    (record,) = [one for one in world.version(rules.id_of(digest))["records"] if one["name"] == job]
    assert (record["measured_alike"], record["measured_differs"]) == (alike, differs)
