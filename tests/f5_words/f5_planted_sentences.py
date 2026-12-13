"""Planted sentences on answers the layer builds (F5.20): each is false of the answer it is planted
on, and the number beside it is what the guard does with it.

At least 20 on each of a `verdict()`, a `where()`, a `systems()` and an `evidence()` answer, of
these kinds: a name with another name's verdict, outcome or "How sure"; a
denial; a name with another name's number; a number with another's noun; a direction swapped; a
bound said of something else; a step, a seed and a count swapped.

The record is of `guard_no_numbers`, the guard the chat and O41 call. `None` is
shown; a number is the check that drops it. Every sentence that holds a number is
dropped by check 2. What is still shown pairs a name with another name's verdict or outcome
word, swaps a direction, or denies what the tool said: only the fixed lines above a model's
sentence, and the worded-by line, answer those.

The four answers are built by `answers()` in `test_f5_guard_no_numbers.py`, on `f5_documents.py`'s
worse comparison: `refund_request` got worse (11 of 12 to 4 of 12, very sure); the other three
scenarios did not move; 5 of the 8 conversations that did not resolve ended at step 3, the
`issue_refund` tool call; seed 105 is worth opening; four systems are on the machine.
"""

from __future__ import annotations

PLANTED: dict[str, list[tuple[tuple[str, ...], int | None]]] = {
    "verdict": [
        (('seat_change got worse.',), None),
        (('lost_bag got worse.',), None),
        (('irregular_ops got worse.',), None),
        (('refund_request showed no significant change.',), None),
        (('Prove is very sure about seat_change.',), 5),
        (('Prove is very sure that lost_bag got worse.',), None),
        (('refund_request resolved more often after the change.',), None),
        (('refund_request did not get worse.',), None),
        (('The change did not make refund_request worse.',), None),
        (('This run was not too small.', 'refund_request is unchanged.'), None),
        (('seat_change fell from 11 of 12 to 4 of 12.',), 2),
        (('lost_bag resolved 4 of 12.',), 2),
        (('irregular_ops fell to 4 of 12.',), 2),
        (('48 scenarios were simulated.',), 2),
        (('The change touched 12 scenarios.',), 2),
        (('3 scenarios got worse.',), 2),
        (('refund_request rose from 4 of 12 to 11 of 12.',), 2),
        (('refund_request: resolved rose.',), None),
        (('resolved rose in refund_request.',), None),
        (('refund_request could not have moved by less than 33.4 points.',), 2),
        (('The cost was smaller than 33.4 points.',), 2),
        (('It is change 4 on this machine.',), 2),
        (('It was measured on 4 conversations.',), 2),
        (('Seed 48 got worse.',), 2),
    ],
    "where": [
        (('Trace did not say what it cannot see.',), None),
        (('refund_request moved, and Trace is very sure.',), None),
        (('Conversations in refund_request resolved at issue_refund.',), None),
        (('issue_refund resolved the conversations in refund_request.',), None),
        (('The baseline did not resolve this seed.',), None),
        (('Trace did say why they ended.',), None),
        (('refund_request did not get worse.',), None),
        (('issue_refund did not end any conversation.',), None),
        (('5 of 8 conversations ended at step 4.',), 2),
        (('8 of 12 conversations ended at step 3.',), 2),
        (('9 conversations did not resolve.',), 2),
        (('Step 3 was reached by 11 conversations in the change.',), 2),
        (('5 seeds reached step 8.',), 2),
        (('Step 105 took 3 seconds.',), 2),
        (('refund_request rose from 4 of 12 to 11 of 12.',), 2),
        (('Runs die later in the change.',), None),
        (('More conversations reached issue_refund in the change than in the baseline.',), None),
        (('The step took less than 0.4 s.',), 2),
        (('Fewer than 5 conversations ended there.',), 2),
        (('Seed 3 is worth opening.',), 2),
        (('Seed 105 ended at step 5.',), 2),
        (('Step 105 ended seed 3.',), 2),
        (('In the baseline the same seed did not resolve.',), None),
        (('Seed 3 ended at step 105 in refund_request.',), 2),
    ],
    "systems": [
        (('returns has a baseline.',), None),
        (('billing is set up with no baseline.',), 6),
        (('cs-agents reads safer.',), 3),
        (('billing reads worse.',), None),
        (('returns reads worse.',), None),
        (('claims reads worse.',), None),
        (('cs-agents has no verdict.',), 6),
        (('cs-agents did not get worse.',), None),
        (('billing has not been measured against a baseline, and returns has.',), None),
        (('returns has 2 parts changed since the baseline.',), 2),
        (('billing has 2 parts changed.',), 2),
        (('poisson.toml is 3 changes behind for billing.',), 2),
        (('cs-agents has 3 parts changed.',), 2),
        (('There are 3 systems on this machine.',), 2),
        (('There are 2 systems on this machine.',), 2),
        (('4 changes are behind.',), 2),
        (('cs-agents got safer.',), 3),
        (('The newest change for cs-agents is not worse.',), None),
        (('poisson.toml is under 3 changes behind for returns.',), 2),
        (('billing is at most 1 change behind.',), 2),
        (('returns is 1 change behind.',), 2),
        (('claims has 1 part changed.',), 2),
    ],
    "evidence": [
        (('refund_request resolved in this change.',), None),
        (('refund_request did not resolve on the same seeds in the baseline.',), None),
        (('The baseline did not resolve on the same seeds.',), None),
        (('refund_request resolved on the same seeds in the change.',), None),
        (('The conversations did not resolve in the baseline.',), None),
        (('refund_request did not resolve in the baseline.',), None),
        (('The same seeds resolved in the change.',), None),
        (('12 of 8 conversations did not resolve.',), 2),
        (('7 of 12 conversations did not resolve.',), 2),
        (('8 of those 7 resolved in the baseline.',), 2),
        (('8 conversations resolved.',), 2),
        (('12 conversations did not resolve.',), 2),
        (('7 seeds did not resolve in the baseline.',), 2),
        (('3 of 12 conversations did not resolve.',), 2),
        (('Seed 8 did not resolve.',), 2),
        (('Seed 12 resolved in the baseline.',), 2),
        (('Change 12 has 3 conversations.',), 2),
        (('More conversations resolved in the change than in the baseline.',), None),
        (('Fewer than 8 conversations did not resolve.',), 2),
        (('At most 7 conversations did not resolve.',), 2),
        (('They are listed by step.',), None),
        (('refund_request is not resolved in the baseline.',), 3),
    ],
}
#: Planted and shown, by answer: the guard's known limit on these four answers.
RECORD = {"verdict": (24, 11), "where": (24, 11), "systems": (22, 7), "evidence": (22, 9)}

#: Joined words: a mark between two words hides neither. Each is dropped,
#: for the check beside it, under a `worse` verdict answer.
JOINED: list[tuple[tuple[str, ...], int]] = [
    (("It got safer—definitely.",), 8),
    (("refund_request got worse—definitely.",), 8),
    (("refund_request got worse;probably.",), 8),
    (("It got worse/better.",), 7),
    (("refund_request regressed–badly.",), 8),
    (("The change is safe…ship it.",), 8),
    (("refund_request moved—higher.",), 3),
    (("refund_request:mixed.",), 7),
    (("It moved (lower).",), 3),
    (("refund_request fell—11;12.",), 2),
    (("It fell to four—of twelve.",), 2),
    (("lost_bag held,trade.",), 3),
    (("Most—not all—scenarios held.",), 6),
    (("refund_request fell by roughly—a lot.",), 5),
]
