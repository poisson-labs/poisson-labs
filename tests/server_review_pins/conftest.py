"""Tests of the server's pin and production paths where money or a secret is at stake.

They run on the world of tests/f17_pinned: the contract fixture served through the server's own
loader, with that folder's stand-in hosts, Prove and Trace. Nothing here calls a model, reads a
real key or spends.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
F17 = HERE.parent / "f17_pinned"
sys.path.insert(0, str(F17))
sys.path.insert(0, str(HERE))

_spec = importlib.util.spec_from_file_location("f17_pinned_conftest", F17 / "conftest.py")
_f17 = importlib.util.module_from_spec(_spec)  # type: ignore[arg-type]
_spec.loader.exec_module(_f17)  # type: ignore[union-attr]

pytest_pyfunc_call = _f17.pytest_pyfunc_call
pytest_configure = _f17.pytest_configure
benches, bench, worlds, world = _f17.benches, _f17.bench, _f17.worlds, _f17.world

DROPPED = ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY", "AZURE_OPENAI_API_KEY",
           "POISSON_LAB_KEYS_DIR", "XDG_STATE_HOME")


@pytest.fixture(autouse=True)
def no_person(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """No key and no model choice of the person running the tests."""
    for name in DROPPED:
        monkeypatch.delenv(name, raising=False)
    state = tmp_path / "xdg-state"
    state.mkdir()
    monkeypatch.setenv("XDG_STATE_HOME", str(state))
    return state
