# F0's tests: the lab's local server

These tests hold `poisson_labs.server`, the lab's local server, and its commands. They hold the
server to its design: a test that disagrees with the server is a defect to raise, in the test or
in the server. Never bend a test to fit.

Two sets of tests hold the server:

- **The shared contract tests, groups O and L** (`contract-tests/`), run through the server's
  loader, `tests/contract/local_server.py`. They hold every check named OT… or LT….
- **The server's own tests**, here, for everything the shared tests do not hold.

## Run them

    python -m pytest tests/f0_server
    python -m pytest --pyargs poisson_contract_tests.tests --contract-loader=tests.contract.local_server:loader

From the repo's top, one Python at a time, 3.11 to 3.13. macOS or Linux. No test touches the
network beyond the loopback address, spends, reads a key, or writes outside pytest's own
temporary folders.

| needs | version |
|---|---|
| `pytest` | 9.2.0 |
| `poisson-contract-tests` (this repo's `contract-tests/`, installed) | 1.1.0 |
| `poisson-graph` (the run layer is written for real, through F7's `write_runs`) | 0.1.0 |
| `git` | 2.24 or later |
| the lab's own `poisson_labs.downstream` (F7), and for O41 `poisson_labs.words` (F5) and `poisson_labs.model` (F8) | this repo's |

**No test runs Prove, Trace or a model.** Each is stood in (below). `git` and poisson-graph's
run-layer writer are real, and so is the store of `test_f0_run_in_flight_first_moment.py`, which
Prove's own `Store` writes and reads. The change library's `downstream` is stood in, because the
contract fixture's envelopes are made up.

**Jobs of every kind.** The contract fixture's own system runs smokes, baselines, comparisons,
proposals and imports. The tests of what an ended job says of its record need the other kinds too,
and run them in the worlds of the folders that test them (`f0_worlds.py`: a fix, an experiment, a
pin, a demo recording, and the demo's own system).

## What the server offers

### The module

- `poisson_labs.server`, importable with nothing started (F0.74).
- `poisson_labs.server.serve(*, home, port, clock)` serves on `127.0.0.1:<port>` over the home
  folder `home`, reading the time only through `clock()` (a function that returns the time in
  UTC, with its zone). It returns at once. What it returns has `address` (ending `/api/v1`) and
  `close()`, which stops serving and stops a running job as `poisson down` does. Serving again
  with the same arguments is the restart.
- `poisson_labs.server.engines`, a module with three attributes, `propose`, `pending` and
  `read_result`, each `None` until its own module is installed. The server reads the attribute
  at each call. `pending(folder, accepted_sha256)` returns a list of mappings `{key, hunk: {old,
  new}, evidence, alters, citation_only}`; accepting a change replaces `old`, found once in
  `poisson.toml`, with `new`.
- The commands `poisson up [--port N] [--foreground]`, `poisson down` and `poisson doctor
  [--json]`, through `python -m poisson_labs`.

### How it reaches the tools

Each is looked up when it is used, not when the server is imported, so a stand-in can be put in
its place:

| the tool | reached as |
|---|---|
| Prove's and Trace's commands, and git | `poisson-prove`, `poisson-trace` and `git`, found by name on `PATH`, run as child processes in the system's folder |
| Prove's reader | `poisson_prove.store.Store(root).read(run_id, trace="full")`, read only through `.to_dict("records")` |
| The name a run was started with | `poisson_prove.store.Store(root).manifest(run_id).name`, for the run a job is writing. A reader that cannot give it (the stand-ins) leaves the run to be known by its event log |
| the change library | `poisson_graph.downstream.downstream(**call)` with F7's inputs, printed with `poisson_graph.downstream.to_json`. O18's map and `declared` are that answer's `map` (printed with `poisson_graph.map.to_json`) and `declared` |
| the run layer | `poisson_labs.downstream.write_runs` (F7) |
| the wording model | `poisson_labs.model.choose(environ=, state_dir=)`; its `word(request, cancel=)` gives `sentences` |
| F5 | `poisson_labs.words.verdict(comparison)` for `lines` and the allowed set, `poisson_labs.words.guard(sentences, answer)` for the check |

A tool's command that is not on `PATH` is "missing" (F0.38).

### What the stand-in commands take

The stand-ins answer the real commands' own words (`runs --json`, `sweep --dry-run --json`,
`sweep --yes --json`, `diff A B --json`, `check A B --event NAME --json`; `where RUN --json`,
`compare A B --json`, `--by step`, `--timings-of HASH:REPLICATE`; `--store` on each). The real
tools give no way to say four things, so the stand-ins have their own, marked STAND-IN in their
source:

1. **Which scenarios a sweep runs.** The setup's scenario ids are its `[[scenarios]]` tables'.
   The stand-in runs every one it finds on the command line, as its own argument, in a comma
   list or in a `name=value` pair, or quoted in a file the command line names (a job's Prove
   run spec); with none, the setup's first.
2. **A run stopped by its cost cap.** As real Prove, the stand-in stops no running sweep for
   cost: the cap stop is the lab's gateway's, which interrupts Prove (exit 130). OT31 and F0.59
   are held on the runs layer's own fixture system (`f0_cap.py`).
3. **The run a sweep made.** Its document carries `run_id` and `run_name`, as real Prove's does;
   `--name NAME` names the run.
4. **A model arm.** Nothing is asked of the command line for it.

A conversation that failed for a reason that is not the agent's has an `error` starting
`infra: `, as in Prove, and no outcome.

### Files

The server writes six kinds of file under its home folder. Three layouts are fixed here, because
the loader writes them and F0.62 plants one:

- **A pointer**, `<home>/systems/<slug>.json`: `{"schema": "poisson.lab.system_pointer/1", "folder": <absolute path>}`.
- **A plan**, `<home>/plans/<name>.json`: `{"schema": "poisson.lab.plan/1", "plan": <the plan exactly as O22 serves it>, "idempotency_key", "body_sha256"}`.
- **A job**, `<home>/jobs/<name>/job.json`: `{"schema": "poisson.lab.job/1", "job": <the job exactly as O26 serves it>, "plan": <its plan's name>, "runs": [{"name", "role", "prove_run", "commit"}], "comparison": {"name", "before", "after", "label", "files", "arm"} or null}`. `log.jsonl` holds one `{"n", "at", "line"}` a line. A compare job's folder also holds `diff.json` and `check.json`, and a baseline job's `sweep.json`: Prove's documents as printed when the job ended.

A record's `schema` is `poisson.api.plan/1` or `poisson.api.job/1` in those files.

### Two shapes

- **An item of O40** is `{"step", "span_id", "role", "content": {"untrusted": true, "text", "truncated"}}`.
  The wrapped string has exactly its three keys (OT50), not six keys side by side.
- **`first_difference`** of O39's `pair` is the first index where the two rows' step names
  differ, a step on one side and none on the other being a difference: when one list is the
  start of the other it is the length of the shorter. It is `null` only when the lists are equal.

### Ids and names

- A derived id is `<kind>_` and the first 128 bits of SHA-256 over the install's id, the kind
  and the tool's own id, joined by line breaks, written as 26 characters of lowercase Crockford
  base 32. The tool's own id is: for a run, Prove's `run_id`; for a comparison,
  `<before's run_id>..<after's run_id>`; for a row, `<run_id>/<config_hash>/<replicate_index>`;
  for a setup change, the engine's `key`.
- A plan's name is `<system>-<word>-<n>`, the word being `smoke`, `base`, `compare`, `propose`
  or `import`. A compare job's arm run is `<system>-arm-<n>` with the same `n`; a baseline's
  run has the plan's own name.
- O45 answers 201.

## How they work

- **The loader** copies the contract fixture, files its runs in the stand-in Prove store
  through `translate.py`, files its 12 comparisons, its baseline and its smoke run as finished
  jobs with their plans, writes the system's pointer, and serves in the test's own process.
  `backend.environment()` is what a child process of a test must see.
- **The stand-ins** (`tests/contract/standins/`): `prove_cli.py` and `trace_cli.py` are the two
  commands; `site/poisson_prove/` is the reader; `change_library.py` answers `downstream` from
  the fixture; `engines.py` holds the stand-in drift check, proposer and result reader. Every
  command line, with its working folder, is recorded.
- **Trace's layout** (`tests/contract/trace_layout/`, written by `build_trace_layout.py`):
  `where/1` and `compare/1` with `steps`, and each conversation's `timings` item with its
  parents, for the named form. The contract fixture's own Trace documents carry neither.
- **`poisson up`, `down` and `doctor`** run as child processes with a home folder of their own.
