# The fixture folder

The contract names it: "A folder of the tools' files: a Prove store with a baseline
and 12 comparisons, one of which ends `worse`, one whose `diff` document says `/2`, one
whose verdict word is outside the eight and one that is a model swap; Trace's `where/1`
and `compare/1` documents; a repo with a `poisson.toml`, a map, a git history and a
`.poisson/lab/registration.json`; a run with captured steps, spans and text; a ledger,
caps and prices; and planted markers for a key, a prompt, an output and a path."

The source is `src/poisson_contract_tests/fixture/`, written by
`tools/build_fixture.py`. For each test the plugin builds one complete folder from it
(`fixture.build(scene, dest)`) and hands that folder to the loader. Every name, number
and sentence in it is made up. The example system is `cs-agents`.

## What a built folder holds

| Path | What | Stands for |
|---|---|---|
| `fixture.json` | the manifest, `poisson.contract_fixture/1`: the clock, the install, every record's name, the markers, the scenes | |
| `install` | the backend's install id | the install file |
| `repo/` | the system's folder: `poisson.toml` (a `poisson.setup/2` file that both poisson-graph 0.1.0 and the open harness's loader accept, 1.1.7: `[system] id` and `name`, a `[depends.<part>]` table for each of the four parts with the library's own keys, eight `[[scenarios]]` tables each with its `input`, and the tables the harness's loader requires, which the library does not read), the agent's two files, `.env` holding the key marker, `.poisson/lab/registration.json`, and a git history of six commits at fixed times | the developer's checkout |
| `second/` | a folder with a setup file (`[system] id` and `name` are `cs-returns`, and so is its agent's table and its parts' repo, as the library asks) that is not yet a system | what O8 registers |
| `prove/runs.json` | `poisson-prove.runs/1` as Prove 0.5.0 prints it (since 1.2.8): the smoke run, the baseline, twelve arms, each entry Prove's eleven keys | `prove runs --json` |
| `prove/sweep.json` | `poisson-prove.sweep/1`, verdict `plan`, as Prove prints a dry run (since 1.2.8): `run_id`, `run_name`, `plan` (`rollouts` 12, `cells` 4, `replicates` 3), Prove's `cost` object (`compute_usd` 0.0, `agent_usd_per_rollout` 0.04, `agent_usd` 0.48, `agent_basis`, `total_usd` 0.48, `cap_usd` 5.0, the `compare` plan's cap), `design_mde` and `design_paired`. A plan's `estimate_usd` is `cost.total_usd`, so every plan made from this document estimates $0.48 (OT20, OT25) | `prove sweep --dry-run --json` |
| `prove/baseline.json` | Prove's finished sweep for the baseline, `poisson-prove.sweep/1`, verdict `done` (since 1.2.8): the plan and `cost` (`total_usd` 0.48), `status`, `rows` and the tally, `outcomes`, and `baseline.by_event.<event>` for `resolved`, `wrong_refund` and `escalated`, each with its `kind` and one cell a scenario (`config_hash`, `config`, `n`, `n_events`, `rate`, `mde_rise`, `mde_fall` and their notes), counted from the baseline's own rows | `prove sweep --json` |
| `prove/comparisons/<name>/diff.json` | twelve `diff` documents in Prove's own layout (since 1.2.2): the top level in Prove's order, a panel for each of `resolved`, `wrong_refund` and `escalated` with Prove's nineteen keys, each cell with Prove's forty-seven, the cells in ascending `config_hash`. 9 ends `worse`; 10 says `poisson-prove.diff/2`; 11's word is `better`, outside the eight; 12 is the model swap | `prove diff --json` |
| `prove/comparisons/<name>/check.json` | `poisson-prove.check/1` for each, in Prove 0.5.0's own layout (since 1.2.3): the gate's head, then the comparison's `diff` body | `prove check --json` |
| `trace/where/<run>.json` | `poisson-trace.where/1` for the two captured runs, as real poisson-trace prints it for the fixture's rows (since 1.2.5; 0.5.2 since 1.2.19), `declared` and the "cannot say" lines included, with the planted underscore keys after Trace's own | `poisson-trace where --event … --json --by step` |
| `trace/timings/<run>.json` | since 1.2.2: Trace's `timings` for the two captured runs in the named form, every conversation asked, each with its steps and `parents` | `where --timings-of` |
| `trace/compare/<comparison>.json` | `poisson-trace.compare/1` for the model swap, as real poisson-trace prints it (since 1.2.5; 0.5.2 since 1.2.19), both sides' `steps` on one axis, with the planted underscore keys after Trace's own | `poisson-trace compare --event … --json --by step --max-mde-hr 1.5` |
| `capture/<run>/rows.json` | each conversation: scenario, replicate, seed, outcome, the step it ended at, tools called, the deciding rule, the error's type name, cost; for a captured run its steps, spans and text. The baseline and every arm has one | the runtime's capture |
| `upstream/system_map.json`, `declared.json` | `poisson.system_map/1` and `declared` as poisson-graph 0.1.0 printed them for this fixture's own `repo/`: 15 nodes (the agent, three services, three tools, eight scenarios), each with the library's own keys. A part's files are its node's `repo` and `paths`; `declared` is `{<node id>: ["repo:path:line"]}` | the change library |
| `upstream/downstream/<case>.json` | the `poisson.downstream/1` envelope the library printed for each request in the manifest, asked of this fixture's own built `base` folder, byte for byte as `to_json` gave it, on one line | the downstream command |
| `ledger.jsonl`, `caps.toml`, `prices.toml` | ledger lines `{ts, project, trigger, run, cost_usd}`; the tenant's, the setup's and each trigger's cap; the price table | Local Product's layout |
| `audits/<trigger>.jsonl` | in the `ci_refused` scene only: audit rows a full backend files as found, one a line. `audits/ci.jsonl` holds one pull-request check the cap refused: `{ts, project, trigger, pr, refused, sentence, estimate_usd, remaining_usd, cap_usd}` | a refusal the control plane made before the test began |
| `script/upstream.json` | how the loader's $0 stand-in for the model behaves, per scenario | |
| `script/wording.json` | what the stand-in wording model says in the two wording scenes | |
| `result.zip` | a result file for O42 | |

## The clock

`fixture.json` gives `clock.now`, `2026-11-16T12:00:00Z`. A backend's clock starts
there. Every time in the fixture is placed against it: the git history's commits are
counted over the 30 days before it, the setup was accepted two days before it, and the
ledger's lines are in its calendar month, November 2026 in UTC, **but one**: `gw-cron-old`,
of 2026-10-27, a line of the month before. Spend and the ledger's whole total count the
month, so that line is in no spend and no
total. It is $25.00, large enough that a backend that counts every line answers FT18 and
FT23 otherwise. `fixture.json` states the month under `money.month`.

## The planted markers

`fixture.json`, `markers`. A test fails when one turns up where it must not.

| Marker | Planted in |
|---|---|
| `key` | the model key's variable, `repo/.env`, the keychain stand-in, the key file under the scratch home |
| `names_key` | the tool-name key's variable |
| `prompt` | `capture/*/rows.json`, `content.prompts` |
| `output` | `capture/*/rows.json`, `content.outputs` and `content.error_message` |
| `path` | inside one output of each captured row |

## Records and their names

The manifest names every record, and a loader files each under that name.

- System: `cs-agents`. Project: `cs-agents`.
- **A project's name is a slug:** `^[a-z0-9]+(-[a-z0-9]+)*$`, wherever the contract means a project's name (contract 1.1 final). Every project name here follows it: `cs-agents`, `cs-returns` (the folder `second/`, and what C22.3 is sent), and `other-project` (two ledger lines of a project that is not the fixture's). The harness holds it for every scene (`test_every_project_name_the_tests_use_is_a_slug`). The names that do not follow it are the seven FT100 sends to C22.3 (`cs-Returns`, `cs returns`, `-cs-returns`, `cs-returns-`, `cs--returns`, `cs_returns` and `CS Returns`, as a person would type it), each to see it refused as `invalid_name`.
- **A project and its system have ids of their own:** a `prj_` id and a `sys_` id, and the system names its project in `project`, `{id, name}`, on O6 and O7 (contract 1.1 final; FT47). A loader that makes both from one name makes two ids, never one. On the local server, which has no projects, `project` is `null` (LT15).
- Runs: `cs-agents-smoke-1`, `cs-agents-base-1`, `cs-agents-arm-1` to `-12`. The baseline and `cs-agents-arm-12` have captured steps, spans and text. `cs-agents-arm-1` to `-11` have rows and no capture, so every comparison's result record has rows on both sides. The smoke run has no rows.
- Steps: `greet`, `find_order`, `policy_check`, `refund`, `confirm`. No step is named as a tool is (`lookup_order`, `check_policy`, `issue_refund`, `update_address`): a step's name leaves in a result record, and under `tool_names: keyed` a tool's name must not (OT87).
- Comparisons: `cs-agents-compare-1` to `-12`, oldest first, each the baseline against its arm. A run read from the fixture has `started: null`.
- Seeds: three per scenario. On `order-status` the two sides of comparison 12 share seeds 101 and 102; 103 ran only before and 104 only after.

## Scenes

A test that needs the fixture in another state names a scene. The plugin lays the
scene's files over the base and sets its flags; the loader is handed the built folder
and reads `fixture.json`'s `scene` and `scenes.<name>.flags` for what no file can carry.

| Scene | What differs |
|---|---|
| `base` | nothing |
| `setup_pending` | `repo/agent/tools.py` and `repo/agent/app.py` changed since the setup was accepted: two pending changes that alter the graph, one citation-only change |
| `no_key` | the model key is set nowhere: its variable is not in `environ`, and the loader plants none in the keychain stand-in or the key file (flag `key: false`). `repo/.env` holds the key's value only inside a commented-out line, so the value is where the backend reads and is still not a key (OT26) |
| `not_git` | the system's folder is not a git checkout (flag `git: false`) |
| `partial_clone` | the system's folder is a partial clone |
| `layer_not_own` | `repo/.poisson/upstream/` holds a file that is not the layer's |
| `unknown_checkout` | the registration's `here` is `null` |
| `wording_faithful`, `wording_unfaithful`, `wording_adds_number`, `wording_adds_word` | a stand-in wording model (flag `wording`: `faithful`, or the name of the entry of `script/wording.json` whose `appends` it adds to the tool's sentence: a number and a verdict word, a number alone, a verdict word alone) |
| `no_change_cap`, `tenant_smaller`, `bound_cap`, `bound_trigger_cap`, `nothing_left`, `no_cron_cap`, `cron_over_cap` | `caps.toml`. Where a scene changes the setup's cap (`tenant_smaller`, `bound_cap`), it lays a `repo/poisson.toml` with the same `[cap] usd` (until 1.1.7, `[sweep] cap_usd`) and a registration holding that file's digest, and the file is committed as it stands (the scene's `committed` list): "the setup's cap" is one cap, whichever file a backend reads it from |
| `ci_refused` | nothing is left of the `ci` cap, and `audits/ci.jsonl` plants one check the cap refused (FT61) |
| `lease_lapse` | `ledger.jsonl` has a line for `ca-quiet` twelve hours after the clock's start |

## The money, for the runner's tests

Ledger lines are planted for gateway runs that do not exist yet: `ca-ref-whole`,
`ca-spoiled`, `ca-lost`, `ca-unended`. A test registers one by that name (C21.3) and its
lines count from that moment. The tests work out every expected amount
from `caps.toml` and `ledger.jsonl` in decimal; no amount is written into a test.
`Fixture.ledger_total()` is the month's total: every line timed within the clock's calendar
month, whatever its project, trigger or run.

## The script for $0 runs

`script/upstream.json` says how the loader's stand-in for the model behaves, for each
scenario. `sc-flaky` and `sc-flaky-2` fail every third conversation for a reason that is not
the agent's, by turns a rate limit and a network failure, counted over the job's
conversations in the order they start; a failed one is not tried again. The `flaky` plan
runs both, so a job of it has two failures or more (OT34). `sc-costly` (since 1.2.2) is marked
`through_gateway`: on a backend that puts a gateway in front of a job's model calls, as the
lab's local server does, each of its conversations sends its one call through that
gateway to the loader's stand-in provider, which answers at the scenario's `cost_usd` and
calls no model, so the gateway's own tally reaches the `reaches_cap` plan's cap (OT31, OT110).
It does so only in a sweep whose every scenario is so marked (the `reaches_cap` plan's
`sc-costly` alone). A sweep of the setup's whole list, as a `smoke` plan's is, runs as it did
before 1.2.2: three of `sc-costly`'s conversations at 0.50 would reach a smoke plan's cap of
1.00, and the lab's own tests run `smoke` to `done` under that cap (`tests/f0_server`,
`tests/f14_team`).

## The client's folder

`src/poisson_contract_tests/client_fixture/` is a second, much smaller folder, in the layout of the
change attribution client's own tests, for the loader checks of the client's way in (LOADER.md,
"The client's way in"). No contract test reads it, and `fixture.json` does not name it. It holds
`install`, `caps.toml` (a tenant cap of $500.00, a setup cap of $200.00, a change cap of $23.00, a
lease term of 12 hours), `alerts.toml`, `prices.toml`, `ledger.jsonl` (two lines of other runs,
$4.00 in all), `repo/poisson.toml` (the project `cs-agents`), `change/settings.json` and
`change/clones.json`. Its clock is `2026-11-20T15:04:05Z`. `client_folder.build` writes another
folder for other caps; nothing in a scene of the fixture above changes it. It is edited by hand.

## Changed at 1.1.2

`prove/sweep.json` gained the `cost` object. Every `poisson.toml` (`repo/`, `second/`, and the
two scenes that lay their own) gained `[system] name`, equal to its `id`: poisson-graph's
run-layer writer refuses a setup without one, so OT65 could not pass. The setup's digest moved with it, in `fixture.json`
(`system.setup_sha256`) and in each `registration.json` that holds it. Nothing else changed, and
no scene's flag or name.

## Changed at 1.1.4

**The map, `declared` and the six downstream envelopes are the change library's own documents.**
Until now they were made up, in a shape poisson-graph does not print: a part's files under
`declared.parts.<name>.files`, nodes `{id, name, kind, repo, tools}`, edges `{from, to, kind}`,
scenarios `{id, reaches}`, and an envelope with a top-level `as_of` and a walk of names. A backend
that passed on them read keys no real answer holds, and in real use gave every part
`commits: null`.

`tools/build_upstream.py` makes them. The library refuses the fixture's own `repo/poisson.toml`
(it is the lab's made-up setup file: `[[scenarios]] is not a list of tables`), so the script
builds a small real system of the same name in a temporary folder: the fixture repo's files at
the same paths, its six commits at the same times, a setup file the library accepts
(`tools/upstream/setup.toml`) declaring the same four parts at the same paths, a checkout for
`cs-policies`, and 48 made-up recorded runs. It asks the fixture's six questions with the inputs
the lab's own layer gives the library, and keeps what `to_json` printed in `tools/upstream/`.
`build_fixture.py` copies those files and stays standard library only.

What moved with it:

- **The agent's part is named `cs-agents`,** not `support-agent`: the library's rule is that the
  agent's table is named as the system is. `fixture.json`'s `system.parts` is keyed by the four
  declared parts' names (`cs-agents`, `orders-api`, `policy-store`, `notifier`), and each gained
  `node` (its node's id in the map), `repo` and `paths` beside `files` and `commits`.
- **A node's id is `<kind>:<name>`** (`service:orders-api`), and a tool and a scenario are nodes
  of their own. O18's per-node objects are one for every node, by that id.
- **`node_kind`'s request asks `change_kind: "code_deploy"`,** one of the library's kinds; `code`
  is not one.
- **The working-tree envelope was printed for a commit of the small real system.** The request
  keeps the baseline's commit, which no repo holds (the fixture's runs state a made-up commit).
- **The fake backend and the harness's throwaway backend** answer O18 for every node of the map.
- **Three tests read the library's keys:** OT83 (every node has an object, and a node of no repo
  has `commits: null`), OT61 (`asked.as_of`) and KT6 (the citations under `declared` and each
  edge's `cited`). `harness/proofs_real_documents.py` plants a mistake for each.

**Not changed, and still made up:** `repo/poisson.toml` and every scene's. The lab's setup
checks and proposals (OT55 to OT58) are worded on that file, and its `[depends.<part>] files`
keys are not the library's (`paths`, with `kind`, `version_from` and `cited`). **Mended in 1.1.5, below.**

## Changed at 1.1.5

**`repo/poisson.toml` is a setup file the change library accepts,** and so is each scene's own
and `second/`'s. It was the last made-up input. poisson-graph 0.1.0, run at $0, reads three things of a setup file and
nothing else: `[system] name`; `[depends]`, a table whose every value is a table; and
`scenarios`, a list of tables each with an `id`. What it refused in the old file, and what the
file holds now:

| The old file | The library said | The file now |
|---|---|---|
| `[scenarios]` with `ids = [...]` | `[[scenarios]] is not a list of tables` | eight `[[scenarios]]` tables, each `id = "<name>"`, in the old order |
| `[depends]` with `repos = [...]` | `[depends.repos]: it is not a table` | no such key: a repo is named by the tables that are in it |
| `[depends.orders-api]` and `[depends.policy-store]` with `repo` and `files` | `the kind is not one of: agent, service, ...`; with a kind, `files, read and key belong beside a version that setup reads`; a service `must carry` `cited` and `version_from` | `kind = "service"`, `repo`, `paths` (the same files), `version_from = "git"`, `deploys = "branch"`, `cited`; `orders-api` also `tools`, the three tools the recorded runs call |
| no table for the agent | with one of another name, `the agent's table is not named as the system is`; with none, `a service must serve a tool or be an end of at least one edge` | `[depends.cs-agents]`, `kind = "agent"`, `paths = ["agent/app.py"]`, `calls` naming the three services |
| no table for `notifier` | nothing (1.1.4's map had it from the mirror system) | `[depends.notifier]`, a service in `cs-policies`, with no path |

Every other table (`[system]`, `[entry]`, `[model]`, `[capture]`, `[outcomes]`, `[[rules]]`,
`[sweep]`, `[cloud]`) is as it was, byte for byte. The files, their paths, the four parts' names
and the six commits' times are as they were. The setup's digest moved, in `fixture.json` and in
each `registration.json` that holds it.

**The map, `declared` and the six envelopes are what the library prints for the fixture
itself.** `tools/build_upstream.py` builds the `base` scene with the package's own builder, the
folder every test is handed, and asks the six questions there with the inputs the lab's own
layer gives the library. The mirror system and `tools/upstream/setup.toml` are gone. What that
moved in the documents:

- **Commits are the fixture repo's own** (`asked.since`, `base`, `head`, `compared_from`).
- **The recorded runs are the fixture's own:** the library's writer makes the run layer from
  the capture rows, 156 conversations over the four measured scenarios, where the mirror had
  48 made-up ones.
- **`orders-api` is cited at `agent/tools.py:4`,** a line the `setup_pending` scene does not
  move; the mirror cited line 21, which is the line the scene moves in a `[[rules]]` comment.
- **`cs-policies` is known and is not a checkout:** the registration names its folder and the
  fixture has none there, so the working-tree answer says `not_a_checkout` of it.
- **The pull-request question is `base: "main~1"`, `head: "HEAD"`.** The fixture's history is
  one branch, so `main` to `HEAD` is nothing; the mirror had a branch of its own for this. The
  request in the manifest changed with it.
- **The working-tree envelope was printed for the fixture repo's tip five days before the
  clock.** The request keeps the baseline's stated commit, which no repo holds; that is still
  made up (the fixture's runs state it).

**The built repo's index is refreshed.** `fixture.build` writes each file again after its
commits, which left the index's record of the files' times stale by chance of the clock; a
reader that asks git without refreshing the index, as the change library does, then saw
unchanged files as changed on some builds and not on others. The builder now ends with
`git status`. A file a scene lays over the base is still changed in the working tree.

**One test changed, none added, removed or renamed:** OT55 looks for the tables as the library
names them. The harness's throwaway backend proposes its two pending changes as tables in the
library's form. `harness/test_real_setup.py` (new) asks the real library, where it is
installed: it accepts every setup file of the fixture; the manifest's parts are the file's
tables; the kept documents are what it prints for a freshly built folder, byte for byte; and
the file the throwaway backend writes on an accept is still one it accepts.

## Changed at 1.1.7

**`repo/poisson.toml` is a file the open harness's loader accepts as well as the change
library,** and so is each scene's own and `second/`'s. The loader is demo-stack's, taken into
the lab with a few edits: it accepts and ignores `[cloud]` and any `[depends]` table, and reads
every other table as demo-stack does. What the loader refused in the 1.1.5 file, and
what the file holds now:

| The 1.1.5 file | The file now |
|---|---|
| no `schema` | `schema = "poisson.setup/2"` |
| the cap under `[sweep]`: `cap_usd = "60.00"` | `[cap] usd = 60.00`, as typed; `[sweep]` holds `target_id`, `t_unit`, `horizon` and `replicates` |
| `[entry] kind = "function"`, `target = "agent/app.py:answer"`, `input_kind = "message"`, `result_kind = "reply"` | `kind = "call"`, `target = "agent.app:answer"` (a symbol, the same function), `input_kind = "dict"`, `result_kind = "dict"` (`answer` takes a message object and returns a dict) |
| `[model] key_env` | no such key: the key's variable is the `env` of the `[[hosts]]` row for the client's provider |
| `[capture] instrument = "openai"` | `instrument = ["openai"]` |
| no `[[hosts]]` | one row, `openai`: the provider's documented address and key header, `env = "CS_AGENTS_MODEL_KEY"` |
| `[outcomes] failure = "wrong_refund"`, `default = "escalated"` | `failure = ["wrong_refund", "escalated"]`: the loader asks that the default be an outcome |
| `[[rules]]`, `when = "tool:issue_refund and not tool:check_policy"` | `[[rule]]`, `when = "tool_not_called"`, `value = "check_policy"`, `scenarios = ["refund-simple", "refund-partial"]`: no rule kind joins two conditions; in the two refund scenarios the agent refunds, so a run that never checked the policy is the wrong refund |
| `[[rules]]`, `when = "reply.closed"` | `[[rule]]`, `when = "result_path_equals"`, `path = "closed"`, `value = true` |
| `[sweep] t_unit = "tool_calls"` | `t_unit = "calls"` |
| each `[[scenarios]]` table an `id` alone | each also has its `input`, a table (made up) |
| no `[axes]` | `[axes.scenario]`, the eight ids in the file's order |

Kept: every `[depends.<part>]` table and `[cloud]`, byte for byte; the four parts' names
(`cs-agents` among them); the scenario ids and their order; each citation comment, on the line
of the key it cited (`# agent/tools.py:21`, which the `setup_pending` scene moves, is on the
first rule's `when`); the rules' order (the capture rows' `rule` index); the repo's files, their
paths and the six commits' times. The setup's digest moved, in `fixture.json` and each
`registration.json`.

**The change library still accepts every setup file, and four of its six envelopes, the map and
`declared` are byte for byte as in 1.1.5.** The setup file is in the repo's first commit, so
every commit id moved with it: `pull_request.json` (`asked.base`, `head`, `merge_bases`) and
`working_tree.json` (`asked.since`, `compared_from`), and each envelope's `id`, which is made
from them, were printed again; so was the working-tree request in the manifest. Nothing else in
either moved. `tools/build_upstream.py` reads the entry's file from the module (`agent.app` is
`agent/app.py`). Printed the same on Python 3.11, 3.12 and 3.13.

**The local loader's stand-in Prove** (`tests/contract/standins/prove_cli.py`, beside the local
server's loader) stops no sweep for cost, as real Prove does not: no
`stopped_by: "max_cost"`, no exit 3. Its scenario ids are the setup file's `[[scenarios]]`
tables'.

## Added at 1.2 (1.2.0)

Contract 1.2's tests need documents and scenes the base fixture does not hold. They live in
`src/poisson_contract_tests/fixture_1_2/`, beside `fixture/` and never in it: `tools/build_fixture.py`
writes `fixture/` whole, so what 1.2 adds is kept apart from it. `fixture.build` lays
`fixture_1_2/files/` over every built folder, lays a 1.2 scene's own files from
`fixture_1_2/scenes/<scene>/`, applies a scene's `appends` (text added at the end of a file, after the
git history is made, so the file is left changed in the working tree) and `json_appends` (an item added
to a list of a JSON file), and merges each `fixture_1_2/<name>.json` into the built `fixture.json`: its
`scenes` beside the base's (marked `added`), its `manifest` under `added.<name>`, and its `wording` lines
into `script/wording.json`. `Fixture.added` reads them. Nothing of the base changed.

| File | What | Tests |
|---|---|---|
| `scenes.json` | the scenes below, the `plain` lines of the wording script, and `added.scenes` | OT70, OT97 to OT119 |
| `files/bare-agent/` | a folder with an agent's file and no `poisson.toml` | OT100, OT117 |
| `results.json`, `files/results/with-text.zip`, `no-text.zip` | two `poisson.result_file/1` files of comparisons 31 and 32, made from the model swap; one holds text | OT114, FT110 to FT112 |
| `fixes.json`, `files/new_calls/fixes/` | eleven fix records with Trace's `fix-check/2` documents (the tenth a `/1`), the eleventh a fix job's recording with one tape damaged, and the `pins` block O51 is asked for | OT120, OT122, OT72 |
| `experiments.json` | three experiments over the fixture's own `diff/1` documents of comparisons 3, 7 and 11 (11's word outside the eight) | OT121 |
| `production.json`, `files/new_calls/production/` | two trace exports for the `otel` reader: one with two conversations that did not resolve and planted customer text and an e-mail address, one that all resolved | OT123, OT115, OT72 |
| `versions.json` | two agent versions with their identities and digests, the runs that name them, the tag `v1`, one board, and the most tags (10) | OT124 |

| Scene | What differs |
|---|---|
| `wording_plain` | a stand-in wording model that says "The verdict is higher.": no number, the document's own verdict word (OT70) |
| `wording_plain_adds_word`, `wording_plain_adds_number` | the same sentence with a verdict word the document does not hold, or a number, each alone (OT70) |
| `span_ids_long` | the model swap's arm stores its first row's root span id at 100 characters, and another id holding a tab (OT111) |
| `one_scenario` | the model swap's arm holds rows of `refund-simple` alone, and the flag `scenario_filter: false` says Prove has no scenario filter (OT99) |
| `setup_unaccepted` | a line added to `repo/poisson.toml` after it was accepted (OT113) |
| `setup_invalid` | an unclosed table added to `repo/poisson.toml` (OT113) |
| `foreign_run` | Prove's `runs` document holds a run no plan of the lab made, with no cost (OT118) |
| `schema_other` | the `schema_2` comparison's `diff` document says `acme.diff/2`, an id of no family a backend reads, where the base's says Prove's `diff/2`: not read for `schema`, not `tool_too_new` (OT37, OT109; since 1.2.9) |
| `wording_api` | the plain wording model as an API model, flag `wording_model` `{model: gpt-4.1-mini, provider: openai}`, called only when O41 is asked (OT125; since 1.2.13) |
| `tool_hosts` | two tool hosts after the setup file's `openai` row, `orders-api` at an address with a credential and a query and `notify-local` over plain http to `127.0.0.1`, committed and accepted; `added.scenes.tool_hosts` is the `hosts` a plan answers (OT126; since 1.2.13) |
| `plain_http_host` | a `[[hosts]]` row `orders-api` over plain http to `orders.example.invalid`, added to `repo/poisson.toml` (OT126; since 1.2.13) |

`tools/build_scenes_1_2.py` writes `scenes.json` and the scenes' files from the base fixture, and
`tools/build_fixture_1_2.py` the result files; both are standard library only and deterministic. The
families' records and files (`fixes.json`, `experiments.json`, `production.json`, `versions.json`,
`files/new_calls/`) are edited by hand. Run them after `tools/build_fixture.py` changes the capture rows, Prove's documents or
the model swap.

**Over 1.1.7's base.** 1.2.0 carries 1.1.7's setup files (above). Both scripts were run again over the rewritten setup files and wrote the same files,
byte for byte: no 1.2 scene, result file or family record holds the setup file's text, a commit id or
an envelope id that 1.1.7 moved. The `setup_unaccepted` and `setup_invalid` scenes add their lines at
the end of the `poisson.setup/2` file.

**Left for 1.2.2.** The base fixture's `diff/1` documents in Prove's own layout, and Trace's documents
with `steps`, `timings` and `parents` differing by scenario, came in 1.2.2 (below). Two things stay as
they were: the rows' step names, and the lab dashboard's recorded stand-in.

## Changed at 1.2.2

The fixture work left over from 1.2.0. `tools/build_fixture.py` makes all of it, standard library
only, the same bytes on 3.11, 3.12 and 3.13. Every name, number and sentence is still made up.

- **Prove's `diff/1`, in Prove's own layout** (Prove's `docs/artifact-format.md`, as
  `tests/f5_words/f5_documents.py` writes it): the top level in Prove's order (`dropped_a`,
  `inferred`, `comparison_verdict`, `headline` and the rest), a panel for each of `resolved` (kind
  `success`), `wrong_refund` and `escalated` (kind `failure`) with Prove's nineteen keys
  (`n_safer`, `n_worse`, `n_higher`, `n_lower`, `max_mde_unchanged`, …), and each cell with
  Prove's forty-seven (`n_a`, `events_a`, `verdict`, `q`, `mde_rise`, …), the cells in ascending
  `config_hash`. Each side of a cell is the three conversations a scenario has in the rows. The
  counts agree with the comparison's word: `safer` moves one scenario, `worse` two, `trade` one
  each way, `higher`, `lower` and `mixed` are on an event with no declared kind (Prove's
  kindless words), and `no significant change` and `too small to tell` move none, the second at
  a wider limit. The fourth scenario of every panel has no room to rise (`mde: null`, note
  `no room`). `verdict`, `sentence` and `schema` are as before (10 says `/2`; 11's word is
  `better`), and `check.json` is unchanged. The fixture's own keys `runs` and `versions`, which
  Prove's `diff/1` has not, are gone; nothing read them. The lab's words layer now finds its
  lines in them: the verdict line, a line for each scenario that moved and the limit
  (`tests/f6_read/test_f6r_fixture.py::test_f6_111_row_1_the_moved_scenarios_their_counts_and_the_limit`).
- **Trace's documents, in Trace's layout** (as Trace at commit `7ce655c` writes them), worked out from the fixture's own rows: `where/1` for each captured run with its
  `run` header, `curve`, `at`, `causes` and `steps` (a step is a leaf span in start order,
  counted from 1; `died_by` and `labels` per step); `trace/timings/<run>.json`, the run's
  `timings` in the named form with every conversation asked, each item's steps and its
  `parents`; and `compare/1` for the model swap with both sides' `steps` on one axis and its
  `comparison` block. The steps differ by conversation as the rows do. The planted underscore
  keys and the `cannot_say` lines stay beside the public keys (KT13, OT46, OT82), and the
  manifest's `trace.public_keys` gains `steps`, `timings` and `parents`.
- **The script** marks `sc-costly` `through_gateway` (above, and LOADER.md "1.2.2").
- **The 1.2 additions made from these files were made again:** the two result files of
  `fixture_1_2/` hold the model swap's `diff/1`, so `tools/build_fixture_1_2.py` wrote them anew;
  `tools/build_scenes_1_2.py` wrote the same bytes.
- **LT11's mends** are written down in LOADER.md ("LT11's two mends", and the `written` row now
  names contract 1.2's registration files).
- **The rows' step names stay `greet`, `find_order`, `policy_check`, `refund`, `confirm`.** Named as
  the map's tools (`lookup_order`, `check_policy`, `issue_refund`), a map node's "N ended here" would
  count the rows that ended at it. But OT87 holds that no step of the fixture is named as a tool: a
  step's name leaves in a result record, and under `tool_names: keyed` a tool's name must not. Both
  cannot hold until the contract says whether `keyed` must also key a step that is named as a tool;
  that is left to the contract's next version. Until then the map's `ended_here` is 0 on every node
  of the fixture.
- **The lab dashboard's recorded stand-in is not re-recorded in this version.** It was recorded
  before the server's contract 1.2 answers (O37 carries `compare` only when asked with
  `max_mde_hr`) and before Prove's own `diff/1` (a scenario's badge now reads Prove's cell word), so
  a re-record over this fixture changes what `tests/f0_dashboard` sees.
- **Two tests restated, each keeping its number and name:** FT59's last
  check walks outside a tool's document, as its sentence says (Prove's own cells each carry a
  `verdict`); and the harness's `test_no_step_is_named_as_a_tool_and_every_arm_has_rows` reads the
  steps' `labels` and `died_by` of Trace's `where/1`, where it read the old layout's `at`.

## Changed at 1.2.3

The stored `check/1` documents had a layout of the fixture's own
(`verdict` the comparison's word, `fail_on` a list, `failed`, `exit_code`, `runs`) and no `passed`,
which the lab reads (its GitHub check, and the MCP `verdict` tool's `check`).

- **Each `check.json` is Prove 0.5.0's `check/1`**, made by `tools/build_fixture.py`'s `check_of` from
  the comparison's own `diff.json` as Prove makes it (`poisson_prove/core/_ops.py` `check`,
  `diff.py` `MultiDiffResult.check`): `schema`, `verdict` (`passed` or `failed`, the gate's word),
  `sentence` (each event's counts, `fail on …`, the failing conditions, the method), `passed`,
  `fail_on` (a string), then the `diff` body less `omnibus` and `tree`, and `next: []`. `check_of`
  gives exactly real poisson-prove 0.5.0's `check --json` (values and key order) for four of the
  fixture's comparisons run on its own rows in a throwaway Prove store. The comparison's word is
  in `comparison_verdict`, as Prove puts it.
- **Which gate:** the eight comparisons whose events have a kind gate on `worse`; compare-2
  (`trade`) and compare-9 (`worse`) fail, the other six pass. The four whose events have no kind
  (compare-5 `higher`, 6 `lower`, 7 `mixed`, 12 the model swap's `higher`) cannot be gated on
  `worse` (Prove refuses, and its `next:` offers `--fail-on higher`), so they gate on `higher`:
  5, 7 and 12 fail, 6 passes.
- **Not Prove's real verdicts on the rows:** real Prove 0.5.0 on the fixture's rows, three
  conversations a side, passes all twelve as `too small to tell`; the fixture's words and figures
  stay made up, and each check agrees with its own comparison's `diff`.
- **The 1.2 result files were made again** (`tools/build_fixture_1_2.py`): both hold the model
  swap's `check.json`. No other file of the fixture changed.

## Changed at 1.2.4

The change library is now the
distribution `poisson-graph` (it was poisson-upstream), and this file names it so throughout, its
earlier sections included: a document "poisson-graph 0.1.0 printed" was printed by the same library
under its old name, and `harness/test_real_setup.py` holds that poisson-graph 0.1.0 from PyPI
prints it the same. No document of the fixture changed, and the folders, files and manifest keys
named `upstream` keep their names: other backends' loaders read
them by those names (`LOADER.md`).

## Changed at 1.2.5

The fixture's `where/1` and `compare/1` documents were worked out by `tools/build_fixture.py` and
were not what Trace prints: real `where/1` carries `declared` for a run that declares its steps,
its sentence, bands and causes are computed, and it prints no underscore key.

- **Each is the real tool's document.** `tools/build_trace.py` writes the two captured runs into a
  real Prove store with Prove's own writer (the run's id, name and date; what the system declares:
  its steps, its outcomes, which are failures and which the success; one row a conversation with
  its scenario, seed, replicate, outcome and spans, each leaf span carrying its step's name; no
  text of a conversation), and runs poisson-trace (0.2.0 at 1.2.5, 0.5.2 since 1.2.19) as a backend does:
  `where <run> --event wrong_refund --event escalated --json --by step --store store` for each
  run, and `compare <before> <after>` with the same events and `--max-mde-hr 1.5`. The events are
  the setup file's `[outcomes] failure`; with none named, real Trace exits 2. Each document is
  kept as printed under `tools/trace/`.
- **What the fixture adds:** the planted underscore keys, after Trace's last key (`_timed_out`,
  `_half_step`, `_last_step`, `_reached`, `_how` on `where/1`; `_how`, `_p` on `compare/1`). No
  other key or value differs from what was printed.
- **What moved in the documents:** `where/1` gains `declared`; `sentence`, `curve`, `median_step`,
  `causes` and `bootstrap` are Trace's (the bands are its bootstrap's, 1000 resamples, seed 0);
  `at` is empty, since no `--at` is asked; `next` is Trace's own next command. `compare/1`'s
  `comparison`, `per_cause` and `failure_taxonomy_diff` are Trace's; its verdict is still
  `too small to tell`. The `run` headers and the `steps` counts are the same as before.
- **A conversation with both an outcome and an error type** is stored with its outcome: Prove's
  row holds one or the other, and the fixture's step counts read the outcome.
- **Unchanged:** `trace/timings/<run>.json`, still worked out from the rows with the fixture's own
  config hashes; the capture rows; the manifest (its `trace.public_keys` does not list
  `declared`); the 1.2 result files, which hold no Trace document.
- `harness/test_real_trace.py` holds the fixture's documents to the kept ones, and with
  poisson-trace installed holds the kept ones to a fresh run, byte for byte.

## Changed at 1.2.8

`prove/runs.json`, `prove/sweep.json` and `prove/baseline.json` are in the keys Prove prints, checked
key for key against what poisson-prove 0.5.0 and 0.6.0 print for a real store. Before: a run's entry
held `run_id`, `created_at`, `mode`, `model`, `pinned_date`, `episodes`, `cost_usd`, `status`,
`captured_steps`, `captured_text` and `tally`; the plan held `cells`, `episodes`, `estimate_usd` and
`estimate_source` beside `cost`; the baseline's document had the verdict `ok` with `run`, `episodes`,
`cost_usd` and `cells`. After: the rows of the table above. The scene `foreign_run` appends an entry
of the same eleven keys. `fixture.json` is unchanged: a run's `captured`, `episodes` and `cost_usd`
there are the fixture's own facts about the run, which a backend reads from the run's rows and from
the documents its jobs kept.

## Changed at 1.2.9

The `schema_2` comparison's entry in `fixture.json` is `not_read: {reason: tool_too_new, found:
poisson-prove.diff/2}`, where it was `reason: schema`: its document is Prove's `diff` at a higher
major than a backend reads. Its document is unchanged. The 1.2 scene `schema_other` lays the same
document over it with the id `acme.diff/2`, of no family a backend reads, for the other reason,
`schema`; `added.scenes.schema_other` names that id. `tools/build_fixture.py` and
`tools/build_scenes_1_2.py` write both.

## Changed at 1.2.17

`trace/where/<run>.json` and `trace/compare/<comparison>.json` are what poisson-trace 0.5.0
prints, with poisson-prove 0.7.1, for the same store and the same commands. Each document's
`prove.version` reads 0.7.1, and the comparison's `failure_taxonomy_diff.taxonomy_sha256` (both
sides) is the one Trace 0.5.0 computes; every other key and value is as before.

## Changed at 1.2.18

`trace/where/<run>.json` and `trace/compare/<comparison>.json` are what poisson-trace 0.5.1
prints, with poisson-prove 0.7.1, for the same store and the same commands. Trace 0.5.1 adds one
key to each document, `trace`, holding its own `version` (0.5.1), after `prove`; every other key
and value is as before.

## Changed at 1.2.19

`trace/where/<run>.json` and `trace/compare/<comparison>.json` are what poisson-trace 0.5.2
prints, with poisson-prove 0.7.2, for the same store and the same commands. Two values moved in
each document, `prove.version` (0.7.2) and `trace.version` (0.5.2); every other key and value is
as before.

## Changed at 1.2.20

`trace/where/<run>.json` and `trace/compare/<comparison>.json` are what poisson-trace 0.5.2
prints, with poisson-prove 0.7.3, for the same store and the same commands. One value moved in
each document, `prove.version` (0.7.3); every other key and value is as before.

## Added at 1.3

`fixture_1_3/` is laid over every built folder, as `fixture_1_2/` is, and nothing of `fixture/` moved.

- **`records.json`, `files/records/`** (`added.records.files`: a comparison's name to its
  file): ten of the fixture's comparisons as result records, each the bytes a local server
  would send. A backend with no checkout builds none, so its tests of C1 and C2 send these.
- **The scene `pull_request`**, flag `started_by_pull_request`: one comparison, by name, was started by
  the GitHub action for a pull request, and `pr` holds its eight keys, the title and the merge base
  among them. A loader files the job with that `started`; every other job's `started` stays null.

`tools/build_fixture_1_3.py` writes the folder.

## Changed at 1.3.1

`trace/where/<run>.json` and `trace/compare/<comparison>.json` are what poisson-trace 0.5.3
prints, with poisson-prove 0.7.4, for the same store and the same commands. Two values moved in
each document, `prove.version` (0.7.4) and `trace.version` (0.5.3); every other key and value is
as before.

## Changed at 1.3.2

`trace/where/<run>.json` and `trace/compare/<comparison>.json` are what poisson-trace 0.6.0
prints, with poisson-prove 0.7.4, for the same store and the same commands. One value moved in
each document, `trace.version` (0.6.0); every other key and value is as before.

## Changed at 1.3.3

`trace/where/<run>.json` and `trace/compare/<comparison>.json` are what poisson-trace 0.6.1
prints, with poisson-prove 0.7.4, for the same store and the same commands. `trace.version` moved
in each (0.6.1). The command under `next` gained the smallest change it looks for, at its end, in
two: `--max-mde-hr 1.5` in `trace/where/cs-agents-arm-12.json`, and `--max-mde 0.2` in
`trace/compare/cs-agents-compare-12.json`. Every other key and value is as before.

## Changed at 1.3.6

`trace/where/<run>.json` and `trace/compare/<comparison>.json` are what poisson-trace 0.6.2
prints, with poisson-prove 0.7.4, for the same store and the same commands. `trace.version` moved
in each (0.6.2), and the first two sentences of `cannot_say` are Trace's new wording of them.
Every other key and value is as before.

## Changed at 1.3.10

`trace/where/<run>.json` and `trace/compare/<comparison>.json` are what poisson-trace 0.7.0
prints, with poisson-prove 0.7.6, for the same store and the same commands. Two values moved in
each document, `prove.version` (0.7.6) and `trace.version` (0.7.0); every other key and value is
as before.

## Changed at 1.3.12

`trace/where/<run>.json` and `trace/compare/<comparison>.json` are what poisson-trace 0.7.1
prints, with poisson-prove 0.7.7, for the same store and the same commands. Two values moved in
each document, `prove.version` (0.7.7) and `trace.version` (0.7.1); every other key and value is
as before.

## Changed at 1.3.13

`trace/where/<run>.json` and `trace/compare/<comparison>.json` are what poisson-trace 0.8.0
prints, with poisson-prove 0.7.7, for the same store and the same commands. In both `where`
documents `trace.version` reads 0.8.0 and nothing else moved. In the comparison:

- `comparison.decided_by` is new and reads `range`: Trace 0.8.0 decides a comparison that found no
  difference by the range of the per-step failure rate. `comparison.hazard_ratio_method` and
  `comparison.hazard_ratio_level` (0.95) are new beside it.
- `comparison.hazard_ratio`, `hazard_ratio_lo` and `hazard_ratio_hi` are worked out by that method:
  0.67, from 0.28 to 1.63, where they read 0.63, from 0.23 to 1.76.
- `comparison.mde_hazard_ratio` is 25.94, where it read 4.30, and no longer decides the verdict.
  `per_cause[].mde_hazard_ratio` is null.
- `comparison.guidance.repeats` is 32, where it read 41, and `accepts_at` is null.
- `sentence` says what the range reaches. `verdict` is `too small to tell`, as before.

## Changing it

Edit `tools/build_fixture.py`, run it from `contract-tests/`, and commit the script and
its output together. When the repo's files or history, a setup file, the registration or the
capture rows change, or the change library's printed shape does, the library's documents
change too: with poisson-graph installed, run `tools/build_fixture.py`, then
`tools/build_upstream.py`, then `tools/build_fixture.py` again, and commit `tools/upstream/`
with the rest. `harness/test_real_setup.py` fails while the two disagree.

Trace's `where/1` and `compare/1` are made the same way: when the capture rows, the steps or the
outcomes change, or Trace's printed shape does, with poisson-trace installed run
`tools/build_fixture.py`, then `tools/build_trace.py`, then `tools/build_fixture.py` again, and
commit `tools/trace/` with the rest. `harness/test_real_trace.py` fails while the two disagree.
