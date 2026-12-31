"""Every call contract 1.3 names, as data: what `GET /contract` lists, and what the local
server answers for a call it does not serve.

The open calls of 1.1 are all served. The open calls 1.2 adds are served call by call: each is
listed with `served` true or false, and one this server does not serve yet answers
`not_in_this_version`. A cloud call that is live answers 402 with the fixed sentence of its
feature. A reserved cloud call, a call made only at a cloud address, the change runner's calls
and the control plane's own answer `not_in_this_version`, as any path outside the contract does.
"""

from __future__ import annotations

from typing import Any

from poisson_labs import __version__

from . import _wire as wire

#: Every tool schema id this backend may serve.
TOOLS = (
    "poisson-prove.diff/1", "poisson-prove.sweep/1", "poisson-prove.runs/1", "poisson-prove.check/1",
    "poisson-trace.where/1", "poisson-trace.compare/1",
    "poisson.system_map/1", "poisson.downstream/1", "poisson.walk_receipt/1",
    # Added in 1.2: a fix record's `trace`, and a production read's.
    "poisson-trace.fix-check/2", "poisson-trace.import/1",
)
#: The tool schema ids this server serves from a pre-release of the tool: Trace's, until a
#: release of Trace names them stable. Each is also in `TOOLS`.
#:
#: Trace 0.1.0 names where/1, compare/1 and fix-check/2 stable, and all three have left the list.
#: With where/1 and compare/1 off the list, the shared contract test of those two documents runs,
#: and holds this server to carrying both byte for byte. import/1 is not named stable, and stays.
TOOLS_WAITING = (
    "poisson-trace.import/1",
)
#: `checkout`: this server runs on the machine that holds the repository and the tools.
LIMITS = {"tenants": 1, "tokens": 1, "checkout": True}

#: id, method, path under /api/v1.
OPEN: tuple[tuple[str, str, str], ...] = (
    ("O1", "GET", "/health"),
    ("O2", "GET", "/contract"),
    ("O3", "GET", "/whoami"),
    ("O4", "GET", "/doctor"),
    ("O5", "GET", "/keys"),
    ("O6", "GET", "/systems"),
    ("O7", "GET", "/systems/{system}"),
    ("O8", "POST", "/systems"),
    ("O9", "GET", "/systems/{system}/setup"),
    ("O10", "POST", "/setup/check"),
    ("O11", "POST", "/systems/{system}/setup/proposals"),
    ("O12", "PUT", "/systems/{system}/setup"),
    ("O13", "GET", "/systems/{system}/setup/changes"),
    ("O14", "POST", "/systems/{system}/setup/changes/{change}/accept"),
    ("O15", "POST", "/systems/{system}/setup/changes/{change}/skip"),
    ("O16", "GET", "/systems/{system}/send"),
    ("O17", "PUT", "/systems/{system}/send"),
    ("O18", "GET", "/systems/{system}/map"),
    ("O19", "POST", "/systems/{system}/downstream"),
    ("O20", "POST", "/systems/{system}/plans"),
    ("O21", "GET", "/systems/{system}/plans"),
    ("O22", "GET", "/plans/{plan}"),
    ("O23", "POST", "/plans/{plan}/revise"),
    ("O24", "POST", "/plans/{plan}/start"),
    ("O25", "GET", "/jobs"),
    ("O26", "GET", "/jobs/{job}"),
    ("O27", "GET", "/jobs/{job}/log"),
    ("O28", "POST", "/jobs/{job}/stop"),
    ("O29", "GET", "/systems/{system}/runs"),
    ("O30", "GET", "/runs/{run}"),
    ("O31", "GET", "/systems/{system}/baseline"),
    ("O32", "GET", "/systems/{system}/comparisons"),
    ("O33", "GET", "/comparisons/{comparison}"),
    ("O34", "GET", "/comparisons/{comparison}/diff"),
    ("O35", "GET", "/comparisons/{comparison}/check"),
    ("O36", "GET", "/runs/{run}/where"),
    ("O37", "GET", "/comparisons/{comparison}/where"),
    ("O38", "GET", "/runs/{run}/rows"),
    ("O39", "GET", "/runs/{run}/rows/{row}"),
    ("O40", "GET", "/runs/{run}/rows/{row}/content"),
    ("O41", "POST", "/wording"),
    ("O42", "POST", "/imports"),
    ("O43", "GET", "/results/{record}/preview"),
    ("O44", "GET", "/comparisons/{comparison}/rows"),
    ("O45", "POST", "/session/code"),
    ("O46", "GET", "/results/format"),
    ("O46", "GET", "/results/format.html"),
)

#: The open calls contract 1.2 adds: id, method, path under /api/v1. Each is served from the
#: build that has it (`poisson_labs.server._new`), and listed either way.
NEW_OPEN: tuple[tuple[str, str, str], ...] = (
    ("O47", "GET", "/systems/{system}/fixes"),
    ("O48", "GET", "/fixes/{fix}"),
    ("O49", "GET", "/systems/{system}/experiments"),
    ("O50", "GET", "/experiments/{experiment}"),
    ("O51", "POST", "/systems/{system}/pins"),
    ("O52", "GET", "/systems/{system}/pins"),
    ("O53", "GET", "/pins/{pin}"),
    ("O54", "POST", "/pins/{pin}/verify"),
    ("O55", "POST", "/systems/{system}/production"),
    ("O56", "GET", "/systems/{system}/production"),
    ("O57", "GET", "/production/{read}"),
    ("O58", "POST", "/production/{read}/cases"),
    ("O59", "GET", "/production-cases/{case}"),
    ("O60", "GET", "/systems/{system}/agent-versions"),
    ("O61", "GET", "/systems/{system}/agent-version"),
    ("O62", "GET", "/systems/{system}/agent-versions/{ref}"),
    ("O63", "GET", "/systems/{system}/tags"),
    ("O64", "PUT", "/systems/{system}/tags/{tag}"),
    ("O65", "DELETE", "/systems/{system}/tags/{tag}"),
    ("O66", "GET", "/systems/{system}/boards"),
    ("O67", "GET", "/boards/{board}"),
)

#: id, method, path, live or reserved, feature word.
CLOUD: tuple[tuple[str, str, str, str, str], ...] = (
    ("C1", "POST", "/results", "reserved", "results"),
    ("C2", "POST", "/results/have", "reserved", "results"),
    ("C3", "POST", "/history/query", "reserved", "history"),
    ("C4", "GET", "/comparisons/{comparison}/before", "reserved", "history"),
    ("C5", "POST", "/downstream/before", "reserved", "history"),
    ("C6", "GET", "/systems/{system}/nodes/{node}/history", "reserved", "node_history"),
    ("C7", "GET", "/systems/{system}/timeline", "live", "timeline"),
    ("C8", "GET", "/systems/{system}/where/history", "reserved", "where_history"),
    ("C9", "POST", "/systems/{system}/plans", "reserved", "hosted_compute"),
    ("C10", "POST", "/systems/{system}/setup/pull-requests", "reserved", "setup_pull_request"),
    ("C11", "GET", "/systems/{system}/setup/shared", "live", "shared_setup"),
    ("C11", "PUT", "/systems/{system}/setup/shared", "live", "shared_setup"),
    ("C12", "POST", "/comparisons/{comparison}/share", "reserved", "share"),
    ("C13", "GET", "/comparisons/{comparison}/memo", "live", "memo"),
    ("C13", "GET", "/comparisons/{comparison}/memo.pdf", "live", "memo"),
    ("C14", "GET", "/systems/{system}/pull-requests", "live", "pull_requests"),
    ("C15", "GET", "/pull-requests/{pr}/report", "live", "pull_requests"),
    ("C16", "GET", "/pull-requests/{pr}/comment", "live", "pull_requests"),
    ("C16", "POST", "/pull-requests/{pr}/comment", "reserved", "pull_requests"),
    ("C17", "POST", "/gates/verdict", "reserved", "gate"),
    ("C18", "GET", "/systems/{system}/drift", "live", "drift"),
    ("C18", "PUT", "/systems/{system}/drift", "live", "drift"),
    ("C19", "POST", "/runs/{run}/rows/{row}/share", "reserved", "content_sharing"),
    ("C20", "GET", "/consent", "reserved", "content_sharing"),
    ("C20", "PUT", "/consent", "reserved", "content_sharing"),
    ("C20", "POST", "/content", "reserved", "content_sharing"),
    # Added in 1.2: reserved, and named to no user.
    ("C24", "GET", "/agent-versions/{digest}/runs", "reserved", "agent_version_history"),
)

#: The calls contract 1.3 adds: id, method, path under /api/v1. A client makes them at a cloud
#: address and never here: signing in and out, a team's members, invitations, tokens and audit
#: log, the records a cloud backend holds, its notices, and a system's task sets and their runs.
AT_A_CLOUD: tuple[tuple[str, str, str], ...] = (
    ("C25", "POST", "/auth/device"),
    ("C26", "POST", "/auth/device/token"),
    ("C27", "POST", "/auth/logout"),
    ("C28", "POST", "/auth/signout"),
    ("C29", "GET", "/signin/choices"),
    ("C29", "POST", "/signin/choose"),
    ("C30", "GET", "/members"),
    ("C30", "PUT", "/members/{member}"),
    ("C30", "DELETE", "/members/{member}"),
    ("C31", "GET", "/invitations"),
    ("C31", "POST", "/invitations"),
    ("C31", "DELETE", "/invitations/{invitation}"),
    ("C31", "POST", "/invitations/{invitation}/email"),
    ("C31", "POST", "/invitations/open"),
    ("C32", "GET", "/team"),
    ("C32", "PUT", "/team"),
    ("C33", "GET", "/tokens"),
    ("C33", "POST", "/tokens"),
    ("C33", "DELETE", "/tokens/{token}"),
    ("C33", "GET", "/tokens/{token}/origin"),
    ("C34", "GET", "/audit"),
    ("C35", "GET", "/results"),
    ("C35", "GET", "/results/{record}/held"),
    ("C35", "GET", "/installs"),
    ("C36", "POST", "/exports"),
    ("C36", "GET", "/exports"),
    ("C36", "GET", "/exports/{export}/parts/{n}"),
    ("C36", "DELETE", "/results/{record}"),
    ("C36", "DELETE", "/installs/{install}/results"),
    ("C36", "DELETE", "/systems/{system}"),
    ("C36", "POST", "/deletions"),
    ("C36", "GET", "/deletions"),
    ("C37", "GET", "/retention"),
    ("C37", "PUT", "/retention"),
    ("C38", "GET", "/notices"),
    ("C39", "GET", "/systems/{system}/task-sets"),
    ("C39", "POST", "/systems/{system}/task-sets"),
    ("C39", "GET", "/systems/{system}/task-sets/{set}"),
    ("C39", "DELETE", "/systems/{system}/task-sets/{set}"),
    ("C40", "POST", "/systems/{system}/task-runs"),
    ("C40", "GET", "/systems/{system}/task-sets/{set}/runs"),
    ("C40", "GET", "/systems/{system}/task-runs/{run}"),
    ("C40", "DELETE", "/systems/{system}/task-runs/{run}"),
    ("C40", "GET", "/systems/{system}/task-runs/{run}/beside/{other}"),
    ("C41", "GET", "/task-runs/format"),
    ("C41", "GET", "/task-runs/format.html"),
)

RUNNER: tuple[tuple[str, str, str], ...] = (
    ("C21.1", "POST", "/runner/permits"),
    ("C21.2", "POST", "/runner/leases"),
    ("C21.3", "POST", "/runner/runs"),
    ("C21.4", "POST", "/runner/leases/{lease}/end"),
    ("C21.5", "POST", "/runner/attributions"),
    ("C21.6", "POST", "/runner/refusals"),
    ("C21.7", "GET", "/runner/settings"),
)

PRODUCT: tuple[tuple[str, str, str], ...] = (
    ("C22.1", "GET", "/projects"),
    ("C22.2", "GET", "/projects/{project}"),
    ("C22.3", "POST", "/projects"),
    ("C22.4", "GET", "/projects/{project}/view"),
    ("C22.5", "GET", "/projects/{project}/triggers"),
    ("C22.6", "PUT", "/projects/{project}/triggers/{trigger}/cap"),
    ("C22.7", "GET", "/projects/{project}/triggers/change/settings"),
    ("C22.7", "PUT", "/projects/{project}/triggers/change/settings"),
    ("C22.8", "GET", "/projects/{project}/clones"),
    ("C22.8", "POST", "/projects/{project}/clones"),
    ("C22.9", "PUT", "/projects/{project}/schedule"),
    ("C22.10", "POST", "/projects/{project}/triggers/cron/run"),
    ("C22.11", "GET", "/projects/{project}/alerts"),
    ("C22.12", "PUT", "/projects/{project}/alerts"),
    ("C22.13", "DELETE", "/projects/{project}/alerts"),
    ("C22.14", "POST", "/projects/{project}/alerts/test"),
    ("C22.15", "POST", "/projects/{project}/ci-runs"),
    ("C22.16", "GET", "/projects/{project}/audits/{trigger}"),
    ("C22.17", "GET", "/projects/{project}/reports/{report}"),
    ("C22.18", "GET", "/projects/{project}/reports/{report}/memo"),
    ("C22.18", "GET", "/projects/{project}/reports/{report}/memo.pdf"),
    ("C22.19", "GET", "/projects/{project}/ci-comment/{report}"),
    ("C22.20", "GET", "/cap"),
    ("C22.21", "PUT", "/cap"),
    ("C22.22", "GET", "/prices"),
    ("C22.23", "POST", "/prices"),
    ("C22.24", "GET", "/ledger"),
    ("C22.25", "GET", "/spending-slot"),
    ("C22.26", "POST", "/spending-slot/release"),
    ("C22.27", "GET", "/projects/{project}/onboarding"),
    ("C22.28", "GET", "/projects/{project}/proposals"),
    ("C22.29", "GET", "/projects/{project}/next"),
    ("C22.30", "GET", "/projects/{project}/declared-names"),
    ("C22.31", "POST", "/systems/{system}/plans"),
    ("C22.32", "POST", "/projects/{project}/onboarding/confirm"),
    ("C22.33", "POST", "/projects/{project}/env"),
    ("C22.34", "GET", "/workspace"),
    ("C22.35", "GET", "/stamp"),
    ("C22.36", "GET", "/data-boundary"),
    ("C22.37", "GET", "/results/format"),
    ("C22.38", "POST", "/session/code"),
    ("C22.39", "POST", "/auth/session"),
    ("C22.40", "GET", "/comparisons/{comparison}/page"),
    ("C22.41", "POST", "/comparisons/page/stop"),
)

#: The feature words contract 1.1 names.
FEATURES = tuple(sorted({feature for *_, feature in CLOUD} | {"change_runner"}))


def matches(pattern: str, parts: list[str]) -> list[str] | None:
    """The path parts a pattern's braces take, or `None` when the path is not this pattern's."""
    wanted = pattern.strip("/").split("/")
    if len(wanted) != len(parts):
        return None
    taken = []
    for want, part in zip(wanted, parts):
        if want.startswith("{"):
            if not part:
                return None
            taken.append(part)
        elif want != part:
            return None
    return taken


def live_feature(method: str, parts: list[str]) -> str | None:
    """The feature word of the live cloud call this method and path is, if it is one."""
    for _, verb, pattern, state, feature in CLOUD:
        if state == "live" and verb == method and matches(pattern, parts) is not None:
            return feature
    return None


def document(served: Any = ()) -> dict[str, Any]:
    """`GET /contract`. `served` holds the ids of the 1.2 open calls this server serves as it
    stands now."""
    calls = [{"id": id, "method": method, "path": path, "kind": "open", "served": True, "max_bytes": None}
             for id, method, path in OPEN]
    calls += [{"id": id, "method": method, "path": path, "kind": "open", "served": id in served, "max_bytes": None}
              for id, method, path in NEW_OPEN]
    calls += [{"id": id, "method": method, "path": path, "kind": "cloud", "served": False, "max_bytes": None}
              for id, method, path, _, _ in CLOUD]
    calls += [{"id": id, "method": method, "path": path, "kind": "cloud", "served": False, "max_bytes": None}
              for id, method, path in AT_A_CLOUD + RUNNER + PRODUCT]
    return {"schema": "poisson.api.contract/1", "contract": wire.CONTRACT,
            "backend": {"name": "poisson-labs", "version": __version__},
            "calls": calls, "features": list(FEATURES), "tools": list(TOOLS), "tools_waiting": list(TOOLS_WAITING),
            "limits": dict(LIMITS)}
