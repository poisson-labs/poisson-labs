"""The planted checks of 1.2.14, against `proof_backend:local`. See `proofs.py` for what a row states. The
old side is the package at 1.2.13, whose OT105 does not read `compare_not_read`: each row is `check`.

  OT105  O37 says why `compare` is null in `compare_not_read`, beside it, and nothing beside Trace's document
"""

from __future__ import annotations

from proofs import Proof

F = "1.2.14"

PROOFS: list[Proof] = [
    Proof(F, "OT105", "compare_not_read_missing", "O37 carries no `compare_not_read`", "check"),
    Proof(F, "OT105", "compare_not_read_wrong", "O37 with no ratio asked says Trace refused the comparison", "check"),
]
