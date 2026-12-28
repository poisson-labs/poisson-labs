"""The lab's downstream layer: what a change to an agent can reach, asked and worded.

It sits between the MCP server and poisson-graph's downstream function. `answer` takes one
question and the developer's project folder and returns one of two things: an `Answered`
(poisson-graph's document, the lab's sentences, the lab's lists of names, the command that was
run) or a `Refused` (a fixed sentence and the next step).

- The lab adds no rule about reach and computes no count. Every count is poisson-graph's.
- Every word a person reads is the lab's, and each is a fixed sentence. A sentence never holds
  a name read from a file: names, paths and citations travel as data.
- "Not known" is never worded as "nothing".
- A question writes nothing, starts no program of the lab's own and opens no connection.

`write_registration` keeps the lab's record of a checkout in `.poisson/lab/` beside the setup
file, and `write_runs` writes the file of recorded runs through poisson-graph's own writer.
Nothing here ever writes `poisson.toml`.

The local server asks poisson-graph the same questions for its own calls. Four things it needs
to say them the same way are exported for it: `sentences` (the fixed sentences, refusals among
them), `core_change_cannot_be_ruled_out` (the one check that recorded runs are not too old),
`ran_line` (poisson-graph's own command for a question) and `checkout_top` (where the checkout
that holds a setup file begins). `not_seen_of` reads from a document the
scenarios recorded runs did not show reaching the change, with how many conversations and when.

It depends on poisson-graph and the standard library, and on nothing else.
"""

from __future__ import annotations

from . import _sentences as sentences
from ._answer import (
    answer,
    core_change_cannot_be_ruled_out,
    find_setup,
    ran_line,
    send_record,
)
from ._objects import (
    ASKS,
    BAD_REQUEST_REASONS,
    ENVIRONMENT,
    ITEM_STRING_CAP,
    LAB_REASONS,
    LIST_CAP,
    MIN_RUNS,
    RECORD_REASONS,
    REGISTRATION_FORMAT,
    Answered,
    Line,
    Lists,
    NameList,
    Question,
    Refused,
    Registration,
    RunFact,
    Words,
)
from ._record import checkout_top, read_registration, write_registration
from ._runs import write_runs
from ._words import not_seen_of

__all__ = [
    "ASKS",
    "BAD_REQUEST_REASONS",
    "ENVIRONMENT",
    "ITEM_STRING_CAP",
    "LAB_REASONS",
    "LIST_CAP",
    "MIN_RUNS",
    "RECORD_REASONS",
    "REGISTRATION_FORMAT",
    "Answered",
    "Line",
    "Lists",
    "NameList",
    "Question",
    "Refused",
    "Registration",
    "RunFact",
    "Words",
    "answer",
    "checkout_top",
    "core_change_cannot_be_ruled_out",
    "find_setup",
    "not_seen_of",
    "ran_line",
    "read_registration",
    "send_record",
    "sentences",
    "write_registration",
    "write_runs",
]
