"""Record what the local server answers for the contract fixture, for the stand-in API.

The dashboard's tests drive the pages against a stand-in API (`api.py`) so that they do not
wait on the server. What the stand-in answers is not made up here: it is what a local server
answers for the contract fixture, asked the way a dashboard page asks (a session cookie, the
`dashboard` client word, no token), and written to `recorded/<scene>.json`.

Run it from the repo's top with a `poisson_labs.server` importable and `poisson-contract-tests`
installed, one Python. It calls no model and reads no key:

    PYTHONPATH="$PWD/src" python tests/f0_dashboard/standin/record.py [FOLDER/]

It writes to `recorded/`, or to a folder given with a trailing `/`. It loads each scene through
the server's own loader (`tests/contract/local_server.py`), asks every `GET` a page can make, and
the few `POST`s that change nothing (O41, O19, and one plan of each kind through O20). It follows
every list to its end. It writes no file but its output: the three scenes and `SHA256SUMS`, whose
lines the dashboard's tests check each recording against. The stand-in Trace prints Trace's own
layout (`tests/contract/trace_layout/`): `steps` in every document, and `timings` for the
conversations asked for.

Recording twice from one tree gives the same bytes: the server's origin is written `{origin}`,
the loader's temporary folders are placeholders (`/path/to/cs-agents`, `/path/to/store`), the
loader's clock is held at the fixture's moment while a scene is recorded, and the random part of
each id the server makes comes from a generator seeded by the scene's name. What the recordings
hold of the machine they were made on is the versions of the tools installed there, which O4
and a too-new document's sentence name.

`recorded/ABOUT.md` says which server and which contract fixture the recordings in this folder
were made against. Nothing is laid over them by hand. When the server changes what it answers,
run this again and read the difference: a key the server spells otherwise is a change to report
where it is made, not a thing to hide.
"""

from __future__ import annotations

import contextlib
import hashlib
import importlib
import json
import random
import re
import sys
import tempfile
import urllib.parse
import uuid
from collections.abc import Iterator
from datetime import timedelta
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO / "tests" / "f0_server"))

import f0_support  # noqa: E402  (the server's own test support: how a lab is loaded)
from f0_support import Lab, q  # noqa: E402
import local_server  # noqa: E402  (the loader f0_support starts the server through)

#: What the stand-in wording model says in the `worded` scene. The fixture's own `faithful`
#: script copies the tool's first line, which always holds a number, and a model's sentence that
#: holds a number is dropped whole; so the scene says one sentence with none, which the server's
#: check passes. Every comparison the server can read is worded with it.
WORDED = ("The lines below say what this change did to each scenario and the smallest change "
          "this run could have seen.")

#: scene of the recording -> (the fixture's scene, the loader's switches)
SCENES: dict[str, tuple[str, dict[str, Any]]] = {
    "base": ("base", {"drift": None, "wording": None}),
    "behind": ("setup_pending", {"drift": "scene", "wording": None}),
    "worded": ("wording_faithful", {"drift": None, "wording": [WORDED]}),
}


class Recorder:
    def __init__(self, lab: Lab):
        self.lab = lab
        self.cookie = lab.cookie()
        self.out: list[dict] = []
        self.seen: set[tuple] = set()

    def ask(self, method: str, path: str, query: dict | None = None, body: Any = None, **headers: str) -> Any:
        query = {k: v for k, v in (query or {}).items() if v is not None}
        key = (method, path, json.dumps(query, sort_keys=True), json.dumps(body, sort_keys=True))
        full = path + ("?" + urllib.parse.urlencode(query, doseq=True) if query else "")
        h = {"X-Poisson-Client": "dashboard", **headers}
        if method != "GET":
            h["Origin"] = self.lab.origin
            h["Idempotency-Key"] = str(uuid.uuid4())
        reply = self.lab.as_dashboard(method, full, self.cookie, body, **h)
        try:
            answer = json.loads(reply.text) if reply.text else None
        except ValueError:
            answer = {"_text": reply.text}
        if key not in self.seen:
            self.seen.add(key)
            self.out.append({"method": method, "path": path, "query": query, "body": body, "status": reply.status, "json": answer})
        return answer if reply.status < 400 else None

    def get(self, path: str, **query: Any) -> Any:
        return self.ask("GET", path, query)

    def all(self, path: str, **query: Any) -> list[dict]:
        """A list, followed to its end at the largest page the contract allows."""
        items: list[dict] = []
        cursor = None
        while True:
            page = self.ask("GET", path, {**query, "limit": 200, "cursor": cursor})
            if not page or "items" not in page:
                return items
            items += page["items"]
            cursor = page.get("next_cursor")
            if not cursor:
                return items


@contextlib.contextmanager
def held_still(scene: str) -> Iterator[None]:
    """While a scene is recorded, the loader's clock stays at the fixture's own moment (only
    `advance` moves it) and the random part of each id the server makes comes from a generator
    seeded by the scene's name. So the plans and answers made while recording have the same ids
    and times each time: recording twice from one tree gives the same bytes."""
    wire = importlib.import_module("poisson_labs.server._wire")
    seeded = random.Random(f"record.py:{scene}")
    real_clock, real_os = local_server.Backend.clock, wire.os

    class SeededOs:
        def __getattr__(self, name: str) -> Any:
            return getattr(real_os, name)

        @staticmethod
        def urandom(size: int) -> bytes:
            return seeded.randbytes(size)

    local_server.Backend.clock = lambda self: self._now + timedelta(seconds=self._advanced)  # type: ignore[method-assign]
    wire.os = SeededOs()
    try:
        yield
    finally:
        local_server.Backend.clock = real_clock  # type: ignore[method-assign]
        wire.os = real_os


def record(scene: str) -> tuple[dict, list[dict]]:
    with held_still(scene):
        return _record(scene)


def _record(scene: str) -> tuple[dict, list[dict]]:
    fixture_scene, options = SCENES[scene]
    with tempfile.TemporaryDirectory() as tmp:
        lab = Lab(Path(tmp) / "lab", fixture_scene, **options)
        try:
            lab.tools.trace_layout("steps")       # Trace's own layout: `steps` always, `timings` when asked
            r = Recorder(lab)
            s = q(lab.fx.system)
            scenarios = list(lab.fx.manifest["system"]["scenarios"])
            for path in ("/health", "/contract", "/doctor", "/systems", f"/systems/{s}", f"/systems/{s}/setup",
                         f"/systems/{s}/map", f"/systems/{s}/baseline"):
                r.get(path)
            r.all(f"/systems/{s}/setup/changes")
            r.all("/jobs")
            jobs = r.all("/jobs", system=lab.fx.system)
            for job in jobs:
                r.get(f"/jobs/{q(job['name'])}")
                r.all(f"/jobs/{q(job['name'])}/log")
            for plan in r.all(f"/systems/{s}/plans"):
                r.get(f"/plans/{q(plan['name'])}")
            runs = r.all(f"/systems/{s}/runs")
            for run in runs:
                name = q(run["name"])
                r.get(f"/runs/{name}")
                r.get(f"/runs/{name}/where")
                rows = r.all(f"/runs/{name}/rows")
                if not (run.get("captured") or {}).get("steps"):
                    continue
                for scenario in scenarios:
                    r.get(f"/runs/{name}/where", scenario=scenario)
                for row in rows:
                    r.get(f"/runs/{name}/rows/{q(row['id'])}")
                    r.ask("GET", f"/runs/{name}/rows/{q(row['id'])}/content", None, None, **{"X-Poisson-Content": "yes"})
                    r.get(f"/runs/{name}/where", timings_of=f"{row['config_hash']}:{row['replicate']}")
            comparisons = r.all(f"/systems/{s}/comparisons")
            names = [c["name"] for c in comparisons] + [c["name"] for c in lab.fx.comparisons if c["name"] not in {x["name"] for x in comparisons}]
            for name in names:
                c = q(name)
                got = r.get(f"/comparisons/{c}")
                if got is None:
                    continue
                r.get(f"/comparisons/{c}/diff")
                r.get(f"/comparisons/{c}/where")
                pairs = r.all(f"/comparisons/{c}/rows")
                for part in ("verdict",):
                    r.ask("POST", "/wording", None, {"record": got["id"], "part": part})
                both = got["runs"]["after"]["captured"]["steps"] and got["runs"]["before"]["captured"]["steps"]
                if not both:
                    continue
                for scenario in scenarios:
                    r.get(f"/comparisons/{c}/where", scenario=scenario)
                after = {row["id"]: row for row in r.all(f"/runs/{q(got['runs']['after']['name'])}/rows")}
                for pair in pairs:
                    row = after.get((pair.get("after") or {}).get("row"))
                    if row:
                        r.get(f"/comparisons/{c}/where", timings_of=f"{row['config_hash']}:{row['replicate']}")
            for ask in ({"ask": "working_tree", "brief": True}, {"ask": "working_tree"}):
                r.ask("POST", f"/systems/{s}/downstream", None, ask)
            held = r.get(f"/systems/{s}/map") or {}
            for node in (held.get("map") or {}).get("nodes") or []:
                if node.get("kind") != "scenario":           # a part's question, as a click on the map sends it
                    r.ask("POST", f"/systems/{s}/downstream", None, {"ask": "node", "node": node["name"]})
            for body in ({"kind": "compare"}, {"kind": "baseline"}, {"kind": "compare", "scenarios": scenarios[:3]},
                         {"kind": "compare", "arm": {"kind": "ref", "ref": "main", "model": None}}):
                r.ask("POST", f"/systems/{s}/plans", None, body)
            r.get("/plans/no-such-plan")
            r.get("/comparisons/no-such-comparison")
        finally:
            lab.close()
    return {"scene": scene, "fixture_scene": fixture_scene, "system": lab.fx.system, "clock": lab.fx.manifest["clock"]["now"]}, r.out


# ---------------------------------------------------------------- what is written

#: What stands in a recording for the server's own origin; the stand-in puts its own there.
ORIGIN = "{origin}"
#: Where the recordings say the system's folder is: a placeholder, not a path on any machine. The
#: loader's own is a temporary folder.
FOLDER = "/path/to/cs-agents"
#: Where the recordings say the system's Prove store is, named by the read lines' `--store`.
STORE = "/path/to/store"
#: The one path-like text the fixture plants on purpose, so that a client that shows a path from a
#: tool's document can be caught; it is the fixture's, not this machine's.
PLANTED = re.compile(r"/PCT-PATH-MARKER-[0-9a-f]+/home/someone")


def settle(exchanges: list[dict], lab_root: str | None = None) -> list[dict]:
    """A recording with nothing of the machine or the moment it was made on: the server's
    origin as `{origin}`, and the loader's temporary folders as placeholders. No path of the
    machine it was made on is left in it."""
    text = json.dumps(exchanges, ensure_ascii=False)
    text = re.sub(r"http://(localhost|127\.0\.0\.1):\d+", ORIGIN, text)
    text = re.sub(r"/(?:private/)?(?:var/folders|tmp)/[^\"\s]*?/lab/backend/repo", FOLDER, text)
    text = re.sub(r"/(?:private/)?(?:var/folders|tmp)/[^\"\s]*?/lab/fixture/repos/", FOLDER.rsplit("/", 1)[0] + "/", text)
    text = re.sub(r"/(?:private/)?(?:var/folders|tmp)/[^\"\s]*?/lab/backend-tools/store", STORE, text)
    left = PLANTED.sub("", text)
    for machine in ("/var/folders", "/tmp/", "/Users/", "/home/", str(Path.home())):
        assert machine not in left, f"a path of this machine is left in the recording: {machine}"
    return json.loads(text)


def _key(e: dict) -> str:
    return json.dumps([e["method"], e["path"], e["query"], e["body"]], sort_keys=True)


def _same(a: dict, b: dict) -> bool:
    """Whether two answers differ only by what differs from one load to the next: the ids and
    times of records made while recording."""
    def flat(e: dict) -> str:
        t = json.dumps([e["status"], e["json"]], sort_keys=True)
        t = re.sub(r'"(id|created_at|expires_at)": "[^"]*"', '"\\1": "-"', t)
        return re.sub(r"cs-agents-(compare|base)-(1[3-9]|[2-9])\b", "NAME", t)
    return flat(a) == flat(b)


#: Beside the recordings: one line a recording, its SHA-256 and its name, as `sha256sum` prints
#: them. The dashboard's tests check each recording against its line.
SUMS = "SHA256SUMS"


def write_sums(folder: Path) -> None:
    lines = [f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}" for p in sorted(folder.glob("*.json"))]
    (folder / SUMS).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{SUMS}: {len(lines)} recordings")


def write(dest: Path, about: dict, exchanges: list[dict]) -> None:
    """One exchange a line, so that a change to one answer is one line of a diff."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    lines = ['{"about": ' + json.dumps(about, ensure_ascii=False) + ",", '"exchanges": [']
    lines += [json.dumps(e, ensure_ascii=False, separators=(",", ":")) + ("," if i < len(exchanges) - 1 else "") for i, e in enumerate(exchanges)]
    dest.write_text("\n".join(lines + ["]}"]) + "\n", encoding="utf-8")
    print(f"{about['scene']}: {len(exchanges)} exchanges -> {dest.name}")


if __name__ == "__main__":
    out = Path(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].endswith("/") else HERE / "recorded"
    about, base = record("base")
    base = settle(base)
    write(out / "base.json", about, base)
    held = {_key(e): e for e in base}
    for scene in [s for s in SCENES if s != "base"]:
        about, exchanges = record(scene)
        # A scene's file holds only the answers that differ from the base scene's.
        differs = [e for e in settle(exchanges) if _key(e) not in held or not _same(held[_key(e)], e)]
        write(out / f"{scene}.json", {**about, "over": "base"}, differs)
    write_sums(out)
