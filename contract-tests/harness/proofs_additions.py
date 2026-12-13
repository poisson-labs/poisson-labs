"""The planted checks of the contract 1.1 additions, against `proof_full:full`.

A row's label names the addition it proves:

  A1  C22.7 refuses what the orchestrator's own settings would refuse (FT94)
  A2  a C22.7 `PUT` without `by` is refused, as confirm is (FT74)
  A3  FT97: C22.7 refuses `enabled: true` while no change cap is set, 409 `no_trigger_cap`
  A4  a project's name is a slug wherever the contract means a project's name (FT47)
  A5  a project has a `prj_` id and its system a `sys_` id, and the system names its project (FT47)
  A7  the order of a request's keys is not checked anywhere (FT86, FT89)

A6, the client's way in, is a loader's shape and not a contract test: its planted checks are in
`proofs_way_in.py` and run from `test_client_way_in.py`. See `proofs.py` for what a row states.

Contract 1.1 final named the tests of A1, A2, A4 and A5 (FT98, FT99, FT100 and an amended FT47), so their
rows are in `proofs_final.py`, against the tests that now hold them. The rows left here are A3 and A7; the
old side of A3's is the package before FT97 was added (`33811d5`).
"""

from __future__ import annotations

from proofs import Proof, W

FULL = {"loader": "proof_full:full"}


def added(finding, test, plant, what) -> Proof:
    return Proof(str(finding), test, plant, what, "added", **FULL)


def check(finding, test, plant, what) -> Proof:
    return Proof(str(finding), test, plant, what, "check", **FULL)


PROOFS = [
    # ---- A3: FT97 is new
    added("A3", "FT97", "enabled_without_cap", "C22.7 turns the change trigger on with no change cap"),
    added("A3", "FT97", "enabled_refused_as_400", "C22.7 refuses it as 400 `bad_request`, `no_trigger_cap`, as local-stack's schedule does today"),
    added("A3", "FT97", "enabled_refused_rest_written", "C22.7 refuses `enabled: true` and writes the other fields of the same `PUT`"),
    added("A3", "FT97", "enabled_refusal_no_next", "the refusal's `next` is null: no cap command"),
    added("A3", "FT97", "no_cap_refuses_every_put", "with no change cap C22.7 refuses every `PUT`, one that leaves `enabled` false among them"),
    # ---- A7
    W("A7", "FT86", "outcome_schema_first_required", "C21.5 refuses an outcome whose first key is not `schema`", **FULL),
    W("A7", "FT89", "trigger_key_order_required", "the runner calls refuse a trigger block whose keys are not in TRG1.36's order", **FULL),
    W("A7", "FT89", "trigger_compared_as_text", "a try's block is compared as written, so the same block in another order is `trigger_differs`", **FULL),
]
