"""When a run's list of files can be trusted, and what follows when it cannot: children, threads and
time limits (AV.78), the harness's word on each row (AV.79), a long list (AV.80), saved bytecode
(AV.116), and all three jobs (AV.76, AV.88).
"""

from __future__ import annotations

import os
import py_compile
from pathlib import Path
from typing import Any

import f21_repos as repos
import f21_rules as rules
import pytest
from f21_repos import CODE, NOBODYS, PROMPT, put
from f21_world import World, kept, none_for, said

LIMIT = 6.0                                          # seconds a conversation may take, in a child of its own


def whole(world: World, code: Any = CODE) -> dict[str, Any]:
    assert world.desk is not None
    return rules.expected(world.top, world.desk.doc, code, (PROMPT,))


# ---------------------------------------------------------------- children, threads and time limits


def test_av_78_a_child_ended_at_its_time_limit(worlds: Any) -> None:
    """AV.78 and AV.79: a file read by a conversation that is then ended at its time limit is seen,
    and no process that starts later takes it off the list. Without such a file, that
    conversation gives no row back and the run keeps its version."""
    world = worlds(steps={"hangs": f"read {NOBODYS}; hang", "stops": "hang", "one": "say ok", "two": "say ok"})
    world.script(limit=LIMIT)
    seen, unseen = world.smoke("hangs", "one", "two"), world.smoke("stops", "one", "two")
    for record in (seen, unseen):
        rows = world.stored(record["prove"]["run_id"])
        assert [bool(row["error"]) for row in rows] == [True, False, False], "the first conversation was not ended at its limit"
    assert said(seen) == none_for("files_not_named", NOBODYS)
    assert kept(world, unseen)["identity"] == whole(world)


def test_av_78_two_threads_open_one_file(worlds: Any) -> None:
    """AV.78: of two threads that open one file at once, neither has its bytes before a line of the
    file is written."""
    world = worlds(steps={"one": "threads notes/both.txt", "two": "say ok"}, files={"notes/both.txt": "Both.\n"})
    kept(world, world.smoke("two"))
    record = world.smoke("one")
    (threads,) = world.saw("threads")
    assert [one["bytes"] for one in threads["got"]] == [6, 6]
    assert all(one["written"] for one in threads["got"]), f"a thread had the file before a line of it was written: {threads['got']}"
    assert said(record) == none_for("files_not_named", "notes/both.txt")


# ---------------------------------------------------------------- the word on each row


def test_av_79_one_row_without_the_word(worlds: Any) -> None:
    """AV.79: each row says that its process's list of files is whole. One that came back without the
    word leaves the run with no version, and so does a run no row of which came back."""
    world = worlds()
    record = world.smoke("one", "two")
    kept(world, record)
    assert [row["meta"]["lab"]["files_seen"] for row in world.stored(record["prove"]["run_id"])] == [True, True]
    world.script(unmarked=["two"])
    assert said(world.smoke("one", "two")) == none_for("files_not_read")
    world.script(lost=True)
    _, job = world.run(kind="smoke", scenarios=["one", "two"])
    (lost,) = world.job_file(job["name"])["runs"]
    assert (lost["agent_version"], lost["not_versioned"]) == (None, "files_not_read")


def test_av_79_a_line_that_could_not_be_written(worlds: Any) -> None:
    """AV.79: a line that could not be written leaves the list not whole, though the lines before it
    were."""
    world = worlds(steps={"one": "say ok", "two": "read desk/table.csv; full desk/other.csv"},
                   files={"desk/table.csv": "a,b\n", "desk/other.csv": "c,d\n"})
    kept(world, world.smoke("one"))
    record = world.smoke("two")
    assert {line["path"]: line["bytes"] for line in world.saw("read")} == {"desk/table.csv": 4, "desk/other.csv": 4}
    assert said(record) == none_for("files_not_read")


def _loaded_early(world: World, out: Path) -> Path:
    """A `sitecustomize` of the checkout's own, found through `PYTHONPATH`: Python loads it first."""
    put(world.top, "desk/early/sitecustomize.py", "EARLY = True\n")
    world.desk.commit()
    return world.top / "desk" / "early"


def _refused(world: World, out: Path) -> Path:
    """A hook that is there first and lets no other one in. Python says nothing of it."""
    put(out, "sitecustomize.py", "import sys\n\n\ndef only_me(event, args):\n    if event == 'sys.addaudithook':\n"
                                 "        raise RuntimeError('no other hook')\n\n\nsys.addaudithook(only_me)\n")
    return out


def _entry_from_elsewhere(world: World, out: Path) -> Path:
    """The entry's module, imported from a copy outside the repository before the lab begins."""
    for name in CODE:
        put(out, name, repos.FILES[name])
    put(out, "sitecustomize.py", "import desk.app\n")
    return out


@pytest.mark.parametrize("before", [_loaded_early, _refused, _entry_from_elsewhere],
                         ids=["a file of the checkout loaded first", "a hook that was refused", "the entry from another folder"])
def test_av_79_what_was_there_before_the_hook(worlds: Any, tmp_path: Path, before: Any) -> None:
    """AV.79: the list is not whole when a file of the checkout was loaded before the hook was on,
    when a hook already there refused it, or when the entry came from a file the version does not
    cover."""
    world = worlds()
    kept(world, world.smoke())
    world.python = [before(world, tmp_path / "outside")]
    world.put_prove()
    record = world.smoke()
    assert world.saw("ran"), "the agent never ran"
    assert said(record) == none_for("files_not_read")


# ---------------------------------------------------------------- the list a run's record holds


@pytest.mark.parametrize("place", ["", "apps/desk"], ids=["at the top", "in a folder"])
def test_av_80_a_long_list(worlds: Any, place: str) -> None:
    """AV.80 and AV.115: the record names at most 20 files, sorted, each from the repository's top, and
    says how many there were. None is a path of the disk."""
    names = [f"notes/n{n:02}.txt" for n in range(25)]
    world = worlds(place=place, steps={"one": "; ".join(f"read {name}" for name in reversed(names))}, files={name: "x\n" for name in names})
    record = world.smoke()
    paths = [world.desk.path(name) for name in names]
    assert said(record) == (None, "files_not_named", {"count": 25, "first": paths[:20]})
    entry = world.entry(record)
    assert entry["not_versioned_files"] == record["not_versioned_files"]


# ---------------------------------------------------------------- saved bytecode


def _saved_bytecode(folder: Path) -> set[str]:
    return {path.relative_to(folder).as_posix() for path in folder.rglob("*.pyc")}


def test_av_116_the_source_runs_and_not_old_bytecode(worlds: Any) -> None:
    """AV.116: with bytecode in the checkout that is older than its source and has its time and size,
    a run runs the source. It leaves no bytecode in the checkout, and none in the job's folder."""
    world = worlds(saves=True)
    words, now = world.top / "desk/words.py", repos.FILES["desk/words.py"]
    then = now.replace("hello", "stale")
    assert len(then) == len(now) and then != now
    words.write_text(then)
    os.utime(words, (1_700_000_000, 1_700_000_000))
    py_compile.compile(str(words), doraise=True)
    words.write_text(now)
    os.utime(words, (1_700_000_000, 1_700_000_000))
    before = _saved_bytecode(world.top)
    assert before, "no old bytecode was laid"
    first = world.full_run(["one"])
    job = world.job_of("compare", arm={"kind": "ref", "ref": world.desk.head()}, scenarios=["one"])
    assert [line["words"] for line in world.saw("ran")] == ["hello", "hello"], "old bytecode was run"
    assert _saved_bytecode(world.top) == before, "a run left bytecode in the checkout"
    assert _saved_bytecode(world.home / "jobs") == set(), "a run left bytecode in its job's folder"
    for record in (first, world.records(job["name"])[-1]):
        assert kept(world, record)["identity"] == whole(world)


# ---------------------------------------------------------------- all three jobs


def test_av_76_each_job_sees_the_files_its_agent_used(worlds: Any) -> None:
    """AV.76 and AV.88: a file nobody named costs a run its version in each of the three jobs that write
    runs, on a commit's copy as on the folder."""
    world = worlds(steps={"one": f"read {NOBODYS}; say no", "two": "say ok"})
    kept(world, world.smoke("two"))
    first = world.full_run(["one"])
    old = world.desk.head()
    jobs = [world.job_of("compare", arm={"kind": "ref", "ref": old}, scenarios=["one"]),
            world.job_of("fix", failing_from=first["name"], base=old, max_mde="0.10"),
            world.job_of("experiment", arms={"a": {"kind": "ref", "ref": old}, "b": {"kind": "working_tree"}}, scenarios=["one"], max_mde="0.10")]
    records = [first, *(record for job in jobs for record in world.records(job["name"]))]
    assert len(records) == 6
    for record in records:
        assert said(record) == none_for("files_not_named", NOBODYS), record["name"]
