# poisson-labs

Ask your coding agent what a change to your agent can reach.

Poisson Labs measures a change to an AI agent before it ships. It maps the agent's system, says
which scenarios a change can reach, and runs the same conversations before and after the change
to say whether it made the agent better or worse. `poisson-labs` is the lab you run on your own
machine: one install, one command, `poisson`, and the five Poisson tools behind it.

Site: https://poissonlabs.ai. Docs for coding agents: https://poissonlabs.ai/llms.txt.

## Install

    pip install poisson-labs

or, to have the `poisson` command on your PATH in an environment of its own:

    uv tool install poisson-labs

This is 0.1.1. Until 1.0 a new minor version may change commands,
output and file layouts; the CHANGELOG says what each release changed.

## A first run, with no key

The demo is a small made-up airline support agent with its model replies recorded, so it uses
no key and costs $0:

    poisson look --demo

It lays the agent down in a folder of its own, `airline-support`, inside the folder you run it
in, and asks you to type `y` twice: once for the baseline and once for a comparison with a
planted change. Then it prints Prove's verdict, with the smallest change the run could have
caught. The folder stays, with both runs recorded, and the command ends by saying where it is.
From that folder, `poisson up` shows the two runs in the dashboard, and
`poisson mcp install --for claude-code` lets your coding agent ask about the demo, as it would
about your own agent (below). Delete the folder when you are done with it.

To try it without installing anything, run it through uvx:

    uvx --from "poisson-labs==0.1.0" poisson look --demo

`poisson look` in one of your own repos reads it through a throwaway copy and prints its system
map, what is downstream of your last change, and a dry-run plan. It writes nothing in the repo.

## Your own agent

From the repo that holds your agent:

    poisson init

`init` proposes a `poisson.toml`, the setup file that describes your agent's system, and writes
it once you accept it. Then add the `downstream` tool to your coding agent (Claude Code, Codex,
Cursor or another MCP client):

    poisson mcp install --for claude-code

and ask it:

    what's downstream of the file I just changed?

The coding agent answers from your agent's system map: the parts a change can reach, the
scenarios that pass through them, and what is not known.

`poisson` alone opens the chat in your terminal. `poisson up` starts the lab's local server on
this machine and prints a link to its dashboard. `poisson approve NAME` shows a plan and starts
it only on a `y` you type. `poisson doctor` says what is installed and whether the folder is
ready; `poisson --help` lists every command.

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

Trace and Tasks support Python 3.11 to 3.13. On Python 3.14 the install leaves those two out
and `poisson doctor` says so.

To move to a newer release, run the install line again with `--upgrade`:

    pip install --upgrade poisson-labs

## What it reads, and what it never does

It reads `poisson.toml`, the setup file that describes your agent's system, and the runs
recorded on this machine. For a question about uncommitted changes or a pull request it reads
your local git clone. With no `poisson.toml` in the folder, `poisson init` proposes one.

The `downstream` tool and `poisson look` run nothing, spend nothing and send nothing: they
start no agent and no run, call no model, and open no connection. A run starts only when you
type `y` at a plan in your own terminal, and nothing in the lab starts one on a flag. A run of
your own agent calls the model API you set up, with your key, and the plan shows its estimated
cost first.

`poisson mcp install` writes your coding agent's config file in the project, and the lab's own
record of the checkout under `.poisson/lab/` beside `poisson.toml`.

## What it needs

- Python 3.11, 3.12 or 3.13.
- git 2.24 or later, for questions about uncommitted changes and pull requests.
- A full clone, for a pull request question.
- git 2.44 or later, if the clone is a partial clone.

## Tested with

This release's tests ran against exactly these versions.

| | version |
|---|---|
| poisson-graph | 0.1.2 |
| mcp | 2.3.0 |
| opentelemetry-api | 1.46.1 |
| opentelemetry-sdk | 1.46.1 |
| httpx | 0.29.0 |
| requests | 2.34.2 |
| openai | 3.68.0 |
| poisson-prove | 0.7.1 |
| poisson-trace | 0.5.1 |
| poisson-tasks | 0.4.6 |
| poisson-break | 0.3.4 |
| poisson-labs-demo | 0.1.0 |
| anthropic | 2.20.0 |
| Python | 3.11, 3.12, 3.13 |

## Not built yet

A hosted service, with accounts for a team, is not built yet; the lab runs on your own machine.
The repository's `team/` folder holds a container that runs the lab on a team's own server
behind one shared passphrase; it is not part of this package.

## Removing it

    pip uninstall poisson-labs
    uv tool uninstall poisson-labs

Use the line of the installer that installed it. Uninstalling removes the package and leaves
what it wrote on this machine. To remove that too, delete two folders: `~/.poisson/lab`, and
`~/.local/state/poisson-labs` (under `$XDG_STATE_HOME` instead when that is set). The tools the
install brought stay until each is uninstalled by its own name. A demo folder you laid down is
yours: delete it when you are done with it.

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
