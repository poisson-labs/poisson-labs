"""One hunt taken through every command of Break's that stores runs, each cut short once and then
finished: `hunt` cut in its search and again in its shrink, `confirm` cut with arms missing,
`recheck --old` cut with one side, and a rate cut one draw short.

At each cut the command that writes a hunt's records is run, and what it printed and wrote is kept
beside what Break's own files held at that moment. The hunt that is left at the end is whole: it has
a run of each of Break's seven stages.

A cut is Break's process ended as a kill ends it, before one run of the agent: the agent itself
counts its runs and ends the process (`f23_desk.ADDED`). Nothing of Break is patched.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import f23_desk as desk
import f23_rules as rules
from f23_world import World

HUNT = "desk-whole"
SHRUNK = "desk-shrunk"
#: A refund, which calls both tools in order, and a request the desk answers with no call.
CASES = (desk.REFUND, desk.HELLO)
#: Break's settings for it: a strategy that draws pairs of changes, so that there is something to
#: shrink, and few enough runs that the whole of it takes a minute or two.
SETTINGS: dict[str, Any] = {"strategy": "random", "runs": 35, "repeats": 6, "candidates": 2, "rate": {"draws": 50}}


@dataclass
class Cut:
    """What was there at one moment: the hunt's runs as Break's files held them, and what the
    command printed and wrote."""

    hunt: str
    runs: list[rules.Run]
    done: subprocess.CompletedProcess[str]
    folder: Path
    #: Each record as the server answered it at that moment, by the run's name.
    bodies: dict[str, bytes] = field(default_factory=dict)

    def run(self, prove_id: str) -> rules.Run:
        return next(run for run in self.runs if run.prove_id == prove_id)

    def stage(self, stage: str) -> list[rules.Run]:
        return [run for run in self.runs if run.stage == stage]


@dataclass
class Journey:
    world: World
    cuts: dict[str, Cut] = field(default_factory=dict)
    #: The rate's own hunt, which Break names itself.
    rate: str = ""

    def look(self, label: str, hunt: str) -> Cut:
        """Run the command on the hunt as it stands, and keep what it did."""
        world = self.world
        folder = world.tmp / "written" / label.replace(" ", "-")
        runs = world.runs_of(hunt)
        bodies = {run.name: world.preview(run.name).raw for run in runs}
        done = world.write("--hunt", hunt, "--to", str(folder))
        self.cuts[label] = Cut(hunt, runs, done, folder, bodies)
        return self.cuts[label]


def make(tmp: Path) -> Journey:
    """Take the hunt through. The steps are in the order a person would run them."""
    world = World(tmp / "world", cases=CASES, settings=SETTINGS)
    made = Journey(world)
    # The control is one run a case. The search's fourth run is cut.
    world.hunt(HUNT, stop_at=len(CASES) + 4)
    made.look("cut in its search", HUNT)
    world.go_on(HUNT)
    made.look("hunted", HUNT)
    # A second hunt, cut at the second run of its shrink.
    world.hunt(SHRUNK, stop_at=len(CASES) + _searched(tmp / "spare") + 2)
    made.look("cut in its shrink", SHRUNK)
    # The confirm's control is six runs a case. The cut leaves its first arm one run long and the rest unmade.
    world.confirm(HUNT, stop_at=len(CASES) * 6 + 2)
    made.look("a confirm with arms missing", HUNT)
    world.confirm(HUNT)
    made.look("confirmed", HUNT)
    # Break runs the old side of a pair first, and the old function's runs are not counted. The cut
    # is the first run of the new side, whose arm is then there with no row.
    world.recheck(HUNT, "--old", desk.OLD_TARGET, stop_at=1)
    made.look("a recheck with one side", HUNT)
    world.recheck(HUNT, "--old", desk.OLD_TARGET)
    made.look("rechecked", HUNT)
    before = {path.name for path in world.output().iterdir()}
    world.do("rate", stop_at=int(SETTINGS["rate"]["draws"]))
    (made.rate,) = sorted({path.name for path in world.output().iterdir()} - before)
    made.look("a rate with a draw missing", made.rate)
    world.do("rate")
    made.look("rated", made.rate)
    return made


def _searched(tmp: Path) -> int:
    """How many runs this hunt's search makes when nothing cuts it: the same settings and the same
    seed make the same runs, so a second folder is hunted with Break alone and its search counted."""
    other = World(tmp, up=False, cases=CASES, settings=SETTINGS)
    other.hunt(SHRUNK, lab=False)
    (search,) = [run for run in rules.runs_of(other.hunt_folder(SHRUNK), other.sys, "") if run.stage == "search"]
    assert any(run.stage == "shrink" for run in rules.runs_of(other.hunt_folder(SHRUNK), other.sys, "")), "this hunt was to have a shrink"
    return len(search.rows)
