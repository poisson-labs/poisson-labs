# The MCP server's four read tools

Tests of the read tools `poisson mcp` serves beside `downstream`: `systems`, `verdict`,
`where_runs_die` and `evidence` (F6.76 to F6.113). There is no product code here. The tests need
the MCP server's read tools and the lab's API client, `poisson_labs.client`.

A disagreement between a test and the code is a defect to raise. Never bend a test to fit.

The fixed text (the tools' sentences, the four tool descriptions, the instructions string and
the install line) is held to the character. It is in `f6r_support.py`.

## Run them

    POISSON_SANDBOX_MAKER="$PWD/examples/downstream-sandbox/make_sandbox.py" PYTHONPATH="$PWD/src" python -m pytest tests/f6_read
    POISSON_SANDBOX_MAKER="$PWD/examples/downstream-sandbox/make_sandbox.py" PYTHONPATH="$PWD/src" python -m pytest tests/f6_mcp

From the repo's top, one Python at a time, 3.11 to 3.13. A run of this folder takes about four
minutes; one test waits ten seconds on purpose (F6.81). No test touches the network beyond this
machine's loopback, spends, runs Prove or Trace, or writes outside pytest's own temporary
folders.

| needs | tested with |
|---|---|
| `mcp` | 2.3.0 |
| `poisson-graph` | 0.1.0 |
| `pytest` | 9.2.0 |
| `jsonschema` | 4.26.0 |
| `poisson-contract-tests` (this repo's `contract-tests/`) | 1.1.3 |

## What the lab must offer

- `poisson mcp` lists the four read tools beside `downstream`, F9's `setup`, and the plan
  tools `plan` and `job`. The tests here that hold the list without the plan tools
  (`f6r_support.LISTED`, six names) are taken out of a run by `f6r_plan_tools.py`, and the plan
  tools' tests hold the whole list. F6.80's and F6.82's searches of the MCP modules hold
  `setup_answer` to the same rules, and F6.84's shape is held of the five tools other than
  `setup`.
- `poisson_labs.client`: the lab's API client, the one module outside `server/` and `model/`
  that may import an HTTP client. The tests ask only that it exists, that an MCP module imports
  it, and that no other module imports a network module.
- The lab's home is `POISSON_LAB_HOME` when set and absolute, else `~/.poisson/lab/`; in it
  `service.address` (one line) and `service.token`.
- When the server is down, the program named `poisson` on `PATH` is run as `poisson up` in the
  project folder.
- Every sentence is `poisson_labs.words`' in its reference form (`names=False`); the tests call
  the same functions on the same documents and compare (F6.87).
- `answer.open` is the home address's origin, the system's id, then F5's route:
  `http://127.0.0.1:7878/sys_…/changes/3`.
- A change's number is the digits after the last `-compare-` of its name.
- "Not resolved" is any outcome that is not `resolved`; O38 is asked with no `outcome`.
  A `step` given to a tool is Trace's, counted from 1; O38's own `step` counts from 0.

## How they work

- **Over stdio, in a child process**, as `downstream`'s tests run (`tests/f6_mcp/f6_support.py`,
  whose box, client and readers these reuse). `f6r_child.py` adds two switches: every connection
  and name lookup written down, and everything but loopback made to raise.
- **The local server is stood in** by `f6r_backend.py`: the shared contract tests' fake backend
  (its loopback server, token check and record of every request), answering the twelve read
  calls in the built local server's own shapes, with Prove's and Trace's published documents
  inside (`tests/f5_words/f5_documents.py`). Prove and Trace are never run.
- **The words are the real ones.** `f6r_expect.py` asks the stand-in server what a tool would
  ask it and words the answer with `poisson_labs.words` in the test's own process.
- **Lane P** (F6.81): a stand-in `poisson` on the child's `PATH` writes down how it was run and
  either leaves the stand-in server's address in the lab's home or leaves nothing.
- **Lane S** (F6.111, `test_f6r_fixture.py`): the lab's real local server, through its own
  loader on the contract fixture (`tests/f0_server/f0_support.py`'s `Lab`), served in the test's
  process on a free port; `poisson mcp` in a child, driven by the scripted client.

## The files

| file | what it holds |
|---|---|
| `test_f6r_server.py` | F6.76 to F6.83: the tools listed, the instructions and install line, loopback only, the lab's home, starting the server, read calls only, which system |
| `test_f6r_shape.py` | F6.84 to F6.90: the shape every answer shares, no name in a sentence, references, F5's lines, `isError`, refusals |
| `test_f6r_sizing.py` | F6.91, F6.92: the 30,000-byte limit, the trimmed form, 40 items a list, 20,000 bytes of text |
| `test_f6r_tools.py` | F6.93 to F6.110: what each tool asks the local server and answers |
| `test_f6r_fixture.py` | F6.111: rows 1 to 9 on the lab's real local server |
| `test_f6r_more.py` | F6.80, F6.91, F6.92, F6.108: cases planted mistakes showed unheld (a non-loopback address is not even looked up; the limit is 30,000 to within a few bytes; text the server did not cut; each conversation's own facts) |
| `test_f6r_where_whole_run.py` | a where read the local server cannot scope to one scenario; a local server of an older contract |
| `test_f6r_own_lines.py` | the tools' own lines beside F5's, and the baseline's counts on the step list |
| `test_f6r_cannot_say_heading.py` | the lab's heading above Trace's `cannot_say` sentences |
| `test_f6r_proves_check.py` | the check for a `fail_on` as Prove prints it |
| `test_f6r_seeds_sentence.py` | what `verdict`'s description says of the seeds list, and its length |
| `test_f6r_slow_start.py` | a local server that is slow to start |
| `test_f6r_plan_tools.py`, `f6r_plan_tools.py` | the tests of this folder that the plan tools' tests replace, taken out of a run |
| `f6r_support.py` | the fixed text, the boxed-in project and its lab home, the client |
| `f6r_backend.py` | the stand-in local server and the machines it serves |
| `f6r_expect.py` | F5's own answer for the same documents |
| `f6r_child.py` | what runs round the command in a child |
| `conftest.py` | looks for the lab's modules at the start of every test |
| `../f6_mcp/f6_read_tools.py`, `../f6_mcp/test_f6_read_tools.py` | the tests of `downstream` that the read tools change, and the tests that replace them |

## Not tests

- **F6.112** is hands-on: a person asks the rows from a real coding agent, on their own agent's
  runs, and row 10 from other coding agents. Only a person at a real coding agent can show what
  the agent does with the answers.
- **F6.113** is measured, and spends: a trial of thirty coding-agent sessions that use paid
  model tokens. Its number is reported, not asserted.

## What waits (red, on purpose)

Not made to pass by patching the server or a stand-in. Each says what it waits on when it fails.

| test | waits on |
|---|---|
| `test_f6r_fixture.py::test_f6_111_row_1_the_moved_scenarios_their_counts_and_the_limit` | the shared contract fixture's `diff/1` in Prove's own shape (it has no `n_higher`, `max_mde_unchanged`, `events_a`, `n_a`, cell `verdict` or `q`) |
| `test_f6r_fixture.py::test_f6_111_row_3_where_do_my_runs_die` | step timings in the loader's stand-in Trace for the contract fixture's layout. The read of one scenario is answered (the server passes Trace's `--scenario`), and the answer has its step and baseline lines; the stand-in prints no `timings` for `--timings-of` in that layout, so the line for the conversation worth opening is not said |
| `test_f6r_server.py::test_f6_80_the_api_client_is_the_one_module_that_imports_an_http_client` and `../f6_mcp/test_f6_read_tools.py::test_f6_6_…` | nothing outside this repo: they are red only against code whose chat imports an HTTP client itself rather than `poisson_labs.client` |

Also waiting, with no test of its own here:

- **O40's `setting` for text that was not captured** (contract 1.2). The stand-in names it;
  the built server answers no items and no setting.
- **`evidence`'s `ran`** is held as `null` until O38 and O44 carry the command they read with.
- **The line for a server of an older contract** (F6.90, KT11) is not among F5's lines. It is
  held only by what it must name: the contract version, 1.1.

## What is held loosely, on purpose

- A line's `about` is held as a plain word that is no name, except the three that are fixed
  (`server_started`, and the refusals' reasons).
- The started line is held as the first of `answer.lines`, with `about` `server_started`;
  `answer.headline` stays F5's first line.
- `trimmed.left_out` is held to the trimmed form's own paths for `verdict` and `where_runs_die`
  (`comparison.prove`, `where.after.where`, …); for `evidence` only that it names one path under
  `rows.items` when rows were cut, and none when not.
- `X-Poisson-Install` is not held: nothing yet says how the lab's install id is read.
