# Tests of the MCP server and its installer

These tests hold the lab's MCP server, `poisson_labs.mcp_server`, and its installer,
`poisson_labs.mcp_install`. There is no product code here. A test that disagrees with the code
is a defect to look into: never bend a test to fit.

Claude Code may show the model only a result's structured content. So the structured content
as the server sends it leads with the lab's sentences, the size is the larger of the text block
and the structured content, and both are trimmed alike. `Box.ask_sent` in `f6_support.py` reads
the structured content's own text from the bytes the server wrote.

## Run them

    python -m pytest tests/f6_mcp

One Python at a time, 3.11 to 3.13. No test touches the network, spends, or writes outside
pytest's own temporary folders.

| needs | tested with |
|---|---|
| `mcp` (the client the tests speak with) | 2.3.0 |
| `poisson-graph` (makes DWN1's documents; reads the receipt back) | 0.1.0 |
| `pytest` | 9.2.0 |
| `jsonschema` | 4.26.0 |

The lab's package is found the way pytest's Python finds it: installed, or on `PYTHONPATH`,
which the tests hand on to every child process.

## What the lab must offer

- `poisson_labs.__version__`.
- `poisson_labs.cli:main`, called with an argument list. `f6_child.py` runs it as the `poisson`
  script does, so its exit code is the value it returns or the code it exits with.
- the modules `poisson_labs.mcp_server` and `poisson_labs.mcp_install`.
- the downstream layer reached only through the public names of `poisson_labs.downstream`,
  since that module is what the tests replace.

## How they work

- **Over stdio, in a child process.** Every server test starts `poisson mcp` as a coding agent
  does and speaks to it with the MCP SDK's own client. Every installer test runs
  `poisson mcp install` to its end. Each child has its own home folder, PATH and temporary
  folder inside the test's folder.
- **The downstream layer is stood in.** `f6_fake_downstream.py` takes the place of
  `poisson_labs.downstream` in the child. It returns what the test scripted, and records every
  call. The documents it hands over are DWN1's own, made by poisson-graph from made-up
  declarations.
- **The child is watched.** `f6_child.py` records every file opened for writing, every rename,
  every program started and every network call attempted, before it happens.
- **`test_f6_sandbox.py` (F6.35) stands nothing in.** It runs the lab as built, on the sandbox
  its maker writes. Set `POISSON_SANDBOX_MAKER` to the path of
  `examples/downstream-sandbox/make_sandbox.py` in this repo. Unset, those eight tests fail and
  say so.
- **`test_f6_downstream_cases.py` runs the real downstream layer** for the cases the stand-in
  cannot reach: a registration read that is refused, an unexpected failure inside the server, a
  Codex file a table cannot be added to, Ctrl-C, the end of standard input, and an install that
  cannot write.

## The files

| file | invariants |
|---|---|
| `test_f6_server.py` | F6.1 to F6.7 |
| `test_f6_input.py` | F6.8, F6.9 |
| `test_f6_result.py` | F6.10 to F6.15 |
| `test_f6_answer_lines.py` | F6.13, the server's own lines |
| `test_f6_sizing.py` | F6.16 to F6.20 |
| `test_f6_install.py` | F6.21 to F6.34 |
| `test_f6_sandbox.py` | F6.35 |

F6.36 is a hands-on check with a real coding agent, run by a person; no test here holds it.

## The setup tool, and the tests other tools replace

The server lists a second tool, `setup`, after `downstream`. So the frozen tests that read the
tool list unpack two tools, and `setup` is not among the names that must not answer:

| file, test | holds |
|---|---|
| `test_f6_server.py`, `test_f6_1_one_tool_named_downstream_and_no_other` | `== [TOOL_NAME, "setup"]` |
| `test_f6_server.py`, the four tests that unpack the list (`test_f6_1_title_and_the_four_hints` and three more) | `tool, _ = _tools(box)` |
| `test_f6_result.py`, the shared `talk` | `tool, _ = …` |
| `test_f6_server.py`, `test_f6_1_a_tool_that_is_not_listed_cannot_be_called` | the other nine names do not answer |

The tests' names were left as they are.

The read tools (`tests/f6_read/`) and the plan tools (`tests/f6_plan/`) change what some tests
here hold. Two pytest plugins take those tests out of a run, each with the test that takes its
place:

- `f6_read_tools.py` lists the frozen tests the read tools change; `test_f6_read_tools.py`
  holds their replacements and loads the plugin.
- `f6_plan_tools.py` lists the read-tools tests the plan tools change; `test_f6_plan_tools.py`
  holds their replacements and loads the plugin.

Each list is in force whenever the folder is run by its path, and a test checks that every
listed test is still there.
