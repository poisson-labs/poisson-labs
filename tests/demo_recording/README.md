# The demo recording's tests

Tests for the lab module that records the keyless demo's two sides: the fork of the airline
agent at its source commit (`base`) and with the one planted change (`change`), on one Prove salt,
through the lab's own harness and gateway, sealed, replayed at $0, compared by Prove, and written
up as the `demo.json` the demo wheel ships. The module is an internal job kind of the local
server, `demo_recording`, in the package `poisson_labs.demo_recording`.

172 tests hold the 44 invariants DR.1 to DR.44. Where the module and a test disagree, that is
a defect to raise; a test is never bent to fit.

No test calls a model, reads a key or spends. `git` is real. Prove is stood in, but for one test.

## Run them

    python -m pytest tests/demo_recording

From the repo's top, one Python at a time, 3.11 to 3.13, macOS or Linux, with the lab installed
(or `PYTHONPATH="$PWD/src"`). A run takes about five minutes. `-m unit`, `-m server`, `-m git`,
`-m prove` and `-m paid` run one lane.

| needs | tested on |
|---|---|
| `pytest` | 9.2.0 |
| `poisson-contract-tests` (this repo's `contract-tests/`, installed) | 1.1.4 |
| `poisson-graph` (the change library reads the recorded runs for real) | 0.1.0 |
| `mcp` (one test asks the lab's MCP server for its tools) | 2.3.0 |
| `git` | 2.33 or later |
| for DR.43 alone: a real `poisson-prove` on `PATH`, and the package its capture of the OpenAI client needs, `openinference-instrumentation-openai` | 0.5.0 |

## Without the module

Every test starts by importing `poisson_labs.demo_recording`, inside the test's own call
(`conftest.py`). Without the module each test is one plain failure, `ModuleNotFoundError`, and
none errors at collection or in a fixture: no fixture does anything until the module is there.

## The world the tests run in

`dr_support.World` is the keyless demo's world (`tests/keyless_demo/kd_world.py`): the lab's local
server through its own loader, the real harness and gateway, the real change library, and a
stand-in Prove that really runs each job's spec through the lab's rollout.

- **The fork checkout** is a copy of the keyless demo's fixture airline
  (`tests/keyless_demo/fixture/demo/poisson_labs_demo/repo`): three scenarios, a simulated
  customer, a real git checkout whose setup file is accepted. Its one model host points at a
  scripted provider on loopback (`kd_provider.Provider`), so every call the gateway forwards stops
  on this machine. Three things are changed in the copy, and said in `dr_support.py` where they
  are made: one part is added that no conversation reaches (`airline/loyalty.py`); the agent is no
  longer declared to call the refund policy part, so that a scenario that never checks the policy
  reads "not seen" for it and not "not known"; and the agent marks a tool call's span with the
  keys real Prove reads as a tool call.
- **The planted change** is the fixture demo's own patch to `prompts/refunds.md`. Under it the
  scripted agent stops refunding: `refund_request` goes worse and nothing else moves. On a
  baseline of 30 conversations a scenario the change library reads `refund_request` and
  `irregular_ops` as reached and `baggage_claim` as not seen.
- **The stand-in Prove** (`standins/prove_cli.py`) is the keyless demo's, which takes a salt and
  works out its own `diff` from the two runs' rows, with what Prove 0.5.0 has beside: its version
  line, `--salt` and `--pair-with` refused together, the design objects of a dry run, the power
  gate's refusal, and the gate's setting kept with a run and printed by `diff` as its threshold.
  It reads `--max-mde=<v>` only: a bare word after `--max-mde` is a second spec, as it is for the
  other stand-ins of this repo.
- **`dr_read.run_once`** runs one job to its end and reads everything it left, while watching the
  two places a job meets the tape module: every gateway session opened and every call of the
  recorder at `poisson_labs.server.engines.recorder`. Two jobs are made once for the tests that
  only read one (`recording` and `pilot` in `conftest.py`), with the network made to raise for
  everything but loopback and with key-shaped markers planted round them.

## Choices these tests hold

Where the module's behaviour could be read more than one way, the tests hold the reading below.

| | |
|---|---|
| the request | O20's body has a required `outcome: {event, scenario}`; the lab writes `expected: "worse"` beside them in the design |
| the two clients | from `mcp` and `action`, a body of this kind answers 403 `not_allowed` before any other check of the body |
| a pilot | writes gate 2's reading and goes on to its change side whatever it reads; it replays its base side, makes one `diff`, and never writes `demo.json` |
| `job.json` | the `demo_recording` block is read from the file's top, or from its `job` object |
| a gate's entry | exactly `passed`, `read` and `sentence`; gates 3 and 4 name the documents they read |
| sweep names | `<job>-base` and `<job>-change` |
| a miss in a replay | ends the job `failed`, `tape_miss`; an exchange never asked for fails gate 4 and the job ends `done` |
| `recorded.prove_version` | the version word of `poisson-prove --version`, without the Python it names |
| a side's `tapes` in the block | the count of its sealed tapes |
| `demo.json` outside `design` | no verdict word, no result key, no number but a count; `design` is the plan's, whole |
| `max_mde` | a plain decimal string above 0 and at most 1, as fix plans read it; no exponent, no space |
| the plan's `design` row | prints the gate's setting as given or to three places, and Prove's default as `0.200` |

Not held, and why: that a pilot's salt is drawn again when it equals a recording's (a clash of
two 64-bit draws cannot be made from outside; the tests hold that the two differ); `judge_served`
failing gate 4 (no conversation of the fixture has a judge; it is held false); the command's flag
names (`python -m poisson_labs.demo_recording plan`), which are the module's to choose.

## What waits, and on what

Two tests are red on a right build (`@pytest.mark.waits`):

| invariant | test | waits on |
|---|---|---|
| DR.5 | `test_dr_5_a_patch_of_a_declared_scenario_file_is_refused_with_the_file` | the harness loader taking a `files` key on a `[[scenarios]]` entry. Until then a fork that declares one does not load, and the plan is `setup_invalid`. It goes green then with no change |
| DR.44 | `test_dr_44_the_paid_recording_read_afterwards` | the paid recording. `POISSON_DEMO_RECORDING_JOB` names its job's folder; the test reads it at $0 and is never the thing that makes it. What it reads (`dr_checks.check_job_folder`) is held of a recording made here by `test_dr_44_what_is_read_of_the_paid_recording_holds_of_a_recording_made_here` |

DR.43 is red wherever no real Prove 0.5.0 is installed with its capture package, and green where
both are.

## The invariants and their tests

Lanes: **U** in process, **S** through the server's loader, **G** real git, **R** real Prove at
$0, **H** the paid run read afterwards. DR.33 and DR.34 are checked in process on the files a job
left; the job that leaves them runs through the server.

| invariant | what | lane | tests | by name (file) |
|---|---|---|---|---|
| DR.1 | a plan is made and nothing started | S | 2 | `test_dr_1_a_plan_is_made_and_nothing_is_started` (plan); `test_dr_1_the_plan_is_served_as_it_was_made` (plan) |
| DR.2 | refused to `mcp` and `action`; named by no tool, chat command, page or `poisson` word | S | 6 | `test_dr_2_the_kind_is_refused_to_this_client_before_any_other_check` (2 cases) (plan); `test_dr_2_the_same_wrong_bodies_from_the_command_are_bad_requests` (plan); `test_dr_2_the_mcp_plan_tool_does_not_name_the_kind` (plan); `test_dr_2_the_chat_and_the_command_tree_do_not_name_the_kind` (plan); `test_dr_2_no_page_of_the_dashboard_names_the_kind` (plan) |
| DR.3 | required keys; `max_mde` in range, no default | S | 33 | `test_dr_3_a_body_without_a_required_key_is_a_bad_request` (10 cases) (plan); `test_dr_3_a_max_mde_outside_its_range_is_a_bad_request` (13 cases) (plan); `test_dr_3_a_max_mde_inside_its_range_is_passed_as_given` (4 cases) (plan); `test_dr_3_nothing_is_put_in_place_of_a_missing_max_mde` (plan); `test_dr_3_a_field_of_another_kind_is_a_wrong_field` (5 cases) (plan) |
| DR.4 | an unknown commit; a checkout that is not clean | S, G | 4 | `test_dr_4_a_commit_the_checkout_lacks` (plan); `test_dr_4_a_checkout_with_uncommitted_changes` (3 cases) (plan) |
| DR.5 | a patch that is refused | S, G | 6 | `test_dr_5_a_patch_that_does_not_apply` (plan); `test_dr_5_a_patch_of_more_than_one_file_is_refused_with_the_count` (plan); `test_dr_5_a_patch_of_the_setup_file_is_refused_with_the_file` (plan); `test_dr_5_a_patch_that_changes_no_file_is_refused` (plan); `test_dr_5_the_planted_change_itself_is_taken` (plan); `test_dr_5_a_patch_of_a_declared_scenario_file_is_refused_with_the_file` (plan) |
| DR.6 | every scenario; 30 replicates; the smoke at replicate 0 | S | 19 | `test_dr_6_a_recording_that_leaves_a_scenario_out` (plan); `test_dr_6_a_pilot_may_name_fewer_scenarios` (plan); `test_dr_6_the_scenarios_are_kept_in_the_setups_order` (plan); `test_dr_6_a_recording_under_thirty_replicates_is_a_bad_request` (7 cases) (plan); `test_dr_6_a_pilot_takes_one_replicate_and_no_fewer` (plan); `test_dr_6_a_smoke_at_a_replicate_other_than_0_is_a_bad_request` (7 cases) (plan); `test_dr_6_a_scenario_the_setup_does_not_hold` (plan) |
| DR.7 | the salt | S | 2 | `test_dr_7_the_salt_is_sixteen_lower_case_hex_and_each_plan_draws_its_own` (plan); `test_dr_7_a_pilots_salt_is_not_a_recordings_on_the_same_system` (plan) |
| DR.8 | the two dry runs | S | 3 | `test_dr_8_both_dry_runs_carry_the_salt_the_size_and_the_gate_and_never_pair` (plan); `test_dr_8_the_base_dry_run_is_in_the_commits_export_and_the_change_one_in_the_patched_export` (plan); `test_dr_8_sides_are_proves_documents_as_printed` (plan) |
| DR.9 | Prove's refusal | S | 3 | `test_dr_9_proves_refusal_makes_the_plan_not_ready_with_its_own_line` (2 cases) (plan); `test_dr_9_no_dry_run_is_asked_again_at_a_size_of_the_labs_own` (plan) |
| DR.10 | the design and its digest | S | 5 | `test_dr_10_the_design_and_its_digest` (3 cases) (plan); `test_dr_10_the_design_is_in_the_plan_before_anything_can_start` (plan); `test_dr_10_the_estimate_is_the_two_dry_runs_added_and_every_command_is_listed` (plan) |
| DR.11 | a design already recorded | S | 5 | `test_dr_11_a_pilot_of_the_same_design_does_not_count` (again); `test_dr_11_a_recording_of_a_design_already_recorded_is_refused_naming_the_job` (again); `test_dr_11_another_design_and_a_pilot_are_still_planned` (again); `test_dr_11_a_plan_made_before_the_design_was_recorded_does_not_start_a_second_recording` (again); `test_dr_11_a_recording_that_never_started_its_change_side_does_not_count` (again) |
| DR.12 | what earlier jobs spent | S | 2 | `test_dr_12_spent_before_is_the_sum_of_every_earlier_demo_recording_job_pilots_included` (again); `test_dr_12_jobs_of_other_kinds_are_not_counted` (again) |
| DR.13 | the plan's lines | U | 7 | `test_dr_13_the_plan_line_and_its_rows` (words); `test_dr_13_a_pilots_first_line_and_its_then_row` (words); `test_dr_13_the_gates_setting_and_proves_default_are_both_printed` (3 cases) (words); `test_dr_13_the_figure_it_can_see_is_proves_and_no_other` (words); `test_dr_13_a_plan_that_is_not_ready_says_its_reason_and_no_figure` (words) |
| DR.14 | the base side's sweep | S | 1 | `test_dr_14_the_base_sides_sweep` (sides) |
| DR.15 | the change side's sweep | S | 1 | `test_dr_15_the_change_sides_sweep` (sides) |
| DR.16 | one salt, the same seeds | S | 2 | `test_dr_16_both_sides_are_on_the_plans_salt_and_the_change_on_the_bases_seeds` (sides); `test_dr_16_a_base_run_on_another_salt_fails_the_job_before_the_change_side` (sides) |
| DR.17 | where the tapes are | S | 2 | `test_dr_17_the_tapes_are_under_base_and_change_and_nowhere_else` (sides); `test_dr_17_tapes_json_lists_exactly_the_sealed_tapes_each_with_its_sides_run` (sides) |
| DR.18 | sealing; the side manifests | S | 2 | `test_dr_18_each_side_is_sealed_through_the_recorder_once_its_session_is_closed` (sides); `test_dr_18_each_side_manifest_holds_the_eighteen_keys` (sides) |
| DR.19 | the two trees | S, G | 4 | `test_dr_19_the_change_tree_differs_from_the_base_tree_in_the_one_file` (sides); `test_dr_19_the_patch_is_applied_by_git_in_the_change_tree_once_and_nowhere_else` (sides); `test_dr_19_trees_is_gone_after_the_job` (sides); `test_dr_19_trees_left_by_a_server_that_stopped_under_the_job_is_removed_at_the_next_start` (sides) |
| DR.20 | the registered checkout untouched | S, G | 2 | `test_dr_20_the_registered_checkout_is_byte_for_byte_as_before` (sides); `test_dr_20_the_plan_too_leaves_the_checkout_and_its_git_folder_alone` (sides) |
| DR.21 | the job's own Prove store | S | 1 | `test_dr_21_every_prove_store_the_job_writes_is_its_own` (sides) |
| DR.22 | the cap carried from side to side | S | 2 | `test_dr_22_the_change_sides_gateway_holds_the_cap_less_what_the_base_side_spent` (cap); `test_dr_22_with_nothing_left_the_change_side_does_not_start` (cap) |
| DR.23 | a cap stop | S | 3 | `test_dr_23_the_cap_on_the_base_side` (cap); `test_dr_23_the_cap_on_the_change_side` (cap); `test_dr_23_a_persons_stop_seals_what_finished` (cap) |
| DR.24 | replays and diffs spend nothing | S | 2 | `test_dr_24_the_replays_and_diffs_add_no_ledger_line` (cap); `test_dr_24_no_gateway_but_the_two_sides_can_reach_the_provider` (cap) |
| DR.25 | the smoke replay | S | 1 | `test_dr_25_the_smoke_replay_is_one_conversation_from_the_base_tape_of_replicate_0` (gates) |
| DR.26 | the four replays | S | 2 | `test_dr_26_the_four_replays` (gates); `test_dr_26_a_pilot_replays_its_base_side_and_no_more` (gates) |
| DR.27 | gate 1 | S | 13 | `test_dr_27_gate_1_fails_when_the_approved_plans_design_changed` (gates); `test_dr_27_gate_1_fails_on_a_prove_below_0_5_0_or_not_a_final_release` (4 cases) (gates); `test_dr_27_gate_1_passes_on_a_final_release_at_or_above_0_5_0` (5 cases) (gates); `test_dr_27_gate_1_fails_when_a_model_cannot_be_priced` (gates); `test_dr_27_a_plan_whose_model_has_no_price_is_not_ready` (gates); `test_dr_27_gate_1_fails_when_the_checkout_is_no_longer_clean` (gates) |
| DR.28 | gate 2 | S | 4 | `test_dr_28_gate_2_passes_with_a_scenario_not_seen_and_one_reached` (gates); `test_dr_28_gate_2_fails_and_no_change_side_starts` (2 cases) (gates); `test_dr_28_a_pilot_writes_gate_2s_reading_and_goes_on_to_its_change_side` (gates) |
| DR.29 | gate 3 | S | 6 | `test_dr_29_gate_3_passes_on_two_diffs_that_say_worse_on_one_scenario` (gates); `test_dr_29_gate_3_does_not_pass` (5 cases) (gates) |
| DR.30 | gate 4 | S | 3 | `test_dr_30_gate_4_passes_on_replays_with_no_miss_and_nothing_unasked` (gates); `test_dr_30_gate_4_does_not_pass_on_an_exchange_never_asked_for` (gates); `test_dr_30_a_miss_ends_the_job_failed_and_no_call_is_forwarded` (gates) |
| DR.31 | a failed gate ends the job done | S | 1 | `test_dr_31_every_gate_passed_and_the_block_says_so` (gates) |
| DR.32 | when `demo.json` exists | S | 2 | `test_dr_32_demo_json_is_written_when_every_gate_passed` (manifest); `test_dr_32_a_pilot_never_writes_demo_json` (manifest) |
| DR.33 | its eleven keys, read back | U, S | 4 | `test_dr_33_the_eleven_keys_and_their_values` (manifest); `test_dr_33_every_value_reads_back_from_the_documents_the_job_left` (manifest); `test_dr_33_the_keyless_demos_own_checks_hold_of_the_jobs_files` (manifest); `test_dr_33_a_demo_json_that_disagrees_with_a_side_manifest_is_not_left_behind` (manifest) |
| DR.34 | no result in it | U | 2 | `test_dr_34_no_result_outside_the_design` (manifest); `test_dr_34_every_number_in_the_design_is_a_count` (manifest) |
| DR.35 | its design is the plan's | S | 1 | `test_dr_35_the_design_is_the_plans_byte_for_byte` (manifest) |
| DR.36 | its costs are the tapes' | S | 2 | `test_dr_36_the_costs_are_the_sums_of_each_sides_tapes` (manifest); `test_dr_36_the_costs_follow_the_tapes_and_not_the_gateways_tally` (manifest) |
| DR.37 | its models and Prove version | S | 1 | `test_dr_37_the_models_are_each_side_manifests_and_the_prove_version_is_the_one_printed` (manifest) |
| DR.38 | `change/` and `packages.json` | S | 2 | `test_dr_38_change_holds_the_plans_patch_and_its_label_and_nothing_else` (manifest); `test_dr_38_packages_json_names_the_interpreters_distributions` (manifest) |
| DR.39 | no model request but through a recording gateway | S | 2 | `test_dr_39_the_job_runs_to_done_with_the_network_made_to_raise` (never); `test_dr_39_no_model_request_leaves_but_through_a_gateway_in_record_mode` (never) |
| DR.40 | nothing written outside the job's folder | S | 1 | `test_dr_40_the_job_writes_nothing_outside_its_own_folder` (never) |
| DR.41 | no key kept | S | 1 | `test_dr_41_no_planted_key_marker_is_in_any_request_tape_log_or_document` (never) |
| DR.42 | no sweep after sealing but the four replays | S | 2 | `test_dr_42_no_sweep_after_the_change_side_is_sealed_but_the_four_replays` (never); `test_dr_42_a_pilot_never_writes_demo_json_and_records_each_side_once` (never) |
| DR.43 | a recording on real Prove at no cost | R | 1 | `test_dr_43_a_recording_on_real_prove_at_no_cost` (real) |
| DR.44 | the paid recording, read afterwards | H | 2 | `test_dr_44_what_is_read_of_the_paid_recording_holds_of_a_recording_made_here` (real); `test_dr_44_the_paid_recording_read_afterwards` (real) |

| file | invariants | tests |
|---|---|---|
| `test_dr_again.py` | DR.11, DR.12 | 7 |
| `test_dr_cap.py` | DR.22, DR.23, DR.24 | 7 |
| `test_dr_gates.py` | DR.25, DR.26, DR.27, DR.28, DR.29, DR.30, DR.31 | 30 |
| `test_dr_manifest.py` | DR.32, DR.33, DR.34, DR.35, DR.36, DR.37, DR.38 | 14 |
| `test_dr_never.py` | DR.39, DR.40, DR.41, DR.42 | 6 |
| `test_dr_plan.py` | DR.1, DR.2, DR.3, DR.4, DR.5, DR.6, DR.7, DR.8, DR.9, DR.10 | 83 |
| `test_dr_real.py` | DR.43, DR.44 | 3 |
| `test_dr_sides.py` | DR.14, DR.15, DR.16, DR.17, DR.18, DR.19, DR.20, DR.21 | 15 |
| `test_dr_words.py` | DR.13 | 7 |
