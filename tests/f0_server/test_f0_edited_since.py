"""Which files are said to have changed since a change was measured.

A comparison keeps the edit it measured: the text of each file that git tracked and that differed
from the baseline's commit. A new file that git did not track yet ran with the folder and is not in
that edit. So a file is named only where both sides are known: a path that the lab cannot know
about is left out, though the folder has moved on.

Real checkouts, and the server's own readers.
"""

from __future__ import annotations

import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

DESK, NEW = "prompts/desk.md", "prompts/new.md"


class Checkout:
    """A system's folder in a checkout with one commit, the baseline's. `measured` keeps what a run
    of the folder as it stands would, and `since` asks which files changed after it."""

    def __init__(self, top: Path, sub: str = "") -> None:
        self.top, self.folder = top, top / sub
        for name, text in ((DESK, "a\nb\n"), ("agent.py", "x = 1\n"), ("README.md", "hello\n"), ("poisson.toml", "v = 1\n")):
            self.write(name, text)
        self.git("init", "-q", "-b", "main")
        self.commit()
        self.before = {"sha": self.git("rev-parse", "HEAD").strip()}

    def git(self, *args: str) -> str:
        who = ["-c", "user.name=a", "-c", "user.email=a@example.com", "-c", "commit.gpgsign=false"]
        return subprocess.run(["git", *who, *args], cwd=self.top, check=True, capture_output=True, text=True).stdout

    def write(self, name: str, text: str) -> None:
        (self.folder / name).parent.mkdir(parents=True, exist_ok=True)
        (self.folder / name).write_text(text, encoding="utf-8")

    def commit(self) -> None:
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "as it stands")

    def measured(self) -> None:
        from poisson_labs.runs import _identity as identities
        from poisson_labs.server import _edits as edits
        from poisson_labs.server import _tools as tools

        self.run = {"commit": tools.commit(self.folder), "tree": tools.tree_digest(self.folder), "repeats": {"refund": 1},
                    "setup_sha256": identities.file_digest(self.folder / "poisson.toml")}
        self.edit = edits.taken(self.folder, self.before, None, tools.changed_files(self.folder), ())

    def since(self) -> list[str]:
        from poisson_labs.server import _edits as edits

        return edits.since(self.folder, self.run, self.before, self.edit)


Step = Callable[[Checkout], object]


def steps(*each: Step) -> Step:
    return lambda made: [one(made) for one in each]


def write(name: str, text: str) -> Step:
    return lambda made: made.write(name, text)


def add(made: Checkout) -> object:
    return made.git("add", "-A")


def nothing(made: Checkout) -> None:
    """The folder is as it was measured."""


edit, new, commit = write(DESK, "a\nB\n"), write(NEW, "n\n"), Checkout.commit

#: What was done before the change was measured, what was done after it, and the files named.
CASES: dict[str, tuple[Step, Step, list[str]]] = {
    "nothing was done": (edit, nothing, []),
    "another file edited": (edit, write("README.md", "good day\n"), ["README.md"]),
    "the edit edited again": (edit, write(DESK, "a\nC\n"), [DESK]),
    "the edit undone": (edit, lambda made: made.git("checkout", "."), [DESK]),
    "a file deleted": (edit, lambda made: (made.folder / "agent.py").unlink(), ["agent.py"]),
    "committed as it was": (edit, commit, []),
    # A new file ran with the folder, and is in no edit.
    "a new file, committed as it was": (steps(edit, new), commit, []),
    "a new file, added as it was": (steps(edit, new), add, []),
    "a new file, committed with an edit of another": (steps(edit, new), steps(write("agent.py", "x = 2\n"), commit), ["agent.py"]),
    "a new file, edited and committed": (steps(edit, new), steps(write(NEW, "m\n"), commit), []),
    "a file made after it, and added": (edit, steps(new, add), []),
    # A new file that git tracked is in the edit, as any other.
    "an added file, edited": (steps(edit, new, add), write(NEW, "m\n"), [NEW]),
    "an added file, committed as it was": (steps(edit, new, add), commit, []),
    "an added file, taken out of git and left there": (steps(edit, new, add), lambda made: made.git("reset", "-q"), []),
    # A file that git was told to stop tracking is deleted to git, and ran all the same.
    "a file taken out of git and left there": (edit, lambda made: made.git("rm", "-q", "--cached", str(made.folder / "agent.py")), []),
    "a file taken out of git before, and added again": (steps(edit, lambda made: made.git("rm", "-q", "--cached", str(made.folder / "agent.py"))), add, []),
    "an added file, deleted": (steps(edit, new, add), lambda made: (made.folder / NEW).unlink(), [NEW]),
}


@pytest.mark.parametrize("sub", ["", "agents/desk"], ids=["the checkout's top", "a folder in it"])
@pytest.mark.parametrize("case", CASES)
def test_only_a_file_known_to_differ_is_named(tmp_path: Path, case: str, sub: str) -> None:
    before, after, named = CASES[case]
    made = Checkout(tmp_path, sub)
    before(made)
    made.measured()
    after(made)
    assert made.since() == [f"{sub}/{name}" if sub else name for name in named]


def test_a_name_that_git_would_read_as_a_pattern_is_that_name(tmp_path: Path) -> None:
    made = Checkout(tmp_path)
    steps(write("prompts/[a].md", "n\n"), write("prompts/a.md", "n\n"), lambda one: one.git("add", "prompts/[[]a].md"))(made)
    made.measured()
    made.git("reset", "-q")
    assert made.since() == []
    (made.folder / "prompts/[a].md").unlink()
    assert made.since() == ["prompts/[a].md"]
