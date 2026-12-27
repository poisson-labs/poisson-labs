# The keyless demo's tests

Tests for the keyless demo (`poisson_labs.demo`) and for `poisson look` (`poisson_labs.look`):
the invariants KD.1 to KD.67, KD.71 and KD.72. (KD.68 to KD.70 are the dashboard's pages, in
`tests/f0_dashboard`.)

**A disagreement between a test and the lab is a defect to raise. A test is never bent to fit.**

No test calls a model, spends, reads a key file or reaches beyond this machine. The demo the
tests run is a fixture in this folder: a made-up airline agent with small tapes in the lab's
open tape format. The checks that can only be held against the real recording, the public airline
repo or the wheel on PyPI are here too, marked as waiting.

## Readings these tests hold

- The lab requires `poisson-labs-demo` at one exact version (KD.1), beside the requirements
  `tests/f1_distribution` holds.
- The demo's baseline and its one conversation run Prove with `--salt` set to the recording's salt
  (the side's `manifest.json`), so the conversations asked for are the taped ones. The comparison
  is paired with the baseline, as any comparison is.
- The lab's `PROMPT.md` and `docs/for-agents.md` name the package's own version at every commit.
  `{version}` is the reference text's placeholder and is never left in the repo's copy, so KD.29
  holds at every commit.
- O8 with `{demo: true}` is sent the folder the command runs in as `dir`, and the copy is laid at
  `<dir>/<system>`. Contract 1.2 writes it down.
- KD.31's list of British spellings is `BRITISH` in `test_kd_prompt.py`, until a shared check
  holds one.
- The look's one write is the proposed `poisson.toml` in its own copy. `tests/f9_setup`'s
  `test_f9_19_only_o12_o14_o13s_citation_write_and_o17_write_poisson_toml` allows that write.
- The open harness's rollout module imports none of the system's code when it is imported; its
  process is prepared at the first conversation. Real Prove's dry run imports the sweep's target,
  so KD.36 could not hold otherwise.
- KD.35's untracked key file is one git ignores, since KD.38 puts every other untracked file in
  the look's copy.
- A file that `git diff-index` lists, but whose bytes equal the commit's, is no edit.
- The proposed `poisson.toml` the look writes in its copy is kept out of the copy's own list of
  edits, so "your last change" is about the person's edits alone.
- `poisson demo` and `poisson look --demo` are one command. On the demo's free replay it asks
  nothing: the server still starts no plan by itself (KD.16), and the command asks for both
  starts itself, only while the plan it was given replays recorded replies, lists no key, is
  estimated at $0, and the folder is the demo as laid (KD.62): the lab's home on this machine says
  it laid the folder, and the folder holds the shipped files, `poisson.toml` among them, with or
  without the demo's one edit, and nothing else. Anything else is asked about as before, and is
  not started unless both the input and the output are a terminal.
- The verdict word the command prints is Prove's own word in capitals (`worse`, `safer`,
  `unchanged`). The command prints no detection limit and no figure in points (KD.60); the limit
  sentence is the chat's, the MCP result's and the page's (KD.19).
- Step 6's conversation is the first pair, in the order the server lists a comparison's rows,
  of the first scenario Prove called worse, that ended in the success outcome before the edit
  and in another after it. Its quoted words are held to be part of what that conversation's
  record holds, cut to at most 240 characters.
- The screen has `Look:` lines on steps 1, 2 and 4, the steps that leave something to look at.
- With `--work` the demo is the throwaway it was: no browser, the folder removed, and the ending
  the "For agents" prompt quotes.

## Run them

From the repo's top, one Python at a time, 3.11 to 3.13, this folder by its path:

```
POISSON_LABS_INDEX=/path/to/wheels PYTHONPATH="$PWD/src" python -m pytest tests/keyless_demo
```

Lanes are markers: `-m unit`, `-m server`, `-m chat`, `-m git`, `-m network`, `-m fresh`.
`-m "not waits"` leaves out the tests that wait.

| needs | tested on |
|---|---|
| `pytest` | 9.2.0 |
| `poisson-contract-tests` | 1.1.7, editable, from this repo's `contract-tests/` |
| `poisson-graph` | 0.1.0 (the real change library: the demo's reach is its own answer) |
| `mcp`, `jsonschema` | 2.3.0, 4.26.0 |
| `opentelemetry-api`, `opentelemetry-sdk`, `httpx`, `requests`, `openai` | the open harness's own dependencies; the fixture agent uses the OpenAI client |
| `git` | 2.39 or later |
| `POISSON_LABS_INDEX` | the folder of wheels the distribution tests name (`tests/f1_distribution/README.md`), with `hatchling`. Two tests build the lab's wheel and install it from that folder and no other source (KD.1, KD.29); without it they fail and say so |

About eight minutes a Python. The chat and look tests drive real pseudo-terminals. Every world
starts the local server on a free port, so files can run beside each other.

## Without the modules

Every test starts by importing `poisson_labs.demo` and `poisson_labs.look` (`conftest.py`).
Without them each test fails inside its own call with
`ModuleNotFoundError: No module named 'poisson_labs.demo'`. Nothing errors at collection or in a
fixture: no fixture does anything until the two modules are there.

## What waits, and on what

Red on a right build until the thing exists, and never faked green. Each carries
`@pytest.mark.waits(...)` with what it waits on.

| test | waits on |
|---|---|
| `test_kd_wheel.py::test_kd_1_the_real_demo_wheel_is_the_version_the_lab_requires` | the recorded demo run, built into the wheel `poisson-labs-demo`, installed |
| `test_kd_wheel.py::test_the_real_demo_wheel_holds[kd_2]`, `[kd_3]`, `[kd_4]`, `[kd_5]`, `[kd_6]`, `[kd_7]` | the same |
| `test_kd_wheel.py::test_kd_8_the_real_wheels_patch_applies_and_changes_exactly_the_one_file` | the same |
| `test_kd_wheel.py::test_kd_8_the_real_wheels_repo_is_the_public_repo_at_its_source_commit` | the airline repo made public, with a checkout of it on this machine named by `KD_DEMO_SOURCE`; and the real wheel |
| `test_kd_wheel.py::test_kd_9_the_real_wheel_is_under_pypis_size_and_the_size_is_filed` | the wheel as built for PyPI, named by `KD_DEMO_WHEEL` |
| `test_kd_real.py::test_kd_3_the_real_design_was_stated_before_the_recording` | the real wheel |
| `test_kd_real.py::test_kd_13_on_the_real_recording_the_four_runs_end_done_with_the_network_made_to_raise` | the real wheel, and Prove 0.5.0 on PyPI |
| `test_kd_real.py::test_kd_14_on_the_real_recording_planted_keys_are_read_by_no_run` | the same |
| `test_kd_real.py::test_kd_15_on_the_real_recording_every_call_is_on_tape` | the same |
| `test_kd_real.py::test_kd_17_on_the_real_recording_real_prove_says_worse` | the same |
| `test_kd_real.py::test_kd_17_on_the_real_recording_the_verdict_follows_the_runs` | the same |
| `test_kd_real.py::test_kd_18_on_the_real_recording_proves_own_seed_match_is_true` | the same |
| `test_kd_real.py::test_kd_19_on_the_real_recording_the_limit_is_proves_own` | the same |
| `test_kd_real.py::test_kd_20_on_the_real_recording_no_model_decided_an_outcome` | the same |
| `test_kd_real.py::test_kd_21_on_the_real_recording_two_fresh_folders_agree` | the same |
| `test_kd_real.py::test_on_the_real_demos_untouched_repo_the_setup_is_not_behind` | the real wheel |
| `test_kd_look.py::test_kd_36_under_real_prove_the_dry_run_imports_no_module_of_the_repo` | Prove on PyPI at the version the lab requires |
| `test_kd_look_demo.py::test_kd_48_on_the_real_recording_with_real_prove_the_verdict_is_proves_worse` | the real wheel, and Prove 0.5.0 on PyPI |
| `test_kd_fresh.py::test_kd_50_the_prompt_pasted_on_a_fresh_machine` (2 passes) | a release of `poisson-labs` that holds `poisson look`, and the demo wheel, on PyPI; and a run on two fresh machines, a clean Linux container and a clean macOS virtual machine (`KD_FRESH_MACHINE`, `KD_FRESH_HOSTS`) |
| `test_kd_fresh.py::test_kd_50_ctrl_c_at_each_step_leaves_the_machine_as_it_was` (3 steps) | the same |
| `test_kd_fresh.py::test_kd_50_killed_mid_plan_the_traps_folder_is_removed_when_the_shell_exits` | the same |

The tests in `test_kd_real.py` and `test_kd_fresh.py` need things outside this repo. Until they
exist, each fails on its first line, with a sentence that says what it waits on, and makes no
call. Once they exist, a failure there is the demo's or the recording's to answer.

Also waiting, in another folder: `tests/f9_setup/test_f9_measured.py::test_f9_38_…` reads the
real demo wheel's repo. It is not run against this folder's fixture.

By hand, and so not here: **KD.28** (an install on a clean machine, network off, no key, driving
journey A to the verdict) and **KD.51** (the page's prompt pasted into a real coding agent on a
person's own repo).

## What the lab must offer

A test reaches the lab through these alone.

| what | held by |
|---|---|
| `poisson_labs.demo` and `poisson_labs.look` importable | the two modules every test imports first |
| the lab's `pyproject.toml` requiring `poisson-labs-demo==<one version>` | KD.1 |
| the installed demo found as `importlib.resources.files("poisson_labs_demo")` (`repo/`, `change/` with one `*.patch`, `tapes/base`, `tapes/change`, each with its `manifest.json`, `demo.json`) and its version as `importlib.metadata.version("poisson-labs-demo")` | `test_kd_wheel.py`; `tests/f9_setup`'s F9.38 reads it the same way |
| O8 with `{demo: true, dir: <the folder the command runs in>}`: lays the demo down in `<dir>/<system>` and answers the system (201; 200 when it is already this demo); 503 `unavailable`, `demo_missing` with no wheel; a refusal that names `poisson --dir` when the folder is taken | `test_kd_lay.py` |
| `.poisson/lab/demo.json`, `poisson.lab.demo/1`: `{schema, demo, version, change_applied_at}` in that order | `test_kd_lay.py`, `test_kd_change.py` |
| O20 on a demo system: `kind` `smoke`, `baseline`, `compare`; `all: false` for the smaller comparison; the plan's `keys` `[]`, the recorded-replies sentence anywhere in the plan, `covers`, `not_ready` `{reason, sentence, …}` with `no_recording` | `test_kd_runs.py`, `test_kd_tapes.py` |
| a demo job's files: `spec/prove.toml` (`[cost] usd_per_rollout = 0`), `replay.json`, `diff.json`; `job.json`'s `failed` `{reason: "tape_miss", count}` | `test_kd_runs.py`, `test_kd_tapes.py` |
| the baseline and the one conversation run on the recording's salt (Prove's `--salt`), the comparison paired with the baseline (`--pair-with`) | `test_kd_runs.py` |
| what the Changes page is served (O7 or O19 in brief) naming the edit's label and file after the patch; the dashboard's script holding "edited by the demo" | `test_kd_change.py` |
| the chat: `/plan baseline` with `Run it? [y/N]` at a terminal, `/verdict`, and "1 Use the demo repo" on a first run; the MCP `job` tool | `test_kd_lay.py`, `test_kd_runs.py`, `test_kd_first_run.py` |
| `src/poisson_labs/for_agents/PROMPT.md` and `HANDOFF.txt`, in the wheel; `docs/for-agents.md` | `test_kd_prompt.py` |
| `poisson look [--work FOLDER] [DIR]`, and `poisson demo [--work FOLDER] [--no-open]` with `poisson look --demo` as the same command, in the command tree | `test_kd_look.py`, `test_kd_look_demo.py`, `test_kd_demo_*.py` |
| the six steps' screen: the opening sentence, headings `── N of 6 ── <title> ─…`, the closing `── Check it, then try your own ─…` with the change page's address `http://localhost:<port>/<system>/changes/<n>`; the fixed words are in `kd_demo.py` | `test_kd_demo_flow.py`, `test_kd_demo_screen.py` |
| the browser opened through `webbrowser` (so `BROWSER` names a stand-in), the server's port from `POISSON_LAB_TEST_PORT`, `security` found on `PATH` | `test_kd_demo_browser.py`, `test_kd_demo_yes.py` |
| `scripts/export_demo.py OUT`, run in the folder the demo ran in: writes `terminal.json`, `change.json`, `conversation.json`, `setup.json` and `manifest.json` into `OUT` and nothing else (the keys each holds are in `test_kd_demo_export.py`) | `test_kd_demo_export.py` |

## How they work

- **The fixture demo** (`fixture/demo/poisson_labs_demo/`): Poisson Air, a made-up airline agent
  in a conversation entry, three scenarios, two replicates, and twelve tapes. On the baseline
  every conversation ends resolved; with the planted change in `prompts/refunds.md` the refund
  scenario does not. `kd_wheel.build` zips it into a wheel at the version the lab requires and
  lays the wheel out as an install would. `fixture/make_fixture.py` is how the tapes were made
  (the open harness in record mode against `kd_provider.Provider`, a scripted provider on
  loopback); no test runs it.
- **The world** (`kd_world.World`): the lab's own local server through its loader
  (`tests/f0_server/f0_support.py`'s `Lab`), the fixture demo on the import path, the real change
  library (the loader's stand-in answers from the contract fixture for every folder, so it is
  taken out), a stand-in keychain that holds nothing, and the stand-in Prove.
- **The stand-in Prove** (`standins/prove_cli.py`) is built on the runs tests' stand-in
  (`tests/f11_runs`), which really runs the job's spec through the lab's rollout. It adds
  `--salt`, and a `diff` that is worked out from the two runs' own rows and never read from a
  file. Its arithmetic is made up; the verdict it prints follows
  the replayed runs, which is what the tests need of it. Real Prove's own verdict waits.
- **The wheel's checks** (`kd_wheel.check_kd_2` to `check_kd_9`) take a demo's folder as
  installed. They run on the fixture wheel today, and on the real wheel when it is installed.
- **The network made to raise**: in the server's process by an audit hook (`f11_support.watching`),
  and in every Python a run starts by `standins/netoff/sitecustomize.py`, which also writes
  down what was tried.
- **The look** (`kd_look.Looker`, `kd_repo.sample`): the lab's own `poisson look` as a child on a
  made-up machine, with the sample repo: planted global git settings whose hooks, filters,
  monitor and signing program each leave a marker, every module trapped, key-shaped markers in
  the environment and in ignored files, and a planted package index.
- **The stage** (`kd_demo.Stage`): `poisson demo` at a pseudo-terminal 92 columns wide on a
  made-up machine: a home folder whose path holds a made-up user name, the lab's server on a
  port of the test's own (stopped when the test ends), a stand-in browser and keychain that
  write down how they were called, and the request spy (`standins/look/spy`), which can hold the
  command before a request it is about to send or change what it reads of an answer. Every run
  of the look or the demo in this folder is given the stand-in browser: no test opens a page in
  the browser of whoever runs it.
- **The story demos** (`fixture/story/`, `fixture/story_better/`): Harbour Line, a made-up ferry
  support desk with four requests, ten conversations each, long goals and a rule file of its
  own, so that nothing the screen prints can come from the lab's source or from the airline
  demo. In the first the edit makes one request worse; in the second it makes one safer. A
  third, made in `conftest.py`, has an agent whose model the setup reader does not find.
  `fixture/make_story.py` is how their tapes were made (record mode against
  `kd_story_provider.Provider`, a scripted provider on loopback); no test runs it.
- **The real recording** is read where it can be: the `poisson-labs-demo` wheel installed in the
  environment, or the one in the folder of wheels (`POISSON_LABS_INDEX`), laid out as an install
  lays it (`kd_wheel.real`). A test that needs it fails and says so where there is neither.
- **The prompt** is held to the reference text to the character (`fixture/for_agents/`).
- **Markers.** Key-shaped markers are hunted in every byte the lab, Prove and the job kept,
  tapes decompressed and their bodies decoded.

## What is held loosely, on purpose

- Where a plan carries the recorded-replies sentence, and where the patch's path and command are
  said when the tree is not clean: anywhere in what the calls answer (the runs tests hold `says` the
  same way).
- Which call the Changes page reads the edit's label and file from: O7 or O19 in brief. Drawing
  the row is left to the dashboard's own tests.
- The first comparison's scenarios: every one. The smaller comparison's: at least the design's.
  Which scenarios a change reaches is F6.114's and the change library's.
- A refused O8's status (any 4xx, or 503) and reason word. Its sentence must name
  `poisson --dir`.
- The chat's screens round the demo's lines: the tests answer a first run's questions as they
  come and wait for `1 Use the demo repo`.
- The look's layout beyond its fixed sentences and part headings (`kd_look.py`).
- The demo's screen beyond its fixed words (`kd_demo.py`): each test reads the lines under a
  step's heading, joined as a wrapped sentence is read, and holds the values in them.
- Whether the server a demo started is still up after Ctrl-C in a run. No run's process may be.

## The files

| file | invariants |
|---|---|
| `test_kd_wheel.py` | KD.1 to KD.9 |
| `test_kd_lay.py` | KD.10 to KD.12 |
| `test_kd_runs.py` | KD.13 to KD.21 |
| `test_kd_change.py` | KD.22 to KD.25 |
| `test_kd_tapes.py` | KD.26, KD.27 |
| `test_kd_prompt.py` | KD.29 to KD.31 |
| `test_kd_look.py` | KD.32 to KD.46 |
| `test_kd_look_demo.py` | KD.47 to KD.49, on the throwaway demo (`--work`) |
| `test_kd_look_stays.py` | the demo that stays in its folder: what is left, run again, Ctrl-C, refusals, a server already up |
| `test_kd_demo_flow.py` | KD.52 to KD.57: the six steps in order, the `Look:` lines, what steps 2, 3, 5 and 6 print against the reader, the setup file, the plan and Prove |
| `test_kd_demo_screen.py` | KD.58 to KD.61: 92 columns, no home folder or user name, no figure, under 120 seconds |
| `test_kd_demo_yes.py` | KD.62 to KD.66: where the command starts a run itself and where it still asks, no key looked for, no terminal, the MCP client, a deleted demo's waiting plans |
| `test_kd_only_what_was_laid.py` | the folders `poisson demo` starts a run in without asking, those it asks about, and whose acceptance the lay keeps |
| `test_kd_says_what_next.py` | where the demo cannot go on, or waits: what it says and the one thing to do; run inside its own folder |
| `test_kd_not_the_demos_result.py` | which comparison `poisson demo` shows again when others were made after the demo's |
| `test_kd_demo_browser.py` | KD.67, KD.72: when the browser is opened, and the command run from uv's cache |
| `test_kd_demo_export.py` | KD.71: the export script's five pieces |
| `test_kd_fresh.py` | KD.50 (waits) |
| `test_kd_real.py` | KD.13 to KD.21 on the real recording and real Prove, and the laid setup file not behind its own repo (waits) |
| `test_kd_setup_current.py` | the lay keeps what an accept keeps, so the untouched demo's setup file is not behind |
| `test_kd_first_run.py` | the chat's first run on the demo, from "1 Use the demo repo" to the dashboard |
| `test_kd_pin.py` | a pin on the demo, on its recorded replies |
