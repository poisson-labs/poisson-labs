"""The planted checks of 1.1.4: the fixture's map, `declared` and downstream envelopes are
the change library's own documents, as poisson-graph 0.1.0 printed them, in place of a made-up shape.

  U1  O18's per-node objects are one for every node of the library's map, by the node's id; a part's
      files are its node's `paths`, and a node of no repo declares none (OT83)
  U2  the library prints the time it was given inside `asked` (OT61)
  U3  the envelope cites a part as `repo:path:line`; no citation leaves (KT6)

Every row is `check`: the test as it stood is not judged, since it read keys the library does not print
(`declared.parts`, a top-level `as_of`, `walk.citations`) and cannot run on the real documents at all.
"""

from __future__ import annotations

from proofs import Proof

CLI = {"client": "proof_client:cli"}


def check(finding, test, plant, what, **kw) -> Proof:
    return Proof(str(finding), test, plant, what, "check", **kw)


PROOFS = [
    check("U1", "OT83", "map_declared_parts_only", "O18 has an entry for each part the setup declares, by its name, and none for any other node"),
    check("U1", "OT83", "map_no_repo_counted", "a node of no repo (a tool, a scenario) has a count of 0, not `null`"),
    check("U2", "OT61", "downstream_as_of_now", "the envelope's `asked.as_of` is the clock's time, not the accept time"),
    check("U3", "KT6", "sends_a_citation", "the client sends the cloud a citation of the envelope's `declared`", **CLI),
]
