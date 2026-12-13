"""Stand-ins for the three engines that are other modules'.

The server finds each engine as an attribute of `poisson_labs.server.engines`: `propose`,
`pending` and `read_result`, each `None` until its module lands. These
stand-ins are assigned there by the loader and by the server's own tests. They are kept with
the tests so that OT56, OT57 and OT58 run against the interface. If the engines' own modules
give the shapes other names, these move with them.

`pending(folder, accepted_sha256)` returns a list of mappings, each:

    key            the engine's own key for the change, the same on every ask
    hunk           {"old": text, "new": text}: `old`, found once in poisson.toml, becomes `new`
    evidence       a list of {"file", "line"}
    alters         "graph" or "meaning"
    citation_only  True when only a cited line moved

The drift check here reads the contract fixture's `setup_pending` scene: a tool added in
`agent/tools.py`, a call to it added in `agent/app.py`, and a cited line that moved from 21 to
26. A change is pending while the setup file still holds its `old` text.

From poisson-contract-tests 1.1.5 the fixture's setup file is one the change library accepts,
and each hunk here is worded on that file: its `old` is found once in it, and the file with any
of the hunks applied is still one the library accepts (`test_f0_standin_hunks_...`,
`tests/f0_server/test_f0_real_setup.py`). The tool is added to the `tools` list of the service
that serves it, and the new part is a table in the library's own form which the agent's table
names in `calls`.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

CHANGES: tuple[dict, ...] = (
    {"key": "tool-added:orders-api:escalate", "needs": ("agent/tools.py", "def escalate("),
     "hunk": {"old": 'tools = ["lookup_order", "check_policy", "issue_refund"]\n',
              "new": 'tools = ["lookup_order", "check_policy", "issue_refund", "escalate"]\n'},
     "evidence": [{"file": "agent/tools.py", "line": 17}], "alters": "graph", "citation_only": False},
    {"key": "call-added:cs-agents:escalate", "needs": ("agent/app.py", "tools.escalate("),
     "hunk": {"old": 'calls = ["orders-api", "policy-store", "notifier"]\ncited = ["cs-agents:agent/app.py:12"]\n',
              "new": 'calls = ["orders-api", "policy-store", "notifier", "escalations"]\ncited = ["cs-agents:agent/app.py:12"]\n\n'
                     '[depends.escalations]\nkind = "service"\nrepo = "cs-agents"\npaths = ["agent/app.py"]\n'
                     'version_from = "git"\ndeploys = "branch"\ncited = ["cs-agents:agent/app.py:18"]\n'},
     "evidence": [{"file": "agent/app.py", "line": 18}], "alters": "graph", "citation_only": False},
    {"key": "cite-moved:agent/tools.py:21", "needs": ("agent/tools.py", "def escalate("),
     "hunk": {"old": "# agent/tools.py:21\n", "new": "# agent/tools.py:26\n"},
     "evidence": [{"file": "agent/tools.py", "line": 26}], "alters": "meaning", "citation_only": True},
)


class Drift:
    """The drift check. `changes` may be replaced by a test; `calls` records every ask."""

    def __init__(self, changes: tuple[dict, ...] = CHANGES):
        self.changes = list(changes)
        self.calls: list[tuple[str, str | None]] = []

    def pending(self, folder: Any, accepted_sha256: str | None) -> list[dict]:
        folder = Path(folder)
        self.calls.append((str(folder), accepted_sha256))
        setup = (folder / "poisson.toml").read_text(encoding="utf-8")
        out = []
        for change in self.changes:
            file, mark = change.get("needs", (None, None))
            if file is not None:
                source = folder / file
                if not source.is_file() or mark not in source.read_text(encoding="utf-8"):
                    continue
            if change["hunk"]["old"] not in setup or change["hunk"]["new"] in setup:
                continue
            out.append({k: change[k] for k in ("key", "hunk", "evidence", "alters", "citation_only")})
        return out


class Proposer:
    """`propose(folder) -> blocks with evidence`."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    def propose(self, folder: Any) -> list[dict]:
        self.calls.append(str(folder))
        return [{"block": '[system]\nid = "cs-agents"\n', "evidence": [{"file": "agent/app.py", "line": 12}]}]


class ResultFileReader:
    """A stand-in for the lab's reader of a `poisson.result_file/1`, for the shared OT114. It
    gives what `poisson_labs.server.engines` says
    `read_result` gives: one `{"files": {path: bytes}}` for each result of the zip, the manifest at the
    zip's root or under one top-level folder for each result. It checks no more than the schema id,
    each path, and every listed file's digest; anything else raises."""

    SCHEMA = "poisson.result_file/1"

    def __init__(self) -> None:
        self.calls: list[str] = []

    def read_result(self, path: Any) -> list[dict]:
        import hashlib
        import json
        import zipfile

        self.calls.append(str(path))
        with zipfile.ZipFile(path) as z:
            names = [n for n in z.namelist() if not n.endswith("/")]
            if any(n.startswith("/") or ".." in n.split("/") for n in names):
                raise ValueError("a path that climbs")
            tops = [""] if "manifest.json" in names else sorted({n.split("/", 1)[0] + "/" for n in names if "/" in n})
            records = []
            for top in tops:
                if top + "manifest.json" not in names:
                    raise ValueError("a folder with no manifest")
                raw = z.read(top + "manifest.json")
                manifest = json.loads(raw)
                if manifest.get("schema") != self.SCHEMA:
                    raise ValueError("another schema")
                files = {"manifest.json": raw}
                for entry in manifest["files"]:
                    data = z.read(top + entry["path"])
                    if hashlib.sha256(data).hexdigest() != entry["sha256"] or len(data) != entry["bytes"]:
                        raise ValueError("a listed file differs")
                    files[entry["path"]] = data
                held = {n[len(top):] for n in names if n.startswith(top)}
                if held != set(files):
                    raise ValueError("a file the manifest does not list")
                records.append({"files": files})
        return records


class ResultReader:
    """`read_result(path) -> records`."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    def read_result(self, path: Any) -> list[dict]:
        self.calls.append(str(path))
        return []
