# Priced plans: the tests

A plan of a live run states what it will cost, from conversations of the same scenarios that
finished on the same models. These tests hold that figure and everything around it: the line a
finished conversation leaves, what makes a line a measure, the figure, what a plan and its job
state, the plan that is not measured and the smoke that measures it, the cap, and the words.

No test calls a model, reads a key or spends.

## What they run on

`tests/f11_runs/f11_world.World`: the local server through its loader, a fixture system on disk,
a stand-in provider behind the real gateway, and a stand-in Prove that runs real conversations.
The provider reports the same usage for every call (1,000 tokens in, 200 out), so a
conversation's cost is known to the decimal: `pp_support.call_usd`.

A measure is made the way a person makes one: a smoke runs and finishes. A test then rewrites the
lines or rows that smoke left (`pp_support.edit`, `put_lines`, `set_outcome`, `stamp`) to plant
the one case it holds. No test works a scenario's digest out for itself: a planted line carries
the digest a real conversation of that scenario was given.

Two more files hold the same behaviour for the plans of two sides:
`tests/f15_fix/test_f15_priced.py` (a fix) and `tests/demo_recording/test_dr_priced.py` (a pilot
and a recording, measured by a real smoke on the registered checkout).

The files without a PP id hold plans that are not ready for another reason
(`test_pp_capture_missing.py`, `test_pp_tool_missing.py`), a plan that is looked at again once what
it waited for is there (`test_pp_looks_again.py`), a baseline planned at a size
(`test_pp_baseline_replicates.py`), a run that is the plan a person approved
(`test_pp_approved.py`) and a running job's spend (`test_pp_live_spend.py`).

## Where each check is held

| | Held | In |
|---|---|---|
| PP.1 | a finished live or recorded conversation writes one line with the six new keys | `test_pp_line.py::test_pp_1_*` (4) |
| PP.2 | under a model arm the line's agent model is the arm's | `test_pp_line.py::test_pp_2_*` |
| PP.3 | only a local arm's agent calls are marked local | `test_pp_line.py::test_pp_3_*` |
| PP.4 | replay writes no line; a capped conversation writes none | `test_pp_line.py::test_pp_4_*` (2) |
| PP.5 | a line holds no text, key or path | `test_pp_line.py::test_pp_5_*` |
| PP.6 | what moves a scenario's digest and what does not | `test_pp_digest.py::test_pp_6_*` (5) |
| PP.7 | a line lacking a new key measures nothing | `test_pp_measures.py::test_pp_7_*` (2) |
| PP.8 | a line on another agent, customer or judge model measures nothing | `test_pp_measures.py::test_pp_8_*` (3) |
| PP.9 | a line of another digest measures nothing | `test_pp_measures.py::test_pp_9_*` |
| PP.10 | thirty days measures, a second more does not | `test_pp_measures.py::test_pp_10_*` (2) |
| PP.11 | a line with no row measures nothing; any outcome measures, `app_error` and none included | `test_pp_measures.py::test_pp_11_*` (5) |
| PP.12 | a line on another commit measures, and the basis names its commit | `test_pp_measures.py::test_pp_12_*`; `test_dr_priced.py::test_pp_29_conversations_measured_on_a_later_commit_*` |
| PP.13 | tapes with no line measure nothing | `test_pp_measures.py::test_pp_13_*` |
| PP.14 | lines of every kind of job and every end are read | `test_pp_measures.py::test_pp_14_*` (3) |
| PP.15 | the figure is the costliest measuring line, priced at the table as it is at the plan | `test_pp_figure.py::test_pp_15_*` (3) |
| PP.16 | one measured scenario never prices another | `test_pp_figure.py::test_pp_16_*`; `test_dr_priced.py::test_pp_28_a_scenario_the_smoke_did_not_run_*` |
| PP.17 | a measured zero is a figure | `test_pp_figure.py::test_pp_17_*` (2) |
| PP.18 | ties: the earlier time, then the earlier job, then the earlier line | `test_pp_figure.py::test_pp_18_*` (2) |
| PP.19 | the basis's form, its length, and that it is the plan's source | `test_pp_figure.py::test_pp_19_*` |
| PP.20 | an unmeasured baseline or compare is made, carries its figures and cannot start | `test_pp_plan.py::test_pp_20_*` (2) |
| PP.21 | `next` is the smoke of the unmeasured scenarios, with the side's arm | `test_pp_plan.py::test_pp_21_*` (3) |
| PP.22 | an unmeasured smoke is ready, unpriced, and runs one conversation of each scenario | `test_pp_plan.py::test_pp_22_*` (4) |
| PP.23 | after that smoke the first plan made again is ready and priced | `test_pp_plan.py::test_pp_23_*` (2), `test_pp_21_next_is_the_smoke_*`, `test_pp_21_next_carries_the_sides_arm_*` |
| PP.24 | a measured plan's dry run and sweep carry the cost and no `--max-cost` | `test_pp_plan.py::test_pp_24_*` |
| PP.25 | the job declares what the plan declared | `test_pp_plan.py::test_pp_25_*` |
| PP.26 | revising a plan works the measure out again | `test_pp_plan.py::test_pp_26_*` |
| PP.27 | the order of the reasons a plan is not ready, and the word `key_missing` | `test_pp_plan.py::test_pp_27_*` (4); `test_dr_priced.py::test_pp_27_*` |
| PP.28 | each side is measured on its own | `test_pp_sides.py::test_pp_28_*` (2); `test_f15_priced.py::test_pp_28_*` (4); `test_dr_priced.py::test_pp_28_*` (3) |
| PP.29 | a recording's change side is priced from the base tree's conversations, on any commit; the estimate is the two dry runs added | `test_dr_priced.py::test_pp_29_*` (4) |
| PP.30 | the words | `test_pp_words.py::test_pp_30_*` (8); `test_dr_priced.py::test_pp_30_*` (3) |
| PP.31 | a plan with no cap, of each kind | `test_pp_no_cap.py::test_pp_31_*` (6); `test_f15_priced.py::test_pp_31_*` (3); `test_dr_priced.py::test_pp_31_*`; `tests/demo_recording/test_dr_plan.py::test_dr_3_a_body_without_a_cap_*`; `tests/f6_plan/test_f6p_no_cap.py` |
| PP.32 | no command carries `--max-cost`; each gateway is given the cap, a later side's less the gateway's own count | `test_pp_sides.py::test_pp_32_*` (2); `test_dr_priced.py::test_pp_32_*`; `tests/f15_fix/test_f15_job.py`; `tests/f16_experiment/test_f16_job.py`; `tests/f0_server/test_f0_tools.py` |
| PP.33 | a measured plan over its cap is made and is not ready; equal to the cap is ready | `test_pp_plan.py::test_pp_33_*` (3); `test_dr_priced.py::test_pp_33_*` (2); `tests/f15_fix/test_f15_plan.py::test_fp_16_*` |

## Tests that wait

Cases marked `waits` need a kind of plan the lab does not make yet, and fail until it does:

| Test | Waits on |
|---|---|
| `test_pp_no_cap.py::test_pp_31_a_pin_or_board_plan_with_no_cap_says_no_cap[board]` | plans of kind `board` |
| `test_pp_sides.py::test_pp_28_each_side_of_a_later_kind_is_measured_separately[experiment]` and `[board]` | jobs of kind `experiment` and `board` |

## Run them

From the repo's top, one Python at a time, 3.11 to 3.13:

```
PYTHONPATH="$PWD/src" python -m pytest tests/priced_plans tests/f15_fix/test_f15_priced.py tests/demo_recording/test_dr_priced.py
```
