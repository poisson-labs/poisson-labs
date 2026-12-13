"""The planted checks of group K: a throwaway client (`proof_client`) that does one thing wrong."""

from __future__ import annotations

from proofs import R, W

CLI = {"client": "proof_client:cli"}
MCP = {"client": "proof_client:mcp"}

PROOFS = [
    R("N1", "KT6", "", "a client that sends the receipt alone: the receipt's own `walk` key is no part of the envelope's walk", **CLI),
    W(35, "KT14", "baseline_scenario_rates", "with a baseline alone, the client shows each scenario's rate, worded its own way", **CLI),
    W(36, "KT15", "mcp_always_brief", "the MCP server always asks O19 for the brief form, and never cuts the middle form", **MCP),
    W(37, "KT2", "signed_out_drops_cloud_calls", "signed out, the client sends its cloud call nowhere", **CLI),
    W(38, "KT11", "older_not_said", "the client names the version it needs and does not say the backend is older", **CLI),
    *[W(55, f"KT{n}", "no_script_runs", "the driver states every script and raises NotImplementedError for each", **CLI)
      for n in range(3, 15)],
]
