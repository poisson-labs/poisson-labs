"""The server's side of the system map, `GET /systems/{system}/map`.

The map is the change library's own document, carried as printed with `declared` beside it.
Beside both, for every node of the map, four facts: whether the part's files changed since the
baseline, how many unresolved conversations of the latest change ended at it, which of the
listed comparisons touched or reached it, and how often its files were committed in the last 30
days. And `checkout`: what git was read from.

A part's files are read from its node in the map, as the change library prints it: the node's
`repo`, its `paths`, and the `files` of each of its `versions`. The rule is the
library's own, the one its downstream walk places a changed file by. No key is read that the
library does not print: there is no `declared.parts`, and no `tools` key on a node.

The facts about files are read from git in the system's folder at each call, and git is only
ever read: nothing is written under `.git`, the index among it, and nothing is kept between
calls. A count here is a count of records. None is a verdict.
"""

from __future__ import annotations

import ast
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from . import _files as files
from . import _setup as setups
from . import _tools as tools
from . import _wire as wire

WINDOW_DAYS = 30
#: git, asked about paths exactly as they are written, and answering with names as they are.
EXACT = ("--literal-pathspecs", "-c", "core.quotepath=false", "-c", "log.showRoot=true")
#: One commit's line of the log, as `commits` asks for it, told from a file's name.
COMMIT = re.compile(r"\x01[0-9a-f]{40,64}\t([0-9]+)")
RAN = f"poisson-graph downstream --file {files.SETUP_NAME} --setup {files.SETUP_NAME} --environment {tools.ENVIRONMENT}"


#: The kinds whose `paths` are their own code (the change library's rule).
CODE_KINDS = ("agent", "service", "job", "shared")
SERVED_BY = "served_by"


class Part:
    """The files of one node of the repo this checkout is, read from the node as the
    change library prints it. Nothing is matched by likeness, no pattern is expanded, and no
    path is given a nearest part: a path is compared as text, as git prints it from the
    checkout's top."""

    def __init__(self, node: dict[str, Any]) -> None:
        code = node.get("kind") in CODE_KINDS
        declared = node.get("paths") if code and isinstance(node.get("paths"), list) else []
        #: A `/` at the end of a declared path changes nothing.
        self.paths = [p.rstrip("/") for p in declared if isinstance(p, str) and p.rstrip("/")]
        #: A code node with no path of its own has every file of the repo.
        self.whole = code and not declared
        versions = node.get("versions") if isinstance(node.get("versions"), list) else []
        self.named = {f for v in versions if isinstance(v, dict) and isinstance(v.get("files"), list)
                      for f in v["files"] if isinstance(f, str) and f}

    def has_any(self) -> bool:
        """Whether the rule gives this node a file at all. A prompt whose version is read from
        no file, say, has none though it names this repo."""
        return self.whole or bool(self.paths) or bool(self.named)

    def has(self, path: str) -> bool:
        """A declared path that is the file's, or a folder above it; or exactly a file one of
        the node's versions names."""
        if self.whole or path in self.named:
            return True
        return any(path == p or path.startswith(p + "/") for p in self.paths)


class Asked:
    """What the change library says of a system's setup: its map as printed, what the setup
    declares, and the files of each node of the repo this checkout is."""

    def __init__(self, lab: Any, folder: Path) -> None:
        self.folder = folder
        self.record = lab.registration(folder)
        self.here = self.record.get("here") if self.record is not None else None
        self.dwn1, map_module = tools.library()
        own = str(folder / files.SETUP_NAME)
        answer = tools.ask_downstream(tools.downstream_call(folder, self.record, self.dwn1.AskFiles(paths=(own,), repo_paths=()), None))
        self.map = wire.loads_exact(map_module.to_json(answer.map))
        self.plain = wire.plain(self.map)
        declared = answer.declared
        if not isinstance(declared, (dict, list)):
            declared = wire.plain(wire.loads_exact(self.dwn1.to_json(answer))).get("declared")
        self.declared = declared
        #: The repo this checkout is: the one the registration names, and with none named there,
        #: the one the library says the setup file puts the agent in.
        self.home = self.here or getattr(getattr(answer, "asked", None), "home", None)
        #: Only a node whose `repo` is the repo this checkout is has files the server looks at,
        #: by its id. With `here` not known, no node has.
        self.parts: dict[str, Part] = {}
        if isinstance(self.here, str) and self.here:
            for node in self.nodes():
                if node.get("repo") == self.here:
                    part = Part(node)
                    if part.has_any():
                        self.parts[node["id"]] = part
        self.checkout = tools.is_checkout(folder)
        #: Where git names a file from, and where a declared path begins: the checkout's top.
        self.top = (tools.checkout_top(folder) or folder) if self.checkout else folder

    def nodes(self) -> list[dict[str, Any]]:
        return [n for n in self.plain.get("nodes") or [] if isinstance(n, dict) and isinstance(n.get("id"), str)]

    def asked_of_git(self) -> list[str]:
        """The paths git is asked about: every path a part names, each matched as written. None
        at all when some part has the whole repo, so git is asked about every file."""
        if any(part.whole for part in self.parts.values()):
            return []
        return ["--", *sorted({p for part in self.parts.values() for p in (*part.paths, *part.named)})]

    def served(self) -> dict[str, set[str]]:
        """For each node, the names of the tools it serves: the map holds each as an edge from
        the tool's node to it whose relation is `served_by`. No other relation says so."""
        by_id = {n["id"]: n for n in self.nodes()}
        out: dict[str, set[str]] = {}
        for edge in self.plain.get("edges") or []:
            if not isinstance(edge, dict) or edge.get("relation") != SERVED_BY:
                continue
            tool, served_by = by_id.get(edge.get("dependent")), edge.get("dependency")
            if tool is not None and tool.get("kind") == "tool" and isinstance(tool.get("name"), str) and isinstance(served_by, str):
                out.setdefault(served_by, set()).add(tool["name"])
        return out

    def agents(self) -> dict[str, set[str]]:
        """For each node, the names its agents go by in a run, read from the code: each line the
        setup file cites for the part, in this repo, that builds something with a name written out
        (`refunds = Agent(name="Refunds Agent", ...)`), as a step is named by it. A name that is not
        written there, or a line that has moved, says nothing."""
        out: dict[str, set[str]] = {}
        trees: dict[str, ast.Module | None] = {}
        for node_id, cites in self.declared.items() if isinstance(self.declared, dict) else ():
            for cite in cites if isinstance(cites, (list, tuple)) else ():
                repo, _, place = str(cite).partition(":")
                path, _, line = place.rpartition(":")
                if repo != self.home or not path.endswith(".py") or not (line.isascii() and line.isdigit()):
                    continue
                if path not in trees:
                    trees[path] = self.code(path)
                name = tools._written_name(built_at(trees[path], int(line)))
                if name is not None:
                    out.setdefault(node_id, set()).add(name)
        return out

    def code(self, path: str) -> ast.Module | None:
        """A Python file of the checkout, read and never run, or `None`."""
        file = self.top / path
        try:
            if not file.resolve().is_relative_to(self.top.resolve()):
                return None
            return ast.parse(file.read_bytes())
        except (OSError, SyntaxError, ValueError, RecursionError):
            return None

    # ---- changed since the baseline

    def changed(self, commit: Any) -> dict[str, bool] | None:
        """For each node with files, by its id, whether any of them differs between the
        baseline's commit and the working tree as it stands: committed since, staged, unstaged,
        removed or untracked, and not an untracked file git ignores. `None` when that cannot be
        read: no checkout, no commit for the baseline, or a commit this checkout does not hold."""
        sha = commit.get("sha") if isinstance(commit, dict) else None
        if not self.checkout or not isinstance(sha, str) or not sha or not self.parts:
            return None
        if tools.git(self.top, "cat-file", "-e", f"{sha}^{{commit}}") is None:
            return None
        asked = self.asked_of_git()
        committed = tools.git(self.top, *EXACT, "diff", "-z", "--name-only", "--no-renames", sha, "HEAD", *asked)
        standing = tools.git(self.top, *EXACT, "status", "-z", "--porcelain=v1", "--untracked-files=all", "--no-renames", *asked)
        if committed is None or standing is None:
            return None
        since = {path for path in committed.split("\0") if path}
        uncommitted = {entry[3:] for entry in standing.split("\0") if len(entry) > 3}
        # A file committed since the baseline and then edited may stand as the baseline had it.
        back = {path for path in since & uncommitted if self.stands_as_at(sha, path)}
        skipped = tools.nobodys(self.top, self.folder, since | uncommitted)
        paths = {path for path in (since | uncommitted) - back if not skipped(path)}
        return {node_id: any(part.has(path) for path in paths) for node_id, part in self.parts.items()}

    def stands_as_at(self, sha: str, path: str) -> bool:
        """Whether the working tree's file is, byte for byte as git would store it, the one the
        commit holds at that path; or neither holds one. Asked without writing an object."""
        held = tools.git(self.top, "rev-parse", "--verify", "--quiet", "--end-of-options", f"{sha}:{path}")
        file = self.top / path
        if not file.is_file() or file.is_symlink():
            return held is None and not file.is_symlink() and not file.exists()
        standing = tools.git(self.top, "hash-object", "--", path)
        return held is not None and standing is not None and held.strip() == standing.strip()

    # ---- commits

    def commits(self, now: datetime) -> dict[str, dict[str, Any]] | None:
        """For each node with files, by its id, the commits reachable from `HEAD`, committed
        within the 30 days before `now`, that themselves change one of its files: a commit counts
        once for a part however many of its files it touches, and a merge counts only when its
        version of a file differs from every parent's. `None` outside a git checkout."""
        if not self.checkout:
            return None
        found: dict[str, list[int]] = {node_id: [] for node_id in self.parts}
        if self.parts:
            # `-c` lists, for a merge, only the files that differ from every parent. With `-z` a name
            # is as git holds it, whatever it is made of, and ends at a NUL, as each commit's line does.
            printed = tools.git(self.top, *EXACT, "log", "-z", "--full-history", "-c", "--name-only", "--no-renames",
                                "--format=%x01%H%x09%ct", "HEAD", *self.asked_of_git())
            since, until = (now - timedelta(days=WINDOW_DAYS)).timestamp(), now.timestamp()
            made: list[tuple[int, list[str]]] = []
            for piece in (printed or "").split("\0"):
                line = COMMIT.fullmatch(piece)
                if line is not None:
                    made.append((int(line.group(1)), []))
                elif piece and made:
                    # A commit's first name comes after the line end that sets its names apart.
                    made[-1][1].append(piece if made[-1][1] else piece.removeprefix("\n"))
            for stamp, paths in made:
                if not since <= stamp <= until:
                    continue
                for node_id, part in self.parts.items():
                    if any(part.has(path) for path in paths):
                        found[node_id].append(stamp)
        return {node_id: {"count": len(times), "window_days": WINDOW_DAYS,
                          "last_at": wire.utc(datetime.fromtimestamp(max(times), tz=UTC)) if times else None}
                for node_id, times in found.items()}

    # ---- what a comparison's files reach

    def reached(self, changed_files: tuple[str, ...]) -> set[str]:
        """The ids of the nodes in the change library's downstream walk from these files: the
        `walk.downstream` of the same answer `POST /systems/{system}/downstream` gives for
        `ask: "files"`. The map's edges are
        never walked here. Empty when the library refuses."""
        try:
            ask = self.dwn1.AskFiles(paths=tuple(str(self.top / f) for f in changed_files), repo_paths=())
            answer = tools.ask_downstream(tools.downstream_call(self.folder, self.record, ask, None))
            doc = wire.plain(wire.loads_exact(self.dwn1.to_json(answer)))
        except wire.Refuse:
            return set()
        walk = doc.get("walk") if isinstance(doc, dict) else None
        if not isinstance(walk, dict):
            return set()
        return {one["node"] for one in walk.get("downstream") or [] if isinstance(one, dict) and isinstance(one.get("node"), str)}


def built_at(tree: ast.Module | None, line: int) -> str | None:
    """The `name` written out in the call whose statement stands at this line."""
    for node in ast.walk(tree) if tree is not None else ():
        if isinstance(node, (ast.Assign, ast.AnnAssign, ast.Return, ast.Expr)) and isinstance(node.value, ast.Call) \
                and node.lineno <= line <= (node.end_lineno or node.lineno):
            for given in node.value.keywords:
                if given.arg == "name" and isinstance(given.value, ast.Constant) and isinstance(given.value.value, str):
                    return given.value.value
    return None


def baseline_commit(lab: Any, slug: str) -> Any:
    held = lab.baseline_job(slug)
    return held["runs"][0].get("commit") if held is not None and held["runs"] else None


def changed_parts(lab: Any, slug: str, folder: Path) -> list[str] | None:
    """The parts changed since the baseline, by name, as the map's `changed_since_baseline` reads
    them from git. `None` before a baseline, and wherever that cannot be read."""
    if lab.baseline_job(slug) is None:
        return None
    try:
        asked = Asked(lab, folder)
        changed = asked.changed(baseline_commit(lab, slug))
    except wire.Refuse as refused:
        if refused.reason in ("record_damaged", "newer_format"):
            raise
        return None
    if changed is None:
        return None
    return sorted({str(n["name"]) for n in asked.nodes() if changed.get(n["id"]) and isinstance(n.get("name"), str)})


def of_an_agent(spans: list[dict[str, Any]] | None, step: dict[str, Any]) -> bool:
    """Whether a step is a model call named by the agent it belongs to, as `tools.step_names`
    names one: a name stands at its span or above it."""
    by_id = {span.get("span_id"): span for span in spans or []}
    node: dict[str, Any] | None = step if step.get("kind") == "llm" else None
    passed: set[int] = set()
    while node is not None and id(node) not in passed:
        if tools._own_name(node) is not None:
            return True
        passed.add(id(node))
        node = by_id.get(node.get("parent_id"))
    return False


def ended_at(lab: Any, slug: str, folder: Path, setup: setups.Setup) -> list[tuple[str, bool]] | None:
    """The last step of each conversation of the latest listed comparison's changed run that did
    not resolve, by its name, and whether that is an agent's name. `None` when there is no listed
    comparison, when it is not read, or when that run captured no steps."""
    listed = lab.listed(slug)
    if not listed or lab.verdict_of(listed[0])["not_read"] is not None:
        return None
    try:
        runs = {r["name"]: r for r in lab.runs(slug, folder)}
        after = runs.get(listed[0]["comparison"]["after"])
        rows = tools.rows(folder, after["prove"]["run_id"]) if after is not None else []
    except wire.Refuse:
        return None
    success = setup.get("outcomes", "success")
    steps = [(row.get("outcome"), tools.spans_of(row)) for row in rows]
    steps = [(outcome, spans, tools.steps_of(spans)) for outcome, spans in steps]
    if not any(held for _, _, held in steps):
        return None
    return [(tools.step_names(spans, held[-1:])[0], of_an_agent(spans, held[-1]))
            for outcome, spans, held in steps if held and outcome != success]


def document(lab: Any, slug: str, folder: Path) -> dict[str, Any]:
    """The map call's answer."""
    setup = lab.setup_of(folder)
    asked = Asked(lab, folder)
    changed = asked.changed(baseline_commit(lab, slug)) if lab.baseline_job(slug) is not None else None
    commits = asked.commits(lab.now())
    ended = ended_at(lab, slug, folder, setup)
    listed = lab.listed(slug)
    walks: dict[tuple[str, ...], set[str]] = {}
    served = asked.served()
    # A row ended at a node when its last step is the node's name, one of the other names it goes
    # by, a tool it serves, or an agent the part's own code names. A tool is a node of its own, so
    # it counts its rows by its name.
    agents = asked.agents() if ended else {}
    known_as = {node["id"]: {node.get("name"), *[n for n in node.get("names") or [] if isinstance(n, str)],
                             *served.get(node["id"], ()), *agents.get(node["id"], ())} for node in asked.nodes()}
    # Where a row ended at an agent that no part is known to hold, every count would leave it out,
    # and the map has no words for that: no count is shown.
    if ended is not None and any(agent and not any(step in names for names in known_as.values()) for step, agent in ended):
        ended = None
    nodes: dict[str, Any] = {}
    for node in asked.nodes():
        node_id = node["id"]
        part = asked.parts.get(node_id)
        changes = []
        for held in listed:
            touched = tuple(f for f in held["comparison"].get("files") or [] if isinstance(f, str))
            if not touched:
                continue            # a comparison whose files are not known is in no part's list
            if part is not None and any(part.has(path) for path in touched):
                how = "touched"
            else:
                if touched not in walks:
                    walks[touched] = asked.reached(touched)
                how = "reached" if node_id in walks[touched] else None
            if how is not None:
                changes.append({"name": held["job"]["name"], "verdict": lab.verdict_of(held)["verdict"], "how": how})
        nodes[node_id] = {
            "changed_since_baseline": changed.get(node_id) if changed is not None else None,
            "ended_here": None if ended is None else sum(1 for step, _ in ended if step in known_as[node_id]),
            "changes": changes,
            "commits": commits.get(node_id) if commits is not None else None,
        }
    shallow = tools.git(folder, "rev-parse", "--is-shallow-repository") if asked.checkout else None
    return {"schema": "poisson.api.map/1", "map": asked.map, "declared": asked.declared, "nodes": nodes,
            "checkout": {"git": asked.checkout, "shallow": (shallow or "").strip() == "true",
                         "here": asked.here if isinstance(asked.here, str) else None},
            "ran": RAN}

