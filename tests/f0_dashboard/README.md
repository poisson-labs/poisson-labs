# The local dashboard's tests

These tests hold the lab's local dashboard to 63 checks, D.1 to D.63. There is no product code
here: the dashboard itself is `src/poisson_labs/dashboard/`.

The tests drive the dashboard's own files in real browser engines (Chromium, Firefox and WebKit,
through Playwright) against a **stand-in API** kept with the tests, so they need no running
local server. The stand-in answers what the local server answered for the contract fixture.

## Run them

    PYTHONPATH="$PWD/src" python -m pytest tests/f0_dashboard
    PYTHONPATH="$PWD/src" python -m pytest tests/f0_dashboard --engine chromium     # one engine

From the repo's top, one Python at a time, 3.11 to 3.13. macOS or Linux. No test touches the
network beyond the loopback address, spends, reads a key, or writes outside pytest's own temporary
folders. Every request a page makes to another origin is refused and fails the test.

| needs | tested with |
|---|---|
| `pytest` | 9.2.0 |
| `playwright` (Python) with its Chromium, Firefox and WebKit: `python -m playwright install chromium-headless-shell firefox webkit` | 1.65.2 |

`poisson-contract-tests`, `poisson-graph` and the server itself are needed only to record
the stand-in's answers again (`standin/record.py`). The tests need none of them.

## What the dashboard offers the tests

### Where the files are

- **`src/poisson_labs/dashboard/`**, a folder of plain files inside the package, so the wheel
  takes it. The tests find it beside the imported `poisson_labs` package.
- **`index.html`** there is the one HTML document. It answers every route.
- **Every other file** there is served under `/_dashboard/` at its own relative path:
  `dashboard/app.js` is `/_dashboard/app.js`. The names are the build's to choose.
- **Fonts:** Geist and Geist Mono as files there, with their licence file (`OFL.txt`) beside them.
- No inline script, no inline style and no `style` attribute in the document: every file is
  served with `default-src 'self'`, which refuses them. A script may set a style through the
  element's `style` object.
- No build step, no framework, no package.

### How it is asked for

The stand-in serves the pages as the local server does:

- A route asked with a session cookie answers `index.html`. This is so for **every** path
  outside `/api/v1` and `/_dashboard/`, `/` and `/{system}` among them: the page itself goes
  on to its own route (replacing the address, so Back does not return to it).
- A route asked with no session answers the server's fixed "opens from your terminal" page.
  With `?code=` and an unused code it sets the cookie and redirects to the same address
  without the code.
- `/api/v1/…` is answered only with a session cookie, `X-Poisson-Client: dashboard` and
  `X-Poisson-Contract: 1.1`. A call that changes anything also needs `Origin` (a browser sends
  it), and a creating `POST` (O20, O23, O24) an `Idempotency-Key`. A query field the call does
  not take is refused, as a server refuses it. The page sends no `Authorization`.
- Liveness is `GET /api/v1/health`.
- Text is asked through O40 with `X-Poisson-Content: yes`, on that call alone.

### Time and the clipboard

- The tests put the browser's clock at the fixture's instant, 2026-11-16T12:00:00Z, and move it
  themselves. The page reads the time through `Date` and waits through `setTimeout` or
  `setInterval`, and by no other means.
- Copy goes through `navigator.clipboard.writeText`, or a `copy` event that carries the text.
- Stop and Skip ask once in the page, in an element with `role="alertdialog"` that holds a
  button `data-confirm` and a button `data-cancel`. The browser's own `confirm` is not used.

## What the tests find things by

A test finds a thing by its role and its words where it can. Where it cannot, by these
attributes. They are the whole list. Nothing here says how a thing looks.

**The map's tests use some of these too** (`tests/f13_map/README.md`, "Hooks"), and one
dashboard carries both lists. The names shared with that list are used here as it has them:
`data-tab`, `data-tab-count`, `data-running-dot`, `data-primary`, `data-lead`, and on the System
map `data-map`, `data-part="<node id>"`, `data-selected`, `data-ended-here`, `data-sheet`,
`data-line`, `data-change="<comparison's name>"` and `data-row="<node id>"`. Everything else
below is added by this folder, and none of it gives one of that list's names another meaning.

### The page

| On | Attribute | Says |
|---|---|---|
| `<main>` | `data-page` | the page shown: `P1` to `P12`, or `none` for "no page at this address" (its `data-state` is the build's to name) |
| `<main>` | `data-state` | the page's state, from the table below. `loading` while it reads, `error` when it could not |
| the one primary action | `data-primary` | on the button or link. No other element has it |
| a Copy button | `data-copy` | on the button. Its value is free |

| Page | `data-state` |
|---|---|
| P1 | `nothing-set-up`, `no-baseline`, `nothing-measured`, `measured` |
| P2 | `read`, `capped`, `not-read`, `not-here` |
| P3 | `runs`, `no-runs` |
| P4 | `planned`, `not-ready`, `running`, `queued`, `expired`, `capped`, `stopped`, `failed`, `not-here`; `done` for a finished run that is neither a listed change nor the baseline |
| P5 | `after-comparison`, `before-comparison` |
| P6 | `scenarios` |
| P7 | `shown`, `not-here` |
| P8 | `shown`, `not-here` |
| P9 | `map` |
| P10 | `behind`, `up-to-date`, `not-known`, `invalid`, `no-file`, `unreadable` |
| P11 | `systems`, `nothing-set-up` |
| P12 | `signed-out`, `nothing-set-up` |
| every page | `loading`, `error` |

A `done` comparison run's address shows `data-page="P2"`, and a `done` baseline run's `P5`,
each with the receipt.

### The tabs, on every page

Each of the five tabs is `a[data-tab]`, one of `changes`, `runs`, `scenarios`, `map`, `setup`;
the current one has `aria-current="page"`. A tab's count is `[data-tab-count]` inside it, with
`data-tone="worse"` when it is orange. The pulsing dot is `[data-running-dot]` inside the Runs
tab, present only while it shows. The lead of a page is `[data-lead]`.

### Pieces of a page, as `data-piece="…"`

| `data-piece` | What it is |
|---|---|
| `topbar` | the top bar's first row. In it: `system-name` (the link to `/systems`) and `local` (reads "local · localhost:PORT", or "not live") |
| `tabs` | the row of the five tabs |
| `breadcrumb`, `title` | the page head. `title` is the `h1` |
| `badge` | a status or verdict badge. Its text is the word. `data-tone` is `worse`, `safer`, `neutral`, `outline`, `trade` or `direction` |
| `answer` | the first line the server words of a change: under the title of its page, and in the newest change's row on P1 |
| `band` | the band of facts. Each fact is `[data-fact="…"]`: `baseline`, `working-tree`, `smallest-change`, `setup` (P1); `run`, `baseline`, `cost`, `started-by`, `time`, `simulated` (P2, P5); `conversations`, `estimate`, `planned-by`, `started-by`, `cost` (P4); `change`, `run`, `scenario`, `cost`, `started-by`, `ended-at` (P8). A fact holds its value in `value` |
| `verdict-line` | the verdict sheet. In it: the `badge`, `sentence`, `tool`, and `lines` holding one `line` for each of O41's `lines` |
| `worded`, `worded-by` | the model-worded sentence and the line saying which model |
| `left-out` | what Prove left out of the comparison |
| `receipt` | the one-line receipt on a finished run's address |
| `ran` | a command row: the command in a `code`, and a Copy button. (On the System map's sheet it is the map's own `data-line="ran"`.) |
| `paid-line` | the paid line, with its link to `/cloud` |
| `footer` | the footer |
| `empty` | an empty or nothing-behind-it state: a heading, its lines, its one action |
| `reading`, `tried` | loading's "Reading" line; error's list, one `li` for each path or call tried |
| `stopped-bar` | the bar of the stopped state (`role="status"`), outside `main`, under the tabs. `back-live` is the one line after recovery |
| `strip` | the eight-cell strip of a row on P1 |
| `cells` | one side's cells of a scenario, with `data-side="before"` or `"after"`. Each cell is `[data-cell]` with `data-seed` and `data-outcome` (`resolved`, `not-resolved`, `not-run`), in seed order, and has a text name (`title` or `aria-label`) |
| `filling` | a running run's conversations finished so far (P4), a `tbody` with one `[data-row="<scenario id>"]` a scenario. In each row, one cell a run of the plan, `[data-run="<the run's name>"]` (a fix check's `<plan>-old` and `<plan>-new`, an experiment's `<plan>-a` and `<plan>-b`, a comparison's `…-arm-N`, any other plan's own name), holding that run's `cells` |
| `how-sure` | the button on a change's page that opens and closes the statistics. Its text is "How sure"; `aria-expanded` says which. `?stats=1` in the address opens it |
| `stats` | the opened statistics, shown only while "How sure" is open: the server's fixed lines for the change (the limit sentence among them, once), the outcome-by-outcome line and the table |
| `not-seen`, `leaves-out` | on a plan's page, how many scenarios recorded runs did not show reaching the change, in how many conversations and when: `not-seen` in a plan that covers every scenario, with its link to the smaller comparison, `leaves-out` in one that left them out, with its link to the full one |
| `run-reached`, `run-all` | on a plan's page, the sheet each of those links opens (`?reached=1`, `?all=1`). It holds the button that makes the other plan |
| `edit` | "The edit" on a change's page: the file's name and the diff's added and removed lines, each `[data-diff="add"]` or `[data-diff="del"]`. Over 40 lines, 40 are shown and `edit-more` ("Show all") shows the rest. `same-file` is the setup file where both sides ran on the same one: last, and closed |
| `what-ran`, `what-it-did`, `where-it-lands`, `every-conversation` | the blocks of a change's page under the edit, in this order from the top; the `band` of facts comes after them |
| `pair` | in `what-it-did`, the one conversation shown before and after, with `data-scenario` and `data-seed`. Each side is `[data-side="before"]` or `"after"`, holding `reply` (the agent's last words, as captured, with `own-code` after them where the agent's own code wrote them) and `ended` (the outcome). `rule-line` is the setup rule that decided the after side; `open-conversation` links to the conversation's page, opened at the step that decided it (`?at=decided`) |
| `back`, `moved-line`, `finding` | in `what-it-did`, the server's lines for the change, each once: `back` for a scenario an earlier change made worse, `moved-line` for each scenario that moved, `finding` for any other |
| `rest-line` | in `what-it-did`, the count of the scenarios with no verdict and the sentence that a run this size can miss a small change |
| `limit-line` | in `what-it-did`, the limit sentence and the demo's line on it, where nothing moved or the run was too small to tell. Anywhere else they are in `stats` alone |
| `unclear` | in a row of `every-conversation`, that the outcome moved and not clearly enough to count |
| `reason` | in a row of `every-conversation` (`[data-row="<scenario id>"]`), why two different counts got no verdict |
| `demo-banner`, `next` | on the demo's system only: the banner saying this was a recorded demo, and the block of what to try next. No other system's page has either |
| `funnel-sheet` | the sheet of the funnel, with `data-state`: `drawn`, `not-captured`, `no-step-counts`, `none-failing`, `not-asked` (Trace was not asked about this change's side, and the sheet says why), `trace-refused` (it was asked and gave no answer) |
| `funnel` | the funnel. Each row is `[data-step="N"]` holding `step-name`, `reached`, `ended`, `baseline-reached` and `bar`; opened, it holds `ends`. Above it: `trace-baseline` (why the baseline's side is missing, when it is). Under it: `trace-compare` (why Trace gives no comparison of the two sides), `cannot-say` (one for each line), and `excluded` when there is one |
| `timeline` | the Timeline tab's panel, with `data-state`: `drawn` or `not-available` |
| `waterfall` | the waterfall. Each side is `[data-side="after"]` (this change) or `[data-side="before"]`; each row `[data-span="<span id>"]` with `data-depth` (0 for a root) and `data-kind` (Trace's own `kind`), holding `span-name`, `bar`, `duration`, and for an error `error-type` and, when it may be shown, `error-message`. A bar with no end has `data-open`. `tree-unknown` is the one line for `parents: null` |
| `transcript` | the Transcript tab's panel, with `data-state`: `text` or `no-text`. Each step is `[data-step]`; `they-part` marks where the two part; each string of text is `content`; a cut string is followed by `truncated`. `?at=decided` opens it at the call that decided the outcome, or where the two part, and `?step=N` at the N-th step: that step has `data-marked="true"`, and `landed` above the steps, with `data-step` and `data-why` (`call`, `part`, `asked`), holds the button `to-top` |
| `decisions` | P10's four decisions |

Also:

- **A row of a list** is `[data-row="<the record's name>"]`: a change's comparison name
  (`cs-agents-compare-12`), a run's or plan's name, a scenario's id, a system's name; on the
  System map's table, a part's node id. The
  baseline's row on P1 also has `data-kind="baseline"`. On P7 the rows of "Across changes" are the
  comparisons' names; the one whose funnel is read has `aria-current="true"`, and each holds a
  link or button that chooses it (`?change=<n>`).
- **A row that opens** (a scenario's row on P2, a step of the funnel) holds a button with
  `aria-expanded`.
- **A tab inside a page** has `role="tab"` in a `role="tablist"`, with `aria-selected`: Scenarios,
  Code and Run on P2; Transcript and Timeline on P8; Structure and Where it changes on P9.
- **A proposed setup change** on P10 is `[data-setup-change="<its id>"]`, holding its Accept and
  Skip.
- **A time, a date, an age or a duration** is in a `time` element, wherever it is shown.

### The System map (P9)

P9 is the map's own page, and `tests/f13_map/README.md` lists its hooks, words and address.
These tests hold it only as one of the twelve routes and for the shared rules, by that list's
names: each part is `[data-map] [data-part="<node id>"]` and a click selects it; the
selected part has `data-selected="true"` and its sheet is `[data-sheet]`; a change the sheet
names is `[data-change="<comparison's name>"]` holding its chip; a part's count is
`[data-ended-here]`; the command is in `[data-line="ran"]`. `part` in the address is the part's
node id, and a part's chip anywhere leads to `/{system}/map?part=<node id>`. An address that
names no part says "No part of that name is on the map."

### Chips

`[data-chip="change|run|scenario|part|conversation"]`, holding an `svg[data-icon]` of the same
kind and the thing's name, with a `title` that names the kind in a sentence. An `a` with `href`
when the thing has a page. A thing with no page is a `span` with `data-muted` and no `href`.

A change's chip reads `#12`, its comparison's number. A run's, a scenario's and a part's read
the thing's name; a conversation's names its seed. Each row of P7's fourth sheet names its
conversation with a conversation chip. On the System map's drawing a part and a scenario are
the map's own elements, which select on a click; they are not chips.

### Words the tests hold

The dashboard's own sentences: the five "nothing behind it" sentences and their actions, the
words for unknown, the started-by table (`test_d_shared.py`, `STARTED`), the paid lines, the
footer's sentence, the limit sentence as O41 gives it, each state's primary action and each
state's sentences (`test_d_states.py`, `STATES`). Backticks and runs of white space are not
held. A Copy button's words are "Copy" and what it copies ("Copy `poisson`" on Changes with
nothing set up).

Four wordings the tests fix as well:

- **Money** is written with a dollar sign: `$7.31`. Progress is "7 of 12".
- **A count with its noun:** "2 behind" (Setup's badge), "2 scenarios were not run", "11 ended
  here" (a funnel row), "and 2 others" (a funnel row's name).
- **A scenario's badge on P7.** A change moved a scenario when that scenario's cell in the
  change's `prove.by_event.<event>.cells[]` carries a verdict word of Prove's (`verdict`), which
  is how the words layer reads it. The badge then reads that cell's word and the change's
  number, "worse in #12"; with no such change it reads "steady".
- **The error state's badge** reads "could not read".

## How the stand-in is put in each state

What a test changes in the recorded answers to reach a state the fixture does not. Where the
contract names no field for it, the choice is this folder's.

| State | What is answered |
|---|---|
| nothing set up | O6 lists no system; O7 answers 404 |
| set up, no baseline | the system's `state` is `set_up`, `baseline: null`; O31 answers 404 `no_baseline`; no comparison |
| a baseline, nothing measured | `state: baseline`, `latest: null`; O32 is empty |
| part of the set run | O33's `tested.scenarios` is the count that ran, `tested.not_run` a list of scenario ids, and O44 has no cell for them |
| stopped by the cap | O33 has `verdict: null`, `sentence: null`, `stopped: "cap"`, `prove: null`; a job has `status: stopped`, `stop_reason: "cap"` |
| not ready | the plan has `ready: false` and `not_ready: {reason, sentence}`; for a key, `keys[].found` is `false` |
| expired | the plan's `expires_at` is before the clock and it has no job |
| failed | the job has `status: failed`, and O27 has 25 lines |
| text not captured | the run's `captured.text` is `false`, and O40 answers 404 |
| Setup, does not validate | O9's `problems` holds `{line, key, sentence}` |
| Setup, no `poisson.toml` | O9 answers 404, reason `no_setup` |
| Setup, unreadable | O9 answers 503 |
| a system that cannot be read | its record has `state: null` and `problem: "folder_missing"` |
| a change that has left the 10 | a job's `result` names a comparison O32 does not list (`cs-agents-compare-1`, `-2`) |
| timings not available | Trace's `timings` has the conversation in `not_listed` with its `why`, or the key is absent |

## The stand-in API

`standin/api.py`, standard library only. It serves the dashboard's files and answers `/api/v1`
from `standin/recorded/`: 273 exchanges for the fixture's base scene, and two small scenes laid
over it (`behind`: two setup changes pending; `worded`: a wording model on this machine).

- **The recordings are the lab's own local server's answers,** asked the way a page asks.
  `standin/record.py` made them through the server's loader (`tests/contract/local_server.py`),
  with the stand-in Trace printing Trace's own layout (`steps`, and `timings` with parents).
- **Nothing is laid over by hand.** O41's `lines` are the server's own. In `worded` the
  stand-in wording model says one sentence with no number, which the server's check passes
  (`standin/recorded/ABOUT.md`). `standin/recorded/SHA256SUMS` holds each recording's digest,
  which `test_d_recordings.py` checks, with no path of the machine left in any recording.
  Recording twice from one tree gives the same bytes.
- **Two answers to know:** a comparison's `where` without `max_mde_hr` carries each side's own
  Trace document and no `compare`; and the stand-in answers a page's O20 with the recorded plan
  that is ready.
- **The map and the downstream envelopes are in poisson-graph's own layout,** as the server
  serves them and as the map's tests read them. The stand-in holds no answer for a `files`
  ask; that is the map's tests' to hold.
- **What it adds to the recordings:** paging (`limit`, `cursor`), the list filters, `scenario`
  and `timings_of` on O36 and O37, a plan from O20 or O23, a job from O24 that O28 stops, and
  O14 and O15 on a pending setup change. It works out no number.
- **What a test does to it:** `answer` and `alter` change what a call answers; `hold` keeps a
  call waiting, so loading can be seen; `stop` and `start` are `poisson down` and `poisson up`;
  `requests` is everything a page asked for, each with its contract id.
- `standin/serve.py` serves it by hand and prints a link: `python tests/f0_dashboard/standin/serve.py`.

States the fixture does not reach (a running job, two systems, a run stopped by the cap, a
`started` that is not `null`, a span with no end) are made by changing the recorded answers,
in the test that needs them. The fixture has 8 scenarios in its set, of which 4 ran, 3 seeds
each, 12 conversations a run; `cs-agents-compare-12` is the comparison with both sides
captured. Its map has seven parts (an agent, three services, three tools), with ids like
`service:orders-api`.

## When the dashboard's files are missing

Every test fails with one line: `the dashboard is not built: there is no …/dashboard/index.html`,
raised inside the test's own call. Nothing errors at collection or in a fixture, and no browser
is started.
