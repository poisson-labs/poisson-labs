"""The stand-in API the map's page tests run against: no server build is needed.

It is the contract tests' own fake backend (`poisson_contract_tests.fake.FakeBackend`, built
from the contract fixture) with four things laid over it:

1. **The dashboard's files, from the package.** `src/poisson_labs/dashboard/index.html` answers
   every path outside `/api/v1` and `/_dashboard/`; every other file of that folder is served at
   `/_dashboard/<its path>`. Each is served with the dashboard's content security policy.
2. **The change library's real documents.** O18's `map` and `declared` and O19's envelope are
   poisson-graph's own, read from `documents/`. O19 answers a `node` ask with the
   envelope the real library printed for that part.
3. **The server's keys.** O7, O18, O19, O20, O22 and O31 carry the keys the real server
   answers with, where the fake's own differ.
4. **A world a test can change** (`standin.world`), a way to stop and start it at the same
   address, a way to hold one call unanswered, and a way to make one call fail.

A page is in a session from its first request: the stand-in asks for no cookie and no token.
Every request is recorded, as the fake records them: `standin.requests`, `standin.got("O19")`.
"""

from __future__ import annotations

import copy
import http.server
import importlib
import json
import mimetypes
import re
import threading
import urllib.parse
from pathlib import Path
from typing import Any, Callable

from poisson_contract_tests import CONTRACT
from poisson_contract_tests.fake import FakeBackend, Seen
from poisson_contract_tests.fixture import Fixture, utc

HERE = Path(__file__).resolve().parent
DOCUMENTS = HERE / "documents"
CSP = "default-src 'self'; form-action 'none'; frame-ancestors 'none'"
#: The fixed sentence the stand-in gives for each refusal word. The page shows the error
#: document's own `sentence`; these are the stand-in's, so a test can tell it was not reworded.
REFUSED = {
    "partial_clone": "This checkout is a partial clone, so what this part reaches cannot be worked out here.",
    "folder_not_own": "The folder of recorded runs holds files that are not Poisson's, so it was not read.",
    "repo_unknown": "Which of the declared repos this checkout is, is not recorded.",
    "layer_damaged": "The file of recorded runs cannot be read.",
}
RAN = ("poisson-graph downstream {name} --setup ~/sandbox/cs-agents/poisson.toml --environment local "
       "--as-of 2026-11-20T09:30:00Z --here cs-agents --min-runs 30")
MAP_RAN = "poisson-graph map --setup ~/sandbox/cs-agents/poisson.toml --environment local"


def dashboard_folder() -> Path:
    """Where the build keeps the dashboard's files."""
    return Path(importlib.import_module("poisson_labs").__file__).resolve().parent / "dashboard"


def envelope(name: str, layer: str = "runs") -> dict:
    """The real library's envelope for a `node` ask of the part of that name."""
    return json.loads((DOCUMENTS / layer / f"{name}.json").read_text(encoding="utf-8"))


def real_map(layer: str = "runs") -> dict:
    return envelope("pricing", layer)["map"]


def real_declared(layer: str = "runs") -> dict:
    return envelope("pricing", layer)["declared"]


def commits(count: int, last_at: str | None) -> dict:
    return {"count": count, "window_days": 30, "last_at": last_at}


def change(n: int, verdict: str | None, how: str) -> dict:
    return {"name": f"cs-agents-compare-{n}", "verdict": verdict, "how": how}


def facts() -> dict[str, dict]:
    """The four facts O18 gives beside the map, per node id: the default world, "with counts".
    Every value is made up for the tests; the comparisons named are the contract fixture's, with
    the verdicts the fake's O32 lists for them (10 and 11 are not read, so `null`)."""
    none = {"changed_since_baseline": None, "ended_here": None, "changes": [], "commits": None}
    return {
        "agent:cs-agents": {"changed_since_baseline": True, "ended_here": 0,
                            "changes": [change(12, "higher", "touched"), change(10, None, "touched"), change(9, "worse", "reached")],
                            "commits": commits(6, "2026-11-13T09:00:00Z")},
        "model:agent-model": {"changed_since_baseline": None, "ended_here": 0,
                              "changes": [change(12, "higher", "touched")], "commits": None},
        "model:customer-model": {"changed_since_baseline": None, "ended_here": 0, "changes": [], "commits": None},
        "service:pricing": {"changed_since_baseline": False, "ended_here": 0,
                            "changes": [change(9, "worse", "touched"), change(7, "mixed", "touched"), change(3, "no significant change", "reached")],
                            "commits": commits(3, "2026-11-12T09:00:00Z")},
        "service:booking": {"changed_since_baseline": None, "ended_here": 0, "changes": [], "commits": None},
        "tool:quote_refund": {"changed_since_baseline": False, "ended_here": 4,
                              "changes": [change(9, "worse", "reached")], "commits": commits(3, "2026-11-05T09:00:00Z")},
        "tool:get_trip_details": {"changed_since_baseline": False, "ended_here": 2, "changes": [], "commits": commits(0, None)},
        "tool:faq_lookup_tool": {"changed_since_baseline": False, "ended_here": 0, "changes": [],
                                 "commits": commits(1, "2026-10-30T09:00:00Z")},
        "tool:issue_compensation": {"changed_since_baseline": True, "ended_here": 0,
                                    "changes": [change(12, "higher", "reached")], "commits": commits(2, "2026-11-10T09:00:00Z")},
        "scenario:flight_cancellation": dict(none),
        "scenario:refund_request": dict(none),
    }


class MapStandIn(FakeBackend):
    """The stand-in. `world` is everything a test may change before the page reads it:

    map, declared   what O18 carries (the real library's, from `documents/`)
    facts           O18's `nodes`, by node id
    checkout        O18's `checkout`: `{git, shallow, here}`
    ran             O18's `ran`
    layer           "runs" or "no_runs": which of the real library's answers O19 gives
    downstream      None, or a function of O19's body returning an envelope, or
                    ("refused", <word>) for a refusal
    baseline        False: no baseline (O7 says `set_up`, O31 answers 404)
    state, problem  the system's, when not derived from `baseline`
    behind          O9's `behind`
    jobs            O25's items
    """

    def __init__(self, fx: Fixture, **modes: Any):
        self.world: dict[str, Any] = {
            "map": real_map(), "declared": real_declared(), "facts": facts(), "ran": MAP_RAN, "layer": "runs",
            "checkout": {"git": True, "shallow": False, "here": "cs-agents"},
            "downstream": None, "baseline": True, "state": None, "problem": None, "behind": 0, "jobs": [],
        }
        self.files: list[str] = []          #: every path asked for outside /api/v1
        self.failing: dict[str, int] = {}   #: call id -> the status it answers instead
        self._held: dict[str, threading.Event] = {}
        self._port: int | None = None
        self.stopped = False
        super().__init__(fx, "home", **modes)
        self._port = self._server.server_address[1]
        self.origin = f"http://{self.host}"
        # One request a connection: a stopped stand-in must not go on answering over a
        # connection the browser kept open. (The handler class is this instance's own.)
        self._server.RequestHandlerClass.protocol_version = "HTTP/1.0"

    # ---- stopping and starting, at the same address (the "local server stopped" state)

    def stop(self) -> None:
        self._server.shutdown()
        self._server.server_close()
        self.stopped = True

    def resume(self) -> None:
        handler = self._server.RequestHandlerClass
        http.server.ThreadingHTTPServer.allow_reuse_address = True
        self._server = http.server.ThreadingHTTPServer(("127.0.0.1", self._port), handler)
        threading.Thread(target=self._server.serve_forever, daemon=True).start()
        self.stopped = False

    def close(self) -> None:
        for event in self._held.values():
            event.set()
        if not self.stopped:
            super().close()

    # ---- holding a call unanswered, and letting it go (the "loading" state)

    def hold(self, call_id: str) -> None:
        self._held[call_id] = threading.Event()

    def release(self, call_id: str) -> None:
        self._held.pop(call_id).set()

    # ---- what was asked

    def calls(self, *ids: str) -> list[Seen]:
        return [s for s in self.requests if s.call is not None and s.call.id in ids]

    def sent(self) -> list[str]:
        """The id of every call received, in order; a path that is no call of the contract is
        given as its method and path."""
        return [s.call.id if s.call is not None else f"{s.method} {s.path}" for s in self.requests]

    def forget(self) -> None:
        del self.requests[:]

    # ---- serving

    def _handle(self, method: str, target: str, headers: dict, raw: bytes):
        path = urllib.parse.urlsplit(target).path
        if not path.startswith("/api/v1"):
            self.files.append(path)
            return self._file(path)
        return super()._handle(method, target, headers, raw)

    def _file(self, path: str):
        folder = dashboard_folder()
        file = folder / "index.html"
        if path.startswith("/_dashboard/"):
            file = (folder / path.removeprefix("/_dashboard/")).resolve()
            if folder.resolve() not in file.parents or not file.is_file() or file.name == "index.html":
                return 404, "text/plain; charset=utf-8", b"no such file", {"Content-Security-Policy": CSP}
        kind = mimetypes.guess_type(file.name)[0] or "application/octet-stream"
        if kind.startswith("text/") or kind in ("application/javascript", "application/json", "image/svg+xml"):
            kind += "; charset=utf-8"
        return 200, kind, file.read_bytes(), {"Content-Security-Policy": CSP, "Cache-Control": "no-store"}

    def _answer(self, seen: Seen, match: re.Match | None):
        call = seen.call
        if call is not None:
            seen.headers.setdefault("authorization", f"Bearer {self.token}")
            held = self._held.get(call.id)
            if held is not None:
                self._lock.release()
                try:
                    held.wait(60)
                finally:
                    self._lock.acquire()
            if call.id in self.failing:
                return self._error(self.failing[call.id], "internal", "The stand-in was told to fail this call.")
        return super()._answer(seen, match)

    # ---- the map's states that the default world is not

    def first_run(self) -> None:
        """Set up, nothing run: no baseline, no recorded run, so no counts and no marks."""
        w = self.world
        w.update(map=real_map("no_runs"), declared=real_declared("no_runs"), layer="no_runs", baseline=False)
        for entry in w["facts"].values():
            entry.update(changed_since_baseline=None, ended_here=None, changes=[])

    def no_depends(self) -> None:
        """A setup file with no `[depends]` tables: the agent and the tools, as seen in recorded
        runs, and nothing declared."""
        w = self.world
        kept = [n for n in w["map"]["nodes"] if n["kind"] in ("agent", "tool", "scenario")]
        ids = {n["id"] for n in kept}
        for n in kept:
            if n["kind"] != "scenario":
                n["origins"] = ["trace"]
        w["map"]["nodes"] = kept
        w["map"]["edges"] = [e for e in w["map"]["edges"] if e["dependent"] in ids and e["dependency"] in ids]
        for e in w["map"]["edges"]:
            for o in e["origins"]:
                o.update(origin="trace", source="runs", cited=[], cited_count=0)
        w["declared"] = {}
        w["facts"] = {i: {**f, "commits": None, "changed_since_baseline": None} for i, f in w["facts"].items() if i in ids}

    def not_git(self) -> None:
        """The system's folder is not a git checkout: nothing is read from git."""
        w = self.world
        w["checkout"] = {"git": False, "shallow": False, "here": "cs-agents"}
        for entry in w["facts"].values():
            entry.update(commits=None, changed_since_baseline=None)

    def no_commits(self) -> None:
        """A checkout whose parts' files had no commit in the last 30 days."""
        for entry in self.world["facts"].values():
            if entry["commits"] is not None:
                entry["commits"] = commits(0, None)

    def no_setup(self) -> None:
        """The system's folder holds no `poisson.toml`: its `problem` is `folder_missing`."""
        self.world.update(state=None, problem="folder_missing", baseline=False)

    # ---- the calls the map's page stands on, with the server's keys

    def _system(self) -> dict:
        fx, w = self.fx, self.world
        newest = fx.comparisons_newest_first[0] if (self.comparisons and w["baseline"]) else None
        state = None if w["problem"] else w["state"] or ("measured" if newest else "baseline" if w["baseline"] else "set_up")
        latest = None if newest is None else {"name": newest["name"], "verdict": newest["verdict"] if newest["read"] else None,
                                             "created_at": newest["created_at"]}
        changed = sorted(self._name(i) for i, f in w["facts"].items() if f["changed_since_baseline"]) if w["baseline"] else None
        return self._rec("sys", fx.system, utc(fx.now), doc="system", project=None, state=state, problem=w["problem"],
                         baseline={"name": fx.baseline["name"]} if w["baseline"] else None, latest=latest,
                         changed_parts=changed, setup_behind=w["behind"])

    def _name(self, node_id: str) -> str:
        return next((n["name"] for n in self.world["map"]["nodes"] if n["id"] == node_id), node_id)

    def _O9(self, s, m, b):
        return {**super()._O9(s, m, b), "behind": self.world["behind"]}

    def _O18(self, s, m, b):
        w = self.world
        if m["system"] != self.fx.system:
            return self._not_found()
        if w["problem"]:
            return self._error(404, "not_found", "This system's folder holds no setup file.", reason=w["problem"])
        return {"schema": "poisson.api.map/1", "map": w["map"], "declared": w["declared"], "nodes": w["facts"],
                "checkout": w["checkout"], "ran": w["ran"]}

    def _O19(self, s, m, b):
        b, w = b or {}, self.world
        made = w["downstream"](b) if callable(w["downstream"]) else w["downstream"]
        if isinstance(made, tuple) and made[0] == "refused":
            return self._error(409, "refused", REFUSED[made[1]], reason=made[1], next="poisson doctor")
        if made is None:
            if b.get("ask") != "node":
                return self._error(400, "bad_request", "The stand-in answers a part's question, or what a test gave it.")
            try:
                made = envelope(b.get("node", ""), w["layer"])
            except FileNotFoundError:
                return self._error(404, "not_found", "No part of that name is on the map.")
        made = copy.deepcopy(made)
        self.downstream_envelope = copy.deepcopy(made)
        if b.get("brief") is True:
            made.pop("map", None)
            made.pop("walk", None)
        return self._rec("dwn", None, utc(self.fx.now), doc="downstream",
                         ran=RAN.format(name=b.get("node") or "--working-tree"), downstream=made)

    def _plan(self, name: str, body: dict | None = None) -> dict:
        body = body or {}
        plan = super()._plan(name, body)
        kept = self._made.get(name, body)
        plan.update(kind=kept.get("kind", plan["kind"]), from_node=kept.get("from_node"), scenarios=kept.get("scenarios"),
                    made_by="dashboard", job=None, not_ready=None,
                    approve_with={"command": f"poisson approve {name}", "url": f"{self.origin}/{self.fx.system}/runs/{name}"})
        return plan

    @property
    def _made(self) -> dict[str, dict]:
        return self.__dict__.setdefault("_made_plans", {})

    def _O20(self, s, m, b):
        b = b or {}
        self._plans += 1
        word = {"baseline": "base"}.get(b.get("kind", "compare"), b.get("kind", "compare"))
        name = f"{self.fx.system}-{word}-{12 + self._plans}"
        self._made[name] = dict(b)
        return self._plan(name, b)

    def _O21(self, s, m, b):
        return self._list("plan", [self._plan(name) for name in self._made])

    def _O25(self, s, m, b):
        return self._list("job", list(self.world["jobs"]))

    def _O31(self, s, m, b):
        if not self.world["baseline"]:
            return self._error(404, "not_found", "No baseline has been run for this system.", reason="no_baseline")
        return super()._O31(s, m, b)

    def _O32(self, s, m, b):
        if not self.world["baseline"]:
            return {**self._list("comparison", []), "more_on_cloud": None}
        return super()._O32(s, m, b)


# ---------------------------------------------------------------- changing the world's documents

def with_node(world: dict, node_id: str, kind: str, name: str, **more: Any) -> dict:
    """Add one node to the world's map, in the real library's own keys, and its four facts."""
    like = next(n for n in world["map"]["nodes"] if n["kind"] != "scenario")
    node = {**copy.deepcopy(like), "id": node_id, "kind": kind, "name": name, "names": [], "repo": None, "paths": [],
            "versions": [], "origins": ["declared"], **more}
    world["map"]["nodes"].append(node)
    world["facts"][node_id] = {"changed_since_baseline": None, "ended_here": None, "changes": [], "commits": None}
    return node


def with_edge(world: dict, dependent: str, dependency: str, relation: str = "calls", *, stale: bool = False,
              origin: str = "declared") -> dict:
    """Add one edge, in the real library's own keys. `origin="trace"` is an edge only seen in
    runs; `stale=True` is a stale edge."""
    like = copy.deepcopy(world["map"]["edges"][0])
    like.update(dependent=dependent, dependency=dependency, relation=relation, stale=stale)
    like["class"] = "sync"
    for o in like["origins"]:
        o.update(origin=origin, source="setup" if origin == "declared" else "runs", cited=[], cited_count=0)
    world["map"]["edges"].append(like)
    return like


def without_node(world: dict, node_id: str) -> None:
    """Take one node out of the world's map, with its edges, its place in a scenario's reach and
    its facts, so the document is still whole."""
    m = world["map"]
    m["nodes"] = [n for n in m["nodes"] if n["id"] != node_id]
    m["edges"] = [e for e in m["edges"] if node_id not in (e["dependent"], e["dependency"])]
    for row in m["scenarios"]:
        for reach in row["reaches"]:
            reach["nodes"] = [n for n in reach["nodes"] if n != node_id]
    world["facts"].pop(node_id, None)
    world["declared"].pop(node_id, None)


def parts(world: dict) -> list[dict]:
    return [n for n in world["map"]["nodes"] if n["kind"] != "scenario"]


def scenarios(world: dict) -> list[dict]:
    return [n for n in world["map"]["nodes"] if n["kind"] == "scenario"]


def reaches(world: dict, scenario: str) -> set[str]:
    """Every part a scenario went through in recorded runs: the union of its row's `reaches`."""
    return {n for row in world["map"]["scenarios"] if row["scenario"] == scenario for r in row["reaches"] for n in r["nodes"]}


def edge_style(edge: dict) -> str:
    """How an edge is drawn, read onto the library's keys: `dotted` when it is
    stale, `dashed` when no origin of it is `declared` (only seen in runs), else `solid`."""
    if edge.get("stale"):
        return "dotted"
    if not any(o.get("origin") == "declared" for o in edge.get("origins", [])):
        return "dashed"
    return "solid"


def unmatched(n: int) -> Callable[[dict], dict]:
    """An O19 that answers a `files` ask with `n` changed files that match no part,
    in the real library's keys, and a part's ask as usual."""

    def answer(body: dict):
        if body.get("ask") != "files":
            return envelope(body.get("node", "pricing"))
        env = envelope("pricing")
        env["asked"].update(ask="files", door="paths", name=None, files={"given": len(body["files"]), "placed": len(body["files"]), "unplaced": 0})
        env["counts"].update(unmatched_paths=n, unmatched_no_node=n, not_on_map=n)
        env["counts"]["files"] = {"given": len(body["files"]), "placed": len(body["files"]), "repo_unknown": 0}
        env["walk"]["input"].update(door="paths", unmatched_paths=[f"cs-agents:{f}" for f in body["files"][:n]], unmatched_count=n)
        # The walk carries a nearest name for each: the page must not show it.
        env["walk"]["not_on_map"] = [{"name": f, "change_kind": "code_deploy", "keys": [], "reason": "no_match",
                                      "nearest": ["pricing", "booking"]} for f in body["files"][:n]]
        return env

    return answer


Downstream = Callable[[dict], Any]
__all__ = ["CONTRACT", "CSP", "MapStandIn", "REFUSED", "dashboard_folder", "edge_style", "envelope", "facts", "parts",
           "reaches", "real_declared", "real_map", "scenarios", "unmatched", "with_edge", "with_node", "without_node"]
