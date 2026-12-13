# F5's tests: the words layer

These tests hold `poisson_labs.words`, the layer that turns what the tools return into the lines
a person reads, and the guard that decides whether a model's sentence about an answer is shown.
There is no product code here.

The fixed text in `f5_text.py` and `f5_fixed_text.py` is test data. A disagreement between it and
the code is a defect to raise, not a reason to edit a test.

The chat's tests are beside these in `tests/f4_chat/`. They stand the words layer in with a
stand-in (`f4_words.py`), and these tests hold the real module to the same names and shapes.

## Run them

    PYTHONPATH="$PWD/src" python -m pytest tests/f5_words

Run on Python 3.11 to 3.13. No test touches the network, calls a model, spends, or writes outside
pytest's own temporary folders.

| needs | version |
|---|---|
| `pytest` | 9.2.0 |
| `poisson-graph` (the downstream layer needs it, and its results are what the words layer words) | 0.1.0 |
| `git` (the downstream cases are small checkouts) | 2.24 or later |
| the lab's own `poisson_labs.downstream` | as built |

The lab's package is found the way pytest's Python finds it: installed, or on `PYTHONPATH`.

## What `poisson_labs.words` must offer

It depends on the standard library only: imported alone it loads no tool, no MCP SDK and nothing
else of the lab's.

- **The objects** `Line`, `Row`, `Worded`, `Answer`, `Allowed`, `Guarded`: frozen dataclasses,
  built with keywords only. `Answer` has ten fields; `lines` and `rows` are tuples, and a row's
  `values` is a tuple of text.
- **The constants** `SCHEMAS` (it reads `poisson.downstream/1` as `downstream`), `GLOSSARY` (twelve
  rows), `LEARN`, `FORBIDDEN` (24 words), `HOW_SURE`.
- **`downstream(result, *, label)`**, given one of the downstream layer's `Answered` or `Refused`.
  It reads `words.headline`, `words.lines`, `lists`, `ran`, and the envelope's `schema`, and nothing
  else of the envelope: the hand-built answers here hold a document with little more than its
  schema.
- **The answer builders** `verdict()`, `where()`, `plan()`, `baseline()`, `systems()` and
  `evidence()`, held on the documents in `f5_documents.py`.
- **`guard(sentences, answer)`** and **`guard_no_numbers(sentences, answer)`**, which read
  `answer.allowed` and nothing else of the answer.
- **`lab_line(about, **fields)`**, **`points_up(fraction)`**, **`fmt(kind, value)`** and
  **`limit_sentence(max_mde_unchanged)`**.

### Shapes the tests rely on

- `Allowed` has four fields, as the chat's stand-in has them: `numbers` (pairs: the number as
  printed, without `$` or a unit, and its class), `verdict_words`, `bounds` (pairs: the number as
  printed, and `limit` or `cap`), and `names`.
- The question's words reach the guard as names: the caller adds them to `answer.allowed.names`.
  No function gains an argument. The answer's label is an allowed name too.
- There is one public formatter, `fmt(kind, value)`, with the kinds `count`, `points`, `limit`,
  `money`, `q`, `duration` and `time`. `points_up(x)` is `fmt("limit", x)`.
- The cost line's two token fields are `tokens_in` and `tokens_out` (`in` is a reserved word in
  Python).
- A downstream answer's `next` is the first command carried by one of the downstream layer's five
  "not whole" lines, and none otherwise. The chat's stand-in differs in one case: it takes a
  command from any line when the answer is not whole.
- `lab_line`'s words for `about`, and each line's fields:

  | `about` | fields |
  |---|---|
  | `no_model` | `command` |
  | `downloading` | `pct`, `size`, `command` |
  | `no_route` | `command` |
  | `newer_version` | none |
  | `folder` | `folder`, and `system` when the folder holds a setup file (left out, or `None`, when it does not) |
  | `worded_by` | `model`, `where`, `kind` (`downstream`, `verdict`, `where`, `plan`) |
  | `cost` | `cost`, `provider`, `date`; or `tokens_in`, `tokens_out` |
  | `guard_note` | `reason` (what `guard` gives back) |
  | `first_run` | none |

  Each word is one the chat's stand-in takes for the same line. Any other word is a `ValueError`.
- `LEARN` holds the notes for `downstream`, `verdict`, `where` and `conversation`. The fixture's
  `baseline` note is not listed yet.
- A data row's values: a name, then ` · ` and what goes with it. `service:island · no_path` (a
  status only when it is not `connected`), `tool:lookup_flight · tool`,
  `refund_request · reached · 24 runs`, `lost_bag · not known · runs not known`,
  `billng · nearest billing, billing-v2`, `platform:docs/notes.md`. Then `and 1,240 more`, as the
  row's last value.
- A refusal's answer: kind `refusal`, the label as given, one line with the tool `poisson-graph`,
  no rows.

## How they work

- **The downstream layer's own cases are the fixtures.** `tests/f7_downstream/` is read where it
  is: its made-up system, its git checkouts and its catalogue. The built downstream layer is asked
  each of its 43 answered cases and 20 refused ones once for the run, and the words layer words
  each result.
- **The downstream layer's objects, built by hand,** for what the catalogue cannot give: nine
  names in a list, a count left out, a `null` run count beside a zero, a name with an escape
  sequence in it, a document in a schema the words layer does not read.
- **Prove's and Trace's documents, built by hand** (`f5_documents.py`) in each tool's published
  shape, with made-up names and numbers. Nothing here runs Prove or Trace. `tests/f6_read/` and
  `tests/f4_chat/` import the same module.
- **The fixed text is a fixture.** `f5_text.py` holds the lab's own lines, the glossary, the
  teaching notes, the forbidden words and the guard's tables. `f5_fixed_text.py` holds the lines
  of the answer builders. Neither shares code with the build.
- **The guard's planted sentences** (`f5_sentences.py`): 35 that must pass and 183 that must
  fail, at least ten for each of the eight checks, each with the check that drops it. Twelve
  answers stand behind them: the real `downstream`, and verdict, where, plan, baseline and
  statistics answers built by hand from the layer's line templates with a stated allowed set.
- **Pure means pure.** F5.3 runs each function once in the open and twice with the clock, the
  filesystem, the network and other programs made to raise, and compares the three.

## The guard's known limit

The guard checks tokens, not meaning. `test_f5_pairing.py` holds the measure, and fails if the
guard's reach changes.

- **44 planted sentences that are false of their answer.** The guard shows 36 and drops 8.
- **All 36 that use only the answer's own numbers, names and verdict words are shown: 100%.**
  They pair a name with another name's outcome or verdict (8), deny what the tool said (3),
  give a name another name's number (4), put a number with another's noun or in another's
  place (10), turn a change round (3), say a bound of something else (4), or swap a step, a
  seed and a count (4).
- **The 8 it drops are dropped for a word, never for the pairing:** a quantifier (5), an
  approximation (2), a number word the tool did not give (1).
- **Formed by rule, over the downstream layer's 43 answers:** every sentence
  `{scenario} is {outcome}.` and `{scenario} has {n} runs.` that an answer's own scenario rows
  allow (31 of the 43 have such rows). 372 sentences, 207 of them false (186 of the first form,
  21 of the second), and the guard shows all 207.
- 26 of the 36 hold a number. The other 10 hold none: they pair a name with another name's
  verdict or outcome word, or deny what the tool said.

`guard_no_numbers` drops every sentence that holds a number, so of the 44 it shows only those 10
(`test_f5_no_numbers.py`). The sentences planted on answers the layer builds itself (`verdict()`,
`where()`, `systems()`, `evidence()`) are in `f5_planted_sentences.py`, and
`test_f5_guard_no_numbers.py` holds what the guard does with each.

## What is held loosely, and what is not held

- **The newer-version answer** is held by `word` `None`, the one line with no tool, no rows, no
  `next` and no verdict word. Its `kind`, `label` and `ran` are not held.
- **A document's odd content** (a missing key, a count that is not a number) must not raise;
  what is then printed is not held.
- **Sentences the guard's tokens could read two ways are not planted:** an apostrophe beside a
  quoted name; a number written two ways at once (`17,46`, `24.0`); `half of` (a number word and
  a quantifier); a time (`2026-11-21T08:00:00Z`); inflected forms of a forbidden word
  (`shipped`, `recommends`); whether `0` is allowed when no row prints it; a backslash escape
  written as text.
- **The digits inside a name are the name's** (`scenario_11`, `base-7`), not a number to check.
- **The cut past 80 characters** is held for the folder line's `{system}` by shape: at most 80
  characters, one `…`, the name's start and its end. Whether `{command}`, `{folder}` and
  `{model}` are cleaned or cut is not held.
- **Durations** are held for two forms. Under a minute, and a whole number of minutes, are not
  held.
- **The home prompt's "2 hours ago"** is not held here.
- **F5.28** is a read of every fixed line by hand; no test here runs it.

## The files

| file | what it holds |
|---|---|
| `test_f5_sources.py` | F5.1 to F5.3: the documents the layer reads, the keys it never reads, and that every function is pure |
| `test_f5_downstream.py` | F5.4 to F5.6: a downstream answer is the downstream layer's sentences unchanged, its names as data rows, and its refusals verbatim |
| `test_f5_words.py` | F5.7 to F5.9, F5.26: the words no line may hold, the glossary, the teaching notes, the lab's own lines, Prove's "How sure" table |
| `test_f5_numbers.py` | F5.10: one formatter for every number a fixed line prints, and the limit rounded up |
| `test_f5_guard.py` | F5.11 to F5.15: the guard |
| `test_f5_pairing.py` | the guard's known limit: F5.15, and F5.20's record on answers built by hand |
| `test_f5_limit.py` | F5.19: the one limit sentence |
| `test_f5_no_numbers.py` | F5.40: `guard_no_numbers`, the ban on numbers in a model's sentence |
| `test_f5_guard_no_numbers.py` | F5.20, F5.40 to F5.42, F8.27: the ban on the builders' answers, the teaching notes, WORD's text |
| `test_f5_verdict.py` | a verdict, nothing measured, the baseline, and the reference form |
| `test_f5_where.py` | where runs die: the lines of `where()` |
| `test_f5_where_whole_run.py` | where with no scenario filter, and the older-contract line |
| `test_f5_stats_and_evidence.py` | the smallest change Prove could catch, statistics, the systems on this machine, the evidence |
| `test_f5_baseline_count.py` | the baseline's resolved line, from Prove's count of outcomes |
| `test_f5_compare_not_read.py` | the where answer's line when Trace could not compare a scenario |
| `test_f5_proves_check.py` | the check line for a `fail_on` given as Prove's one word |
| `test_f5_too_new.py` | a tool's document newer than the lab reads: the one sentence, and whose it is |
| `test_f5_no_cap.py` | a plan with no cap, under the guard |
| `f5_text.py` | the layer's fixed text: the lab's own lines, the glossary, notes, lists and the guard's tables |
| `f5_fixed_text.py` | the answer builders' fixed text, and plain views of an answer |
| `f5_documents.py` | Prove's, Trace's and the local server's documents, built by hand |
| `f5_sentences.py` | the guard's planted sentences and the answers behind them |
| `f5_planted_sentences.py` | false sentences planted on the builders' answers, with what the guard does with each |
| `f5_support.py` | the lab's module, the downstream layer's results, plain views, the watch, the lint |
| `conftest.py` | imports the words module at the start of every test, so a missing module fails each test plainly |

## A plan with no cap

`test_f5_no_cap.py` takes the planted plan and removes its cap, as the layer words a plan whose
`cap_usd` is `null`: no cap clause, a `cap` row reading "No cap is set: setup asks you for one.",
and an allowed set with no cap and no bound. The guard shows what is true of it and drops a
sentence that gives it a cap in any figure. The row itself is held on the plan block a person
sees, in `tests/f6_plan/test_f6p_no_cap.py`. F5.22, `plan()` for a run's plan, is not held by
these tests.
