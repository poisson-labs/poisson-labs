"""How the server reads the tools.

Prove's and Trace's commands are found in the lab's own environment and then on `PATH`, git on
`PATH`, and each is run as a child process in the system's folder; Prove's rows come from its own
Python reader; the change library is called in this process with the downstream layer's inputs.
Each is looked up when it is used, never when the server is imported. A tool that is missing, or
stops with an error, is 503 `unavailable` with its name in the reason, never an empty answer.

From a tool's document the server reads `schema`, `verdict` and `sentence`, and carries the rest
as printed. From Prove's rows it takes facts and never a statistic.
"""

from __future__ import annotations

import difflib
import hashlib
import importlib
import json
import os
import re
import shlex
import shutil
import signal
import stat
import subprocess
import threading
import time
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from collections.abc import Callable, Iterable
from typing import Any

from poisson_labs import _environments as environments
from poisson_labs import _git as gits
from poisson_labs import _tools as own
from poisson_labs.harness import seen

from . import _files as files
from . import _wire as wire

PROVE, TRACE, GIT = "poisson-prove", "poisson-trace", "git"
MISSING = {PROVE: "prove_missing", TRACE: "trace_missing", GIT: "git_missing"}
TOOL_TIMEOUT = 300
#: The change library's own stand-in for "this setup file was never accepted".
NEVER_ACCEPTED = datetime(1970, 1, 1, tzinfo=UTC)
ENVIRONMENT = "local"
MIN_RUNS = 30
RUNS_SCHEMA = "poisson-prove.runs/1"


class Ran:
    """One finished command: how it ended and what it printed."""

    def __init__(self, argv: list[str], code: int, out: str, err: str) -> None:
        self.argv, self.code, self.out, self.err = argv, code, out, err


def there(tool: str) -> str | None:
    """The tool's command, as it stands now, or `None`. Prove's and Trace's are looked for beside
    the lab first, where the one install puts them and `poisson prove` runs them: `uv tool install`
    puts none of them on `PATH`. git is the person's own, on `PATH` alone."""
    beside = None if tool == GIT else shutil.which(tool, path=own.script_folder())
    return beside or shutil.which(tool)


def find(tool: str) -> str:
    """The tool's command; 503 when it is nowhere."""
    found = there(tool)
    if found is None:
        raise wire.Refuse("unavailable", MISSING[tool])
    return found


#: How a variable's name ends, or what it holds, when it is shaped like a key or a token.
KEY_SHAPED_ENDS = ("_KEY", "_TOKEN", "_SECRET", "_PASSWORD")
KEY_SHAPED_HOLDS = "API_KEY"
KEYS_FOLDER_VARIABLE = "POISSON_LAB_KEYS_DIR"


def _default_interrupt() -> None:
    signal.signal(signal.SIGINT, signal.SIG_DFL)


#: Run in a child between its fork and its exec: SIGINT back at its default. A child takes over
#: an ignored SIGINT from whoever started it, and would then never see a stop: an interrupt is
#: how a job stops Prove, at the cap and at a person's stop. `None` where there is no fork.
default_interrupt: Any = _default_interrupt if os.name == "posix" else None


def _own_group() -> None:
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    os.setpgid(0, 0)


#: Run in a job's Prove between its fork and its exec: SIGINT at its default, and a process
#: group of its own. Every process the run starts is then in that group unless it leaves it, so
#: a stop reaches all of them, as Ctrl-C at a terminal would, and whatever outlives Prove can be
#: named and ended. `None` where there is no fork.
own_group: Any = _own_group if os.name == "posix" else None

#: How long a job's output is read for once Prove itself has ended, in seconds, before the
#: processes that still hold it are ended; and how long each of the two signals is then given.
PIPE_PATIENCE = 5.0
PIPE_END = 2.0


def signal_group(child: Any, signum: int) -> bool:
    """Send a signal to every process of a job's group, the group `own_group` made; where there
    is no such group, to the child alone. False when nothing was there to signal."""
    try:
        if own_group is not None and hasattr(os, "killpg"):
            os.killpg(child.pid, signum)
        else:
            child.send_signal(signum)
    except (OSError, ValueError):
        return False
    return True


def group_members(pgid: int) -> list[str]:
    """The program names of the processes still running in a group, as `ps` lists them; none
    when it cannot say. A process that has ended and only waits to be collected is not running.
    Names only: a command line may hold what a log must not."""
    try:
        listed = subprocess.run(["ps", "-axo", "pid=,pgid=,stat=,comm="], stdin=subprocess.DEVNULL, capture_output=True, timeout=5,  # noqa: S603, S607
                                env=without_keys(os.environ))
    except (OSError, subprocess.SubprocessError):
        return []
    names = []
    for line in listed.stdout.decode("utf-8", "replace").splitlines():
        parts = line.split(None, 3)
        if len(parts) == 4 and parts[1] == str(pgid) and parts[0] != str(os.getpid()) and not parts[2].startswith("Z"):
            names.append(os.path.basename(parts[3].strip()) or "?")
    return names


def read_to_end(child: Any) -> tuple[bytes, bytes, str | None]:
    """A job's Prove read to its end: what it printed, what it wrote to stderr, and, when a
    process it started outlived it, one line saying so for the job's log.

    The wait is on Prove, never on its pipes alone: a process Prove's side started keeps the
    pipes it was started with for as long as it lives, and a job that waited for them would
    read as running, with the queue behind it, until that process ended. Once Prove has ended,
    its output is read and its process group is looked at, whatever holds the pipes: a process
    of the run may have none of them and still be running. What is left is given
    `PIPE_PATIENCE` to end by itself; then the processes of the group are ended, first asked and
    then made to, and named; then the job goes on with what was read."""
    read: dict[str, list[bytes]] = {"out": [], "err": []}

    def drain(pipe: Any, into: list[bytes]) -> None:
        try:
            while True:
                block = os.read(pipe.fileno(), 65536)
                if not block:
                    return
                into.append(block)
        except (OSError, ValueError):
            return

    readers = [threading.Thread(target=drain, args=(pipe, read[key]), name=f"poisson-lab-read-{key}", daemon=True)
               for key, pipe in (("out", child.stdout), ("err", child.stderr)) if pipe is not None]
    for reader in readers:
        reader.start()
    child.wait()

    def quiet(seconds: float) -> tuple[bool, bool, list[str]]:
        """Wait until the output is read to its end and no process of the group runs, or for
        `seconds`: whether both came true, whether the output was read, and who still runs."""
        limit = time.monotonic() + seconds
        while True:
            for reader in readers:
                reader.join(max(0.0, min(0.2, limit - time.monotonic())))
            piped = not any(reader.is_alive() for reader in readers)
            names = group_members(child.pid) if own_group is not None else []
            if (piped and not names) or time.monotonic() >= limit:
                return piped and not names, piped, names
            if piped:
                time.sleep(max(0.0, min(0.2, limit - time.monotonic())))

    said = None
    gone, _, names = quiet(PIPE_PATIENCE)
    if not gone:
        which = f" ({', '.join(sorted(set(names))[:8])})" if names else ""
        count = f"{len(names)} process{'es' if len(names) != 1 else ''}" if names else "A process"
        signal_group(child, signal.SIGTERM)
        gone, piped, left = quiet(PIPE_END)
        if not gone:
            signal_group(child, getattr(signal, "SIGKILL", signal.SIGTERM))
            gone, piped, left = quiet(PIPE_END)
        if gone:
            said = f"{count} the run started{which} still ran when Prove ended, and {'were' if len(names) > 1 else 'was'} ended."
        elif not piped:
            said = (f"{count} the run started{which} still ran when Prove ended and could not be ended: "
                    "it left the run's process group and still holds the run's output.")
        else:
            said = f"{count} the run started{which} still ran when Prove ended and could not be ended."
    return b"".join(list(read["out"])), b"".join(list(read["err"])), said


def key_shaped(name: str) -> bool:
    """Whether a variable's name is shaped like a key's or a token's."""
    upper = name.upper()
    return upper.endswith(KEY_SHAPED_ENDS) or KEY_SHAPED_HOLDS in upper


def without_keys(env: Any, named: Any = (), declared: Any = ()) -> dict[str, str]:
    """An environment for a child the lab starts, without any key: no variable in `named`, and
    none whose name is shaped like a key or a token, but for the names in `declared`. The
    job's gateway holds the keys and puts each on the request it belongs to; no tool the lab
    runs needs one. The variables that point git at another repository are dropped too, declared
    or not: a tool run in the system's folder reads that folder with its own git, as the lab's
    own git does."""
    kept, dropped = {str(name) for name in declared or ()}, {str(name) for name in named or () if name}
    dropped.add(KEYS_FOLDER_VARIABLE)        # where key files are kept: a child that could read it could read them
    return {name: value for name, value in dict(env).items()
            if name not in gits.ELSEWHERE and (name in kept or not (name in dropped or key_shaped(name)))}


def run(tool: str, args: list[str], cwd: Path, *, timeout: float = TOOL_TIMEOUT) -> Ran:
    """Run a tool to its end in the system's folder, with no key in its environment and, for
    Prove, SIGINT at its default. Nothing it prints is logged."""
    command = [find(tool), *args]
    try:
        done = subprocess.run(command, cwd=str(cwd), stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout,  # noqa: S603
                              env=without_keys(os.environ), preexec_fn=default_interrupt if tool == PROVE else None)  # noqa: PLW1509
    except (OSError, subprocess.SubprocessError) as error:
        raise wire.Refuse("unavailable", "tool_failed") from error
    return Ran([tool, *args], done.returncode, done.stdout.decode("utf-8", "replace"), done.stderr.decode("utf-8", "replace"))


def document(tool: str, args: list[str], cwd: Path) -> tuple[str, Any]:
    """A tool's JSON document: the text as printed, and the same parsed with every number kept
    as written. A tool that exits with an error, or prints no document, is 503 `tool_failed`."""
    ran = run(tool, args, cwd)
    if ran.code != 0:
        raise wire.Refuse("unavailable", "tool_failed")
    try:
        return ran.out, wire.loads_exact(ran.out)
    except ValueError as error:
        raise wire.Refuse("unavailable", "tool_failed") from error


def answered(tool: str, args: list[str], cwd: Path) -> tuple[str, Any] | None:
    """A tool's JSON document, or `None` when the tool refused the question: exit code 1, which
    Prove and Trace keep for a question they can read and cannot answer on these runs (a
    scenario with nothing to place, two subsets with nothing in common). Any other error, and
    an answer that is no document, is 503 `tool_failed`, as `document` has it."""
    ran = run(tool, args, cwd)
    if ran.code == 1:
        return None
    if ran.code != 0:
        raise wire.Refuse("unavailable", "tool_failed")
    try:
        return ran.out, wire.loads_exact(ran.out)
    except ValueError as error:
        raise wire.Refuse("unavailable", "tool_failed") from error


def shown(tool: str, args: list[str], folder: Path | None = None) -> str:
    """The command as a person would type it in the system's folder. Given that folder, it names
    the store the tool read, so it runs as printed: `--store` with the store's path from the
    folder when the store is inside it, else its whole path. Without the folder, `--store` and its
    path are left out."""
    words, skip = [tool], False
    for arg in args:
        if skip:
            skip = False
            if folder is not None:
                words += ["--store", store_shown(folder, arg)]
        elif arg == "--store":
            skip = True
        elif arg.startswith("--store="):
            if folder is not None:
                words += ["--store", store_shown(folder, arg.split("=", 1)[1])]
        else:
            words.append(arg)
    return shlex.join(words)


def store_shown(folder: Path, store: str) -> str:
    """A store's path as a command typed in the system's folder names it: from the folder when
    the store is inside it, else whole."""
    top, held = os.path.realpath(folder), os.path.realpath(os.path.join(folder, store))
    if held == top or held.startswith(top.rstrip(os.sep) + os.sep):
        return os.path.relpath(held, top)
    return held


def trace_store(folder: Path) -> str:
    """The system's store as Trace is given it. Trace prints the store as it was typed, in its
    document's `prove.store` and in the command under `next`, and the server serves that
    document and puts it in a result record. So Trace, which is run in the system's folder, is
    given the store by its path from that folder whenever the store is inside it: the document
    then names `prove-runs`, a path of the repo and of no machine. A store kept outside the
    folder can only be given whole: `without_store_path` takes it out of the document."""
    return store_shown(folder, store_of(folder))


def without_store_path(document: Any, folder: Path) -> Any:
    """A document of Trace's with no path of this machine to the system's store in it: wherever
    a text of the document holds the store's whole path, the path is replaced by the store as
    `trace_store` names it when the store is inside the system's folder, and by the store
    folder's own name when it is kept outside. Nothing else of the document is changed."""
    store = store_of(folder)
    whole = [path for path in dict.fromkeys((store, os.path.abspath(os.path.join(folder, store)), os.path.realpath(os.path.join(folder, store))))
             if os.path.isabs(path)]
    named = trace_store(folder)
    if os.path.isabs(named):
        named = os.path.basename(named.rstrip(os.sep)) or "store"

    def clean(value: Any) -> Any:
        if type(value) is str:                       # a number kept as its characters is left as it is
            for path in sorted(whole, key=len, reverse=True):
                value = value.replace(path, named)
            return value
        if isinstance(value, dict):
            return {key: clean(inner) for key, inner in value.items()}
        if isinstance(value, list):
            return [clean(inner) for inner in value]
        return value

    return clean(document)


# --- Prove ----------------------------------------------------------------------------------------


#: The stores kept under the home folder, by the system folder's real path: a system the `action`
#: client registered keeps its Prove store at `<home>/stores/<slug>/`, outside a checkout that
#: GitHub's checkout cleans before each run. Filled by `_runner`.
_STORES: dict[str, str] = {}


def keep_store(folder: Path, store: Path) -> None:
    _STORES[os.path.realpath(folder)] = str(store)


def store_of(folder: Path) -> str:
    """The system's Prove store: where Prove itself would look when run in the system's folder,
    or, for a system the `action` client registered, its store under the home folder. The
    server always names it outright, with `--store`. A relative `POISSON_PROVE_STORE` is a path
    from the system's folder, as it is to Prove, and never from where the server was started:
    it is given joined to that folder, so that Prove and every reader here mean one store."""
    named = os.environ.get("POISSON_PROVE_STORE")
    if named:
        return os.path.join(folder, named)
    return _STORES.get(os.path.realpath(folder)) or str(folder / "prove-runs")


def prove(folder: Path, *args: str) -> list[str]:
    return [*args, "--json", "--store", store_of(folder)]


#: How long after its last change a folder or file is fresh: too lately changed for its times to
#: vouch for it. A disk stamps a change with a clock that ticks, and two changes inside one tick
#: leave the same times. Where the times carry a part of a second the tick is at most a hundredth
#: of a second; where they are whole seconds it can be two seconds. Something older than the
#: tick has times no later change can repeat.
FRESH_NS = 100_000_000
FRESH_WHOLE_SECONDS_NS = 2_000_000_000
#: How long an answer waits for a store's fresh files to stop being fresh before it lists them.
SETTLE_WAIT_S = 0.15

#: The clock a store's files are held against, and the call that reads a file's size and times.
store_clock: Callable[[], int] = time.time_ns
store_lstat: Callable[..., os.stat_result] = os.lstat


def _fresh_until(held: Any) -> int:
    newest = max(held.st_mtime_ns, held.st_ctime_ns)
    whole = held.st_mtime_ns % 1_000_000_000 == 0 and held.st_ctime_ns % 1_000_000_000 == 0
    return newest + (FRESH_WHOLE_SECONDS_NS if whole else FRESH_NS)


def tree_scan(root: str | Path) -> tuple[tuple[Any, ...], int] | None:
    """Everything a folder of a store holds, as it stands, and until when any of it is fresh.

    The state gives each folder and file under the root by its place: a folder with its place
    on the disk and its times of last change, which move when anything is made or removed in
    it; a file with its size, its place on the disk, when its bytes last changed and when the
    file itself last did (which no program can set back). No file is opened: only Prove's own
    reader opens a file of Prove's store.

    Two equal states are the same folders and files, with nothing made, removed or changed
    between them, provided the earlier was taken when nothing in it was fresh: the second value
    is the moment from which that holds (`store_clock`'s nanoseconds). `None` when the state
    cannot be given: something under the root cannot be read, or is a link, which leads where
    this does not look."""
    out: list[tuple[Any, ...]] = []
    until = 0
    try:
        top = store_lstat(root)
        if not stat.S_ISDIR(top.st_mode):
            return None
        for here, folders, names in os.walk(root, onerror=_raise):
            folders.sort()
            place = os.path.relpath(here, root)
            for name in folders:
                if stat.S_ISLNK(store_lstat(os.path.join(here, name)).st_mode):
                    return None
            inside = top if here == os.fspath(root) else store_lstat(here)
            until = max(until, _fresh_until(inside))
            out.append((place, ("folder", inside.st_ino, inside.st_mtime_ns, inside.st_ctime_ns)))
            for name in sorted(names):
                held = store_lstat(os.path.join(here, name))
                if not stat.S_ISREG(held.st_mode):
                    return None
                until = max(until, _fresh_until(held))
                out.append((os.path.join(place, name), (held.st_size, held.st_ino, held.st_mtime_ns, held.st_ctime_ns)))
    except OSError:
        return None
    return tuple(out), until


def settled_state(root: str | Path, wait: float = 0.0) -> tuple[Any, ...] | None:
    """The state of a folder of a store (`tree_scan`) when nothing in it is fresh, so that an
    equal state later is the same folders and files unchanged; `None` when something is fresh
    or the state cannot be given. With `wait`, something fresh for no longer than that many
    seconds is waited for and the folder looked at again."""
    for _ in range(3):
        scanned = tree_scan(root)
        if scanned is None:
            return None
        state, until = scanned
        left = until - store_clock()
        if left < 0:
            return state
        if left > wait * 1_000_000_000:
            return None
        time.sleep(left / 1_000_000_000 + 0.001)
    return None


def _raise(error: OSError) -> None:
    raise error


#: Prove's list of a store's runs as last printed, by what was asked, with the state it was
#: made from: `{(command, arguments, folder): (state, text)}`. One list for each store asked
#: about, the most recently asked last.
_LISTED: dict[tuple[Any, ...], tuple[Any, str]] = {}
_LISTED_MOST = 32
_LISTING: dict[tuple[Any, ...], threading.Lock] = {}
_LISTED_LOCK = threading.Lock()


def _made_from(command: str) -> tuple[Any, ...] | None:
    """What a list of runs is made from beside the store: the program that lists it, and the
    environment it is started in. `None` when the program cannot be read."""
    try:
        real = os.path.realpath(command)
        program = os.stat(real)
    except OSError:
        return None
    environment = hashlib.sha256(repr(sorted(without_keys(os.environ).items())).encode("utf-8", "surrogateescape")).hexdigest()
    return (real, program.st_size, program.st_ino, program.st_mtime_ns, program.st_ctime_ns), environment


def _runs_read(text_and_doc: tuple[str, Any]) -> Any:
    """A printed `runs/1` as its document, or the refusal for one this version does not read. The
    version is read first: what another version holds is not this one's to say."""
    _, doc = text_and_doc
    if not isinstance(doc, dict) or not (isinstance(doc.get("schema"), str) or isinstance(doc.get("runs"), list)):
        raise wire.Refuse("unavailable", "tool_failed")
    if doc.get("schema") != RUNS_SCHEMA:
        # A document this version does not know is not read: a newer major of Prove's own is
        # `tool_too_new`, with the sentence that pins Prove back; any other id is `schema`.
        reason, said = unread(doc.get("schema"), RUNS_SCHEMA)
        raise wire.Refuse("unavailable", reason, sentence=said)
    if not isinstance(doc.get("runs"), list):
        raise wire.Refuse("unavailable", "tool_failed")
    return doc


def runs_document(folder: Path, store: str | None = None) -> Any:
    """Prove's `runs/1` for the system's store, or for `store` when one is named. A store that is not there yet holds no run, and
    Prove is not asked about it.

    Starting Prove takes a second or more, and most answers need this list, so the list Prove
    last printed for a store is kept and given again while nothing it was made from has changed:
    the store's folders and files (`tree_scan`), the `poisson-prove` program, and the
    environment Prove is started in. It is never given past a change: the store is looked at
    before every answer, and a kept list whose state is not the store's now is dropped.

    A list is kept only when Prove printed a document this version reads, nothing in the store
    was fresh when Prove was started, and the store was the same after Prove ended. So a listing
    that failed, one made while the store was being written, and one of a store whose state
    cannot be given are given to their one answer or refused, and not kept. An answer that
    finds the store just written waits a moment for it to stop being fresh. Answers that need
    the list at the same moment wait for one listing. Each answer gets a document of its own."""
    command = find(PROVE)
    store = store or store_of(folder)
    if not os.path.isdir(store):
        return {"runs": []}
    args = ["runs", "--json", "--store", store]
    key = (command, tuple(args), str(folder))
    with _LISTED_LOCK:
        lock = _LISTING.setdefault(key, threading.Lock())
    with lock:
        beside = _made_from(command)
        with _LISTED_LOCK:
            kept = _LISTED.get(key)
        scanned = tree_scan(store)
        now = None if scanned is None or beside is None else (beside, scanned[0])
        if kept is not None and kept[0] == now:
            with _LISTED_LOCK:
                _LISTED.pop(key, None)
                _LISTED[key] = kept                         # the most recently asked last
            return wire.loads_exact(kept[1])
        with _LISTED_LOCK:
            _LISTED.pop(key, None)                          # whatever was kept is of a store that has changed
        settled = None if beside is None else settled_state(store, SETTLE_WAIT_S)
        before = None if settled is None else (beside, settled)
        text, doc = document(PROVE, args, folder)
        doc = _runs_read((text, doc))
        if before is not None:
            after = tree_scan(store)
            if after is not None and (_made_from(command), after[0]) == before:
                with _LISTED_LOCK:
                    _LISTED[key] = (before, text)
                    while len(_LISTED) > _LISTED_MOST:
                        del _LISTED[next(iter(_LISTED))]
        return doc


def rows(folder: Path, run_id: str, store: str | None = None) -> list[dict[str, Any]]:
    """One run's conversations from Prove's own reader, read only through
    `to_dict("records")`: a run of the system's store, or of `store` when one is named."""
    return _read_rows(folder, run_id, store)


def tally(store: str, run_id: str) -> dict[str, Any]:
    """Prove's own counts of a run of the store named, from the run's rows."""
    return dict(_prove_store().Store(store).tally(run_id).to_dict())


def _prove_store() -> Any:
    try:
        return importlib.import_module("poisson_prove.store")
    except ImportError as error:
        raise wire.Refuse("unavailable", "prove_missing") from error


def _read_rows(folder: Path, run_id: str, store: str | None = None, **which: Any) -> list[dict[str, Any]]:
    reader = _prove_store()
    try:
        frame = reader.Store(store or store_of(folder)).read(run_id, **{"trace": "full", **which})
        records = frame.to_dict("records")
    except Exception as error:  # noqa: BLE001 - whatever stops the reader, the rows cannot be read
        raise wire.Refuse("unavailable", "tool_failed") from error
    return [r for r in records if isinstance(r, dict)]


def _row_key(row: dict[str, Any]) -> tuple[str, int]:
    return str(row["config_hash"]), int(row["replicate_index"])


def rows_since(folder: Path, run_id: str, held: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The same list, of a run whose conversations of `held` were read before and stand as they
    did: which conversations there are is read without what they captured, and only the ones not
    held are read whole. The order is the reader's."""
    known = {_row_key(row): row for row in held}
    order = [_row_key(row) for row in _read_rows(folder, run_id, meta=False, trace="none")]
    new = [key for key in order if key not in known]
    if new:
        known.update((_row_key(row), row) for row in _read_rows(folder, run_id, keys=new))
    return [known[key] for key in order if key in known]


def run_files(folder: Path, run_id: str) -> dict[str, Any] | None:
    """The files a run's conversations are in, each with its state as it stands (`tree_scan`), or
    `None` when it cannot be given. Prove writes a run in parts, each put in place whole and never
    changed after. The run's manifest holds no conversation, and a part being written is none yet."""
    scanned = tree_scan(os.path.join(store_of(folder), run_id))
    if scanned is None:
        return None
    return {place: state for place, state in scanned[0]
            if state[0] != "folder" and os.path.basename(place) != "manifest.json" and not place.endswith(".tmp")}


# --- what one conversation says, as facts ---------------------------------------------------------


def written_id(stored: Any) -> str | None:
    """A span's id as Trace writes it: the stored id when it is printable and
    at most 80 characters, else `sha256:` and 16 hex of it."""
    if stored is None:
        return None
    text = str(stored)
    if len(text) <= 80 and text.isprintable():
        return text
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def error_type(error: Any) -> str | None:
    """The type name of an error Prove stored as one string: the text before the first colon,
    when that is a Python identifier. The message is content, and is never given here."""
    if not isinstance(error, str) or ":" not in error:
        return None
    head = error.split(":", 1)[0]
    return head if head.isidentifier() else None


def spans_of(row: dict[str, Any]) -> list[dict[str, Any]] | None:
    """The stored spans of a conversation in start order, or `None` when none were captured."""
    meta = row.get("meta")
    trace = meta.get("trace") if isinstance(meta, dict) else None
    spans = trace.get("spans") if isinstance(trace, dict) else None
    if not isinstance(spans, list) or not spans:
        return None
    held = [s for s in spans if isinstance(s, dict)]
    return sorted(held, key=lambda s: (s.get("start_ns") if isinstance(s.get("start_ns"), int) else 0, str(s.get("span_id"))))


#: A simulated customer's turn: a span of this name that carries one of the markers as the
#: boolean true. `demo.simulated_user` is the older marker, still written beside the newer one.
CUSTOMER_TURN = "simulated_user.turn"
CUSTOMER_MARKERS = ("poisson.simulated_user", "demo.simulated_user")


def is_customer_turn(span: dict[str, Any]) -> bool:
    """Whether a stored span is a simulated customer's turn. Any other value of the marker (the
    text "true", 1), or the marker on a span of another name, is not one."""
    attrs = span.get("attrs")
    return span.get("name") == CUSTOMER_TURN and isinstance(attrs, dict) and any(attrs.get(m) is True for m in CUSTOMER_MARKERS)


def agent_spans(spans: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The spans that are the agent's, in the order given: each turn of a simulated customer
    and every span below it is left out, as Trace leaves them out. A parent chain that comes
    back on itself is followed once."""
    theirs = {s.get("span_id") for s in spans if is_customer_turn(s)}
    if not theirs:
        return spans
    below: dict[Any, list[Any]] = {}
    for span in spans:
        below.setdefault(span.get("parent_id"), []).append(span.get("span_id"))
    reach = list(theirs)
    while reach:
        for child in below.get(reach.pop(), ()):
            if child not in theirs:
                theirs.add(child)
                reach.append(child)
    return [s for s in spans if s.get("span_id") not in theirs]


def steps_of(spans: list[dict[str, Any]] | None) -> list[dict[str, Any]] | None:
    """A conversation's steps, counted as Trace counts them: the agent's spans that parent no
    other of the agent's spans, in start order. A simulated customer's spans are not steps; a
    handoff between agents is one."""
    if spans is None:
        return None
    ours = agent_spans(spans)
    parents = {s.get("parent_id") for s in ours if s.get("parent_id") is not None}
    return [s for s in ours if s.get("span_id") not in parents]


#: The attributes that name a graph node or an agent, in the order Trace tries them.
_NAMED_BY = ("graph.node.id", "gen_ai.agent.name", "agent.name")


#: The two words a capture stores as the `operation` of a tool call's span: one conversation stored
#: under each is the same steps.
_TOOL_CALLED = ("execute_tool", "tool")


def _written_name(value: Any) -> str | None:
    """A name as Trace prints it: text that is printable, at most 80 characters and has no
    space at either end, as it is; any other text as `sha256:` and 16 hex of its digest. `None`
    for a value that is not text, or is blank."""
    if not isinstance(value, str) or not value.strip():
        return None
    if value.isprintable() and len(value) <= 80 and value == value.strip():
        return value
    return "sha256:" + hashlib.sha256(value.encode("utf-8")).hexdigest()[:16]


def _own_name(span: dict[str, Any]) -> str | None:
    """A span's own name as Trace reads one: its step name; a tool span's `tool.name`, or the
    span's name when its operation is a tool call's; else its `graph.node.id`, `gen_ai.agent.name`
    or `agent.name`. `None` when it has none."""
    if isinstance(span.get("step_name"), str):
        return span["step_name"]
    attrs = span.get("attrs") if isinstance(span.get("attrs"), dict) else {}
    if span.get("kind") == "tool":
        found = _written_name(attrs.get("tool.name"))
        if found is None and span.get("operation") in _TOOL_CALLED:
            found = _written_name(span.get("name"))
        if found is not None:
            return found
    for key in _NAMED_BY:
        found = _written_name(attrs.get(key))
        if found is not None:
            return found
    return None


def step_names(spans: list[dict[str, Any]] | None, steps: list[dict[str, Any]]) -> list[str]:
    """The name of each of a conversation's steps. A model call's step is named as Trace names
    it: by the nearest name at or above its span, which for a model call is the agent it
    belongs to; a model call with no name above it keeps its span's own name. Every other step
    keeps its span's own name: a tool call's is the tool's, and a handoff's says where it hands
    off to. A parent chain that comes back on itself is followed once."""
    by_id = {span.get("span_id"): span for span in spans or []}
    out = []
    for step in steps:
        name = None
        if step.get("kind") == "llm":
            node: dict[str, Any] | None = step
            passed: set[int] = set()
            while node is not None and id(node) not in passed and name is None:
                passed.add(id(node))
                name = _own_name(node)
                node = by_id.get(node.get("parent_id"))
        out.append(name if name is not None else str(step.get("name")))
    return out


#: A model call's message as the OpenInference instrumentations write it on a span: one attribute
#: a field, `llm.input_messages.<n>.message.<field>` and `llm.output_messages.<n>.message.<field>`.
_MESSAGE = re.compile(r"^llm\.(input|output)_messages\.(\d+)\.message\.(.+)$")
_PART = re.compile(r"^contents\.(\d+)\.message_content\.text$")
_TOOL_CALL = re.compile(r"^tool_calls\.(\d+)\.tool_call\.function\.(name|arguments)$")


def messages_of(span: dict[str, Any]) -> dict[str, list[str]]:
    """The messages a model call's span holds in its attributes, each as one line of text, under
    `input` and `output` in the order sent: `role: content`, and for a message that calls tools
    `role: name(arguments)` a call. A message with no text and no tool call is left out; a span
    with no such attribute gives two empty lists."""
    attrs = span.get("attrs")
    held: dict[str, dict[int, dict[str, Any]]] = {"input": {}, "output": {}}
    for key, value in attrs.items() if isinstance(attrs, dict) else ():
        found = _MESSAGE.match(key) if isinstance(key, str) else None
        if found is not None and isinstance(value, str):
            held[found.group(1)].setdefault(int(found.group(2)), {})[found.group(3)] = value
    out: dict[str, list[str]] = {"input": [], "output": []}
    for side, messages in held.items():
        for _, message in sorted(messages.items()):
            said = [message["content"]] if message.get("content") else []
            parts = sorted((int(p.group(1)), text) for field, text in message.items() if (p := _PART.match(field)) and text)
            said += [text for _, text in parts]
            calls: dict[int, dict[str, str]] = {}
            for field, text in message.items():
                call = _TOOL_CALL.match(field)
                if call is not None:
                    calls.setdefault(int(call.group(1)), {})[call.group(2)] = text
            said += [f"{c['name']}({c.get('arguments', '')})" for _, c in sorted(calls.items()) if c.get("name")]
            if said:
                role = message.get("role")
                out[side].append((f"{role}: " if role else "") + "\n".join(said))
    return out


def holds_text(span: dict[str, Any]) -> bool:
    """Whether a stored span holds captured text: a prompt or an output of its own, or a model
    call's messages in its attributes."""
    if any(span.get(held) not in (None, "") for held in ("input", "output")):
        return True
    messages = messages_of(span)
    return bool(messages["input"] or messages["output"])


def texts_of(spans: list[dict[str, Any]]) -> dict[int, tuple[Any, Any]]:
    """Each span's prompt and output, by the span's `id()`: its own `input` and `output` where
    it holds them, else its model call's messages. A model call is sent every earlier message
    again, so its prompt holds the messages the longest earlier call it continues was not sent;
    a call that continues none gives every message."""
    out: dict[int, tuple[Any, Any]] = {}
    sent: list[list[str]] = []
    for span in spans:
        messages = messages_of(span)
        given = messages["input"]
        prompt: Any = span.get("input")
        if prompt in (None, "") and given:
            before = max((earlier for earlier in sent if len(earlier) < len(given) and given[:len(earlier)] == earlier),
                         key=len, default=[])
            prompt = "\n".join(given[len(before):])
        if given:
            sent.append(given)
        output: Any = span.get("output")
        if output in (None, "") and messages["output"]:
            output = "\n".join(messages["output"])
        out[id(span)] = (prompt, output)
    return out


def answers_kept(row: dict[str, Any]) -> list[str]:
    """What a conversation's record says the customer was told, turn by turn. It is written only
    where text is kept (`[capture] content`), and an earlier version wrote none."""
    meta = row.get("meta")
    lab = meta.get("lab") if isinstance(meta, dict) else None
    told = lab.get("answers") if isinstance(lab, dict) else None
    return told if isinstance(told, list) and all(isinstance(one, str) for one in told) else []


def answers_told(row: dict[str, Any], spans: list[dict[str, Any]], steps: list[dict[str, Any]]) -> list[tuple[int | None, dict[str, Any] | None, str]]:
    """What the customer was told in each turn whose last text is something else, as `(step, span,
    answer)`. A turn is what runs between two messages of the customer. The run's record holds
    what each turn answered (`answers_kept`).

    A turn whose last text is the answer, to a few words, is left out: that call's output says it.
    `span` is the model call that wrote the answer among other text, or before another call wrote
    something else, and `step` that call's, counted from 0. `span` is `None` where no model wrote
    the answer: the agent's own code did, and `step` is the last of the turn, or `None` for a turn
    of no step. `_wrote` is the rule between the two."""
    told = answers_kept(row)
    place = {id(span): n for n, span in enumerate(spans)}
    customers = [n for n, span in enumerate(spans) if is_customer_turn(span)]
    turn_of = [sum(1 for at in customers if at < place[id(step)]) for step in steps]
    texts = texts_of(spans)
    out: list[tuple[int | None, dict[str, Any] | None, str]] = []
    for turn, answer in enumerate(told):
        mine = [n for n, held in enumerate(turn_of) if held == turn]
        written = {n: _ROLE.sub("", str(texts[id(steps[n])][1] or "")).strip() for n in mine}
        models = [n for n in mine if steps[n].get("kind") == "llm"]
        said = _worded(answer)
        last = next((n for n in reversed(mine) if written[n] and not _is_document(written[n])), None)
        if last in models and not _fenced(written[last]) and _same_reply(_worded(written[last]), said):
            continue
        by = next((n for n in reversed(models) if any(_wrote(_worded(text), said) for text in _texts_in(written[n]))), None)
        out.append((mine[-1] if mine else None, None, answer) if by is None else (by, steps[by], answer))
    return out


#: The role a model's message is written after.
_ROLE = re.compile(r"^\s*(?:assistant|agent)\s*:\s*", re.I)
#: A tool call, as a message that makes one is written.
_CALL = re.compile(r"[A-Za-z_][\w.]*\((.*)\)", re.S)
#: A Markdown code fence, and what stands in it.
_FENCE = re.compile(r"```[\w+-]*(?![\w+-])(.*?)```", re.S)
#: A word: letters and digits. Chinese and Japanese set none apart, so there each letter is one.
_WORD = re.compile(r"[\u3040-\u30ff\u3400-\u9fff]|[^\W\u3040-\u30ff\u3400-\u9fff]+")
#: The agent's code may add this many words to a model's reply, or cut as many, and the reply is
#: still what the customer was told. A text of no more words than this is a model's reply only
#: when it is the whole of what the customer was told: else it is a route, a label or a number.
FEW_WORDS = 3


def _worded(text: str) -> list[str]:
    return _WORD.findall(text.casefold())


def _is_document(text: str) -> bool:
    """Whether a text is a tool call or a document, which is no reply in words. A document may
    stand in a Markdown code fence."""
    fence = _FENCE.fullmatch(text)
    return _CALL.fullmatch(text) is not None or _parsed(fence.group(1).strip() if fence else text) is not None


def _fenced(text: str) -> list[str]:
    """The documents that stand in a code fence of a text, without it."""
    return [held.strip() for held in _FENCE.findall(text) if _parsed(held.strip()) is not None]


def _parsed(text: str) -> Any:
    if not text.startswith(("{", "[")):
        return None
    try:
        return json.loads(text)
    except ValueError:
        return None


def _texts_in(text: str) -> list[str]:
    """A model's text and each text it holds: the fields of a document, the arguments of a call,
    and the lines and code fences of a message that has one of these beside its words."""
    out = [text]
    for part in dict.fromkeys([text, *text.splitlines(), *_fenced(text)]):
        call = _CALL.fullmatch(part.strip())
        waiting = [_parsed((call.group(1) if call else part).strip())]
        while waiting:
            held = waiting.pop()
            if isinstance(held, str):
                out.append(held)
            elif isinstance(held, (dict, list)):
                waiting.extend(held.values() if isinstance(held, dict) else held)
    return out


def _holds(whole: list[str], part: list[str]) -> bool:
    return bool(part) and f" {' '.join(part)} " in f" {' '.join(whole)} "


def _same_reply(text: list[str], said: list[str]) -> bool:
    """Whether a model's text is the reply the customer read, to a few words."""
    if text == said:
        return True
    return abs(len(text) - len(said)) <= FEW_WORDS < len(text) and (_holds(text, said) or _holds(said, text))


def _wrote(text: list[str], said: list[str]) -> bool:
    """Whether a model wrote what the customer read: its text holds the answer whole, or is whole
    in it and more than a few words long, or has more than half of its letters in words the two
    share in one order. Anything else is the work of the agent's own code."""
    if _holds(text, said) or (len(text) > FEW_WORDS and _holds(said, text)):
        return True
    half = sum(map(len, said)) / 2
    if sum(len(word) * n for word, n in (Counter(text) & Counter(said)).items()) <= half:
        return False
    blocks = difflib.SequenceMatcher(None, text, said, autojunk=False).get_matching_blocks()
    return sum(len(word) for block in blocks for word in said[block.b:block.b + block.size]) > half


def scenario_of(row: dict[str, Any]) -> str | None:
    config = row.get("config")
    scenario = config.get("scenario") if isinstance(config, dict) else None
    return scenario if isinstance(scenario, str) else None


#: The longest scenario name Trace's `--scenario` takes.
SCENARIO_NAME_MOST = 80


def trace_takes_scenario(name: str) -> bool:
    """Whether Trace's `--scenario` takes this name: not empty, at most 80 characters, and one
    line with no control character but the tab. Trace matches the name exactly, so nothing is
    trimmed here either."""
    import unicodedata

    def writable(c: str) -> bool:
        return c == "\t" or (c not in "\u2028\u2029" and unicodedata.category(c) not in ("Cc", "Cs"))

    return 0 < len(name) <= SCENARIO_NAME_MOST and all(writable(c) for c in name)


# --- git ------------------------------------------------------------------------------------------


#: git is only ever asked to read. These keep it from refreshing its own index as a side effect
#: of `status` and `diff`, so the server writes nothing under `.git`.
GIT_READS_ONLY = ("--no-optional-locks", "-c", "diff.autoRefreshIndex=false")


#: The git commands the server may run, by their first word, and no other. Each only reads.
GIT_READS = ("rev-parse", "status", "diff", "log", "cat-file", "hash-object", "ls-files")


def git_verb(args: tuple[str, ...]) -> str | None:
    """The command among git's arguments: the first word that is not an option of git's own
    (`-c name=value` takes the word after it)."""
    skip = False
    for arg in args:
        if skip:
            skip = False
        elif arg == "-c":
            skip = True
        elif not arg.startswith("-"):
            return arg
    return None


def git(folder: Path, *args: str) -> str | None:
    """What git prints for one question about the system's folder, or `None` when git is not
    there, the folder is no checkout, or git refuses. A command outside `GIT_READS` is the
    server's own mistake, and git is not started for it."""
    if git_verb(args) not in GIT_READS:
        raise ValueError(f"git {git_verb(args)} is not one of the commands the server may run")
    if shutil.which(GIT) is None or not folder.is_dir():
        return None
    try:
        # Started with no key in reach, and told to run no program the checkout's own
        # configuration names: a registered checkout's `.git/config` is not the server's.
        done = gits.run([*GIT_READS_ONLY, *args], cwd=folder, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout.decode("utf-8", "replace") if done.returncode == 0 else None


def changed_files(folder: Path) -> str | None:
    """The tracked files whose content differs from HEAD, staged or not, one path a line, or
    `None` when git cannot say. None of them is a file that is nobody's edit (`nobodys`).
    `git status` compares content wherever the index's stat data
    does not match a file, and refreshes that data in memory only, so a copied, synced or
    restored checkout, whose stat data matches none of its files, lists only what changed.
    (`git diff --name-only HEAD`, asked without refreshing the index, names every such file.)"""
    changed = _changed(folder)
    if not changed:
        return None if changed is None else ""
    skipped = nobodys(checkout_top(folder) or folder, folder, changed)
    return "".join(f"{path}\n" for path in changed if not skipped(path))


def _changed(folder: Path) -> list[str] | None:
    """The paths of `changed_files`, each whole: a name may hold a line break."""
    said = git(folder, "status", "--porcelain", "-z", "--untracked-files=no", "--no-renames")
    return None if said is None else [entry[3:] for entry in said.split("\0") if len(entry) > 3]


def _overlooked(top: Path) -> list[str] | None:
    """The paths git was told to overlook that are not as its index has them: edited, or not
    there. git's status says nothing of a file marked `assume-unchanged` or `skip-worktree`
    (every file a sparse checkout leaves out), so each is read here. `None` when git cannot
    say."""
    said = git(top, "ls-files", "-v", "--stage", "-z")
    if said is None:
        return None
    out = []
    for entry in said.split("\0"):
        about, tab, path = entry.partition("\t")
        if not tab:
            continue
        tag, mode, ident, _ = about.split(" ")
        # `S` is `skip-worktree`; a small letter, whichever it is, is `assume-unchanged`.
        if (tag == "S" or tag.islower()) and not _as_indexed(top, path, mode, ident):
            out.append(path)
    return out


def _as_indexed(top: Path, path: str, mode: str, ident: str) -> bool:
    """Whether the working tree holds at a path what git's index names there: a link by where it
    points, a submodule by the commit it stands on (one never fetched stands on none, and is as
    it was), and a file by its bytes, where a text may have the line endings git writes on some
    machines. No filter a checkout names is started for it, so a file git keeps in another form
    than the folder's is read as an edit."""
    at = top / path
    if mode == "160000":
        return checkout_top(at) != Path(os.path.realpath(at)) or (git(at, "rev-parse", "HEAD") or "").strip() == ident
    try:
        if at.is_symlink() != (mode == "120000"):
            return False
        data = os.fsencode(os.readlink(at)) if mode == "120000" else at.read_bytes()
    except OSError:
        return False
    kept = hashlib.sha1 if len(ident) == 40 else hashlib.sha256          # git's own name for a content, not a safeguard
    texts = [data] if mode == "120000" or b"\0" in data else [data, data.replace(b"\r\n", b"\n")]
    return any(kept(b"blob %d\0" % len(one) + one, usedforsecurity=False).hexdigest() == ident for one in texts)


def _overlooks(top: Path) -> bool:
    """Whether the checkout, or a submodule in it, holds a file that `_overlooked` names."""
    return bool(_overlooked(top)) or any(_overlooks(top / one) for one in _submodules(top)
                                         if checkout_top(top / one) == Path(os.path.realpath(top / one)))


#: What the lab and Python write into a folder as it runs: never part of the code a run reads.
_NOT_CODE = (".poisson/", "__pycache__/")


def nobodys(top: Path, folder: Path, names: Iterable[str], *, store: str | None = None) -> Callable[[str], bool]:
    """Whether a file git names in a checkout is nobody's edit: what a run writes (the lab's own
    folder, Python's caches, the system's Prove store) and what is installed in an environment.
    `folder` is the system's own, whose store it is unless `store` names another. A store that
    holds the system's own folder is nobody's folder in none of it: the agent's code is there."""
    kept = os.path.realpath(store_of(folder) if store is None else store)
    here = None if holds(kept, folder) else os.path.relpath(kept, os.path.realpath(top)).replace(os.sep, "/")
    installed = environments.in_checkout(top, folder, names)

    def said(name: str) -> bool:
        return (name.endswith(".pyc") or any(name.startswith(part) or f"/{part}" in name for part in _NOT_CODE)
                or (here is not None and name.startswith(f"{here}/")) or environments.within(name, installed))

    return said


def holds(store: str, folder: Path) -> bool:
    """Whether a store is the system's own folder, or one around it."""
    return f"{os.path.realpath(folder)}{os.sep}".startswith(os.path.realpath(store).rstrip(os.sep) + os.sep)


def overlook(folder: Path, *, make: bool = False) -> None:
    """Have git overlook two folders of a system's checkout that are nobody's edit: its Prove store,
    and the environment the lab runs in. Each is given the ignore file that uv and Python 3.13 give
    an environment they make. One that has an ignore file, that is a repository of its own, or that
    the repository it lies in holds a file of, is left as its person has it. Poisson Graph lists what changed in a checkout by itself, so this is done
    as a folder is registered, before a system's first run, which is a smoke and would `make` its
    store, and before a plan of a comparison asks it, for a store that an earlier version left. A
    start of the server writes nothing into a checkout. Nothing that goes wrong here stops
    anything: git then lists what it listed before."""
    top = checkout_top(folder)
    if top is None:
        return
    store = os.path.realpath(store_of(folder))
    found, _ = environments.running([os.path.realpath(folder)], seen.passed)
    for at in dict.fromkeys((store, *(one for one in found if os.path.isfile(os.path.join(one, environments.MARK))))):
        try:
            if not at.startswith(f"{top}{os.sep}") or holds(at, folder) or os.path.lexists(os.path.join(at, files.IGNORE_NAME)):
                continue
            there = next(one for one in (Path(at), *Path(at).parents) if one.is_dir())
            holder = checkout_top(there)
            if holder is None or holder == Path(at) or git(holder, "ls-files", "-z", "--", f":(literal){os.path.relpath(at, holder)}") != "":
                continue
            if make and at == store:
                os.makedirs(at, exist_ok=True)
            if os.path.isdir(at) and (make or os.listdir(at)):      # git lists nothing of an empty one
                files.write_new(Path(at) / files.IGNORE_NAME, b"*\n")
        except (OSError, ValueError):
            continue


#: The digest of a tree that holds nothing beyond its commit, as every export of a commit does.
CLEAN = hashlib.sha256().hexdigest()
#: What a tree digest says is at a path where the tree holds nothing to read.
GONE = "gone"


def tree_digest(folder: Path, *, store: str | None = None) -> str | None:
    """A digest of what the working tree holds beyond its commit: each tracked file whose
    content differs from HEAD, one git was told to overlook among them, and each file git
    would add (untracked, not ignored), by path and content. Two trees on one commit with the
    same digest hold the same code, and a tree with nothing beyond its commit has the digest
    `CLEAN`. `None` when git cannot say.

    It is of the whole repository, whatever folder of it is asked about, with paths from its
    top: a system's code may be anywhere in it. A submodule counts by the commit it stands on
    and by its own tree. Left out is what is nobody's edit (`nobodys`), the system's Prove store
    among it (`store`, else the one of `folder`)."""
    top = checkout_top(folder)
    if top is None:
        return None
    store = store_of(folder) if store is None else store
    changed, overlooked = _changed(top), _overlooked(top)
    others = git(top, "ls-files", "--others", "--exclude-standard", "-z")
    if changed is None or overlooked is None or others is None:
        return None
    paths = {*changed, *overlooked, *[one for one in others.split("\0") if one]}
    skipped = nobodys(top, folder, paths, store=store)
    whole = hashlib.sha256()
    # git's status does not say that a submodule holds a file nobody added, so each is asked.
    for rel in sorted(paths | _submodules(top)):
        if skipped(rel):
            continue
        held = _held_at(top / rel, store)
        if rel not in paths and (held == GONE or held.endswith(CLEAN)):
            continue                     # a submodule just as the commit has it, or never fetched
        whole.update(f"{rel}\0{held}\n".encode("utf-8", "surrogateescape"))
    return whole.hexdigest()


def _submodules(top: Path) -> set[str]:
    """The paths of the checkout's submodules, or none where it declares none."""
    if not (top / ".gitmodules").is_file():
        return set()
    listed = git(top, "ls-files", "--stage", "-z") or ""
    return {one.partition("\t")[2] for one in listed.split("\0") if one.startswith("160000 ")}


def _held_at(path: Path, store: str) -> str:
    """What the working tree holds at one path, as a digest: a file's bytes, where a link
    points with the bytes of the file it reaches, and for a repository inside this one its
    commit with its own tree's digest."""
    if path.is_dir() and not path.is_symlink():
        if checkout_top(path) != Path(os.path.realpath(path)):
            return GONE                  # a folder where a file was, or a submodule nobody fetched
        return f"{(git(path, 'rev-parse', 'HEAD') or '').strip()} {tree_digest(path, store=store)}"
    try:
        link = os.readlink(path) if path.is_symlink() else None
        data = b"" if link is not None and not path.is_file() else path.read_bytes()
    except OSError:
        return GONE
    return ("" if link is None else f"-> {link} ") + hashlib.sha256(data).hexdigest()


def checkout_top(folder: Path) -> Path | None:
    """The top of the git checkout the folder is in, or `None` when it is in none."""
    said = git(folder, "rev-parse", "--show-toplevel")
    held = said.removesuffix("\n") if said else ""
    return Path(os.path.realpath(held)) if held else None


def is_checkout(folder: Path) -> bool:
    """Whether the system's folder is a git checkout's: its top, or a folder of it that the
    checkout keeps. A folder the repository around it ignores whole is no part of it."""
    from poisson_labs.runs import _git as local

    return local.is_checkout(folder)


def commit(folder: Path) -> dict[str, Any] | None:
    """`{sha, branch, dirty}` of the system's folder as it stands, or `None` outside a checkout.
    A tracked file that is not as the commit has it makes it dirty, also one git was told to
    overlook: the code there is not the commit's."""
    if not is_checkout(folder):
        return None
    sha = git(folder, "rev-parse", "HEAD")
    if sha is None:
        return None
    branch = git(folder, "rev-parse", "--abbrev-ref", "HEAD")
    status = git(folder, "status", "--porcelain", "--untracked-files=no")
    top = checkout_top(folder)
    return {"sha": sha.strip(), "branch": None if branch is None or branch.strip() == "HEAD" else branch.strip(),
            "dirty": None if status is None else bool(status.strip() and changed_files(folder) != "") or (top is not None and _overlooks(top))}


def branch(folder: Path) -> str | None:
    """The branch the system's folder stands on, or `None`: no checkout, or no branch."""
    if not is_checkout(folder):
        return None
    name = git(folder, "rev-parse", "--abbrev-ref", "HEAD")
    return None if name is None or name.strip() in ("", "HEAD") else name.strip()


def git_version() -> str | None:
    """git's version for the tools list, from a git started with no key in its environment."""
    return gits.version()


# --- the change library ---------------------------------------------------------------------------


def library() -> tuple[Any, Any]:
    """The change library's downstream package and its map module, as they are now."""
    try:
        return importlib.import_module("poisson_graph.downstream"), importlib.import_module("poisson_graph.map")
    except ImportError as error:
        raise wire.Refuse("unavailable", "graph_missing") from error


def downstream_call(folder: Path, record: dict[str, Any] | None, ask: Any, core_changed_at: datetime | None) -> dict[str, Any]:
    """The downstream layer's inputs for one question to the change library: the setup file by
    its full path, which declared repo this checkout is, where the other repos are, when the
    setup was accepted, the run layer when there is one, and when the agent's own code last
    changed."""
    layer = folder / ".poisson" / "upstream" / "layer.json"
    accepted = None if record is None else wire.parse_utc(record.get("accepted_at"))
    return {
        "setup": str(folder / "poisson.toml"),
        "map_file": None,
        "ask": ask,
        "environment": ENVIRONMENT,
        "home": None if record is None else record.get("here"),
        "repos": {} if record is None else dict(record.get("repos") or {}),
        "layer": str(layer) if os.path.lexists(layer) else None,
        "core_changed_at": core_changed_at,
        "min_runs": MIN_RUNS,
        "as_of": NEVER_ACCEPTED if accepted is None else accepted,
    }


def f7() -> Any:
    """The lab's downstream layer, as it is now. It is that layer that words a refusal, makes the
    `ran` line and checks for a core change; the server keeps no copy of any of the three."""
    try:
        return importlib.import_module("poisson_labs.downstream")
    except ImportError as error:
        raise wire.Refuse("unavailable", "graph_missing") from error


def ran_line(call: dict[str, Any]) -> str:
    """The change library's own command for the same question, every default written out and
    every path absolute: the downstream layer's line. It holds paths of this machine, and
    `POST /systems/{system}/downstream` is the one call that returns it."""
    return str(f7().ran_line(call))


def ask_downstream(call: dict[str, Any]) -> Any:
    """The change library's answer. A refusal of the library's own is 409 `refused` with the
    library's word as the reason; a question the library cannot read is 400."""
    dwn1, _ = library()
    try:
        return dwn1.downstream(**call)
    except dwn1.DownstreamError as refused:
        raise wire.Refuse("refused", str(refused.reason), sentence=refusal_sentence(type(refused).__name__, str(refused.reason))) from refused
    except (ValueError, TypeError) as wrong:
        raise wire.Refuse("bad_request", "bad_value") from wrong
    except Exception as failed:  # noqa: BLE001 - the library's other errors (a map it refuses, a newer format)
        reason = {"InvalidMap": "invalid_map", "NewerFormat": "newer_format"}.get(type(failed).__name__)
        if reason is None:
            raise wire.Refuse("unavailable", "tool_failed") from failed
        raise wire.Refuse("refused", reason, sentence=refusal_sentence("lab", reason)) from failed


def refusal_sentence(who: str, reason: str) -> str:
    """The lab's fixed sentence for a refusal of the change library's: the downstream layer's
    own, so one refusal reads the same from the MCP tool and from the server."""
    try:
        found = f7().sentences.REFUSALS.get((who, reason))
        if found is not None:
            return str(found[0])
    except Exception:  # noqa: BLE001, S110 - without the layer's words the server's sentence stands
        pass
    return wire.SENTENCES[("refused", None)]


def core_change_cannot_be_ruled_out(call: dict[str, Any]) -> bool:
    """The downstream layer's one check that recorded runs are not too old, asked through that
    layer. A check that cannot be made at all, for any reason, rules nothing out."""
    try:
        return bool(f7().core_change_cannot_be_ruled_out(call))
    except Exception:  # noqa: BLE001 - refused, or a library this version cannot ask: not ruled out
        return True


def not_read(found: Any, reads: str) -> dict[str, Any]:
    """Why a tool's document that is not `reads`, the id this server reads, is not read:
    `{reason, found}`, the reason `tool_too_new` for the same family at a higher major and
    `schema` for any other id. With `tool_too_new` it also holds `sentence`, built here because
    this is where the tool ran: the tool's installed version, the id it printed, the id read,
    and the command that pins the tool back to the version this release was tested with."""
    rule = importlib.import_module("poisson_labs.words._too_new")
    tool = rule.READS.get(reads)
    if tool is None:
        return {"reason": rule.OTHER, "found": found if isinstance(found, str) else None}
    tested = importlib.import_module("poisson_labs._tested").TESTED.get(tool)
    return dict(rule.not_read(found, reads, installed=installed(tool), tested=tested if isinstance(tested, str) else None))


def unread(found: Any, reads: str) -> tuple[str, str | None]:
    """The reason word for a tool's document that is not `reads`, and for `tool_too_new` its
    sentence; `None` where the caller's own sentence for `schema` stands."""
    held = not_read(found, reads)
    return held["reason"], held.get("sentence")


def installed(distribution: str) -> str | None:
    """A package's version from its installed metadata. The package is not imported."""
    from importlib import metadata

    try:
        return metadata.version(distribution)
    except Exception:  # noqa: BLE001 - not installed, or metadata that cannot be read
        return None
