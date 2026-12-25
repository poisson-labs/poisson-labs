"""The planted checks of group K: a throwaway client (`proof_client`) that does one thing wrong."""

from __future__ import annotations

from proofs import Proof, W

CLI = {"client": "proof_client:cli"}
MCP = {"client": "proof_client:mcp"}

PROOFS = [
    W("1.3", "KT6", "sends_the_receipt", "a client that sends the receipt alone, as every client did before contract 1.3 was restated", **CLI),
    W(35, "KT14", "baseline_scenario_rates", "with a baseline alone, the client shows each scenario's rate, worded its own way", **CLI),
    W(36, "KT15", "mcp_always_brief", "the MCP server always asks O19 for the brief form, and never cuts the middle form", **MCP),
    W(37, "KT2", "signed_out_drops_cloud_calls", "signed out, the client sends its cloud call nowhere", **CLI),
    Proof("1.3", "KT2", "signed_out_asks_home_what_it_holds", "signed out, the client asks its own local server which results a cloud holds", "check", **CLI),
    Proof("1.3", "KT4", "sends_with_no_token", "the client sends a result to a cloud address it holds no token for", "check", **CLI),
    W(38, "KT11", "older_not_said", "the client names the version it needs and does not say the backend is older", **CLI),
    *[W(55, f"KT{n}", "no_script_runs", "the driver states every script and raises NotImplementedError for each", **CLI)
      for n in range(3, 15)],
]
