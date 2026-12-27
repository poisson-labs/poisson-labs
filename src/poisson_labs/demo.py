"""The keyless demo: an agent that ships with the lab as recorded replies, so a person can run
a baseline and a comparison with no key and no model call.

The demo is the package `poisson_labs_demo`, installed beside the lab. It holds the agent's
repo (`repo/`), one change to it (`change/`), and each side's tapes (`tapes/base`,
`tapes/change`), with a manifest that says what is there (`demo.json`). Nothing here imports
that package or fetches anything: its files are read where they are installed, and never
written.

- `installed()` finds the demo. `lay()` copies its repo into a new folder, makes the folder a
  git checkout with one commit, and writes the record that makes it a demo system.
- `of(folder)` says whether a folder is a demo system: its record names the installed demo and
  its version. `side_of` says which side's tapes its tree can be replayed on, by the tree alone.
- `other_version(folder)` says whether a folder was laid by a version of the demo that is not the
  one installed: no reply is left to play in it, and `held(plan, folder)` is what a plan made
  there is answered as.
- `after_baseline()` makes the demo's one edit when its first baseline is done and the tree is
  clean. It is the only place the lab writes a source file, and only in a folder `lay()` made.

Git is run with none of the person's settings: no global or system configuration, no signing,
no hook, no template and no file-system monitor.
"""

from __future__ import annotations

import importlib
import importlib.machinery
import importlib.metadata
import json
import os
import re
import shlex
import shutil
import subprocess
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from poisson_labs import _git as gits
from poisson_labs import _tools as tools

PACKAGE = "poisson_labs_demo"
DISTRIBUTION = "poisson-labs-demo"
MANIFEST_SCHEMA = "poisson.demo/1"
RECORD_SCHEMA = "poisson.lab.demo/1"
RECORD = (".poisson", "lab", "demo.json")
SETUP_NAME = "poisson.toml"
SIDES = ("base", "change")
TAPE_SUFFIX = ".jsonl.gz"

EDITED = ("The demo's recorded replies cover its own two versions. To measure your edit, set a key for the system's model and run it "
          "live, or undo the edit.")
MADE_EDIT = "The demo has now made one edit for you to measure: {label}, in {file}."
EDIT_NOT_MADE = "The demo's one edit was not made: the folder holds changes of your own."
NOT_MADE = EDIT_NOT_MADE + " To make it yourself: {command}"
NO_GIT = "Laying the demo down needs git, and git was not found on this machine. Nothing was written."
TAKEN = ("{folder} is already there and is not this demo, so nothing was written. Run the chat somewhere else, or use a folder of "
         "your own with poisson --dir FOLDER.")
#: What a plan says in a folder another version of the demo laid. It is said in the chat, at a
#: terminal, on the page and by the coding agent's tool, so it is true wherever the person is.
WAS_THE_DEMO = ("This was the demo, and its recorded replies are not on this machine any more. For a fresh demo, which is free, run "
                "`poisson demo`. To run this agent live as your own instead, delete .poisson/lab/demo.json in its folder: each run then "
                "calls a model and costs money, and asks you before it starts.")
FRESH_COMMAND = "poisson demo"
NOT_LAID_AGAIN = ("The demo is already on this machine, laid down by {which} version of it, so nothing was written. `poisson demo` says "
                  "where it is and how to get a fresh one, which is free. Or use a folder of your own with poisson --dir FOLDER.")
NOT_LAID = "The demo could not be laid down in {folder}. Nothing was left there."

#: The author of the demo's one commit, the same on every machine.
AUTHOR = {"GIT_AUTHOR_NAME": "Poisson Labs", "GIT_AUTHOR_EMAIL": "demo@example.invalid",
          "GIT_COMMITTER_NAME": "Poisson Labs", "GIT_COMMITTER_EMAIL": "demo@example.invalid"}
#: Files a run leaves in the folder, which are no part of the demo's repo.
COMPILED = "__pycache__"
LEFT_BY_A_RUN = (COMPILED, ".DS_Store")


class NotLaid(Exception):
    """The demo was not laid down. `reason` is `demo_missing`, `git_missing`, `taken` or
    `failed`; `sentence` says it."""

    def __init__(self, reason: str, sentence: str | None = None) -> None:
        super().__init__(reason)
        self.reason, self.sentence = reason, sentence


@dataclass(frozen=True)
class Installed:
    """The demo as it is installed: where its files are, its version, and its manifest."""

    root: Path
    version: str
    manifest: Mapping[str, Any]

    @property
    def system(self) -> str:
        return str(self.manifest["system"])

    @property
    def repo(self) -> Path:
        return self.root / "repo"

    @property
    def patch(self) -> Path:
        found = sorted((self.root / "change").glob("*.patch"))
        return found[0] if found else self.root / "change" / "change.patch"

    @property
    def label(self) -> str:
        return str(self.manifest["change"]["label"])

    @property
    def file(self) -> str:
        return str(self.manifest["change"]["file"])

    @property
    def replicates(self) -> int | None:
        held = self.manifest.get("replicates")
        return held if isinstance(held, int) and not isinstance(held, bool) else None

    @property
    def smoke(self) -> str | None:
        """The scenario of the one conversation run at setup."""
        smoke = self.manifest.get("smoke")
        scenario = smoke.get("scenario") if isinstance(smoke, Mapping) else None
        return scenario if isinstance(scenario, str) and scenario else None

    @property
    def max_mde(self) -> str | None:
        """The power gate's setting the recording ran under, as its design states it, or `None`
        when the design states none."""
        design = self.manifest.get("design")
        held = design.get("max_mde") if isinstance(design, Mapping) else None
        if isinstance(held, bool) or not isinstance(held, (str, int, float)):
            return None
        text = str(held).strip()
        return text if re.fullmatch(r"[0-9]+(\.[0-9]+)?", text) else None

    def tapes(self, side: str) -> Path:
        return self.root / "tapes" / side

    def salt(self) -> str | None:
        """The salt the baseline's side was recorded on, from its tape manifest."""
        try:
            doc = json.loads((self.tapes("base") / "manifest.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        held = doc.get("run_salt") if isinstance(doc, dict) else None
        return held if isinstance(held, str) and re.fullmatch(r"[0-9A-Za-z_.-]{1,128}", held) else None

    def apply_command(self) -> str:
        return shlex.join(["git", "apply", str(self.patch)])


def _normal(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def installed() -> Installed | None:
    """The demo installed on this machine, or `None`. It is looked for where Python would import
    it from, and it is not imported."""
    try:
        spec = importlib.machinery.PathFinder.find_spec(PACKAGE)
    except (ImportError, ValueError):
        spec = None
    places = list(spec.submodule_search_locations or []) if spec is not None else []
    if not places:
        return None
    root = Path(places[0])
    try:
        manifest = json.loads((root / "demo.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    change = manifest.get("change") if isinstance(manifest, dict) else None
    if not isinstance(manifest, dict) or manifest.get("schema") != MANIFEST_SCHEMA or not isinstance(change, dict):
        return None
    name = manifest.get("system")
    if not isinstance(name, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,62}", name):
        return None
    if not isinstance(change.get("label"), str) or not isinstance(change.get("file"), str) or not (root / "repo").is_dir():
        return None
    version = None
    try:
        for found in importlib.metadata.distributions(path=[str(root.parent)]):
            if _normal(str(found.metadata["Name"] or "")) == DISTRIBUTION:
                version = found.version
                break
    except Exception:  # noqa: BLE001 - metadata that cannot be read names no version
        version = None
    if not isinstance(version, str) or not version:
        return None
    return Installed(root, version, manifest)


# --- the record that makes a folder a demo system -------------------------------------------------


def record_path(folder: Path) -> Path:
    return Path(folder).joinpath(*RECORD)


def record(folder: Path) -> dict[str, Any] | None:
    """A folder's demo record, or `None` when it holds none this version reads."""
    try:
        held = json.loads(record_path(folder).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(held, dict) or held.get("schema") != RECORD_SCHEMA:
        return None
    if not isinstance(held.get("demo"), str) or not isinstance(held.get("version"), str):
        return None
    applied = held.get("change_applied_at")
    return held if applied is None or isinstance(applied, str) else None


def of(folder: Path | None) -> Installed | None:
    """The installed demo a folder is a system of: its record names that demo and its version."""
    if folder is None:
        return None
    held = record(folder)
    if held is None:
        return None
    found = installed()
    if found is None or held["demo"] != found.system or held["version"] != found.version:
        return None
    return found


def other_version(folder: Path | None) -> str | None:
    """How the version of the demo that laid a folder stands to the installed one, `an earlier`,
    `a later` or `another`, or `None` for a folder of the installed demo and for one that is no
    demo's. The folder's own record says it, so it holds for a folder that was renamed, moved or
    edited, and ends when the person deletes the record. With no demo installed every recorded
    folder is another version's."""
    held = record(folder) if folder is not None else None
    if held is None:
        return None
    found = installed()
    if found is None:
        return "another"
    if held["demo"] != found.system or held["version"] == found.version:
        return None
    laid, here = tools.version_key(held["version"]), tools.version_key(found.version)
    if laid is None or here is None or laid == here:
        return "another"
    return "an earlier" if laid < here else "a later"


def held(plan: Any, folder: Path | None) -> Any:
    """A plan as it is answered. In a folder another version of the demo laid, a plan nobody
    started is not ready and says why, with no key, no host and no price: what was a free replay
    never becomes a run that calls a model. A plan that replays the person's own recording is
    played from the lab's home, and stays as it is, as does every plan of any other folder."""
    if not isinstance(plan, dict) or plan.get("job") is not None or isinstance(plan.get("recording"), str) or other_version(folder) is None:
        return plan
    not_ready = {"reason": "no_recording", "sentence": WAS_THE_DEMO, "next": FRESH_COMMAND, "names": None}
    return {**plan, "ready": False, "not_ready": not_ready, "keys": [], "hosts": [], "says": [], "estimate_usd": None}


def _write_record(folder: Path, held: Mapping[str, Any]) -> None:
    path = record_path(folder)
    path.parent.mkdir(parents=True, exist_ok=True)
    document = {"schema": RECORD_SCHEMA, "demo": held["demo"], "version": held["version"], "change_applied_at": held.get("change_applied_at")}
    partial = path.with_name(path.name + ".partial")
    partial.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    os.replace(partial, path)


# --- git, with nothing of the person's configuration ----------------------------------------------


def _git(folder: Path, *args: str) -> subprocess.CompletedProcess[bytes] | None:
    """Run git in a folder the demo made, or `None` when git is not there."""
    program = shutil.which("git")
    if program is None:
        return None
    # git's short environment, which names no repository and no template folder of the
    # person's, with the author and no configuration of theirs.
    more = {**AUTHOR, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
    words = ["-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false", "-c", f"core.hooksPath={os.devnull}",
             "-c", f"user.name={AUTHOR['GIT_AUTHOR_NAME']}", "-c", f"user.email={AUTHOR['GIT_AUTHOR_EMAIL']}", *args]
    try:
        return gits.run(words, cwd=folder, more=more, timeout=120, program=program)
    except (OSError, subprocess.SubprocessError):
        return None


def clean(folder: Path) -> bool:
    """Whether git sees nothing changed and nothing new in the folder."""
    done = _git(folder, "status", "--porcelain", "--untracked-files=all")
    return done is not None and done.returncode == 0 and not done.stdout.strip()


# --- laying it down -------------------------------------------------------------------------------


def lay(where: Path, *, registration: Any) -> tuple[Installed, Path, bool]:
    """Lay the demo down in a new folder named for its system inside `where`, and give the demo,
    the folder and whether it was made now. A folder already there that is this demo is used as
    it is; anything else there is left untouched and refused.

    `registration(folder)` writes the lab's own record of the checkout, once the files are
    there. On any failure nothing is left behind."""
    found = installed()
    if found is None:
        raise NotLaid("demo_missing")
    target = Path(where) / found.system
    if os.path.lexists(target):
        if target.is_dir() and of(target) is not None and (target / SETUP_NAME).is_file():
            return found, target, False
        which = other_version(target)
        if which is not None:
            raise NotLaid("taken", NOT_LAID_AGAIN.format(which=which))
        raise NotLaid("taken", TAKEN.format(folder=found.system))
    if shutil.which("git") is None:
        raise NotLaid("git_missing", NO_GIT)
    if not Path(where).is_dir():
        raise NotLaid("failed", NOT_LAID.format(folder=found.system))
    try:
        shutil.copytree(found.repo, target, ignore=shutil.ignore_patterns(*LEFT_BY_A_RUN, "*.pyc"))
        steps = (("init", "-q", "--template="), ("symbolic-ref", "HEAD", "refs/heads/main"), ("add", "-A"),
                 ("commit", "-q", "--no-verify", "--no-gpg-sign", "-m", "The demo"))
        for step in steps:
            done = _git(target, *step)
            if done is None or done.returncode != 0:
                raise NotLaid("failed", NOT_LAID.format(folder=found.system))
        # What the lab, Prove and Finder keep in the folder is no change of the person's, whatever
        # the repo's own ignore list says.
        exclude = target / ".git" / "info" / "exclude"
        exclude.parent.mkdir(parents=True, exist_ok=True)
        exclude.write_text(".poisson/\nprove-runs/\n.DS_Store\n", encoding="utf-8")
        registration(target)
        _write_record(target, {"demo": found.system, "version": found.version, "change_applied_at": None})
        if not clean(target):
            raise NotLaid("failed", NOT_LAID.format(folder=found.system))
    except NotLaid:
        shutil.rmtree(target, ignore_errors=True)
        raise
    except Exception as error:  # noqa: BLE001 - whatever stopped it, nothing is left behind
        shutil.rmtree(target, ignore_errors=True)
        raise NotLaid("failed", NOT_LAID.format(folder=found.system)) from error
    return found, target, True


# --- which side a tree is ---------------------------------------------------------------------------

_PATCHED: dict[tuple[str, int, int], bytes | None] = {}


def patched(found: Installed) -> bytes | None:
    """The changed file as it reads with the demo's patch applied: git's own answer, worked out
    once on a copy of that one file in a temporary folder that is removed again."""
    try:
        stat = found.patch.stat()
    except OSError:
        return None
    key = (str(found.patch), stat.st_mtime_ns, stat.st_size)
    if key not in _PATCHED:
        made: bytes | None = None
        try:
            with tempfile.TemporaryDirectory(prefix="poisson-demo-") as scratch:
                copy = Path(scratch) / found.file
                copy.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(found.repo / found.file, copy)
                done = _git(Path(scratch), "apply", str(found.patch))
                if done is not None and done.returncode == 0:
                    made = copy.read_bytes()
        except OSError:
            made = None
        if made is None:
            return None             # asked again next time: git may not have been there
        _PATCHED[key] = made
    return _PATCHED[key]


def _repo_files(found: Installed) -> list[str]:
    out = []
    for path in sorted(found.repo.rglob("*")):
        rel = path.relative_to(found.repo)
        if path.is_file() and not any(part in LEFT_BY_A_RUN for part in rel.parts) and path.suffix != ".pyc":
            out.append(rel.as_posix())
    return out


_SIDES: dict[tuple[Any, ...], str | None] = {}


def side_of(folder: Path, found: Installed) -> str | None:
    """The side whose tapes the folder's tree can be replayed on: `base` when every file of the
    demo's repo outside the setup file reads as shipped, `change` when they do with the patch
    applied, and `None` when the tree is neither. Only the files are read, never git's state."""
    names = [name for name in _repo_files(found) if name != SETUP_NAME]
    seen: list[tuple[str, int, int]] = []
    for name in names:
        try:
            stat = (Path(folder) / name).stat()
        except OSError:
            return None
        seen.append((name, stat.st_mtime_ns, stat.st_size))
    key = (str(found.root), found.version, str(folder), tuple(seen))
    if key in _SIDES:
        return _SIDES[key]
    side: str | None = "base"
    try:
        for name in names:
            mine = (Path(folder) / name).read_bytes()
            if mine == (found.repo / name).read_bytes():
                continue
            if name == found.file and mine == patched(found):
                side = "change"
                continue
            side = None
            break
    except OSError:
        side = None
    if len(_SIDES) > 64:
        _SIDES.clear()
    _SIDES[key] = side
    return side


#: What the lab, Prove and git keep at the top of a folder the demo was laid in. Python imports
#: nothing by these names.
KEPT_THERE = (".git", ".poisson", "prove-runs")


def as_laid(folder: Path, found: Installed) -> bool:
    """Whether a folder holds the demo's files and no other: each reads byte for byte as shipped,
    the setup file among them, or with the demo's one edit, and nothing is added, whatever git
    is told to ignore. A link is no file of the demo's. What `KEPT_THERE` names is not looked
    at, nor the compiled files Python keeps in `__pycache__`, which `drop_compiled` removes.

    It says what the files are, and not who put them there: that is the lab's home to say."""
    folder = Path(folder)
    missing = set(_repo_files(found))
    try:
        for at, folders, names in os.walk(folder, onerror=_raise):
            here = Path(at)
            if any((here / name).is_symlink() for name in (*folders, *names)):
                return False
            if here == folder:
                folders[:] = [name for name in folders if name not in KEPT_THERE]
            if here.name == COMPILED and here != folder:
                if folders or any(not name.endswith(".pyc") for name in names):
                    return False
                continue
            for name in names:
                if name == ".DS_Store":
                    continue
                rel = (here / name).relative_to(folder).as_posix()
                if rel not in missing:
                    return False
                mine = (here / name).read_bytes()
                if mine != (found.repo / rel).read_bytes() and not (rel == found.file and mine == patched(found)):
                    return False
                missing.discard(rel)
    except OSError:
        return False
    return not missing


def _raise(error: OSError) -> None:
    raise error


def drop_compiled(folder: Path) -> bool:
    """Remove the compiled files a run left in a folder the demo was laid in, and say whether
    none is left. Python runs one in place of the file beside it when its header names that
    file's time and size, so what it holds cannot be told from the file; the next run makes
    them again."""
    folder = Path(folder)
    try:
        for at, folders, _ in os.walk(folder, onerror=_raise):
            if Path(at) == folder:
                folders[:] = [name for name in folders if name not in KEPT_THERE]
            if COMPILED in folders:
                folders.remove(COMPILED)
                shutil.rmtree(Path(at) / COMPILED)
    except OSError:
        return False
    return True


def uncovered(found: Installed, side: str, doc: Mapping[str, Any], scenarios: list[str] | None, replicates: int,
              config_hash: Any = None) -> int:
    """How many of a plan's conversations have no tape of their name on a side. A tape is named
    for its conversation's cell and seed; a cell with no tape of its name leaves every one of
    its conversations without one. A cell the recording left a conversation out of still has
    tapes, and is covered. `config_hash` is Prove's own naming of a cell, given by the server."""
    from poisson_labs.runs import _spec as specs

    wanted = specs.scenario_ids(dict(doc)) if scenarios is None else list(scenarios)
    cells: list[dict[str, Any]] = [{"scenario": scenario} for scenario in wanted]
    axes = doc.get("axes") if isinstance(doc.get("axes"), Mapping) else {}
    for name, axis in axes.items():
        if name != "scenario" and isinstance(axis, Mapping) and isinstance(axis.get("values"), list) and axis["values"]:
            cells = [{**cell, name: value} for cell in cells for value in axis["values"]]
    folder = found.tapes(side)
    names = [p.name for p in folder.glob(f"*{TAPE_SUFFIX}")] if folder.is_dir() else []
    try:
        if config_hash is None:
            raise LookupError
        held = {name.rsplit("-", 1)[0] for name in names}
        missing = sum(1 for cell in cells if config_hash(cell) not in held)
    except Exception:  # noqa: BLE001 - without Prove's own naming of a cell the tapes' headers say which scenario each is of
        tape = importlib.import_module("poisson_labs.tape")
        taped = set()
        for name in names:
            try:
                header, _ = tape.read_tape(folder / name)
            except Exception:  # noqa: BLE001, S112 - a tape that cannot be read serves nothing
                continue
            taped.add(header.get("scenario") if isinstance(header, dict) else None)
        missing = sum(1 for cell in cells if cell["scenario"] not in taped)
    return missing * max(1, replicates)


# --- the demo's one edit --------------------------------------------------------------------------


def after_baseline(folder: Path, *, first: bool, stamp: str) -> dict[str, Any] | None:
    """When a baseline of a demo system ends done. On the first, with the edit not made yet and
    the tree clean, the patch is applied to the working tree, the record says when, and nothing
    is committed: `{"made": True, "label", "file"}`. With the tree not clean nothing is applied:
    `{"made": False, "patch", "command"}`. In every other case nothing is done, and `None`."""
    found = of(folder)
    held = record(folder) if found is not None else None
    if found is None or held is None or held.get("change_applied_at") is not None or not first:
        return None
    if side_of(folder, found) != "base":
        return None
    if not clean(folder) or not (Path(folder) / ".git").exists():
        return {"made": False, "patch": str(found.patch), "command": found.apply_command()}
    before = (Path(folder) / found.file).read_bytes()
    done = _git(folder, "apply", str(found.patch))
    if done is None or done.returncode != 0 or side_of(folder, found) != "change":
        try:
            (Path(folder) / found.file).write_bytes(before)      # an edit that did not come out as the demo's is not left
        except OSError:
            pass
        return {"made": False, "patch": str(found.patch), "command": found.apply_command()}
    _write_record(folder, {**held, "change_applied_at": stamp})
    return {"made": True, "label": found.label, "file": found.file}


def shown(folder: Path, *, baseline_done: bool, measured: bool) -> dict[str, Any] | None:
    """What a demo system's record says of the demo, for the surfaces that show it, or `None`
    for a folder that is no demo system. `edited` names the demo's edit, from the record, while
    it is in the tree and no comparison has measured it. `apply` names the patch and the one
    command that applies it when the first baseline is done and the edit was not made. `model`
    and `recorded_at` are the model whose replies the demo plays back and when they were
    recorded, from the demo's manifest; `None` where it does not say."""
    found = of(folder)
    held = record(folder) if found is not None else None
    if found is None or held is None:
        return None
    side = side_of(folder, found)
    applied = held.get("change_applied_at")
    edited = {"label": found.label, "file": found.file} if applied is not None and side == "change" and not measured else None
    apply = ({"patch": str(found.patch), "command": found.apply_command()}
             if applied is None and baseline_done and side == "base" and not measured else None)
    recorded = found.manifest.get("recorded") if isinstance(found.manifest.get("recorded"), dict) else {}
    models = recorded.get("models") if isinstance(recorded.get("models"), dict) else {}
    return {"version": found.version, "change_applied_at": applied, "edited": edited, "apply": apply,
            "model": models.get("agent") if isinstance(models.get("agent"), str) else None,
            "recorded_at": recorded.get("at") if isinstance(recorded.get("at"), str) else None}
