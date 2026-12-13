# What 0.1.0a1 writes

The files the lab's MCP installer (F6) and its record of a checkout (F7) write at 0.1.0a1. Every
later release of `poisson-labs` is run against these files as they are (F1.18). **Never edit
one.** A later release that writes a new format adds a folder beside this one and keeps its
reader for these.

| file | what it is | where it sits in a project |
|---|---|---|
| `claude-code.mcp.json` | Claude Code's config | `.mcp.json` |
| `cursor.mcp.json` | Cursor's config | `.cursor/mcp.json` |
| `codex.config.toml` | Codex's config | `.codex/config.toml` |
| `*.setup-below.*` | the same three, written when the setup file is at `agent/poisson.toml` | the same |
| `registration.json` | the lab's record of the checkout, `poisson.lab.registration/1` | `.poisson/lab/registration.json`, beside the setup file |
| `lab.gitignore` | the ignore file written before the record | `.poisson/lab/.gitignore` |
| `poisson.toml` | the setup file the record accepted; its digest is the record's `setup_sha256` | the project's top, or `agent/` |

Every name is made up. The record's one repo folder, `/srv/poisson-f1-fixture/helpdesk-tools`,
is on no machine: a record holds the paths of the machine that wrote it, and a later release
reads it on another.

The two JSON configs are as `json.dumps(..., indent=2)` writes them, with one final line break.
When the built version is 0.1.0a1, F1.18's tests hold its own `poisson mcp install` to writing
them to the byte, and Codex's table and the record by their parsed keys.
