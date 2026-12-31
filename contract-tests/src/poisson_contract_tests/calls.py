"""Every call of contract 1.3, as data.

`state` is one of:
  open      an open call; every backend serves the 1.1 ones (`OPEN`), and the ones 1.2 adds
            (`NEW_OPEN`, O47 to O67) are served call by call, as `GET /contract` says
  live      a cloud call that is live in 1.1
  address   a cloud call made only at a cloud address (1.3): `not_in_this_version` on the
            local server, and served call by call by a cloud backend
  reserved  a cloud call that is reserved; `not_in_this_version` everywhere
  runner    one of the change runner's seven
  product   one of the local product's own (C22)

Paths are below `/api/v1`. A part in braces takes a name or an id; `fill` puts the
fixture's names in.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping


@dataclass(frozen=True)
class Call:
    id: str
    method: str
    path: str
    state: str
    lists: bool = False        # answers poisson.api.list/1
    token: bool = True         # needs a token, or a session where `session` says so
    session: bool = False      # made by a signed-in person's browser session, and by no token
    headers: bool = True       # needs the two client headers
    type: str = "application/json"  # the answer's type where the contract names another
    feature: str | None = None  # the feature word of a cloud call
    scope: str | None = None    # C22's scope column
    since: str = "1.0"          # the contract version that added it; "1.2" and "1.3" are served call by call

    @property
    def kind(self) -> str:
        return "open" if self.state == "open" else "cloud"

    @property
    def key(self) -> tuple[str, str, str]:
        return (self.id, self.method, self.path)

    def fill(self, names: Mapping[str, str]) -> str:
        path = self.path
        for k, v in names.items():
            path = path.replace("{" + k + "}", v)
        return path


def _c(id, method, path, state, **kw) -> Call:
    return Call(id, method, path, state, **kw)


OPEN = (
    _c("O1", "GET", "/health", "open", token=False),
    _c("O2", "GET", "/contract", "open", token=False),
    _c("O3", "GET", "/whoami", "open"),
    _c("O4", "GET", "/doctor", "open"),
    _c("O5", "GET", "/keys", "open"),
    _c("O6", "GET", "/systems", "open", lists=True),
    _c("O7", "GET", "/systems/{system}", "open"),
    _c("O8", "POST", "/systems", "open", scope="plan"),  # open to `mcp` and `action`
    _c("O9", "GET", "/systems/{system}/setup", "open"),
    _c("O10", "POST", "/setup/check", "open"),
    _c("O11", "POST", "/systems/{system}/setup/proposals", "open", scope="write"),  # refused to `mcp`
    _c("O12", "PUT", "/systems/{system}/setup", "open"),
    _c("O13", "GET", "/systems/{system}/setup/changes", "open", lists=True),
    _c("O14", "POST", "/systems/{system}/setup/changes/{change}/accept", "open"),
    _c("O15", "POST", "/systems/{system}/setup/changes/{change}/skip", "open"),
    _c("O16", "GET", "/systems/{system}/send", "open"),
    _c("O17", "PUT", "/systems/{system}/send", "open"),
    _c("O18", "GET", "/systems/{system}/map", "open"),
    _c("O19", "POST", "/systems/{system}/downstream", "open"),
    _c("O20", "POST", "/systems/{system}/plans", "open"),
    _c("O21", "GET", "/systems/{system}/plans", "open", lists=True),
    _c("O22", "GET", "/plans/{plan}", "open"),
    _c("O23", "POST", "/plans/{plan}/revise", "open"),
    _c("O24", "POST", "/plans/{plan}/start", "open"),
    _c("O25", "GET", "/jobs", "open", lists=True),
    _c("O26", "GET", "/jobs/{job}", "open"),
    _c("O27", "GET", "/jobs/{job}/log", "open", lists=True),
    _c("O28", "POST", "/jobs/{job}/stop", "open"),
    _c("O29", "GET", "/systems/{system}/runs", "open", lists=True),
    _c("O30", "GET", "/runs/{run}", "open"),
    _c("O31", "GET", "/systems/{system}/baseline", "open"),
    _c("O32", "GET", "/systems/{system}/comparisons", "open", lists=True),
    _c("O33", "GET", "/comparisons/{comparison}", "open"),
    _c("O34", "GET", "/comparisons/{comparison}/diff", "open"),
    _c("O35", "GET", "/comparisons/{comparison}/check", "open"),
    _c("O36", "GET", "/runs/{run}/where", "open"),
    _c("O37", "GET", "/comparisons/{comparison}/where", "open"),
    _c("O38", "GET", "/runs/{run}/rows", "open", lists=True),
    _c("O39", "GET", "/runs/{run}/rows/{row}", "open"),
    _c("O40", "GET", "/runs/{run}/rows/{row}/content", "open"),
    _c("O41", "POST", "/wording", "open"),
    _c("O42", "POST", "/imports", "open"),
    _c("O43", "GET", "/results/{record}/preview", "open"),
    _c("O44", "GET", "/comparisons/{comparison}/rows", "open", lists=True),
    _c("O45", "POST", "/session/code", "open"),
    _c("O46", "GET", "/results/format", "open", token=False, headers=False, type="text/markdown"),
    _c("O46", "GET", "/results/format.html", "open", token=False, headers=False, type="text/html"),
)

#: The open calls contract 1.2 adds. Each is listed in `GET /contract` with `served` true or
#: false, and its tests run only where it is served.
NEW_OPEN = (
    _c("O47", "GET", "/systems/{system}/fixes", "open", lists=True, since="1.2"),
    _c("O48", "GET", "/fixes/{fix}", "open", since="1.2"),
    _c("O49", "GET", "/systems/{system}/experiments", "open", lists=True, since="1.2"),
    _c("O50", "GET", "/experiments/{experiment}", "open", since="1.2"),
    _c("O51", "POST", "/systems/{system}/pins", "open", scope="plan", since="1.2"),
    _c("O52", "GET", "/systems/{system}/pins", "open", lists=True, since="1.2"),
    _c("O53", "GET", "/pins/{pin}", "open", since="1.2"),
    _c("O54", "POST", "/pins/{pin}/verify", "open", scope="write", since="1.2"),
    _c("O55", "POST", "/systems/{system}/production", "open", scope="write", since="1.2"),
    _c("O56", "GET", "/systems/{system}/production", "open", lists=True, since="1.2"),
    _c("O57", "GET", "/production/{read}", "open", since="1.2"),
    _c("O58", "POST", "/production/{read}/cases", "open", scope="plan", since="1.2"),
    _c("O59", "GET", "/production-cases/{case}", "open", since="1.2"),
    _c("O60", "GET", "/systems/{system}/agent-versions", "open", lists=True, since="1.2"),
    _c("O61", "GET", "/systems/{system}/agent-version", "open", since="1.2"),
    _c("O62", "GET", "/systems/{system}/agent-versions/{ref}", "open", since="1.2"),
    _c("O63", "GET", "/systems/{system}/tags", "open", lists=True, since="1.2"),
    _c("O64", "PUT", "/systems/{system}/tags/{tag}", "open", scope="write", since="1.2"),
    _c("O65", "DELETE", "/systems/{system}/tags/{tag}", "open", scope="write", since="1.2"),
    _c("O66", "GET", "/systems/{system}/boards", "open", lists=True, since="1.2"),
    _c("O67", "GET", "/boards/{board}", "open", since="1.2"),
)

CLOUD = (
    _c("C1", "POST", "/results", "address", feature="results"),
    _c("C2", "POST", "/results/have", "address", feature="results"),
    _c("C3", "POST", "/history/query", "reserved", feature="history"),
    _c("C4", "GET", "/comparisons/{comparison}/before", "reserved", feature="history"),
    _c("C5", "POST", "/downstream/before", "reserved", feature="history"),
    _c("C6", "GET", "/systems/{system}/nodes/{node}/history", "reserved", feature="node_history"),
    _c("C7", "GET", "/systems/{system}/timeline", "live", lists=True, feature="timeline"),
    _c("C8", "GET", "/systems/{system}/where/history", "reserved", feature="where_history"),
    # C9 is O20 with `where: "hosted"` or `"cheapest"`, then O24: no path of its own.
    _c("C10", "POST", "/systems/{system}/setup/pull-requests", "reserved", feature="setup_pull_request"),
    _c("C11", "GET", "/systems/{system}/setup/shared", "live", feature="shared_setup"),
    _c("C11", "PUT", "/systems/{system}/setup/shared", "live", feature="shared_setup"),
    _c("C12", "POST", "/comparisons/{comparison}/share", "reserved", feature="share"),
    _c("C13", "GET", "/comparisons/{comparison}/memo", "live", type="text/html", feature="memo"),
    _c("C13", "GET", "/comparisons/{comparison}/memo.pdf", "live", type="application/pdf", feature="memo"),
    _c("C14", "GET", "/systems/{system}/pull-requests", "live", lists=True, feature="pull_requests"),
    _c("C15", "GET", "/pull-requests/{pr}/report", "live", feature="pull_requests"),
    _c("C16", "GET", "/pull-requests/{pr}/comment", "live", type="text/markdown", feature="pull_requests"),
    _c("C16", "POST", "/pull-requests/{pr}/comment", "reserved", feature="pull_requests"),
    _c("C17", "POST", "/gates/verdict", "reserved", feature="gate"),
    _c("C18", "GET", "/systems/{system}/drift", "live", feature="drift"),
    _c("C18", "PUT", "/systems/{system}/drift", "live", feature="drift"),
    _c("C19", "POST", "/runs/{run}/rows/{row}/share", "reserved", feature="content_sharing"),
    _c("C20", "GET", "/consent", "address", session=True, feature="consent"),
    _c("C20", "PUT", "/consent", "address", session=True, feature="consent"),
    _c("C20", "POST", "/content", "reserved", feature="content_sharing"),
    # 1.2: an agent version's runs from every machine, joined by digest. Reserved.
    _c("C24", "GET", "/agent-versions/{digest}/runs", "reserved", feature="agent_version_history", since="1.2"),
)

#: The calls 1.3 adds, each made only at a cloud address and served call by call. C25 to C27 sign a
#: terminal in and out; C28 to C41 are the web app's own, and no client of the lab makes one.
SIGN_IN = (
    _c("C25", "POST", "/auth/device", "address", token=False, since="1.3"),
    _c("C26", "POST", "/auth/device/token", "address", token=False, since="1.3"),
    _c("C27", "POST", "/auth/logout", "address", since="1.3"),
)
WEB_APP = (
    _c("C28", "POST", "/auth/signout", "address", session=True, since="1.3"),
    _c("C29", "GET", "/signin/choices", "address", token=False, since="1.3"),
    _c("C29", "POST", "/signin/choose", "address", token=False, since="1.3"),
    _c("C30", "GET", "/members", "address", session=True, since="1.3"),
    _c("C30", "PUT", "/members/{member}", "address", session=True, since="1.3"),
    _c("C30", "DELETE", "/members/{member}", "address", session=True, since="1.3"),
    _c("C31", "GET", "/invitations", "address", session=True, since="1.3"),
    _c("C31", "POST", "/invitations", "address", session=True, since="1.3"),
    _c("C31", "DELETE", "/invitations/{invitation}", "address", session=True, since="1.3"),
    _c("C31", "POST", "/invitations/{invitation}/email", "address", session=True, since="1.3"),
    _c("C31", "POST", "/invitations/open", "address", token=False, since="1.3"),
    _c("C32", "GET", "/team", "address", session=True, since="1.3"),
    _c("C32", "PUT", "/team", "address", session=True, since="1.3"),
    _c("C33", "GET", "/tokens", "address", session=True, since="1.3"),
    _c("C33", "POST", "/tokens", "address", session=True, since="1.3"),
    _c("C33", "DELETE", "/tokens/{token}", "address", session=True, since="1.3"),
    _c("C33", "GET", "/tokens/{token}/origin", "address", session=True, since="1.3"),
    _c("C34", "GET", "/audit", "address", session=True, since="1.3"),
    _c("C35", "GET", "/results", "address", session=True, since="1.3"),
    _c("C35", "GET", "/results/{record}/held", "address", session=True, since="1.3"),
    _c("C35", "GET", "/installs", "address", lists=True, session=True, since="1.3"),
    _c("C36", "POST", "/exports", "address", session=True, since="1.3"),
    _c("C36", "GET", "/exports", "address", lists=True, session=True, since="1.3"),
    _c("C36", "GET", "/exports/{export}/parts/{n}", "address", session=True, type="application/zip", since="1.3"),
    _c("C36", "DELETE", "/results/{record}", "address", session=True, since="1.3"),
    _c("C36", "DELETE", "/installs/{install}/results", "address", session=True, since="1.3"),
    _c("C36", "DELETE", "/systems/{system}", "address", session=True, since="1.3"),
    _c("C36", "POST", "/deletions", "address", session=True, since="1.3"),
    _c("C36", "GET", "/deletions", "address", lists=True, session=True, since="1.3"),
    _c("C37", "GET", "/retention", "address", session=True, since="1.3"),
    _c("C37", "PUT", "/retention", "address", session=True, since="1.3"),
    _c("C38", "GET", "/notices", "address", lists=True, session=True, since="1.3"),
    # A system's task sets, and the runs of them. `task_runs` is the feature word of both. A backend may serve
    # an id's other calls and not its `DELETE`: `served` is said of each call, never of an id.
    _c("C39", "GET", "/systems/{system}/task-sets", "address", lists=True, session=True, feature="task_runs", since="1.3"),
    _c("C39", "POST", "/systems/{system}/task-sets", "address", session=True, feature="task_runs", since="1.3"),
    _c("C39", "GET", "/systems/{system}/task-sets/{set}", "address", session=True, feature="task_runs", since="1.3"),
    _c("C39", "DELETE", "/systems/{system}/task-sets/{set}", "address", session=True, feature="task_runs", since="1.3"),
    _c("C40", "POST", "/systems/{system}/task-runs", "address", session=True, feature="task_runs", since="1.3"),
    _c("C40", "GET", "/systems/{system}/task-sets/{set}/runs", "address", lists=True, session=True, feature="task_runs", since="1.3"),
    _c("C40", "GET", "/systems/{system}/task-runs/{run}", "address", session=True, feature="task_runs", since="1.3"),
    _c("C40", "DELETE", "/systems/{system}/task-runs/{run}", "address", session=True, feature="task_runs", since="1.3"),
    _c("C40", "GET", "/systems/{system}/task-runs/{run}/beside/{other}", "address", session=True, feature="task_runs", since="1.3"),
    # The published format of a run's summary: read with no token, no session and neither client header, as O46 is.
    _c("C41", "GET", "/task-runs/format", "address", token=False, headers=False, type="text/markdown", since="1.3"),
    _c("C41", "GET", "/task-runs/format.html", "address", token=False, headers=False, type="text/html", since="1.3"),
)

#: C9 has no path of its own; it is in `GET /contract` by its id.
PATHLESS = {"C9": ("reserved", "hosted_compute")}

RUNNER = (
    _c("C21.1", "POST", "/runner/permits", "runner", feature="change_runner"),
    _c("C21.2", "POST", "/runner/leases", "runner", feature="change_runner"),
    _c("C21.3", "POST", "/runner/runs", "runner", feature="change_runner"),
    _c("C21.4", "POST", "/runner/leases/{lease}/end", "runner", feature="change_runner"),
    _c("C21.5", "POST", "/runner/attributions", "runner", feature="change_runner"),
    _c("C21.6", "POST", "/runner/refusals", "runner", feature="change_runner"),
    _c("C21.7", "GET", "/runner/settings", "runner", feature="change_runner"),
)

#: Each runner call's word in the canonical key, and its route's word.
RUNNER_WORDS = {
    "C21.1": ("permit", "permits"),
    "C21.2": ("ceiling", "leases"),
    "C21.3": ("register_run", "runs"),
    "C21.4": ("ended", "end"),
    "C21.5": ("record", "attributions"),
    "C21.6": ("refuse", "refusals"),
}

PRODUCT = (
    _c("C22.1", "GET", "/projects", "product", lists=True, session=True, scope="read"),
    _c("C22.2", "GET", "/projects/{project}", "product", scope="read"),
    _c("C22.3", "POST", "/projects", "product", session=True, scope="write"),
    _c("C22.4", "GET", "/projects/{project}/view", "product", scope="read"),
    _c("C22.5", "GET", "/projects/{project}/triggers", "product", scope="read"),
    _c("C22.6", "PUT", "/projects/{project}/triggers/{trigger}/cap", "product", scope="approve"),
    _c("C22.7", "GET", "/projects/{project}/triggers/change/settings", "product", scope="read"),
    _c("C22.7", "PUT", "/projects/{project}/triggers/change/settings", "product", scope="approve"),
    _c("C22.8", "GET", "/projects/{project}/clones", "product", scope="read"),
    _c("C22.8", "POST", "/projects/{project}/clones", "product", scope="write"),
    _c("C22.9", "PUT", "/projects/{project}/schedule", "product", scope="approve"),
    _c("C22.10", "POST", "/projects/{project}/triggers/cron/run", "product", scope="plan"),
    _c("C22.11", "GET", "/projects/{project}/alerts", "product", scope="read"),
    _c("C22.12", "PUT", "/projects/{project}/alerts", "product", scope="write"),
    _c("C22.13", "DELETE", "/projects/{project}/alerts", "product", scope="write"),
    _c("C22.14", "POST", "/projects/{project}/alerts/test", "product", scope="write"),
    _c("C22.15", "POST", "/projects/{project}/ci-runs", "product", scope="write"),
    _c("C22.16", "GET", "/projects/{project}/audits/{trigger}", "product", lists=True, scope="read"),
    _c("C22.17", "GET", "/projects/{project}/reports/{report}", "product", scope="read"),
    _c("C22.18", "GET", "/projects/{project}/reports/{report}/memo", "product", type="text/html", scope="read"),
    _c("C22.18", "GET", "/projects/{project}/reports/{report}/memo.pdf", "product", type="application/pdf", scope="read"),
    _c("C22.19", "GET", "/projects/{project}/ci-comment/{report}", "product", type="text/markdown", scope="read"),
    _c("C22.20", "GET", "/cap", "product", scope="read"),
    _c("C22.21", "PUT", "/cap", "product", scope="approve"),
    _c("C22.22", "GET", "/prices", "product", scope="read"),
    _c("C22.23", "POST", "/prices", "product", scope="write"),
    _c("C22.24", "GET", "/ledger", "product", scope="read"),
    _c("C22.25", "GET", "/spending-slot", "product", scope="read"),
    _c("C22.26", "POST", "/spending-slot/release", "product", scope="approve"),
    _c("C22.27", "GET", "/projects/{project}/onboarding", "product", scope="read"),
    _c("C22.28", "GET", "/projects/{project}/proposals", "product", scope="read"),
    _c("C22.29", "GET", "/projects/{project}/next", "product", scope="read"),
    _c("C22.30", "GET", "/projects/{project}/declared-names", "product", scope="read"),
    # C22.31 is O20 with `kind: "onboard"`, then O24: no path of its own.
    _c("C22.32", "POST", "/projects/{project}/onboarding/confirm", "product", scope="write"),
    _c("C22.33", "POST", "/projects/{project}/env", "product", scope="write"),
    _c("C22.34", "GET", "/workspace", "product", scope="read"),
    _c("C22.35", "GET", "/stamp", "product", scope="read"),
    _c("C22.36", "GET", "/data-boundary", "product", scope="read"),
    # C22.37 is O46 and C22.38 is O45, at the same paths.
    _c("C22.39", "POST", "/auth/session", "product", token=False),
    _c("C22.40", "GET", "/comparisons/{comparison}/page", "product", scope="read"),
    _c("C22.41", "POST", "/comparisons/page/stop", "product", scope="read"),
)

#: C22 ids with no path of their own, or the same path as an open call.
PRODUCT_ALSO = {"C22.31": "O20", "C22.37": "O46", "C22.38": "O45"}

ALL: tuple[Call, ...] = OPEN + NEW_OPEN + CLOUD + SIGN_IN + WEB_APP + RUNNER + PRODUCT

#: Every call id contract 1.3 names: O1 to O67, C1 to C20 and C24 to C41, C21.1 to C21.7, C22.1 to C22.41.
IDS: tuple[str, ...] = tuple(
    [f"O{n}" for n in range(1, 68)] + [f"C{n}" for n in range(1, 21)] + [f"C{n}" for n in range(24, 42)]
    + [f"C21.{n}" for n in range(1, 8)] + [f"C22.{n}" for n in range(1, 42)]
)
#: The ids 1.2 adds.
IDS_1_2: tuple[str, ...] = tuple(f"O{n}" for n in range(47, 68)) + ("C24",)
#: The ids 1.3 adds.
IDS_1_3: tuple[str, ...] = tuple(f"C{n}" for n in range(25, 42))

LIVE = tuple(c for c in CLOUD if c.state == "live")          # C7, C11, C13, C14, C15, C16 GET, C18
RESERVED = tuple(c for c in CLOUD if c.state == "reserved")  # ten other ids, C16 POST, C20 POST; and C24
#: The calls a client makes at a cloud address and never at home (contract 1.3): C1, C2, C20's `GET` and
#: `PUT`, C22.1, C22.3 and C25 to C41. The local server answers each 404 `not_in_this_version`.
AT_A_CLOUD_ADDRESS = tuple(c for c in CLOUD + SIGN_IN + WEB_APP if c.state == "address") \
    + tuple(c for c in PRODUCT if c.id in ("C22.1", "C22.3"))
#: Of those, the session-only calls FT124 makes with a token, each to be refused. C28 and C30 to C37 are a
#: session's too, as each one's `session` says, and are not among them.
SESSION_ONLY = tuple(c for c in AT_A_CLOUD_ADDRESS if c.id in ("C20", "C22.1", "C22.3", "C38", "C39", "C40"))
LISTS = tuple(c for c in ALL if c.lists)

#: The feature words of the cloud calls and the change runner.
#: `consent` and `task_runs` are not among them: a backend lists the one where it serves C20 and the other
#: where it serves C39 and C40 (1.3), and the local server lists neither.
FEATURES = sorted(({c.feature for c in CLOUD + RUNNER if c.feature} | {"hosted_compute"}) - {"consent"})

#: The open calls refused to the `mcp` client before the body is read. 1.1's, which OT21 and
#: OT22 hold, and the four 1.2 adds, which OT115 holds.
MCP_REFUSED_1_1 = ("O12", "O14", "O15", "O17", "O24", "O28", "O42", "O45")
MCP_REFUSED_1_2 = ("O54", "O55", "O64", "O65")
MCP_REFUSED = MCP_REFUSED_1_1 + MCP_REFUSED_1_2


def by_id(id: str) -> tuple[Call, ...]:
    return tuple(c for c in ALL if c.id == id)


def one(id: str, method: str | None = None) -> Call:
    found = [c for c in ALL if c.id == id and (method is None or c.method == method)]
    assert found, f"no call {id} {method or ''}"
    return found[0]
