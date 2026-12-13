# F13's tests: the system map

These tests check the lab's system map: the server's answer to `GET /systems/{system}/map`
(O18) and the dashboard page that draws it (P9). The checks are M.1 to M.42, with M.16a to M.16d.

A test that disagrees with the code is a defect to raise and settle. Never bend a test to fit.

There are two halves, and they do not wait on each other:

| Half | Checks | Module | Runs against | Fails with, while its code is missing |
|---|---|---|---|---|
| the server's side of O18 | M.1 to M.16, M.16a to M.16d | `test_f13_o18.py`, `test_f13_o18_working_tree.py` | the server, through its loader (`tests/contract/local_server.py`), on the contract fixture | `ModuleNotFoundError: No module named 'poisson_labs.server'` |
| the page, P9 | M.17 to M.42 | the other four test modules | a stand-in API (`f13_standin.py`), in a real browser engine | `FileNotFoundError: the dashboard is not built` |

## Run them

    PYTHONPATH="$PWD/src" python -m pytest tests/f13_map

From the repo's top, one Python at a time, 3.11 to 3.13. macOS or Linux. No test touches the
network beyond the loopback address, spends, reads a key, or writes outside pytest's own
temporary folders.

| needs | tested with |
|---|---|
| `pytest` | 9.2.0 |
| `playwright` (the Python package) and its Chromium, Firefox and WebKit | 1.65.2 |
| `poisson-contract-tests` (this repo's `contract-tests/`, installed) | 1.1.4 or later: the fixture with the change library's own documents |
| `poisson-graph` | 0.1.0 |
| `git` | 2.33 or later |

`POISSON_F13_BROWSER` picks the engine the page tests run in: `chromium` (the default),
`firefox` or `webkit`. The tests of D.59 always run in all three, and fail, not skip, where an
engine is not installed (`python -m playwright install firefox webkit`).

`-m server` runs the server's half alone, `-m page` the page's.

## What the tests stand on

1. **The page is tested on the change library's real documents.** The contract fixture's own
   map and downstream envelopes were made up in a shape of their own, and poisson-graph 0.1.0
   prints another. The page tests (M.17 to M.41) use what the real library printed for the
   downstream sandbox (`documents/`, made by `build_documents.py`). The server tests (M.1 to
   M.16d) run on the contract fixture, through the loader; that fixture's map, `declared` and
   envelopes are the real library's too (contract tests 1.1.4 and later).
2. **The dashboard's files live in `src/poisson_labs/dashboard/`.** `index.html` is the one
   document for every route. Every other file in that folder is served at
   `/_dashboard/<its path>`.
3. **The page carries the hooks listed below**, and is otherwise found by its words, roles and
   link addresses.
4. **A merge commit counts** for a part only when its version of one of the part's files
   differs from every parent's. A clean merge of a branch that touched the file counts the
   branch's commit and not the merge.
5. **O18 carries `checkout`:** `{"git": true|false, "shallow": true|false, "here": <the
   declared repo this checkout is, or null>}`.
6. **`files` is a repeated query field of `/{system}/map`.** With it the page sends one O19
   `{"ask": "files", "files": [...]}` on load. That, a click on a part, and an address that
   names a part are the only times the page sends O19.

## What the server must offer (M.1 to M.16d)

Everything `tests/f0_server/README.md` says, and for `GET /systems/{system}/map`:

- **The answer** is `{"schema": "poisson.api.map/1", "map", "declared", "nodes", "checkout", "ran"}`.
  `map` is the change library's `poisson.system_map/1` as it printed it: no key added, dropped or
  moved, and a key the server does not know is carried. `declared` is the library's
  `{<node id>: ["repo:path:line"]}`. `nodes` has one entry for every node of `map.nodes`, a
  tool's and a scenario's among them, keyed by its `id` (`service:orders-api`), each exactly
  `{changed_since_baseline, ended_here, changes, commits}`.
- **Git is read at each call**, with `git` found by name on `PATH`, in the system's folder, and
  nothing is kept between calls or on disk. The call writes nothing: every file under the
  checkout's `.git` is byte for byte as it was, the index among them (so the working tree is
  compared without a command that refreshes the index), and refs and stash are untouched.
- **A part's files are read from its node in the map**, never from `declared`:

  | The node | Its files |
  |---|---|
  | `repo` is not the registration's `here` (another repo, `null`, or `here` not known) | none: `commits` and `changed_since_baseline` are `null` |
  | kind `agent`, `service`, `job` or `shared`, with `paths` | each file whose path is one of `paths` or lies under one as a folder (`agent/tools` takes `agent/tools/x.py`, not `agent/tools.py`; a `/` at the end changes nothing) |
  | one of those kinds, with `paths` empty | every file of the repo |
  | any kind | and each file that is, exactly, one of its `versions[].files` |
  | this repo's, and none of the above gives a file | none, as the first row |

  A file can be more than one part's.
- **`commits`** is `{count, window_days, last_at}` in that key order, by committer time, over
  the 30 days before the server's clock, for commits reachable from `HEAD`, in whatever order
  their times come. A merge counts only when its version of one of the part's files differs
  from every parent's. An unknown query field answers 400 `unknown_field`.
- **`changed_since_baseline`** compares the baseline run's commit with the working tree:
  committed, staged, unstaged, removed and untracked files, and not an untracked file git
  ignores.
- **`ended_here`** matches a row's `ended_at` to a node's `name`, to one of its `names`, or to
  the `name` of a tool it serves: an edge `{dependent: <the tool's node>, dependency: <the
  node>, relation: "served_by"}`. A tool's own node counts the rows that ended at it. No other
  relation carries a count.
- **`changes`' `touched`** is the rule of a part's files, applied to the comparison's own files.
  **`reached`** is read from the change library's answer to a `files` ask with those files: the
  node's id is in `walk.downstream` (`[{node: <id>, ...}]`). The tests' library
  (`f13_support.WalkByFiles`) answers by the files asked, with a walk that disagrees with the
  map's edges, so a server that walks `map.edges` itself is seen.
- **`checkout`** is `{git, shallow, here}`. A shallow clone is said in `checkout.shallow` and
  counted as far as its history goes. Whether the commit at the cut counts for the files it
  holds is left open and is not tested: the test cuts outside the 30 days.
- **The baseline's commit.** The fixture states a commit its repo does not hold. The tests of
  `changed_since_baseline` set it to the repo's own `HEAD` in their own copy. What O18 answers
  for a baseline whose commit the checkout does not hold is left open and is not tested.
- **A test's own declaration** is made in the library's shape (`f13_support.add_node`,
  `add_edge`, `set_paths`), each node with the keys poisson-graph prints for its kind, and is
  laid into the map the library's answer holds in both places: its `map` and the envelope it
  prints.

## What the page must carry (M.17 to M.42)

The page is one of the dashboard's twelve, served from `src/poisson_labs/dashboard/`.
It reads `/api/v1` on its own origin. Under the stand-in it is in a session from its first
request.

### How it reads the real documents

| On the page | In poisson-graph's keys |
|---|---|
| a part | a node of `map.nodes` whose `kind` is not `scenario` |
| a scenario | a node whose `kind` is `scenario`; its recorded runs are the row of `map.scenarios` with the same `scenario`, absent before any run |
| an edge | an entry of `map.edges`, from `dependent` to `dependency` |
| a scenario's edge | from the scenario to every node in its row's `reaches[].nodes` |
| an edge "only seen in runs" (dashed) | no entry of its `origins` has `origin: "declared"` |
| a stale edge (dotted) | `stale: true` |
| a prompt's or a model's agent | the agent with an edge to it |
| where a part is declared | O18's `declared[<node id>]`, a list of `repo:path:line` |
| what a click lights | `walk.downstream[].node`, and `walk.scenarios[]` whose `outcome` is `reached` |
| "Reaches 1 agent, 2 tools and 3 of 8 scenarios" | `counts.reaches.<kind>` above 0, `counts.scenarios.reached` of `counts.scenarios.total` |
| a scenario's recorded-run count | `walk.scenarios[].runs` |
| "Not seen in recorded runs", "Unknown", "Not on the map" | `counts.scenarios.not_seen`, `counts.scenarios.unknown`, `counts.not_on_map` |
| a changed file that matches no part | `counts.unmatched_no_node` |
| "not yet run" | a scenario with no row, or a row with `runs: 0` |
| no `[depends]` tables | `declared` is empty and no part has the origin `declared` (a scenario's node is declared by its own table) |
| no setup file | the system's `problem` is `folder_missing` |

The walk's `not_on_map[].nearest` is never shown (M.39).

### Hooks

Attributes the page's elements carry. A value in `<>` is the thing's own.

| Hook | On | Says |
|---|---|---|
| `data-map` | the drawing | holds every part, scenario and edge |
| `data-part="<node id>"` | each part | with `data-kind="<kind>"` and `data-column`; its text holds the part's `name` |
| `data-scenario="<scenario's name>"` | each scenario | with `data-column="scenarios"`; its text holds the name, and "not yet run" where that is so |
| `data-column` | each part and scenario | `scenarios`, `agents`, `tools`, `services` or `other`. A `prompt` and a `model` are in `agents` |
| `data-under="<agent's node id>"` | a prompt or a model with an agent | whose own part it is |
| `data-edge` | each edge | with `data-from`, `data-to` (node ids; a scenario's is its node id, `scenario:<name>`), `data-style` (`solid`, `dashed`, `dotted`; for an edge of `map.edges` by the rule above; a scenario's edge may take any of them) and a text name (`aria-label` or a `<title>`) holding the names of both ends |
| `data-selected="true"` | the selected part or scenario | |
| `data-lit="true"` or `"false"` | every part, scenario and edge, only while a part is selected and its answer is drawn | lit, or dimmed. Absent otherwise |
| `data-ended-here` | inside a part | the count, as its text, titled "N conversations of the latest change ended here" |
| `data-commit-bar`, `data-commit-pill` | inside a part, in "Where it changes" | each with `data-strength`, the part's count over the highest count on the map (0 to 1). The pill's text is the count |
| `data-lead` | the lead | |
| `data-legend` | the legend | |
| `data-not-on-map` | the line above the map: changed files that match no part | |
| `data-sheet` | the sheet under the map | |
| `data-line="<word>"` | a line of the sheet | `what`, `reaches`, `not-seen`, `unknown`, `not-on-map`, `changes-here`, `keeps-ten`, `changed-since`, `how`, `ran`, in that order |
| `data-change="<comparison's name>"` | inside `changes-here`, one per change | holds its chip, its verdict and "touched" or "reached" |
| `data-primary` | the page's one primary button | |
| `data-changes-table` | the table of "Where it changes" | |
| `data-row="<node id>"` | a row of it | holds the part's chip, the count, `<time datetime="<last_at>">`, and its changes' chips or "none" |
| `data-tab="<word>"` | the five tabs | `changes`, `runs`, `scenarios`, `map`, `setup`; the one shown has `aria-current="page"` |
| `data-tab-count` | inside a tab | its count |
| `data-running-dot` | inside the Runs tab | only while a job is `running` or `queued` |

"changed" on a part is the word itself in the part's text. A chip is found by its link: a
change's is `/{system}/changes/{n}`, a part's `/{system}/map?part=<node id>`, a scenario's
`/{system}/scenarios/{name}`; each holds an icon (`svg` or `img`), one per kind. The command in
the `ran` line is in a `<code>`. The stopped bar has `role="status"`. The page has one
`role="main"` region.

The last three hooks, the chips and the stopped bar belong to every page. These tests hold them
only as far as M.42 needs them on P9.

### Words

Fixed sentences are in `f13_page.py`. Buttons and links are found by
these exact names: "Structure", "Where it changes", "Plan a run from here", "Run a baseline
first", "Plan a run for this scenario", "Open the scenario", "Open Setup", "Clear", and "Copy"
(a name that starts with it).

### The address

`/{system}/map`, with `view` (`changes`; absent or `structure` otherwise), `part` (a node's id),
`scenario` (a scenario's name) and `files` (repeated). "Plan a run from here" sends O20 and then
goes to the plan's own `approve_with.url`.

## How they work

- **The stand-in API** (`f13_standin.py`) is the contract tests' own fake backend
  (`poisson_contract_tests.fake.FakeBackend`, built from the contract fixture) with the
  dashboard's files, the real library's documents and the server's keys laid over it. A test
  changes `standin.world` before the page reads it. It can be stopped and started at the same
  address, hold one call unanswered, and fail one call. It records every request.
- **`documents/`** holds 18 envelopes the real library printed: one for each of the sandbox's
  nine parts, with its 48 made-up runs and with none. `build_documents.py` makes them again.
- **The server tests** build on the server's own tests' support (`tests/f0_server/f0_support.py`)
  and make each git history they need by hand, in the test's own copy of the fixture.
  `expected_commits` works a node's count out a second way, from the map's node and the repo's
  trees, without `git log`'s own filters.
- **The shared contract tests** a check names (OT59, OT83, OT84, LT13, OT44) are run through
  the loader, those five alone, in a process of their own.
