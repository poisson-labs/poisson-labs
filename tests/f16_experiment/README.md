# Experiment tests: an experiment from a question

An experiment runs the system on two sides (the working tree, a git ref, a hosted model or a local
model) at one size, then has Prove compare them and answers with Prove's verdict. These tests hold
the whole path: the request and the plan, the job that runs both sides, the record, the plan's and
the answer's words, the MCP tools and the chat's `/plan experiment` and `/verdict`.

The checks are numbered EX.1 to EX.28; a test's name and docstring start with the check it holds.
A few files hold later checks by name only (`test_f16_capture_missing.py`, `test_f16_child_keys.py`,
`test_f16_ran_store.py`, `test_f16_runs_in_flight.py`, `test_f16_sources.py`). The one step no
test stands in for is a person asking their own coding agent a question about their own agent,
reading the plan's size and cost, approving it at their terminal and reading the answer: it
needs a person, a real agent and a real key.

## Run them

    PYTHONPATH="$PWD/src" python -m pytest tests/f16_experiment

From the repo's top, one Python at a time, 3.11 to 3.13, on macOS or Linux. A run takes about two
minutes. No test runs Prove or a model, reads a key, spends, touches the network beyond the
loopback address, or writes outside pytest's own temporary folders.

| needs | version |
|---|---|
| `pytest` | 9.2 or later |
| `poisson-contract-tests` | this repo's `contract-tests/`, installed |
| `poisson-graph` | 0.1.0 or later |
| `mcp` | 2.3 or later, below 3 |
| `git` | 2.33 or later |
| the lab's own local server, words layer, chat and MCP server | this tree's |

Every test imports `poisson_labs` and `poisson_labs.experiment` inside its own call, so on a tree
without the experiment module each test fails with `ModuleNotFoundError` and nothing else; no
fixture does anything first. The `waits` marker is registered for a test that stays red on a
right build until something it needs is released; no test here carries it today.

## What is stood in

- **Prove** is the action loop's one stand-in, `tests/action_loop/prove_cli.py` (its README says
  what it does for all three folders that use it), with this folder's fixture, `f16_prove.py`,
  which holds what these tests script: the setup's replicates, the power gate, each side's price,
  each conversation's cost and delay, and a side that fails. Where real Prove has no released way
  to say a thing, the stand-in's own way is marked STAND-IN in its source:
  1. **Which scenarios a sweep runs:** every scenario id on the command line, as an argument of
     its own, in a comma list or in a `name=value` pair, or in a file the line names (so a build
     that writes a sweep file is read too). With none, every scenario.
  2. **A run stopped by its cost cap** prints its `sweep/1` with `stopped_by: "max_cost"` and
     exits 3, as the server's stand-in does.
  3. **A model arm:** nothing is asked of the command line for it. A side's dry run is priced at
     the cost its own sweep file declares.
- **git** is real, wrapped so that each command is written down before it runs; the job tests use
  it for the `ref` side.
- **The local server**, for the MCP and chat tests, is the contract tests' fake backend with an
  experiment's plan, list and record laid over it, found through a home folder's
  `service.address` and `service.token`.
- **The model**, for the chat tests, is the chat tests' own stand-in (`tests/f4_chat/`).
- **Prove's documents** (`sweep/1`, `diff/1`, `check/1`) and the lab's plan and record are made
  up in `f16_documents.py`, written as text so that a number keeps the characters it was given.

## What a build must offer

### The server (EX.1 to EX.20, and the second half of EX.24)

Everything `tests/f0_server/README.md` says, and:

- **O20** `POST /systems/{system}/plans` takes `kind: "experiment"` with `arms`, `max_mde`,
  `scenarios` or `from_node`, `question` and `cap_usd`. The plan has the usual plan keys, is named
  `<system>-experiment-<n>`, and carries `sides` (`{"a", "b"}`, each Prove's dry-run document as
  printed), `experiment` (`{"arms", "scenarios", "max_mde", "question", "replicates"}`) and
  `sweep` (side a's document). A plan that is not ready has
  `not_ready: {"reason", "sentence", ...}` with the reason's fixed sentence (`f16_text.SENTENCES`).
  A request with no `max_mde`, or naming a scenario the setup does not hold, is refused,
  400 `bad_request`, and no plan is made.
- **O24** starts it as it starts any plan. The job's `kind` is `experiment` and its name is the
  plan's. Side `a` runs first and fresh; side `b` runs after it, paired with side `a`'s run, at
  the same replicates. The job's folder holds `diff.json` and `check.json`, Prove's bytes.
- **O49** `GET /systems/{system}/experiments` (a list, each item with at least `id`, `name`,
  `verdict`, `sentence`, `created_at`) and **O50** `GET /experiments/{experiment}`, by name or
  by id. The record's name is the job's; its id starts `exp_`; the job's `result` holds that
  name and id with `verdict` and `sentence`.
- A `ref` side is exported with `git archive` under `<home>/jobs/<job>/`, in a folder whose name
  the tests do not hold, and Prove runs that side with the export as its working folder. The
  only git commands run in the developer's folder are `archive`, `rev-parse`,
  `diff --name-only`, `status --porcelain`, `log`, `ls-files`, `ls-tree` and `cat-file`.

### The words (EX.11, EX.21 to EX.23)

`poisson_labs.words.plan(plan)` and `poisson_labs.words.experiment(record, *, names=True)`, each
given a plain mapping (O20's plan, O50's record) and returning the words layer's `Answer`.

- **The plan:** `word` is `plan`; the first line is `an experiment on {system}, 2 × {n}
  conversations, ~${estimate}, cap ${cap}`, `n` being Prove's `plan.rollouts` of side a's
  document. The rows are `asked` (only with a question), `compares`, `scenarios`, `can see`,
  `calls`, `where`, `ran`, in that order; `ran` may be a row or the answer's own `ran`. A plan
  that is not ready has its reason's sentence as one of its lines.
- **The answer:** `word` is Prove's verdict word. With a question, the asked line (`"…"`, or
  `asked` and then `"…"`) is the answer's `label` or its first line. Then the lead, one line per
  scenario that moved, the others line, and `This experiment could not have seen a change
  smaller than {L} points.`; `more` is `/stats` and `ran` the record's.
- **The lead** is the words layer's verdict line with `after "{label}"` written as
  `with {side b} than with {side a}`, for `worse`, `safer`, `trade`, `higher`, `lower` and
  `mixed`. For `no significant change` and `too small to tell` it names both sides with
  `between {side a} and {side b}`. Side `a` comes first in the counts (from side a's to side
  b's) and in the plan's `compares` row.
- **Words never said:** no line of the lab's own holds a word the words layer bans, nor `use`,
  `switch`, `choose`, `prefer`, `better` or `recommend` about a side.

### The MCP server (EX.24, EX.25)

Started as `python -m poisson_labs mcp --dir FOLDER`, with `POISSON_LAB_HOME` naming a home
folder whose `service.address` and `service.token` are a stand-in local server's.

- `plan` takes `kind: "experiment"` with `arms`, `max_mde`, `scenarios`, `from_node`,
  `question`, `cap_usd` and `system`; its result holds `name`, `approve_with`, `started` and
  `not_ready`. The MCP client cannot start an experiment.
- `verdict` takes `experiment` (a name) and `system`; its result holds `untrusted` before
  `answer`, and `answer.word`.

### The chat (EX.26 to EX.28)

Run in the chat tests' own box (`tests/f4_chat/f4_support.py`) in script mode, with
`POISSON_LAB_HOME` as above, the lab's real `poisson_labs.words`, and the chat tests' stand-in
for `poisson_labs.model`: ROUTE's choice arrives as `RouteResult.command` `/plan` with `args`
`("experiment", …)`. `/plan experiment ARM [vs ARM] --detect N` takes ARM as `working-tree`,
`ref:REF`, `model:NAME` or `local:NAME`, with `--scenario NAME` (repeated), `--cap USD` or
`--part NAME`. A size of change is taken only from `--detect`, never read out of the question.

## What is held loosely, and what is not held

- **The asked label's cut.** "Cut at 200 characters with an ellipsis" is taken either way: 199
  or 200 characters of the question, then `…`.
- **Where the asked line sits in `Answer`:** its `label` or its first line.
- **The `scenarios` row** is held word for word for a part (`4 that reach prompts/refunds.md`).
  For named scenarios and for every scenario the row must lead with the count.
- **The `calls` row** is held for one model arm and for no model arm.
- **`can see`** is held for a whole number of points.
- **The reference form** (`names=False`): no scenario's name, no model's name and no word of
  the question in a line, and the same figures. What an arm's label reads as a reference is
  not held.
- **EX.23's verbs** are looked for as whole words, in their plain forms, in every line of the
  lab's own. The question and `ran` are the person's and the tool's, and are left out.
- **EX.28's "no request but O50"** leaves out O1 and O2, which a client may ask of a server it
  has just found.
- **EX.25's calls:** O50 must be asked; O49, O6, O7 and O3 may be; nothing else.
- **Not held:** `max_mde` outside `"0"` < x ≤ `"1"`; the plan's `episodes`; a plan with a `null`
  estimate's own line; how a `ref` is resolved at plan time; what the record's `tested.not_run`
  holds; "dim" for the asked label, which is the chat's own styling.

## The files

| file | holds |
|---|---|
| `test_f16_plan.py` | EX.1 to EX.10: the request and the plan |
| `test_f16_job.py` | EX.12 to EX.16: the job, the `ref` side, the cap and a person's stop |
| `test_f16_record.py` | EX.17 to EX.20: the record and the list |
| `test_f16_words.py` | EX.11, EX.21 to EX.23: the plan's and the answer's words |
| `test_f16_mcp.py` | EX.24, EX.25: the MCP tools |
| `test_f16_chat.py` | EX.26 to EX.28: the chat |
| `test_f16_capture_missing.py` | a plan whose capture package is not installed is not ready |
| `test_f16_approved.py` | an experiment runs on the setup file its plan was made from, on both sides |
| `test_f16_what_more_it_says.py` | the limit on model calls and the "any answer" line, under an experiment's result |
| `test_f16_baseline_size.py` | a plan Prove refuses for its size gives the size that would do |
| `test_f16_child_keys.py` | neither side's Prove is given a key |
| `test_f16_ran_store.py` | the printed commands name the store they read |
| `test_f16_runs_in_flight.py` | the two runs, by their names, while the job goes |
| `test_f16_sources.py` | the plan says where each side's price came from |
| `f16_prove.py` | this folder's fixture for the action loop's stand-in Prove |
| `f16_documents.py` | Prove's documents and the lab's own, made up, written as text |
| `f16_text.py` | the fixed text the plan, record and answer are held to |
| `f16_support.py` | the lab through the loader, the stand-in local server, the MCP client, the chat |
| `conftest.py` | imports the module at the start of every test; the fixtures |
