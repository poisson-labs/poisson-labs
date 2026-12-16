# Changelog

All notable changes to Poisson Labs (the `poisson-labs` package) are written here. The format
follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[semantic versioning](https://semver.org/).

## 0.1.2 — 2026-12-16

The hardening release. The lab now keeps provider keys to the addresses you agree to and out
of what it runs, holds every job to what it may spend, and answers the local server's requests
more strictly. These fixes are listed under Security. Everyone on 0.1.1 or earlier should
upgrade: `pip install --upgrade poisson-labs`, or `uv tool upgrade poisson-labs`.

Tested with: poisson-graph 0.2.1, poisson-prove 0.7.2, poisson-trace 0.5.2, poisson-tasks
0.4.7, poisson-break 0.3.5, poisson-labs-demo 0.1.0, mcp 2.3.0, openai 3.71.0, anthropic 2.22.0,
Python 3.11 to 3.13.

### Security

What the lab does now that it did not do in 0.1.1 and earlier. Upgrade to 0.1.2 to have
all of it.

- **A key goes to an address other than its provider's own only after you agree.** A
  `[[hosts]]` row named `openai` or `anthropic` whose address is not `https://api.openai.com`
  or `https://api.anthropic.com` (a proxy, a gateway of your own, a port on this machine), and
  every tool host's row, which names a variable of your environment, now holds a plan back
  until you have agreed to it. The plan says each variable and each address, and names the one
  command that asks: `poisson approve <plan>` shows them and asks `Send them? [y/N]` once.
  Nothing is sent before the yes. The agreement is kept in the lab's home folder, for that
  folder, that address and that variable; change any of the three and you are asked again. A
  checkout cannot bring its own agreement, and a coding agent's tools cannot give one. After
  the yes the plan lists each such row with the day you agreed, and so does the dashboard. A
  row on the provider's own address asks nothing, and a run on recorded replies asks nothing.
  A setup that uses a proxy or a tool host gets this one question the first time. The pull
  request check on a runner asks nobody: there the rows of the committed `poisson.toml` are
  agreed by its being committed, as the file itself is accepted there, and a file edited after
  the checkout is not.
- **Every git the lab starts is given a short environment.** Each is started with `PATH`,
  `HOME`, `LANG` and `LC_ALL`, the variables that say where git reads its configuration, and
  nothing else: no provider key and no token. The file system monitor is off for every command,
  and `diff`, `show` and `log` run no external diff program and no text converter, so a
  checkout's own git configuration starts none of them on a read.
- **A pin's check runs with no key, and imports its own modules.** The Python that checks a
  pinned test in your folder is started without any key in its environment and without that
  folder first on its import path.
- **A finished job's keys are let go when it ends.** The server no longer keeps a job's gateway,
  and the environment its keys were read into, until someone next reads the job.
- **A `.env` value is read as other tools read it.** An unquoted value ends at a `#` that
  follows white space, the last of several lines for one variable is the one read, and quotes
  are taken off only as a matching pair. A plan now says the file and line a key is read from,
  never its value.
- **That you accepted `poisson.toml` is kept in the lab's home folder.** The record beside the
  file, `.poisson/lab/registration.json`, is no longer what decides whether a plan may run, so a
  folder that arrives with one of its own is not accepted until you accept it: its plan says
  `setup_unaccepted` and names `poisson approve <plan>`. `poisson approve` keeps the acceptance
  in the home, by a digest of the folder's path and the file's digest. A system the lab already
  knows is moved once, when this version first starts, from the record in its checkout, so
  nobody is asked again for a file they accepted. A folder registered from this version on
  starts unaccepted and is accepted with `poisson approve`, once; `poisson mcp install` still
  writes the record beside the file, which `poisson doctor` and the change map read. On a
  runner, the pull request check accepts the committed file as before.
- **A link the dashboard sends you to stays on the dashboard.** Every redirect the local server
  answers with is a path on its own address. A request whose path starts with two slashes, or
  a slash and a backslash, is refused with 400, and a header the server cannot send is an
  error answer, not a dropped connection.
- **An `Idempotency-Key` holds across a restart and is one call's.** The key that made a plan,
  a job, a pin or a production case is kept with it, so the same request after a restart
  answers what it made and makes nothing twice. A key used again on a different call is refused
  with `key_reused`. A path with a trailing slash is the same call, and a registration that
  found the system already there keeps its key too.
- **A pin plan answers the same for any path outside your system's folder.** A finding path
  that leads outside the folder is answered the same way whether or not a file is there, and
  a pin made in one system is not planned again from another.
- **A pin's copy command ends its options before the folder names.** It is now
  `mkdir -p -- <to> && cp -R -- "<from>/." <to>/`, and a `to` with a part that starts with a
  dash is refused.
- **The lab's copy of a pin is yours alone to read.** Its files are written with mode 600 and
  its folders with 700.
- **Masking of production conversations covers more.** This applies to reading production
  conversations, which is still switched off in this version. A value used as a key of an
  object is masked like any other, a masked number keeps its type and length, and a masked
  address or account number is one that still reads as valid. A read's own flags may not name
  the options the lab sets itself (`--store`, `--run`, `--json`, `--with-text`,
  `--conversation`). The log of a read that fails holds Trace's lines with each personal
  value and key masked.
- **A stopped job stops spending at the stop.** From the moment you stop a job, its gateway
  opens no conversation and answers no model or tool call, whichever of the run's processes
  asks. A call already on its way keeps its line in the ledger, so the job's spend is what its
  gateway tallied.
- **A stopped job ends, whatever it left running.** A job's Prove now runs in a process group
  of its own and a stop interrupts the whole group, as Ctrl-C at a terminal would. The job
  waits for Prove, not for its output pipes: a process the run started that outlives Prove is
  ended a few seconds later and named in the job's log, so it no longer holds the job as
  running with the queue behind it.
- **Every end of a job says what it spent.** A job stopped while it waited has spent `0`, and
  counts `0` against the month's cap of the pull request check. A pin job and a demo recording
  show their spend while they run, as other jobs do.
- **A revised pin plan keeps its recording.** A pin plan that replays a recording at $0 is
  still a $0 replay after `revise`. A pin plan whose dry run did not finish, or printed no
  cost, is not ready and says why.
- **Each run of a fix or an experiment is listed at its own side's cost.** The two runs add up
  to what the job spent, and a side that ran on recorded replies is listed at $0.
- **A replay plan with a tape missing is not ready.** A replay opens each conversation's tape by
  its cell and seed, and the plan now counts tapes the same way: a comparison needs the tape of
  every conversation of the baseline it is paired with. A plan missing one says how many are
  missing.
- **The pull request check is never worded by a model.** The wording call answers the check's
  client with the tools' fixed lines only, as it answers a coding agent's: asked or not, no
  model is called and nothing is kept. The check's model calls are its runs', under the
  month's cap.

### Changed

- **The keyless demo stays.** `poisson look --demo` now lays the demo down in a folder of its
  own, `airline-support`, inside the folder you run it in, and leaves it there with the runs made
  in it, registered with the lab on your machine. Before, it ran in a temporary folder and
  removed everything when it ended, so `poisson up`, the dashboard and `poisson mcp install` had
  nothing to act on afterwards. The command says where the folder is, what to run in it next, and
  that deleting the folder removes it. It is still $0: recorded replies, no key read, and each
  run asks for a `y` first. Run again, it goes on from where the folder is: a baseline already
  recorded is kept, and a demo that has been run through says so. A demo whose folder was
  deleted starts clean. A second copy in another folder is refused, naming the first.
  `poisson look --demo --work FOLDER` is the throwaway it was: everything inside `FOLDER`,
  removed at the end.
- **The demo's last lines no longer tell an installed lab to install itself.** The install line
  is printed only when the demo ran through `uvx`. Without a terminal, the line that says a
  person must type `y` now names the command to run: `poisson look --demo`.
- **`poisson` asks the first-run question again.** The chat's "try the demo, or set up this
  repo" question said what any other answer does, and is asked again each time `poisson` opens
  in a folder with no `poisson.toml`.
- **The MCP tools refuse in a second checkout of a system's repo.** A folder whose
  `poisson.toml` names a system that another folder already is, is not registered: `poisson up`
  said so, and the tools answered from the other folder's runs and made plans under its system.
  Now `verdict`, `where_runs_die`, `evidence`, `setup`, `plan`, `job`, `fix_check`, `pin` and
  `pins` refuse there with the line `poisson up` prints and what to do, and `systems` says that
  this folder is none of the systems it lists. A system asked for by name is answered as before.
- **`poisson doctor` says the checkout name `poisson mcp install` says.** With no name recorded,
  both now say the repo `poisson.toml` puts the agent in, and that `--here NAME` records another.
  The doctor said "no repo name yet" straight after the install had named the checkout.
  `poisson doctor --json` is unchanged: `here` is the recorded name, or null.
- **The chat's banner names every tool the install brings.** It kept its own list of four and left
  out Graph. It now reads the list `poisson doctor` reads, so the two cannot differ. In a window
  too narrow for the line beside the fish, the line stands whole under it.
- **The chat says that the server it starts stays.** The line about the local server now says it
  keeps running after the chat closes, and that `poisson down` stops it. `poisson init` said so
  already.
- **`poisson doctor` in a folder with no `poisson.toml` offers two next steps**: `poisson look
  --demo`, which needs no setup, and `poisson init`. It named only the second.
- **`poisson doctor` says what it checked of each coding agent**: whether `poisson` is added to
  the agent's config in this folder (`claude-code: poisson added (.mcp.json)`, or `poisson not
  added here`). It said "not installed", which read as if the coding agent itself were missing.
  `poisson doctor --json` is unchanged.
- **The doctor's fix for Tasks' tokenizer is `poisson tasks doctor --fix --yes`**, which works
  however the lab was installed (`uv tool install` puts only `poisson` on PATH), and the line
  says that only `poisson tasks` needs the tokenizer.
- **A call with no output limit to a model with a large maximum output needs room for it
  under the cap.** A `gpt-5.2` call with no output limit is held at about $1.80 (128,000 output
  tokens), so a run of such calls under a smaller cap stops before the first call is sent, and
  says so with the figures. Set an output limit on the agent's calls, or a cap that holds one
  call's worst case above what the run is expected to spend.
- **Tested with the newest release of each tool**: poisson-graph 0.2.1 (was 0.1.2),
  poisson-prove 0.7.2 (was 0.7.1), poisson-trace 0.5.2 (was 0.5.1), poisson-tasks 0.4.7 (was
  0.4.6) and poisson-break 0.3.5 (was 0.3.4), and with openai 3.71.0 and anthropic 2.22.0. So
  `poisson doctor` on a new install says no tool is newer than this lab was tested with.

### Added

- **The README lists every tool a coding agent gets**, one line each, under "What your coding
  agent can ask", and `poisson --help` and `poisson mcp install --help` name them. They named
  one of eleven.
- **`poisson pin verify` is in `poisson --help`**, has its own `--help`, and `pin` is in the
  list of commands printed for a word that is not one.

### Fixed

- **A live plan whose cap cannot hold one call says so before you approve it.** The gateway
  holds each call's worst case against the cap before sending it: the call's output limit, or
  for a call that names none the most its model can answer (about $1.80 for `gpt-5.2`). A plan
  under a cap below that is now not ready (`cap_under_hold`), and names the model, what is
  held for one call and a cap that would fit. Before, the plan was ready and its job stopped
  before its first call. When the agent's calls name an output limit, the lab reads it from
  the system's finished conversations and counts one call at that limit.
- **The verdict counts the outcome your setup declares as its success, whatever its name.** The
  verdict, the statistics, an experiment's answer, the commit status and the check's summary read
  the outcome named `resolved`, and for a system with another name in `[outcomes] success` they
  read the first outcome Prove lists, which is `app_error`. A change that broke six of nine
  scenarios was reported as "0 of 9 scenarios got worse". They now read the outcome whose `kind`
  Prove gives as `success`. So do the seeds and conversations that `evidence`, `where_runs_die`,
  `/where` and `/pin` say resolved, the conversations kept in a check's result file, and the
  limits on the dashboard's pages. For a run on its own, which Prove gives no such document, the
  setup file is read. If a document declares no success, the answer says so and names the outcome
  it counts; `app_error` is never counted in its place.
- **A verdict no longer says "0 of 9 scenarios got worse" when another outcome got worse.** Prove's
  word covers every outcome it compared, and the count is of the success alone. When the success
  got no worse, the line with the 0 is left out of the verdict, the experiment and the commit
  status. The check's summary and the where answer say which outcome no scenario moved on, and
  the dashboard names the outcome beside a word that is not about the success. Where the success
  rose and a failure rose with it, it gives both: "safer, worse on `timeout`".
- **A scenario's page says when Trace was not asked, or gave no answer, and why.** Trace is asked
  about a side of a change only when a conversation of it ended in a failure, and to compare the
  two sides only at a hazard ratio you give. The page said nothing of the second, and for a side
  with no failures it said that the installed Trace prints no step counts, which was not the
  reason.
- **The README's "Removing it" says what each folder holds**, and names the ones it left out: the
  caches Prove and Trace keep, and `.poisson/` and `prove-runs/` in each repo you set up.
- **The team container's address keeps answering after one failed connection.** The gate and
  the edge (its relay and its outbound proxy) each stopped taking connections for good the first
  time taking one failed: when the container was out of file descriptors for a moment, or a
  connection was reset before it was taken. The team's address then answered nothing until the
  container was restarted. Each now waits a moment and takes the next connection.
- **The MCP `plan` tool names its own arguments, never a flag.** With no size it said "Give it
  in points with --detect", and with the old code unknown, "Name it with --base". A coding agent
  cannot pass a flag: the answers now name `max_mde` (a fraction written as text) and `base`, in
  the answer's lines, in `not_ready` and in the plan document the result carries. A pin plan
  with no scenario names `scenario` in `pin_of`. A next step that was a chat command with a flag
  is given as a call of the tool, or left to the person where the tool has no argument for it.
  The command line and the chat say what they said.
- **The README says both ways a run starts**: a `y` typed at a plan in a terminal, or Start on
  the plan's page in the dashboard. It said a typed `y` was the only one. It also says what the
  plain `poisson mcp install --for claude-code` writes: the coding agent's config file, and
  nothing else.
- **A live run of an agent that sends several calls at once, with no output limit, no longer
  stops "at its cap" after one call.** The gateway holds each call's worst case against the cap
  before the call is sent. A call that named no output limit held all that was left of the cap
  while it was out, so a second call sent meanwhile (an agent's guardrail calls beside its own,
  for example) was refused and the run ended as a cap stop, at any cap. Now such a call is held
  at its true worst case: its request as input plus the model's own maximum output tokens, at
  the row's dearest rates. Each row of the price table carries the model's maximum output
  (`max_output_tokens`), read from the provider's model page, with the page and the date. A
  model with no known maximum keeps the earlier hold. ([#25](https://github.com/poisson-labs/poisson-labs/issues/25))
- **A call that does not fit what is left of the cap waits for the run's calls in flight.**
  It is looked at again each time one of them has its answer, and is refused only when it still
  does not fit with none in flight, or after 300 seconds, the longest the gateway waits on a
  host for one answer. A waiting call sends nothing. The cap is still the hard stop: no call is
  sent that could take the run past it.
- **A stop that is not the cap being reached says so.** When a call is refused before it is
  sent while the tally is under the cap, the job's last line, `poisson approve`, the chat and
  the MCP `job` tool say which call it was, its model, what was held for it and what was left,
  and what to set: an output limit on that call, or a higher cap. The job carries the same as
  `refused_call`. "Stopped at its cap" is said only when the tally reached the cap.
- **A smoke whose conversations all ended in the system's own error ends `failed`, not
  `done`.** Its last line says how many conversations errored and, where a model host refused
  the request (HTTP 400, 404 or 422), the host's own message, and that a refused call is not
  billed. A baseline in that state stays done and says the same on its last line.
- **A demo folder with an edit of your own runs live when its key is found.** The plan of
  such a folder said to set a key for the system's model and run it live, and stayed not ready
  with the key set. Now, with every key the run needs found, a smoke, a baseline or a
  comparison of the edited tree is planned as on any system: live, with its hosts and keys
  listed, capped, and started only by a person. A comparison says when the baseline it pairs
  with ran on the demo's recorded replies. With no key the plan says what it said before. The
  unedited demo and its planted change still replay at $0 and look for no key, and a plan made
  on recorded replies never runs live. ([#17](https://github.com/poisson-labs/poisson-labs/issues/17))
- **A fix check on the demo says the demo cannot show one.** The demo's planted change is not
  committed, so there is no commit for the old code; the plan now says that, in place of asking
  for `--base`.

## 0.1.1 — 2026-12-14

A small release for poisson-prove 0.7.2. The lab accepts any Prove from 0.6.0 on, so with 0.1.0
a new install would take Prove 0.7.2 once it is out and could say "every scenario moved" of a
run where one scenario did not move. 0.1.1 reads Prove 0.7.2's new count and says what
happened; it reads Prove 0.7.1 and older as before. Upgrade the lab before or together with
Prove: `pip install --upgrade poisson-labs`, or `uv tool upgrade poisson-labs`.

Tested with: poisson-graph 0.1.2, poisson-prove 0.7.1, poisson-trace 0.5.1, poisson-tasks
0.4.6, poisson-break 0.3.4, poisson-labs-demo 0.1.0, mcp 2.3.0, Python 3.11 to 3.13.

### Fixed

- **A run with an unchanged scenario that has no detection limit no longer reads as "every
  scenario moved".** From poisson-prove 0.7.2, a comparison's `max_mde_unchanged` is also null
  when a scenario that showed no significant change has no detection limit in either direction
  (too few conversations to flag a change, for example), and the new `n_unchanged_without_limit`
  counts those scenarios. The lab read every null as "every scenario moved", so with Prove 0.7.2
  installed it would have said that of a run where one scenario did not move and could not be
  measured. Now the verdict, `where` for the whole run, an experiment's answer, the pull request
  check's status and summary, and the MCP `job` tool's finding say that the scenario showed no
  significant change but has no detection limit, name it (the first, when there are several), and
  state no limit. A count of 0, or a Prove that prints no count (0.7.1 and older), reads as
  before.

### Changed

- **Tested with poisson-trace 0.5.1** (was 0.5.0), its newest release, so `poisson doctor` on a
  new install no longer says Trace is newer than this lab was tested with.

## 0.1.0 — 2026-12-13

The first final release of the lab. Poisson Labs measures a change to an AI agent before it
ships: it maps the agent's system, says which scenarios a change can reach, and runs the same
conversations before and after the change to say whether the agent got better or worse.
`poisson-labs` is the lab you run on your own machine: one install, one command, `poisson`,
and the five Poisson tools behind it.

0.1.0 holds everything 0.1.0a1 held, listed under that heading below, with one fix. It is a
final release, so a plain `pip install poisson-labs` installs it and no install line needs
`--pre`; every install command the lab prints drops `--pre` with it. Until 1.0 a new minor
version may change commands, output and file layouts. Upgrading from 0.1.0a1 keeps the
coding-agent configs and the record of a checkout it wrote.

Tested with: poisson-graph 0.1.2, poisson-prove 0.7.1, poisson-trace 0.5.0, poisson-tasks
0.4.6, poisson-break 0.3.4, poisson-labs-demo 0.1.0, mcp 2.3.0, Python 3.11 to 3.13.

### Fixed

- **`poisson down` no longer loses a server that is slow to answer.** When the local server
  did not answer within one second (busy with a job, or on a loaded machine), `poisson down`
  said it was not running and removed its address file, leaving the server and its job running
  where no later `poisson down` or `poisson up` could find them. `poisson up` did the same
  before trying to start a second server on the taken port. Now only a port where nothing
  listens counts as a stopped server. A server that takes the call and does not answer within
  five seconds is left as it is, its address file kept, and the command says it did not answer
  in time: run it again in a moment, or `poisson doctor` to see the server's state.

## 0.1.0a1 — pre-release

The first pre-release of the lab. Poisson Labs measures a change to an AI agent before it ships:
it maps the agent's system, says which scenarios a change can reach, and runs the same
conversations before and after the change to say whether the agent got better or worse.
`poisson-labs` is the lab you run on your own machine: one install, one command, `poisson`.

Commands, output and file layouts may still change before 0.1.0. Install it with
`pip install poisson-labs==0.1.0a1`, or `pip install --pre poisson-labs`.

Tested with: poisson-graph 0.1.2, poisson-prove 0.7.1, poisson-trace 0.5.0, poisson-tasks
0.4.6, poisson-break 0.3.4, poisson-labs-demo 0.1.0, mcp 2.3.0, Python 3.11 to 3.13.

### Added

- **One install brings the tools.** `pip install poisson-labs` brings the five Poisson tools,
  each at a lowest version with no upper bound, and the keyless demo's recorded run at one exact
  version: Prove (whether a change made the agent better or worse, with the statistics), Trace
  (where two recorded runs first differ), Tasks (the scenarios an agent is measured on), Break
  (what breaks an agent, and how badly) and Graph (the system map). `poisson prove …`,
  `poisson trace …` and the rest reach each tool with its own output and exit code.
- **`poisson doctor`** says what is installed and whether the folder is ready, with a line for
  each tool and the demo, and prints the one command that mends what is missing. On Python 3.14
  the install leaves Trace and Tasks out, and the doctor says so.
- **A first run with no key.** `poisson look --demo` lays a small made-up airline support agent,
  with its model replies recorded, in a folder of its own, and runs a baseline and a comparison
  with a planted change, each only after you type `y`. It costs $0 and prints Prove's verdict
  with the smallest change the run could have caught.
- **`poisson look`** reads one of your own repos through a throwaway copy and prints its system
  map, what is downstream of your last change, and a dry-run plan. It writes nothing in the repo.
- **`poisson init` and `poisson setup`.** `init` proposes a `poisson.toml`, the setup file that
  describes your agent's system, and writes it once you accept it; `setup` shows the one behind
  a repo and writes what you accept.
- **The `downstream` tool for coding agents.** `poisson mcp` serves it over MCP, and
  `poisson mcp install --for claude-code | codex | cursor | generic` adds it to a coding agent
  for the repo. Asked what a change can reach, the coding agent answers from the system map:
  the parts a change can reach, the scenarios that pass through them, and what is not known.
  It runs nothing, spends nothing and opens no connection.
- **The local server and its dashboard.** `poisson up` starts the lab's server on this machine
  and prints a link to its dashboard; `poisson down` stops it. `poisson` alone opens
  the chat in your terminal.
- **Runs start only on a typed `y`.** Every run is a plan first, with its estimated cost, and
  starts only when you type `y` at it in your own terminal (`poisson approve NAME`); nothing in
  the lab starts one on a flag. A run of your own agent calls the model API you set up, with
  your key.
- **A pull request check on your own runner.** `poisson github setup` writes the repo's
  workflow file once you have read it and typed `y`; `poisson github run` is its one step; and
  `poisson open` opens a check's result file on this machine.
- **The open harness** (`poisson_labs.harness`) runs one conversation of your own agent on a
  scenario, with a simulated customer, through the lab's gateway, and decides its outcome by the
  setup's rules. Metric adapters for DeepEval and Ragas come with the `deepeval` and `ragas`
  extras.
- **Answers worded by a model** of your choice, with OpenAI's API in the plain install and
  Anthropic's API behind the `anthropic` extra.

## 0.0.1 — 2026-09-21

A placeholder that holds the name on PyPI. It has no `poisson` command.
