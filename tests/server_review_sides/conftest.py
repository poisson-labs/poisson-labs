"""Tests of what a job of two sides says each side cost.

They run on the lab of tests/f16_experiment: the contract fixture served through the server's own
loader, with that folder's stand-in Prove. Nothing here calls a model, reads a real key or spends.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
F16 = HERE.parent / "f16_experiment"
sys.path.insert(0, str(F16))
sys.path.insert(0, str(HERE))

_spec = importlib.util.spec_from_file_location("f16_experiment_conftest", F16 / "conftest.py")
_f16 = importlib.util.module_from_spec(_spec)  # type: ignore[arg-type]
_spec.loader.exec_module(_f16)  # type: ignore[union-attr]

pytest_pyfunc_call = _f16.pytest_pyfunc_call
pytest_configure = _f16.pytest_configure
labs, lab = _f16.labs, _f16.lab
