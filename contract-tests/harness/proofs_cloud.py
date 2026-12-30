"""The planted checks of contract 1.3 on a backend with no checkout, `proof_cloud:records`. See `proofs.py` for what a
row states. Each names one thing the stand-in cloud does wrong and the test that fails it.

There is no older side: 1.2 had none of these tests, or had them of a shape no backend serves now.
"""

from __future__ import annotations

from proofs import Proof

F = "1.3"
RECORDS = {"loader": "proof_cloud:records"}


def P(test: str, plant: str, what: str) -> Proof:
    return Proof(F, test, plant, what, "added", **RECORDS)


PROOFS: list[Proof] = [
    # ---- what the backend says of itself
    P("OT129", "health_says_not_ok", "with a part gone, O1 answers 200 with `ok: false`"),
    P("OT129", "health_names_the_host", "with a part gone, O1's reason and sentence name a host"),
    P("OT131", "open_call_not_found_with_no_checkout", "O8, not served, answers 404 `not_found`"),
    P("FT128", "listed_call_answers_402", "C30, not served, answers 402"),
    P("FT128", "contract_says_c30_served", "`GET /contract` says C30 is served, and it answers `not_in_this_version`"),
    # ---- signing in and out
    P("FT117", "device_address_holds_the_code", "C25 also answers `verification_uri_complete`, an address with the code in it"),
    P("FT117", "device_says_no_such_team", "C25 answers 404 for a team that does not exist"),
    P("FT118", "one_token_for_both", "C26 answers one token twice, for the terminal and for the MCP server"),
    P("FT118", "second_token_given", "C26 gives a second token, for the MCP server"),
    P("FT118", "second_token_not_named", "C26 leaves `mcp_token` out"),
    P("FT118", "token_never_expires", "the terminal's token still answers after its 30 days"),
    P("FT119", "replay_ends_nothing", "a second poll is refused `replayed` and the token goes on working"),
    P("FT119", "replay_answers_the_token", "a second poll is refused `replayed` and its answer carries the token"),
    P("FT120", "lapsed_poll_still_waits", "a value past its life answers `pending`"),
    P("FT120", "team_required_every_time", "`team_required` is answered at every poll, not once"),
    P("FT121", "token_under_any_word", "a token answers under any client word"),
    P("FT121", "terminal_token_works_as_mcp", "the terminal's token answers under `mcp`"),
    P("FT122", "logout_ends_nothing", "signing out answers `ended: true` and the token goes on working"),
    P("FT122", "logout_ends_the_members_every_token", "signing out ends a second terminal's token too"),
    P("FT135", "viewer_connected", "the read-only seat is given a token"),
    P("FT135", "password_connected", "a member who signed in with a password is given a token"),
    # ---- who is asking
    P("FT123", "whoami_needs_read", "O3 refuses a token whose one scope is `send`"),
    P("FT123", "machine_named_by", "O3 names a person for a machine's token"),
    P("FT124", "bad_token_named_on_a_session_call", "a bad token on a session's call answers 401, and a good one 403"),
    P("FT124", "token_reads_the_switches", "a member's token reads the switches and the projects"),
    P("FT124", "cookie_beside_a_token_is_read", "a session's call that carries a token is answered from the cookie beside it"),
    P("FT132", "session_has_scopes", "O3 gives a session a token's scopes"),
    P("FT132", "session_role_left_out", "O3 leaves the session's role out"),
    P("FT132", "cookie_under_any_word", "the session's cookie is taken under `cli`"),
    P("FT134", "viewer_reads_the_switches", "the read-only seat is answered the switches"),
    P("FT134", "viewer_changes_a_switch", "the read-only seat turns a switch on"),
    # ---- projects
    P("FT47a", "projects_not_in_slug_order", "the projects are listed in the reverse of slug order"),
    P("FT47a", "project_has_an_install", "a project a session made carries an install"),
    P("FT47a", "project_system_is_the_customers_id", "a project's `system.id` is the customer's own id"),
    P("FT100a", "typed_name_kept", "C22.3 takes `cs-Returns` and answers the name as given"),
    P("FT100a", "typed_name_slugged", "C22.3 takes a name that is not a slug and makes the project under a slug it makes"),
    P("FT100a", "name_pattern_loose", "C22.3 takes an underscore, two dashes together and a dash at either end"),
    P("FT100a", "invalid_name_unreasoned", "C22.3 refuses the name as 400 `bad_request` with no reason"),
    P("FT100a", "invalid_name_as_unknown_field", "C22.3 refuses the name as 400 `unknown_field`"),
    P("FT100a", "invalid_name_registered", "C22.3 answers `invalid_name` and makes the project all the same"),
    P("FT100a", "every_name_refused", "C22.3 answers `invalid_name` for a slug too"),
    P("FT103a", "project_key_optional", "C22.3 with no `Idempotency-Key` makes a project"),
    P("FT116a", "invalid_name_said_otherwise", "`invalid_name` carries another sentence, without the name"),
    # ---- results sent
    P("FT2", "c1_stores_it_written_again", "C1's receipt is the digest of the record written again, not of the bytes sent"),
    P("FT3", "c1_second_send_is_201", "the same bytes again answer 201"),
    P("FT4", "c1_drops_an_unnamed_field", "C1 takes a record with a field the format does not name, and drops it"),
    P("FT5", "c2_has_whatever_is_asked", "C2 says it holds every id asked for"),
    P("FT6a", "c2_names_every_tenants", "C2 says it holds a record another tenant sent"),
    P("FT96", "c1_needs_a_seed", "C1 refuses a record whose conversations name no seed"),
    P("FT125", "c1_makes_the_project", "a send for a system no project has makes the project"),
    P("FT125", "c1_takes_with_sending_off", "C1 stores a record of a project whose switch is off"),
    P("FT126", "c1_replaces_the_copy_held", "a held id with other bytes replaces the copy held"),
    P("FT126", "c1_receipt_dated_now", "a second send answers a new `received_at`"),
    P("FT126", "held_differs_names_the_copy_sent", "`held_differs` answers the digest of what was sent"),
    P("FT127", "c1_machine_sends_anywhere", "a machine's token stores another project's record"),
    P("FT127", "c1_machine_told_what_exists", "a machine's token is told a system has no project"),
    P("FT131", "c1_machine_told_what_exists", "a machine's token is told a system has no project"),
    P("FT131", "c2_machine_sees_the_team", "C2 tells a machine's token of the team's other projects' records"),
    P("FT133", "c1_receipt_before_the_switch", "a held record answers its receipt with the switch off"),
    P("FT136", "deleted_record_stored_again", "a deleted record sent again is stored"),
    P("FT136", "deleted_record_gone_for_a_day", "a deleted record is taken again once 24 hours are past"),
    P("FT136", "deleted_id_never_taken", "a deleted id is refused with other bytes too"),
    # ---- the four switches
    P("FT13", "by_not_checked", "`PUT /consent` takes a change with no `by`, and with another member's"),
    P("FT13", "consent_record_lacks_the_words", "the consent record does not hold the words agreed to"),
    P("FT14a", "send_content_turned_on", "`send_content` can be turned on"),
    P("FT14a", "unavailable_switch_has_words", "the switch that cannot be turned on carries words to agree to"),
    P("FT78a", "training_turns_on_statistics", "turning `training` on turns `pooled_statistics` on"),
    P("FT78a", "send_records_is_every_projects", "turning `send_records` on for one project turns it on for every one"),
    P("FT115", "consent_oldest_first", "`records` is oldest first"),
    P("FT115", "consent_page_key_is_cursor", "the next page of `records` is under `cursor`"),
]

LOCAL = [
    # ---- the open calls, on a backend with a checkout
    Proof(F, "OT3", "address_calls_unlisted", "`GET /contract` lists none of C25 to C41", "check"),
    Proof(F, "OT89", "format_omits_pr", "the published format does not name `pr`", "check"),
    Proof(F, "OT129", "health_not_checked", "with a part gone, O1 answers as if nothing were wrong", "added"),
    Proof(F, "OT129", "health_says_not_ok", "with a part gone, O1 answers 200 with `ok: false`", "added"),
    Proof(F, "OT130", "pr_with_title", "a record's `pr` carries the pull request's title", "added"),
    Proof(F, "OT130", "pr_with_merge_base", "a record's `pr` carries the merge base", "added"),
    Proof(F, "OT130", "pr_left_out", "no record has a `pr`", "added"),
    Proof(F, "OT130", "pr_never_null", "a record no pull request made has an empty `pr`, not `null`", "added"),
    Proof(F, "OT133", "keys_ignore_system", "O5 answers the same whatever system is asked of", "added"),
    # ---- what the local server does not serve
    Proof(F, "LT17", "address_call_402", "a call made only at a cloud address answers 402 at home", "added"),
    Proof(F, "LT17", "address_calls_said_served", "`GET /contract` says C25 is served at home", "added"),
    Proof(F, "LT17", "address_calls_unlisted", "`GET /contract` lists none of C25 to C41", "added"),
    Proof(F, "LT17", "two_runs_beside_unlisted", "`GET /contract` leaves out one of C40's five calls", "added"),
    Proof(F, "LT17", "task_sets_said_served", "`GET /contract` says C39 is served at home", "added"),
    Proof(F, "LT17", "task_sets_answered_at_home", "C39 answers 200 at home, listed as not served", "added"),
]
LATER_ONE = {"loader": "proof_full:later"}
FROZEN = [
    # ---- what waits for a later minor: not run now, and it holds what it says on the backend that serves it
    Proof(F, "FT14b", "", "`POST /content` is reserved", "wait", loader="proof_full:full"),
    Proof(F, "FT47b", "", "a project has 1.3's keys", "wait", loader="proof_full:full"),
    Proof(F, "FT48", "", "C22.3 takes no `type`", "wait", loader="proof_full:full"),
    Proof(F, "FT78b", "", "`POST /content` is reserved", "wait", loader="proof_full:full"),
    Proof(F, "FT48", "", "C22.3 takes `type` again", "kept", **LATER_ONE),
    Proof(F, "FT78b", "", "`POST /content` is served", "kept", **LATER_ONE),
]
PROOFS += LOCAL + FROZEN

PROOFS += [
    # ---- a job names its record, and a record is asked for through its system
    Proof(F, "OT132", "job_record_read_now", "an ended job's `send` and `system_id` are the setup file's now", "added"),
    Proof(F, "OT132", "job_record_as_it_started", "an ended job's `send` and `system_id` are the setup file's when the job started", "added"),
    Proof(F, "OT132", "job_record_of_a_failed_run", "a baseline that failed or was stopped with part of a run kept has a record", "added"),
    Proof(F, "OT132", "job_record_with_kind", "a job's `record` has a fourth key, `kind`", "added"),
    Proof(F, "OT132", "job_record_left_out", "an ended job has no `record`", "added"),
    Proof(F, "OT134", "consent_lines_whole", "O43 copies each line of the consent file whole", "added"),
    Proof(F, "OT135", "preview_ignores_system", "O43 with `?system=` answers the first system's record", "added"),
]

PROOFS += [
    # ---- task sets and runs: a backend that serves C39, C40 and C41 passes, and one that serves them wrongly does not
    Proof(F, "FT124", "serves_task_runs", "C39 and C40 are served, to a session alone", "kept", **RECORDS),
    Proof(F, "FT128", "serves_task_runs", "C39, C40 and C41 are served, C41 to anyone", "kept", **RECORDS),
    P("FT124", "serves_task_runs,task_runs_take_a_token", "C40 is answered to a member's token"),
    P("FT128", "serves_task_runs,task_format_needs_the_client_headers", "C41 with neither client header answers 400"),
    P("FT128", "two_runs_beside_unlisted", "`GET /contract` leaves out one of C40's five calls"),
]

READS = {"loader": "proof_cloud:reads"}
PROOFS += [
    # ---- deleting a set or a run: two more calls of C39 and C40, each served or not whatever its id's others are.
    # The older side of these rows is the package at 1.3.10
    Proof(F, "OT3", "set_delete_unlisted", "`GET /contract` leaves out C39's `DELETE`", "wrong"),
    Proof(F, "OT3", "run_delete_unlisted", "`GET /contract` leaves out C40's `DELETE`", "wrong"),
    Proof(F, "LT17", "set_delete_unlisted", "`GET /contract` leaves out C39's `DELETE`", "wrong"),
    Proof(F, "LT17", "run_delete_unlisted", "`GET /contract` leaves out C40's `DELETE`", "wrong"),
    Proof(F, "LT17", "set_delete_answered_at_home", "C39's `DELETE` answers 202 at home, listed as not served", "wrong"),
    Proof(F, "LT17", "run_delete_answered_at_home", "C40's `DELETE` answers 202 at home, listed as not served", "wrong"),
    Proof(F, "FT128", "set_delete_unlisted", "`GET /contract` leaves out C39's `DELETE`", "wrong", **RECORDS),
    Proof(F, "FT128", "run_delete_unlisted", "`GET /contract` leaves out C40's `DELETE`", "wrong", **RECORDS),
    Proof(F, "FT124", "serves_task_runs,set_delete_takes_a_token", "C39's `DELETE` is answered to a member's token", "wrong", **RECORDS),
    Proof(F, "FT124", "serves_task_runs,run_delete_takes_a_token", "C40's `DELETE` is answered to a member's token", "wrong", **RECORDS),
    Proof(F, "FT124", "serves_task_runs,deletes_not_served_yet", "C39 and C40 are served but for their `DELETE`", "kept", **RECORDS),
    Proof(F, "FT128", "serves_task_runs,deletes_not_served_yet", "C39 and C40 are served but for their `DELETE`", "kept", **RECORDS),
    # ---- a path OT5 asks for is one no version lists
    Proof(F, "OT5", "serves_deleting_a_system", "C36's `DELETE /systems/{system}` is served, and answers a token 403", "right", **RECORDS),
    Proof(F, "OT5", "serves_task_runs", "C39 and C40 are served, their `DELETE` with them, and answer a token 403", "kept", **RECORDS),
    # ---- the preview is asked for where it is served, and a record is still nobody else's
    Proof(F, "FT6b", "", "a backend that gives a comparison and serves no preview", "right", **READS),
    Proof(F, "FT6b", "serves_the_preview", "a backend that serves the preview too, of one's own records", "kept", **READS),
    Proof(F, "FT6b", "serves_the_preview,preview_shows_every_tenants", "the preview gives one tenant's record to another", "check", **READS),
    Proof(F, "FT6b", "comparison_shows_every_tenants", "O33 gives one tenant's comparison to another, no preview served", "check", **READS),
    Proof(F, "FT6b", "held_shows_every_tenants", "C35 gives one tenant's record to another's admin", "check", **READS),
    # ---- Trace is given the ratio that was asked for, at home
    Proof(F, "OT105", "ratio_always_1_5", "O37 gives Trace a ratio of 1.5 whatever it is asked", "check"),
]
