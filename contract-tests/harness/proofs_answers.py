"""The planted checks of three things the tests take from any backend: a replay's status, the first answer's or 200;
an answer sent before the body is read; and a sweep whose floor is what the backend serves. See `proofs.py` for what a
row states. The older side is the package as it stood before the three; for the rows labelled `asked`, as it stood
after them, when OT8 still counted a served call that its sweep had not asked.
"""

from __future__ import annotations

from proofs import Proof

LOCAL, RECORDS, TOKENS = "proof_backend:local", "proof_cloud:records", "proof_cloud:tokens"
#: Each test that sends a creating call's key twice, and a backend that serves the call: O20, O24, C22.3 and C33.
REPLAYS = (("OT74", LOCAL), ("OT94", LOCAL), ("OT74", RECORDS), ("FT103a", RECORDS), ("FT130", TOKENS))


def _replays() -> list[Proof]:
    out = []
    for test, loader in REPLAYS:
        second = ("replay_answers_a_second", "a replay answers a second record") if test == "FT130" else \
            ("replay_makes_a_second", "a replay answers the first record and makes a second")
        out += [
            Proof("replay", test, "replay_answers_200", "a replay answers 200, its first call 201 or 202", "right", loader),
            Proof("replay", test, "replay_answers_another_status", "a replay answers 203, neither its first call's status nor 200", "check", loader),
            Proof("replay", test, "replay_answers_409", "a replay is refused, 409, and marked as a replay", "check", loader),
            Proof("replay", test, "replay_unmarked", "a replay carries no `Idempotent-Replayed`", "check", loader),
            Proof("replay", test, *second, "check", loader),
        ]
    return out


PROOFS: list[Proof] = _replays() + [
    Proof("replay", "FT130", "replay_shows_the_token", "a replay shows the token again", "check", TOKENS),
    # ---- an answer sent before the body is read
    Proof("early", "FT4", "oversize_body_answered_unread", "C1 answers 413 to a body over its limit and closes with it unread", "right", RECORDS),
    Proof("early", "FT4", "oversize_body_unanswered", "C1 closes on a body over its limit and answers nothing", "check", RECORDS),
    # ---- the sweep's floor
    Proof("floor", "OT8", "serves_results_alone", "the backend serves O1, O2, O3, O46, C1 and C2 and no other call", "right", RECORDS),
    Proof("asked", "OT8", "signs_out_and_not_in", "the backend serves C27, and neither C25 nor C26", "right", RECORDS),
    Proof("asked", "OT8", "serves_c2_and_not_c1", "the backend serves C2 and not C1", "right", RECORDS),
    Proof("floor", "OT8", "no_contract_header_on_the_format", "O46 carries no `X-Poisson-Contract`", "wrong", RECORDS),
    Proof("floor", "OT8", "no_contract_header_on_a_refusal", "an error carries no `X-Poisson-Contract`", "check", RECORDS),
]
