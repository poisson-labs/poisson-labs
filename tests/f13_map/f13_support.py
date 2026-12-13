"""What the tests of O18's server side share: a lab through the server's loader, the fixture
repo's git history changed for one test, the change library's map changed for one test in the
library's own shape, and the commit counts worked out a second way.

The fixture's map, `declared` and envelopes are poisson-graph's own documents (contract tests
1.1.4). A part's files are read from its node: `repo`, `paths` and `versions[].files`.
Nothing here reads a key the library does not print.

It builds on the server's own tests' support (`tests/f0_server/f0_support.py`): the same lab,
the same loader, the same stand-in tools. It shares no code with any build.
"""

from __future__ import annotations

import copy
import json
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping

import f0_support
from f0_support import Lab, q, stamp, moved  # noqa: F401

REPO = Path(__file__).resolve().parents[2]
UTC_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
FACTS = {"changed_since_baseline", "ended_here", "changes", "commits"}
WINDOW_DAYS = 30
#: The kinds whose `paths` are their own code (the change library's rule).
CODE_KINDS = ("agent", "service", "job", "shared")
AUTHOR = {"GIT_AUTHOR_NAME": "Fixture Author", "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
          "GIT_COMMITTER_NAME": "Fixture Author", "GIT_COMMITTER_EMAIL": "fixture@example.invalid"}


def utc(text: str) -> datetime:
    return datetime.strptime(text, UTC_FORMAT).replace(tzinfo=timezone.utc)


def stamp_utc(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).strftime(UTC_FORMAT)


# ---------------------------------------------------------------- git, by the tests' own hand

def git(repo: Path, *args: str, at: datetime | None = None, check: bool = True) -> str:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(AUTHOR, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull)
    if at is not None:
        env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = stamp_utc(at)
    done = subprocess.run(["git", "-C", str(repo), "-c", "commit.gpgsign=false", *args], env=env, capture_output=True, text=True)
    if check and done.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed in {repo}: {done.stderr.strip()}")
    return done.stdout.strip()


def write(repo: Path, files: Mapping[str, str]) -> None:
    for rel, text in files.items():
        path = repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def commit(repo: Path, files: Mapping[str, str], at: datetime, message: str = "a test's commit") -> str:
    """One commit that writes these files, with its committer time `at`."""
    write(repo, files)
    git(repo, "add", "--", *files)
    git(repo, "commit", "-q", "-m", message, at=at)
    return git(repo, "rev-parse", "HEAD")


def head(repo: Path) -> str:
    return git(repo, "rev-parse", "HEAD")


def new_repo(folder: Path, files: Mapping[str, str], at: datetime) -> str:
    folder.mkdir(parents=True)
    git(folder, "init", "-q", "-b", "main")
    return commit(folder, files, at, "start")


# ---------------------------------------------------------------- which files are a part's, a second way

def has_files(node: Mapping[str, Any], here: str | None) -> bool:
    """Whether the server looks at any file for this node: it is in the repo this checkout is,
    and it is code (its `paths`, or the whole repo with none) or one of its versions names a file."""
    if here is None or node.get("repo") != here:
        return False
    return node["kind"] in CODE_KINDS or any(v.get("files") for v in node.get("versions", ()))


def is_parts(node: Mapping[str, Any], path: str) -> bool:
    """Whether a file of this checkout is the node's: a declared path that is the file's or a
    folder above it (every file, with no declared path), or a file one of its versions names."""
    if node["kind"] in CODE_KINDS:
        paths = [p.rstrip("/") for p in node.get("paths", ())]
        if not paths or any(path == p or path.startswith(p + "/") for p in paths):
            return True
    return any(path in (v.get("files") or ()) for v in node.get("versions", ()))


def _tree(repo: Path, sha: str) -> dict[str, str]:
    """Every file a commit holds, with its blob."""
    out = {}
    for line in git(repo, "ls-tree", "-r", sha).splitlines():
        meta, path = line.split("\t", 1)
        out[path] = meta.split()[2]
    return out


def expected_commits(repo: Path, node: Mapping[str, Any], here: str | None, now: datetime) -> dict | None:
    """A node's `commits`, worked out without `git log`'s own path filter or date filter:
    every commit reachable from HEAD, its committer time within the 30 days before `now`,
    in which one of the node's files differs from what every parent holds there (so a merge
    counts only when it itself changes one). A file gone counts
    as differing; a commit with no parent changes what it holds. `None` for a node with no files."""
    if not has_files(node, here):
        return None
    since = now - timedelta(days=WINDOW_DAYS)
    times = []
    for line in git(repo, "rev-list", "--format=%H %ct %P", "HEAD").splitlines():
        if line.startswith("commit "):
            continue
        sha, seconds, *parents = line.split()
        when = datetime.fromtimestamp(int(seconds), timezone.utc)
        if not (since <= when <= now):
            continue
        mine, theirs = _tree(repo, sha), [_tree(repo, p) for p in parents]
        paths = [path for path in set(mine).union(*theirs) if is_parts(node, path)]
        if any(all(mine.get(path) != t.get(path) for t in theirs) for path in paths):
            times.append(when)
    return {"count": len(times), "window_days": WINDOW_DAYS, "last_at": stamp_utc(max(times)) if times else None}


# ---------------------------------------------------------------- the fixture, changed before it is loaded

def edit_json(file: Path, change: Callable[[Any], Any]) -> None:
    doc = json.loads(file.read_text(encoding="utf-8"))
    got = change(doc)
    file.write_text(json.dumps(doc if got is None else got, indent=2) + "\n", encoding="utf-8")


def edit_manifest(folder: Path, change: Callable[[dict], Any]) -> None:
    edit_json(folder / "fixture.json", change)


def baseline_at_head(folder: Path) -> None:
    """The fixture states a made-up commit for its runs, one the fixture's repo does not hold.
    For the tests of `changed_since_baseline` the baseline ran on the repo's own HEAD, as built."""
    sha = head(folder / "repo")

    def change(m: dict) -> None:
        for run in m["prove"]["runs"]:
            if run.get("commit"):
                run["commit"]["sha"] = sha
        if m["prove"]["baseline"].get("commit"):
            m["prove"]["baseline"]["commit"]["sha"] = sha

    edit_manifest(folder, change)


def keep_comparisons(folder: Path, count: int) -> None:
    """Leave the fixture its `count` oldest comparisons, so another one is the latest."""

    def change(m: dict) -> None:
        kept = m["prove"]["comparisons"][:count]
        m["prove"]["comparisons"] = kept
        m["prove"]["baseline"]["comparisons"] = [c["name"] for c in kept]

    edit_manifest(folder, change)


def edit_map(folder: Path, change: Callable[[dict], Any]) -> None:
    """Change the map the change library hands the server. The library's answer holds the map
    twice, as its `map` object and inside the envelope it prints; both are changed alike, so a
    server may read either."""
    edit_json(folder / "upstream" / "system_map.json", change)
    for envelope in sorted((folder / "upstream" / "downstream").glob("*.json")):
        doc = json.loads(envelope.read_text(encoding="utf-8"))
        got = change(doc["map"])
        if got is not None:
            doc["map"] = got
        envelope.write_text(json.dumps(doc) + "\n", encoding="utf-8")


def node(doc: dict, node_id: str) -> dict:
    return next(n for n in doc["nodes"] if n["id"] == node_id)


def set_paths(folder: Path, node_id: str, paths: list[str], repo: str | None = None) -> None:
    """Set a node's `paths` (and its `repo`), as the library would print another declaration."""

    def change(doc: dict) -> None:
        entry = node(doc, node_id)
        entry["paths"] = sorted(paths)
        if repo:
            entry["repo"] = repo

    edit_map(folder, change)


#: What poisson-graph 0.1.0 prints of a node, by kind, for the keys that differ by kind. Read
#: from the library's own output (the fixture's map, and a run of the library on a prompt
#: and a model). A test's own node is one of these with its name, repo, paths and files.
_VERSION = {"deploys": None, "files": [], "read": None, "key": None}
NODE_KINDS = {
    "agent": {"code": True, "core": False, "unit": True, "version": {**_VERSION, "change_kind": "code_deploy", "source": "git", "deploys": "branch", "how": "tree"}},
    "service": {"code": True, "core": False, "unit": True, "version": {**_VERSION, "change_kind": "code_deploy", "source": "git", "deploys": "branch", "how": "container"}},
    "prompt": {"code": True, "core": True, "unit": True, "version": {**_VERSION, "change_kind": "prompt", "source": "setup", "read": "hash", "how": "tree"}},
    "model": {"code": False, "core": True, "unit": True, "version": {**_VERSION, "change_kind": "model", "source": "measurement", "how": "snapshot"}},
    "tool": {"code": True, "core": False, "unit": False, "version": None},
}


def add_node(doc: dict, kind: str, name: str, *, repo: str | None = None, paths: Iterable[str] = (), files: Iterable[str] = (),
             names: Iterable[str] = (), origin: str = "declared") -> None:
    """Add a node in the shape the library prints, in the map's own order (by id)."""
    said = NODE_KINDS[kind]
    version = copy.deepcopy(said["version"])
    if version is not None:
        version["files"] = sorted(files)
        if kind == "prompt" and not version["files"]:
            version.update(source="measurement", read=None)     # a prompt no file is read for, as the library prints it
    made = {"id": f"{kind}:{name}", "kind": kind, "name": name, "names": sorted(names), "code": said["code"], "core": said["core"],
            "role": None, "repo": repo, "paths": sorted(paths), "form": None, "unit": name if said["unit"] else None,
            "versions": [version] if version else [], "origins": [origin]}
    assert set(made) == set(doc["nodes"][0]), "the test's node has not the keys the library prints"
    doc["nodes"].append(made)
    doc["nodes"].sort(key=lambda n: n["id"])


def add_edge(doc: dict, dependent: str, dependency: str, relation: str = "served_by") -> None:
    """Add an edge in the shape the library prints, copied from one the map holds."""
    made = copy.deepcopy(next(e for e in doc["edges"] if e["relation"] == "served_by"))
    made.update(dependent=dependent, dependency=dependency, relation=relation)
    for o in made["origins"]:
        o.update(cited=[], cited_count=0)
    doc["edges"].append(made)
    doc["edges"].sort(key=lambda e: (e["dependent"], e["dependency"], e["relation"]))


def mutations(*steps: Callable[[Path], None]) -> Callable[[Path], None]:
    def mutate(folder: Path) -> None:
        for step in steps:
            step(folder)

    return mutate


# ---------------------------------------------------------------- a lab, and O18

class MapLab(Lab):
    """A lab of the server's own tests, with O18 at hand."""

    @property
    def now(self) -> datetime:
        return self.backend.clock()

    def o18(self, **query: Any) -> Any:
        return self.api.get(f"/systems/{self.s}/map", query=query or None)

    def map(self) -> dict:
        return json.loads(self.o18().must_be(200).raw)

    def facts(self, body: dict | None = None) -> dict[str, dict]:
        """O18's four facts, by the node's id, for every node of the map it carries."""
        body = body or self.map()
        return {n["id"]: body["nodes"][n["id"]] for n in body["map"]["nodes"]}

    @property
    def here(self) -> str | None:
        """The declared repo this checkout is, as the registration says it."""
        return self.fx.registration["here"]

    def printed(self) -> dict:
        """The map as the change library handed it to the server."""
        return json.loads((self.fx.folder / "upstream" / "system_map.json").read_text(encoding="utf-8"))

    def expected_commits(self, now: datetime) -> dict[str, dict | None]:
        """Every node's `commits`, worked out the tests' own way from the map and the repo."""
        return {n["id"]: expected_commits(self.folder, n, self.here, now) for n in self.printed()["nodes"]}

    def listed(self) -> list[dict]:
        """The comparisons O32 lists, newest first as it lists them."""
        return self.api.items(f"/systems/{self.s}/comparisons")



# ---------------------------------------------------------------- the change library, by the files asked

class WalkByFiles:
    """Over the loader's stand-in change library: a `files` ask is answered by the files asked.

    The loader's own stand-in gives one envelope for every `files` ask, so it cannot show
    whether a node was reached from a comparison's own files. This one answers from a table a
    test gives: `{file: [the ids of the nodes the walk reaches]}`. Its walk deliberately
    disagrees with the map's edges, so a server that walks the map itself is seen.

    The envelope stays the library's own, as it printed it for a files ask; only `walk.downstream`
    is replaced, each entry in the library's own shape (`{node, reached_from, through_async, via,
    through_stale}`). The library's `walk.downstream` holds the changed node itself too, and so
    may a table here.
    """

    def __init__(self, lab: MapLab, table: Mapping[str, list[str]]):
        import poisson_graph.downstream as dwn1

        self.lab, self.table, self.dwn1 = lab, dict(table), dwn1
        self.library = lab.backend.library
        self.asked: list[list[str]] = []
        self._loaders = self.library.downstream
        dwn1.downstream = self.downstream

    def downstream(self, **call: Any) -> Any:
        ask = call["ask"]
        answer = self._loaders(**call)
        if not isinstance(ask, self.dwn1.AskFiles):
            return answer
        folder = str(self.lab.folder)
        paths = [os.path.relpath(p, folder) if os.path.isabs(p) else p for p in getattr(ask, "paths", ())]
        self.asked.append(paths)
        doc = json.loads(answer.text)
        reached: list[str] = []
        for p in paths:
            reached += [n for n in self.table.get(p, []) if n not in reached]
        shape = {"reached_from": [], "through_async": False, "via": [], "through_stale": False}
        doc["walk"]["downstream"] = [{"node": n, **shape} for n in sorted(reached)]
        answer.text = json.dumps(doc)
        return answer


# ---------------------------------------------------------------- the shared contract tests the invariants name

class SharedMap:
    """The shared tests F13's invariants name, run once through the server's loader in a process
    of their own, and no other shared test."""

    NAMED = ("OT59", "OT83", "OT84", "LT13", "OT44")

    def __init__(self, tmp: Path):
        self.tmp = tmp
        self._outcomes: dict[str, str] | None = None
        self.output = ""

    @property
    def outcomes(self) -> dict[str, str]:
        if self._outcomes is None:
            report = self.tmp / "shared.xml"
            done = subprocess.run(
                [sys.executable, "-m", "pytest", "--pyargs", "poisson_contract_tests.tests", f"--contract-loader={f0_support.LOADER}",
                 "-q", "-p", "no:cacheprovider", "-k", " or ".join(f"{name}_" for name in self.NAMED),
                 f"--junitxml={report}", f"--basetemp={self.tmp / 'tmp'}"],
                cwd=str(REPO), env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}, capture_output=True, text=True)
            self.output = done.stdout[-6000:] + done.stderr[-2000:]
            assert report.is_file(), f"the shared contract tests did not run:\n{self.output}"
            found: dict[str, str] = {}
            for case in ET.parse(report).getroot().iter("testcase"):
                match = re.match(r"test_([OL]T\d+)_", case.get("name", ""))
                if match:
                    kinds = {child.tag for child in case}
                    found[match.group(1)] = next((k for k in ("failure", "error", "skipped") if k in kinds), "passed")
            self._outcomes = found
        return self._outcomes

    def holds(self, *ids: str) -> None:
        got = self.outcomes
        wrong = {i: got.get(i, "not run") for i in ids if got.get(i) != "passed"}
        assert not wrong, f"the shared contract tests the server does not hold: {wrong}\n{self.output[-1500:]}"


def inside_git(repo: Path) -> dict[str, str]:
    """Every file inside the checkout's `.git`, with the digest of its bytes."""
    import hashlib

    return {p.relative_to(repo).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted((repo / ".git").rglob("*")) if p.is_file()}


def numbers_outside(value: Any, path: tuple = ()) -> list[tuple[tuple, Any]]:
    """Every number in a document with the path to it; a boolean is not a number."""
    out = []
    if isinstance(value, bool) or value is None or isinstance(value, str):
        return out
    if isinstance(value, (int, float)) or type(value).__name__ == "Decimal":
        return [(path, value)]
    if isinstance(value, dict):
        for k, v in value.items():
            out += numbers_outside(v, path + (k,))
    elif isinstance(value, list):
        for i, v in enumerate(value):
            out += numbers_outside(v, path + (i,))
    return out
