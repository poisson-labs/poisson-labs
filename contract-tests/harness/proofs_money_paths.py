"""The planted checks of 1.2.13, against `proof_backend:local`. See `proofs.py` for what a row states. The
tests are new, so the old side (the package at 1.2.12) has none of them: each row is `added`.

  OT125  O41 with an API wording model words only when asked, keeps the answer, and gives `mcp` the lines alone
  OT126  a plan's `hosts`, the cap line of a plan with a tool host, and a plain-http host refused
  OT127  O24 from `action` holds the month's cap and starts no second sweep of the same system and commit
  OT128  O24 refuses a plan whose setup file changed after it was made
"""

from __future__ import annotations

from proofs import Proof

F = "1.2.13"


def A(test: str, plant: str, what: str) -> Proof:
    return Proof(F, test, plant, what, "added")


PROOFS: list[Proof] = [
    A("OT125", "o41_words_unasked", "O41 with an API wording model calls it without `ask`, and answers its sentence with no `offer`"),
    A("OT125", "o41_mcp_words", "O41 from `mcp` words with the API model as any client does"),
    A("OT126", "hosts_url_as_written", "a plan's `hosts` gives each row's address as written, its credential and query kept"),
    A("OT126", "plain_http_taken", "a `[[hosts]]` row over plain http to a host that is not this machine is no problem"),
    A("OT127", "month_cap_unheld", "O24 from `action` starts a plan whose cap is over what is left of `month_cap_usd`"),
    A("OT127", "second_sweep_starts", "O24 from `action` starts a second sweep of the same system and commit while one runs"),
    A("OT128", "setup_change_unchecked", "O24 starts a plan whose setup file changed after the plan was made"),
]
