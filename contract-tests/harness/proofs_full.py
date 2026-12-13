"""The planted checks of group F, and of the group O tests that reach a full backend's C22 calls.

Each row runs against `proof_full:full`, the throwaway backend with its cloud half. See
`proofs.py` for what a row states. A `wait` row takes one call away by a plant
(`not_served_<id>`), so that the same test's run with no plant is still a pass.
"""

from __future__ import annotations

from proofs import Proof, R, W

FULL = {"loader": "proof_full:full"}
#: The group O sweeps of C22 run against a backend that serves three C22 calls and no other cloud call.
THREE = {**FULL, "serve": "C22.1,C22.2,C22.16"}


def wait(finding, test, plant, what) -> Proof:
    return Proof(str(finding), test, plant, what, "wait", **FULL)


PROOFS = [
    # ---- problem 2: an `rfs_` id is a word; what is no word is refused
    R(2, "FT40", "", "a detail of the `rfs_` shape that names no refusal is taken: it is a word", **FULL),
    W(2, "FT40", "detail_loose", "C21.6 refuses a detail with a space or a capital, and takes a hyphen, a leading digit and 65 characters", **FULL),
    # ---- problem 3: the preview's runs, the before-run first
    R(3, "FT96", "", "O43's preview lists the before-run first and the arm last; C1 stores it", **FULL),
    # ---- problem 5: C22.26 takes `by` or none
    R(5, "FT64", "", "a release with no `by` frees the lease", **FULL),
    # ---- problem 7: a slot the clock was moved past is missed, never run
    R(7, "FT77", "", "slots passed by `advance` are missed; the next slot's job starts 6 seconds after it comes", **FULL),
    # ---- problem 14: C20's `GET` holds consent records and no key of its own for a switch
    R(14, "FT78", "", "C20's `GET` answers `{schema, records}` and no top-level key for either switch", **FULL),
    # ---- problem 24: C7 and C14 hold three records before their paging is held
    W(24, "FT9", "c14_ignores_limit", "C14 answers every record whatever `limit`, once it has any", **FULL),
    # ---- problem 25: the destination's host
    W(25, "FT54", "alerts_no_host", "C22.11 answers no host of the destination", **FULL),
    # ---- problem 26: every audit holds rows before its paging is held
    W(26, "FT58", "audit_change_ignores_limit", "the `change` audit ignores `limit` when it has rows", **FULL),
    # ---- problem 27: the comment of a check the cap refused
    W(27, "FT61", "refused_comment_lacks_figures", "the refused check's comment holds neither its sentence nor its figures", **FULL),
    # ---- problem 28: 1.0's ten are null until set
    W(28, "FT94", "settings_default_q", "`q` answers 0.05 though it was never set", **FULL),
    # ---- problem 29: one snapshot, while a `PUT` is being answered
    W(29, "FT91", "settings_torn_put", "a `PUT` of two fields writes one, waits, and writes the other, and a read comes between", **FULL),
    # ---- problem 30: the same upload refused one way
    W(30, "FT14", "content_refused_two_ways", "`POST /content` is refused 403 `not_allowed` the first time and 409 `refused` the second", **FULL),
    # ---- problem 31: no local path anywhere in C21.7's answer
    W(31, "FT93", "settings_read_leaks_repo_path", "C21.7 answers, outside `clones`, the folder the registration gives for a declared repo", **FULL),
    # ---- problem 32: line 2 is no headline
    W(32, "FT36", "alert_line2_headline", "line 2 of the alert adds a made-up headline after the gate's word and the sentence", **FULL),
    # ---- problem 33: the report's own words
    W(33, "FT59", "report_words_only_in_prove", "C22.17's report carries Prove's document, and its own `verdict` and sentence are null", **FULL),
    # ---- problem 34: a field is named as a word of its own
    W(34, "FT71", "format_omits_short", "the published format leaves out `t`, `x` and `id`", **FULL),
    # ---- problem 42: C21.4 ends its own lease alone
    W(42, "FT31", "end_any_lease", "C21.4 ends whichever lease is named, whatever arm, try or set the body gives", **FULL),
    # ---- problem 43: the outcome's set and try are the body's
    W(43, "FT86", "record_ignores_body_try", "C21.5 files an outcome whose `change_set` or `try` is not the body's", **FULL),
    # ---- problem 44: a body field no runner call names
    W(44, "FT38", "runner_ignores_unknown_body_field", "the six `POST` calls take a body field they do not name", **FULL),
    # ---- problem 45: no cap on `manual`, no cap of zero
    W(45, "FT49", "manual_cap_set", "C22.6 for `manual` answers 200 and sets a cap", **FULL),
    W(45, "FT62", "cap_zero_ok", "C22.21 takes a cap of 0.00", **FULL),
    # ---- problem 46: C1 holds its format and its limit
    W(46, "FT4", "c1_no_schema_check", "C1 stores a record whose `schema` is not the format's", **FULL),
    W(46, "FT4", "c1_no_size_limit", "C1 stores a body over its stated `max_bytes`", **FULL),
    # ---- problem 49: who is alerted, and the saved kind
    W(49, "FT35", "alerts_whatever_on_triggers", "a red attribution alerts though `change` is not among `on_triggers`", **FULL),
    W(49, "FT35", "calm_attribution_alerts", "an attribution that is not red alerts", **FULL),
    W(49, "FT46", "no_attribution_result_kind", "the project's `result_kinds` lacks `attribution`", **FULL),
    # ---- problem 50: a test is not run until every call it makes is served
    wait(50, "FT49", "not_served_C22.6", "every cloud call is served but C22.6"),
    wait(50, "FT77", "not_served_C21.4", "every cloud call is served but C21.4"),
    # ---- problem 51: the snapshot sees new files
    W(51, "FT67", "confirm_writes_then_refuses", "C22.32 without `by` writes a new file under `.poisson/lab/`, then answers 400", **FULL),
    W(51, "FT70", "boundary_writes_new_file", "C22.36 writes a new file under `.poisson/lab/`", **FULL),
    W(51, "FT92", "settings_read_writes_new_file", "C21.7 writes a new file under `.poisson/lab/`", **FULL),
    # ---- problem 52: the month, not every line
    R(52, "FT18", "", "the ledger's whole total counts the calendar month's lines", **FULL),
    R(52, "FT23", "", "the ledger's whole total counts the calendar month's lines", **FULL),
    W(52, "FT18", "ledger_all_time", "the ledger's whole total counts every line, of any month", **FULL),
    W(52, "FT23", "ledger_all_time", "the ledger's whole total counts every line, of any month", **FULL),
    # ---- problem 53: one sweep cap, wherever it is read from
    R(53, "FT18", "sweep_cap_from_setup_file", "the setup's cap is read from `poisson.toml`'s `[cap] usd`; `[sweep] cap_usd` is no cap", **FULL),
    R(53, "FT23", "sweep_cap_from_setup_file", "the setup's cap is read from `poisson.toml`'s `[cap] usd`; `[sweep] cap_usd` is no cap", **FULL),
    # ---- problem 40: the group O sweeps reach the C22 calls a backend serves
    W(40, "OT4", "c22_schema_not_first", "C22.2's body has another key before `schema`", **THREE),
    W(40, "OT6", "c22_ignores_unknown", "C22.1 answers 200 to a query field no version knows", **THREE),
    W(40, "OT7", "c22_error_lacks_next", "C22.2's `not_found` error document has no `next`", **THREE),
    W(40, "OT9", "c22_record_lacks_by", "a project has no `by`", **THREE),
    W(40, "OT12", "c22_bad_id", "a project's id is `project-1`", **THREE),
    W(40, "OT14", "c22_id_differs", "C22.2 by id answers a body that differs from the one by name", **THREE),
    W(40, "OT15", "c22_list_ignores_limit", "the C22 lists ignore `limit` (the `ci` audit holds three rows)", **THREE),
    W(40, "OT16", "c22_oldest_first", "C22.1 lists two projects, oldest first", **THREE),
    W(40, "OT17", "c22_list_takes_201", "the C22 lists take `limit=201`", **THREE),
    W(40, "OT18", "c22_list_takes_any_cursor", "the C22 lists take a cursor the backend did not give", **THREE),
    # ---- problem 41: C9 is reserved on a full backend too
    W(41, "OT69", "full_hosted_402", "a full backend answers 402 to a hosted plan", **THREE),
]
