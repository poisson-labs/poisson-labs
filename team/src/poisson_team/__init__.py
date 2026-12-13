"""The team container: the open lab on a team's own server, behind one login the team sets.

`poisson_team` is installed into the team image only. It is not part of the `poisson-labs`
wheel. It uses the standard library alone, as the lab's local server does, and reads the
lab's own package (`poisson_labs`) where it must read what the local server reads: a
checkout's `poisson.toml`.

Modules: `deploy` (the one command and its verbs), `gate` (TLS, the team login, the forward
to the local server), `edge` (the inbound relay and the outbound proxy), `shim` (the Prove
shim), `health` (the `lab` container's health check), `login` (the passphrase), `lab` (the
`lab` container's own command), `envs` (a system's environment).
"""

__version__ = "0.1.0a1"

#: The project name every verb gives `docker compose`.
PROJECT = "poisson-team"
LAB_CONTAINER = "poisson-team-lab"
EDGE_CONTAINER = "poisson-team-edge"
#: Where the team folder is, by default, on the host and in the deploy container.
DEFAULT_FOLDER = "/srv/poisson-team"
#: The gate's port inside the `lab` container and the edge's inbound port.
GATE_PORT = 8443
#: The edge's outbound proxy, on the `inside` network only.
PROXY_PORT = 3128
#: The lab's local server's port on the `lab` container's loopback.
LAB_PORT = 7878
