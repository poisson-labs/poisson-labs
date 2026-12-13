"""What F7's tests share: the lab's module, a record of every call to DWN1, a watch on the
process, and plain views of what F7 returns.

Nothing here imports `poisson_labs` when it is imported, so the tests collect before the
package exists. `conftest.py` imports `poisson_labs.downstream` at the start of every test,
inside the test's own call, which is how a test fails when the module is missing.

**The record of calls.** `install_spy` is called once, before anything can import the lab. It
puts a pass-through in place of `poisson_graph.downstream.downstream` and `write_layer`, so
whichever way the lab reaches them it is seen: what it passed, in order. A test may also make
the next calls raise or return what it chooses (`SPY.force`), which is how every error DWN1
can raise is put in front of the lab. `poisson_graph.downstream.run`, DWN1's own command,
keeps the real function and is never recorded: the tests use it to check the `ran` line.

**The watch.** A Python audit hook records, while a test asks for it, every file opened for
writing, every folder made, every rename and removal, every program started and every network
call attempted, before it happens.
"""

from __future__ import annotations

import contextlib
import functools
import hashlib
import importlib
import importlib.metadata
import io
import json
import os
import shlex
import sys
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from packaging.version import Version

import f7_words
from f7_world import NOW, World

LAB_MODULE = "poisson_labs.downstream"
QUESTION_FIELDS = ("ask", "node", "change_kind", "files", "since", "base", "head", "repo")

# --- the lab ----------------------------------------------------------------------------------------


def lab() -> Any:
    """`poisson_labs.downstream`, imported when a test first needs it."""
    return importlib.import_module(LAB_MODULE)


def question(ask: str, **given: Any) -> Any:
    """A `Question` with its eight fields, every one stated."""
    fields: dict[str, Any] = {
        "ask": ask,
        "node": None,
        "change_kind": None,
        "files": (),
        "since": None,
        "base": None,
        "head": None,
        "repo": None,
    }
    assert set(given) <= set(fields), f"not a field of Question: {set(given) - set(fields)}"
    fields.update(given)
    fields["files"] = tuple(fields["files"])
    return lab().Question(**fields)


def node(name: str, change_kind: str | None = None) -> Any:
    return question("node", node=name, change_kind=change_kind)


def files(*entries: Any) -> Any:
    return question("files", files=tuple(os.fspath(e) if isinstance(e, Path) else e for e in entries))


def working_tree(since: str | None = None) -> Any:
    return question("working_tree", since=since)


def pull_request(*, repo: str | None = None, base: str | None = None, head: str | None = None) -> Any:
    return question("pull_request", repo=repo, base=base, head=head)


def ask(world: World, asked: Any, *, now: datetime = NOW, project: Path | None = None, setup: Any = None) -> Any:
    """One question put to F7 from the developer's project folder."""
    return lab().answer(
        project=str(world.home if project is None else project),
        setup=setup,
        question=asked,
        now=now,
    )


def answered(result: Any) -> Any:
    assert isinstance(result, lab().Answered), f"not an answer: {result!r}"
    return result


def refused(result: Any) -> Any:
    assert isinstance(result, lab().Refused), f"not a refusal: {type(result).__name__}"
    return result


def register(
    world: World,
    *,
    here: str | None = None,
    repos: Mapping[str, Any] | None = None,
    accept: bool = True,
    now: datetime | None = None,
) -> Any:
    """The lab's own writer makes the record, as `poisson mcp install` does."""
    from f7_world import ACCEPTED

    written = lab().write_registration(
        str(world.setup),
        here=here,
        repos={name: str(folder) for name, folder in (repos or {}).items()},
        accept=accept,
        now=ACCEPTED if now is None else now,
    )
    assert isinstance(written, lab().Registration), f"the record was not written: {written!r}"
    return written


def run_facts(scenario: str | None, count: int, tools: Iterable[str], *, start: int = 0) -> list[Any]:
    """`count` runs of one scenario, a minute apart from `start` minutes after the runs begin."""
    from f7_world import at

    held = tuple(tools)
    return [lab().RunFact(scenario=scenario, at=at(start + n), tools=held) for n in range(count)]


def write_runs(world: World, runs: Iterable[Any], *, core_changed_at: datetime | None = None) -> str:
    written = lab().write_runs(str(world.setup), core_changed_at=core_changed_at, runs=runs)
    assert isinstance(written, str), f"the runs were not written: {written!r}"
    return written


# --- plain views ------------------------------------------------------------------------------------


def plain(value: Any) -> Any:
    """Mappings as dicts and sequences as lists, so two shapes that say the same compare equal."""
    if isinstance(value, Mapping):
        return {key: plain(held) for key, held in value.items()}
    if isinstance(value, (list, tuple)):
        return [plain(held) for held in value]
    return value


def words_of(result: Any) -> dict[str, Any]:
    words = result.words
    return {
        "whole": words.whole,
        "headline": words.headline,
        "lines": [
            {"about": line.about, "sentence": line.sentence, "next": line.next}
            for line in words.lines
        ],
    }


def abouts(result: Any) -> list[str]:
    return [line.about for line in result.words.lines]


def line(result: Any, about: str) -> Any:
    found = [one for one in result.words.lines if one.about == about]
    assert len(found) == 1, f"{about}: {len(found)} lines, among {abouts(result)}"
    return found[0]


def sentences(result: Any) -> list[str]:
    """Every sentence of an answer or a refusal, and every `next`."""
    if hasattr(result, "words"):
        held = [result.words.headline]
        for one in result.words.lines:
            held.append(one.sentence)
            if one.next is not None:
                held.append(one.next)
        return held
    return [result.sentence] + ([] if result.next is None else [result.next])


def lists_of(result: Any) -> dict[str, Any]:
    """The eight lists, each `{items, left_out}` (the shape F6's tests use)."""
    out = {}
    for name in f7_words.LIST_NAMES:
        held = getattr(result.lists, name)
        out[name] = {"items": plain(list(held.items)), "left_out": held.left_out}
    return out


def doc_of(result: Any) -> dict[str, Any]:
    return json.loads(result.envelope)


def member(document: str, key: str) -> str:
    """The text of one top-level member of a JSON object, as it was written."""
    decoder = json.JSONDecoder()
    at = document.index("{") + 1
    while True:
        while document[at] in " \t\n\r,":
            at += 1
        found, at = decoder.raw_decode(document, at)
        while document[at] in " \t\n\r:":
            at += 1
        _, end = decoder.raw_decode(document, at)
        if found == key:
            return document[at:end]
        at = end


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# --- DWN1, called again by the test -----------------------------------------------------------------


def dwn() -> Any:
    import poisson_graph.downstream

    return poisson_graph.downstream


def dwn_ask(asked: Any, world: World) -> Any:
    """DWN1's ask for one of the lab's questions, built by the tests' own reading."""
    d = dwn()
    if asked.ask == "node":
        return d.AskNode(name=asked.node, change_kind=asked.change_kind)
    if asked.ask == "files":
        paths, pairs = [], []
        for entry in asked.files:
            if isinstance(entry, str):
                paths.append(entry if os.path.isabs(entry) else os.path.join(str(world.home), entry))
            else:
                pairs.append((entry[0], entry[1]))
        return d.AskFiles(paths=tuple(paths), repo_paths=tuple(pairs))
    if asked.ask == "working_tree":
        return d.AskWorkingTree(since=asked.since)
    return d.AskPullRequest(repo=asked.repo, base=asked.base, head=asked.head)


def run_ran(ran: str, cwd: Path) -> tuple[int, str]:
    """The `ran` line split by POSIX shell rules and handed to DWN1's own command, from another
    current folder: its exit code and what it printed."""
    words = shlex.split(ran)
    assert words[:2] == ["poisson-graph", "downstream"], f"not DWN1's command: {words[:2]}"
    before = os.getcwd()
    out = io.StringIO()
    os.chdir(cwd)
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = dwn().run(words[2:])
    finally:
        os.chdir(before)
    return code, out.getvalue()


def ran_code(code: int) -> int:
    """The exit code of `poisson-graph downstream` on the installed poisson-graph, given the code
    below 0.2.0: 0 answered, 1 a node name that matches no node (the envelope is printed), 2 wrong
    arguments, 3, 4 or 5 a refusal by its kind. From 0.2.0 every refusal is 1 with nothing on
    standard output, a name that matches no node is 0, and 0 and 2 are unchanged."""
    if Version(importlib.metadata.version("poisson-graph")).release < (0, 2):
        return code
    return {0: 0, 1: 0, 2: 2, 3: 1, 4: 1, 5: 1}[code]


def options(ran: str) -> dict[str, list[str]]:
    """The valued options of a `ran` line and the flags, by name, in DWN1's command syntax."""
    valued = (
        "--kind", "--file", "--path", "--since", "--base", "--head", "--in", "--setup", "--map",
        "--environment", "--as-of", "--repo", "--here", "--layer", "--core-changed-at",
        "--min-runs",
    )  # fmt: skip
    flags = ("--working-tree", "--pr", "--no-layer", "--json")
    words = shlex.split(ran)[2:]
    found: dict[str, list[str]] = {"": []}
    at = 0
    while at < len(words):
        word = words[at]
        at += 1
        if word == "--":
            found[""].extend(words[at:])
            break
        name, equals, joined = word.partition("=")
        if name in flags and not equals:
            found.setdefault(name, [])
        elif name in valued:
            if equals:
                found.setdefault(name, []).append(joined)
            else:
                found.setdefault(name, []).append(words[at])
                at += 1
        else:
            assert not word.startswith("-") or word == "-", f"not an option of DWN1's command: {word}"
            found[""].append(word)
    return found


# --- the record of calls to DWN1 --------------------------------------------------------------------


@dataclass
class Spy:
    calls: list[dict[str, Any]] = field(default_factory=list)
    writes: list[dict[str, Any]] = field(default_factory=list)
    force: Callable[[dict[str, Any]], Any] | None = None
    in_write_layer: int = 0
    real_downstream: Any = None
    real_write_layer: Any = None

    def reset(self) -> None:
        self.calls.clear()
        self.writes.clear()
        self.force = None

    def asks(self) -> list[str]:
        return [type(call["ask"]).__name__ for call in self.calls]


SPY = Spy()
PASS = object()


def install_spy() -> None:
    """Once per process, before the lab can be imported."""
    if SPY.real_downstream is not None:
        return
    import poisson_graph.downstream as d

    SPY.real_downstream, SPY.real_write_layer = d.downstream, d.write_layer

    @functools.wraps(SPY.real_downstream)
    def downstream(*args: Any, **kwargs: Any) -> Any:
        assert not args, "DWN1's function takes keywords only"
        SPY.calls.append(dict(kwargs))
        if SPY.force is not None:
            forced = SPY.force(dict(kwargs))
            if forced is not PASS:
                return forced
        return SPY.real_downstream(**kwargs)

    @functools.wraps(SPY.real_write_layer)
    def write_layer(path: Any, **kwargs: Any) -> Any:
        held = dict(kwargs)
        if "runs" in held:
            held["runs"] = kwargs["runs"] = list(held["runs"])
        SPY.writes.append({"path": path, **held})
        SPY.in_write_layer += 1
        try:
            return SPY.real_write_layer(path, **kwargs)
        finally:
            SPY.in_write_layer -= 1

    # Each is put on the package and on the module that defines it, whatever that module is named.
    answer, layer = (sys.modules[real.__module__] for real in (SPY.real_downstream, SPY.real_write_layer))
    d.downstream = answer.downstream = downstream  # type: ignore[assignment]
    d.write_layer = layer.write_layer = write_layer  # type: ignore[assignment]


# --- the watch --------------------------------------------------------------------------------------


@dataclass
class Seen:
    writes: list[str] = field(default_factory=list)  # files opened for writing
    made: list[str] = field(default_factory=list)  # folders made
    renames: list[tuple[str, str]] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    other: list[tuple[str, str]] = field(default_factory=list)  # links, modes, times
    programs: list[tuple[str, bool]] = field(default_factory=list)  # (program, started by DWN1's git)
    network: list[str] = field(default_factory=list)
    layer_writes_outside: list[str] = field(default_factory=list)

    def changes(self) -> list[Any]:
        return [*self.writes, *self.made, *self.renames, *self.removed, *self.other]


_WATCHING: list[Seen] = []
_WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_TRUNC
_GIT_FILE = os.sep + os.path.join("poisson_graph", "downstream", "_git.py")
_NETWORK = ("socket.connect", "socket.bind", "socket.getaddrinfo", "socket.gethostbyname",
            "socket.gethostbyaddr", "socket.sendto", "socket.sendmsg", "http.client.connect",
            "urllib.Request", "ftplib.connect", "smtplib.connect")  # fmt: skip


def _text(value: Any) -> str:
    try:
        return os.fsdecode(value) if isinstance(value, (str, bytes, os.PathLike)) else repr(value)
    except Exception:  # pragma: no cover - a hook must never raise
        return repr(value)


def _from_dwn1_git() -> bool:
    frame = sys._getframe(2)
    while frame is not None:
        if frame.f_code.co_filename.endswith(_GIT_FILE):
            return True
        frame = frame.f_back
    return False


def _hook(event: str, args: tuple[Any, ...]) -> None:
    if not _WATCHING:
        return
    seen = _WATCHING[-1]
    try:
        if event == "open":
            path, mode, flags = args[0], args[1], args[2]
            writing = (isinstance(mode, str) and any(ch in mode for ch in "wax+")) or (
                mode is None and isinstance(flags, int) and flags & _WRITE_FLAGS
            )
            if writing and isinstance(path, (str, bytes, os.PathLike)):
                name = _text(path)
                if name != os.devnull:
                    seen.writes.append(name)
                    under = os.sep + os.path.join(".poisson", "upstream") + os.sep
                    if under in name and SPY.in_write_layer == 0:
                        seen.layer_writes_outside.append(name)
        elif event == "os.mkdir":
            seen.made.append(_text(args[0]))
        elif event == "os.rename":
            seen.renames.append((_text(args[0]), _text(args[1])))
        elif event in ("os.remove", "os.rmdir"):
            seen.removed.append(_text(args[0]))
        elif event in ("os.symlink", "os.link", "os.chmod", "os.chown", "os.truncate", "os.utime"):
            seen.other.append((event, _text(args[0])))
        elif event in ("subprocess.Popen", "os.system", "os.exec", "os.posix_spawn", "os.spawn",
                       "os.startfile", "os.fork", "os.forkpty"):  # fmt: skip
            program = _text(args[0]) if args else event
            if event == "subprocess.Popen" and isinstance(args[1], (list, tuple)) and args[1]:
                program = _text(args[1][0])
            seen.programs.append((program, event == "subprocess.Popen" and _from_dwn1_git()))
        elif event in _NETWORK:
            seen.network.append(event)
    except Exception:  # pragma: no cover - a hook must never raise
        pass


_HOOKED = False


def install_watch() -> None:
    global _HOOKED
    if not _HOOKED:
        sys.addaudithook(_hook)
        _HOOKED = True


@contextlib.contextmanager
def watch() -> Iterator[Seen]:
    """Record what this process does to files, programs and the network inside the block."""
    seen = Seen()
    _WATCHING.append(seen)
    try:
        yield seen
    finally:
        _WATCHING.remove(seen)


def tree(root: Path) -> dict[str, Any]:
    """Every file, folder and link under a folder: its kind, and a file's bytes."""
    out: dict[str, Any] = {}
    for folder, names, held in os.walk(root, followlinks=False):
        for name in [*names, *held]:
            path = os.path.join(folder, name)
            key = os.path.relpath(path, root)
            if os.path.islink(path):
                out[key] = ("link", os.readlink(path))
            elif os.path.isdir(path):
                out[key] = ("folder",)
            else:
                with open(path, "rb") as handle:
                    out[key] = ("file", hashlib.sha256(handle.read()).hexdigest())
    return out


# --- markers ----------------------------------------------------------------------------------------

#: Planted wherever a name can be: F7.24 looks for each in every sentence, in any letter case.
MARKER = "zqmarker7f3a"


def marked(text: str) -> bool:
    return MARKER in text.lower()


# --- answers poisson-graph 0.1.0 cannot give, built from its own public names ---------------------


def retally(walk: Any, m: Any, counts: Any) -> Any:
    """DWN1's counts for another walk of the map, by DWN1's own definitions."""
    import dataclasses

    import poisson_graph.map as sysmap

    kind = {one.id: one.kind for one in m.nodes}
    status = {entry.node: entry.status for entry in walk.changed}
    kinds = [one for one in sysmap.NODE_KINDS if one != "scenario"]
    rows = walk.scenarios
    return dataclasses.replace(
        counts,
        connected=walk.connected,
        core=len(walk.core) > 0,
        changed=len(status),
        changed_by_kind={k: sum(1 for n in status if kind.get(n) == k) for k in kinds},
        reaches={
            k: sum(1 for d in walk.downstream if kind.get(d.node) == k and d.node not in status)
            for k in kinds
        },
        scenarios={
            **counts.scenarios,
            "classified": walk.connected,
            "reached": sum(1 for r in rows if r.outcome == "reached"),
            "not_seen": sum(1 for r in rows if r.outcome == "not_seen"),
            "unknown": sum(1 for r in rows if r.outcome == "unknown"),
            "unknown_by_reason": {
                why: sum(1 for r in rows if r.outcome == "unknown" and r.reason == why)
                for why in sysmap.UNKNOWN_REASONS
            },
            "with_runs": sum(1 for r in rows if r.runs > 0),
        },
        statuses={one: sum(1 for held in status.values() if held == one) for one in sysmap.STATUSES},
        not_on_map=len(walk.not_on_map),
        pending=len(walk.pending),
        dead_ends=len(walk.dead_ends),
        cycles=len(walk.cycles),
    )


def rewalked(answer: Any, walk: Any, m: Any) -> Any:
    """One of DWN1's answers with another walk and map in it, its counts and receipt remade."""
    import dataclasses

    import poisson_graph.map as sysmap

    return dataclasses.replace(
        answer,
        walk=walk,
        map=m,
        counts=retally(walk, m, answer.counts),
        receipt=sysmap.receipt(walk, m=m),
    )


def with_a_stale_link(answer: Any, touched: Mapping[str, list[tuple[str, datetime]]]) -> Any:
    """The answer DWN1 would give were a link on the path marked out of date."""
    import poisson_graph.map as sysmap

    m = sysmap.mark_stale(answer.map, touched=touched, changed_at={})
    changed = sysmap.changed_from_node(m, name=answer.asked.name, change_kind=answer.asked.change_kind)
    walk = sysmap.walk(
        m, door="node", changed=changed, min_runs=answer.asked.min_runs,
        core_changed_at=answer.layer.core_changed_at, change_set=None, unmatched_paths=(),
        declaration_changed=False,
    )  # fmt: skip
    return rewalked(answer, walk, m)


def naming_another_environment(answer: Any) -> Any:
    """The answer DWN1 would give for a change that names another environment than the map's."""
    import poisson_graph.map as sysmap

    change = sysmap.Changed(
        name=answer.asked.name, change_kind="code_deploy", environment="production", keys=("k1",), events=()
    )
    walk = sysmap.walk(
        answer.map, door="changes", changed=[change], min_runs=answer.asked.min_runs,
        core_changed_at=None, change_set=None, unmatched_paths=(), declaration_changed=False,
    )  # fmt: skip
    return rewalked(answer, walk, answer.map)


def with_rows_in_the_map(answer: Any) -> Any:
    """The answer DWN1 gives from a map file's own rows: the run layer's state is `in_map`."""
    import dataclasses

    return dataclasses.replace(answer, layer=dataclasses.replace(answer.layer, state="in_map", id=None))
