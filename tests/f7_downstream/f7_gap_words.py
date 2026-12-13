"""The fixed sentences for three gaps in the frozen tests, held word for word.

A fixture beside the frozen `f7_words.py`, sharing no code with the lab.
The two reason words here are the lab's own. They are not in `LAB_REASONS`, which the frozen
tests hold at four words, as the three `bad_request` words are not.

Nothing here imports `poisson_labs`.
"""

from __future__ import annotations

import f7_words as words

#: Gap 1. A record DWN1 would refuse as a wrong argument: two names for one folder, one name for
#: two folders, or one folder inside another.
OVERLAP_REASON = "folders_overlap"
OVERLAP_SENTENCE = (
    "Each repo needs a folder of its own on this machine: two names were given one folder, one "
    "name was given two, or one folder is inside another."
)
#: `write_registration` refuses what it was asked to write: the request is wrong, and there is
#: no next step but to give other folders.
OVERLAP_WRITING = ("bad_request", OVERLAP_REASON, OVERLAP_SENTENCE, None)
#: A question refuses a record that already holds such folders (a folder replaced by a link
#: since it was written), with the command that names a repo's folder again.
OVERLAP_ANSWERING = ("refused", OVERLAP_REASON, OVERLAP_SENTENCE, words.REPO_COMMAND)

#: Gap 2. A `registration.json` that cannot be read as a record is never rewritten unasked.
DAMAGED_REASON = "record_damaged"
DAMAGED_SENTENCE = (
    "The record of this checkout in .poisson/lab/ could not be read, so it was not used and was "
    "left as it is."
)
DAMAGED = ("refused", DAMAGED_REASON, DAMAGED_SENTENCE, words.ACCEPT_COMMAND)

#: A record of a newer schema is the lab's own `newer_format`, with the frozen sentence. Its
#: next step, upgrading poisson-labs, is in the sentence: no one command upgrades every install.
NEWER = ("refused", "newer_format", *words.REFUSALS[("lab", "newer_format")])

RECORD_REASONS = (OVERLAP_REASON, DAMAGED_REASON)
SENTENCES = (OVERLAP_SENTENCE, DAMAGED_SENTENCE)
