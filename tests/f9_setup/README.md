# F9's tests: setup into poisson.toml

These tests hold `poisson_labs.setup` (the reader that proposes a `poisson.toml` for a person's
own repo, and the drift check that keeps it current), `poisson_labs.setup_skill` (the skill a
coding agent follows), and what the server, the commands and the MCP server do with them
(F9.1 to F9.50).

## Running

    PYTHONPATH="$PWD/src" python -m pytest tests/f9_setup

From the repo's top, with `poisson-contract-tests` (this repo's `contract-tests/`),
`poisson-graph` 0.1.0, `mcp` 2.3.0 and `pytest` installed for that Python, and `git` on PATH.
Give `PYTHONPATH` as a full path: the tests start `poisson` in other folders. No test runs Prove,
Trace or a model: the server is the contract fixture served by the loader of `tests/contract/`
with its stand-ins, in the test's own process. The network is touched only on loopback.
`test_f9_10_..._on_each_python` also runs `python3.11`, `python3.12` and `python3.13` when they
are on PATH. A run takes about 25 minutes: the command tests drive real pseudo-terminals.

Every test starts by importing `poisson_labs.setup` (`conftest.py`), so where the module is
missing each one fails for that one reason.

## How the tests reach the lab

- **The reader** (`propose`, `pending`) is called in this process and, where what it opened,
  started, imported or tried on the network matters, in a child Python under an audit hook
  (`f9_support.watched`).
- **The server** is `Served`: the contract fixture's base scene through the loader's
  `start_backend`, with F9's two engines bound by name. A recording proxy sits in front of it,
  and its address is the home folder's `service.address`, so every command a test starts
  reaches the server through it and every call is seen as a contract call id.
- **The commands** run as `python -m poisson_labs`, with input not a terminal, or in a
  pseudo-terminal one key at a time (`f9_support.Term`): the key alone, and Enter after it only
  when the command waits for a whole line.
- **The coding agent** is a scripted MCP client over stdio (`mcp` 2.3.0).
- **The repos** are made up (`f9_repos.py`), one per shape the reader knows (the OpenAI client's
  chat calls, the OpenAI Agents SDK's runner, the Anthropic client's message calls) and one
  outside them. Each knows the lines it planted, so a test says which `path:line` a finding
  must cite without reading the reader's own answer to find out.

Lanes: **U** in this process; **S** through the served lab; **G** in a git checkout; **C** the
commands, at a pseudo-terminal or with input piped; **M** the MCP client.

## What the tests hold beyond the invariants

| What | Where it is held |
|---|---|
| The typed cap is written `[cap] usd = <amount as typed>`, the table the harness loader requires; the proposal's empty cap is a bare `[cap]`. A file "holds no cap" when it has neither `[cap] usd` nor `[sweep] cap_usd`, so the contract fixture's file stays accepted | `with_cap`, F9.11, F9.12, F9.14, F9.16, F9.34 |
| `poisson up`'s own server process binds `propose` and `pending` before it serves; importing the server leaves them `None` and `serve()` binds nothing; the server tests bind them through the loader's `engines=` | `Served`, `test_f9_30_poisson_up_binds_the_two_engines` |
| The shapes: the proposal `{schema, system, text, blocks, recordable, keys, read}`; `read {whole, stopped, limit}`; `recordable {value, which, cited}`; blocks `system`, `scenarios`, `outcomes`, `cap`, each `{block, key_lines, confirm, findings, not_found}`; a finding `{what, value, cited}`; a change's `key` is its decision key; its `evidence` a list of `{what, value, cited}`, the first `what: "change"` holding its one sentence; a change that cannot be placed has `hunk: null` and the could-not-place sentence as that first item; the skill's bytes are `poisson_labs/setup_skill/SKILL.md` | throughout |
| The written file holds every table the harness's loader requires, each in one block (`system`, `entry`, `model`, `capture`, `hosts`, `sweep`, `depends` in block 1; `scenarios`, `axes` in 2; `outcomes`, `rule` in 3; `cap` in 4), and loads in `poisson_labs.harness.setup.load_setup`. The values of keys the repo gives no evidence for (`[sweep]`'s `t_unit`, `horizon`, `replicates`; a host row's `location`, `field`, `format`) are not held | F9.11, F9.16 |
| O10 refuses a key's value (a string of the form `sk-…`, `sk-ant-…`, `sk-proj-…`), an absolute path (starting `/`, `~/` or a drive letter), a `..` segment, a 40-hex commit and an RFC 3339 date-time, each one `{line, key, sentence}`, the value never repeated | F9.17, `test_f9_graph_check.py` |
| `--skill` writes `.claude/skills/poisson-setup/SKILL.md` (Claude Code), `.agents/skills/poisson-setup/SKILL.md` (Codex), `.cursor/skills/poisson-setup/SKILL.md` (Cursor); `generic` prints the text and writes nothing | F9.32 |
| F9.20's moments held here: the chat opening, a plan built (O20), the MCP `setup` tool and `poisson setup`; `poisson doctor` is not a moment; O6, O7 and O9 count pending changes read-only. The Setup page and the pull request run are held by the dashboard's and the GitHub check's own tests | F9.20 |
| F9.38: one test on the demo repo, read from the keyless demo's wheel (`poisson_labs_demo`); the two reference apps are measured at the measured run, not here | F9.38 |
| `poisson approve`'s plan screen and the `setup` tool's result are held by F6's plan tests; here only F9's part: the decisions come before `Run it? [y/N]`, what is sent and in what order (O12, then O23, never O24 before), the registration (O8 once, `accepted_at` null) and the refusals | F9.35, F9.36 |
| A repo's own simulated customer is the function a scenario file names in a `customer` field (`"module:function"`, read as data); a model client reached from it on a fixed address gives `recordable {value: false, which: "customer"}` citing that client's line; with no such field the customer is the harness's | F9.41 |
| O8 registers a folder with no `poisson.toml` under its name made a slug (`[system] name`), O11 runs on it, and O12 writes the first file | F9.14, F9.16, F9.30 |
| A binary file is known by its name (an extension the reader does not parse) and never opened; a data file that holds NUL bytes is dropped and nothing in it is found | F9.5 |
| The lab keeps the accepted text as `.poisson/lab/accepted.toml`, written beside every move of the registration's digest (O12, O14, O13's citation write, O17), so `poisson approve` can show only the changed decisions as a diff | F9.35 |

## The invariants, and their tests

| Invariant | Lane | Tests (file) |
|---|---|---|
| F9.1 no network | U | `test_f9_1_*` (read): the five fixtures with the network made to raise, a child that tries none, the source's imports |
| F9.2 nothing of the repo runs | U | `test_f9_2_*` (read): the booby-trapped repo, the source holds no exec, eval or loader |
| F9.3 only git | G | `test_f9_3_*` (read): `ls-files` or `rev-parse` only, in a checkout; nothing in a folder that is none; tracked and untracked, not ignored |
| F9.4 `.env` | U, S | `test_f9_4_*` (read): no value in what the read gives, names in `keys`; no log line or written file holds one, through the server |
| F9.5 what is never opened | U | `test_f9_5_*` (read), in a checkout and in none |
| F9.6 the limit | U | `test_f9_6_*` (read) |
| F9.7 every finding cites | U | `test_f9_7_*` (read) |
| F9.8 outside the table | U | `test_f9_8_*` (read) |
| F9.9 two candidates | U | `test_f9_9_*` (read) |
| F9.10 the same bytes | U | `test_f9_10_*` (read), hash seeds and each Python |
| F9.11 four blocks | U | `test_f9_11_*` (blocks) |
| F9.12 the cap | C | `test_f9_12_*` (blocks): on screen, seven answers refused, `A` stops |
| F9.13 a skip leaves no file | C | `test_f9_13_*` (blocks), each block |
| F9.14 all four: O12 once | C | `test_f9_14_*` (blocks) |
| F9.15 not a terminal | C | `test_f9_15_*` (blocks), `init` and `setup` |
| F9.16 passes O10, loads | S | `test_f9_16_*` (file): O10, the change library at $0, the tables the harness's loader requires, the harness loader |
| F9.17 O10 refuses | S | `test_f9_17_*` (file), the nine plants and what is no problem |
| F9.18 O14 writes its hunk | S | `test_f9_18_*` (file) |
| F9.19 who writes the file | U | `test_f9_19_*` (file) |
| F9.20 when pending runs | U, S | `test_f9_20_*` (drift), `test_f9_36_the_setup_tool_without_check_is_a_moment` (agent) |
| F9.21 a hand edit is kept | S | `test_f9_21_*` (drift) |
| F9.22 placed against the file | S | `test_f9_22_*` (drift) |
| F9.23 cannot be placed | S | `test_f9_23_*` (drift) |
| F9.24 `alters` | U | `test_f9_24_*` (blocks) |
| F9.25 citation-only | S | `test_f9_25_*` (drift): a moved line, a renamed file, a moved value |
| F9.26 a race | S | `test_f9_26_*` (drift) |
| F9.27 a new scenario, a new tool | S | `test_f9_27_*` (drift) |
| F9.28 a skip | S | `test_f9_28_*` (drift) |
| F9.29 the basis | S | `test_f9_29_*` (drift) |
| F9.30 never blocks | S | `test_f9_30_*` (drift), with `poisson up`'s binding of the engines |
| F9.31 never the cap | U | `test_f9_31_*` (blocks) |
| F9.32 the skill's file | C | `test_f9_32_*` (agent), three clients and `generic` |
| F9.33 the skill's text | U | `test_f9_33_*` (agent) |
| F9.34 unaccepted | S | `test_f9_34_*` (agent) |
| F9.35 `poisson approve` | C | `test_f9_35_*` (agent), with the accepted text kept in `accepted.toml` |
| F9.36 the MCP client | M | `test_f9_36_*` (agent) |
| F9.37 accepted after a citation write | S | `test_f9_37_*` (drift) |
| F9.38 measured | U | `test_f9_38_*` (measured), on the demo wheel |
| F9.39 the trial | | not a test: a counted trial of a real coding agent, five sessions on the demo repo and five on one reference app, scored with every transcript |
| F9.40 hands-on | | not a test: a person sets up a repo of their own by each route |
| F9.41 recordable | U | `test_f9_41_*` (read) |
| F9.42 O17 keeps it accepted | S | `test_f9_42_*` (drift) |

## What some tests need besides the lab

- `test_f9_16_h4_the_written_file_loads_in_the_harness_loader` loads the written file in
  `poisson_labs.harness.setup.load_setup`.
- `test_f9_38_on_the_demo_repo_the_read_finds_the_first_three_decisions` reads the airline repo
  from the keyless demo's wheel, `poisson_labs_demo`.
- The MCP tests (`test_f9_36_*` that call the `setup` tool) and `poisson approve`'s tests need the
  `setup` tool and `approve`'s plan screen.

## The reader on a conversation's app (F9.43 to F9.49)

In `test_f9_reader.py`, on a made-up repo of their own, `f9_desk.py`: a parcel courier's support
desk, shaped like an Agents SDK app that plays a conversation one turn at a time. Every name in
it is made up and nothing is copied from any repo.

    desk_turn.py                  the turn function, reply(history, message)
    svc-backend/courier/          the package, under a root whose name is not an identifier:
                                  agents.py (built as Agent[<type>](...), the model read from
                                  the variable the harness sets, four ways to hand off),
                                  checks.py (two functions carrying the SDK's guardrail
                                  decorators), tools.py, context.py
    svc-backend/ledger.py, web.py a module beside the package; a runner call inside a class
    scenarios/*.toml              one file per scenario

`desk(folder, ...)` changes one thing at a time and knows the lines it planted.

| Invariant | Lane | Tests (`test_f9_reader.py`) |
|---|---|---|
| F9.43 a guardrail is never an entry | U | `test_f9_43_a_function_carrying_the_sdks_guardrail_decorator_is_never_an_entry` (called and bare, input and output); `test_f9_43_the_same_function_without_the_sdks_decorator_is_a_candidate_whatever_its_name` (no decorator; a decorator of the same name that is the repo's own) |
| F9.44 a package root inside the repo | U | `test_f9_44_an_import_found_under_one_folder_is_followed_and_that_folder_is_the_pythonpath`; `..._under_two_folders_shows_both_and_proposes_neither`; `..._that_resolves_from_the_repos_top_writes_no_pythonpath` |
| F9.45 the runner on a conversation's agent | U | `test_f9_45_a_runner_on_an_attribute_bound_only_to_agents_is_recognised` (`Agent[<type>](...)` and `Agent(...)`); `test_f9_45_an_attribute_bound_once_to_something_else_is_not_recognised` |
| F9.46 the model | U | `test_f9_46_*`: the text on a check's agent, on an agent reached through a handoff, the fallback when there is none, two texts; the variable read three ways |
| F9.47 a call or a conversation | U, S | `test_f9_47_*`: one parameter, two (four forms), any other count; the file loads in the harness with persona and goal; none made up, and O10 passes |
| F9.48 what counts as not resolved | U | `test_f9_48_a_caught_tripwire_that_returns_text_is_guardrail_blocked_then_the_provisional_endings` (input and output, a literal and a name); `test_f9_48_the_conversations_outcomes_load_in_the_harness` |
| F9.49 the proposal names its own repo | U, G | `test_f9_49_every_depends_table_names_no_repo_or_the_systems_own_name`; `test_f9_49_in_a_checkout_holding_only_the_proposal_the_working_tree_ask_is_answered` (through `poisson up`'s own process, so the change library is the real one) |
| the whole proposal on the desk | U | `test_f9_43_to_f9_48_on_the_whole_desk_the_read_finds_how_it_is_called_its_scenarios_and_its_outcomes` |

F9.38's test compares `[entry] kind`, `[entry] pythonpath`, `[conversation] turn_target` and
`[model] requested` beside `[entry] target`, since the demo repo is a conversation entry.

None of the tests above reads a scenario's `files`: they pass with it written on every scenario
and with it left out. F9.47 holds that a persona and a goal the records do not give are named in
the scenarios block's "not found".

The proposal for a conversation entry is held to load in the harness's loader (F9.47, F9.48), as
`test_f9_16_h4_the_written_file_loads_in_the_harness_loader` holds a call entry's. A proposal
that writes a key the loader refuses turns all three red. `files` on a `[[scenarios]]` table is
a key the loader takes (`harness/setup.py`, `SCENARIO_FILES`).

Left open, so not asserted: the `what` word of the finding that names a package root (the tests
find it by its value, the folder); which of several imports' lines it cites (any one, with the
first line of the module it resolves to); the words of a "not found" item (it names what was
looked for and the coding-agent route, and its `what` holds `kind`, or its text `persona` and
`goal`).

## Each scenario's files (F9.50)

In `test_f9_scenario_files.py`, on the repos of `f9_repos.py`.

| F9.50 holds | Lane | Tests (`test_f9_scenario_files.py`) |
|---|---|---|
| each `[[scenarios]]` table the proposal writes names the file its record came from, relative to the folder | U | `test_f9_50_each_scenario_the_proposal_writes_names_the_file_its_record_came_from` (three shapes); `..._records_read_from_several_files_each_get_their_own`; `..._the_path_is_relative_to_the_setup_files_folder_not_the_checkouts_top`; `..._in_a_folder_that_is_no_checkout_the_files_are_written_too` |
| and the file passes O10, and loads where F9.16's does | S, U | `test_f9_50_the_proposed_file_with_its_files_passes_o10` (three shapes); `..._the_written_file_with_its_files_loads_in_the_harness_loader`; `..._loads_in_the_change_librarys_reader` |
| a pattern matching no file is one problem `scenarios.files`, with a fixed sentence, the pattern not repeated | S | `test_f9_50_a_pattern_that_matches_no_file_is_one_problem_with_the_fixed_sentence` (seven patterns); `..._a_pattern_that_matches_a_file_of_the_folder_is_no_problem` (nine); `..._each_pattern_is_checked_on_its_own_and_a_scenario_with_no_files_is_not_checked`; `..._a_file_git_ignores_is_not_one_of_the_folders_files`; `..._a_file_reached_through_a_link_that_leaves_the_folder_is_not_matched` (a file, a folder); `..._o10_writes_nothing_when_it_checks_the_patterns` |
| an absolute or `..` pattern is F9.17's problem | S | `test_f9_50_a_pattern_that_points_outside_the_repo_is_s5s_problem` (four): F9.17's own sentence for that value, once, and no second problem |
| a scenario with no `files` is not checked | S | `test_f9_50_a_setup_with_files_on_no_scenario_is_not_checked`, and the scenario between two in `..._each_pattern_is_checked_on_its_own...` |
| a scenario file renamed with its content unchanged is one pending change, `alters: "meaning"`, never citation-only | S | `test_f9_50_a_renamed_scenario_file_is_one_meaning_change_and_is_not_applied` |

The O10 tests lay `files` on the proposal's text by hand (`with_files`), so they hold O10 apart
from what the proposal writes.

These tests hold only a path, `*` within one segment and `**/` across segments. The other forms
are held in `test_f9_glob_rule.py` (below). Not held: O10 on a name no system has yet (there is
no folder to match in), an empty list, an empty pattern, and a `files` that is not a list of
strings (the harness's loader refuses that one, `tests/f11_runs/test_f11_scenario_files.py`).

## One rule for a scenario's `files` patterns

`test_f9_glob_rule.py`, lanes U and S. Every pattern is matched whole against a file's path from
the setup file's folder, and letters match by case.

| pattern | matches |
|---|---|
| no `/` | in the setup file's folder only, never further down |
| `*` | any run of characters inside one path segment |
| `**` | any number of segments, none too |
| `?` | one character, never a `/` |
| `[...]` | one character of the class, never a `/` |
| ending in `/` | everything under that folder |
| starting with `!` | nothing: it is refused, in a plain sentence |

| test | holds |
|---|---|
| `test_a_pattern_matches_the_paths_the_rule_gives_it_and_no_other` (20 patterns) | the rule itself, `poisson_labs.scenario_files.matches`, on paths alone |
| `test_a_path_outside_the_setup_files_folder_matches_no_pattern` | a path git gives from a checkout's top is taken from the setup file's folder first; one outside it matches nothing |
| `test_the_patterns_of_a_setup_are_each_scenarios_own_and_nothing_else` | only a `[[scenarios]]` table's `files` holds patterns |
| `test_a_pattern_of_the_rule_that_matches_a_file_of_the_folder_is_no_problem` (6), `..._that_matches_no_file_is_the_one_problem` (7) | the setup's check reads the forms above by the rule |
| `test_a_pattern_that_starts_with_an_exclamation_mark_is_one_problem_with_a_plain_sentence` (4) | one problem at the `files` line under `scenarios.files`, its own sentence, the pattern not repeated, not matched as well; such a file is not accepted |
| `test_an_exclusion_is_a_problem_of_the_text_itself_whatever_the_folder_holds` | under a name that is no system yet, an exclusion is still a problem |

Not held: what the check says of a pattern under a name that is no system yet (there is no
folder to match in; the lab matches none), and two patterns of one list that both match nothing
(the lab gives one problem for each).

## The variable the agent's key is read from

`test_f9_model_key.py`, lanes U and S. A `[model] client` that is a framework
(`openai_agents`) talks to a provider's host, and the `[[hosts]]` row is named for the provider
(`openai`). The key's variable is that row's `env`; a client that is no framework is named for
its host. The server's default list of keys names it.

## Other files

| File | Holds |
|---|---|
| `test_f9_accept_loads.py` | accepting a setup file runs the loader check the setup check runs |
| `test_f9_loader_check.py` | the setup check (O10) holds a file to the loader a run uses |
| `test_f9_graph_check.py` | O10 holds the file to Graph's own reader too |
| `test_f9_init_existing.py` | `poisson init` in a folder that already holds a `poisson.toml` |
| `test_f9_init_first_conversation.py` | after the file is written, `poisson init` asks whether to run one conversation |
| `test_f9_a_command_says_when_it_starts_the_server.py` | a command that starts the local server says so |
| `test_f9_approve_key_after_a_question.py` | a plan `poisson approve` makes again gets a key this shell has |
| `test_f9_init_capture_package.py` | the capture package's command, as the file that names its instrumentor is written |
| `test_f9_doctor_run_needs.py` | `poisson doctor` where the capture package or a model's key is missing, and what the server says of the keys |
| `test_f9_key_typed_ahead.py` | a key typed before the question's key is read is kept |
| `test_f9_keys_name_keys_only.py` | the read's `keys` names keys, never the model's variable |
| `test_f9_drift_provisional.py` | a provisional value is not what the file is behind on |
| `test_f9_drift_scenarios_apart.py` | a new scenario file is placed when the rows and the axis are apart |
| `test_f9_sweep_follows_the_entrys_kind.py` | when the entry changes kind, `[sweep]` goes with it |
| The agent's `paths` name what the entry plainly brings in: the repo's own modules its imports reach and the files they open to read by a name written out, each a finding `file found` (or `folder found`, for a folder the agent uses more than three files and most of) with its line. The setup file, a scenario's own file, an environment file and what git ignores are never named | `test_f9_files_found.py` |
| A change of `agent.paths` keeps every path of the file that is still there and adds what it does not cover | `test_f9_keeps_a_persons_paths.py` |
| A change of the outcomes is the whole block written again where Poisson wrote all of it, and otherwise one worked into what the person wrote; never placed over their comment, or where the success would be a guess | `test_f9_changed_replies_are_placed.py` |
| Several fixed replies, none a word for success: no `success` and no `default` proposed, and `init` lists them and asks | `test_f9_which_reply_is_success.py` |
