# poisson-contract-tests

The shared tests of the Poisson lab's API contract, as one installable package.
Written to contract 1.3:
324 tests, each with the contract's own number, name and sentence,
each checking what the contract says it checks.

| Group | Tests | Runs against |
|---|---|---|
| O, the open part | 135 | every backend; the tests of the open calls 1.2 adds (O47 to O67) where `GET /contract` says each is served, and on a backend with no checkout those of the open calls it serves |
| L, the local server only | 17 | the lab's local server |
| F, the full contract | 144 | a full backend, and one that only stores results |
| K, the clients | 28 | each lab client, against the fake backend and the stand-in cloud this package ships |

Python 3.11 to 3.13. One requirement, pytest. MIT.

## Run it against a backend

A backend brings one loader ([LOADER.md](LOADER.md)): its address and token, how it
loads the fixture folder ([FIXTURE.md](FIXTURE.md)), `restart()`, `advance(seconds)`
and its `GET /contract` limits.

```bash
pytest --pyargs poisson_contract_tests.tests --contract-loader=my_backend.contract:loader
```

The loader's `kind` picks the groups: `local` runs O and L, `full` runs O and F.

## Run it against a client

A client brings one driver ([CLIENTS.md](CLIENTS.md)).

```bash
pytest --pyargs poisson_contract_tests.tests --contract-client=my_client.contract:client
```

## Check a loader of the client's shape

The change attribution client's any-backend tests reach a backend through a function of a fixture
folder and a scratch folder ([LOADER.md](LOADER.md), "The client's way in"). A backend that brings
one checks it with:

```bash
pytest --pyargs poisson_contract_tests.loader_checks --contract-client-loader=my_backend.contract:load
```

These are a loader's checks, not contract tests.

## Pick a group

```bash
pytest --pyargs poisson_contract_tests.tests --contract-loader=... --contract-groups=O
pytest --pyargs poisson_contract_tests.tests --contract-loader=... -m group_f
pytest --pyargs poisson_contract_tests.tests --collect-only -q     # all 324, no backend needed
```

## What is skipped, and what is not run yet

- **Starred tests.** OT23 and FT124 need two tokens, FT6a and FT6b two tenants. A backend states what
  it has in `GET /contract`'s `limits`; a starred test whose need is more than a limit
  is skipped with the limit as the reason ("skipped: tokens is 1"). A backend never
  names a test.
- **Cloud calls not served yet.** A group F test names the cloud calls it uses. It is
  not run against a backend until that backend's `GET /contract` says each is served.
  FT1 is the one test that holds a backend to the live list.
- **Open calls 1.2 adds.** O47 to O67 are served call by call. A test of one is not run
  against a backend until its `GET /contract` lists the call with `served: true`;
  OT116 holds that each one listed as not served answers `not_in_this_version`.
- **Trace's two ids.** OT46 is written against `poisson-trace.where/1` and
  `poisson-trace.compare/1`, and is not run while `GET /contract`'s `tools_waiting` names either
  (until 1.2 it waited on `tools`).
- **A backend with no checkout** (since 1.3). `limits.checkout` says whether the backend runs where
  the repository and the tools are. Where it is `false`, the backend serves O1, O2, O3 and O46,
  and the group O tests of those four and of the wire are run; any other is skipped with "skipped:
  no checkout". OT131, which is about such a backend, is skipped where there is a checkout.
- **Tests frozen for a later minor** (since 1.3). FT14b, FT47b, FT48 and FT78b hold a call 1.3
  leaves without a shape. They are not run until the backend object names the minor's step in `later`
  ([LOADER.md](LOADER.md), "Added at 1.3").
- Nothing else is skipped. A test that needs something a loader does not give fails
  and says what is missing.

On a full backend the group O tests also hold every C22 call `GET /contract` says is
served, as the contract asks (OT4, OT6, OT7, OT9, OT12, OT14, and OT15 to OT18 for its
lists). On the local server, where none is served, they hold what they always did.

## What is in the package

| Path | What |
|---|---|
| `catalogue.py` | the 312 tests by id and name, with the contract's sentence for each and the parts of the contract it checks |
| `calls.py` | every call of the contract, as data |
| `task_summary.py`, `task_summary.json` | one worked example of the summary a run of a task set is sent as, with its size and SHA-256; `example()` gives its path |
| `loader.py` | the loader interface: `start(fixture, work, environ)`, and beside it the client's way in |
| `client_folder.py`, `client_fixture/` | the folder the client's way in loads, and how one is made |
| `loader_checks/` | checks of a backend's client way in; not contract tests |
| `plugin.py` | the pytest plugin: options, groups, skips, fixtures |
| `wire.py` | how the tests talk HTTP |
| `cloud.py` | a stand-in for a cloud backend on loopback, for a client's tests: it signs a person in and out, holds projects and switches, and stores results |
| `proxy.py` | a stand-in for the proxy a person's own network may ask for: it opens tunnels to the places a test chose, and keeps what it was sent before one |
| `fixture.py`, `fixture/`, `fixture_1_2/`, `fixture_1_3/` | the fixture folder and how one test's copy is built; what 1.2's and 1.3's tests add to it, laid over every built folder |
| `clients.py`, `fake.py` | the client driver interface and the fake backend, for group K |
| `tests/` | the tests; `support.py`, `product.py`, `result_files.py` and `at_cloud.py` are what they share |

[GAPS.md](GAPS.md) lists every name the contract leaves unsaid that a test had to
send or read, and the reading each test takes.

The harness's own tests, and the stub backend they use, are in `harness/`. They are
not part of the installed package.

## The planted checks

`harness/` also holds a throwaway backend and a throwaway client (`proof_backend.py`,
`proof_full.py`, `proof_client.py`), each of which can be told by name to do one thing
wrong, and a table (`proofs.py`) that says, for every test 1.1.1 changed, which wrong
behaviour the test as it stood passed and the test as it stands fails.
`proofs_additions.py` does the same for the additions of 1.1.2, `proofs_way_in.py`
for the client's way in, `proofs_local_server.py` for the local server's fixes of 1.1.2,
`proofs_final.py` for contract 1.1 final, and `proofs_follow_up.py` for 1.2.2. The planted
mistakes for contract 1.2 itself were run outside the repo, one at a time, as edits of a copy of
the throwaway backends. `proof_new_calls.py` is the throwaway backend's part for O47 to O67.
`proof_cloud.py` makes the stand-in cloud a backend that can be told to do one thing wrong, and
`proofs_cloud.py` is the table for contract 1.3. `proofs_answers.py` is the table for what a replay
may answer, an answer sent before the body is read, and the calls OT8's sweep must have an answer of.

```bash
python harness/prove.py --old <a checkout before the change>/contract-tests   # both sides
python -m pytest harness                                                      # the new side, with the harness's tests
```

They are not a backend, not a client and not product code, and are never installed.

## Changing a test

A test changes only when the contract does, or when a test is found not to check what
the contract says. An amendment to the contract comes here as a change to the catalogue row,
the test and the fixture together, in one pull request.

**Version 1.1.1** is contract 1.1 still, with 56 problems an outside review found
fixed and no test added, removed or renamed.

**Version 1.1.2** is contract 1.1 with its last amendments before 1.1 final: one test added
(FT97), five changed (FT47, FT74, FT86, FT89, FT94), none removed or renamed, and the client's way
in added to the loader interface. It also carries fixes found running the local server: OT20,
OT22, OT25, OT62 and OT92 changed, the fixture's sweep document given its `cost` and its setup
files their system's name.

**Version 1.1.3 (2026-11-24)** is contract 1.1 final: three tests added (FT98, FT99, FT100, with
FT97 as the contract words it), nine changed (FT38, FT47, FT74, FT80, FT86, FT94, LT15, OT7,
OT74), none removed or renamed, and every catalogue row the contract's own sentence.

**Version 1.1.4 (2026-11-25)** is the same contract with the fixture's map, `declared` and
downstream envelopes replaced by the change library's own documents (`FIXTURE.md`, "Changed at
1.1.4"): no test added, removed or renamed, and three changed to read the library's keys (OT61,
OT83, KT6).

**Version 1.1.5 (2026-11-25)** is the same contract with the fixture's last made-up input mended:
`repo/poisson.toml` is a setup file the change library accepts, and the map, `declared` and the
six envelopes are what the library prints for the fixture itself, with no mirror system
(`FIXTURE.md`, "Changed at 1.1.5"). No test added, removed or renamed; one changed (OT55: the
`[depends.<part>]` tables and `[[scenarios]]` it looks for are the library's). The same version
records LT11's two mends (`LOADER.md`, "LT11's two mends"), which shipped inside 1.1.3 with no
version of their own, and puts the loader's words right about them.

**Version 1.1.6 (2026-11-26)** is the same contract, with the loader's words naming the two files
the local server keeps beside a system's registration, `.poisson/lab/basis.json` and
`.poisson/lab/accepted.toml`, in the `registration` kind LT11 reads (`LOADER.md`, "1.1.6"). No
test added, removed, renamed or changed.

**Version 1.1.7 (2026-11-26)** is the same contract with the fixture's setup files made ones the
open harness's loader accepts too, and the local loader's stand-in Prove holding no cap on a
running sweep (`LOADER.md`, "1.1.7"). No test added, removed or renamed; one of this package's
harness tests restated (the scene's cap is `[cap] usd`).

**Version 1.2.0 (2026-11-26) is contract 1.2.** The package sends `X-Poisson-Contract: 1.2`.
None removed or renamed.

- **50 added.** Group O, 32: OT93 to OT114 and OT117 to OT119 in `tests/test_group_o_1_2.py`; OT115,
  OT116 and OT120 to OT124 in `tests/test_group_o_new_calls.py`. Group L, 1: LT16. Group F, 16: FT101 to
  FT116 in `tests/test_group_f_1_2.py`. Group K, 1: KT16.
- **14 amended, as contract 1.2 lists them:** OT3 (`tools_waiting`; O47 to O67 and C24 listed;
  `contract` is `1.<n>`), OT20 and OT92 (their sentences now say what the tests held since 1.1.2),
  OT22 (O8 is not refused), OT46 (gated on `tools_waiting`; O37 asked with `max_mde_hr`, without
  which it carries no compare), OT69 (C24 reserved), OT70 (no number at all; a plain scene says a
  sentence with none, and a number and a verdict word are planted apart on it), LT11 (ten kinds),
  LT15 (its sentence says `project: null`), FT47 (one system per project, sharing its slug), FT98
  (`.5`, `5.`, an event with no `kind`), FT99 (`by` as `null` and as empty text), KT1 (fourteen
  tools), KT2 (O2 and O3 left out).
- **Changed beyond contract 1.2's list:** OT7 no longer asks `GET /results/format` with no
  client headers (O46 answers without them since 1.2); OT44 reads Prove's `runs` entry as a tool's
  document; OT72 adds O51, O55 and O58 where served; FT9, FT55, FT56, FT57, FT58, FT61, FT76, FT77
  and FT79 send C22.15's 1.2 bundle (GAPS.md B15; the zip as base64 text). What each holds is
  unchanged.
- **Two gaps the outside review found** were closed by 1.1.1: `tests/product.py` sweeps every
  served C22 call through OT4, OT6, OT7, OT9, OT12, OT14 and OT15 to OT18, and OT15 makes a plan
  in the middle of a walk. No test was added for them.
- **New in the package:** `calls.NEW_OPEN` (O47 to O67, `since` 1.2), C24 among the reserved calls,
  `calls.MCP_REFUSED` with O54, O55, O64 and O65; the marker `waits_on_tools` in place of `needs_tools`;
  `fixture_1_2/` and `Fixture.added`; `clients.World.client_name` and fourteen `MCP_TOOLS`; the fake's
  `person` and `tools_waiting`; `tools/build_scenes_1_2.py` and `tools/build_fixture_1_2.py`. LOADER.md,
  FIXTURE.md, CLIENTS.md and GAPS.md say each, under 1.2.
- **It carries 1.1.7.** 1.2.0 holds everything 1.1.7 changed: the fixture's `poisson.setup/2`
  setup files, the local loader's stand-in Prove with no cap on a running sweep, and the restated
  harness test. `tools/build_scenes_1_2.py` and `tools/build_fixture_1_2.py` were run again over
  that base and wrote the same files, byte for byte.

**Version 1.2.1 (2026-11-27) is contract 1.2 still, with OT99's first half restated to the lab's
runs.** The lab scopes a plan's scenarios in the job's own Prove run spec, so a Prove with no
scenario filter no longer makes such a plan `no_scenario_filter`. OT99's first half now holds that
the plan is ready with its figures, its `scenarios` and `covers` the ones named, and that its job
ends `done` with its run's rows holding exactly those scenarios, never one more (not guessed). Its
second half (O36 and O37, `no_scenario_filter` for one scenario of a run of several, the run read
whole when it holds that scenario alone) is unchanged. The catalogue row and GAPS.md D6 say the
same; the fixture is unchanged (the scene `one_scenario` and its flag stay). No test added,
removed or renamed; one changed (OT99). The contract's own OT99 row and its "`no_scenario_filter`
for a plan" are to be brought in line in the contract's next edit.

**Version 1.2.2 (2026-11-27) is contract 1.2 still, with the fixture work left over from 1.2.0
and three tests read as their sentences say.** No test added, removed or renamed; three changed,
each keeping its number, name and sentence.

- **The fixture** (`FIXTURE.md`, "Changed at 1.2.2"): the twelve `diff/1` documents in
  Prove's own layout, so the lab's words layer finds its lines in them; Trace's `where/1` and
  `compare/1` in Trace's layout with `steps`, worked out from the fixture's own rows, and each
  captured run's `timings` with their `parents`; the script's `sc-costly` marked `through_gateway`
  (in a sweep of such scenarios alone, so a `smoke` plan's whole-list sweep stays under its cap).
  The 1.2 result files were made again from the new model swap. The rows' step names stay as they
  are: OT87 holds that no step is named as a tool, and whether `tool_names: keyed` must key a step
  that is is left to the contract's next version. The lab dashboard's recorded stand-in is not
  re-recorded in this version.
- **The local loader** (`LOADER.md`, "1.2.2"): a stand-in model provider behind the lab's gateway,
  so a job of the `reaches_cap` plan stops at its cap through the gateway and the shared OT31 and
  OT110 pass through the loader. Prove still stops no sweep for cost. The `written` row names
  contract 1.2's registration files beside LT11's two mends.
- **OT75** reads a run's `prove`, Prove's `runs` entry, as a tool's document whoever made the run
  (GAPS.md D49), so a run a job made during the test is not counted as the backend's own money.
- **FT59's** last check walks outside any tool's own document, as its sentence says (GAPS.md
  D50): Prove's own cells each carry a `verdict`.
- **The harness:** its throwaway backend answers OT99's first half as restated at 1.2.1 and serves a
  made comparison's runs as run records; `test_no_step_is_named_as_a_tool_and_every_arm_has_rows` reads
  Trace's step labels; `harness/proofs_follow_up.py` holds the planted mistakes for OT75, OT99 and
  FT59.

**Version 1.2.3 (2026-12-01) is contract 1.2 still, with thirteen tests that plan a comparison
first running a baseline of the scenarios it plans.** The lab's plan makes a comparison not ready,
`baseline_differs`, when its baseline did not run every scenario it covers. The fixture's baseline
ran four of its eight scenarios, and the `slow`, `flaky` and `reaches_cap` plans compare
`sc-slow`, `sc-flaky` and `sc-flaky-2`, and `sc-costly`, whose behaviour the tests need: a run that
takes seconds, failures that are not the agent's, a cost that reaches the cap. Each such test first
makes and runs a baseline of its plan's scenarios with the four the fixture's baseline ran
(`support.baseline_for`), so its comparison covers only scenarios its baseline ran. `Session` does
the same, outside the calls it records, before O20 plans its `slow` comparison. No test added,
removed or renamed, and no sentence changed; the thirteen rows say "(1.2.3: …)": OT9, OT12, OT22,
OT23, OT27, OT31, OT32, OT33, OT34, OT51, OT76, OT94, OT110. The fixture's documents are unchanged
but for its checks, below. Group F's runner tests that plan `slow` are not changed: they run only
against a full contract's backend, not through the local loader, and no lane here runs them.

The fixture's twelve `check.json` are Prove 0.5.0's own `check/1` (`FIXTURE.md`, "Changed at
1.2.3"): made from each comparison's `diff` as Prove makes it, with `passed`, the gate's `verdict`
and `fail_on` a string, and checked against real poisson-prove 0.5.0. compare-2 and compare-9 fail
on `worse`; the four comparisons whose events have no kind gate on `higher` (5, 7 and 12 fail).
The 1.2 result files were made again with them.

**Version 1.2.4 (2026-12-03) is contract 1.2 still, with the change library under its new
name.** The library is the distribution `poisson-graph` (it was poisson-upstream; 0.1.0 is on
PyPI), its downstream package is `poisson_graph.downstream` (it was `poisson_upstream_downstream`)
and its command is `poisson-graph`. The package's words, the fake backend's `ran` line, the
loader's words on the downstream command's record (`LOADER.md`) and the harness's own commands
and imports say so, and so do the notes of earlier versions, here, in the package's own notes and
in `FIXTURE.md`: where they say poisson-graph 0.1.0 printed a document, it was printed by the same
library under its old name, and `harness/test_real_setup.py` holds that poisson-graph 0.1.0 prints
it the same. Unchanged: the fixture's documents, and the names its folders, files and manifest
keys carry (`upstream/`, `script/upstream.json`, `tools/upstream/`, `tools/build_upstream.py`,
`manifest["upstream"]`), which other backends' loaders read. The run layer's place,
`.poisson/upstream/`, is unchanged too (Graph keeps it in 0.1.0). No test added, removed, renamed
or changed.

**Version 1.2.5 (2026-12-04) is contract 1.2 still, with the fixture's Trace documents made by the
real tool.** `trace/where/<run>.json` and `trace/compare/<comparison>.json` were worked out by
`tools/build_fixture.py` from the rows, with sentences, bands and test figures of the fixture's
own. They are now what poisson-trace 0.2.0 prints for the fixture's captured runs written into a
real Prove store, asked as a backend asks: `--json --by step`, with each outcome the setup file
lists as a failure named as `--event` (real Trace refuses `where` and `compare` with none), and
`--max-mde-hr 1.5` on `compare`. `tools/build_trace.py` makes them and keeps each as printed under
`tools/trace/`; `tools/build_fixture.py` copies them and adds only the planted underscore keys,
after Trace's own keys, so OT46, OT82 and KT13 hold what they held. `where/1` gains Trace's
`declared` block, and the sentences, the bands, the causes and the comparison's figures are
Trace's. `harness/test_real_trace.py` holds the fixture to the kept documents, and, with the tools
installed, the kept documents to a fresh run of the real tool, byte for byte. The runs' `timings`
documents are unchanged, still worked out from the rows. No test added, removed, renamed or
changed.

**Version 1.2.6 (2026-12-06) is contract 1.2 still, with poisson-graph's real `downstream` command
line.** LOADER.md's command-line form of the downstream command's record, the fake's `ran` line and the
harness's reference backend wrote options the released tool (0.1.0) refuses: `--ask`, `--home`,
`--accepted-at`, `--node`, `--change-kind`, and `--file REPO:PATH`. They now write the tool's own: a
node's name with `--kind`; `--file PATH` and `--path REPO:PATH`; `--working-tree` with `--since`; `--pr`
with `--base`, `--head` and `--in`; then `--as-of` (the accept time), `--here`, `--repo NAME=PATH` and
`--core-changed-at`. `poisson_contract_tests.fake.downstream_words` writes the ask's words for a
question. Two harness tests give the words to the tool's own reader. A backend that recorded the old
options still passes: the tests ask only whether a value was passed. No test of the package added,
removed, renamed or changed.

**Version 1.2.7 (2026-12-07) is contract 1.2 still, with one answer for an unknown scenario.** A
plan that names a scenario the setup does not declare answers 400 `bad_request`, `unknown_scenario`,
and no plan is made, for every kind of plan. Until now an `experiment` plan was made, 201 and not
ready with that reason, and a `compare` plan was refused: two kinds, two answers. One test changed
(OT119, which keeps its name, `unknown_scenario_answers_by_kind`, and now asks both kinds for the
one answer); none added, removed or renamed. The harness's reference backend answers it so, and
`proofs_follow_up.py` plants the old answer, which the test as it stands fails.
In the same version, the cloud-feature document's `next` is the Poisson Cloud page's address,
`https://poissonlabs.ai/platform/`, a link to open, where it was `poisson login`, a command that
does not exist yet: LT2 and LT4 hold the address, and the fake backend and the harness's reference
backend write it. The document keeps its five keys and its sentence. And the result record's
allow-list (OT67) gains two optional fields, each `null` or `{reason, found}`:
`runs[].where_not_read` beside `runs[].where`, and `comparison.trace_compare_not_read` beside
`comparison.trace_compare`. A backend that writes neither still passes OT67. Three more tests
changed (LT2, LT4, OT67); none added, removed or renamed.

**Version 1.2.8 (2026-12-08) is contract 1.2 still, with Prove's own keys in the fixture's `runs` and
`sweep` documents.** Until now `prove/runs.json` listed each run with `mode`, `model`, `pinned_date`,
`episodes`, `cost_usd`, `captured_steps`, `captured_text` and `tally`, none of which Prove 0.5.0
prints; `prove/sweep.json` held `cells`, `episodes`, `estimate_usd` and `estimate_source`; and
`prove/baseline.json` had the verdict `ok` with `run`, `episodes`, `cost_usd` and `cells`. A backend
that read those keys passed here and found none of them in real use. Now an entry of `runs/1` holds
the eleven keys Prove 0.5.0 prints (`number`, `run_id`, `run_name`, `status`, `backend`, `target_id`,
`t_unit`, `rows`, `no_outcome`, `created_at`, `poisson_prove_version`), under Prove's own top level
(`verdict`, `sentence`, `store`, `runs`, `next`); the plan is Prove's dry-run document (`plan`,
`cost`, `design_mde`, `design_paired`); and the baseline's is Prove's finished sweep, verdict `done`,
with the run's own cells under `baseline.by_event.<event>.cells`, counted from the fixture's own rows.
The manifest's `captured`, `episodes` and `cost_usd` of a run are unchanged: they are the fixture's,
not Prove's entry. The `foreign_run` scene's entry has the same eleven keys. The harness's reference
backend reads `rows` and, for a priced run, `cost.total_usd`. No test added, removed, renamed or
changed; one helper (`support.baseline_for`) reads the baseline's scenarios from Prove's cells.

**Version 1.2.9 (2026-12-09) is contract 1.2 still, with a second reason a Prove document is not
read.** A document of a family the backend reads, at a higher major than it reads (`poisson-prove.diff/2`
where it reads `diff/1`), is `not_read.reason` `tool_too_new`, and a client prints one sentence for it:
the Prove version that printed it, the id it printed, the id the client reads, that a newer
poisson-labs may read it, and the command that pins Prove back. Until now it was `schema`, and a
client said only that the result needs a newer version. Any other id a backend does not read is
`schema` still. OT37, OT109 and KT9 keep their names and now each hold both reasons: the base
fixture's `schema_2` comparison for `tool_too_new`, and the new 1.2 scene `schema_other`, which lays
`acme.diff/2` over the same document, for `schema` (KT9 asks the fake for each). The fake's
`unknown_diff_schema` mode takes an id as well as `True`; the fake and the harness's reference
backend give the reason from the document read, by one rule (`fake.not_read_of`), for comparisons,
experiments and fixes. `harness/proofs_tool_too_new.py` plants each wrong reason, and the throwaway
client's wrong sentence, and each restated test fails it. No test added, removed or renamed.

**Version 1.2.10 (2026-12-09) is contract 1.2 still, with OT99's second half restated to Trace's
scenario filter.** Trace 0.3.0 and later read one scenario of a run (`where` and `compare` take
`--scenario NAME`, and the document then carries `scenario`: `{name, rows, run_rows}` on `where`,
`{name, a, b}` on `compare`). So O36 and O37 asked for one scenario of a run that holds several no
longer answer 409 `refused`, `no_scenario_filter`: they answer for that scenario and no more. OT99
now holds that Trace's document names the scenario asked and how many of the run's rows it read, and
that the backend's own `steps` count those rows alone; a backend that refuses the read, and one that
answers with the whole run, both fail. A run that holds the scenario alone is still read whole, and
a scenario the run did not run is still 404. The harness's reference backend serves the run's
document with Trace's `scenario` key added, since the fixture keeps no document per scenario, and has
two planted mistakes for the restated half. One test changed (OT99); none added, removed or renamed.
The harness's check of the kept Trace documents against the real tool now reads the one value
`prove.version` as the installed Prove's, so the kept documents stand across Prove releases; every
other byte is compared as kept, and a harness test holds that nothing else is read that way.

**Version 1.2.11 (2026-12-10) is contract 1.2 still, with two tests restated.** LT10 allows the one
link the dashboard carries to another origin, the Poisson Cloud page, by its exact address
`https://poissonlabs.ai/platform/`: a person follows it and the browser never requests it, though it
sits in a script as a string. Any other address on another origin, another path or scheme on that host
included, still fails. OT67 now holds the value of the optional `runs[].where_not_read` and
`comparison.trace_compare_not_read` where a record carries them: null beside the document, and beside
a null one of `no_failures`, `not_captured`, `keyed`, `trace_refused`, `tool_too_new` and `schema`
(and `not_asked` for `trace_compare`). `not_captured` joins the reasons: a run with failures of the
setup and no captured steps has nothing for Trace to read. The fixture's uncaptured run is such a run
and says `not_captured`. The harness's reference backend has planted mistakes for both. Two tests
changed (LT10, OT67); none added, removed or renamed.

**Version 1.2.12 (2026-12-10) is contract 1.2 still, with the backend's sentence for a newer Prove
document.** A comparison not read for `tool_too_new` carries a third key in `not_read`, `sentence`: the
Prove installed where the backend ran it, the id it printed, the id the backend reads, that a newer
poisson-labs may read it, and the command that pins Prove back to the version the backend was tested
with. Only the backend knows those two versions, so it builds the sentence and every client prints
it as given; until now each client built its own. With `schema` and `verdict_word`, `not_read` holds
`reason` and `found` alone, as before. An optional key: a client that does not know it ignores it,
and a client given `tool_too_new` with no sentence may still build one. OT37 holds the three keys
and the sentence's parts for `tool_too_new`, and exactly two keys for `schema`. KT9 holds that what a
client shows is the backend's sentence, character for character: the fake's (`fake.too_new_sentence`)
names a Prove and a pin no client has. The fixture is unchanged: its `schema_2` entry says the
reason and the id, and the sentence is the backend's own. `harness/proofs_tool_too_new.py` plants a
backend with no sentence, one whose sentence names no pin, and a client that builds its own. No test
added, removed or renamed.

**Version 1.2.13 (2026-12-10) is contract 1.2 still, with the shapes it adds for the money
paths:** O41 with an API wording model, a plan's hosts and its cap line, O24's month cap, and a
setup file changed after its plan was made. Four tests added, in `tests/test_group_o_1_2.py`; none
changed, removed or renamed.

- **OT125**, O41 with an API wording model (scene `wording_api`): without `ask` no model is called,
  `sentence` is `null` and `offer` is `{model, provider, about_usd}`; with `ask: true` the model is
  called once and its answer kept, and asked again, with or without `ask`, the answer comes back
  `kept` with no call; the `mcp` client gets the tool's lines alone, `sentence` and `offer` `null`,
  and its `ask` calls no model. The calls are read from the new loader member `wording_calls()`.
- **OT126**, a plan's `hosts` (scene `tool_hosts`: a tool host whose address carries a credential
  and a query, and one on this machine over plain http, added after the model host and accepted):
  every row in the setup file's order as `{name, url, for}`, the address with no credential and no
  query; the cap line "The cap counts model calls; your agent's own tool hosts are not counted." on
  such a plan and on no plan without a tool host; and (scene `plain_http_host`) O10's problem line
  for a plain-http row to another machine, with a plan on that file not ready, `setup_invalid`.
  A replay plan's `hosts: []` is not tested: no test of the package makes a replay plan.
- **OT127**, O24 from `action` with `month_cap_usd`: below the plan's cap, or `"0"`, answers 409
  `refused`, `over_month_cap`, and makes no job; equal starts; and a second plan of the same system
  and commit started while the first runs answers 409 `refused`, `running`.
- **OT128**, O24 on a ready plan whose `poisson.toml` changed after it was made answers 409
  `refused`, `setup_changed`, with the lab's sentence for it, and makes no job.

The harness's reference backend answers all four, and `harness/proofs_money_paths.py` plants seven
mistakes, each failing its test. `tools/build_scenes_1_2.py` writes the three scenes.

**Version 1.2.14 (2026-12-10) is contract 1.2 still, with one optional key on O37.** `compare_not_read`
follows `compare` and says why it is null, `{reason, found}`: `not_asked` when no `max_mde_hr` was
asked for, `trace_refused` when Trace was asked to compare the one scenario asked (`scenario`) and gave
no comparison; `null` beside Trace's document. Until now a client could not tell the two, and said
Trace was not asked when it had been. One test changed (OT105: the key, its place and its value with
and without the ratio; the fixture has no scenario Trace refuses, so `trace_refused` is held by the
lab's own tests); none added, removed or renamed. The fake and the harness's reference backend answer
it, and `harness/proofs_compare_not_read.py` plants two mistakes OT105 fails.

**Version 1.2.15 (2026-12-11) is contract 1.2 still, with no test changed.** Two rows of the
harness's planted checks, FT18 and FT23 under the plant `sweep_cap_from_setup_file`, said the setup's
cap is read from `poisson.toml`'s `[sweep] cap_usd`; the plant has read `[cap] usd` since 1.1.7, and
the rows now say so. A setup file that holds its cap only in `[sweep] cap_usd`, an older form, has
no cap: a backend plans it as having none and asks for `[cap] usd`.

**Version 1.2.16 (2026-12-12) is contract 1.2 still, with no test changed.** The catalogue's third
column, the parts of the contract each row checks, and `Entry.listed`, the part that lists each
test, named those parts by section number. They now name each part in plain words, one name per
part, the same in every row, and `catalogue.PARTS` lists the 125 names in the contract's order; a
call or flag a row checks follows its part's name in parentheses. The four harness checks that
compare these values hold what they held before, on the new names.

**Version 1.2.17 (2026-12-13) is contract 1.2 still, with no test changed.** The fixture's Trace
documents, `trace/where/<run>.json` and `trace/compare/<comparison>.json`, are made again by
`tools/build_trace.py` with poisson-trace 0.5.0 and poisson-prove 0.7.1, the versions the lab is
now tested with. Two values moved: each document's `prove.version`, now 0.7.1, and the
comparison's `failure_taxonomy_diff.taxonomy_sha256`, which Trace 0.5.0 computes differently for
the same failure rules (`same_rules` is still true). `harness/test_real_trace.py` holds the kept
documents to a fresh run of the real tools, byte for byte.

**Version 1.2.18 (2026-12-14) is contract 1.2 still, with no test changed.** The fixture's Trace
documents are made again by `tools/build_trace.py` with poisson-trace 0.5.1 and poisson-prove
0.7.1, the versions the lab is now tested with. Trace 0.5.1 writes one key more in each, `trace`
with its own `version` (0.5.1), after `prove`; no other key or value moved.

**Version 1.2.19 (2026-12-16) is contract 1.2 still, with no test changed.** The fixture's Trace
documents are made again by `tools/build_trace.py` with poisson-trace 0.5.2 and poisson-prove
0.7.2, the versions the lab is now tested with. Two values moved in each, `prove.version` (0.7.2)
and `trace.version` (0.5.2); no other key or value moved.

**Version 1.2.20 (2026-12-17) is contract 1.2 still, with no test changed.** The fixture's Trace
documents are made again by `tools/build_trace.py` with poisson-trace 0.5.2 and poisson-prove
0.7.3, the versions the lab is now tested with. One value moved in each, `prove.version` (0.7.3);
no other key or value moved.

**Version 1.3.0 (2026-12-22) is contract 1.3.** The package sends `X-Poisson-Contract: 1.3`. 1.3
gives a shape to the calls a client makes at a cloud address to sign in, find its project, set the
four switches and store a result (C1, C2, C20, C22.1, C22.3, C25 to C27), lists ten more (C28 to
C37), and adds to three calls a local server answers already.

- **Added, 28:** OT129 (`GET /health` is `ok` or 503), OT130 (a record's `pr`), OT131 (what a
  backend with no checkout serves), OT132 (a job names its record), OT133 (`GET /keys?system=`),
  OT134 (what a consent line in a record is), OT135 (a record asked for through its system); LT17 (the calls made only at a cloud address are
  not served at home); and FT117 to FT136: signing in and out, `GET /whoami` for each kind of
  caller, the calls only a session makes, the project and the switch a send needs, a held id sent
  with other bytes, a machine's token, a deleted record.
- **Split, 8:** FT6, FT14, FT47, FT76, FT78, FT100, FT103 and FT116 are each an `a`, on the calls
  1.3 gives a shape, and a `b`, which keeps the old name's other half and runs where the calls it
  names are served. FT14b, FT47b, FT48 and FT78b wait for a later minor.
- **Restated:** the rows that say "(restated at 1.3: …)". Most ask for a project and its switch
  first, since a send with neither is refused, or for a session, where a token no longer makes the
  call. OT1, OT3 and OT7 list the calls 1.3 adds. OT72 and OT74 hold their rule on whatever
  creating call the backend serves.
- **New in the package:** `cloud.py`, the stand-in cloud; `calls.AT_A_CLOUD_ADDRESS`; the files of
  `fixture_1_3/`; what a loader offers beyond the five, each named in [LOADER.md](LOADER.md),
  "Added at 1.3". What a test had to read into the contract is in [GAPS.md](GAPS.md), section E.
- **The harness:** the stand-in cloud is held to the tests of the calls it answers, with
  every one of those tests failing on a mistake planted for it (`harness/proofs_cloud.py`).

**Version 1.3.1 (2026-12-23) is contract 1.3 still, with no test changed.** The fixture's Trace
documents are made again by `tools/build_trace.py` with poisson-trace 0.5.3 and poisson-prove
0.7.4, the versions the lab is now tested with. Two values moved in each, `prove.version` (0.7.4)
and `trace.version` (0.5.3); no other key or value moved.

**Version 1.3.2 (2026-12-23) is contract 1.3 still, with no test changed.** The fixture's Trace
documents are made again by `tools/build_trace.py` with poisson-trace 0.6.0 and poisson-prove
0.7.4, the versions the lab is now tested with. One value moved in each, `trace.version` (0.6.0);
no other key or value moved.

**Version 1.3.3 (2026-12-24) is contract 1.3 still, with no test changed.** The fixture's Trace
documents are made again by `tools/build_trace.py` with poisson-trace 0.6.1 and poisson-prove
0.7.4, the versions the lab is now tested with. `trace.version` moved in each (0.6.1), and the
command under `next` gained `--max-mde-hr 1.5` or `--max-mde 0.2` at its end in two of the
three; no other key or value moved.

**Version 1.3.4 (2026-12-25) is contract 1.3 still, with five tests changed.** None is added,
removed or renamed.

- **Changed, 5:** OT74, OT94, FT103a and FT130 let a creating call sent again with its key answer
  the status its first call had, or 200; the replay header, the same record and no second one are
  held as before. OT8 asks for at least one answer of each call `GET /contract` says is served and
  its sweep has a request for, on every backend, and still for more than 100 where there is a
  checkout.
- **The client in `wire.py`** reads an answer sent before the whole body was taken, such as a 413.
- **The stand-in cloud** (`cloud.py`) remembers a sign-in's used value for five minutes from its
  use, whatever was left of the code's life: polled again in that time, both tokens are ended, and
  after it the answer is `expired`. With `tls` it can serve a certificate for the names a test
  gives (`names`), and says where that certificate is (`certificate`).
- **New in the package:** `proxy.py`, a stand-in for the proxy a person's own network may ask for.

**Version 1.3.5 (2026-12-25) is contract 1.3 still, with no test changed.** The two stand-ins, the
fake backend (`fake.py`) and the reference backend the tests are proved on
(`harness/proof_backend.py`), give every run five optional keys that say what it measured: `tree`,
`setup_sha256`, `pinned_date`, `repos` and `repeats`. Each is `null` where it is not known, as on
every run of the fixture. A run the reference backend makes says all but `repos`, which is `null`.

**Version 1.3.6 (2026-12-25) is contract 1.3 still, with no test changed.** The fixture's Trace
documents are made again by `tools/build_trace.py` with poisson-trace 0.6.2 and poisson-prove
0.7.4, the versions the lab is now tested with. `trace.version` moved in each (0.6.2), and Trace
words the first two sentences of `cannot_say` anew: a run *failed* where it said *died*, and what
a capped run is. No other key or value moved.

**Version 1.3.7 (2026-12-26) is contract 1.3 still, with the clients' tests of signing in and sending,
and one token at a sign-in.**

- **Added, 12:** KT17 to KT21, KT23 to KT25 and KT27 to KT30. They run against the stand-in cloud, on a
  machine the client's driver makes ([CLIENTS.md](CLIENTS.md), "Signing in and sending"). KT22 and KT26,
  which are of an MCP server that sends, are not written: no client has one.
- **Restated, 3:** KT2 also holds that a call made only at a cloud address is never sent home. KT4's
  "signed in" is holding a token for that address. KT6 holds that nothing is sent for a downstream
  answer, where until now the receipt alone was; it keeps its name.
- **The stand-in cloud** can answer a call before its body is read, and then close or hang up
  (`before_the_body`), as a server that refuses a large record does.
- **The harness:** `proof_sender.py`, a throwaway client that signs in and sends, and
  `proofs_sending.py`, the mistakes planted in it. `proof_client.py` sends nothing for a downstream
  answer.

One token at a sign-in: C26 names `mcp_token` as before, and it is null.

- **Restated, 5, and none renamed:** FT118 holds that C26 gives one token and a null `mcp_token`, and
  that the token answers under `cli` and `chat` for 30 days. FT119 holds that a second poll ends it.
  FT121 holds that it answers under no other client word. FT122 holds that signing out ends it and
  leaves the same member's other sign-in alone. FT124 asks each session-only call with a member's
  token, a machine's and a bad one.
- **No longer held, since no such token is given:** that the MCP server's token is refused under `cli`
  and `chat`, that signing out with it leaves the terminal's, and that it makes no session-only call.
- **The stand-in cloud** gives one token. `Cloud(second_token=True)` gives a second as well, for a
  client's test that looks for it where it must not be.

**Version 1.3.8 (2026-12-26) is contract 1.3 still, with fourteen more calls in the table.** No test
is added, removed or renamed.

- **New calls, 9:** a system's task sets and the runs of them. C39 lists a system's sets, adds a
  ready-made one and gives one. C40 adds a run, lists a set's runs, gives one, and gives two side by
  side. C41 is the published format of what is sent of a run, in two forms. A signed-in person's
  session alone makes C39 and C40. C41 needs no token, no session and neither client header, as O46.
- **Calls the table lacked, 5:** `GET /notices` (C38), `GET /installs` (C35), and `GET /exports`,
  `GET /exports/{export}/parts/{n}` and `GET /deletions` (C36).
- **`calls.py`** says two things more of a call: `session`, that a signed-in person's session makes it
  and no token does, and `headers`, that it needs the two client headers. `SESSION_ONLY` gains C38,
  C39 and C40.
- **Changed, 5:** OT3, LT17 and FT128 hold the longer list. OT5 asks five more paths outside it.
  FT124 makes C38, C39 and C40 with a token, where they are served. FT128 also asks both forms of
  C41, where served, with neither client header.
- **A backend that takes this version** lists the fourteen calls in its `GET /contract`, each `served`
  true or false. The feature word `task_runs` is listed where C39 and C40 are served, and by no other
  backend.
- **New in the package:** `task_summary.py`, with one worked example of the summary a run is sent as.
- **The harness:** six mistakes planted in a backend, one or more for each of LT17, FT124 and FT128
  (`harness/proofs_cloud.py`).

**Version 1.3.9 (2026-12-26) is contract 1.3 still, with one field added to the tests' list of what a
result record may hold:** `runs[].agent_version`, the digest of the agent version that ran, or `null`.
The contract has named the field since 1.2, and the list did not. No test's own text changed; three
things read the list:

- **OT67** allows the field in a record. A record without it passes as before.
- **OT89** asks that `/results/format` name it, as it asks of every field on the list. A backend whose
  format does not name it fails.
- **The stand-in cloud** (`cloud.py`) takes a record that holds it, and names it in its own format. It
  refused one until now.

**Version 1.3.10 (2026-12-29) is contract 1.3 still, with no test changed.** The fixture's Trace
documents are made again by `tools/build_trace.py` with poisson-trace 0.7.0 and poisson-prove 0.7.6,
the versions the lab is now tested with. Two values moved in each, `prove.version` (0.7.6) and
`trace.version` (0.7.0). No other key or value moved.

**Version 1.3.11 (2026-12-30) is contract 1.3 still, with two more calls in the table.** No test is
added, removed or renamed.

- **New calls, 2:** `DELETE /systems/{system}/task-sets/{set}` (C39) deletes a task set, and
  `DELETE /systems/{system}/task-runs/{run}` (C40) deletes one run. A signed-in person's session alone
  makes them, at a cloud address. They take no body, no query field and no `Idempotency-Key`.
- **`served` is said of each call, never of an id.** A backend may serve the other calls of C39 and C40
  and not these two. OT3 holds each call of 1.3's ids by its method and path, where it held the id.
  FT124 makes the calls the backend says it serves, where it made every call of an id with one served.
  LT17 and FT128 were by call already, and hold the longer list.
- **OT5** no longer asks `DELETE /systems/{system}`, which is a call of C36, or
  `DELETE /systems/{system}/task-runs/no-such-run`, which is now one of C40: a backend that serves a
  session's call answers a token on it 403 `not_allowed`, not 404. It asks `DELETE /no-such-call` and
  `DELETE /systems/{system}/no-such-part` in their place. The harness holds that no path OT5 asks is a
  call of the table.
- **FT6b** asks for a record's preview (O43) only where the backend says it serves O43. A backend that
  serves it and gives one tenant's record to another still fails.
- **OT46 and OT105** ask O37 with a `max_mde_hr` of `1.5` and of `1.7`, where they asked with `0.8`. The
  ratio is a decimal above 1: a ratio of 1 is no change, and the lab's local server refuses one at or under
  it. OT105 holds that Trace is given the ratio asked for, so it does not ask with `1.5`, the example in
  Trace's own help.
- **A backend that takes this version** lists the two calls in its `GET /contract`, each `served` true or
  false. A backend with no checkout runs no Trace and changes nothing for the ratio: no test asks it with one.
- **The harness:** a stand-in cloud that reads back what it holds, so FT6b runs there, and twenty rows
  of planted mistakes and of backends that must pass (`harness/proofs_cloud.py`).

**Version 1.3.12 (2026-12-31) is contract 1.3 still, with no test changed.** The fixture's Trace
documents are made again by `tools/build_trace.py` with poisson-trace 0.7.1 and poisson-prove 0.7.7,
the versions the lab is now tested with. Two values moved in each, `prove.version` (0.7.7) and
`trace.version` (0.7.1). No other key or value moved.

**Version 1.3.13 (2027-01-01) is contract 1.3 still, with no test changed.** The fixture's Trace
documents are made again by `tools/build_trace.py` with poisson-trace 0.8.0 and poisson-prove 0.7.7,
the versions the lab is now tested with. In both `where` documents `trace.version` alone moved. In the
`compare` document the verdict is the same, *too small to tell*, and what it rests on moved: Trace
0.8.0 decides a comparison that found no difference by the range of the per-step failure rate.
FIXTURE.md lists each key.
