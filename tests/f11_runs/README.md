# F11's tests: local runs

These tests hold the lab's local runs: `poisson_labs.runs`, `poisson_labs.tape` (the gateway and
the tape) and `poisson_labs.harness` (the open harness). The test ids are F11.1 to F11.71.

**A disagreement between a test and the published behaviour is a defect to raise. Never bend a
test to fit.**

No test calls a model, spends, reads a key file or reaches beyond this machine. Prove is a
stand-in that follows its published documents (`standins/prove_cli.py`, on the rules of
`tests/f0_server/prove_as_it_is.py`); the providers and the tool host are stand-ins on loopback
(`f11_hosts.py`).

## Run them

From the repo's top, one Python at a time, 3.11 to 3.13, this folder by its path:

```
PYTHONPATH="$PWD/src" python -m pytest tests/f11_runs
```

Lanes are markers: `-m unit`, `-m server`, `-m git`, `-m recorder`, `-m prove`.

| needs | tested with |
|---|---|
| `pytest` | 9.2.0 |
| `poisson-contract-tests` | 1.1.5, editable, from this repo |
| `poisson-graph` | 0.1.0 (the real change library: the runs file is read back through it) |
| `mcp`, `jsonschema` | 2.3.0, 4.26.0 |
| `opentelemetry-api`, `opentelemetry-sdk`, `httpx`, `requests`, `openai` | the open harness's own dependencies; the stand-in system uses the OpenAI client |
| `openai-agents`, `openinference-instrumentation-openai-agents` | 0.26.0, 2.5.0 (the versions the airline agent fork pins): the real Agents SDK and its instrumentor, which `test_f11_agents_capture.py`'s last test runs; without them it fails, naming the one that is missing |
| `git` | 2.39 or later |

About five minutes a Python. The server-lane files start the local server on a free port, so
they can run beside each other.
One test reads the machine, not only the build: F11.28 asks that nothing listens on the
gateway's port once its session is closed. With many runs beside each other another process
can take the freed port in that instant (seen once in 114 runs six at a time; never alone).

## When the modules are missing

Every test starts by importing `poisson_labs.runs`, `poisson_labs.tape` and
`poisson_labs.harness` (`conftest.py`). Without them each test fails inside its own call with
`ModuleNotFoundError: No module named 'poisson_labs.runs'`. Nothing errors at collection or in
a fixture: no fixture does anything until the three modules are there.

## What waits, and on what

These are red on a right build until the thing they need is released, and never faked green
here. Each carries `@pytest.mark.waits(...)`.

| test | waits on |
|---|---|
| `test_f11_prove.py::test_f11_9_a_paired_comparison_has_the_baselines_seeds_on_real_prove` | real Prove 0.6.0 or later installed for the interpreter running the tests; it runs in a child with the lab's source alone on its path, never the stand-in, at 171 replicates a side (the fewest Prove 0.6.0 takes for a paired sweep of this spec) |
| `test_f11_prove.py::test_f11_69_the_fixture_system_runs_under_real_prove_and_spends_nothing` | the same |
| `test_f11_record.py::test_f11_48_f15s_three_fp_29_tests_pass_unchanged` | F15's build (`poisson_labs.fix`); it runs F15's three FP.29 tests as they are |

What the stand-in Prove offers that real Prove does not have today: the run's salt in its
manifest read as `Store(root).manifest(run).run_salt` (real Prove has that, but not in
`runs/1`); a `[cost]` table in a spec (0.5.0); nothing else. It prints no document when a sweep
stops, has no scenario filter and holds no cost cap during a run, as real Prove today.

A run on a real agent with a real key spends money, so it is checked by hand and is not here.

## What the tests reach in the build

A test reaches everything else through these.

| what | notes |
|---|---|
| `poisson_labs.harness.build_rollout(setup_path, repo=code_folder)` | the one statement of a job's `spec/rollout.py` |
| `poisson_labs.harness.setup.load_setup(path, repo=)` raising `SetupError` | the loader |
| the harness's modules `lifecycle`, `generic`, `rules`, `simuser`, `frameworks`, `guard`, `redirect`, `keys`, `setup` | read as source by F11.52 |
| `poisson_labs.tape.gateway(*, mode, folder, side, scenarios=None, environ, cap_usd=None, script=None)`: a session with `environ` and `close()` | also takes `model`, `local`, `pinned_date`, `on_cap` and `on_fault`; the session holds `spent_usd` and `pinned_date` |
| `poisson_labs.tape.replay(tape)` and `poisson_labs.tape.seal(folder=, side=, …)` | the one-tape replayer and the entry that seals a side |
| `poisson_labs.server.engines.recorder`: `can_record(folder)`, `record(*, tapes, scenarios, environ, cap_usd=None, script=None)`, `seal(tapes=, rows=, run=, salt=)` | the recorder's seam; `record` is the gateway's record mode, and `close()` returns the played report |
| the wire on `POISSON_LABS_GATEWAY`, mode in `POISSON_LABS_MODE`, the setup's path in `POISSON_LABS_SETUP` | the gateway reads the setup's path from the `environ` the job passes |
| a job's files: `spec/prove.toml`, `spec/rollout.py`, `tapes/new/*.jsonl.gz`, `tapes/new/manifest.json`, `tapes.json`, `ledger.jsonl`, `replay.json`, `played.json`, `ref/` while a `ref` job runs; `job.json`'s `runs[].core_sha256`, `failed`, `comparison.left_out` | `replay.json` is `{schema: "poisson.lab.replay/1", misses, unconsumed, judge_served, unfaithful}`; `failed` is `null` or `{reason, count}`; `left_out` is `[]` when Prove's document has none |
| the plan call's request takes `record` and `recording`; the plan carries `arm.commit` | |
| the reasons `unknown_ref`, `not_a_checkout`, `local_model_missing`, `no_recording`, `cannot_record`, `tape_miss`, `cannot_price`, `setup_invalid`, `metric_adapter_missing`, `schema`, `tool_too_new` | `schema` for a document id of no family the lab reads; `tool_too_new` for a family it reads at a higher major |
| `poisson_labs.model.prices()` | the lab's one price table |

## How they work

- **The bench** (`f11_support.Bench`): one stand-in system on disk in a git checkout
  (`f11_system.py`: a made-up support agent and a full `poisson.setup/2` file), a stand-in
  provider and a stand-in tool host on loopback (`f11_hosts.py`), a job's folder, and Prove's
  store. The gateway is started through the build's own entry; each sweep is the stand-in
  Prove as a child process running the harness's rollout. No server.
- **The world** (`f11_world.World`): the local server through its loader, as F0's tests load
  it, with the stand-in system laid over the contract fixture's repo before the load,
  committed and accepted. The fixture's own runs are taken out of Prove's store, so every run
  a test sees is one a job of its own made.
- **The stand-in Prove** (`standins/prove_cli.py`) really runs the job's spec: it imports the
  spec's target and calls it for every cell and replicate. It keeps what real Prove refuses
  today, as `tests/f0_server/prove_as_it_is.py` does. What it prints and how it ends is
  scripted through `f11.json`; every document it prints is kept as printed.
- **The open formats** (`f11_format.py`) are written out once, from the published rules: the
  request key, the fingerprint, the tape, the manifest's keys, the ledger's, the price
  arithmetic. A build is right when what it writes equals what these give.
- **Markers.** Real-looking keys are planted in the job's environment, a marker in a request
  header, in the system folder's own path, in a turn's and a reply's text; each is hunted in
  every byte the lab kept, base64 bodies decoded.
- **The runs file** is read back twice: its own entries, and what the real change library
  answers about a tool of the checkout, in a process of its own.

## What is held loosely, on purpose

- The status the gateway gives a refused request (a miss, the cap, an unpriced call): 400 or
  above. No exact status is published.
- Where a plan carries its fixed lines (the untracked-files line, the replay line, the
  recording line): anywhere in the plan. `not_ready` must hold the model, the citation, the
  count or the extra a reason names, as data, in any of its keys.
- A row's upstream path beyond its host row's prefix: whether a row's `url` ends in `/v1` is
  left open.
- The side a job's own run records under is `new`; a fix job's two are F15's `old` and `new`.
- `failed.reason` for Prove's exit 1 and 3 is not held to a word, only never `cap`.
- The ledger's token fields are each provider's own: OpenAI's `prompt_tokens` holds its cached
  tokens, Anthropic's `input_tokens` does not hold its `cache_read_input_tokens`. Cached input
  is billed at the row's cache-read rate, and Anthropic's cache writes at the row's cache-write
  rates; a row with no such rate bills them at its input rate.
- `played.json`'s `case` is `script["case"]` (F17's `script` holds at least `turns` and
  `tool_calls`); its `ran_out` is true or false, as F17's `production.json` holds it.
- F11.64's run through the adapter is held on a stand-in of deepeval's public interface
  (`standins/extras/deepeval`); it is still to be confirmed on the real package. No test runs
  `ragas`.
- F11.68's "a forked child's differs" is held as: the session's `environ` carries no
  provider's base address, and two processes of one session hold different tokens.
- `f11_format.cost` holds usages that carry no cache write; `test_f11_settled.py` prices cache
  writes itself.
- A scenario's `files` key: what the loaded `Setup` keeps of the patterns, an empty list, an
  empty pattern, and whether the loader looks at a pattern at all are not held.

## Related tests in other folders

The cap stop on this folder's fixture system is also held in `tests/f0_server`:
`test_f0_jobs.py::test_OT31_cap_stops_the_job_with_no_verdict`,
`test_f0_jobs.py::test_f0_59_a_cap_stopped_job_has_no_diff_and_no_verdict` and
`test_f0_server_fixes.py::test_fix_3_the_cap_stop_is_the_gateways_and_no_document_of_proves`,
on the scene of `f0_cap.py`. The stop is the gateway's: Prove is interrupted and exits 130, no
document of Prove's names a stop, and a Prove exit 3 is never a cap.

## The files

| file | holds |
|---|---|
| `test_f11_documents.py` | Prove as a child: its documents kept as printed, its exit codes, the pairing, the job's own spec. F11.1 to F11.8, F11.49, F11.54, F11.71 |
| `test_f11_arms.py` | the `ref`, `local` and `replay` arms, and where a run goes. F11.10 to F11.17 |
| `test_f11_runs_file.py` | the runs file: the reader of Prove's store, and the stamp that says when the core last changed. F11.18 to F11.27 |
| `test_f11_graph_core.py` | the runs file's core files are the ones Graph names |
| `test_f11_gateway.py` | the gateway: where it listens, its wire, the keys it reads and never prints, the ledger and the cap. F11.28, F11.30, F11.36, F11.50, F11.51, F11.56 to F11.59 |
| `test_f11_tape.py` | the tape and the replayer. F11.29, F11.31 to F11.35, F11.60, F11.61 |
| `test_f11_play.py` | a production conversation played again. F11.43 to F11.47, F11.67 |
| `test_f11_harness.py` | the open harness: what its source may not hold, its loader, the outcome rules, the simulated customer, the call cap. F11.52, F11.53, F11.55, F11.65, F11.66, F11.70 |
| `test_f11_record.py` | recording, replaying and the cap, through jobs. F11.31, F11.37 to F11.41, F11.48, F11.50, F11.51, F11.53, F11.55, F11.57, F11.61 to F11.64, F11.68 |
| `test_f11_prove.py` | real Prove (the `prove` lane). F11.9, F11.69 |
| `test_f11_settled.py` | `tapes.json`, one pinned date for every side, `check --event`, a `local` arm's calls, Anthropic's cache writes, the older schema, a forked child's own token. F11.5's gate, F11.52, F11.55, F11.58, F11.59, F11.62, F11.68 |
| `test_f11_opening.py` | a row's date and a replay's, the entry that seals a side, the one-tape replayer, `played.json` with two sides. F11.29, F11.46, F11.58, F11.62 |
| `test_f11_scenario_files.py` | the loader takes `files`, a list of glob patterns relative to the setup file's folder, on each `[[scenarios]]` table (also a conversation entry's), refuses any other shape in one line naming `scenarios` and `files` and no path, and still refuses the older `[scenarios] files = [...]` form and `files` anywhere else |
| `test_f11_scenario_files_rule.py` | a `files` pattern that starts with `!` is refused in one line naming `scenarios` and `files`, the pattern not repeated; every other form (no `/`, `?`, `[...]`, a trailing `/`, a `!` that does not start it) is taken as text, and no file is opened |
| `test_f11_rollout_import.py` | the rollout a job's `spec/rollout.py` builds imports with no gateway named |
| `test_f11_f17_reads.py` | `rollout.prepare`, and the tracer the harness installs outside a sweep |
| `test_f11_agents_capture.py` | the OpenAI Agents SDK row's `prepare` hook and the capture's trace processor |
| `test_f11_capture_package_line.py` | a run stopped for capturing no step names the package to install |
| `test_f11_check_events.py` | the events a compare job names to Prove's `check` |
| `test_f11_customer_marker.py` | the simulated customer's turn is marked by `poisson.simulated_user` |
| `test_f11_handoffs.py` | a handoff between agents is not a tool call in the runs file |
| `test_f11_paid_path.py` | what a paid conversation does when a reply or a provider goes wrong |
| `test_f11_plan_persona_goal.py` | a plan says a conversation scenario lacks its persona or goal before it says the cap |
| `test_f11_row_cost.py` | a row's cost is at the top of its `meta`, beside the lab's own copy |
| `test_f11_stale_index.py` | a comparison's changed files are the ones whose content changed, whatever the index's stat data says |
