# F10's tests: pull request checks

These tests hold the lab's pull request check: its 77 invariants, PR.1 to PR.77. PR.1 to PR.75
and PR.77 are automated; PR.76 is a check done by hand (below). Tests only: the code under test
is `poisson_labs.github` and `poisson_labs.result_file`, and every test fails at its start when
either is missing.

A disagreement between a test and the behaviour it describes is a defect to raise. Never bend a
test to fit.

## Run them

    PYTHONPATH="$PWD/src" python -m pytest tests/f10_checks

From the repo's top, one Python at a time, 3.11 to 3.13. macOS or Linux: setup's tests use a
pseudo-terminal. `-m unit`, `-m workflow`, `-m run`, `-m server` and `-m journey` run one lane.
No test calls GitHub, registers a runner, adds a workflow to any repo, runs Prove, Trace or a
model, reads a key, spends, or reaches the network beyond this machine's loopback.

| needs | tested with |
|---|---|
| `pytest` | 9.2.0 |
| `PyYAML` (the tests parse the workflow file with it; the lab itself imports no YAML library) | 6.0.4 |
| `poisson-graph` | 0.1.0 |
| `poisson-contract-tests` (this repo's `contract-tests/`, installed) | 1.1.5 |
| `git` | on `PATH` |

## Behaviour these tests hold that GitHub does not document

- **The status description's length.** GitHub documents no limit for a status's `description`.
  The lab keeps it to 140 characters as its own rule; PR.76 checks that GitHub takes a real
  status of that length.
- **The commit a status names, by event.** A `pull_request` run's `head_sha` is the pull
  request's head SHA. A `push` run's, and a baseline's, is the commit simulated. A hand-started
  check (`workflow_dispatch` with `pr`) has `GITHUB_SHA`, the commit the workflow was started on,
  and the head comes from `GET /pulls/{n}`. GitHub's documentation does not say what `head_sha`
  is for a `pull_request` run: PR.76 confirms it.
- **A run cancelled for a newer one.** GitHub's run has no field that says so. On an interrupt of
  a `pull_request` check the command asks `GET /pulls/{n}` once: a head that has moved posts
  `superseded`, otherwise `stopped`. PR.49 allows that one call.

## Other choices these tests hold

- The result file's `pr` is `{number, branch, commit, base_branch, base_commit, merge_base}`, with
  no `title` and no `url`: the title is never read.
- PR.59's green line, `{system} resolved {a} of {b} conversations.`, reads `outcomes.successes`
  of the sweep's `rows`, from the `outcomes` Prove prints for a finished sweep.
- The journey's sandbox maker and the stand-in GitHub are test support in this folder, not
  `examples/pull-request-sandbox`.
- An ending before the system is registered (`hosted_runner`, `not_on_base`,
  `settings_not_read`, `wrong_commit`, no server) posts under `poisson / <slug>`. The slug is read
  from `poisson.toml` in each folder the process's `POISSON_SYSTEMS` names, for the name only,
  never for a cap.
- The calendar month that counts spending is the local server's clock's (its `Date` header, the
  `created_at` it stamps), never the runner machine's own: PR.53 moves the loader's clock.
- The summary's first block is F5's verdict lines, and a name inside one may stand in a code
  span.
- PR.68: with text turned on, `content/` holds O40's prompts and outputs and no error's message.
- PR.32's declared scenario file is one that a `[[scenarios]]` table's own `files` names; the
  setup's tables stay as they are.
- Setup takes `y` as yes to a baseline on each push, and the word `secrets` to pick the repo's
  GitHub secrets.

## What the code under test must offer

- **Three commands**, through `python -m poisson_labs`: `poisson github setup`, `poisson github
  run`, `poisson open FILE`.
- **`poisson_labs.github`**, with `report(result_folder)`, which returns `None` and does nothing.
  **`poisson_labs.result_file`**, with `read_result(path) -> records`; the server's
  `engines.read_result` is that function.
- **`poisson_labs.words`**: `status_line(comparison)` (O33's document; the scenarios not run are
  its `tested.not_run`), `status_note(reason)` for a reason whose line has no slot, and
  `verdict` and `limit_sentence` as they are. How `status_note` takes its slots and how `summary`
  is called are not held: every slotted line and every summary is read off a run.
- **The lab home**: `POISSON_LAB_HOME`, else `~/.poisson/lab/`, holding `service.address`,
  `service.token` and `install`. The run uses the server at `service.address` when it answers;
  with no such file it serves the home itself for the length of the command and writes no address
  file.
- **The run's calls** carry `X-Poisson-Client: action`, the contract's version, the token, the
  install's id, and an `Idempotency-Key` on a call that makes or starts something; O24's key is
  one per system, run id and attempt.
- **Watching**: the first O26 follows O24 at once, and 10 seconds lie between one O26 and the
  next. The tests lay a job that has ended when first read, so a run takes a second.
- **The month** is the server's clock's, never the machine's own (PR.53 moves the loader's
  clock): every time the server stamps, on the plan this run just made and in the `Date` header of
  each answer, is read from that one clock.
- **GitHub**: `GITHUB_API_URL` is used whole, with any path it holds (`/api/v3`).
- **What a run leaves**: the summary appended to the file `GITHUB_STEP_SUMMARY` names; each
  system's result in `$RUNNER_TEMP/poisson-result/<slug>/`.
- **A scenario file** is one that a `[[scenarios]]` table's optional `files` matches: a list of
  glob patterns relative to the system's folder. `[scenarios] files` is not read.
  `test_pr_32_a_pull_request_that_edits_a_declared_scenario_file_gets_setup_changed` lays a setup
  whose `refund-simple` and `order-status` scenarios each carry their file.
- **The local server, beyond what `tests/f0_server/` holds**: O24 from `action` starts only a plan
  `action` made, and its `started` has `by.id` `action`; a compare job pairs its arm with the
  baseline's run (`--pair-with`) at the baseline's replicates; a system registered by `action`
  keeps its Prove store under `<home>/stores/<slug>/`; O8 from `action` writes the registration,
  with `accepted_at` the commit time of `poisson.toml`'s last change, and the run layer; O42's job
  files what `read_result` gives under `<home>/imports/<manifest sha256>/`, and an imported
  comparison is served as the change that was imported.

## How they work

- **Lane U** (`-m unit`): `poisson_labs.words` and the repo's own files, in process.
- **Lane W** (`-m workflow`): `poisson github setup` at a pseudo-terminal in plain lines
  (`TERM=dumb`, `NO_COLOR`), in a real git checkout of the contract fixture's system. The driver
  (`f10_support.setup`) answers each question by what the question says, not by its place, and
  writes down the order they came in. The file it wrote is read as text and parsed with PyYAML.
- **Lane N** (`-m run`): `poisson github run` as a child process, in a real git clone, with the
  variables GitHub Actions sets for a step and a made-up token. GitHub is `f10_support.GitHub`,
  an HTTP server on loopback that answers the three GitHub calls the run makes, keeps every
  request, and refuses a status GitHub would refuse (a fifth state, a description over 140
  characters). The local server is `f10_backend.Backend`: the shared contract tests' fake
  backend, answering a scripted baseline, plan, job, comparison and check in the built server's
  own shapes, with DWN1's answer to the `pull_request` question taken from the contract fixture's
  own and rewritten per test. F7's sentences are worked out by `tests/f7_downstream/f7_words.py`,
  which shares no code with the code under test. The child is watched (`f10_child.py`): every
  connection and name lookup is written down and anything beyond loopback is refused; `git` on
  its `PATH` is a wrapper that writes down each command line.
- **Lane S** (`-m server`) and **lane E** (`-m journey`): `f10_world.py`. The contract fixture,
  loaded and served in the test's process by the lab's own local server through its loader
  (`tests/f0_server/f0_support.py`'s `Lab`), with the action loop's shared stand-in Prove
  (`tests/action_loop/prove_cli.py`) and this folder's fixture for it, `f10_prove.py`. The
  runner's workspace is the system's own folder; its lab home names that server.

## The files

| file | invariants | lane |
|---|---|---|
| `test_f10_setup.py` | PR.1 to PR.18 | W, G, U |
| `test_f10_status.py` | PR.37 to PR.42 | U |
| `test_f10_not_seen_dates.py` | the count and the days of what was not seen, in the status and the summary, under each setting of a file | N, U |
| `test_f10_no_version.py` | why a full run has no agent version, in its summary and in that of a check against it | N |
| `test_f10_run.py` | PR.19 to PR.24, PR.27, PR.28, PR.30 to PR.35, PR.43 to PR.49 | N, G |
| `test_f10_spend.py` | PR.50 to PR.54, PR.56, PR.58, PR.59 | N, G |
| `test_f10_summary.py` | PR.60 to PR.69, and PR.73's lane N half | N, U |
| `test_f10_served.py` | PR.25, PR.26, PR.29, PR.36, PR.55, PR.57; the server's halves of PR.27 and PR.73 | S, G |
| `test_f10_file.py` | PR.70 to PR.72 | S |
| `test_f10_journey.py` | PR.74, PR.75 | E |
| `test_f10_scenario_files.py` | PR.77 | N, G |
| `test_f10_glob_rule.py` | the pattern rule (below) | N, G |
| `f10_text.py` | the fixed text, and what a status line must read | |
| `f10_support.py` | git repositories, the stand-in GitHub, the runner, the setup driver, lane N's scene | |
| `f10_backend.py` | the stand-in local server and its documents | |
| `f10_world.py`, `f10_prove.py` | the real local server's world, and the fixture for the shared stand-in Prove | |
| `f10_child.py` | what runs round the command in a child | |
| `conftest.py` | looks for the two modules at the start of every test | |

## A scenario's own files (PR.77)

15 tests in `test_f10_scenario_files.py`, lanes N and G. The system checked is `cs-billing`, set
up in `billing/` of the checkout with the fixture's setup under its own name, and `files` on one
of its scenarios.

| PR.77 holds | tests (`test_f10_scenario_files.py`) |
|---|---|
| a system below the top, `scenarios/*.toml` on one scenario: editing `<folder>/scenarios/orders.toml` gets `setup_changed` | `test_pr_77_a_pattern_is_matched_from_the_systems_folder`; `..._any_file_of_the_folder_the_pattern_names_is_a_scenario_file` |
| editing `scenarios/orders.toml` at the checkout's top does not | `test_pr_77_a_file_of_that_name_outside_the_systems_folder_is_not_its_scenario_file` (at the top, twice, and under another folder that ends in the system's path); `..._another_systems_file_matches_none_of_this_systems_patterns` (two systems, each way) |
| neither does `<folder>/scenarios/deep/orders.toml` | `test_pr_77_a_star_does_not_cross_a_folder_of_the_system` (2); with `**`, `..._two_stars_match_across_the_systems_folders` (2) |
| a pull request deleting a declared file gets `setup_changed` | `test_pr_77_a_pull_request_deleting_a_declared_file_gets_setup_changed` (by its path, by a star); renamed, `..._renaming_a_declared_file_...`; added, `..._adding_a_file_a_pattern_matches_...` |
| a scenario with no `files` has none | `test_pr_77_a_system_with_files_on_no_scenario_has_no_scenario_files` |

A check that still read `[scenarios] files` fails PR.32's test and every `setup_changed` case
here. Lane N's local server is the stand-in, so the harness's loader is not in these tests.

## Not automated: PR.76

**PR.76** is done by hand: on a sandbox repo outside Poisson Labs' own, with a runner of the
tester's choosing, a person drives steps 1 to 8 of the journey on a real pull request and reads
the status, the summary and the opened result as a first-time user. Only a real GitHub, a real
runner and a person show that the status is taken, that the link opens the summary, and that the
result reads right. Three things wait on it and nothing else can confirm them: that GitHub takes
a 140-character description, that a `pull_request` run's `head_sha` is the pull request's head,
and that the artifact's zip opens with `poisson open` as downloaded.

## Tests that stand on other parts of the lab

These hold what the check needs from code outside this module. None is faked.

| invariant | stands on | where |
|---|---|---|
| PR.25, PR.26 | the local server keeping a system the `action` client registered outside the checkout: its Prove store under `<home>/stores/<slug>/`, the registration and the run layer written afresh by O8, `accepted_at` from the setup file's commit time | F0, F7 |
| PR.29 | the local server pairing a compare job's arm with the baseline's run, at the baseline's replicates | F0 |
| PR.44 | Prove's `check/1` carrying `passed`. The contract fixture's own `check/1` holds `failed` and no `passed`; the stand-in's documents hold both | Prove |
| PR.36 | the server making a plan whose dry run Prove's gate refused not ready, with Prove's own line, where the dry run would otherwise be a 503 `tool_failed`; Prove's refusal is an `error:` line with no document | F0, Prove |

## What is held loosely, on purpose

- **Setup's questions** are held by what each must say (the default labels, the setup file's
  cap, the default branch, the key's name), by their order, and by what a refused answer does:
  never by their wording. The tests type `y` for a baseline on each push and the word `secrets`
  for the repo's secrets.
- **Setup's diff** is held to show added lines with a leading `+` and removed ones with `-`.
- **What setup says after a `y`** is held by its two fixed lines, the baseline command, and a
  word for each of the four things a runner needs.
- **`status_note`'s slots and `summary`'s call** are not held (above). The summary's layout is
  held by its heading, its four parts' headings in order, and what each part must and must not
  hold; not by its tables' form.
- **A name inside one of F5's lines** in the summary may stand in a code span: the first block is
  F5's lines, and a name is printed only inside a code span. The tests read the first block with
  backticks taken out.
- **A status whose line cannot fit 140 characters even without its bracket** (an event's name
  over about 60 characters) is not held: nothing else in the line is ever cut, and nothing says
  what gives.
- **`too small to tell` with a check that did not pass** is not held: two rules of the status
  table both claim it.
- **The cut of a long summary** is held by its size, the fixed line, and no row of a list after
  it or cut short.
- **An imported comparison's two runs** are held by what they serve, not by their names.
- **`poisson open`'s link** is held to be an address of the local server's.
- **The exit code of a cancelled run** is not held.

## What is not tested, and why

- **The imported change's page** ("Opened from a result file · not simulated on this machine",
  the Code tab's line, the Transcript's line) is the dashboard's to draw and its tests' to hold.
  What the page is served is held here (PR.72).
- **`poisson doctor` on a runner** has no invariant here.
- **A draft pull request** starts no job by the workflow's own `if:` (PR.17); the command is not
  run for one.
- **The clock inside the command.** The month is the server's clock's; lane N moves the stand-in
  server's clock and lane S the loader's.

## The pattern rule

`test_f10_glob_rule.py`, 20 tests, lanes N and G, on the scene of `test_f10_scenario_files.py`
(`cs-billing` in `billing/`). Each pattern is matched whole against a changed file's path from
the system's folder.

| pattern | matches |
|---|---|
| no `/` | in the setup file's folder only, never further down |
| `*` | any run of characters inside one path segment |
| `**` | any number of segments, none too |
| `?` | one character, never a `/` |
| `[...]` | one character of the class, never a `/` |
| ending in `/` | everything under that folder |
| starting with `!` | nothing: it is refused, in a plain sentence |

A pull request that changes a file a pattern matches gets `setup_changed` and no plan; one that
changes only files no pattern matches, a file of that name at the checkout's top included, is
planned and started.
