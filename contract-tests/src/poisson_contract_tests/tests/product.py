"""One good request of every C22 call a backend serves, for the group O tests that the contract says
every C22 call also passes: OT4, OT6, OT7, OT9, OT12, OT14 and, for its lists, OT15 to OT18.

A group O test reads `GET /contract` and adds to what it holds every C22 call that document says
is served. On the local server none is, and the test holds what it held before. Nothing here is
a skip: a call not served is not a call of that backend yet.

The request bodies are the ones the group F tests send (`test_group_f_product`), so every name
the contract leaves unsaid is still one constant, in one place (GAPS.md, B15 to B20).
"""

from __future__ import annotations

from typing import Any

from .. import calls
from ..fixture import Fixture, utc
from ..wire import Api, Reply, q
from . import at_cloud
from . import test_group_f_product as F

#: C22.16's four audits, by trigger kind.
AUDITS = ("manual", "ci", "cron", "change")


def served(document: dict, prefix: str = "C22.") -> set[str]:
    """The ids `GET /contract` says are served here, of those starting with `prefix`."""
    return {c["id"] for c in document.get("calls", []) if c.get("served") is True and str(c.get("id", "")).startswith(prefix)}


def lists(fx: Fixture, document: dict) -> dict[str, str]:
    """Every served C22 list call's path: C22.1, which a session alone asks for (`at_cloud.signed_in`), and
    C22.16 once for each audit."""
    have, out = served(document), {}
    if "C22.1" in have:
        out["C22.1"] = "/projects"
    if "C22.16" in have:
        out.update({f"C22.16 {kind}": f"{F.P(fx)}/audits/{kind}" for kind in AUDITS})
    return out


class Asked:
    """One request of a C22 call: enough to send it, and to send it again with a field no version knows."""

    def __init__(self, call: calls.Call, path: str, body: Any = None, who: Api | None = None, **kw: Any):
        self.call, self.path, self.body, self.who, self.kw = call, path, body, who, kw

    def send(self, api: Api, surprise: bool = False) -> Reply:
        api = self.who or api                       # C22.1 and C22.3 are a signed-in admin's (1.3)
        kw, body = dict(self.kw), self.body
        if self.call.method == "GET" or self.call.method == "DELETE":
            if surprise:
                kw["query"] = {**kw.get("query", {}), "surprise": "1"}
            return api.call(self.call.method, self.path, **kw)
        body = dict(body or {})
        if surprise:
            body["surprise"] = 1
        return api.call(self.call.method, self.path, json_body=body, **kw)


#: The calls with a path of their own that `requests` leaves to their own tests.
LEFT_OUT = ("C22.26", "C22.32")


def requests(api: Api, fx: Fixture, backend: Any, document: dict, report: str | None = None) -> list[Asked]:
    """One good request of every served C22 call with a path of its own, in an order that works.
    `report` names a comparison whose report, memo and comment are asked for; by default the
    fixture's `worse` comparison. Two are left to their own tests, where what they need is made:
    C22.26 (a release needs a held lease, FT64) and C22.32 (the confirm step writes the repo, FT67)."""
    have, p = served(document), F.P(fx)
    report = q(report or fx.comparison("worse")["name"])
    out: list[Asked] = []
    admin = at_cloud.signed_in(api, backend) if have & {"C22.1", "C22.3"} else None

    def add(id: str, method: str, path: str, body: Any = None, ends: str | None = None, **kw: Any) -> None:
        if id in have:
            out.append(Asked(next(c for c in calls.PRODUCT if c.id == id and c.method == method
                                  and (ends is None or c.path.endswith(ends))), path, body, **kw))

    add("C22.1", "GET", "/projects", who=admin)
    add("C22.2", "GET", p)
    if admin is not None:
        add("C22.3", "POST", "/projects", {"name": at_cloud.OTHER_SYSTEM, "system": at_cloud.OTHER_SYSTEM, "by": admin.member}, who=admin)
    add("C22.4", "GET", f"{p}/view")
    add("C22.5", "GET", f"{p}/triggers")
    add("C22.6", "PUT", f"{p}/triggers/cron/cap", {"usd": "5.00", "by": F.BY})
    add("C22.7", "GET", F.settings_path(fx))
    add("C22.7", "PUT", F.settings_path(fx), {"pairs": 3, "by": F.BY})
    add("C22.8", "GET", f"{p}/clones")
    add("C22.8", "POST", f"{p}/clones", {F.CLONE["id"]: "clone-sweep", F.CLONE["repo"]: "cs-agents", F.CLONE["oldest"]: utc(fx.now)})
    add("C22.9", "PUT", f"{p}/schedule", {"enabled": False, "cron": F.CRON, "label": "nightly", "by": F.BY})
    add("C22.10", "POST", f"{p}/triggers/cron/run", {"at": utc(fx.now)})
    add("C22.11", "GET", f"{p}/alerts")
    add("C22.12", "PUT", f"{p}/alerts", {**F.ALERTS_BODY, "url_env": fx.environ_names["alerts"], "on_triggers": ["ci"], "by": F.BY})
    add("C22.14", "POST", f"{p}/alerts/test")
    add("C22.13", "DELETE", f"{p}/alerts")
    add("C22.15", "POST", f"{p}/ci-runs", F.ci_bundle(fx, "model_swap"), client="action")
    for kind in AUDITS:
        add("C22.16", "GET", f"{p}/audits/{kind}")
    add("C22.17", "GET", f"{p}/reports/{report}")
    add("C22.18", "GET", f"{p}/reports/{report}/memo", ends="/memo")
    add("C22.18", "GET", f"{p}/reports/{report}/memo.pdf", ends="/memo.pdf")
    add("C22.19", "GET", f"{p}/ci-comment/{report}")
    add("C22.20", "GET", "/cap")
    add("C22.21", "PUT", "/cap", {"usd": str(fx.cap("tenant")), "by": F.BY})
    add("C22.22", "GET", "/prices")
    add("C22.23", "POST", "/prices", {"row": {F.PRICE_ROW["name"]: "made-up-sweep-model", F.PRICE_ROW["provider"]: "made-up",
                                              F.PRICE_ROW["input"]: "1.25", F.PRICE_ROW["output"]: "5.00"}})
    add("C22.24", "GET", "/ledger")
    add("C22.25", "GET", "/spending-slot")
    add("C22.27", "GET", f"{p}/onboarding")
    add("C22.28", "GET", f"{p}/proposals")
    add("C22.29", "GET", f"{p}/next")
    add("C22.30", "GET", f"{p}/declared-names")
    add("C22.33", "POST", f"{p}/env", {"deps": []})
    add("C22.34", "GET", "/workspace")
    add("C22.35", "GET", "/stamp")
    add("C22.36", "GET", "/data-boundary")
    add("C22.39", "POST", "/auth/session", {"token": backend.token}, token=None, client="dashboard")
    add("C22.40", "GET", f"/comparisons/{report}/page")
    add("C22.41", "POST", "/comparisons/page/stop")
    return out


def sweep(api: Api, fx: Fixture, backend: Any, document: dict) -> list[tuple[calls.Call, Reply]]:
    """Send one good request of every served C22 call and give what each answered. Empty on a
    backend that serves none."""
    return [(asked.call, asked.send(api)) for asked in requests(api, fx, backend, document)]


def project_state(api: Api, fx: Fixture, backend: Any, document: dict) -> list[Any]:
    """What a refused request must leave as it was: the projects, the caps, the prices, the clones,
    the settings, each where it is served."""
    have, p, out = served(document), F.P(fx), []
    for id, path in (("C22.1", "/projects"), ("C22.5", f"{p}/triggers"), ("C22.20", "/cap"), ("C22.22", "/prices"),
                     ("C22.8", f"{p}/clones"), ("C22.7", F.settings_path(fx)), ("C22.11", f"{p}/alerts")):
        if id in have:
            reply = (at_cloud.signed_in(api, backend) if id == "C22.1" else api).get(path)
            out.append((path, reply.status, reply.json if reply.is_json else reply.raw))
    return out
