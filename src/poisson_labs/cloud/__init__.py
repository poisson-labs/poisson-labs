"""Signing in to Poisson Cloud from a terminal, and sending it results: `poisson login`, `poisson logout`
and `poisson cloud`, and what the chat and `poisson approve` send when a run has ended.

Nothing here is imported by the local server or by the coding agent's server, and nothing here
imports the local server's code: a caller hands in its client of that server. The parts:

- `_address`: the cloud address, and which addresses are refused.
- `_http`: the one client for a cloud address. No other file here opens a connection.
- `_keep`: what a sign-in leaves on this machine, in the keychain and under `~/.poisson/cloud`.
- `_clean`: a text somebody else chose, as it may be printed; and what a token looks like.
- `_clock`: the time, and waiting.
- `_sign_in`: `poisson login`, step by step.
- `_system`: which system a folder is.
- `_answers`: for which folder, team and system id a person on this machine said yes.
- `_log`: what became of each try to send a result.
- `_send`: sending one result, what waits, and the earlier ones.
- `_ask`: turning sending on and off, and the one question.
- `_commands`: the three commands.
"""
