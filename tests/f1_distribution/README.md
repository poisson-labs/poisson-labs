# F1's tests: the distribution

These tests hold the lab's distribution: the `poisson-labs` wheel and sdist. They hold the built
files, never the source tree: their metadata, what is inside them, and what an install of the
wheel into a fresh environment gives. What the `poisson` command does once installed is held by
the folders of F2, F6 and F7. Every test fails with one reason, "there is no build", until a
wheel and an sdist are built.

When a test and the build disagree, raise it as a defect. Never bend a test to fit.

## Run them

Build first, then:

    POISSON_LABS_INDEX=/path/to/wheels python -m pytest tests/f1_distribution

One Python at a time, 3.11 to 3.13. macOS or Linux. No test uploads, publishes or asks PyPI
anything, and none writes outside pytest's own temporary folders.

| setting | what it names | unset |
|---|---|---|
| `POISSON_LABS_DIST` | the folder holding the built wheel and sdist | `dist/` at the repo's root |
| `POISSON_LABS_INDEX` | where requirements come from: a folder of wheels, or an index address at the release | the tests that install or build fail and say so. They never skip |
| `POISSON_LABS_SOURCE` | the folder the build was made from | the repo's root |
| `POISSON_LABS_PREVIOUS` | a folder holding the wheel of the release before this one | at 0.1.0a1, a stand-in for the 0.0.1 placeholder; from the next release on, the upgrade tests fail and say so. CI downloads the wheel of the row before the built version in `f1_releases.json` from PyPI |
| `POISSON_LABS_LETTERS` | a versions file to read in place of `f1_versions.json`, for a run against stand-in wheels | `f1_versions.json`; at a release it must be unset |
| `POISSON_LABS_PYTHON_3_14` | the Python 3.14 that F1.27 and F1.36 install into | `python3.14` on PATH |

The folder of wheels must hold `poisson-graph`, `mcp`, everything they need for the running
Python, and whatever the build names in `[build-system] requires`. With a folder, every
installer is run with `--no-index`.

| needs | tested on |
|---|---|
| `pytest` (which brings `packaging`) | 9.2.0 |
| `uv` on PATH (F1.11) | 0.13.9 |
| `mcp` in the index | 2.3.0, the floor's minor (`mcp>=2.3,<3`) |
| `poisson-graph` in the index | 0.1.0, the floor (`poisson-graph>=0.1.0`) |
| `opentelemetry-api`, `opentelemetry-sdk` in the index | 1.45.2 (`>=1.45`); the SDK pins `opentelemetry-semantic-conventions==0.66b2` |
| `httpx` in the index | 0.29.0 (`>=0.29`), with `httpcore` 1.x and `certifi` |
| `requests` in the index | 2.34.2 (`>=2.34.2`), with `urllib3`, `charset-normalizer` and `certifi` |
| `openai` in the index (also the `openai` extra) | 3.60.0 (`>=3.60`) |
| `openinference-instrumentation-openai` in the index | 0.1.61, the floor (`>=0.1.61`) |
| `anthropic` in the index (the `anthropic` extra) | the extra's floor |

The extras `deepeval` (`>=4.3`, tested on 4.3.6) and `ragas` (`>=0.4`, tested on 0.4.4) are read
from the metadata only: no test installs them, and the folder need not hold them.

## What the build must offer

- A `pyproject.toml` at the repo's root, with the package under `src/poisson_labs/` or
  `poisson_labs/`. F1.5 copies the folder without `.git`, plants markers beside the package
  and builds from the copy; F1.6 builds the wheel again from the sdist. Both call the build
  backend directly, with the network barred, so the version cannot come from git and nothing
  can be fetched at build time.
- `poisson_labs.__version__` as a plain text in the source. Reading it from installed metadata
  at import opens a file, which F1.10 bars.
- `dist/` holding exactly one wheel and one sdist.
- A README whose tested-with table is rows of two cells split by `|`: one row for each
  requirement with one exact version, and one `Python` row naming 3.11, 3.12 and 3.13. It is
  the only `|` table in the README.
- For F1.18 and F1.19: F2, F6 and F7 as built, since they run `poisson version`, `poisson
  doctor`, `poisson mcp` and `poisson mcp install` from the installed wheel.

## How they work

- **Lane U reads the two files as data.** The wheel is a zip and the sdist a tar; metadata is
  parsed as the standard writes it. The README is the long text in the wheel's metadata, which
  is what PyPI shows; the card's summary is the metadata's `Summary`.
- **The import is watched in a bare Python** (F1.1, F1.10). `f1_children/f1_probe.py` imports
  the package from the unpacked wheel with no site folder. Empty packages stand in for `mcp`,
  poisson-graph and what they bring, so an import of one succeeds and is seen.
- **Imports are read from the source** (F1.7) with `ast`, text handed to `import_module` and
  `__import__` included. A few folders of the wheel are read against rules of their own: the
  local server (`server/`), the model access (`model/`), the GitHub client, and the open
  harness's three folders, where `harness/` may import the network modules and eight
  third-party modules, `tape/` the network modules and no third-party module, and `runs/` no
  network module and only `poisson_prove` and `poisson_graph.map`. `test_f1_open_harness.py`
  holds the edges of the three.
- **Two builds are made with no network** (F1.5, F1.6) by `f1_children/f1_build.py`, in an
  environment that holds the build's requirements from the index. Every reach for the network
  is recorded before it is refused.
- **Lane I installs the built wheel** into fresh environments of the running Python in
  pytest's temporary folder: with pip, with uv, as a uv tool, over the previous release, with
  each extra, and with every requirement pinned to the tested-with table. Each is made once per
  run, by the first test that asks.
- **The pre-release rule** is asked of a local folder holding two files only: a stand-in for
  the 0.0.1 placeholder and the built wheel.
- **`records/0.1.0a1/`** holds what 0.1.0a1 writes: each coding agent's config, with the setup
  file at the project's top and below it, and the lab's record of a checkout with its ignore
  file and the setup file it accepted. A later release is run against these unchanged. When the
  built version is 0.1.0a1, three tests also hold its own `poisson mcp install` to writing them.
- **The server is started as a coding agent starts it** (F1.18), by
  `f1_children/f1_mcp_client.py`, run with the installed environment's Python and the MCP SDK
  the wheel requires: Claude Code's from another folder with `CLAUDE_PROJECT_DIR` set, Cursor's
  from another folder with `${workspaceFolder}` filled in, Codex's in the project.
- **`f1_releases.json`** lists each release and the names it requires (F1.15), and the names
  that may carry an upper bound (F1.16). Each release adds its own row and changes no other. `next`
  holds the names the source requires since the newest release, until a row holds them.
- **The one install** (F1.21 to F1.39): one `pip install poisson-labs` brings Prove, Trace,
  Tasks, Break, Graph and the demo wheel. `f1_versions.json` holds the version each of them
  needs (a letter each: U, P, T, K, B, D, and L for this release), each `null` until that
  release is final on PyPI. A test that needs a version that is still `null` fails and says
  which one it waits on. Until the tools' releases exist, the install and end-to-end tests run
  on an index of stand-in wheels that `f1_one_install.py` makes, one for each tool and the demo,
  each saying in its summary that it is a stand-in. F1.39 fails while one is installed.

## The files

| file | what it holds |
|---|---|
| `test_f1_built.py` | F1.1 to F1.7, F1.10 |
| `test_f1_readme.py` | F1.12 to F1.14 |
| `test_f1_installed.py` | F1.8, F1.9, F1.11; the pre-release rule; F1.12's versions |
| `test_f1_later.py` | F1.15 to F1.19 |
| `test_f1_extras.py` | the extras and the lab's model access |
| `test_f1_server.py` | the lab's local server in the wheel, and what it may import |
| `test_f1_dashboard.py` | the lab's dashboard files in the wheel and the sdist |
| `test_f1_dependencies.py` | the open harness's six requirements, `deepeval` and `ragas` |
| `test_f1_open_harness.py` | the edges of `poisson_labs/harness/`, `poisson_labs/tape/` and `poisson_labs/runs/`, the three folders with import rules of their own |
| `test_f1_release_check.py` | the release workflow's waits for what an index lists after an upload, against a stand-in index and the real pip |
| `test_f1_one_install_built.py` | F1.21 to F1.24, F1.30 to F1.32: the one install's wheel and sdist, read as data |
| `test_f1_one_install_installed.py` | F1.25 to F1.29, F1.33: the one install's wheel installed |
| `test_f1_one_install_end_to_end.py` | F1.34 to F1.39: the one install on a clean machine |
| `test_f1_first_block.py` | the README's first block, typed as written where the machine's own pip refuses |
| `test_f1_uv_tool_runs_the_demo.py` | installed with `uv tool install`, no tool on PATH, the demo runs to its end |
| `test_f1_one_install_demo.py` | F1.34's steps 17 to 21 and F1.38: the demo's first run on the installed wheel |
| `f1_support.py` | the names, versions and import rules the tests hold, the readers of the two files, the environments, the stand-in placeholder, the planted markers |
| `f1_one_install.py`, `f1_one_install_start.py`, `f1_one_install_demo.py` | what the one install's tests share, and the demo run they read |
| `f1_children/` | the small programs the tests start, and the network bars they put on a path |
| `f1_versions.json` | the one install's versions |
| `f1_releases.json` | the releases and their requirement names; the capped names |
| `records/0.1.0a1/` | what 0.1.0a1 writes |
| `conftest.py` | looks for the build at the start of every test, which is how a test fails before a build |

F1.20 and F1.40 are checks made by hand, so they are not here. F1.40 runs the one install's
steps with the release installed from PyPI.
