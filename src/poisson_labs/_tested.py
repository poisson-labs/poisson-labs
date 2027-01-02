"""The versions this release was tested with.

One exact version of each requirement of the plain install and of the `anthropic` extra's
package, and the Python versions the tests ran on. It is plain text: nothing here is computed,
and importing it loads nothing else. The README's tested-with table equals it row for row.
`poisson doctor` says when an installed tool is newer than its version here, which is not a
failure.
"""

TESTED = {
    "poisson-graph": "0.2.7",
    "mcp": "2.4.1",
    "opentelemetry-api": "1.46.2",
    "opentelemetry-sdk": "1.46.2",
    "httpx": "0.29.0",
    "requests": "2.34.2",
    "openai": "3.76.1",
    "openinference-instrumentation-openai": "0.1.81",
    "poisson-prove": "0.7.7",
    "poisson-trace": "0.8.0",
    "poisson-tasks": "0.7.2",
    "poisson-break": "0.3.12",
    "poisson-labs-demo": "0.1.1",
    "anthropic": "2.25.0",
    "python": ("3.11", "3.12", "3.13"),
}
