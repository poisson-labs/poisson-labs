"""The planted checks of 1.2.11, against `proof_backend:local`. See `proofs.py` for what a row states. The
old side is the package at 1.2.10.

  LT10   the dashboard carries the one followed link, the Poisson Cloud page, by its exact address
         `https://poissonlabs.ai/platform/`, in a script as a plain string, and requests nothing from another
         origin. Until 1.2.11 any absolute address on another origin outside an `<a href>` failed the test,
         that link included. Another path or scheme on that origin, and a font host, are still caught
  OT67   where a result record says why a run's `where` is null, the reason is one of the contract's, and
         the fixture's run with failures and no captured steps says `not_captured`. Until 1.2.11 the test
         held the field's name and not its value
"""

from __future__ import annotations

from proofs import Proof, R, W

F = "1.2.11"

PROOFS: list[Proof] = [
    R(F, "LT10", "dash_script_cloud_page", "a dashboard script carries `https://poissonlabs.ai/platform/`, the followed link, as a string"),
    Proof(F, "LT10", "dash_script_cloud_other_path", "a dashboard script carries `https://poissonlabs.ai/platform/login`, another address on that origin",
          "check"),
    Proof(F, "LT10", "dash_script_cloud_http", "a dashboard script carries `http://poissonlabs.ai/platform/`, the link's path on another scheme",
          "check"),
    Proof(F, "LT10", "dash_font_host", "the dashboard's stylesheet imports a font from a font host", "check"),
    Proof(F, "OT67", "where_not_read_said", "every run whose `where` is null says why, the run with no captured steps `not_captured`",
          "kept"),
    W(F, "OT67", "where_not_read_no_failures", "the run with failures and no captured steps says `no_failures`"),
    W(F, "OT67", "where_not_read_other_word", "a run whose `where` is null says `no_steps`, a reason the contract does not list"),
    W(F, "OT67", "where_not_read_beside_where", "a run whose `where` holds Trace's document says a reason beside it"),
]
