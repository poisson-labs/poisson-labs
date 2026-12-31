# tests/money_paths

Tests of the lab's money paths: what a run may spend, what it is told it spent, and where a key
may go. Each test holds one rule. Everything runs on this machine against loopback stand-ins: no
test calls a model, reads a real key or spends.

Run them from the repo's top:

    python -m pytest -p no:cacheprovider tests/money_paths -q

The dashboard files drive real browsers through Playwright and skip when it is not installed.
Keep the demo, `poisson-labs-demo`, installed for this folder.

| file | ids | what it holds |
|---|---|---|
| `test_mp_gateway.py` | MPT.1 to MPT.9 | the gateway: the cap's value, each call reserved at its worst case, the cap stop, usage on every streamed call, the conversation that crosses the cap kept, each provider's own cache-read, cache-write and long-prompt rates, the price row a recording names, OpenAI's cache writes |
| `test_mp_hold.py` | | the hold of a call that names no output limit (the model's maximum output, from its price row), calls sent at once, a call that waits for the calls in flight and its bound, the call refused before it is sent, a request the host refuses |
| `test_mp_hold_request.py` | | what is held, read from the request as its endpoint reads it: each endpoint's own limit fields, every answer asked for (`n`), a prediction, and an image, file or document at the most it can be billed; the price table's context window and image figure per model |
| `test_mp_billed_above_hold.py` | | a call billed above what is held for it: a 12-hour cache write asked at a content part's breakpoint held and tallied at the 12-hour rate; a `service_tier`, `speed` or `inference_geo` billed above the standard rates refused before it is sent; `fallbacks`, `thread`, `compaction` and a `context_management` edit that compacts refused the same way, and one that only clears sent |
| `test_mp_tool_tokens.py` | | a messages call with tools held at the input tokens its provider adds for them (the tool-use system prompt, each Anthropic-defined client tool's own); a body that names one field twice refused before it is sent |
| `test_mp_tools_in_messages.py` | | tools a messages call defines inside its messages (`tool_addition`): a server tool, or one the gateway cannot read, refused before it is sent; a client tool held at its tokens; a call's `input_held` with its tools' tokens |
| `test_mp_stop_lines.py` | | a job's last line when a call was refused before it was sent, and when every conversation errored |
| `test_mp_plans.py` | MPT.20 to MPT.36 | plans and jobs end to end: a revise takes the lowered cap, a `"0"` cap is the cap stop, the hosts a plan lists, plain http refused, the cap line, a measured model with no price, the setup file checked at the start, keys kept from Prove, the tally after a crash, a run's cost, a plan made while a job runs, Prove's SIGINT, the customer's retries, the tests' own children, a model arm's key, a provider's key named only on that provider's own host row |
| `test_mp_keys.py` | MPT.37 | the gateway itself sends a provider's key to that provider's host and no other |
| `test_mp_wording.py` | MPT.40 to MPT.52 | O41: an offer before any call, one call on `ask`, the sentence kept, the mcp client and the demo never calling, a failure logged; the chat's cost line for a URL provider and for cached tokens |
| `test_mp_demo_local_wording.py` | | on the demo's system, the model on this machine may word; no API model is called |
| `test_mp_github.py` | MPT.60 to MPT.72 | `poisson github run` and O24 from `action`: the month cap held by the server, nothing left starts nothing, a second sweep refused, every exit stops the job, the status line with no figures |
| `test_mp_jobs.py` | MPT.80 to MPT.89 | a job's last line with every key removed before the cut; a fix job's target checked before any spend |
| `test_mp_fix_target.py` | | whether a fix check's old side runs the old commit's code, read from the setup's entry point |
| `test_mp_dashboard.py` | MPT.90 to MPT.99 | the plan page's lead and the runs list's cost |
| `test_mp_dashboard_sources.py` | | the plan page lists each side's price basis, and says when a coding agent's cap was brought down to the file's |
| `test_mp_dashboard_wording.py` | | the change page asks a paid model only when its button is pressed, once |
| `test_mp_agent_env.py` | | `[agent] env`: the key-shaped variables an agent needs, and only those, reach it |
| `test_mp_env_file_load.py` | | an agent that loads a `.env` file of its own, however it imports the loader, at import or in every conversation: the run's own settings stay as the run set them, and the rest of the file is loaded |
| `test_mp_agents_cap.py` | | a coding agent's cap above the one in poisson.toml is brought down to it, and the plan says so; a person's is taken as typed |
| `test_mp_model_prices.py` | | the rows of claude-haiku-4-5, claude-opus-4-5 and claude-sonnet-5, as the provider's pages give them; a plan on a model with no price says to name another or to give its price in the setup file |
| `test_mp_file_price.py` | | the price a setup file gives for a model the table does not have: what the gateway counts, where the cap stops a run, and what a plan says |
| `test_mp_cut_off.py` | | a conversation the gateway cut off, at the limit on model calls, at the cap or at a stop, says so in its line and prices no plan |
| `test_mp_harness_limits.py` | | the simulated customer and a judge name an output limit on both routes; a recording made before replays |
| `test_mp_plan_holds.py` | | a plan looks at one call to every model its run is known to call, and names the one held at the most that does not fit |
| `test_mp_keychain.py` | | a plan and its job find a key in the macOS keychain alike |
| `test_mp_cost_line.py` | | the chat's cost line prices each kind of cache token at its own rate |
| `test_mp_measured_row.py` | | the `measured` row's price date covers all three models of the costliest conversation |
| `test_mp_sources.py` | | `estimate_source` and `estimate_sources` on a plan of two sides |

`conftest.py` puts the sibling folders' helpers on the path (`tests/contract`, `tests/f0_server`,
`tests/f11_runs`, `tests/priced_plans`), drops every provider key variable and gives each test
its own `XDG_STATE_HOME`.
