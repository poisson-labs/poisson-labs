"""The versions this release was tested with.

One exact version of each requirement of the plain install and of the `anthropic` extra's
package, and the Python versions the tests ran on. It is plain text: nothing here is computed,
and importing it loads nothing else. The README's tested-with table equals it row for row.
`poisson doctor` says when an installed tool is newer than its version here, which is not a
failure.
"""

TESTED = {
    "poisson-graph": "0.2.2",
    "mcp": "2.3.0",
    "opentelemetry-api": "1.46.2",
    "opentelemetry-sdk": "1.46.2",
    "httpx": "0.29.0",
    "requests": "2.34.2",
    "openai": "3.73.0",
    "poisson-prove": "0.7.3",
    "poisson-trace": "0.5.2",
    "poisson-tasks": "0.4.8",
    "poisson-break": "0.3.5",
    "poisson-labs-demo": "0.1.0",
    "anthropic": "2.22.0",
    "python": ("3.11", "3.12", "3.13"),
}
