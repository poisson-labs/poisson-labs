"""The planted checks of 1.2.2, against `proof_backend:local`, and FT59's against
`proof_full:full`. See `proofs.py` for what a row states. The old side is the package at 1.2.1.

  OT75  a run the backend made while the test ran carries Prove's `runs` entry whole in its
        `prove`, Prove's `cost_usd` a number there, and that is Prove's money, not the backend's
  FT59  its last check walks outside a tool's document, as its sentence says: Prove's own
        `diff/1` carries a `verdict` in every cell
  OT99  the first half as 1.2.1 restated it (F11.49): a plan naming scenarios on
        a Prove with no scenario filter is ready, and its job runs exactly those scenarios. The
        throwaway backend answers it so since 1.2.2; until then it answered `no_scenario_filter`
  OT99  the second half as 1.2.10 restated it: O36 and O37 asked for one scenario of a run that
        holds several answer for that scenario alone, through Trace's `--scenario`. Until then the
        read was refused, 409 `no_scenario_filter`; the old side for these rows is the package at
        1.2.8. A backend that answers with the whole run is caught too (the old test refused it for
        another reason, so that row is a check)
  OT119 as 1.2.7 restated it: a plan naming a scenario the setup does not declare answers 400
        `unknown_scenario` and is not made, whatever its kind. Until then an `experiment` plan
        was made, not ready; the old side for this row is the package at 1.2.6
"""

from __future__ import annotations

from proofs import Proof, R, W

F = "1.2.2"
FULL = {"loader": "proof_full:full"}

PROOFS: list[Proof] = [
    # ---- OT75: whose money a run's `prove` holds
    R(F, "OT75", "made_run_prove_cost", "a run a job made in the session carries Prove's `runs` entry in `prove`, its `cost_usd` a number"),
    W(F, "OT75", "made_run_cost_number", "a run a job made in the session has its own `cost_usd` written as a number"),
    W(F, "OT75", "made_run_prove_cost,made_run_cost_number",
      "the same, beside Prove's entry: the backend's own number is still caught where Prove's is not"),
    # ---- OT99's first half, as restated at 1.2.1
    W(F, "OT99", "ot99_plan_no_scenario_filter", "a plan naming scenarios on a Prove with no scenario filter is not ready, `no_scenario_filter`"),
    W(F, "OT99", "ot99_job_runs_every_scenario", "the plan's job runs every scenario of the setup, not the ones the plan names"),
    # ---- OT99's second half, as restated at 1.2.10: one scenario of a run of several is read through Trace's filter
    W("1.2.10", "OT99", "ot99_where_refused", "O36 and O37 for one scenario of a run of several answer 409 `refused`, `no_scenario_filter`"),
    Proof("1.2.10", "OT99", "ot99_where_whole_run", "O36 and O37 for one scenario of a run of several answer with the whole run's document and counts", "check"),
    # ---- OT119, as restated at 1.2.7: an unknown scenario has one answer for every kind of plan
    W("1.2.7", "OT119", "ot119_two_answers", "an `experiment` plan naming an unknown scenario is made, 201 and not ready"),
    # ---- FT59, its last check restated to walk outside a tool's document: Prove's own
    #      cells carry a `verdict` each, which is Prove's; a word of the backend's own beside them is still caught
    W(F, "FT59", "report_stray_verdict", "C22.17's report carries a `verdict` of its own, another word, outside Prove's document", **FULL),
]
