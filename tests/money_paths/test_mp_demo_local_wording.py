"""On the keyless demo's system, the model on this machine may word; no API model is ever called.

The demo spends nothing and reads no key. A model that answers on this machine costs nothing
and needs no key, so the demo's change page shows its sentence with its mark, as on any other
system. An API model stays unasked and unoffered there (MPT.47).

The server is the contract fixture's, served in this process through its loader (F0's tests'
`Lab`), with the loader's stand-in for a wording model on this machine.
"""

from __future__ import annotations

import importlib
import json
from pathlib import Path
from typing import Any

from f0_support import Lab

#: What the stand-in model says: no number, so the guard lets it through whole.
SAID = "The verdict is higher."


def the_demos(lab: Lab) -> None:
    """Make the fixture's folder the demo's system, by the demo's own record."""
    demo = importlib.import_module("poisson_labs.demo")
    found = demo.installed()
    assert found is not None, "the keyless demo is installed in this environment"
    path = demo.record_path(lab.folder)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"schema": demo.RECORD_SCHEMA, "demo": found.system, "version": found.version,
                                "change_applied_at": None}) + "\n", encoding="utf-8")
    assert demo.of(lab.folder) is not None, "the fixture's folder did not become the demo's system"


def test_on_the_demos_system_the_model_on_this_machine_words_the_verdict(tmp_path: Path) -> None:
    lab = Lab(tmp_path / "lab", "base", wording=[SAID])
    try:
        the_demos(lab)
        body: Any = lab.api.post("/wording", {"record": lab.swap["name"], "part": "verdict"}).must_be(200).json
        assert body["sentence"] == SAID, body
        assert body["worded_by"] and body["worded_by"]["where"] == "on this machine", body["worded_by"]
        assert body["checked"] is True and body["offer"] is None and body["kept"] is False, body
    finally:
        lab.close()


def test_on_the_demos_system_the_mcp_client_still_gets_the_lines_only(tmp_path: Path) -> None:
    lab = Lab(tmp_path / "lab", "base", wording=[SAID])
    try:
        the_demos(lab)
        mcp = lab.api.with_(client="mcp")
        body: Any = mcp.post("/wording", {"record": lab.swap["name"], "part": "verdict"}).must_be(200).json
        assert body["lines"] and body["sentence"] is None and body["offer"] is None, body
    finally:
        lab.close()
