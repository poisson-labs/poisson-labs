# poisson-labs

Ask your coding agent what a change to your agent can reach.

Poisson Labs measures a change to an AI agent before it ships. It maps the agent's system, says
which scenarios a change can reach, and runs the same conversations before and after the change
to say whether it made the agent better or worse. `poisson-labs` is the lab you run on your own
machine: one install, one command, `poisson`, and the five Poisson tools behind it.

Site: https://poissonlabs.ai. Docs for coding agents: https://poissonlabs.ai/llms.txt.

## Install

Needs Python 3.11, 3.12 or 3.13.

    python3.13 -m venv .venv
    source .venv/bin/activate
    pip install poisson-labs

The first two lines make an environment and turn it on; in a new terminal, run the second again.
Or, with [uv](https://docs.astral.sh/uv/), which needs neither and puts the `poisson` command on
your PATH:

    uv tool install --python 3.13 poisson-labs

This is 0.1.6. Until 1.0 a new minor version may change commands,
output and file layouts; the CHANGELOG says what each release changed.

## A first run, with no key

    poisson demo

A minute or two, no key, $0. It puts a sample airline support agent in `./airline-support`
(a fork of OpenAI's open source Customer Service Agents Demo), shows what Poisson Labs
reads from its code, runs it, makes one edit to a prompt, runs the same requests again,
and shows you a conversation that changed, before and after. Then it opens the dashboard
on that change. The model's replies were recorded, once for each version; the agent's
code runs on your machine. Actions, errors and turn limits decide how each conversation
ended. No model grades.

It asks nothing for its own two runs: they replay recordings and cost $0. Every other
run shows its plan first and starts only on your yes.

With nothing installed:

    uvx --from "poisson-labs==0.1.6" poisson demo

Run this way it stays up until Ctrl-C. Install the lab to keep the dashboard.

The folder is yours. What to try in it, each at $0:

| Try | How | What it shows |
|---|---|---|
| Read the numbers | `poisson`, then `/stats` | the statistics behind the verdict |
| Ask where they ended | `poisson`, then `/where` | Trace's answer for the request |
| Ask a coding agent | `poisson mcp install --for claude-code`, then "Why did change 1 get worse, and which tool call did it?" | the lab's read tools on a real result |
| Check a fix | `git checkout .`, then `/plan compare` in `poisson`, and `y` | the same conversations again, and whether the request is back |
| See it again | `poisson demo` | the saved result; nothing runs |
| Start over | delete `./airline-support`, then `poisson demo` | a fresh run; the old conversations go with the folder |

`poisson look` in one of your own repos reads it through a throwaway copy and prints its system
map, what is downstream of your last change, and a dry-run plan. It writes nothing in the repo.

## Your own agent

From the repo that holds your agent:

    poisson init

`init` proposes a `poisson.toml`, the setup file that describes your agent's system, and writes
it once you accept it. Then add the lab's tools to your coding agent (Claude Code, Codex,
Cursor or another MCP client):

    poisson mcp install --for claude-code

and ask it:

    what's downstream of the file I just changed?

The coding agent answers from your agent's system map: the parts a change can reach, the
scenarios that pass through them, and what is not known.

## What your coding agent can ask

`poisson mcp install` gives your coding agent these tools. Ask in plain words and it picks the
one that answers:

- `downstream`: what a change can reach in your agent's system map: the parts, the scenarios, and what is not known.
- `systems`: the systems on this machine, and whether each is set up, has a baseline, or has a measured change.
- `verdict`: whether a measured change made the agent worse: Prove's verdict, the scenarios that moved, and the smallest change the run could have seen.
- `where_runs_die`: the step most of the conversations that did not resolve ended at, counted by Trace.
- `evidence`: the conversations behind an answer, each by its seed, with one conversation's text when you ask for it.
- `setup`: whether `poisson.toml` is accepted and current with the repo, and a check of the file before a run.
- `plan`: the plan for a run: how many conversations, the estimated cost and the cap, the smallest change it could catch, and how you approve it.
- `job`: whether a run is waiting for you, queued, running or done, and what it found.
- `fix_check`: what a fix check found: whether the conversations that did not resolve now do, and whether anything else moved.
- `pin`: a pinned test made from one recorded conversation that resolved, with the command that copies it into your repo.
- `pins`: the pinned tests made on this machine.

None of them can start a run or spend. `plan` makes a plan and stops: the run starts only when
you approve it, with `poisson approve NAME` in your terminal or Start on the plan's page in the
dashboard. `poisson pin verify NAME` is yours to run too: it runs a pinned test on your code and
on the code before your change, and says whether it tells the two apart.

`poisson` alone opens the chat in your terminal. `poisson up` starts the lab's local server on
this machine and prints a link to its dashboard, where Start on a plan's page starts its run.
`poisson approve NAME` shows a plan and starts it only on a `y` you type. `poisson doctor` says what is installed and whether the folder is
ready; `poisson --help` lists every command.

## Checking a pull request

The lab can run your agent on each pull request, on a machine of your own, and say on the pull
request whether the change made it better or worse. In the folder that holds `poisson.toml`:

    poisson github setup

It asks for your runner's labels, the most one check may spend and the most they may all spend in a
month. Then it shows the workflow file, and writes `.github/workflows/poisson.yml` on a `y` you type.
You commit it.

On each pull request the workflow runs `poisson github run`. It runs the scenarios on the pull
request's code, compares them with your baseline, and leaves three things: a commit status with the
verdict, a summary on the workflow run's page, and a result file. A check that would cost more than
a cap is not started.

**The runner** is a self-hosted one, never GitHub's. It needs:

- the labels in the file, and a home folder that stays from one job to the next: the baseline and
  the month's spending are kept there.
- `poisson` on its PATH, and git 2.24 or later.
- what your agent needs to run: its packages, its services and its model keys.

**The first baseline** is what a check compares with. Once the file is on your default branch:

    gh workflow run poisson.yml -f run=baseline

or, on GitHub, Actions, Poisson, Run workflow.

**A red status does not stop a merge by itself.** Your repo's branch rule does. The status to name
there is `poisson / NAME`, with the name your `poisson.toml` gives the system.

**If the repo is public,** go to Settings, Actions, General and choose "Require approval for all
external contributors". Without it, a pull request from a fork can run steps of its own on your
runner. Read what a pull request changes before you approve its run: the check runs its code. GitHub
advises against self-hosted runners on public repos at all.

To look into a check, download its result file from the workflow run's Artifacts and open it in the
dashboard on your own machine:

    poisson open poisson-result.zip

## One install brings the tools

The one install brings the five Poisson tools and the demo's recorded run, so nothing else
needs installing:

- Prove says whether a change to your agent made it better or worse, with the statistics.
- Trace says where two recorded runs first differ.
- Tasks holds the scenarios an agent is measured on.
- Break says what breaks an agent, and how badly.
- Graph draws the system map the `downstream` tool answers from.
- The demo is a small made-up system with its recorded replies, to try the lab on with no key.

Each tool keeps its own command, and `poisson` reaches each one:

    poisson prove --help
    poisson trace --help
    poisson tasks --help
    poisson break --help
    poisson graph --help

`poisson prove …` is `poisson-prove …` with the same words: the output and the exit code are
the tool's own. `poisson doctor` has a line for each tool and for the demo, and when one is
missing or does not start it prints the one command that mends it.

On Python 3.14, Prove, Trace, Break and Graph install with the lab. Tasks supports Python 3.11 to
3.13: on 3.14 the install leaves it out and `poisson doctor` says so.

To move to a newer release, upgrade the lab and its tools together. Name the tools too: with
`poisson-labs` alone, pip leaves a tool at its old version while that version still fits.

    python -m pip install --upgrade poisson-labs poisson-prove poisson-trace poisson-break poisson-graph 'poisson-tasks; python_version < "3.14"'

or, where you installed it with uv:

    uv tool upgrade poisson-labs

The next command that uses the lab's server, `poisson` and `poisson up` among them, moves a server
left running to the new version. A run that is going on keeps the old one until it ends.

## What it reads, and what it never does

It reads `poisson.toml`, the setup file that describes your agent's system, and the runs
recorded on this machine. For a question about uncommitted changes or a pull request it reads
your local git clone. With no `poisson.toml` in the folder, `poisson init` proposes one.

The `downstream` tool and `poisson look` on a repo run nothing, spend nothing and send nothing: they
start no agent and no run, call no model, and open no connection. A run starts in one of two
ways, both yours: a `y` you type at a plan in your own terminal, or Start pressed on the plan's
page in the dashboard. The demo's own two runs are the one exception: they replay recordings, need
no key, cost $0 and start without asking. Nothing in the lab starts one on a flag, and no tool your
coding agent calls can start one. A run of your own agent calls the model API you set up, with your
key, and the plan shows its estimated cost first.

A key is sent to its provider's own address. When `poisson.toml` names any other address for a
key (a proxy in front of your provider, or a tool host of your agent's), the plan says the
variable and the address and waits: `poisson approve` asks you once, and nothing is sent before
your yes. No tool your coding agent calls can give it.

In this version your results, prompts, outputs and keys stay on your disk: the lab sends no
result anywhere. What it would send for one result, if sending results were on, is a result
record, and you can read it today. `poisson results preview NAME`
prints the record of one comparison, baseline or run, by the name the dashboard shows, exactly as
the lab's local server builds it on this machine. `poisson results format` prints the record's
format: every field, what it is and where it comes from, and what is never in it (a prompt, an
output, a scenario's input, a path on the machine, a key, or the name of whoever started a run).
Two of its fields carry a tool's own document whole, Trace's for where a run's conversations
end and Prove's for a comparison; Trace's names each step by the name your code gives it. The
local server serves the same format as a page at `/api/v1/results/format.html`.
`poisson results write --hunt NAME --to FOLDER` writes the record of each run of one Break hunt
into a folder, one file a run, and sends nothing.

`poisson mcp install --for claude-code` writes your coding agent's config file in the project
(`.mcp.json` for Claude Code) and nothing else. With `--here`, `--repo` or `--accept` it also
writes the lab's own record of the checkout under `.poisson/lab/` beside `poisson.toml`. Until
`--here NAME` records a name, the checkout goes by the repo `poisson.toml` puts the agent in, and
`poisson doctor` says the same name.

## What it needs

- Python 3.11, 3.12 or 3.13.
- git 2.24 or later, for questions about uncommitted changes and pull requests, and for the
  pull request check.
- A full clone, for a pull request question.
- git 2.44 or later, if the clone is a partial clone.

## Tested with

This release's tests ran against exactly these versions.

| | version |
|---|---|
| poisson-graph | 0.2.7 |
| mcp | 2.4.1 |
| opentelemetry-api | 1.46.2 |
| opentelemetry-sdk | 1.46.2 |
| httpx | 0.29.0 |
| requests | 2.34.2 |
| openai | 3.76.1 |
| openinference-instrumentation-openai | 0.1.81 |
| poisson-prove | 0.7.7 |
| poisson-trace | 0.8.0 |
| poisson-tasks | 0.7.2 |
| poisson-break | 0.3.12 |
| poisson-labs-demo | 0.1.1 |
| anthropic | 2.25.0 |
| Python | 3.11, 3.12, 3.13 |

On Python 3.14 poisson-prove, poisson-trace, poisson-break and poisson-graph install with the lab,
and poisson-tasks does not. The lab's own tests run on 3.11, 3.12 and 3.13 only.

## Not built yet

A hosted service, with accounts for a team, is not built yet; the lab runs on your own machine.
The repository's `team/` folder holds a container that runs the lab on a team's own server
behind one shared passphrase; it is not part of this package.

## Removing it

    pip uninstall poisson-labs
    uv tool uninstall poisson-labs

Run `poisson down` first if the local server is running, then use the line of the installer that
installed it. Uninstalling removes the package and leaves what it wrote on this machine. To
remove that too, delete what you find of these:

- `~/.poisson/lab` holds the local server's own files: the systems it knows, its plans, jobs and
  results, the addresses you agreed a key may be sent to, and the token its pages are opened with.
- `~/.local/state/poisson-labs` holds what the chat keeps: its history, your choice of model and
  your place in `/learn`. It is under `$XDG_STATE_HOME` instead when that is set.
- `~/.cache/poisson-prove` and `~/.cache/poisson-trace` are the two tools' own: Prove's record of
  the runs it has compared, and each tool's log of an error.
- `.poisson/` and `prove-runs/` are in each repo you set up, beside `poisson.toml`: the lab's
  record of the checkout, and the runs.
- The `poisson` entry that `poisson mcp install` added to your coding agent's config, in the same
  repo: `.mcp.json` for Claude Code, `.cursor/mcp.json` for Cursor, `.codex/config.toml` for Codex.
  Take out that entry and leave the rest. While it is there, the coding agent starts a command that
  is gone.

A key you pasted at the first run is in the macOS keychain under its variable's name. A model you
let the chat pull is Ollama's. The tools the install brought stay until each is uninstalled by its
own name. A demo folder you laid down is yours: delete it when you are done with it.

## Contributing

How to set up, run the tests and send a change is in
[CONTRIBUTING.md](https://github.com/poisson-labs/poisson-labs/blob/main/CONTRIBUTING.md).
What changed in each release is in
[CHANGELOG.md](https://github.com/poisson-labs/poisson-labs/blob/main/CHANGELOG.md).

## Licence

MIT: see [LICENSE](https://github.com/poisson-labs/poisson-labs/blob/main/LICENSE). The
bundled fonts and the packages the lab depends on are listed, with their licences, in
[NOTICE](https://github.com/poisson-labs/poisson-labs/blob/main/NOTICE).

## Citation

```bibtex
@software{poisson_labs,
  title  = {Poisson Labs},
  author = {{Poisson Labs}},
  year   = {2026},
  url    = {https://github.com/poisson-labs/poisson-labs}
}
```
