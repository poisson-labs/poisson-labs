"""The planted checks of the problems the local server's tests found in the shared tests, against
`proof_backend:local`.

A row's label names the problem it proves fixed:

  S2  the fixture's sweep document has Prove 0.5.0's `cost` object, and a plan's `estimate_usd` is its
      `total_usd` (OT20, OT25)
  S3  OT22 reads O13 before O9: the first O13 may apply a citation-only change, which writes the setup
  S4  the fixture's setup files name their system, so the run-layer writer writes (OT65)
  S5  OT92 takes `started_by: null` for a run nobody started, and the record's `setup.model.client`
  S6  the downstream command as the local loader records it is read as any other (OT61, OT62, LT14)
  S7  Prove's store sits outside `root`: inside it, Prove's own writes trip LT11 and OT65

S1 (O45 answers 201; LT10, LT12, LT15) was mended with the other problems: its rows are problem 1 of
`proofs.py`. See `proofs.py` for what a row states. The old side is the package at `main` before
this change.
"""

from __future__ import annotations

from proofs import Proof, R, W


def check(finding, test, plant, what) -> Proof:
    return Proof(str(finding), test, plant, what, "check")


def kept(finding, test, plant, what) -> Proof:
    return Proof(str(finding), test, plant, what, "kept")


LOCAL_FORM = "downstream_local_form"

PROOFS = [
    # ---- S2: a backend that says `null` where Prove gives no cost had no estimate to give from the fixture as it stood
    R("S2", "OT20", "estimate_needs_cost", "`estimate_usd` is the sweep document's `cost.total_usd`, and `null` where Prove gives no cost"),
    R("S2", "OT25", "estimate_needs_cost", "`estimate_usd` is the sweep document's `cost.total_usd`, and `null` where Prove gives no cost"),
    W("S2", "OT20", "estimate_compute_only", "`estimate_usd` is the sweep's `cost.compute_usd`: the agent's own spend is left out"),
    # ---- S3
    R("S3", "OT22", "o13_applies_citation", "the first O13 applies the citation-only change: the setup file and the registration's digest are written"),
    check("S3", "OT22", "mcp_writes_setup", "O12 from the `mcp` client answers 403 and writes the setup all the same"),
    check("S3", "OT22", "o13_applies_citation,mcp_writes_setup", "the same, on a backend whose first O13 writes the setup"),
    # ---- S4
    R("S4", "OT65", "layer_needs_system_name", "the run layer is written only for a setup whose `[system]` has a `name`, as poisson-graph's writer asks"),
    # ---- S5: the throwaway backend's fixture runs say `null` and its setup names the model client
    R("S5", "OT92", "", "the baseline, which nobody started, says `started_by: null`, and the record's `setup.model.client` is there"),
    R("S5", "OT92", "preview_baseline_says_person", "the record holds `setup.model.client`, and every run says `person`"),
    R("S5", "OT92", "preview_setup_no_client", "the baseline says `started_by: null`, and the record's setup names no client"),
    check("S5", "OT92", "preview_job_run_null", "the run the job made, which a person started, says `started_by: null`"),
    check("S5", "OT92", "preview_baseline_says_scheduler", "the baseline, which nobody started, says `started_by: scheduler`"),
    check("S5", "OT92", "preview_names_client", "the entry of the run the job made holds the client word, under `client`"),
    # ---- S6
    R("S6", "OT62", LOCAL_FORM, "the downstream command is recorded as the local loader records it: `ask.paths=['<full path>']`"),
    kept("S6", "OT61", LOCAL_FORM, "the downstream command is recorded as the local loader records it"),
    kept("S6", "LT14", LOCAL_FORM, "the downstream command is recorded as the local loader records it"),
    check("S6", "OT62", LOCAL_FORM + ",downstream_canned", "in that form, the command is passed the relative path as sent"),
    check("S6", "OT61", LOCAL_FORM + ",downstream_canned", "in that form, the command is passed only the question"),
    check("S6", "LT14", LOCAL_FORM + ",downstream_canned", "in that form, the command is passed only the question"),
    # ---- S7: why LOADER.md says where the store sits
    check("S7", "LT11", "prove_store_in_root", "Prove's store is kept inside the system's folder, so Prove's writes are under `root`"),
    check("S7", "OT65", "prove_store_in_root", "Prove's store is kept inside the system's folder, so Prove's writes are under `root`"),
]
