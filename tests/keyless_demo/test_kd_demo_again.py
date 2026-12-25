"""`poisson demo`, run again, does what its closing screen says: it shows the demo's result and
runs nothing.

That is so whatever a person did in the folder since: undid the edit and measured again, as the
demo's own pages suggest, or wrote an edit of their own. The result shown is the one of the
demo's edit, not whichever comparison is the newest, and the page it names is that change's.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import kd_demo as kd
import kd_support as s
import pytest
from test_kd_look_stays import env_of, lab_home, look, lookers, run_through, staying, stopped_in, system_of  # noqa: F401 - `lookers` and `staying` are fixtures

pytestmark = pytest.mark.chat


def again(looker: Any, cwd: Path) -> Any:
    done = looker.run("--demo", cwd=cwd, env=env_of(looker))
    return done


def the_first_result(done: Any, first: Any, folder: Path) -> None:
    assert done.code == 0, done.text[-1500:]
    assert kd.ALREADY_RUN.format(folder=folder.name) in " ".join(done.out.split()), done.out[:1500]
    shown = kd.Shown(done.out)
    assert sorted(shown.steps) == [6], shown.headings
    assert "WORSE" in shown.flat(6) and shown.address()[2:] == first.shown().address()[2:], shown.closing


def test_with_the_edit_undone_it_shows_the_demos_result(staying: Any, fixture_demo: Any) -> None:  # noqa: F811
    looker = staying()
    first = run_through(looker)
    folder = first.cwd / system_of(fixture_demo)
    s.git(folder, "checkout", "--", ".")
    the_first_result(again(looker, first.cwd), first, folder)
    assert len(looker.sweeps(dry=False)) == 2, "a run was started"


def test_with_the_edit_undone_and_measured_again_it_still_shows_the_demos_result(staying: Any, fixture_demo: Any) -> None:  # noqa: F811
    """The change made after the demo is the newest, and is not the demo's: the numbers the
    screen points at are named by the change they are of."""
    looker = staying()
    first = run_through(looker)
    folder = first.cwd / system_of(fixture_demo)
    s.git(folder, "checkout", "--", ".")
    a_newer_change(looker, folder.name)
    done = again(looker, first.cwd)
    the_first_result(done, first, folder)
    assert "/stats 1" in " ".join(done.out.split()), done.out[-1500:]


def a_newer_change(looker: Any, system: str) -> None:
    """A second comparison, of the demo as it was, on the server the demo left up."""
    from poisson_labs.server import client

    lab = client.find("cli", home=lab_home(looker))
    assert lab is not None, "the demo left no server up"
    plan = lab.post(f"/systems/{system}/plans", {"kind": "compare", "where": "this_machine", "all": True})
    assert plan.ok and plan.body["ready"], plan.body
    started = lab.post(f"/plans/{plan.body['name']}/start", lab.decided_by())
    assert started.ok, started.body
    until = time.monotonic() + 90
    while (job := lab.get(f"/jobs/{started.body['name']}").body)["status"] not in ("done", "failed", "stopped"):
        assert time.monotonic() < until, job
        time.sleep(0.2)
    assert job["status"] == "done", job
    newest = lab.get(f"/systems/{system}/comparisons").body["items"][0]["name"]
    assert newest == f"{system}-compare-2", newest


def test_with_an_edit_of_the_persons_own_it_still_shows_the_demos_result(staying: Any, fixture_demo: Any) -> None:  # noqa: F811
    looker = staying()
    first = run_through(looker)
    folder = first.cwd / system_of(fixture_demo)
    path = folder / fixture_demo.manifest["change"]["file"]
    path.write_text(path.read_text(encoding="utf-8") + "\nan edit of the person's own\n", encoding="utf-8")
    the_first_result(again(looker, first.cwd), first, folder)


def test_with_the_edit_undone_before_it_was_measured_it_says_so(staying: Any, fixture_demo: Any) -> None:  # noqa: F811
    """There is no result to show, and the folder's code is the demo's own: what is said is that
    the edit was undone, not that the folder holds changes that are not the demo's."""
    looker = staying()
    demo = stopped_in(looker, 2)
    folder = demo.cwd / system_of(fixture_demo)
    s.git(folder, "checkout", "--", ".")
    before = len(looker.sweeps(dry=False))
    done = again(looker, demo.cwd)
    lines = [line.strip() for line in done.out.splitlines()]
    assert done.code == 1 and look().NOT_THE_DEMOS not in lines and look().EDIT_UNDONE in lines, done.text[-1500:]
    assert len(looker.sweeps(dry=False)) == before
