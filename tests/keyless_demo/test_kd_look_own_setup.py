"""`poisson look` in a repo that has a `poisson.toml` of its own.

Where that file loads, the map, what the change reaches and the plan are read from it, and the look
proposes none. Where it does not load, the look proposes one and says why. Either way it says which
it read, and writes only in its own work folder.

The repo here gives each prompt file a part of its own, which no proposal does: an edit to one
prompt reaches that part, its tool and the agent, and not every scenario.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import pytest

import kd_look as lk
import kd_repo
import kd_support as s
from test_kd_look import before_and_after, f7_words, held_look, in_order, looked, same_repo, sentence_lines

samples, lookers = lk.make_fixtures()

OWN = "The map and the plan are read from this folder's own poisson.toml."
NOT_READ = ("This folder's poisson.toml could not be read, so the map and the plan are read from a proposed one. "
            "It was written in the copy only.")
WHICH = (OWN, NOT_READ, lk.PROPOSED)
SETUP = '''schema = "poisson.setup/2"

[system]
name = "order-desk"
id = "order-desk"

[entry]
kind = "call"
target = "agent.app:answer"
result_kind = "dict"

[model]
client = "openai"
requested = "gpt-4.1"

[capture]
instrument = ["openai"]

[[hosts]]
name = "openai"
url = "https://api.openai.com/v1"
location = "header"
field = "Authorization"
format = "Bearer {key}"
env = "OPENAI_API_KEY"

[depends.order-desk]
kind = "agent"
repo = "order-desk"
version_from = "git"
paths = ["agent"]
calls = ["refunds-prompt", "parcels-prompt"]
cited = ["order-desk:agent/app.py:9"]

[depends.refunds-prompt]
kind = "service"
repo = "order-desk"
version_from = "git"
paths = ["prompts/refunds.md"]
tools = ["issue_refund"]
cited = ["order-desk:prompts/refunds.md:1"]

[depends.refunds-prompt.cites.issue_refund]
dependent = ["order-desk:agent/tools.py:1"]

[depends.parcels-prompt]
kind = "service"
repo = "order-desk"
version_from = "git"
paths = ["prompts/parcels.md"]
tools = ["lookup_order"]
cited = ["order-desk:prompts/parcels.md:1"]

[depends.parcels-prompt.cites.lookup_order]
dependent = ["order-desk:agent/tools.py:5"]

[[scenarios]]
id = "own-refund"
input = "I want my money back."

[axes.scenario]
type = "categorical"
values = ["own-refund"]

[outcomes]
success = "resolved"
failure = ["escalated"]
default = "escalated"

[[rule]]
outcome = "resolved"
when = "result_path_equals"
path = "status"
value = "resolved"

[sweep]
target_id = "order-desk"
t_unit = "calls"
horizon = 20
replicates = 1

[cap]
'''


def with_its_own(sample: Any, text: str = SETUP, *, at: str = "", edit: bool = True) -> Any:
    """The sample's edits set aside, its two prompt files and its setup file committed, and one of
    the prompts edited after."""
    where = f"{at}/" if at else ""
    kd_repo.git(sample.folder, "add", "-A")
    sample.write(f"{where}prompts/refunds.md", "Give a refund when the order is late.\n")
    sample.write(f"{where}prompts/parcels.md", "Say where the parcel is.\n")
    sample.write(f"{where}poisson.toml", text)
    kd_repo.git(sample.folder, "add", "-A")
    kd_repo.git(sample.folder, "commit", "-q", "-m", "a setup of its own")
    if edit:
        sample.write(f"{where}prompts/refunds.md", "Give a refund when the order is late.\nBe brief.\n")
    return sample


def said_which(out: str) -> list[str]:
    return [line for line in out.splitlines() if line in WHICH]


# ---------------------------------------------------------------- a file that loads

@pytest.mark.server
def test_the_map_the_reach_and_the_plan_are_the_repos_own_files(samples: Any, lookers: Any) -> None:
    sample = with_its_own(samples())
    looker = lookers(home=sample.home)
    before = before_and_after(sample)
    wanted, names = f7_words(sample.folder, "HEAD")
    child, work = held_look(looker, sample, ".")
    try:
        in_the_copy = (work / "copy" / "poisson.toml").read_text(encoding="utf-8")
    finally:
        looker.release()
    done = looker.finish(child)
    assert done.code == 0, done.text[-1500:]
    parts = looked(done.out)
    assert said_which(done.out) == [OWN]
    assert in_the_copy == SETUP
    rows = sentence_lines(parts["system map"])
    assert {"agent     order-desk", "service   refunds-prompt", "service   parcels-prompt", "scenario  scenario:own-refund"} <= set(rows), rows
    assert not [row for row in rows if "not found" in row or "refund-simple" in row], "the reader's own proposal is on the map"
    change = sentence_lines(parts["downstream of your last change"])
    assert change[0] == "Your last change: 1 file edited since the last commit."
    assert in_order(wanted, change), f"{wanted}\n{change}"
    assert all(any(name in line for line in change) for name in names), names
    assert "changed   service:refunds-prompt" in change and not [row for row in change if "parcels-prompt" in row or "lookup_order" in row]
    assert "proposed poisson.toml" not in done.out
    [plan] = [r for r in looker.requests() if r["method"] == "POST" and r["path"].endswith("/plans")]
    assert plan["path"].endswith("/systems/order-desk/plans")
    assert not [r for r in looker.requests() if r["path"].endswith("/setup/proposals")], "a file was proposed all the same"
    [document] = looker.dry_documents()
    assert document["plan"]["rollouts"] == 1, "the plan is not of the file's one scenario, once"
    same_repo(sample, before)


@pytest.mark.server
def test_an_edit_of_the_repos_own_file_is_its_persons_change(samples: Any, lookers: Any) -> None:
    sample = with_its_own(samples(), edit=False)
    sample.write("poisson.toml", SETUP.replace('tools = ["issue_refund"]\n', 'tools = ["issue_refund", "lookup_order"]\n').replace(
        'dependent = ["order-desk:agent/tools.py:1"]\n', 'dependent = ["order-desk:agent/tools.py:1"]\n\n'
        '[depends.refunds-prompt.cites.lookup_order]\ndependent = ["order-desk:agent/tools.py:5"]\n'))
    looker = lookers(home=sample.home)
    done = looker.run(".", cwd=sample.folder)
    assert done.code == 0, done.text[-1500:]
    change = sentence_lines(looked(done.out)["downstream of your last change"])
    assert said_which(done.out) == [OWN]
    assert change[0] == "Your last change: 1 file edited since the last commit."
    assert any("order-desk:poisson.toml" in row for row in change)
    assert "This change edits poisson.toml's own map tables. The answer uses the tables as they are on disk." in change


@pytest.mark.server
@pytest.mark.parametrize("kept", ["ignored", "untracked", "no-checkout", "folder", "odd-folder"])
def test_a_file_that_loads_is_read_wherever_it_is_kept(samples: Any, lookers: Any, kept: str) -> None:
    """Kept out of git, not added yet, in a folder that is no checkout, and in a folder of a repo."""
    sample = samples(checkout=kept != "no-checkout")
    at = {"folder": "services/desk", "odd-folder": "services/desk [new]*"}.get(kept, "")
    folder = sample.folder / at
    if kept == "ignored":
        sample.write(".gitignore", sample.read(".gitignore") + "poisson.toml\n")
    if kept in ("ignored", "folder", "odd-folder"):
        with_its_own(sample, SETUP, at=at)
    else:
        sample.write("poisson.toml", SETUP)
    looker = lookers(home=sample.home)
    done = looker.run(str(folder), cwd=sample.folder)
    assert done.code == 0, done.text[-1500:]
    parts = looked(done.out)
    assert said_which(done.out) == [OWN]
    assert "agent     order-desk" in sentence_lines(parts["system map"])
    change = sentence_lines(parts["downstream of your last change"])
    assert any("order-desk:poisson.toml" in row for row in change) == (kept == "untracked"), change


# ---------------------------------------------------------------- a file that does not load

BROKEN = {
    "no-toml": 'schema = "poisson.setup/2"\n[system\nname = ',
    "no-name": SETUP.replace('name = "order-desk"\n', "", 1),
    "map-refused": SETUP.replace('paths = ["agent"]', "paths = [7]"),
    "loader-refused": SETUP.replace('kind = "call"\n', 'kind = "telepathy"\n'),
    "empty": "",
}


@pytest.mark.server
@pytest.mark.parametrize("why", sorted(BROKEN))
def test_a_file_that_does_not_load_is_said_to_and_one_is_proposed(samples: Any, lookers: Any, why: str) -> None:
    sample = with_its_own(samples(), BROKEN[why])
    looker = lookers(home=sample.home)
    before = before_and_after(sample)
    done = looker.run(".", cwd=sample.folder)
    assert done.code == 0, done.text[-1500:]
    parts = looked(done.out)
    assert said_which(done.out) == [NOT_READ]
    rows = sentence_lines(parts["system map"])
    assert any("refund-simple" in row for row in rows) and not any("refunds-prompt" in row for row in rows), rows
    same_repo(sample, before)


@pytest.mark.server
def test_with_no_file_of_its_own_one_is_proposed_as_before(samples: Any, lookers: Any) -> None:
    sample = samples()
    done = lookers(home=sample.home).run(".", cwd=sample.folder)
    assert done.code == 0, done.text[-1500:]
    assert said_which(done.out) == [lk.PROPOSED]


# ---------------------------------------------------------------- where the look writes

@pytest.mark.server
@pytest.mark.parametrize("inside", [False, True], ids=["elsewhere", "in-the-repo"])
def test_the_look_writes_only_in_its_own_work_folder(samples: Any, lookers: Any, inside: bool, tmp_path: Path) -> None:
    """The repo's `poisson.toml` is a name for a file kept in another place."""
    sample = samples()
    there = sample.folder / "config" / "setup.toml" if inside else tmp_path / "kept" / "setup.toml"
    there.parent.mkdir(parents=True)
    there.write_text(SETUP, encoding="utf-8")
    os.symlink(there, sample.folder / "poisson.toml")
    kd_repo.git(sample.folder, "add", "-A")
    kd_repo.git(sample.folder, "commit", "-q", "-m", "a setup kept in another place")
    looker = lookers(home=sample.home)
    before, kept = before_and_after(sample), s.snapshot(there.parent)
    done = looker.run(".", cwd=sample.folder)
    assert done.code == 0, done.text[-1500:]
    assert s.moved(kept, s.snapshot(there.parent)) == [], "a file outside the work folder was written"
    same_repo(sample, before)
    looked(done.out)
    assert said_which(done.out) == [OWN if inside else NOT_READ]
