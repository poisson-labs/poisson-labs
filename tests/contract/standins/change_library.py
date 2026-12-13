"""A stand-in for the change library's `downstream` and `to_json`, answering from the fixture.

The server asks `poisson_graph.downstream.downstream(**call)` with the downstream layer's
inputs and prints the answer with `poisson_graph.downstream.to_json`. While a
backend of the loader's is running, those two names answer from the fixture's files:

- the envelope is the fixture's `upstream/downstream/<case>.json` for the ask, as found;
- the answer's `map` and `declared` are the fixture's `system_map.json` and `declared.json`,
  which is where O18 takes them from; `poisson_graph.map.to_json` prints that map as found;
- the three refusals the fixture's scenes stand for are raised as the library's own errors.

Every call is recorded. The library's real `write_layer` is left alone: the run layer is
written for real, through the downstream layer's `write_runs`.
"""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any


class Map:
    def __init__(self, text: str):
        self.text = text


class Answer:
    """What the stand-in `downstream` returns. It has the attributes the downstream layer reads of
    the real one."""

    def __init__(self, text: str, map_text: str, declared: Any):
        doc = json.loads(text)
        self.text = text
        self.receipt = json.dumps(doc.get("receipt"))
        self.map = Map(map_text)
        self.declared = declared
        self.walk = SimpleNamespace(core=())
        self.counts = SimpleNamespace(unmatched_no_node=doc.get("counts", {}).get("unmatched_no_node", 0))
        self.asked = SimpleNamespace(repos=())
        self.id = "standin"


class ChangeLibrary:
    def __init__(self, fixture: Path, system_folder: Path, log: Path | None = None):
        self.log = log
        self.fixture = Path(fixture)
        self.folder = Path(system_folder)
        self.manifest = json.loads((self.fixture / "fixture.json").read_text(encoding="utf-8"))
        self.calls: list[dict] = []
        self._real: dict[tuple[Any, str], Any] = {}

    # ---- the two names

    def downstream(self, **call: Any) -> Answer:
        import poisson_graph.downstream as dwn1

        self.calls.append(dict(call))
        ask = call["ask"]
        self._record(call)
        scene = self.manifest.get("scene", "base")
        flags = self.manifest["scenes"][scene].get("flags", {})
        uses_git = isinstance(ask, (dwn1.AskWorkingTree, dwn1.AskPullRequest))
        if flags.get("partial_clone") and uses_git:
            raise dwn1.RepoError("partial_clone", "this checkout is a partial clone")
        layer = self.folder / ".poisson" / "upstream"
        if layer.is_dir() and any(p.name not in ("layer.json", ".gitignore") for p in layer.iterdir()):
            raise dwn1.LayerError("folder_not_own", "the run layer's folder holds other files")
        if call.get("home") is None and isinstance(ask, dwn1.AskWorkingTree):
            raise dwn1.RepoError("repo_unknown", "which declared repo this checkout is, is not known")
        case = self._case(ask, dwn1)
        text = (self.fixture / case["envelope"]).read_text(encoding="utf-8")
        up = self.manifest["upstream"]
        return Answer(text, (self.fixture / up["map"]).read_text(encoding="utf-8"),
                      json.loads((self.fixture / up["declared"]).read_text(encoding="utf-8")))

    def _record(self, call: dict) -> None:
        """What the backend passed DWN1, in the record `tool_commands()` reads: the
        tool's word, then one `name=value` for each input,
        the ask's own fields among them. A time is written in UTC; `None` is `null`."""
        if self.log is None:
            return

        def text(value: Any) -> str:
            if value is None:
                return "null"
            if hasattr(value, "isoformat"):
                return value.astimezone(__import__("datetime").timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            if isinstance(value, dict):
                return json.dumps({k: str(v) for k, v in sorted(value.items())})
            return str(value)

        ask = call.get("ask")
        argv = ["downstream", f"ask={type(ask).__name__}"]
        argv += [f"ask.{k}={text(list(v) if isinstance(v, tuple) else v)}" for k, v in sorted(vars(ask).items())] if hasattr(ask, "__dict__") else []
        argv += [f"{k}={text(v)}" for k, v in call.items() if k != "ask"]
        with open(self.log, "a", encoding="utf-8") as f:
            f.write(json.dumps({"tool": "poisson-graph", "argv": argv, "cwd": __import__("os").getcwd()}) + "\n")

    def _case(self, ask: Any, dwn1: Any) -> dict:
        cases = {c["case"]: c for c in self.manifest["upstream"]["cases"]}
        if isinstance(ask, dwn1.AskNode):
            return cases["node_kind" if ask.change_kind else "node"]
        if isinstance(ask, dwn1.AskFiles):
            return cases["files_unmatched" if ask.repo_paths else "files"]
        if isinstance(ask, dwn1.AskPullRequest):
            return cases["pull_request"]
        return cases["working_tree"]

    def to_json(self, answer: Any) -> str:
        if isinstance(answer, Answer):
            return answer.text
        return self._real[("dwn1", "to_json")](answer)

    def map_to_json(self, m: Any, *a: Any, **k: Any) -> str:
        if isinstance(m, Map):
            return m.text
        return self._real[("map", "to_json")](m, *a, **k)

    # ---- putting them in place, and taking them out

    def install(self) -> None:
        import poisson_graph.map as sysmap
        import poisson_graph.downstream as dwn1

        for key, module, name, ours in (("dwn1", dwn1, "downstream", self.downstream), ("dwn1", dwn1, "to_json", self.to_json),
                                        ("map", sysmap, "to_json", self.map_to_json)):
            self._real[(key, name)] = getattr(module, name)
            setattr(module, name, ours)
        self._modules = {"dwn1": dwn1, "map": sysmap}

    def remove(self) -> None:
        for (key, name), real in self._real.items():
            setattr(self._modules[key], name, real)
        self._real.clear()
