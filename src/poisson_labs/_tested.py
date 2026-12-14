"""The versions this release was tested with.

One exact version of each requirement of the plain install and of the `anthropic` extra's
package, and the Python versions the tests ran on. It is plain text: nothing here is computed,
and importing it loads nothing else. The README's tested-with table equals it row for row.
`poisson doctor` says when an installed tool is newer than its version here, which is not a
failure.
"""

TESTED = {
    "poisson-graph": "0.1.2",
    "mcp": "2.3.0",
    "opentelemetry-api": "1.46.1",
    "opentelemetry-sdk": "1.46.1",
    "httpx": "0.29.0",
    "requests": "2.34.2",
    "openai": "3.68.0",
    "poisson-prove": "0.7.1",
    "poisson-trace": "0.5.1",
    "poisson-tasks": "0.4.6",
    "poisson-break": "0.3.4",
    "poisson-labs-demo": "0.1.0",
    "anthropic": "2.20.0",
    "python": ("3.11", "3.12", "3.13"),
}
