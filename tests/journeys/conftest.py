"""The journeys' tests (JN.1 to JN.60; README.md).

Each journey is run once a test session, start to finish, the first time a test reads it, on a
machine of its own (`jn_machine.Machine`); its tests then hold what each step saw. Journeys C, D and
F start from the snapshots journey A made, so they run after it.

Nothing is run at collection or in a fixture's setup: a journey that cannot be run (no folder of
wheels, no build of the lab) is each of its tests' own plain failure, with the one reason.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "waits(what): red on this tree until the build `what` names exists (README.md)")
    for letter in "ABCDF":
        config.addinivalue_line("markers", f"journey_{letter.lower()}: journey {letter}'s own tests")
    config.addinivalue_line("markers", "every: what every journey holds (JN.1 to JN.9, JN.58, JN.59)")


class Journeys:
    """Each journey's run, made once and kept."""

    def __init__(self, base: Path) -> None:
        self.base = base
        self.snapshots = base / "snapshots"
        self.made: dict[str, Any] = {}
        self.failed: dict[str, str] = {}
        self._wheel: Path | None = None

    def wheel(self) -> Path:
        import jn_machine as m

        if self._wheel is None:
            self._wheel = m.lab_wheel(self.base / "lab-wheel")
        return self._wheel

    def _once(self, letter: str, make: Callable[[], Any]) -> Any:
        import jn_machine as m

        if letter in self.failed:
            pytest.fail(self.failed[letter], pytrace=False)
        if letter not in self.made:
            try:
                self.made[letter] = make()
            except m.NoBuild as why:
                self.failed[letter] = f"journey {letter} could not be run: {why}"
                pytest.fail(self.failed[letter], pytrace=False)
        return self.made[letter]

    def machine(self, name: str, *, fresh_root: bool = True, ollama: bool = False) -> Any:
        import jn_machine as m

        root = self.base / name
        if fresh_root and root.exists():
            m.remove_machine(root)
        return m.Machine(root, self.wheel(), name=name, ollama=ollama)

    def restored(self, name: str, snapshot: str) -> Any:
        """A fresh machine at the path journey A's ran at, holding the home and folder of
        `snapshot`: the paths in the lab's home name that folder, so it is laid back where it
        was made. Git's index holds each file's times, which a copy does not keep: git is asked
        the status of each repo laid, so it looks at the files again and one a person did not
        edit does not read as changed."""
        self.a()
        machine = self.machine("m")
        source = self.snapshots / snapshot
        for part in ("home", "here"):
            target = machine.root / part
            keep = {p.name for p in target.iterdir()} if part == "home" else set()
            for item in (source / part).iterdir():
                dest = target / item.name
                if dest.exists():
                    shutil.rmtree(dest) if dest.is_dir() and not dest.is_symlink() else dest.unlink()
                if item.is_dir() and not item.is_symlink():
                    shutil.copytree(item, dest, symlinks=True)
                else:
                    shutil.copy2(item, dest, follow_symlinks=False)
            del keep
        for repo in (machine.root / "here").glob("*/.git"):
            subprocess.run(["git", "status"], cwd=repo.parent, check=True, capture_output=True, timeout=60)
        return machine

    def a(self) -> Any:
        def make() -> Any:
            import jn_a

            return jn_a.JourneyA(self.machine("m", ollama=True), self.snapshots, model_root=self.base / "a-second").run()

        return self._once("A", make)

    def b(self) -> Any:
        def make() -> Any:
            import jn_b

            return jn_b.JourneyB(self.machine("b"), self.machine("b2")).run()

        return self._once("B", make)

    def c(self) -> Any:
        def make() -> Any:
            import jn_c

            return jn_c.JourneyC(self.restored("c", "S2")).run()

        return self._once("C", make)

    def d(self) -> Any:
        def make() -> Any:
            import jn_d

            return jn_d.JourneyD(self.restored("d", "S3")).run()

        return self._once("D", make)

    def f(self) -> Any:
        def make() -> Any:
            import jn_f

            return jn_f.JourneyF(self.restored("f", "S2")).run()

        return self._once("F", make)

    def all(self) -> list[Any]:
        return [self.a(), self.b(), self.c(), self.d(), self.f()]


@pytest.fixture(scope="session")
def journeys(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Journeys]:
    base = tmp_path_factory.mktemp("jn")
    yield Journeys(base)
