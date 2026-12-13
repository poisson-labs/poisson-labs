# Contributing

Thank you for helping. This page says how the repository is laid out, how to set up a checkout,
how to run the tests, and how to send a change.

## What is here

| Path | What it is |
|---|---|
| `src/poisson_labs/` | the `poisson-labs` package: the `poisson` command, the terminal chat, the local server and its dashboard, the MCP server, the setup, the plans and jobs, and the open harness. `README.md` is its README and its PyPI page |
| `tests/` | the package's tests, one folder for each part, each run by its own path |
| `contract-tests/` | `poisson-contract-tests`, the shared tests of the local server's API, an installable package of its own, built and versioned apart from the lab |
| `team/` | the team container: an image that runs the lab on a team's own server. It is not part of the `poisson-labs` wheel |
| `examples/downstream-sandbox/` | a maker for a small sandbox repo, which the MCP and downstream tests build their fixtures with. It is not packed into the wheel or the sdist |
| `docs/` | pages for readers and for coding agents |

Nothing under `contract-tests/` or `team/` is packed into the `poisson-labs` wheel, and the
package never imports either.

## Set up

The lab needs Python 3.11, 3.12 or 3.13, and git 2.24 or later. Install the checkout, the
contract tests and the test tools in a virtual environment of its own:

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e . -e ./contract-tests --group test
python -m playwright install chromium firefox webkit
```

`--group test` reads the `test` dependency group in `pyproject.toml` (pip 25.1 or later; with
uv, `uv pip install --group test`). The browsers are needed by the folders that drive the
dashboard: `tests/f0_dashboard`, `tests/f13_map`, `tests/money_paths` and `tests/journeys`.

## Running the tests

The repository sets no pytest test paths, on purpose: the test folders have no `__init__.py`,
each puts its own support modules on the import path, and two folders in one process clash.
Run one folder per pytest process, from the repository's top, with the package's source first
on the path:

```bash
PYTHONPATH="$PWD/src" python -m pytest -q tests/f5_words
```

Give `PYTHONPATH` as a full path: many tests start `poisson` in another folder. `-n 4`
(`pytest-xdist`) runs a folder's tests in parallel.

The shared contract tests run against the lab's local server through its loader:

```bash
PYTHONPATH="$PWD:$PWD/src" python -m pytest -q --pyargs poisson_contract_tests.tests --contract-loader=tests.contract.local_server:loader
```

No test calls a model, reads a key or spends: a stand-in answers for each provider, and the
tools Prove, Trace and Graph are stood in where a test does not need the real one. Provider
keys are planted as made-up values, and the tests check that they are never read back.

Some folders need more than the package:

| Variable | Folders | What it names |
|---|---|---|
| `POISSON_LABS_DIST` | `tests/f1_distribution`, `tests/journeys` | a folder holding exactly one wheel and one sdist built from this checkout (for example `uv build --out-dir FOLDER`) |
| `POISSON_LABS_INDEX` | `tests/f1_distribution`, `tests/journeys`, `tests/keyless_demo` | a folder of wheels holding every requirement, installed from with no index; `tests/f1_distribution/README.md` lists what it must hold |
| `POISSON_SANDBOX_MAKER` | `tests/f6_mcp`, `tests/f6_plan`, `tests/f6_read`, `tests/f7_downstream`, `tests/f8_model` | the sandbox's maker, `examples/downstream-sandbox/make_sandbox.py`, as a full path |
| `POISSON_LAB_PORT_BASE` | the folders whose tests start the local server in a child (`tests/f1_distribution`, `tests/f2_front_door`, `tests/f4_chat`, `tests/f8_model`, `tests/journeys`) | optional: the first of a thousand ports kept for this run, when you run several suites side by side |

With no `--port`, `poisson up` takes port 7878, or the port `POISSON_LAB_TEST_PORT` names. The
folders above give every server their tests start a port of its own through that variable
(`tests/lab_ports.py`) and stop it when the test ends. `tests/f0_server` checks 7878 itself, so
run it alone.

Tests marked `waits` need something a checkout does not hold: a release of a tool that is not out
yet, a recorded paid run, or a fresh machine. `-m "not waits"` leaves them out.

## Running the tests as CI does

`.github/workflows/ci.yml` runs each test folder, and the two contract lanes, as a job of its own
on Linux: on Python 3.11 for a pull request, and on 3.11, 3.12 and 3.13 for a push to main, a
release tag or a release pull request (a branch named `release-*`). A release tag and a release
pull request also run every folder with the lab's requirements at their floors (Python 3.11) and
at their newest releases (Python 3.13). Those two lanes are read rather than waited on: some
tests hold the install to the README's tested-with table, and fail by design when the versions
differ from it. To run a folder as its job does:

```bash
python3 -m venv ../venv
python3 .github/lanes/tested_with.py > ../tested-with.txt
uv pip install --python ../venv/bin/python -c ../tested-with.txt -e . -e ./contract-tests --group test
uv pip uninstall --python ../venv/bin/python poisson-labs-demo
PYTHONPATH="$PWD/src" POISSON_SANDBOX_MAKER="$PWD/examples/downstream-sandbox/make_sandbox.py" PYTHONDONTWRITEBYTECODE=1 \
  ../venv/bin/python -m pytest -q -m "not waits and not waits_on_tools and not image_lane" tests/f5_words
```

- The environment is outside the checkout and its python is called by its full path, not
  activated. With its `bin` folder on PATH, the tests that take a tool's command away still
  find it. Only `tests/f1_distribution`, `tests/keyless_demo` and `tests/demo_recording` run
  with that folder first on PATH: the distribution tests' installs, the keyless demo's pin tests and the
  demo recording's run on real Prove use the tools' commands.
- `tested_with.py` prints the README's tested-with table as constraints, so the tools install
  at the versions the lab was last tested with, not the newest.
- The demo, `poisson-labs-demo`, is uninstalled, as on a machine that never had it. Keep it
  installed for `tests/f2_front_door`, `tests/f9_setup` and `tests/money_paths`.
- `PYTHONDONTWRITEBYTECODE=1` keeps the Pythons the tests start from writing `__pycache__`
  folders into the trees the keyless demo's tests compare file by file.
- For `POISSON_LABS_DIST`, build into a folder (`uv build --out-dir DIST`). For
  `POISSON_LABS_INDEX`, download, with the Python you run the tests on, what the built wheel
  requires plus `hatchling`, `editables` and `anthropic`, then delete the lab's own wheel from
  the folder:
  `python -m pip download --only-binary=:all: -c ../tested-with.txt --dest WHEELS DIST/*.whl hatchling editables anthropic`.
  For `tests/f1_distribution`, download the same with Python 3.14 as well: two of its tests
  install the build into it.
- The folders that drive a browser need `python -m playwright install --with-deps chromium firefox webkit`.

The team container's image lane (`-m image_lane` in `tests/f14_team`) needs a Linux Docker
Engine, the image files that `team/image/make_image.py` builds, and a command that cuts that
engine's power; `tests/f14_team/README.md` names each. CI runs it on every push to main and
every release tag, in the jobs `team-images` and `team-image-lane`, on a Docker-in-Docker
engine the job owns.

## Rules the code keeps

- The lab runs on the developer's own machine. Its local server binds the loopback address only,
  and no run starts until a person types `y` or presses Start.
- No key's value is printed, logged or written into a file the lab makes.
- `import poisson_labs` loads only the standard library.
- A test pins a fact, never prose. A test is changed only by a commit that says why, never to
  make a change pass.
- Tests are written before the code they check. A test is not edited, skipped or marked to fail
  so that a change passes; if one looks wrong, say so in the pull request.

## Lint

```bash
pip install --group lint
ruff check .
```

The configuration in `pyproject.toml` holds the tree to Python's syntax errors and pyflakes.

## Sending a change

Commits are signed, and each message says in plain words what changed and why. One pull request
for each change, with the tests that pin it, the docs it moves, and the test folders it touches
green.

## Licence

By contributing you agree that your contribution is licensed under the MIT licence of this
repository (`LICENSE`). Third-party work the repository bundles, and the packages the lab
depends on, are listed with their licences in `NOTICE`; a change that adds either adds its entry
there.
