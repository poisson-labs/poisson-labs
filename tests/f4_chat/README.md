# F4's tests: the terminal chat

These tests hold the lab's terminal chat, `poisson_labs.chat`: how `poisson` alone opens, the
banner, the screen, the loop of commands and free text, `/downstream`, teaching, `/help`,
`/doctor`, the home prompt and session history; then `/verdict`, `/where` and `/stats`, the
run screen, `/keys`, `/cloud`, the setup walk, and the rule that no person's name is sent to a
team container.

A disagreement between a test and the chat is a defect to raise. Never bend a test to fit.

F5's and F8's own tests sit beside these, in `tests/f5_words/` and `tests/f8_model/`. The
changes the chat makes to F2's tests are in `tests/f2_front_door/`. F4.49 and F4.63 are checks
by hand and have no test here.

## Run them

    PYTHONPATH="$PWD/src" python -m pytest tests/f4_chat

One Python at a time, 3.11 to 3.13. macOS or Linux: the tests use pseudo-terminals. A run takes
about ten minutes; two tests wait a second between sessions and take about a minute between
them. No test reaches the network, calls a model, spends, or writes outside pytest's own
temporary folders. A call to any address that is not this machine's is refused and recorded.

| needs | checked with |
|---|---|
| `pytest` | 9.2.0 |
| `poisson-graph` (F7 needs it, and `/downstream` asks F7) | 0.1.0 |
| `mcp` (`/doctor` reads its installed version, as `poisson doctor` does) | 2.3.0 |
| whatever the lab's package itself requires | |

The lab's package is found the way pytest's Python finds it: installed, or on `PYTHONPATH`,
which the tests hand on to every child process.

## What the tests need of the lab

- `poisson_labs.chat`, a module that can be imported. That is all the tests ask of it by name.
- `poisson_labs.cli:main` opens the chat when `poisson` is typed alone or with `--dir FOLDER`,
  called with an argument list and with none. `python -m poisson_labs` does the same.
- **In most tests the chat reaches F5 and F8 only by the names below.** In every child process
  these tests start, `import poisson_labs.words` gives `f4_words.py` and
  `import poisson_labs.model` gives `f4_model.py`: stand-ins. A chat that uses any other name of
  either module, or imports a module under either, fails here. The tests of `/verdict`,
  `/where` and `/stats` run the real `poisson_labs.words` instead (`f4_verdict_where.py`).
  - Of F5: `Line`, `Row`, `Worded`, `Answer`, `Allowed`, `Guarded`, `LEARN`, `GLOSSARY`,
    `FORBIDDEN`, `HOW_SURE`, `SCHEMAS`, `downstream(result, *, label)`, `guard(sentences,
    answer)`, `guard_no_numbers(sentences, answer)`, `lab_line(about, **fields)`, `points_up`.
    The learn item's key is `downstream`. `lab_line`'s fields are its slots by name (`command`,
    `folder`, `system`, `model`, `where`, `reason`, and `kind` or `whose` for the worded-by
    line); the stand-in takes any word for `about` that holds the line's own word, since F5's
    interface does not fix the words.
  - Of F8: the constants, `Choice`, `Usage`, `RouteRequest`, `RouteResult`, `WordRequest`,
    `WordResult`, `Command`, `LastAnswer`, `Model`, `choose(*, environ, state_dir)`,
    `route_system_text`, `word_system_text`, `cost_line`. `Command` and `LastAnswer` take any
    keywords: F8 names them and gives them no fields.
  - **Six more names of F8 the chat calls**, each with the keywords `environ` and `state_dir`:
    - `first_run_step() -> Step`: F8's lines under the header `setup · the model`, which is the
      chat's own, and its question when there is one.
    - `command(args) -> Step`: `/model` and its forms; `args` are the words typed after it.
    - `doctor_lines() -> tuple[str, ...]`: the lines `/doctor` adds.
    - `home_line() -> str`: the home prompt's model line.
    - `download() -> Download`: the lines a pull has for the chat, and its percent and size.
    - `choice() -> Choice`: the choice in use, which `cost_line` takes.
    - `Step` holds `lines` (printed as they are), `question` (a `[y/N]` question, or `None`) and
      `yes` (called with no argument when a `y` is typed at a terminal, and never otherwise; it
      returns the lines to print).
- A model's choice arrives as `RouteResult.command`, the command's name with its slash
  (`/downstream`), or `none`; its arguments as `RouteResult.args`. A model call takes `cancel`,
  an `Event`, as a keyword.
- **F7 is asked through `poisson_labs.downstream.answer`, looked up when it is called**, with
  the keywords `project`, `setup`, `question` and `now`. The tests put a recorder in its place.
- The four tools' versions are read from installed metadata (`importlib.metadata`), under
  `poisson-prove`, `poisson-trace`, `poisson-tasks` and `poisson-break`.
- The name of the variable F8 reads a key from is read from `model.json` in the chat's state
  folder, whose `key_env` holds it.
- `/doctor`'s facts are `poisson doctor`'s, line for line, for the folder acted in.

## How they work

- **In a child process, every time.** `poisson` is started three ways: `main(ARGS)`
  (`f4_call.py`), the `poisson` script as pip writes it, in the script folder of a small Python
  environment the tests make once per run, and `python -m poisson_labs`.
- **Three ways in.** `Box.script` gives the chat lines on a pipe: script mode. `Box.plain` types
  lines at a terminal with the output piped: plain lines. `Box.terminal` gives it a whole
  pseudo-terminal of a size, with `f4_screen.py` reading what it draws: the window, the
  scrollback, each cell's colours, which rows ran on at the right edge, the titles asked for,
  and every request for the alternate screen. It answers when the chat asks where the cursor
  is.
- **F5 and F8 are stood in** (`f4_words.py`, `f4_model.py`). The model is a stand-in too: it
  answers `route` and `word` from a script a test writes, can wait, fail or be cancelled, and
  writes down each request it was given. `f4_model_pull.py` is the same stand-in with a pull to
  ask about and a download to report.
- **F7 is the real one, with a recorder round `answer`** (`f4_downstream.py`). A test scripts
  what it answers, or lets the real F7 answer. Calls of poisson-graph's own downstream
  function are written down too.
- **The local server is stood in where a test needs one**: `tests/f6_read/f6r_backend.py`'s
  backend for `/verdict`, `/where` and `/stats` (`f4_verdict_where.py`), and `f4_run_server.py`
  for the run screen, its stop and the setup review. Both answer on loopback.
- **The child is watched** (`f4_site/sitecustomize.py`): every file opened, every rename,
  removal and new folder, every program started, every network call with whom it was for, and
  the modules loaded when it ends.
- **Each test has its own box:** a home folder with a project in it, a PATH folder holding a
  `git` that prints a version and notes each run, a temporary folder, a state folder
  (`XDG_STATE_HOME`), and a folder outside the home folder. The fixture `box` is a machine the
  chat has opened on before; `new` is one it has not.

## What is held loosely, on purpose

- Layout is held by shape, not by column: a word, two spaces or more, then its sentence; rows
  under their column; one value to a row.
- A data row's value is the stand-in's (`name · outcome · count`). F5's own tests hold the real
  form.
- On a terminal, the line a person typed may or may not stay in the scrollback, and where the
  menu opens is not held.
- `/learn`'s lines, `/help`'s key lines and the line for a `/downstream` the parser refuses are
  held by what they must name, not word for word.

## The files

| file | what it holds |
|---|---|
| `test_f4_opening.py` | F4.1 to F4.5: how `poisson` alone opens |
| `test_f4_banner.py` | F4.6 to F4.9: the banner and the `first-run` file |
| `test_f4_screen.py` | F4.10 to F4.13: colours, cleaning, wrapping and the scrollback |
| `test_f4_loop.py` | F4.14 to F4.22: the loop |
| `test_f4_downstream.py` | F4.23 to F4.26: `/downstream` |
| `test_f4_home.py` | F4.28 to F4.31: teaching, `/help`, `/doctor` and the home prompt |
| `test_f4_history.py` | F4.33 to F4.35: session history |
| `test_f4_model_screen.py` | `/model ollama`'s question and a download's lines, on a terminal |
| `test_f4_verdict_where_stats.py` | F4.40, F4.41, F4.50 to F4.56, F4.58, F4.62: `/verdict`, `/where`, `/stats` |
| `test_f4_free_text.py` | F4.55, F4.57, F4.59 to F4.61: free text, teaching, Enter and the look |
| `test_f4_verdict_where_more.py` | the gaps planted mistakes found in the two files above |
| `test_f4_where_whole_run.py` | `/where` when Trace cannot read one scenario; an older local server |
| `test_f4_where_cannot_say.py` | `/where` heading Trace's `cannot_say` sentences |
| `test_f4_run_screen.py` | F4.42 to F4.46: the plan's question, the run's line, the stop, `poisson approve`, the setup review |
| `test_f4_plan_replicates.py` | `/plan baseline --replicates N` |
| `test_f4_keys_command.py` | `/keys` |
| `test_f4_server_of_another_version.py` | the chat opening on a server of the version before an upgrade |
| `test_f4_key_of_this_shell.py` | a plan made in a shell with a key the server was started without |
| `test_f4_smoke_of_what_is_not_measured.py` | `/plan smoke` after a plan held back for scenarios not measured |
| `test_f4_keys_step.py` | the first run's keys step and the macOS keychain |
| `test_f4_first_run_dashboard.py` | the dashboard opened once after the first run |
| `test_f4_setup_walk_problems.py` | the setup walk's problems, each at its block |
| `test_f4_cloud.py` | `/cloud` and the send setting |
| `test_f4_answer_ends_with_enter.py` | a question at a terminal is answered by a line that Enter ended |
| `test_f4_line_ends_with_enter.py` | the plain chat's prompt and the hidden question take a line that Enter ended, and what Ctrl-C leaves of the lines before it |
| `test_f4_team_by.py`, `test_f4_decided_by_writes.py`, `test_f4_decided_by_import.py`, `test_f4_harness_tape_send_no_by.py` | no person's name sent to a team container |
| `f4_support.py` | the chat's fixed text, the box, the three ways in, the terminal, readers of what was printed and kept |
| `f4_screen.py` | the terminal's screen |
| `f4_words.py`, `f4_model.py`, `f4_model_pull.py` | the stand-ins for F5 and F8, and the stand-in model |
| `f4_downstream.py` | the recorder round F7's `answer` |
| `f4_verdict_where.py` | what the `/verdict`, `/where` and `/stats` tests share |
| `f4_run_server.py` | the stand-in local server for the run screen |
| `f4_keychain.py` | the stand-in macOS keychain |
| `f4_site/sitecustomize.py` | what runs round the command in a child |
| `f4_call.py` | `main(ARGS)` |
| `conftest.py` | imports the chat at the start of every test, so a test fails plainly where the chat is missing |
