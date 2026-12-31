"""What `poisson look` says is about the person's folder: the system has the folder's own name, the
file the look wrote is in no change, and a plan with no size and no price is not said to be made.
"""

from __future__ import annotations

from typing import Any

import pytest

import kd_look as lk
import kd_repo
import kd_support as s
from test_kd_look import before_and_after, f7_words, held_look, looked, same_repo, sentence_lines

samples, lookers = lk.make_fixtures()

NO_PLAN = "No plan was made: nothing has been measured here, so the size and the price are not known."
NOTHING_RUNS_YET = "Nothing runs from a look. To run it, install and set up: the plan is built on the file you accept."
OWN_TABLES = "This change edits poisson.toml's own map tables."


# ---------------------------------------------------------------- the name

@pytest.mark.server
@pytest.mark.parametrize("name, slug", [("shop-agent", "shop-agent"), ("My Shop_Agent", "my-shop-agent"), ("copy", "copy")])
@pytest.mark.parametrize("checkout", [True, False], ids=["repo", "no-checkout"])
def test_the_map_has_the_folders_own_name(samples: Any, lookers: Any, name: str, slug: str, checkout: bool) -> None:
    sample = samples(name=name, checkout=checkout)
    done = lookers(home=sample.home).run(".", cwd=sample.folder)
    assert done.code == 0, done.text[-1500:]
    rows = sentence_lines(looked(done.out)["system map"])
    assert f"agent     {slug}" in rows and any(row.startswith(f"{slug}:agent/app.py:") for row in rows), rows
    assert s.lab("poisson_labs.setup").propose(str(sample.folder))["system"] == slug, "init gives it another name"
    assert (name == "copy") or not [line for line in done.out.splitlines() if "copy:" in line or line.endswith(" copy")]


@pytest.mark.server
def test_a_folder_named_by_a_file_that_does_not_load_keeps_that_name(samples: Any, lookers: Any) -> None:
    sample = samples()
    sample.write("poisson.toml", '[system]\nname = "order-desk"\n[entry]\nkind = "telepathy"\n')
    done = lookers(home=sample.home).run(".", cwd=sample.folder)
    assert done.code == 0, done.text[-1500:]
    assert "agent     order-desk" in sentence_lines(looked(done.out)["system map"])


# ---------------------------------------------------------------- the look's file is in no change

def change_of(done: Any) -> list[str]:
    assert done.code == 0, done.text[-1500:]
    return sentence_lines(looked(done.out)["downstream of your last change"])


@pytest.mark.server
@pytest.mark.parametrize("edits", [True, False], ids=["edits", "clean"])
def test_the_file_the_look_wrote_is_in_no_change(samples: Any, lookers: Any, edits: bool) -> None:
    sample = samples(edits=edits)
    change = change_of(lookers(home=sample.home).run(".", cwd=sample.folder))
    assert len(change) > 4, change
    assert not [line for line in change if line.startswith(OWN_TABLES) or ":poisson.toml" in line], change


@pytest.mark.server
def test_nor_is_it_in_a_folder_of_a_repo_whatever_the_folders_name(samples: Any, lookers: Any) -> None:
    sample = samples(edits=False)
    at = "services/desk [new]*"
    sample.write(f"{at}/bot/app.py", sample.read("agent/app.py").replace("from agent.tools", "from bot.tools"))
    sample.write(f"{at}/bot/tools.py", sample.read("agent/tools.py"))
    looker = lookers(home=sample.home)
    change = change_of(looker.run(at, cwd=sample.folder))
    assert change[0] == lk.EDITS.format(n=2) and len(change) > 4, change
    assert not [line for line in change if line.startswith(OWN_TABLES) or "/poisson.toml" in line], change


BROKEN = '[system]\nname = "shop-agent"\n[depends.shop-agent]\nkind = "telepathy"\n'


@pytest.mark.server
@pytest.mark.parametrize("theirs", ["committed-before", "last-commit", "edited", "untracked", "removed"])
def test_written_over_a_file_that_does_not_load_only_the_persons_edit_of_it_is_a_change(samples: Any, lookers: Any, theirs: str) -> None:
    """The person's file stays in the change where they changed it, and the look's never is."""
    sample = samples(edits=False)
    looker = lookers(home=sample.home)

    def commit(what: str) -> None:
        kd_repo.git(sample.folder, "add", "-A")
        kd_repo.git(sample.folder, "commit", "-q", "-m", what)

    if theirs != "untracked":
        sample.write("poisson.toml", BROKEN)
        commit("a setup that does not load")
    if theirs != "last-commit":
        sample.write("README.md", "# The shop's agent\n\nMade up, twice.\n")
        commit("the readme")
    if theirs in ("edited", "untracked"):
        sample.write("poisson.toml", BROKEN + "# more\n")
    elif theirs == "removed":
        (sample.folder / "poisson.toml").unlink()
    before = before_and_after(sample)
    change = change_of(looker.run(".", cwd=sample.folder))
    assert any("shop-agent:poisson.toml" in line for line in change) == (theirs != "committed-before"), change
    if theirs in ("edited", "untracked", "removed"):
        assert change[0] == "Your last change: 1 file edited since the last commit."
    assert not [line for line in change if line.startswith(OWN_TABLES)], change
    same_repo(sample, before)


@pytest.mark.server
def test_a_setup_file_git_is_told_to_leave_out_is_in_no_change_of_the_working_tree(samples: Any) -> None:
    """The downstream layer's own answer: its line about the map tables is said of a file git
    lists as changed, and of no other."""
    sample = samples(edits=False)
    (sample.folder / "poisson.toml").write_text(s.lab("poisson_labs.setup").propose(str(sample.folder))["text"], encoding="utf-8")
    listed, _ = f7_words(sample.folder, "HEAD")
    assert [line for line in listed if line.startswith(OWN_TABLES)], "a new setup file is a change"
    with open(sample.folder / ".git" / "info" / "exclude", "a", encoding="utf-8") as handle:
        handle.write("\npoisson.toml\n")
    left_out, _ = f7_words(sample.folder, "HEAD")
    assert len(left_out) > 1 or "Nothing has changed" in left_out[0]
    assert not [line for line in left_out if line.startswith(OWN_TABLES)], left_out


# ---------------------------------------------------------------- the plan

@pytest.mark.server
def test_with_nothing_measured_no_plan_is_said_to_be_made(samples: Any, lookers: Any) -> None:
    """Prove's dry run gives no figure for a baseline nothing has been measured for."""
    sample = samples()
    looker = lookers(home=sample.home)
    looker.script(garbage=True)          # it prints no document the lab can read
    done = looker.run(".", cwd=sample.folder)
    assert done.code == 0, done.text[-1500:]
    assert sentence_lines(looked(done.out)["dry-run plan"]) == [NO_PLAN, NOTHING_RUNS_YET]


@pytest.mark.server
def test_with_a_size_the_plan_is_made_as_before(samples: Any, lookers: Any) -> None:
    sample = samples()
    done = lookers(home=sample.home).run(".", cwd=sample.folder)
    assert done.code == 0, done.text[-1500:]
    lines = sentence_lines(looked(done.out)["dry-run plan"])
    assert lines[0] == lk.PLAN_MADE and lines[-1] == lk.NOTHING_RUNS and NO_PLAN not in lines


@pytest.mark.server
def test_the_copy_is_registered_under_the_folders_name(samples: Any, lookers: Any) -> None:
    sample = samples()
    looker = lookers(home=sample.home)
    child, work = held_look(looker, sample, ".")
    try:
        names = [p.stem for p in (work / "home" / "systems").glob("*.json")]
    finally:
        looker.release()
    assert looker.finish(child).code == 0
    assert names == [kd_repo.NAME]
