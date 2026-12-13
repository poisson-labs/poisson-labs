# F2's tests: the front door

These tests cover the `poisson` command line itself: the command tree, `poisson` typed alone,
`version`, `doctor`, the pass-through to the five tools, words outside the tree, the reserved
names, exit codes and the two output streams. What `poisson mcp` and `poisson mcp install` do
is tested in `tests/f6_mcp/`; nothing here tests it again. What `up` and `down` do to a server
is tested in `tests/f0_server/`, and the chat itself in `tests/f4_chat/`.

A test here states what the command must do. When the command and a test disagree, fix the
command or raise the question; never bend a test to fit.

## Run them

    python -m pytest tests/f2_front_door

One Python at a time, 3.11 to 3.13. macOS or Linux: the tests use a pseudo-terminal and
`/bin/sh`. No test touches the network, spends money, or writes outside pytest's own temporary
folders.

| needs | tested with |
|---|---|
| `pytest` | 9.2.0 |
| `mcp` (only for the tests of `poisson mcp` and `poisson mcp install`) | 2.3.0 |

The lab's package is found the way pytest's Python finds it: installed, or on `PYTHONPATH`,
which the tests hand on to every child process.

## What the lab must offer

- `poisson_labs.__version__`.
- `poisson_labs.cli:main`. It is called with an argument list (`main(["doctor"])`) and with
  none, as the console script calls it (`main()`, which reads `sys.argv`). Its exit code is the
  value it returns or the code it exits with.
- `python -m poisson_labs`.
- `poisson_labs._tested`, the lab's tested-with table, for the one-install tests.
- For the tests of `mcp` and `mcp install` only: the MCP server and the downstream layer as
  built.

And these things about how `version` and `doctor` find out what is installed, since the tests
make that up:

- A package's version is read from its installed metadata (`importlib.metadata`).
- Whether `poisson_graph.downstream` can be imported is asked of Python's import system
  (importing it, or `importlib.util.find_spec`).
- `doctor` reads the lab's record of the checkout either from the file itself
  (`.poisson/lab/registration.json`) or through `poisson_labs.downstream`'s `find_setup` and
  `read_registration`. No other name of the downstream layer is there in these tests. And
  `poisson_labs.downstream` cannot be imported when `poisson_graph.downstream` is not
  installed, as is true of the real one, so `doctor` must still answer then.

## How they work

- **In a child process, three ways.** `f2_call.py` calls `main(ARGS)`. The `poisson` script is
  the file pip writes for the console script, placed in the script folder of a small Python
  environment that the tests make once per run in pytest's temporary folder. `python -m
  poisson_labs` is run by that environment's Python. Nothing is installed into the environment:
  the lab is found where the tests' own Python finds it.
- **What is installed is made up.** `f2_site/sitecustomize.py` runs in every child before the
  command does. For `version` and `doctor` it makes `poisson-graph`, `mcp`, the four other
  tools, the demo and the lab's own metadata installed at the versions a test names, or not
  installed, whatever this machine really has, and puts `f2_fake_downstream.py` in place of the
  downstream layer. For `mcp` and `mcp install` it makes nothing up.
- **The child is watched.** The same file records every file opened, every rename, removal and
  new folder, every program started and every network call attempted, before it happens, and
  the modules loaded when the process ends. It can make sockets raise, make standard output
  fail, and make it raise what Ctrl-C raises.
- **Each test has its own box:** a home folder with a project in it, a PATH folder holding a
  `git` that prints a version and notes each run, a temporary folder, and a folder outside the
  home folder. The child sees nothing else of this machine.
- **A terminal** is a pseudo-terminal on the child's standard output.
- **Replaced tests.** When the command changed what an older test holds, that test file stays as
  it is and a newer test takes its place. `f2_chat.py` and `f2_one_install_replaced.py` list
  each replaced test with the test that replaces it, and take the replaced ones out of a run.
  The test files that load them as pytest plugins also check that every listed test still
  exists.

## The files

| file | what it holds |
|---|---|
| `test_f2_tree.py` | F2.1 to F2.8: the tree, `poisson` alone, words outside the tree, reserved names, prefixes, help |
| `test_f2_version.py` | F2.9, F2.10: `poisson version` |
| `test_f2_doctor.py` | F2.11 to F2.17: `poisson doctor` |
| `test_f2_output.py` | F2.18 to F2.21: the output streams, exit codes, and what no command does |
| `test_f2_doctor_and_help.py` | `doctor`'s readiness rules, `poisson help`, and a first word that begins with a hyphen |
| `test_f2_doctor_git_environment.py` | the environment `doctor` hands to `git version` |
| `test_f2_up_down.py` | `poisson up` and `poisson down` on the command line, and `doctor`'s server line |
| `test_f2_chat.py` | `poisson` typed alone opening the chat; the tests that replace those listed in `f2_chat.py` |
| `test_f2_one_install_doctor.py` | F2.23 to F2.39: `doctor` and `version` with the five tools |
| `test_f2_one_install_pass_through.py` | F2.40 to F2.48: `poisson prove ARGS…` and the other tool words |
| `test_f2_one_install_amended.py` | the tests that replace those listed in `f2_one_install_replaced.py` |
| `test_f2_team_login.py` | `poisson login` inside a team container |
| `test_f2_production_not_yet.py` | `poisson production`, which says it is not available yet |
| `f2_support.py` | the command tree and the reserved names, the fixed texts, the box, the three ways the command is started, the argument lists |
| `f2_one_install.py` | the made-up tools, demo and lab metadata, and the one-install texts as functions |
| `f2_chat.py`, `f2_one_install_replaced.py` | the lists of replaced tests, as pytest plugins |
| `f2_reserved.md` | the reserved names table; `test_f2_tree.py` reads the names from it, `test_f2_chat.py` its stage column |
| `f2_site/sitecustomize.py` | what runs round the command in a child |
| `f2_fake_downstream.py` | the stand-in for the downstream layer, for `doctor` |
| `f2_call.py` | `main(ARGS)` |
| `conftest.py` | imports the lab at the start of every test, so a missing module fails each test plainly |

F2.22 is checked by hand on a real terminal and has no automated test.
