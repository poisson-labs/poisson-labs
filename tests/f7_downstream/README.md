# F7's tests: the lab's downstream layer

These tests check `poisson_labs.downstream`, the layer through which the lab asks
`poisson-graph` what a change reaches (DWN1) and words the answer. There are 38 invariants.

A disagreement between a test and the lab is a defect to raise. Never bend a test to fit.

## Run them

    python -m pytest tests/f7_downstream

One Python at a time, 3.11 to 3.13. No test touches the network, spends, or writes outside
pytest's own temporary folders.

| needs | tested on |
|---|---|
| `poisson-graph` (DWN1: the tests call it themselves, and watch the lab call it) | 0.1.0, the floor (`poisson-graph>=0.1.0`) |
| `git` (the fixtures are small checkouts; DWN1 reads two of the four questions with it) | 2.24 or later |
| `pytest` | 9.2.0 |

The lab's package is found the way pytest's Python finds it: installed, or on `PYTHONPATH`.

`test_f7_sandbox.py` (F7.36, F7.37) runs the sandbox's own maker. Set `POISSON_SANDBOX_MAKER`
to the path of `examples/downstream-sandbox/make_sandbox.py` in this repo, as F6.35's
tests need it. Unset, those tests fail and say so. They never skip.

## What the lab must offer

The public names of `poisson_labs.downstream`, and `poisson_labs.__version__`. The tests hold
these four points:

- **`Lists`** has eight fields, each an object with `items` (a tuple of plain mappings) and
  `left_out` (a count). This is the shape F6's tests hand to F6.
- **`write_registration` and `write_runs` return a `Refused`** when they refuse. They do not
  raise.
- **A question that is itself wrong** is `Refused` with `error` `bad_request` and `reason`
  `missing_field`, `wrong_field` or `bad_value`, with one sentence each (`f7_words.py`,
  `BAD_REQUEST`). A `Question` takes exactly eight fields; a ninth is a `TypeError` when it is
  built.
- **A setup path the caller gives** is the setup path. When it names no file the refusal is
  DWN1's `not_found`, and `find_setup` returns the path as given.

The lab must reach DWN1 through `poisson_graph.downstream.downstream` and `write_layer`. The
tests watch both.

## How they work

- **Real DWN1, real git, made-up repos.** `f7_world.py` holds a made-up system, `helpdesk`,
  with one part for every status and every reason the walk can give, and builds its checkouts
  in the test's own folder. `f7_cases.py` is the catalogue: 43 questions that are answered and
  20 that DWN1 refuses, each on its own small machine.
- **The sentences are a fixture.** `f7_words.py` holds every fixed sentence word for word, in
  a small template notation, and works out from DWN1's document what the words and the lists
  must be. It shares no code with the lab.
- **Every call to DWN1 is recorded.** `conftest.py` puts a pass-through in place of
  `downstream` and `write_layer` before the lab can be imported. A test can also make the next
  call raise any error DWN1 can raise, or return an answer poisson-graph 0.1.0 cannot give.
- **The process is watched.** A Python audit hook records every file opened for writing, every
  folder made, every rename and removal, every program started and every network call
  attempted, before it happens.
- **A git older than this machine's** is a stand-in `git` first on `PATH` that reports another
  version and passes everything else to the real one. That is how `partial_clone` and `no_git`
  are refused for real.

## The files

| file | invariants |
|---|---|
| `test_f7_calls.py` | F7.1 to F7.9: calling DWN1 |
| `test_f7_registration.py` | F7.10 to F7.14: the record of a checkout |
| `test_f7_core_time.py` | F7.15 to F7.18: when the agent or a core part last changed |
| `test_f7_runs.py` | F7.19 to F7.22: the file of recorded runs |
| `test_f7_words.py` | F7.23 to F7.30: the words |
| `test_f7_not_seen_dates.py` | the count and the days in the line for scenarios not seen |
| `test_f7_lists_ran_receipt.py` | F7.31 to F7.35: the lists, the `ran` line, the receipt, the refusals |
| `test_f7_sandbox.py` | F7.36, F7.37: the sandbox |
| `test_f7_gap_1_folders_overlap.py`, `test_f7_gap_2_record_damaged.py`, `test_f7_gap_3_relative_setup.py` | three cases beside the others: folders that overlap, a damaged record, a relative setup path |
| `f7_words.py` | the fixed sentences and the lists, and what an answer must say |
| `f7_gap_words.py` | the fixed sentences of the three gap cases |
| `f7_world.py` | the made-up system and its checkouts |
| `f7_cases.py` | the catalogue of questions |
| `f7_support.py` | the lab's module, the record of calls, the watch |
| `conftest.py` | imports the lab at the start of every test, so a test fails plainly when the module is missing |

F7.38 is a hands-on test: the sandbox's questions asked from a coding agent.
