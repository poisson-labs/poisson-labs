"""The keyless demo's data: the folder's path and its manifest. A stand-in for the wheel's one
module, made for the lab's tests; every name and figure in the folder is made up."""

import json
from pathlib import Path

PATH = Path(__file__).resolve().parent


def manifest() -> dict:
    """The demo's manifest, `demo.json`, read when asked for."""
    return json.loads((PATH / "demo.json").read_text(encoding="utf-8"))
