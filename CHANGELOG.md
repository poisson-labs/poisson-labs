# Changelog

All notable changes to Poisson Labs (the `poisson-labs` package) are written here. The format
follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[semantic versioning](https://semver.org/).

## 0.1.0a1 — unreleased

The first pre-release of the lab. Install it with `pip install --pre poisson-labs`.

### Added

- One install, one command: `poisson`. It brings Prove, Trace, Tasks, Break and Graph, each at
  a floor, and the demo's recorded run at one exact version, and reaches each tool as
  `poisson prove …`, `poisson trace …` and so on. `poisson doctor` says what is installed and
  prints the command that mends what is missing.
- The `downstream` tool for coding agents over MCP (`poisson mcp`, and `poisson mcp install
  --for claude-code | codex | cursor | generic`): what a change can reach in the agent's system
  map, the scenarios that pass through it, and what is not known.
- `poisson look`, which reads a repo through a throwaway copy and prints its system map, what
  is downstream of the last change and a dry-run plan, and `poisson look --demo`, the keyless
  airline demo on recorded replies.
- `poisson init`, which proposes a `poisson.toml` and writes it once accepted, and `poisson setup`,
  which shows the one behind a repo and writes what you accept.
- The lab's local server (`poisson up`, `poisson down`), its API and its dashboard; the
  terminal chat (`poisson` alone); plans started only on a typed `y` (`poisson approve`).
- `poisson github setup` and `poisson github run`, a pull request check on your own runner, and
  `poisson open` for its result file.
- The open harness (`poisson_labs.harness`), which runs one conversation of your own agent on a
  scenario, with a simulated customer, through the lab's gateway, and decides its outcome by the
  setup's rules; metric adapters for DeepEval and Ragas come with the `deepeval` and `ragas`
  extras.
- Wording answers with Anthropic's API, behind the `anthropic` extra.

## 0.0.1 — 2026-09-21

A placeholder that holds the name on PyPI. It has no `poisson` command.
