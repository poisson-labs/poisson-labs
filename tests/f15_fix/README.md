# The fix plans' tests: fix and prove

These tests hold the fix plan's automated checks, FP.1 to FP.44 and FP.46, and the fix job's
other behaviour (capture, keys, Trace's events, the old side's code, prices, printed commands,
runs in flight). FP.45 is a check by hand. Every test starts by importing `poisson_labs.fix`, so
when the module is missing each one fails for that one reason.

No test runs Prove, Trace or a model, reads a key, spends, or reaches the network beyond the
loopback address. Prove and Trace are stood in from their published documents (below). `git` is
real: the developer's folder is a real checkout.

## Run them

    PYTHONPATH="$PWD/src" python -m pytest tests/f15_fix

From the repo's top, one Python at a time, 3.11 to 3.13. macOS or Linux. A run takes about four
minutes. `-m unit`, `-m server`, `-m git`, `-m mcp` and `-m chat` run one lane; `-m waits` the
tests that wait on a tool's release.

| needs | tested with |
|---|---|
| `pytest` | 9.2.0 |
| `poisson-contract-tests` (this repo's `contract-tests/`, installed) | 1.1.4 |
| `poisson-graph` (the run layer is written for real when a job ends) | 0.1.0 |
| `mcp` (the tests' own MCP client) | 2.3.0 |
| `git` | 2.33 or later |
| the lab's own server, words, chat and MCP server | this repo's |

## What the tests hold

- **The module.** The fix module's code is importable as `poisson_labs.fix`, with nothing
  started.
- **The words.** A fix plan is worded by `words.plan(plan)`; the fix check's answer by
  `words.fix_check(fix, comparison, *, names=True)`; what `/stats` prints after it by
  `words.fix_stats(fix, plan, *, names=True)`. `comparison` is O33's document, or `None` when the
  job made none.
- **What `/fixcheck` and the `fix_check` tool ask.** Each may read O33 for the fix's own
  comparison. FP.44 is held as: no request but GETs of O47, O48 and that O33.
- **The `fix_check` tool** returns `poisson.mcp.fix_check/1` with the keys `schema`, `untrusted`,
  `worded_by`, `result`, `answer`, `lists`, `refusal`, `ran`, `trimmed`, then `trace` (Trace's
  document whole), then `comparison` (`{name, verdict, sentence}`).
- **Trace's exit codes** (FP.26), as Trace prints them at `7ce655c`: every answer exits 0, *too
  small to tell* among them, and ends the job `done`; any other exit ends it `failed` with
  Trace's last line, the comparison still made.
- **The recorder's seam.** The fix job reaches the open recorder at
  `poisson_labs.server.engines.recorder`: `can_record(folder)` gives `(True, None)` or
  `(False, <reason word>)`; `record(*, tapes, scenarios, environ, cap_usd=None, script=None)`,
  with `tapes` the job's `tapes/<side>`, gives a session with `environ` (variables for Prove's
  child) and `close()`. The seam has one shape for fix plans and pinned tests.
- **A conversation that did not resolve** is one whose outcome is one the setup declares other
  than its success outcome. Trace gets one `--event` for each such outcome that a conversation of
  either run ended with (`test_f15_fix_check_events.py`). A conversation with no outcome is not
  counted.
- **The old side's size.** O20 and O23 take an optional `old_replicates` (a whole number, 1 or
  more) for kind `fix`; `/plan fix` takes `--old-size N`; after *too small to tell*, `next` is the
  `/plan fix` command with `--old-size {guidance.repeats}`.
- **Prove's refusal as JSON**: a `poisson-prove.sweep/1` document on standard output with exit 1,
  verdict `refused`, `sentence`, `replicates_needed`, `offered`, `earlier_run`,
  `earlier_replicates`, `next`. A baseline too short to pair with is told apart by `earlier_run`
  not null.
- **The file a sweep loaded its target from**: `target_file`, an absolute path at the top level
  of a run's `sweep/1` document. With no such key the job goes on.
- **A scenario's own files.** A scenario file is one that a `[[scenarios]]` table's optional
  `files` matches: a list of glob patterns relative to the setup file's folder. A setup with the
  key on no scenario declares none. Nothing is read from a `[scenarios] files` key, which a
  `poisson.setup/2` file cannot hold beside its tables.

## The tests that wait on a tool's release

A test marked `waits` reads the tool's output from a file under
`tests/action_loop/documents/prove/` that holds what the tool prints today, so it stays red on a
correct lab until the released output replaces the file:

| check | tests | waits on | the file to replace |
|---|---|---|---|
| FP.12 | `test_fp_12_both_sides_refused_…` | `replicates_needed` in Prove's refusal as JSON | `refusal_underpowered.json` |
| FP.14 | `test_fp_14_…` | `earlier_run` in the same document | `refusal_baseline.json` |
| FP.21, FP.28's sixth row | `test_fp_21_…`, `test_fp_28_row_6_…` | the file a sweep loaded its target from | `run_extra.json` |

Each file holds `{"stdout", "stderr", "exit"}` as Prove prints a refusal today (nothing on
standard output; the sentence and a `next:` command on standard error), or, for `run_extra.json`,
the keys a run's document carries beyond today's (none). `@NEEDED@`, `@OFFERED@`, `@RUN@`,
`@EARLIER_REPLICATES@`, `@MAX_MDE@` and `@TARGET@` are filled in by the stand-in. When Prove
ships, the file is replaced by what Prove then prints, and the tests go green with no other
change. `refusal_text_only.json` is FP.13's and stays as it is: a refusal that carries the
number only in a command's text. The files are the action loop's one set, beside the shared
stand-in, and the experiments' tests read the same two refusals (EX.6 `refusal_underpowered.json`,
EX.7 `refusal_text_only.json`), so one edit at a Prove release turns FP.12, FP.14 and EX.6 green
together. `$POISSON_PROVE_DOCUMENTS` names another folder to read them from.

## FP.29 and FP.32 on the lab's own recorder

FP.29's first two tests and FP.32's six take their recorder from `World(recorder="build")`: the
lab's own recorder at the seam, behind `f15_recorder.Watched`, which forwards every call and
writes it down (`sessions`, `closed`, `spent`, `sealed`). So a fix job has one path: it always
seals its tapes through the recorder at the seam. FP.29's third test runs with no recorder.

- **The world** (`World(recorder="build")`) commits one more change to the fixture repo: the
  setup's `openai` host row points at `f15_provider.py`, a stand-in provider on loopback that
  prices every call at $0.10 (50 000 input tokens of `gpt-4.1`). Nothing leaves the machine and
  nothing is spent. The world re-accepts the setup file it changes: a file edited after it was
  accepted is unaccepted, and no plan on it is ready.
- **The stand-in Prove** (`f15_prove.py`), given `POISSON_LABS_GATEWAY`, opens an episode for each
  conversation, makes one model call through the gateway and closes the episode, as the harness's
  rollout does; the gateway decides which conversations are taped.
- **What a job must do on the recorder**, each held by FP.29's first test: put
  `POISSON_LABS_SETUP` in the `environ` it hands `record` (the export's own copy of the setup for
  the old side); close each side's session; read the side's rows and salt through Prove's reader
  and call `recorder.seal(tapes=, rows=, run=, salt=)`, which is what writes `tapes.json` and the
  tapes' outcomes; and pass `cap_usd`: the plan's cap on the old side, and on the new side the cap
  less the old side's gateway's `spent_usd`, in decimal.
- **A system that cannot be recorded.** FP.29's second test gives the system a model client built
  on a fixed address, which is what makes the recorder's `can_record` say `cannot_record`. Such a
  fix is not planned ready: its calls would not pass the gateway, so it does not fall back to a
  run that is not recorded.
- `f15_recorder.Recorder` (the stand-in) stays for tests that only need tapes for the fix record
  to list.

## Scenario files (FP.10, FP.46)

The world's `scenario_files` switch (`f15_support.py`) writes `files = ["scenarios/refunds.toml"]`
into the `refund-simple` table and `files = ["scenarios/orders.toml"]` into `order-status`
(`DECLARED`), or the patterns `declares` gives, commits the files with the setup at the old
commit, and re-accepts the setup as changed. It fails loudly if a table is not there.

| FP.46 holds | tests (`test_f15_scenario_files.py`) |
|---|---|
| `scenarios/*.toml` on one scenario: an edit to `scenarios/orders.toml` gives `setup_changed` | `test_fp_46_a_star_matches_a_file_in_its_own_folder` (unstaged, staged, committed since); `..._a_star_matches_every_file_of_that_folder_it_names` (2) |
| and an edit to `scenarios/deep/orders.toml` does not | `test_fp_46_a_star_does_not_cross_a_folder` (one folder down and two; three ways each); `..._a_star_matches_within_the_name_only` |
| `scenarios/**/*.toml`: both give `setup_changed` | `test_fp_46_two_stars_match_across_folders` (no folder between, one, two; three ways each); `..._two_stars_still_hold_the_rest_of_the_pattern` |
| a declared file deleted in the working tree gives `setup_changed` | `test_fp_46_a_declared_file_deleted_in_the_working_tree` (declared by its path, a star, two stars; three ways each) |
| a renamed file is matched by its old path | `test_fp_46_a_declared_file_renamed_to_a_name_no_pattern_matches` (three ways); `..._an_undeclared_file_deleted_or_renamed_is_planned` |
| `files` on no scenario: ready, `scenarios/` included | `test_fp_46_with_files_on_no_scenario_a_change_under_scenarios_is_planned` (three ways) |
| nothing else makes a file a scenario file | `test_fp_46_a_tracked_file_beside_a_declared_one_is_not_a_scenario_file` (three files, three ways); `..._a_scenario_with_no_files_has_none_of_its_own`; `..._a_file_with_a_new_time_and_the_same_bytes_is_not_a_change` |

**A renamed file needs git asked without rename detection.** With git's default, `git diff
--name-only <old commit>` gives a staged or committed rename by its new name alone, so the old
path, the declared one, is never named. The two cases that hold it fail on a fix plan that asks
that way.

**Planted mistake 21 has two halves:** a pattern taken as a literal name, and a pattern matched
from the checkout's top. The first is held here. The second is held by PR.77 alone
(`tests/f10_checks/test_f10_scenario_files.py`): in every world here the system's folder is the
checkout's top, and the fix plan answers `old_commit_unknown` for a system anywhere else, so no
test here can tell the two apart.

**The pattern rule** (`test_f15_glob_rule.py`), each pattern matched whole against a changed
file's path from the setup file's folder:

| pattern | matches |
|---|---|
| no `/` | in the setup file's folder only, never further down |
| `*` | any run of characters inside one path segment |
| `**` | any number of segments, none too |
| `?` | one character, never a `/` |
| `[...]` | one character of the class, never a `/` |
| ending in `/` | everything under that folder |
| starting with `!` | nothing: it is refused, in a plain sentence |

**A file git does not track yet** (`test_f15_untracked_files.py`): a new file never staged is in
no `git diff`; one a pattern matches is `setup_changed` all the same, one no pattern matches or
git ignores is planned, and with `files` on no scenario nothing under `scenarios/` is a scenario
file.

## What the lab offers the tests

- **`poisson_labs.fix`**, importable with nothing started.
- **The server** (everything `tests/f0_server/README.md` says, and):
  - O20 with `kind: "fix"` takes `failing_from`, `max_mde`, `scenarios`, `base`, `cap_usd`,
    `where` and `old_replicates`; `arm` with it is 400 `bad_request`, `wrong_field`. The plan is
    named `<system>-fix-<n>`, and carries `sides` (`{old, new}`, each Prove's dry-run document),
    `sweep` (the new side's), and `fix` with its own keys. `not_ready` is `{reason, sentence,
    next, names}`.
  - **O47** `GET /systems/{system}/fixes` and **O48** `GET /fixes/{fix}` (by name or id), with
    the fix record: the record keys, then exactly `system`, `plan`, `started`, `failing_from`,
    `scenarios`, `old`, `new`, `baseline`, `max_mde`, `same_seeds`, `left_out_by_choice`,
    `verdict`, `direction`, `trace`, `comparison`, `recorded`, `stopped`, `ran`, `not_read`.
  - A fix job's folder holds `fix_check.json`, `diff.json`, `check.json`, the old side's sweep
    file, `tapes/<side>/` and `tapes.json` when it records and, while it runs, `old/`.
    `tapes.json` is `poisson.lab.tapes/1`: `{schema, tapes: [{side, file, sha256, bytes,
    scenario, config_hash, seed, run}]}`, `run` the side's Prove run; a pin made from the fix
    reads its tapes through it.
  - `poisson_labs.server.engines.recorder`, the recorder's seam.
- **How it reaches the tools.** As the local server does: `poisson-prove`, `poisson-trace` and
  `git` by name on `PATH`. A run's salt is read through Prove's reader,
  `poisson_prove.store.Store(root).manifest(run_id).run_salt`.
- **The words**, in `poisson_labs.words`, with its `Answer`, `Line` and `Row` and their `refs`.
- **The MCP server** lists `plan` and `fix_check`. It reads the address and the token from the
  lab's home (`POISSON_LAB_HOME`), and calls as the `mcp` client.
- **The chat** in script mode takes `/plan fix`, `/fixcheck [NAME]` and `/stats`, calls as the
  `chat` client, and reaches model access by the names the chat's tests use
  (`poisson_labs.model.choose(environ=, state_dir=)`, `RouteRequest`, `route(request, cancel=)`).

## How they work

- **A world** (`f15_support.World`): the contract fixture, loaded and served in the test's own
  process by the server's own loader (`tests/contract/local_server.py`, as it stands). The
  developer's folder is the fixture's repo, a real checkout of six commits; every run of the
  fixture is said to have run on its HEAD; the selecting run's rows are laid so that two of its
  four scenarios hold a conversation that did not resolve; and the working tree holds an
  uncommitted change to `agent/app.py`.
- **The stand-in Prove** is the action loop's one stand-in, `tests/action_loop/prove_cli.py`,
  shared with the experiments' and pinned tests (its README says what it does once for all
  three), with this folder's fixture, `f15_prove.py`: `sweep`, as a dry run and as a run, from
  one control file a test writes; every other verb is the loader's own stand-in's. The fixture
  writes down what it made of each sweep: the scenarios it resolved, the files its command line
  named with their text, a digest of every file in its working folder, what it printed, the run
  it made, and when that run started and ended. Four things real Prove cannot say today are
  marked STAND-IN in it: which scenarios a sweep runs (every scenario id on its command line or
  in the text of a file the command line names; none means all), a cost stop (as the loader's
  stand-in), the run a sweep made, and the release files above.
- **The stand-in Trace** (`standins/trace_cli.py`) prints, for `fix-check`, the document a test
  chose, byte for byte, with the exit code the test chose. The documents (`documents/trace/`,
  written by `f15_documents.py`) are in `fix-check/2`'s own key order and layout, with Trace's seven
  `cannot_say` sentences verbatim. Trace prints no key that starts with an underscore; one
  document here carries some, saying something else, to hold that none is read.
- **The recorders** (`f15_recorder.py`): the stand-in `Recorder`, and `Watched`, the lab's own
  recorder with each call across the seam written down, with a stand-in model provider on
  loopback (`f15_provider.py`) behind the setup's host row.
- **Prove's reader of a manifest** is added to the loader's stand-in reader by the world, and
  every call of it is written down.
- **A git that writes down what it is asked** (`World.watch_git`), then runs the real one.
- **A tap** (`f15_tap.py`): a loopback server in front of the real one. The MCP server and the
  chat run as child processes with a lab home whose address is the tap's, so each request they
  make is seen from outside them, and each answer is the real server's.
- **The chat's model** is the chat tests' own stand-in (`tests/f4_chat/f4_model.py`, through
  `tests/f4_chat/f4_site/`), answering ROUTE from a script a test writes. The words are the real
  ones.
- **The words tests** build records by hand around the fixture documents and work the expected
  text out from templates of their own, in decimal.

## What is held loosely, on purpose

- **Where a line breaks.** The lead and the counts line are printed as one line joined by a
  colon; whether they are one `Line` or two is not held. A row's values are compared joined.
- **Sentences with no fixed wording:** the not-ready line's own words around the reason's
  sentence; the `records` row's sentence after `nothing: `; the `old code` row when `base` names
  the commit; the `fix_check` tool's one sentence when there is no fix record; the stopped line.
  Each is held by what it must and must not hold.
- **`next` commands** are held by their start and what they must carry (`/plan fix … --old-size
  N`, `/pin NAME`, `/plan pin …`, `/where SCENARIO …`), not word for word.
- **The reference form** (`names=False`) is held to hold no name, the same numbers and word as
  the chat's form, and a `Ref` for the selecting run. Its exact words are not held here.
- **`not_ready.next`** for `no_baseline` and `baseline_too_small` is held to name a baseline
  plan (and Prove's number), not a form.
- **`ran`** is held to name both commands, each with the store it read (`--store`), and no other
  path of this machine.
- **A comparison's `files`** is the local server's; here only that the changed file is among them.
- **How the scenarios reach Prove** (arguments, or a sweep file) is the lab's choice, but for the
  old side's run, which names one file in the job's folder.

## What is not tested, and why

- **The export after the server stops under a job** (found at the next start). The loader has no
  way to end a server without ending its job as `poisson down` does.
- **`--from` left out** of `/plan fix` (the newest comparison with a conversation that did not
  resolve, else the baseline run) has no check.
- **Progress while a job runs.** Only its end state is held: both sides' conversations counted,
  and Prove's two spends added (with FP.25).

## The files

| file | holds |
|---|---|
| `test_f15_plan.py` | FP.1 to FP.17 |
| `test_f15_scenario_files.py` | FP.46 |
| `test_f15_glob_rule.py` | the pattern rule |
| `test_f15_untracked_files.py` | a scenario file git does not track yet |
| `test_f15_job.py` | FP.20 to FP.29 |
| `test_f15_record.py` | FP.30 to FP.33 |
| `test_f15_words.py` | FP.18, FP.34 to FP.40, and the reference form |
| `test_f15_mcp.py` | FP.19, FP.41, FP.42 |
| `test_f15_chat.py` | FP.43, FP.44, and FP.40 in the chat |
| `test_f15_capture.py` | a fix job stops when its first conversation captured no step of the agent |
| `test_f15_capture_missing.py` | a fix plan whose capture package is not installed is not ready |
| `test_f15_approved.py` | a fix check runs on the setup file its plan was made from, on both sides |
| `test_f15_what_more_it_says.py` | the limit on model calls and the "any answer" line, under a fix check's result |
| `test_f15_child_keys.py` | a fix job's Prove holds no key |
| `test_f15_fix_check_events.py` | the events a fix job names to Trace's `fix-check` |
| `test_f15_old_target.py` | the old side's code is checked before anything is spent |
| `test_f15_priced.py` | a fix plan and the measured price of a conversation (PP.28, PP.31) |
| `test_f15_ran_store.py` | a fix's printed commands name the store they read |
| `test_f15_runs_in_flight.py` | a fix check's two runs, by their names, while the job goes |
| `test_f15_sources.py` | where each side's price came from |
| `f15_support.py` | the world, git by the tests' own hand, snapshots, the clients as child processes |
| `f15_documents.py` | Trace's documents and the records built by hand; writes `documents/trace/` |
| `f15_tap.py` | the tap |
| `f15_recorder.py` | the stand-in recorder, and `Watched`, the lab's own recorder at the seam |
| `f15_provider.py` | a stand-in model provider on loopback, behind the gateway |
| `f15_prove.py` | this folder's fixture for the action loop's one stand-in Prove (`tests/action_loop/`) |
| `standins/` | the stand-in Trace, and the git recorder |
| `documents/` | Trace's fix-check documents (Prove's refusals and run extras are the action loop's, `tests/action_loop/documents/prove/`) |
| `conftest.py` | imports the module at the start of every test |
