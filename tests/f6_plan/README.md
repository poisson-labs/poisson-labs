# Plan tools tests: plan, approve and watch

These tests hold the MCP server's three plan tools, `plan`, `job` and `setup`, and the way a
person approves a plan outside the coding agent. They cover F6.38 to F6.73 and F6.114 to F6.117.
F6.74 and F6.75 are not automated (see "Not tests", below). The read tools (F6.76 to F6.113) are
tested in `tests/f6_read/`.

## Run them

    POISSON_SANDBOX_MAKER="$PWD/examples/downstream-sandbox/make_sandbox.py" PYTHONPATH="$PWD/src" python -m pytest tests/f6_plan

Run from the repo's top, one Python at a time, 3.11 to 3.13, on macOS or Linux: the approval
tests use a pseudo-terminal. A run takes about six minutes; one test runs a stand-in sweep for
nine seconds on purpose (F6.71). `-m unit`, `-m server`, `-m process` and `-m commands` each run
one lane. No test runs Prove, Trace or a model, reads a key, spends, or reaches the network
beyond this machine's loopback.

| needs | tested with |
|---|---|
| `pytest` | 9.2.0 |
| `mcp` (the client the tests speak with) | 2.3.0 |
| `poisson-graph` | 0.1.0 |
| `jsonschema` | 4.26.0 |
| `poisson-contract-tests` (this repo's `contract-tests/`, installed) | 1.1.5 |
| `git` | on `PATH` |

## What the tests use from the lab

- `poisson mcp` lists the downstream tool, the four read tools (`systems`, `verdict`,
  `where_runs_die` and `evidence`), and `setup`, `plan` and `job`, beside the fix plans'
  `fix_check` and the pinned tests' `pin` and `pins`. No tool is named for starting, stopping,
  approving or accepting.
- The tools reach the local server through the lab home: `POISSON_LAB_HOME`, else
  `~/.poisson/lab/`, holding `service.address`, `service.token` and the install's id in
  `install`. The lab's API client is `poisson_labs.client`.
- `poisson_labs.chat`, with `poisson` alone in script mode taking `/plan KIND`, `/verdict` and
  `/exit`, and `poisson approve NAME`.
- The local server: O20 takes `all` and works out a comparison's default scenarios from the
  downstream layer's answer for the working tree. Its plan carries `covers` (always a list),
  `leaves_out` (each scenario with its outcome), `setup_behind`, and a `not_ready` of
  `{reason, sentence, next, names}`, with reasons such as `reaches_none`, `no_baseline`,
  `baseline_differs`, `setup_unaccepted` and `no_cap`. O24 refuses a plan that was replaced. O8
  and O10 answer the `mcp` client for a folder that is not yet a system.
- Every sentence and every figure comes from `poisson_labs.words` (`fmt`, `points_up`,
  `limit_sentence`, `verdict`).

## How they work

- **Lane U** (`-m unit`): `poisson mcp` in a child process, as a coding agent starts it, spoken
  to with the MCP SDK's own client (`tests/f6_mcp/f6_support.py`'s box and readers). The local
  server is stood in by `f6p_backend.py`: the shared contract tests' fake backend, answering a
  scripted plan, job, comparison and setup in the built server's own shapes, with Prove's
  `sweep/1` and `diff/1` inside as Prove at `00daf79` prints them. It writes each plan in a
  layout a second writer would not reproduce, so a plan that was parsed and written again is
  seen. Every call the three tools may not make is written down and refused.
- **Lanes S, P and C** (`-m server`, `-m process`, `-m commands`): `f6p_world.py`. The contract
  fixture is loaded and served in the test's process by the lab's own local server through its
  loader (`tests/f0_server/f0_support.py`'s `Lab`). `poisson mcp` runs in a child with a
  scripted client that declares a name of its own; the chat runs in script mode; `poisson
  approve` runs at a pseudo-terminal in plain lines (input a terminal, `NO_COLOR` set,
  `TERM=dumb`), where its question is a line and a `y` is a line typed at that terminal. The
  dashboard is not drawn: its side is what the server answers the `dashboard` client with a
  session's cookie.
- **Prove and the harness are stood in.** The loader's own stand-in Prove prints the dry run a
  test laid (the loader's `sweep` switch) and the `diff/1` a test laid as its default document.
  The fixture's downstream answer for the working tree is rewritten per test
  (`f6p_world.envelope`). The rule for which scenarios a comparison simulates is worked out in
  the test from the downstream layer's own answer (`World.pc3`).
- **The child is watched** (`f6p_child.py`): every connection and name lookup is written down,
  and with `F6P_LOOPBACK_ONLY` everything but loopback raises.

## What the tests hold

- The plan's sentences are held to the character, with money and the limit written by the words
  layer's own formatter (the limit to one decimal, rounded up). A sentence with no fixed wording
  is held by what it must and must not say.
- `can_catch.points` is Prove's `design_mde.mde` as Prove wrote it (a fraction); `source` names
  `design_mde`; only the sentence turns it into points.
- The `setup` tool's own document, O9's answer, is its result's last key, `setup`.
- "planned by" is held end to end: a scripted MCP client that declares a name makes a plan on
  the real local server, and `poisson approve` shows that name.
- F6.62 ("the file on disk is unchanged") is held where no citation-only change is pending.
- `job` may also read O22 (a named plan) and O33 (a done comparison); `setup` may also read O21
  (whether a plan waits). All are GETs.
- No person's name is anywhere in a `job` result, the embedded job document included.
- F6.72's and F6.73's third surface, the change's page, is held as what the page is served (O33
  asked as the `dashboard` client with a session's cookie). How the page draws it is held by the
  dashboard's tests (`tests/f0_dashboard/`).
- A plan with no cap is built and priced, and is not ready with the reason `no_cap`, which is
  looked for before `setup_unaccepted`. Its sentence is "No cap is set: setup asks you for one."
  and its `next` is `poisson approve <plan>`. No dry run carries `--max-cost`: the plan's dry run
  is asked once, and the gateway holds the cap when a job runs.
- A plan not ready for `setup_unaccepted` or `no_cap` also says the size, cost and limit
  sentences, between its own sentence and the approval sentence. Every other not-ready reason
  says only its own sentence and the approval sentence.
- The plan block a person sees (`poisson approve` and the chat's `/plan`) shows, for a plan with
  no cap, no cap figure and a `cap` row reading "No cap is set: setup asks you for one.". Its
  twin for the words layer's guard is `tests/f5_words/test_f5_no_cap.py`.

## The files

| file | what it holds |
|---|---|
| `test_f6p_server.py` | F6.38 to F6.41, and F6.6 and F6.7 with the plan tools |
| `test_f6p_plan.py` | F6.42, F6.44 to F6.48, F6.50 to F6.54, F6.115 (`plan`), the order of the plan's sentences |
| `test_f6p_job.py` | F6.56 to F6.61, F6.115 (`job`) |
| `test_f6p_setup.py` | F6.65; F6.62 to F6.64 and F6.115 (`setup`) as the stand-in shows them |
| `test_f6p_served.py` | F6.43, F6.49, F6.55, F6.62 to F6.64, F6.69, F6.71 to F6.73, F6.114 |
| `test_f6p_approve.py` | F6.66 (lane P); F6.67, F6.68, F6.70 (lane C) |
| `test_f6p_no_cap.py` | F6.116, F6.117, and the plan block's no-cap row |
| `test_f6p_approve_no_cap.py` | `poisson approve` on a plan whose setup file holds no cap |
| `test_f6p_approve_sweep_cap.py` | `poisson approve` on a file that holds its cap only as `[sweep] cap_usd` |
| `test_f6p_counts_of_one.py` | the plan's sentences when a count is one |
| `test_f6p_job_names.py` | the names a finished comparison's "scenario N" references stand for |
| `test_f6p_plan_rows.py` | the plan block's rows for a comparison |
| `test_f6p_every_scenario.py` | a comparison covers every scenario unless asked, and says how many were not seen, in how many conversations and when; the smaller comparison; an experiment on one part |
| `test_f6p_kept.py` | plans and a comparison kept with no figures of what was not seen, opened |
| `test_f6p_words_not_used.py` | no line of the package says a change does not reach a scenario; the server's instructions |
| `f6p_support.py` | the fixed text, the boxed-in lab home, the MCP client |
| `f6p_backend.py` | the stand-in local server and its documents |
| `f6p_world.py` | the real local server, the chat, the terminal |
| `f6p_recorded.py` | a system whose reach the change library works out from runs the lab recorded |
| `f6p_kept.py`, `kept/0.1.4` | those files, written by the released 0.1.4, and how they are laid in a home |
| `standins/prove_calls.py` | the stand-in Prove, with the tools each scenario's conversations called |
| `f6p_child.py` | what runs round the command in a child |
| `conftest.py` | looks for the lab's modules at the start of every test |

## Not tests

- **F6.74** is hands-on: a person drives the plan and approve journeys from a real coding agent
  and a real terminal. Only a person there can show the approval is theirs.
- **F6.75** is a measured trial of real coding-agent sessions. It spends, so it is not run here.

## Tests elsewhere that the plan tools replace

With the plan tools the server lists more tools, its instructions string speaks of planning, and
`plan` and `job` answer. Some tests in `tests/f6_mcp/` and `tests/f6_read/` hold the shorter
tool list, the read-only instructions string or "nothing runs", so they cannot hold.
`tests/f6_mcp/f6_plan_tools.py` and `tests/f6_read/f6r_plan_tools.py` take them out of a run and
name the tests that hold each now, several of them in this folder.

## What is stood in

| what | stood in by | read as |
|---|---|---|
| the design limit, `design_mde.mde` | the dry run a test lays | Prove's field, as Prove prints it |
| the seed-match statement, `seed_identity_match` | the `diff/1` a test lays | Prove's field, as Prove prints it |
| a `diff/1` with `max_mde_unchanged`, `events_a` and `n_a` | the same | Prove's own `diff/1` shape |

## What is held loosely, on purpose

- **The size sentence** is held to start `{total} conversations: `, to hold both counts, and to
  end with ", on the same scenarios and seeds as the baseline." for a comparison and without it
  otherwise. How it words the count per side is not held.
- **Sentences with no fixed wording**: a running, done, failed or stopped job's lines; the cap
  stop's sentence (it must say the cap and "no verdict", and no verdict word may be anywhere);
  the expired line; `setup`'s lines; the `reaches_none` sentence (it must say "reaches no
  scenario"). Each is held by content.
- **A line's `about`** is held only to be no name.
- **Items of `covers` and `leaves_out`** are held to carry a `ref` (`scenario N`) and the id,
  and for the default comparison its outcome.
- **`lists.pending`, `applied`, `decisions` and `problems`** are held by what they must contain.
- **A log line** is held to be a mapping, with the line's first 256 characters as one of its
  strings and none longer: untrusted text gets a place of its own, not a wrapper.
- **`trimmed`** is held to be a mapping whose `left_out` names `plan`.
- **A hosted place's `result` word** is not held: only that it is no plan, no error, the fixed
  sentence once, and one call.
- **`same_conversations` in lane U** is held only as `null` for one side. What makes it `true`
  or `false` is held through the real server (F6.49), since no field of the plan is named for it.
- **`poisson approve`'s screen** is not held in full here. It is held to show the plan's
  conversations, estimate, cap and limit as the tool gave them, "planned by" and the declared name, and `Run it? [y/N]`.
- **The walk through the setup decisions** is not held in full here. Only: no `Run it?`
  before four `a`, a `y` before them starts nothing, and `s` ends with nothing written.

## What is not tested here, and why

- **Start on the dashboard's plan page** (F6.70's third surface) and **the change's page as
  drawn** (F6.72, F6.73): both need the dashboard's own script in a browser, which
  `tests/f0_dashboard/` runs. What a page is served is held here.
- **The install's second line** ("it can read results and plan runs") is not held in this
  folder.
- **The chat's running line** (F4.44) is held by `tests/f4_chat/`.
- **A setting that would start a plan** has no name to plant but a table in `poisson.toml`,
  which is what the one test of it uses.
- **`from_node`** is held as passed to O20. What it selects is the server's, and is not held
  here.
