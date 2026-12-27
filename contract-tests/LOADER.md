# The loader interface

How a backend plugs in to the shared contract tests. One interface, in
`poisson_contract_tests/loader.py`. The tests talk to the backend over HTTP and through
nothing else; the loader is the backend's own way of getting loaded and started.

The contract says: "Each backend brings its own way of loading the fixture, and hands the
tests one object, `backend`: `address`, `token`, `limits`, `restart()` and
`advance(seconds)`."

## What a backend writes

One object with a name, a kind and a `start` method, anywhere in the backend's own
tests (Local Product's is `tests/contract/local_product.py`):

```python
from pathlib import Path

class Loader:
    name = "local-product"
    kind = "full"            # "local": the lab's local server. "full": a full backend.

    def start(self, fixture: Path, work: Path, environ: dict) -> "Backend":
        ...                  # load the fixture folder, start serving, return the backend

loader = Loader()
```

and passes it by name: `--contract-loader=tests.contract.local_product:loader`, or the
variable `POISSON_CONTRACT_LOADER`.

`start` is called once for every test, with a fixture folder built for that test and an
empty `work` folder. It returns the backend object. After the test the plugin calls
`backend.close()`.

### `start(fixture, work, environ)`

| Argument | What it is |
|---|---|
| `fixture` | A complete fixture folder ([FIXTURE.md](FIXTURE.md)). Read it; never write into it. `fixture.json` is its manifest |
| `work` | An empty folder for this backend alone: its scratch home, its data root, its own copy of the fixture's files |
| `environ` | Variables the backend's process must see beside its own. Their names are the fixture's (`fixture.json`, `environ`): the model key's variable, holding the key marker (left out in the `no_key` scene); the tool-name key's variable; the alert destination's variable, holding a loopback address the test listens on |

What the loader must do, by its own means and by no route under test:

1. **Start the clock at the fixture's instant.** `fixture.json` gives `clock.now`. Every time the backend reads the time, it reads that instant plus the real time since `start` plus what `advance` added.
2. **Copy the fixture's files under `work`, keeping their relative paths,** and register the system's folder (`repo/`) as the system `cs-agents`, with its setup as found and the registration it holds.
3. **File the tools' documents as found.** The files under `prove/`, `trace/` and `upstream/` stand for what the tools print. File them, or put a stand-in in place of the tool's command that prints them. No test needs a tool to run. A record is filed under the name the manifest gives it, so derived ids are the same on every run. The `/2` comparison and the comparison with a word outside the eight are filed as found. **The change library's stand-in records what it was asked:** for every O19, the command line the backend built for the downstream command goes into `tool_commands()` (below), whatever the stand-in then prints. **Prove's store sits outside `root`:** Prove writes to its own store whenever it runs, and a store kept inside the system's folder, or anywhere under `root`, puts Prove's own writes where LT11 and OT65 read them as the backend's. Keep it in a folder of the loader's own beside `root`, with the stand-in tools.
4. **File the rows** of `capture/`, with their steps, spans and text.
5. **Put the ledger, caps and prices in place** from `ledger.jsonl`, `caps.toml` and `prices.toml`. Where the folder holds `audits/<trigger>.jsonl` (the `ci_refused` scene), file each row of it in that trigger's audit as found (a full backend; the local server has no audits).
6. **Plant the key marker** where a key could be found: the variable in `environ`, the repo's `.env` (already in the folder), the keychain stand-in, and the key file under the scratch home.
7. **Spend at $0.** A run that spends goes to the loader's own stand-in for the model, which follows `script/upstream.json`. No key, no model call. In the four wording scenes the stand-in wording model follows `script/wording.json`, by the scene's `wording` flag (`faithful`, or the name of an entry whose `appends` it adds to the tool's sentence); in every other scene there is no wording model.
8. **Run from another folder.** The backend's working directory is not inside the system's folder (OT62).

Two things contract 1.1 final asks of a backend that a loader meets on the way. Neither is a member of the interface. **A loader that waits for its service by asking `GET /health` sends `X-Poisson-Client` and `X-Poisson-Contract`:** without either the call answers 400 (OT7). **The system a loader registers carries `project`:** on a full backend `{id, name}` of the project of that name, with a `prj_` id of its own (FT47); on the local server `null` (LT15).

## The backend object

### The contract's five (required)

| Name | What it is | Read by |
|---|---|---|
| `address` | the base address every path of the contract is under, ending `/api/v1` | every test |
| `token` | a token that holds every scope | every test |
| `limits` | `{"tenants": n or None, "tokens": n or None, "checkout": True or False}`, the same as `GET /contract`'s `limits`; `checkout` since 1.3, read as `True` when left out | the starred tests' skips, and which open tests run |
| `restart()` | stop serving and serve again over the same files, at the same address, with the same token and the clock where it stood | OT13, FT33, FT55 |
| `advance(seconds)` | move the backend's clock forward | OT24, FT32, FT51, FT52, and the 60-second codes |

and `close()`, to stop it.

**`limits` and the skips.** A starred test needs more than one tenant or token: OT23
and FT124 need two tokens, FT6a and FT6b two tenants and two tokens. The plugin reads `GET /contract`'s
`limits`, checks the loader's `limits` say the same, and skips a starred test whose need
is more than a limit, with the limit as the reason: `skipped: tokens is 1`. `None` is
read as no stated limit, so the test runs. A loader never names a test.

**`advance` is the loader's own.** No shipped build has a call that sets the time.
Local Product patches the one function its service reads the time through.

### Beyond the five (needed by the tests named)

Some tests hold a thing no HTTP answer can show: that a file did not change, that the
server tried no connection, that Prove was run without a flag. The contract names these
tests and gives the `backend` object no way to see them, so the interface adds these.
A backend that lacks one fails the tests that read it, with a message naming it. None
is skipped.

| Name | What it is | Read by |
|---|---|---|
| `root` | the folder the backend reads and writes: its copy of the fixture's files, at the fixture's relative paths, and every file of its own. A "nothing was written" test reads every file there that is the fixture's or lies in one of the fixture's folders, so a new file is seen | OT54, OT55, OT56, OT65, FT67, FT70, FT92, FT93, LT9, LT11, LT14, and every test that makes the scripted session of every open call (O8 and O42 take a folder under it): the sweeps of group O, OT72, LT5, LT8, LT13 |
| `tokens` | more tokens, where the limits allow: `without_approve`, `other_tenant`, `person`; since 1.3 also `machine` and `send_only`, on a backend that serves C1 | OT23, FT6a, FT6b, OT10, OT73; FT123, FT124, FT127, FT131 |
| `outbound()` | every host the server process tried to connect to since `start`, each by the name the server asked for, not the address it resolved to | LT8 |
| `reach(host, port)` | has the server process try one connection to a loopback port the test listens on, so the test sees `outbound()` record it | LT8 |
| `files_touched()` | every file the server process opened since `start`. A loader that puts stand-ins in place of the tools leaves out the files of its own stand-ins' folder: their commands, their log and a stand-in store are the loader's, not the server's | LT9, LT11 |
| `written` | the kinds of file the local server writes, each with glob patterns relative to `root`: `token`, `install`, `plans`, `jobs`, `registration`, `run_layer`, and since 1.2 `pins`, `production`, `imports`, `tags`. Narrow patterns: one that takes a file no local server writes fails LT11. One of `registration`'s patterns ends `.poisson/lab/registration.json`; the kind may list more, for the other files a server keeps as its record of a system (contract 1.2's list: in the system's `.poisson/lab/`, `registration.json`, `skipped.json`, `consent.jsonl`, `basis.json` and `accepted.toml`, `demo.json` once the keyless demo writes it, and the folder's ignore file; and the server's own pointer to a system's folder, `<home>/systems/<slug>.json`). A loader lists the files its server writes today and no more. Every `run_layer` pattern holds `.poisson/upstream/`. `root` may be the work folder itself: everything under it is then inside the root (LT11's two mends, below) | LT11 |
| `pages` | the address of every dashboard page. A page's address takes the one-time code as `?code=` | LT10, LT12 |
| `tool_commands()` | every command line the backend ran a tool with since `start`. The change library's downstream command is among them, one for each O19, as the stand-in recorded it, in one of the two forms below | FT75, OT61, OT62, LT14 |
| `wording_calls()` | every call the backend made of its wording model since `start`, one item each (since 1.2.13) | OT125 |
| `unhealthy()` | makes a part the backend needs stop answering, from now until `close` (since 1.3; every loader gives it) | OT129 |
| `session(role)` | a signed-in member's session, `(cookie, member id)`, for `admin`, `member` or `viewer` (since 1.3; every loader gives it) | LT17, and the tests of a session-only call |
| `fail_after(n)` | every run from now on breaks off, by a failure of the tool's own, once it has kept `n` conversations; `None` ends that (since 1.3) | OT132 |
| `project(system_id, name, send, tenant)`, `approve(user_code, member)`, `delete_record(id)` | for a backend that serves the calls made at a cloud address (since 1.3; below) | the tests of C1, C2 and C25 |
| `later` | the steps of later minors this backend serves already (since 1.3) | FT14b, FT47b, FT48, FT78b |

**The downstream command's record.** The change library is called as a function or run as a
command, so its record in `tool_commands()` takes either form, and the tests read both:

- **as a command line:** the tool's word, `downstream`, then the words poisson-graph's own command takes (0.1.0), each value an argument of its own or the end of one: `["poisson-graph", "downstream", "--file", "<full path>", "--as-of", "<the accept time>", "--here", "cs-agents", "--repo", "cs-policies=<its folder>", "--core-changed-at", "<an instant>"]`. The ask is a node's name with `--kind`; `--file PATH` and `--path REPO:PATH`; `--working-tree` with `--since`; or `--pr` with `--base`, `--head` and `--in`. `poisson_contract_tests.fake.downstream_words` writes the ask's words for a question. Until 1.2.6 this line showed options the tool does not take (`--home`, and in the fake and the harness `--ask`, `--accepted-at`, `--node`, `--change-kind`);
- **as a call** (the local loader's, `tests/contract/local_server.py` in the lab): the tool's word `poisson-graph`, the word `downstream`, `ask=<the ask's class>`, one `ask.<field>=<value>` for each field of the ask in the order of their names, then one `<input>=<value>` for each input of `poisson_graph.downstream.downstream`. A time is written in UTC as the contract writes it; `None` is `null`; a mapping is JSON; a tuple is written as Python writes a list, so a file is `ask.paths=['<full path>']`.

A test asks only whether a value was passed: a name or an instant anywhere inside an argument; a file's full path as an argument, as the end of one after `=` or `:`, or as a quoted item inside one; and "not the relative path as sent" as an argument, the value of a `name=value`, or a quoted item.

## The client's way in

The change attribution client (demo-stack's HTTP client, `door-a`) has 86 tests
that run against any backend that serves the runner calls. They reach a backend through a loader
of another shape, added beside `start`: **a function of a fixture folder and a scratch folder
that returns the backend object, with `plant` and `close`.**

```python
def load(fixture: Path, scratch: Path) -> "ClientBackend":
    ...          # load the folder into a fresh data root under `scratch`, serve, return the backend
```

A backend brings it beside `start`, over one core (Local Product's `tests/contract/local_product.py`
has both). The client's tests are pointed at it with `DOOR_KIT_BACKEND=package.module:function`, and
run unchanged. A backend that brings only `start` runs every contract test as before.

Its names in `loader.py`: `CLIENT_FILES`, `CLIENT_CLOCK`, `ClientBackend`, `ClientLoad`,
`resolve_function`, `check_client_backend`. Its option: `--contract-client-loader`
(`POISSON_CONTRACT_CLIENT_LOADER`). Its fixture of the plugin: `client_load`. Its modules:
`client_folder.py`, `client_fixture/`, `loader_checks/`.

### The folder

It is the client's own layout, not this package's `fixture/`. Eight files (`loader.CLIENT_FILES`):

| Path | What |
|---|---|
| `install` | the backend's install id |
| `caps.toml` | `[tenant] cap_usd`, `[setup] sweep_cap_usd`, `[triggers.change] cap_usd` and `lease_hours`. Money as text. A cap left out is not set |
| `alerts.toml` | `on_triggers`, the trigger kinds the project sends a message for |
| `prices.toml` | `[models."<name>"]`, each with `input_usd` and `output_usd` |
| `ledger.jsonl` | one line a gateway call, in the gateway's own format: `{ts, run, model, cost_usd}` |
| `repo/poisson.toml` | `[system] name`: the name of the one project |
| `change/settings.json` | C22.7's settings: its twenty-two fields and `sources` |
| `change/clones.json` | C22.8's clones, each `{id, repo, watch_from}` |

**Other caps are other folders.** The client's tests never ask a backend to change a cap. For
another change cap, tenant cap or setup cap, another lease term, another alert setting, further
ledger lines or another project name, they make another folder and load it. Nothing is kept from
one load to the next.

### What the function does

By its own means and by no route under test, as `start` does:

1. **Reads the folder as given, into a fresh data root under `scratch`.** It never writes into the
   folder. `scratch` is not empty: the client's tests make the folder at `scratch/fixture`.
2. **Registers the project** under the name `repo/poisson.toml` gives. The tests send that name
   exactly as it stands, so it must be the project's name as the contract means it: a slug,
   `^[a-z0-9]+(-[a-z0-9]+)*$`.
3. **Writes C22.7's settings and C22.8's clones** from `change/`, and puts the caps, the alert
   setting, the prices and the ledger in place.
4. **Starts the clock at `2026-11-20T15:04:05Z`** (`loader.CLIENT_CLOCK`): the folder states no
   instant, and this is the one the client's own stand-in starts at (GAPS.md A17). Every line of
   the folder's ledger is in that calendar month.

### The object it returns

| Name | What it is |
|---|---|
| `address`, `token`, `limits`, `restart()`, `advance(seconds)` | the contract's five, as above. The token is accepted from the `runner` client. `limits` holds `tenants` and `tokens` |
| `plant(gateway_run=, cost_usd=, seconds_ago=0)` | writes one ledger line for that gateway run, in the gateway's own format, as a gateway would have written it, timed `seconds_ago` before the backend's clock. It goes to the backend's data under `scratch`, never into the folder. The line counts for a run once C21.3 has registered the gateway run |
| `close()` | stops the service and frees its port. It leaves the scratch folder in place |

Nothing beyond the five (`root`, `tokens`, `outbound()` and the rest) is asked of it: the client's
tests talk HTTP and use these seven.

### Checking it

`poisson_contract_tests.loader_checks` holds a way in to what the client's tests use of it. They
are a loader's checks, not contract tests: none is in the catalogue, none is in a group, and
`--pyargs poisson_contract_tests.tests` never runs them.

```bash
pytest --pyargs poisson_contract_tests.loader_checks --contract-client-loader=my_backend.contract:load
```

| Check | It holds that |
|---|---|
| `the_way_in_hands_over_what_the_clients_tests_use` | the object has the five, `plant` and `close`; `limits` equals `GET /contract`'s; the token is the runner's |
| `the_folder_loaded_is_the_one_served` | C21.7 answers the folder's project name, settings and clones; another folder's name is another project |
| `other_caps_are_other_folders` | no change cap, a small one, a tenant cap nearly used and a further ledger line each answer C21.1 as that folder says |
| `nothing_is_kept_between_loads_and_the_folder_is_never_written` | the folder is byte for byte as it was; a second load of it starts whole |
| `plant_writes_one_ledger_line_for_the_gateway_run` | each `plant` counts once: for a registered run against the change cap and the tenant's, for another against the tenant's alone |
| `plant_is_timed_seconds_ago_and_advance_moves_the_clock` | the clock starts at the client's instant; a lease past its term holds while its planted line is 10 minutes old, and has lapsed when it is 31 |
| `restart_serves_the_same_data_at_the_same_address` | the address, the token, a held lease and a planted line are as before |
| `close_stops_the_service_and_leaves_the_scratch_folder` | nothing listens afterwards; the scratch folder is still there |

A check that needs a runner call is not run until `GET /contract` says the call is served, and
says which call it waits on. `client_folder.build(dest, change_cap=, tenant_cap=, sweep_cap=,
lease_hours=, alerts=, ledger=, project=)` makes a folder, as the client's own `make_fixture` does.

## Which groups run

| `kind` | Groups |
|---|---|
| `local` | O and L |
| `full` | O and F |

`--contract-groups=O,F` picks by hand. Each group is also a marker: `-m group_o`,
`-m group_l`, `-m group_f`, `-m group_k`.

A group F test for a cloud call is not run against a backend until that backend's
`GET /contract` lists the call with `served: true`. The reason is
reported: `not run: GET /contract does not say C21.1 is served here yet`.

A test of an open call 1.2 adds (O47 to O67) waits the same way, on that call's `served`.

OT46 waits on Trace (since 1.2): it is not run while `GET /contract`'s
`tools_waiting` names `poisson-trace.where/1` or `poisson-trace.compare/1`, and says
`not run: GET /contract's `tools_waiting` names poisson-trace.where/1`. Until 1.2 it waited on
`tools` naming both.

On a full backend the group O tests also hold every C22 call `GET /contract` says is
served (OT4, OT6, OT7, OT9, OT12, OT14 and, for the lists, OT15 to OT18).

## LT11's two mends

Made in 1.1.3, with no version note of their own, and recorded under 1.1.5. LT11's number,
name and catalogue row are as they were.

1. **One `registration` pattern must name the registration file, where every one had to.** The
   local server keeps four more files in that kind (`skipped.json`, `consent.jsonl`, the
   `.poisson/lab/` ignore file, and its pointer to a system's folder). Each pattern is still held
   narrow: one wide enough to take a file no local server writes fails, as before. Every
   `run_layer` pattern must still hold `.poisson/upstream/`.
2. **A root that is the work folder itself holds everything under it.** LT11 took every file as
   written outside the root when `root` was the loader's work folder and not a folder inside it.

With them came a third thing, the loader's and not the test's: `files_touched()` leaves out the
files of a loader's own stand-ins' folder, so LT11 does not read a stand-in tool's files as the
server's.

## Changes by version

### 1.1.1, additions only

No member was renamed or removed. `reach` is new. `tool_commands()` and `outbound()` say more
about what they hold: the change library's downstream command is among `tool_commands()`, one for
each O19, and `outbound()` names each host as the server asked for it. `fixture.json` gained
scenes, and a loader that reads a scene's flags by name needs the new ones (FIXTURE.md).

### 1.1.2, additions only

The client's way in (above), beside `start(fixture, work, environ)`. Nothing else was renamed,
removed or changed: `start`, the five and every member beyond the five are as they were.

### 1.1.5, words only

The rows of `files_touched()` and `written` now say what LT11 has held since its two mends
(above, "LT11's two mends"). Until 1.1.5 they still described every registration pattern as ending
`.poisson/lab/registration.json`, and did not say that `files_touched()` leaves out a loader's own
stand-ins. Nothing of the interface changed.

### 1.1.6, words only

The `written` row names two more files the local server keeps beside a system's registration:
`.poisson/lab/basis.json`, each decision key's evidence digest as last accepted, and
`.poisson/lab/accepted.toml`, the setup file as last accepted. Both are of the `registration` kind;
LT11 holds them as it holds the kind's other files. Nothing of the interface changed, and no test.

### 1.1.7: the setup file for the open harness, and the cap stop

The contract is the same; no test added, removed or renamed; nothing of the interface above
changed.

1. **The fixture's setup files** (`repo/poisson.toml`, the `bound_cap` and `tenant_smaller`
   scenes' own, `second/poisson.toml`) are `poisson.setup/2` files that the open harness's loader
   accepts as well as the change library: `schema`, `[cap] usd`, `[[hosts]]`, `[axes.scenario]`,
   `[[rule]]`, `[entry] kind = "call"` with a symbol, `[outcomes] failure` a list, each scenario
   with its `input`; `[depends]` and `[cloud]` as they were (FIXTURE.md, "Changed at 1.1.7"). A
   backend that reads the cap, the key's variable, the event `check` is asked about or the entry's
   file from the older keys (`[sweep] cap_usd`, `[model] key_env`, `[outcomes] failure` as one
   word, `[entry] target` as a path) must read them from these.
2. **The local loader's stand-in Prove** (`tests/contract/standins/prove_cli.py`) stops no sweep
   for cost, as real Prove does not: no run stops at `--max-cost`, no document carries
   `stopped_by: "max_cost"`, no exit 3. The cap stop is the backend's own (on the local server,
   the lab's gateway, which interrupts Prove: exit 130). Its scenario ids are the setup file's
   `[[scenarios]]` tables'; which a sweep runs, the ids on its command line or quoted in a file it
   names (a job's run spec); none, the setup's first.
3. **Tests restated, each keeping its number and what it holds:**
   `harness/test_harness.py::test_a_money_scenes_setup_file_says_what_its_caps_say` (the scene's
   cap is `[cap] usd`, was `[sweep] cap_usd`);
   `tests/f0_server/test_f0_server_fixes.py::test_fix_8_the_old_form_is_a_problem_and_names_no_scenario`
   and `::test_fix_8_a_file_with_no_scenarios_has_no_problem_and_no_scenario` (their helper takes
   out a scenario table with all its keys);
   `tests/f9_setup/test_f9_agent.py::test_f9_34_an_accepted_file_and_the_fixtures_file_are_not_unaccepted`
   (the `[sweep] cap_usd` branch held by a file of its own, the fixture's file now holding
   `[cap] usd`);
   `tests/f0_server/test_f0_setup_files.py::test_a_plan_reads_its_cap_from_cap_usd` and
   `::test_a_cap_usd_that_is_no_amount_is_a_problem` (their helper takes out the `[cap]` table
   already there before it writes its own); `::test_sweep_cap_usd_still_counts_as_the_cap` (the
   fallback is held by a file whose cap is `[sweep] cap_usd` with no `[cap]` table, put through
   O12; it read the fixture's own file, which no longer gives the cap that way);
   `tests/f10_checks/test_f10_setup.py::test_pr_4_with_no_cap_in_the_setup_file_an_empty_answer_ends_setup`
   (`f10_support.checkout_for_setup(cap=False)` takes out `[cap] usd`);
   `tests/f10_checks/test_f10_run.py::test_pr_32_a_pull_request_that_edits_a_declared_scenario_file_gets_setup_changed`
   (its pattern takes each `[[scenarios]]` table with all its lines);
   `tests/f14_team/test_f14_deploy.py::test_tc1_question_8_offers_the_model_hosts_the_key_names_point_to`
   (`f14_support.checkout(key_env=...)` sets the `[[hosts]]` row's `env`). The harness's throwaway
   full backend's planted mistake `sweep_cap_from_setup_file` reads `[cap] usd`.
4. **The order of a plan's refusals with the harness's loader.** A server that puts the loader's
   refusal after its own problems and its not-accepted check keeps a file nobody has accepted yet
   (its cap empty) `setup_unaccepted`, and turns it `setup_invalid` only once accepted.

### Changed at 1.2 (1.2.0), additions only

Contract 1.2 asks these of a loader. No member was renamed or removed, and the client's way in is
unchanged.

- **`written` lists ten kinds** (LT11, amended): 1.0's six and `pins`, `production`, `imports` and `tags`, each with narrow patterns, as before. A loader of the six fails LT11 until it lists the four.
- **`tool_commands()` holds Trace's commands too:** the command line of every `where` and `compare` the backend runs, so OT105 sees the ratio `max_mde_hr` passed and OT106 each `timings_of` value.
- **The 1.2 additions are in every built folder.** `fixture.build` lays `fixture_1_2/files/` over the base (a folder with no setup file, `bare-agent/`; the two result files under `results/`; the families' documents under `new_calls/`) and merges `fixture_1_2/*.json` into `fixture.json`: their scenes beside the base's, and each block under `added.<name>` (FIXTURE.md, "Added at 1.2"). A loader that copies the folder whole needs nothing more for OT97 to OT114, OT117 to OT119.
- **Two scene flags, and a list in the wording script.** `scenario_filter: false` (scene `one_scenario`): the loader's stand-in Prove gives no dry-run document when a plan names scenarios, as a Prove with no scenario filter (OT99). The `wording` flag may name an entry of `script/wording.json` that is a list: the stand-in wording model says it as given (scenes `wording_plain`, `wording_plain_adds_word`, `wording_plain_adds_number`; OT70). The local loader takes a list since 1.2.0.
- **A loader's stand-in Trace reads `--scenario NAME`** (since 1.2.10, OT99). Where a backend runs Trace through stand-ins, the stand-in takes the option on `where` and `compare` as Trace 0.3.0 and later do, reads the run's rows for the name, and prints its stored document with Trace's `scenario` key added: `{name, rows, run_rows}` right after `run` on `where`, `{name, a: {rows, run_rows}, b: {rows, run_rows}}` right after `runs` on `compare`. The fixture keeps no Trace document per scenario, so every other figure of what the stand-in prints is the whole run's; OT99 reads the `scenario` key and the backend's own `steps`, and no other figure of that document. The local loader's stand-in does this since 1.2.10.
- **Prove's `runs` document may hold a run the manifest does not name** (scene `foreign_run`): the loader's stand-in Prove lists it as Prove would, so the backend finds a run no plan of the lab made (OT118).
- **The families of O47 to O67, filed as found, where a backend serves them** (OT120 to OT124; until `GET /contract` says a call is served its test is not run). From `added`: `fixes` (eleven fix records with their Trace documents, oldest first, the tenth a `fix-check/1`; the eleventh filed as a fix job holding the recording under `new_calls/fixes/`, one tape of it damaged), `experiments` (three records over the fixture's own `diff/1` documents), the `pins` block of `fixes` (the scenarios and seeds O51 is asked for), `production` (two exports the loader's stand-in Trace `import` reads, one with two conversations that did not resolve and planted customer text), `versions` (two agent versions with their identities and digests, the runs that name them, the tag `v1` and one board).
- **A full backend's C22.15 reads the result file from base64 text** in the bundle's `result_file` (GAPS.md D27). Nothing else of a full loader changes.

### 1.2.2: a stand-in provider behind the gateway, Prove's own `diff/1`, Trace's own documents

The contract is the same, 1.2; nothing of the interface above changed, and no member was added.

1. **A stand-in model provider behind the backend's gateway.** The script's `sc-costly` is marked
   `through_gateway` (FIXTURE.md, "The script for $0 runs"). Where a backend puts a gateway in
   front of a job's model calls (the lab's local server does), the loader's stand-in Prove
   sends each such conversation's one call through it, in a sweep whose every scenario is so
   marked (a sweep of the setup's whole list, a `smoke` plan's, runs as before), on the
   gateway's own wire: the episode opened, the `agent` call, the episode closed. The gateway
   forwards the call to the address of the setup's `[[hosts]]` row, which no test may reach; the
   local loader carries that address to a loopback stand-in provider of its own
   (`tests/contract/standins/provider.py`), which answers with a `usage` the gateway prices at the
   scenario's `cost_usd`. The gateway's tally reaches the plan's cap, the gateway stops the job,
   and the shared OT31 and OT110 pass through the local loader. Prove still stops no sweep for
   cost (1.1.7). No model is called and no key read; the provider keeps no header. `outbound()`
   records the row's host by the name the server asked for.
2. **The fixture's `diff/1` documents are in Prove's own layout,** and Trace's `where/1` and
   `compare/1` carry `steps`, with each captured run's `timings` (and their `parents`) beside
   them (FIXTURE.md, "Changed at 1.2.2"). A loader that files the documents as found needs
   nothing more.
3. **OT75 reads a run's `prove` as Prove's document wherever the run was made** (GAPS.md D49).
4. **LT11's two mends** (above) stand as recorded under 1.1.5, and the `written` row now names
   contract 1.2's registration files.

### Added at 1.2.13, additions only

Nothing was renamed or removed.

- **`wording_calls()`**, beyond the five: every call the backend made of its wording model since `start`, one item each, read by OT125 for how many there were. A loader whose stand-in wording model records what it is asked gives that list.
- **An API wording model** (scene `wording_api`): the flag `wording_model`, `{model, provider}`, says the scene's stand-in wording model is an API model, that model of that provider (a row of the fixture's price table), saying what the `wording` flag names (`plain`). The backend calls it only when O41 is asked with `ask: true`; it calls no model and spends $0.
- **Two setup scenes** (`tool_hosts`, `plain_http_host`) change only `repo/poisson.toml` (and, in `tool_hosts`, the registration that accepted it), so a loader that copies the folder whole needs nothing more for OT126.

### Added at 1.3 (1.3.0)

Nothing was renamed or removed. A loader written to 1.2 needs `unhealthy()`, `session(role)`, and
`checkout` in its `limits`.

- **`unhealthy()`.** From this call until `close`, a part the backend needs does not answer, by the
  loader's own means: `GET /health` then answers 503 `unavailable`, and never 200 with `ok: false`.
  What the part is, is the loader's to choose: a database, or the folder the records are in.
- **`session(role)`.** No call of the contract makes a session, so the loader does, by its own means,
  and answers the value of the `Cookie` header and the member's id, which a change's `by` names. A
  backend with one person and no roles gives the same session whatever the role.
- **`fail_after(n)`.** The stand-in tool keeps `n` conversations of each run it is asked for, then
  exits as it does on a failure of its own. OT132 reads that a job that ended so names no record.
- **A copied folder holds the same runs.** OT135 copies the system's folder under `root` and registers
  the copy. The stand-in for the tool that lists runs must list, for the copy, the runs of the store
  inside the copy, under the ids they have.
- **`limits.checkout`.** `False` on a backend that stores results and runs nothing. The plugin then
  runs only the group O tests such a backend can answer.

For a backend that serves C1, C2, C20, C22.1, C22.3 and C25 to C27:

- **`project(system_id, name, send, tenant="own")`** makes the project of a customer's system where
  there is none, sets its `send_records` as `send` says, and answers `{"id", "name"}`.
- **`approve(user_code, member="member")`** stands in for the person at the sign-in page. `member`
  is `member`, `viewer` (the read-only seat), `password` (signed in there with a password) or
  `two_teams`.
- **`delete_record(id)`** deletes a held record, as an admin does.
- **`tokens["machine"]`** is a machine's token for the project of the fixture's system, read after
  `project` has made that project; **`tokens["send_only"]`** any token whose one scope is `send`.

**`later`**: the names of the later minors' steps this backend serves already. A test frozen for one
says which, and is not run on a backend that does not name it.

**The stand-in cloud** (`cloud.py`) is not a loader's concern: it is a loopback server for a client's
tests. `with Cloud() as cloud:` starts it; `cloud.address` is where the client is pointed;
`approve`, `refuse` and `approve_next` play the person; `script(call, *answers)` says what a call
answers next (one of them, `before_the_body`, answers before the request's body is read);
`requests` holds every request that arrived, and `records()` every record it holds.
`Cloud(tls=True)` speaks https with a certificate made for the test. Its own docstring is its
reference.
