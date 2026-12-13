# The repository's prose

These tests read the tree as git tracks it and hold its prose to one rule: comments, docstrings,
docs and the lines a program prints or writes say what the code does and why, in plain
engineering words. They do not say who decided something, cite internal planning records or
their sections, or carry the short ids those records give features and checks.

No product code is imported and nothing is started; the folder needs only Python and `git` on
PATH.

## Run them

    python -m pytest -q tests/repo_text

## What is read

`repo_text_scan.py` reads, in every tracked file:

- a Python file's comments, its docstrings, and every other string literal (the lines a program
  prints, logs or writes into a generated file come from these);
- the whole text of every Markdown, text, TOML, YAML, JSON, JavaScript, CSS, HTML file and
  Dockerfile.

| test | holds |
|---|---|
| `test_rt_1` | no prose anywhere names a person as a decider, a decision record or its id, a planning session, a planning note or its path, a document's section sign or title, or a review finding |
| `test_rt_2` | product code (`src/`, `team/`, `examples/`) and the user-facing docs (`README.md`, `CHANGELOG.md`, `docs/`) also hold none of the short feature, call and check ids; a string that is an id and nothing else is a key on the wire and is not prose |
| `test_rt_3` | no file is named after a planning step |
| `test_rt_4` to `test_rt_8` | the scanner reads each kind of prose, catches each term, lets plain words through, and checks ids only where they are not allowed |
| `test_rt_9` | the allowances stay few, and each names a file that still exists |
| `test_rt_9c` | a section sign in the contract catalogue or its harness is caught like any other: no file holds a section allowance |

Test names, and the docstrings and comments of tests, keep the id of the check a test makes:
that is how a failure is traced to what it checks.

## Allowances

`ALLOWED` and `NOT_PROSE` in `repo_text_scan.py` name each place a term may stand, with why: a
third-party word list kept as published, and a test whose own subject is the words it forbids.
Add one only where the word is what the code is about, never to let a mention through.
