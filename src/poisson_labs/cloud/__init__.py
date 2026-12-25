"""Signing in to Poisson Cloud from a terminal: `poisson login`, `poisson logout` and
`poisson cloud`.

Nothing here is imported by the local server or by the coding agent's server, and nothing here
imports the local server's code. The parts:

- `_address`: the cloud address, and which addresses are refused.
- `_http`: the one client for a cloud address. No other file here opens a connection.
- `_keep`: what a sign-in leaves on this machine, in the keychain and under `~/.poisson/cloud`.
- `_clean`: a text somebody else chose, as it may be printed; and what a token looks like.
- `_clock`: the time, and waiting.
- `_sign_in`: `poisson login`, step by step.
- `_commands`: the three commands.
"""
