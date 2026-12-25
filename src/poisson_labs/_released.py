"""What this version of the lab has switched on, read alike by the local server, the chat, the
`poisson` commands and the MCP server. It imports nothing, so a module that must not load the
server's own code can still read it."""

#: Whether this version reads production traces. The local server's `_production.AVAILABLE`
#: takes its value from here, and every other surface reads it here.
PRODUCTION_READS = False

#: Whether this version names signing in to Poisson Cloud: `poisson login`, `poisson logout` and
#: `poisson cloud`. While it is off they are commands only where a person set
#: `POISSON_CLOUD_ADDRESS`, or where a sign-in is kept, and nothing the lab prints names them.
CLOUD = False
