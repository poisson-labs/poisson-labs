"""The planted checks of the sync with contract 1.1 final: the tests its changelog adds and amends.
Against `proof_full:full`, but the local server's rows, which are against `proof_backend:local`.

A row's label names the change it proves:

  Z1  FT97 to FT100 as the contract names them. The checks the additions put inside FT94 and
      FT74 are FT98's and FT99's, the reason is `invalid_<field>`, and FT94's whole-second refusal
      carries it. C22.3 refuses a name that is not a slug, `invalid_name` (FT100)
  Z2  an unlisted key of C21.5's `outcome` answers 400 `unknown_field`, the error word (FT38, FT86)
  Z3  C21.4 checks its body before its lease: a bad `ended` word with an unknown lease is 400 (FT80)
  Z4  a system's `project` is `{id, name}` of a listed project, its `prj_` id never the system's
      (FT47); on the local server it is `null` (LT15)
  Z5  a missing `X-Poisson-Client` or `X-Poisson-Contract` answers 400, `GET /health` included (OT7); a
      creating `POST` without `Idempotency-Key` answers 400 (OT74)

The old side is the package at `main` before this change (`e7d46f4`, 1.1.2). The rows of the additions
that proved FT94, FT74 and FT47 are here, against the tests that now hold them: FT98, FT99,
FT100 and FT47. See `proofs.py` for what a row states.
"""

from __future__ import annotations

from proofs import Proof, R, W

FULL = {"loader": "proof_full:full"}


def added(finding, test, plant, what) -> Proof:
    return Proof(str(finding), test, plant, what, "added", **FULL)


def check(finding, test, plant, what) -> Proof:
    return Proof(str(finding), test, plant, what, "check", **FULL)


def kept(finding, test, plant, what) -> Proof:
    return Proof(str(finding), test, plant, what, "kept", **FULL)


PROOFS = [
    # ---- Z1, FT98: what the orchestrator's `Settings` would refuse, moved from FT94 (old: no such test)
    added("Z1", "FT98", "settings_zero_duration", "C22.7 takes a duration of zero, and of less"),
    added("Z1", "FT98", "settings_fraction_taken", "C22.7 takes a duration of 1.5 seconds, as 1"),
    added("Z1", "FT98", "settings_wait_shorter_than_quiet", "C22.7 takes a `longest_wait_s` shorter than `quiet_s`"),
    added("Z1", "FT98", "settings_wait_judged_in_one_put", "C22.7 refuses the shorter wait only when one `PUT` carries both fields"),
    added("Z1", "FT98", "settings_pairs_zero", "C22.7 takes `pairs` of 0"),
    added("Z1", "FT98", "settings_min_runs_negative", "C22.7 takes `min_runs` of -1"),
    added("Z1", "FT98", "settings_lease_hours_zero", "C22.7 takes `lease_hours` of 0"),
    added("Z1", "FT98", "settings_any_event_kind", "C22.7 takes an event whose kind is neither `failure` nor `success`"),
    added("Z1", "FT98", "settings_any_decimal_text", "C22.7 takes a `q` with a sign or an exponent"),
    added("Z1", "FT98", "settings_refused_but_written", "C22.7 writes the fields, then answers 400"),
    added("Z1", "FT98", "settings_duration_one_refused", "C22.7 refuses a duration of one second: the `PUT` with every value good is not taken"),
    # the reason word: `invalid_<field>`, and a sentence that names the field
    added("Z1", "FT98", "settings_refusal_unnamed", "C22.7 refuses each with no reason, and a sentence that names no field"),
    added("Z1", "FT98", "settings_reason_is_the_field", "the reason is the field's bare name (`pairs`), not `invalid_pairs`"),
    added("Z1", "FT98", "settings_sentence_unnamed", "the reason is `invalid_<field>` and the sentence does not name the field"),
    added("Z1", "FT98", "settings_wait_names_the_field_sent", "`quiet_s` moved past the wait that stands is refused as `invalid_quiet_s`"),
    added("Z1", "FT98", "settings_fraction_unreasoned", "a duration of 1.5 is refused with no reason, as before 1.1 final"),
    # ---- Z1, FT94: its whole-second refusal carries `invalid_<field>`; what moved out no longer fails it
    W("Z1", "FT94", "settings_fraction_unreasoned", "a duration of 1.5 is refused with no reason, as before 1.1 final", **FULL),
    check("Z1", "FT94", "settings_fraction_taken", "C22.7 takes a duration of 1.5 seconds, as 1"),
    # ---- Z1, FT99: a `PUT` needs `by`, moved from FT74 (old: no such test)
    added("Z1", "FT99", "settings_by_optional", "C22.7 takes a `PUT` with no `by`"),
    added("Z1", "FT99", "settings_by_refused_after_write", "C22.7 writes the fields of a `PUT` with no `by`, then answers 400"),
    kept("Z1", "FT74", "", "the settings round trip, and `approve`, with `by` on every `PUT`"),
    # ---- Z1, FT100: a project's name is its slug (old: no such test)
    added("Z1", "FT100", "typed_name_kept", "C22.3 takes `cs-Returns` and answers the name as given"),
    added("Z1", "FT100", "typed_name_slugged", "C22.3 takes a name that is not a slug and registers the project under a slug it makes"),
    added("Z1", "FT100", "name_pattern_loose", "C22.3 takes an underscore, two dashes together and a dash at either end"),
    added("Z1", "FT100", "invalid_name_unreasoned", "C22.3 refuses the name as 400 `bad_request` with no reason"),
    added("Z1", "FT100", "invalid_name_as_unknown_field", "C22.3 refuses the name as 400 `unknown_field`"),
    added("Z1", "FT100", "invalid_name_registered", "C22.3 answers `invalid_name` and registers the folder all the same"),
    added("Z1", "FT100", "every_name_refused", "C22.3 answers `invalid_name` for a slug too"),
    added("Z1", "FT100", "project_titled_by_id", "C22.2 asked by id answers the name in another text (`Cs-Agents`)"),
    added("Z1", "FT100", "settings_project_titled", "C22.7's `project` is not the slug"),
    added("Z1", "FT100", "settings_read_project_titled", "C21.7's `project.name` is not the slug"),
    # ---- Z2: `unknown_field` is the error word
    R("Z2", "FT38", "", "an outcome's unlisted key answers 400 `unknown_field`, the error word", **FULL),
    R("Z2", "FT86", "", "an outcome's nineteenth key answers 400 `unknown_field`, the error word", **FULL),
    W("Z2", "FT38", "outcome_unknown_key_is_a_reason", "it answers 400 `bad_request` with the reason `unknown_field`, as 1.0 and 1.1 said", **FULL),
    W("Z2", "FT86", "outcome_unknown_key_is_a_reason", "it answers 400 `bad_request` with the reason `unknown_field`, as 1.0 and 1.1 said", **FULL),
    # ---- Z3: the body before the lease
    W("Z3", "FT80", "end_lease_before_body", "C21.4 looks the lease up first: a bad `ended` word with an unknown lease answers 404", **FULL),
    # ---- Z4, FT47: `{id, name}` of a listed project
    kept("Z4", "FT47", "", "each system's `project` is `{id, name}` of a listed project, a `prj_` id beside the system's `sys_` id"),
    W("Z4", "FT47", "system_project_as_id", "the system names its project by the project's id alone, not `{id, name}`", **FULL),
    W("Z4", "FT47", "system_project_as_name", "the system names its project by the project's name alone, not `{id, name}`", **FULL),
    W("Z4", "FT47", "o7_lacks_project", "O6 lists each system's `project` and O7 answers the system without it", **FULL),
    check("Z4", "FT47", "system_project_named_otherwise", "`project` holds a listed project's id and a name C22.1 does not list it under"),
    check("Z4", "FT47", "system_project_is_null", "`project` is `null`, as on the local server"),
    check("Z4", "FT47", "system_names_no_project", "a system has no `project`"),
    check("Z4", "FT47", "system_names_another_project", "a system names a project C22.1 does not list"),
    check("Z4", "FT47", "project_shares_system_id", "a project and its system share one id"),
    # ---- Z4, LT15: on the local server `project` is `null`
    W("Z4", "LT15", "local_system_names_project", "the local server's systems name a project, `{id, name}`"),
    W("Z4", "LT15", "local_system_lacks_project", "the local server's systems have no `project` key"),
    W("Z4", "LT15", "o7_lacks_project", "O6 lists `project: null` and O7 answers the system without the key"),
    # ---- Z5: the headers every call carries
    W("Z5", "OT7", "health_headers_optional", "`GET /health`, `GET /contract` and `GET /results/format` answer a call with neither header"),
    W("Z5", "OT74", "key_needed_by_o20_alone", "only O20 refuses a creating `POST` with no Idempotency-Key"),
]
