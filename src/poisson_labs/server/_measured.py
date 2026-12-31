"""What a run measured, written in one place for every kind of job that keeps a run.

    tree           what the code held beyond its commit as the run started, as a digest
                   (`_tools.tree_digest`); a run of an exported commit holds nothing beyond it
    setup_sha256   the digest of the setup file the run loaded
    pinned_date    the one date its conversations ran on
    repos          where each other repository the setup declares stood: `{commit, tree}` by its
                   name, for each that is here and is a checkout
    rules          the digest of the rules its conversations were scored with (`_scoring.py`), left
                   out for a judge's file that changed while it ran
    repeats        for each conversation asked of the run, by its id, how many repeats finished in
                   its emptiest cell: the cells are every combination of the other axes' values
    agent_version  which agent ran: `{digest, identity, measured_with, declared, at_commit}`, or
                   null with the reason in `not_versioned` and the files behind it in
                   `not_versioned_files`

A sweep, a fix check and an experiment each read `at_start` as a run starts and `at_end` once it
has ended, and write the run with `kept`, which cannot be called without them. The rest of a record is the job's to give.

A record says what is known and leaves out what is not: an earlier version's holds fewer keys,
and a missing key is never read as a match. `stands` is the one rule for whether a kept run is
of the code a folder holds now: it needs the commit, the tree, the setup file and the counts.
"""

from __future__ import annotations

import itertools
import json
import shutil
from collections import Counter
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import Any

from poisson_labs import _first_rule as first_rule
from poisson_labs.runs import _identity as identities
from poisson_labs.runs import _sources as sources

from . import _files as files
from . import _scoring as scoring
from . import _setup as setups
from . import _tools as tools
from . import _wire as wire

#: What a run's record says of what it measured, by its keys, in the order they are served.
KEYS = ("tree", "setup_sha256", "pinned_date", "repos", "repeats")
#: The keys without which a record stands for nothing.
NEEDED = ("tree", "setup_sha256", "repeats")
#: Why a run that began with an agent version ended with none, the first that holds first.
FILES_NOT_READ, FILES_NOT_NAMED, VERSION_CHANGED = identities.FILES_NOT_READ, "files_not_named", "version_changed"
#: The most files a record names behind a reason.
MOST_NAMED = 20
#: The folder in a job's own where one side's run keeps the list of the files its agent opened,
#: and Python's saved bytecode. It is there while the run is.
WATCH = ".watch-"


@dataclass(frozen=True)
class Start:
    """What a run is about to measure, read as it starts: its commit, what the record says of the
    code, the setup file, the date and the other repositories, and which agent it is."""

    commit: dict[str, Any] | None
    said: dict[str, Any]
    version: Version
    #: The rules it is scored with, read again as it ends.
    rules: Callable[[], str | None] = lambda: None


def at_start(folder: Path, setup_file: Path, *, exported: str | None, pinned: str | None, job: Path, side: str, spec: Path,
             export: Path | None = None, model: str | None = None) -> Start:
    """Read what a run is about to measure. `folder` is the system's own, `setup_file` the file
    the run will load, and `exported` the commit its code was exported from (to `export`), or
    `None` when it runs the folder as it stands. The commit and the tree are read together, so
    that the one is never of another moment than the other. `job` is the job's folder and `side`
    the run's in it, `spec` the sweep file the run is started on, and `model` the model its arm
    puts the agent on, as a version writes it (`model_of`)."""
    if exported is not None:
        commit: dict[str, Any] | None = {"sha": exported, "branch": None, "dirty": False}
        tree: str | None = tools.CLEAN
    else:
        commit = tools.commit(folder)
        tree = tools.tree_digest(folder) if commit is not None else None
    rules = partial(scoring.digest, folder, setup_file, commit=exported, export=export if exported is not None else None)
    said = {"rules": rules(), "tree": tree, "setup_sha256": identities.file_digest(setup_file), "pinned_date": pinned, "repos": other_repos(folder),
            "any_answer": any_answer(setup_file) or None}
    version = Version.at_start(folder, setup_file, commit=commit, export=export if exported is not None else None, model=model, spec=spec,
                               watch=job / f"{WATCH}{side}")
    return Start(commit, {key: value for key, value in said.items() if value is not None}, version, rules)


def any_answer(setup_file: Path) -> bool:
    """Whether the setup file's only rule for an answer is the start that takes any answer at all."""
    try:
        return first_rule.any_answer(setups.Setup(setup_file.read_bytes()).table)
    except OSError:
        return False


def other_repos(folder: Path) -> dict[str, Any] | None:
    """Where each other repository the setup declares stands, by its name, as the registration
    says where it is. One that is not on this machine, or is no checkout with a commit, is not
    named. `None` when there is none to name."""
    try:
        record = setups.read_registration(folder)
    except wire.Refuse:
        return None
    out: dict[str, Any] = {}
    for name, where in sorted(((record or {}).get("repos") or {}).items()):
        if name == (record or {}).get("here"):
            continue
        at = Path(where)
        commit = tools.commit(at) if at.is_dir() else None
        if commit is not None:
            out[name] = {"commit": commit, "tree": tools.tree_digest(at, store=tools.store_of(folder))}
    return out or None


# --- which agent runs -----------------------------------------------------------------------------


def checkout_of(folder: Path) -> dict[str, Any]:
    """What a version needs to know of a system's folder beside its files: the name a person
    recorded for the checkout, and where the system's Prove store is."""
    return {"here": setups.checkout_repo(folder), "store": Path(tools.store_of(folder))}


def identity(folder: Path) -> dict[str, Any] | str:
    """The identity document of the folder as it stands, or the one reason it has none: what a
    run started on it now would begin with."""
    return identities.identity(folder, **checkout_of(folder))


def model_of(arm: Mapping[str, Any]) -> str | None:
    """The model an arm puts the agent on, as a version writes it: its name, `local:` and its
    name for one on this machine, or `None` for an arm that leaves the setup's."""
    kind, model = arm.get("kind"), arm.get("model")
    if not model or kind not in ("model", "local"):
        return None
    return f"local:{model}" if kind == "local" else str(model)


def _simulated(spec: Path) -> list[str]:
    """The scenarios a sweep file asks for."""
    from poisson_labs.runs import _spec as specs

    axis = ((specs.read(spec) or {}).get("axes") or {}).get("scenario") or {}
    return [one for one in axis.get("values") or [] if isinstance(one, str)]


@dataclass(frozen=True)
class Version:
    """Which agent a run started on, and the watch on the files that agent opens. Nothing that
    goes wrong here stops a run: the run then has no version, and says why. With a version or
    without, a run in a git checkout leaves no saved bytecode in it."""

    reading: identities.Reading
    #: Whether the run's commit, read by itself, is this same version.
    at_commit: bool = False
    setup_file: Path = Path()
    #: The job's folder for the run's list of files and its bytecode, `None` for a run that has
    #: neither: its code is in no git checkout.
    watch: Path | None = None
    #: The top of the code the run is given, and the person's checkout.
    top: Path = Path()
    checkout: identities.Checkout | None = None

    @classmethod
    def at_start(cls, folder: Path, setup_file: Path, *, commit: Mapping[str, Any] | None, export: Path | None, model: str | None,
                 spec: Path, watch: Path) -> Version:
        checkout, reading, home = None, identities.Reading(reason=FILES_NOT_READ), False
        try:
            checkout = identities.Checkout.of(folder)
            known = checkout_of(folder)
            source = None if export is None or commit is None else identities.Export(commit["sha"], export)
            reading = identities.read(checkout, source=source, setup_file=setup_file, model=model, scenarios=_simulated(spec), **known)
            if checkout is not None and commit is not None and reading.document is not None:
                home = identities.is_home(reading, checkout, commit["sha"], model=model, **known)
        except Exception:  # noqa: BLE001 - whatever stops the reading, the run goes on
            reading = identities.Reading(reason=FILES_NOT_READ)
        try:
            mine = checkout.top if checkout is not None else sources.repository_above(folder)
            if mine is None:
                return cls(reading)
            shutil.rmtree(watch, ignore_errors=True)
            (watch / "bytecode").mkdir(mode=0o700, parents=True)
            (watch / "files").touch(mode=0o600)
            return cls(reading, home, setup_file, watch, mine if export is None else export, checkout)
        except Exception:  # noqa: BLE001 - and so it does with no folder to watch from
            return cls(identities.Reading(reason=FILES_NOT_READ))

    def environ(self) -> dict[str, str]:
        """What the agent's process is told of the watch (`harness/seen.py`): where its bytecode goes,
        and, for a run with a version to lose, the list its files are written to."""
        if self.watch is None:
            return {}
        told = {"POISSON_LABS_FILES_TOP": self.top, "POISSON_LABS_FILES_BYTECODE": self.watch / "bytecode"}
        if self.reading.document is not None:
            told["POISSON_LABS_FILES"] = self.watch / "files"
        if self.checkout is not None and self.top != self.checkout.top:
            told["POISSON_LABS_FILES_ELSEWHERE"] = self.checkout.top
        if self.checkout is not None and self.checkout.place:
            told["POISSON_LABS_FILES_PLACE"] = self.checkout.place
        return {name: str(value) for name, value in told.items()}

    def at_end(self, rows: list[Mapping[str, Any]] | None) -> dict[str, Any]:
        """What the run's record says of its agent once it has ended, from the files its agent
        opened and a second reading of the ones the version covers."""
        try:
            return self._at_end(rows)
        except Exception:  # noqa: BLE001 - a run that ran is kept, whatever is not known of it
            return _none(FILES_NOT_READ)
        finally:
            if self.watch is not None:
                shutil.rmtree(self.watch, ignore_errors=True)

    def _at_end(self, rows: list[Mapping[str, Any]] | None) -> dict[str, Any]:
        held = self.reading
        if held.document is None:
            return _none(str(held.reason))
        opened = self._opened(rows)
        if opened is None:
            return _none(FILES_NOT_READ)
        unnamed = sorted({path for name in opened for path in held.as_listed(name) if not held.accounted(path)})
        if unnamed:
            return _none(FILES_NOT_NAMED, unnamed)
        changed = held.changed(self.setup_file)
        if changed:
            return _none(VERSION_CHANGED, changed)
        return {"agent_version": {"digest": identities.digest(held.document), "identity": held.document, "measured_with": held.measured_with(),
                                  "declared": dict(held.declared), "at_commit": self.at_commit},
                "not_versioned": None, "not_versioned_files": None}

    def _opened(self, rows: list[Mapping[str, Any]] | None) -> set[str] | None:
        """The files of the code the run's processes opened, or `None` when that is not known: a
        conversation came back without the word that its list is whole, or none came back; a
        process took the run's list away, as one does that has no whole list of its own; a file was
        loaded before the watch was on; the entry came from a file the version does not
        cover; or a run of a commit's copy used the person's own files."""
        labs = [meta["lab"] for meta in (row.get("meta") for row in rows or []) if isinstance(meta, Mapping) and isinstance(meta.get("lab"), Mapping)]
        if not labs or not all(lab.get("files_seen") is True for lab in labs):
            return None
        said: dict[str, set[str]] = {"read": set(), "early": set(), "entry": set(), "elsewhere": set()}
        try:
            lines = set((self.watch or Path()).joinpath("files").read_bytes().splitlines())
        except FileNotFoundError:
            return None
        for line in lines:                      # each process writes its own, and most are alike
            (word, value), = json.loads(line).items()
            if word not in said:
                return None
            said[word].add(value)
        if any(self.reading.as_listed(path) for path in said["early"]):
            return None
        if not said["entry"] or not all(any(map(self.reading.covers, self.reading.as_listed(path))) for path in said["entry"]):
            return None
        if said["elsewhere"] and self.checkout is not None and identities.lists_any(self.checkout, self.reading, said["elsewhere"]):
            return None
        return said["read"]


def _none(reason: str, paths: list[str] | None = None) -> dict[str, Any]:
    """A run's entry with no version, for one reason. A name that is no text is written as near to
    it as text can be."""
    first = [path.encode("utf-8", "surrogateescape").decode("utf-8", "replace") for path in (paths or [])[:MOST_NAMED]]
    return {"agent_version": None, "not_versioned": reason, "not_versioned_files": {"count": len(paths), "first": first} if paths else None}


def tidy(job: Path) -> None:
    """Remove what a job's runs left in its folder that is no record of them: a watch, for a job
    that ended before its run was kept, and Python's bytecode of the rollout file Prove loaded."""
    for left in (*job.glob(f"{WATCH}*"), *job.glob("spec*/__pycache__")):
        shutil.rmtree(left, ignore_errors=True)


# --- the record -----------------------------------------------------------------------------------


@dataclass(frozen=True)
class End:
    """What a run measured, read as it started and again as it ended."""

    commit: dict[str, Any] | None
    said: dict[str, Any]


def at_end(start: Start, rows: Iterable[Mapping[str, Any]] | None, spec: Path) -> End:
    """Read what a finished run measured, once its processes have ended. `rows` are the run's
    conversations as Prove's reader gave them, `None` when it could not, and `spec` the sweep file
    the run was started on. The agent's files are read again, so no lock is held for it."""
    held = None if rows is None else list(rows)
    counts = repeats(held, spec)
    said = {key: value for key, value in start.said.items() if key != "rules" or value == start.rules()}
    return End(start.commit, {**said, **({} if counts is None else {"repeats": counts}), **start.version.at_end(held)})


def kept(end: End, *, name: str, role: str, prove_run: str, core_sha256: str | None, arm: Any, spent_usd: str | None) -> dict[str, Any]:
    """One finished run as its job keeps it."""
    return {"name": name, "role": role, "prove_run": prove_run, "commit": end.commit, "core_sha256": core_sha256, "arm": arm,
            "spent_usd": spent_usd, **end.said}


def repeats(rows: Iterable[Mapping[str, Any]] | None, spec: Path) -> dict[str, int] | None:
    """How many repeats of each conversation finished in every cell: the count of its emptiest
    one. A conversation with one empty cell has finished none, however many rows it has.
    `None` when the rows or the sweep file cannot be read."""
    from poisson_labs.runs import _spec as specs

    asked = specs.read(spec)
    axes = asked.get("axes") if asked is not None else None
    if rows is None or not isinstance(axes, dict) or "scenario" not in axes:
        return None
    others = {name: [_cell(value) for value in axis["values"]] for name, axis in axes.items() if name != "scenario"}
    held: Counter[tuple[str, ...]] = Counter()
    for row in rows:
        config = row.get("config")
        if isinstance(config, Mapping):
            held[(_cell(config.get("scenario")), *(_cell(config.get(name)) for name in others))] += 1
    cells = list(itertools.product(*others.values()))
    return {one: min((held[(_cell(one), *cell)] for cell in cells), default=0) for one in axes["scenario"]["values"]}


def _cell(value: Any) -> str:
    """An axis value as text, the same for one value however it was read: `1` and `1.0` are one
    number, and `true` is not `1`."""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return json.dumps(value, sort_keys=True, default=str)


def stands(run: Any, folder: Path) -> bool:
    """Whether a kept run is of the code the folder holds now: the same commit, nothing else
    beyond it, and the same setup file. A run that lacks any of `NEEDED` stands for nothing, and
    so does one asked about where git cannot say what the folder holds."""
    then = run.get("commit") if isinstance(run, dict) else None
    if not isinstance(then, dict) or not all(run.get(key) for key in NEEDED):
        return False
    now = tools.commit(folder)
    return (now is not None and now["sha"] == then.get("sha") and identities.file_digest(folder / files.SETUP_NAME) == run["setup_sha256"]
            and tools.tree_digest(folder) == run["tree"])
