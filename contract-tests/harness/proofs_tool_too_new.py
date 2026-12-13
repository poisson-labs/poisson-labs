"""The planted checks of 1.2.9 and 1.2.12, against `proof_backend:local`. See `proofs.py` for what a row
states. The old side is the package at 1.2.8 for the rows of 1.2.9, and at 1.2.11 for those of 1.2.12.

  OT37   a Prove `diff` document of the family the backend reads, at a higher major, is not read for
         `tool_too_new`; an id of no family it reads (the `schema_other` scene) for `schema`
  OT109  O41's `lines` is `null` for the comparison not read, for either reason, and O33 names the reason
  KT9    a client prints the pin-back sentence for `tool_too_new`, and that the result needs a newer version
         for `schema`; the throwaway client (`proof_client`) does one or the other wrong

1.2.12: `not_read` carries the backend's sentence with `tool_too_new`, and a client prints it as given.

  OT37   the backend carries no `sentence`, or one that names no pin
  KT9    the client builds a sentence of its own in place of the backend's
"""

from __future__ import annotations

from proofs import Proof, W

F = "1.2.9"
G = "1.2.12"
CLI = {"client": "proof_client:cli"}

PROOFS: list[Proof] = [
    W(F, "OT37", "newer_read_as_schema", "Prove's `diff/2` is not read for `schema`, as an id of no family"),
    Proof(F, "OT37", "other_read_as_too_new", "`acme.diff/2`, an id of no family the backend reads, is not read for `tool_too_new`",
          "check"),
    W(F, "OT109", "newer_read_as_schema", "Prove's `diff/2` is not read for `schema`, as an id of no family"),
    Proof(F, "OT109", "other_read_as_too_new", "`acme.diff/2`, an id of no family the backend reads, is not read for `tool_too_new`",
          "check"),
    W(F, "KT9", "too_new_said_as_newer_version", "the client says a newer Prove document needs a newer version of itself, with no pin",
      **CLI),
    Proof(F, "KT9", "no_family_said_as_too_new", "the client prints the pin-back sentence for an id of no family it reads", "check",
          client="proof_client:cli"),
    W(G, "OT37", "too_new_without_sentence", "a `tool_too_new` comparison's `not_read` holds no `sentence`"),
    Proof(G, "OT37", "too_new_sentence_names_no_pin", "the `sentence` is the newer-version line: no id, no pin", "check"),
    W(G, "KT9", "too_new_sentence_rebuilt", "the client prints a pin-back sentence it built, with its own versions, not the backend's",
      **CLI),
]
