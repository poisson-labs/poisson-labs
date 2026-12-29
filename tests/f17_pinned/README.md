# F17's tests: the pinned test

These tests hold the lab's pinned test, `poisson_labs.pinned`: a conversation recorded once,
pinned with its outcome, and replayed with no network and no key by the `check` function a
developer's own test calls. They also hold the production half: reading a team's production
traces, picking one conversation that did not resolve into a masked case, and playing it again
as a pinned test. The checks are numbered PT.1 to PT.71; PT.36 and PT.71 are checked by hand and
have no automated test.

No test runs Prove, Trace or a model, reads a key, spends, or reaches the network beyond the
loopback address. Prove and Trace are stood in (below); Break's `poisson_break.reapply` is called
for real. `git` is real: the developer's folder is a real checkout.

## Run them

    PYTHONPATH="$PWD/src" python -m pytest tests/f17_pinned

From the repo's top, one Python at a time, 3.11 to 3.13. macOS or Linux, and not as root.

One lane at a time:

| mark | what it runs |
|---|---|
| `-m unit` | in process, or `check` on a pin laid by hand |
| `-m server` | the server, through its loader |
| `-m git` | a real temporary repository |
| `-m recorder` | through the recorder and replayer |
| `-m mcp` | the MCP server as a child process |
| `-m chat` | the chat and the front door as child processes |
| `-m journey` | journey P, end to end over the stand-ins |
| `-m wire` | the tests that record and replay through the runs layer's own recorder and replayer |
| `-m waits` | the tests that stay red until a tool or a switch ships something (below) |

## What a run needs

| needs | version |
|---|---|
| `pytest` | 9.2 or later |
| `poisson-contract-tests` (this repo's `contract-tests/`, installed) | as in this repo |
| `poisson-graph` (the run layer is written for real when a job ends) | 0.1.0 or later |
| `poisson-prove` (its `Episode` and store names) | 0.6.0 or later |
| `poisson-break` (`poisson_break.reapply`, called for real) | 0.3.1 or later |
| `mcp` (the tests' own MCP client) | 2.3 or later, below 3 |
| `git` | 2.33 or later |
| the lab's own server, words, chat and MCP server | this checkout |

Every test imports `poisson_labs.pinned` inside its own call (`conftest.py`), so a checkout
without the module gives one plain failure per test, `ModuleNotFoundError: No module named
'poisson_labs.pinned'`. No fixture does anything before that import, and nothing here imports
`poisson_labs` when a file is loaded.

## What waits, and on what

Tests marked `@pytest.mark.waits` are red on a right build until something ships, and are never
faked green here. Each stand-in Trace command reads what Trace prints today from `documents/`;
when Trace ships, the file is replaced by what it then prints and the tests go green with no
other change. `POISSON_F17_DOCUMENTS` names another folder to read those files from, so the tests'
own logic can be checked against a copy of each file as it will read after the release, kept
outside the repo.

| waits on | the file | today it holds | tests |
|---|---|---|---|
| Trace's conversation command, and the readers it takes | `documents/trace/conversation.json` | an unknown command: exit 2 | PT.38 to PT.41, PT.43 to PT.60's server tests, PT.62, PT.63, PT.64's second, PT.68, the production halves of PT.35, PT.65 and PT.66 |
| Trace's `otel` reader, read through the stand-in (with the conversation command) | `documents/trace/import_otel.json` | an unknown reader: exit 2 | PT.69, PT.70 |
| a Break release whose hunt folder records the commit the hunt ran on | none: `f17_documents.lay_hunt` lays the commit as Break would then write it | Break 0.3.2 and 0.3.3 write no commit: `hunt.json` holds `schema`, `name`, `created`, `settings`, `cases`, `stages` and `arms`, so a finding pin's `before.commit` is `null` | PT.28's finding pin |
| the lab's production reads, switched on by `PRODUCTION_READS` in `poisson_labs/_released.py` | none: this version keeps the switch off, so the production call answers `not_in_this_build` and the MCP server has no production tool | PT.37's three tests, PT.42, PT.64's cloud-call test, and the PT.65 and PT.66 tests not already waiting on the conversation command |

After the release a file reads `{"exit": 0, "stdout": "@DOCUMENT@", "stderr": ""}`, and the
stand-in then prints the provisional document the test chose.

Some behaviour is held only against stand-ins and is still to confirm on the real tools: the
shape of Trace's conversation document and of the rows an import stores, which scenarios a Prove
sweep runs, `--seed`, `plan.target`, a dry run's price for one conversation, and `outcome_by` on
the root span.

## What the tests hold

**The module.** `poisson_labs.pinned` imports with nothing started, and offers:

- `check(folder)`, one argument and no other, raising `PinnedConversationError` (an
  `AssertionError`) with a fixed sentence when the conversation does not hold. `check` runs the
  conversation in a child process of its own through `poisson_labs.harness.build_rollout`, and a
  pin with a `fault` under `poisson_break.reapply.conditioned`. The child inherits `check`'s
  environment less the key variables. For the run, `check` puts the replay session's `environ`
  into the environment, names the `poisson.toml` of the folder it runs in as
  `POISSON_LABS_SETUP`, and shuts the network: any connection but to the session's `port` raises
  and the test fails with the network sentence. All of it is undone after.
- `source(pin)`: the test file's text for a `pin.json` document.
- `engines.replayer`, the replayer `check` reaches at each call: `replay(tape)` gives a session
  with `environ`, `port` and `close()`, which returns `{misses: [{ordinal, namespace}],
  unconsumed, judge_served}`.

**The pin calls.** O51 (201) and O53 answer `poisson.api.pin/1`: the record keys, then exactly
`system`, `pin` (`pin.json` whole), `folder`, `to`, `copy`, `verify_with`, `in_repo`, `verified`.
A production pin's record carries one more key, `production` (`production.json` whole). O52's
items hold exactly `name`, `scenario`, `seed`, `source`, `made_at`, `to`, `in_repo`, `verified`
(the last check's lead word, or null). O20 takes `kind: "pin"` and `pin_of`, and any other shape
is 400; the plan's `episodes` is the number of conversations it will run (1, or 2 with `base`).

**Refusals.** A reason word of the pinned test is a 409 `refused` with the word in `reason`; a
call refused for the `mcp` client is 403 `not_allowed`, before the body is read (O54, O55 and the
two DELETEs); a bad `to` and a service's address given as a path (`not_a_file`) are 400
`bad_request`. O57 on a read with no failures is 409 `refused`, `no_failures`.
`not_a_conversation_reader` may come from O55 or end the read job `failed`. A finding with
`judged_by = "your check"` gives `ready: false`, `decided_by_model`; one judged by `break` is not
refused as a model's.

**Verifying.** O54 takes `{"path": DIR}` (optional) and answers 202 with a `pin_check` job
whenever the pin exists. The job's O26 record carries `check`: `{pin, lead, here: {holds,
message}, before: {commit, holds, message} or null, not_run: null or {reason: "not_there" or
"differs", file}}`. A missing or differing copy ends the job `done` with `lead` null and nothing
run; `not_run.file` is the folder looked in, or the file that differs. The job runs each side's
`check` in a child Python started in that side's folder (the working tree, then the exported
commit), inheriting the server's environment. The export is under the job's own folder and gone
at its end.

**Recording.** A pin job reaches the recorder at `poisson_labs.server.engines.recorder`:
`can_record(folder)` and `record(*, tapes, scenarios, environ, cap_usd=None, script=None)`, with
`script` a production case's `{turns, tool_calls: [{name, arguments, result, occurrence}]}` as
masked. The session has `environ` and `close()`, which returns the gateway's report
(`{turns: {played, ran_out}, tool_calls: {from_production, forwarded, not_asked}}`) or None. A
pin job and a production play run `poisson-prove sweep --try SPEC --config @FILE --seed N --yes
--json` with no cap of Prove's own, keep the printed document as the job's `sweep.json`, and pass
`on_cap` and `on_fault` to the recorder. A two-sided job's second cap is the plan's cap less the
first side's `spent_usd`. A pin job for a Break finding takes its case and seed from
`poisson_break.reapply.chosen(path)`. A recording job keeps `<home>/jobs/<job>/tapes.json`,
`poisson.lab.tapes/1`: `{schema, tapes: [{side, file, sha256, bytes, scenario, config_hash, seed,
run}]}`, `run` being Prove's run id. Sides are `old` and `new`; a pin job's working-tree recording
is under `new`. The tapes are sealed at the job's end: the header's `outcome` from Prove's row,
and no tape for a conversation that errored. O51 reads a source only through `job.json`, `tapes/`,
`tapes.json` and Prove's `Store.read`; `tape_damaged` is a tape whose bytes differ from
`tapes.json`. `pin.json`'s `target` is the setup's `[entry] target`.

**Production reads.** O55 answers 202 with a `production_read` job whose `result.name` is the
read. O56 lists reads as `{name, reader, made_at, conversations, did_not_resolve}`. O57 is
`poisson.api.production_read/1` with `failures`, each exactly `{n, started, ended, steps,
tool_calls, kind, case}`: only the rows Trace wrote as `missed`. A conversation that never ended
and has no outcome is not listed and cannot be picked; one read with `--never-ended failed` is
listed with `ended` false. The read's two counts are `rows` and `outcomes.missed` of
`poisson-trace.import/1`. The read keeps, for every file Trace read, a digest and a size equal to
the file's own bytes (the lab measures the size); `trace_changed` is any of them differing. A
failed read job's log ends with every line Trace wrote to standard error, in order and verbatim,
and nothing after.

**Cases.** O58 (201) and O59 are `poisson.api.production_case/1` with `case` (`case.json` whole)
and `script` (the path of `script.txt`), never the script itself. `forget` is a DELETE of O57's or
O59's path. A value is masked as the most specific kind it matches whole (an email, an IBAN, a
card, an IP address, key-shaped text) before a phone number, and a phone number before "another
long number"; `masked`'s counts, and the numbers in the sentences, count different values, not
places. Reads and cases are held to the ten newest: the eleventh read's job log holds exactly
one line naming the removed read, and a pick's record carries `removed`, the removed case's name
or null.

**Files under the lab's home.** `<home>/pins/<pin>/<to>/…`; `<home>/production/reads/<read>/`
with `store/`, `import.json`, `read.json` and `conversations.json`; and
`<home>/production/cases/<case>/` with `case.json`, `script.json` and `script.txt`. Nothing the
module does writes outside the home.

**The words.** In `poisson_labs.words`: `pinned(pin)`, `pin_check(check)`,
`production_read(read)`, `production_list(read, all=False)`, `production_case(case)`, and a pin
plan by `plan(plan)`, each an `Answer`.

**The MCP server** lists `plan`, `pin`, `pins` and `production`. `pin`, `pins` and `production`
return `poisson.mcp.pin/1`, `poisson.mcp.pins/1` and `poisson.mcp.production/1`: the read tools'
nine keys in order, their `untrusted` sentence, then `copy` and `verify_with` (pin) or
`read_with` (production), then the record last.

**The chat** in script mode takes `/pin`, `/pins`, `/plan pin` and `/production`, and calls as
the `chat` client. `/pin FIX` with no scenario and seed reads the fix's recordings from the fix
record (O48's `recorded`), then calls O51 with the scenario and seed. **The front door** takes
`poisson pin verify NAME [--path DIR]` and `poisson production read|list|pick|forget`.

**How the server reaches the tools:** `poisson-prove`, `poisson-trace` and `git` by name on
`PATH`, Prove's reader as `poisson_prove.store.Store(root).read(run, trace="full")`, and Break
only through `poisson_break.reapply`, in a child of the lab's own Python. `outcome_by` is read
from the conversation's root span.

## How they work

- **A bench** (`f17_support.Bench`): a developer's folder with the stand-in system in it, a setup
  file (`poisson.toml`, the contract fixture's, with `[[hosts]]` rows at the bench's stand-in
  hosts), and a pin laid by the tests' own hand. Each recording is made through the runs layer's
  recorder (`record_on_wire`) and replayed by the build's replayer. `check` runs on it in a child
  Python started in that folder, with no key in its environment. No server.
  `test_f17_check.py` is all bench.
- **A world** (`f17_support.World`): the contract fixture, loaded and served in the test's own
  process by the server's own loader (`tests/contract/local_server.py`). The developer's folder
  is the fixture's repo with one more commit, the stand-in system as it was before the change;
  every run of the fixture ran on that commit; the working tree holds the change, uncommitted.
- **The recorder.** A world uses the build's own recorder behind a watch (`f17_gateway.Watched`)
  that writes down what it was asked. A test marked `wire` takes the build's recorder and no
  stand-in (`World(recorder="build")`); with no recorder built, it fails with "F11's recorder is
  not at …" when it first records. Other tests fall back to the stand-in gateway only when the
  build has no recorder. A fix job's sides are laid by the tests' own hand (`World.lay_source`)
  and sealed by `record_on_wire`, since these tests run no fix job.
- **The wire.** The replay session's `environ` is exactly `POISSON_LABS_GATEWAY` and
  `POISSON_LABS_MODE`. `f17_rollout.py` does for the stand-in system what the harness's rollout
  does: a process token, `episode/open` and `episode/close`, the clients at
  `<gateway>/p/<proc>/<ns>`, the key variables at the placeholder `poisson-labs-no-key`, and the
  open answer's `opening` as the played customer's first turn. Every later customer turn is a
  `user` exchange in Anthropic's messages shape, ending with `[DONE]`. The world's setup names
  the stand-in hosts as `[[hosts]]` rows (`openai` for the system's model and a judge's,
  `anthropic` for the customer's, `cs-tools` with its credential in the query) and
  `[conversation] simuser_model`, so the gateway forwards only to them; the stand-in system names
  priced models, since the gateway prices every call.
- **The stand-in system** (`f17_support.sim`): `agent/sim.py:converse(config, seed=0)`, a
  conversation of two customer turns, each with a tool call and a model call, over HTTP, at the
  addresses four variables give (`OPENAI_BASE_URL`, `ANTHROPIC_BASE_URL`, `CS_TOOLS_BASE_URL`,
  `CS_JUDGE_BASE_URL`). `v1`, the code before, ends `escalated`; `v2`, the change, `resolved`. It
  sends its key in a header, a marker in another, and a credential in a query.
- **The hosts** (`f17_gateway.Hosts`): the model's provider, the customer's, a tool server and a
  judge on loopback ports, each writing down every request with its headers; and a stranger
  nothing should connect to.
- **The stand-in gateway** (`f17_gateway.py`): a real loopback gateway in demo-stack's tape
  format, in record mode (with a played customer and production's tool answers) and in replay
  mode, used only where the build has no recorder or replayer.
- **The seams in a child** (`f17_seams.py`, `standins/site/sitecustomize.py`): in every child the
  tests start, `poisson_labs.harness.build_rollout` is replaced by `f17_rollout.build_rollout`
  (the stand-in system is not an app the open harness runs), and the contract's stand-in
  `poisson_prove` gains the names Break's `reapply` and the lab read. A child gets them when
  `POISSON_F17_SEAMS` names this folder; `POISSON_F17_NO_NETWORK` makes a connection off the
  machine raise.
- **The stand-in Prove** is the action loop's shared stand-in, `tests/action_loop/prove_cli.py`
  (its README says what it does), with F17's fixture, `f17_prove.py`. A pin job's conversation is
  a trial, `sweep --try`, which calls the job's `spec/rollout.py` and so the stand-in rollout.
  What real Prove cannot say today is marked STAND-IN there. A priced dry run carries
  `cost.agent_usd_per_rollout`, the price of one conversation, when the spec declares `[cost]`.
- **The stand-in Trace** (`standins/trace_cli.py`): `import` in Trace's own form, printing the
  `poisson-trace.import/1` a test chose with Trace's own `files` block and writing the rows into
  the store it was given; and `conversation`, from `documents/`.
- **No Break command runs.** `standins/no_break_cli.py` stands where `poisson-break` would be on
  `PATH`: it writes down any call and exits 2, so a build that runs one is seen doing it.
- **A tap** (`f17_tap.py`, as F15's): a loopback server in front of the real one, for the MCP
  server, the chat and the front door as child processes. Where a test asks, it answers two
  calls itself: F15's O48, and a `pin_check` job that ended with no answer.
- **Bytecode.** A world takes `PYTHONDONTWRITEBYTECODE` out of the server's environment: whether
  a child of the lab's writes `__pycache__` beside the developer's code is the lab's to settle
  (PT.29). The stand-ins write none.
- **The words tests** build records by hand and compare them with the fixed sentences in
  `f17_text.py`.

## What is held loosely, on purpose

- **Sentences with no fixed text:** the not-ready line's own words; a refusal's sentence for
  `no_recording`, `not_resolved_here`, `decided_by_model` and `tape_damaged`; the pin plan's
  lines beyond the production plan's rows; the kind words in the masking sentence beyond "email
  addresses" and "card number"; the production content sentence when nothing was masked.
- **The miss message's article:** the template reads "a {namespace} call" and the worked example
  "an agent call". Either is taken.
- **Where a line breaks**, and how an `Answer` is split into its word, label, lines and rows:
  answers are compared as one text in printing order. `copy` and `then` are its last two rows.
- **`next`** is held by its start and what it carries (`/plan pin NAME --scenario … --seed …`),
  and the `pin` tool's `next` as a `plan` call in either a dict or a string.
- **A pin job's own name**, its `result`, and `before.json`'s keys beyond `outcome`.
- **The `pins` tool's record**: O52's items for `{}`; for `{pin}` it is not held. **The `plan`
  tool's `name` and `conversations`**: read from its `plan` document.
- **`before_reason`**: a word, when `before` is null.
- **`started`** in a list: a time to the minute, in either the list's or the contract's form.
- **A read's and a case's files' inner shape** (`read.json`, `conversations.json`,
  `script.json`): only what they must and must not hold.
- **O51 from a fix with no scenario and seed**: refused, by either 400 or 409.

## What is not tested, and why

- **`poisson approve NAME` typed with a `y`** (journey P.7): the start is sent as the `cli`
  client sends it.
- **Journey P's "recorded-replies sentence" and `replay.json`** (P.6, P.7): they belong to the
  keyless demo.
- **Journey P on the real tools**: that belongs in the journeys' harness.
- **The 40-character rule's `.`**: no outcome with a `.` is tested.
- **`--all`** is held on the words (20 rows, then all), not as a call's parameter.

## The files

| file | checks |
|---|---|
| `test_f17_make.py` | PT.1 to PT.12, and PT.13's recording |
| `test_f17_job.py` | PT.13 to PT.15 |
| `test_f17_check.py` | PT.16 to PT.25, PT.61 |
| `test_f17_verify.py` | PT.26 to PT.30 |
| `test_f17_mcp.py` | PT.31, PT.32, PT.65 |
| `test_f17_chat.py` | PT.33, PT.34, PT.66 |
| `test_f17_source.py` | PT.35 |
| `test_f17_read.py` | PT.37 to PT.44 |
| `test_f17_pick.py` | PT.45 to PT.50 |
| `test_f17_play.py` | PT.51 to PT.58, PT.62 to PT.64, PT.68 |
| `test_f17_words.py` | PT.59, PT.60, PT.67, and the worked examples for PT.11, PT.27, PT.28, PT.50 and PT.68 |
| `test_f17_journey.py` | PT.69, PT.70 |
| `test_f17_waited_for_a_key.py` | a pin plan that waited for its key is ready once the key is there |
| `test_f17_approved.py` | a pin job runs on the setup file and the finding its plan was made from |
| `test_f17_finding_read.py` | how the pin plan reads a Break finding, in a child process |
| `f17_support.py` | the bench, the world, the stand-in system, snapshots, the clients as child processes |
| `f17_gateway.py` | the hosts, the stand-in gateway, recorder and replayer, and the watch on a build's recorder |
| `f17_seams.py`, `standins/site/` | the stand-ins put in every child process |
| `f17_rollout.py` | the harness's rollout on the published wire, for the stand-in system |
| `f17_documents.py` | Break's finding, Trace's import and conversation documents, and what is planted in them |
| `f17_cases.py` | a read, a pick, a production pin job and its pin, as steps |
| `f17_text.py` | the fixed text, keys and lists the tests compare with |
| `f17_tap.py` | the tap |
| `f17_prove.py` | F17's fixture for the action loop's stand-in Prove (`tests/action_loop/`) |
| `standins/` | the stand-in Trace, a Break command that must not be called, and the git recorder |
| `documents/` | what Trace prints today, for the tests that wait |
| `conftest.py` | the marks, the bench and world fixtures, and the import at the start of every test |
