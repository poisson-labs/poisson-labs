"""Group F: Local Product's own surface, C22 (contract 1.1 final and 1.2). FT47 to FT75, FT94, FT95, FT97 to FT100."""

from __future__ import annotations

import json
import re
import time
import urllib.parse
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any, Callable

import pytest

from ..fixture import Fixture, parse_utc, same_money, utc
from ..loader import need
from ..plugin import TEST_INSTALL
from ..wire import ID, JOB_STATUSES, MONEY, PROJECT_NAME, RECORD_KEYS, UTC, Api, Reply, documents, holds, money_fields, q, send, strings, walk
from . import result_files
from .support import Run, change_set, fixture_files, ident, names, names_field, outside_tools, plan, run_to_end, start

BY = "Sam Tester"
KINDS = ("manual", "ci", "cron", "change")

# GAPS.md, B17: C22.3's `repo`, `deps` and `build` values are not typed; the tests send a folder,
# an empty list and false.
NEW_PROJECT = {"name": "cs-returns", "type": "agent", "deps": [], "build": False}
# GAPS.md, B18: C22.12's body is `{…, by}`; the tests send the fields C22.11 answers, with `kind` for the destination's kind.
# The reports' base is on a host that is not the destination's, so nothing but the destination puts its host in an answer (FT54).
ALERTS_BODY = {"kind": "webhook", "report_base_url": "http://reports.example.invalid/reports"}
# C22.15's bundle, `poisson.api.ci_run/1` (contract 1.2; it replaces 1.1's reading, GAPS.md, B15):
# the trigger block with its `pr`, the lab's `poisson.result_file/1` as it is, and the optional
# cost. The result file is a zip, carried as its bytes in base64 text (GAPS.md, D27).
CI_RUN = {"trigger": "trigger", "result_file": "result_file"}
# The contract's one `pr` shape: `number`, `branch`, `commit`, `base_branch`, `base_commit`, `title`, `url`, `merge_base`.
PR = result_files.pr(7)
# GAPS.md, B19: the keys of C22.23's `row` ("name, provider, input and output per million tokens as money strings").
PRICE_ROW = {"name": "name", "provider": "provider", "input": "input_usd", "output": "output_usd"}
# GAPS.md, B20: C22.8's POST body, and how the backend learns the clone's oldest log entry; the
# tests send it as `log_oldest_at`.
CLONE = {"id": "id", "repo": "repo", "watch_from": "watch_from", "oldest": "log_oldest_at"}
# GAPS.md, B16: a schedule's cron expression dialect; five fields, daily at 03:00 UTC.
CRON = "0 3 * * *"
# The result record's field names, as the published format must name them (FT71 reads the
# previews' own keys as well).
RESULT_FIELDS = ["schema", "id", "kind", "name", "install", "created_at", "tool_names", "versions", "system", "job",
                 "runs", "started_by", "manifest", "tally", "capture", "rows", "row", "config_hash", "config",
                 "replicate_index", "seed", "outcome", "horizon", "tools_called", "span_kinds", "rule", "error_type",
                 "cost_usd", "calls", "tokens", "condition", "failure", "selection", "where", "comparison", "arm",
                 "arm_detail", "prove", "verdict", "sentence", "not_read", "stopped", "trace_compare", "setup",
                 "receipt", "consent"]

TEN = {"q": "0.05", "power": "0.8", "accepted_change": "0.1", "arm_ceiling_usd": "2.50",
       "price_per_episode_usd": "0.04", "pairs": 3, "quiet_s": 600, "longest_wait_s": 3600, "interim": False,
       "lease_hours": 6}
TWELVE = {"environment": "production", "enabled": True, "kinds": ["code", "config"], "config_nodes": ["orders-api"],
          "approximate_within_s": 120, "min_runs": 5, "scenarios": ["refund-simple"],
          "events": [{"name": "wrong_refund", "kind": "failure"}], "poll_every_s": 60, "poll_timeout_s": 20,
          "source_wait_s": 300}

#: The key by which a system names the project it belongs to (O6, since 1.1 final): `{id, name}` of a
#: project C22.1 lists, on O6 and O7.
SYSTEM_PROJECT = "project"
# GAPS.md, B32: the words of "the cap command" a `no_trigger_cap` refusal carries in `next`;
# held only to name a cap, as GAPS.md, B21.
CAP_COMMAND_WORD = "cap"
#: Names C22.3 refuses, each outside `^[a-z0-9]+(-[a-z0-9]+)*$` in the one way FT100's sentence names, and
#: last a name as a person types it: capitals and a space (the contract: "a typed name is never sent").
NOT_SLUGS = {"a capital": "cs-Returns", "a space": "cs returns", "a leading dash": "-cs-returns",
             "a trailing dash": "cs-returns-", "two dashes together": "cs--returns", "an underscore": "cs_returns",
             "a typed name": "CS Returns"}

#: C22.7's six durations, in whole seconds.
DURATIONS = ("quiet_s", "longest_wait_s", "approximate_within_s", "poll_every_s", "poll_timeout_s", "source_wait_s")
#: C22.7's three fields of plain decimal text.
DECIMALS = ("q", "power", "accepted_change")
#: Text that is not plain decimal text: a sign, an exponent, two points, a comma, a word (the contract:
#: "digits with at most one point, no sign, no exponent"); and since 1.2 no digit before the point or
#: after it.
NOT_DECIMAL = ("-0.05", "+0.05", "5e-2", "0.0.5", "0,05", "five", ".5", "5.")
#: The smallest of everything the contract bounds, and plain decimal text: C22.7 takes each of these.
SMALLEST = {"quiet_s": 1, "longest_wait_s": 1, "approximate_within_s": 1, "poll_every_s": 1, "poll_timeout_s": 1,
            "source_wait_s": 1, "pairs": 1, "min_runs": 0, "lease_hours": 1,
            "events": [{"name": "wrong_refund", "kind": "failure"}, {"name": "refund_issued", "kind": "success"}],
            "q": "0.05", "power": "1", "accepted_change": "0.1"}


def refused_settings(quiet_s: int, longest_wait_s: int) -> list[tuple[dict, str]]:
    """Every `PUT` of C22.7 that the orchestrator's `Settings` would refuse (the contract: "A `PUT` refuses what
    the runner could not use"), one bad value at a time, each with the field its refusal names: the reason is
    `invalid_<that field>`. `quiet_s` and `longest_wait_s` are what the settings hold when these are sent: a
    `PUT` is judged on the settings as it would leave them, so one field alone is judged against the other as
    it stands, and a wait shorter than the quiet period names `longest_wait_s` whichever of the two was sent."""
    cases: list[tuple[dict, str]] = []
    for field in DURATIONS:
        cases += [({field: 0}, field), ({field: -1}, field), ({field: 1.5}, field)]
    cases += [({"longest_wait_s": quiet_s - 1}, "longest_wait_s"),               # `quiet_s` set in an earlier `PUT`
              ({"quiet_s": 900, "longest_wait_s": 899}, "longest_wait_s"),       # and in the same one
              ({"quiet_s": longest_wait_s + 1}, "longest_wait_s")]               # and `quiet_s` alone, moved past the wait
    cases += [({"pairs": 0}, "pairs"), ({"pairs": -1}, "pairs"), ({"min_runs": -1}, "min_runs")]
    cases += [({"lease_hours": 0}, "lease_hours"), ({"lease_hours": -1}, "lease_hours")]
    cases += [({"events": [{"name": "wrong_refund", "kind": "warning"}]}, "events"),
              ({"events": [{"name": "wrong_refund", "kind": "failure"}, {"name": "slow_answer", "kind": "latency"}]}, "events"),
              ({"events": [{"name": "wrong_refund"}]}, "events")]                        # an event with no `kind` (since 1.2)
    for field in DECIMALS:
        cases += [({field: text}, field) for text in NOT_DECIMAL]
    return cases


def systems_name_their_projects(api: Api) -> None:
    """Every system `GET /systems` lists names the project it belongs to in `project`: `{id, name}` of a
    project C22.1 lists, whose id (`prj_…`) is never the system's (`sys_…`). O7 answers the same `project`.
    Contract 1.2 states the rest (which was GAPS.md, C66): each project has one system and the
    two share the slug, so a system's `project.name` is the system's own `name`, and the two lists hold the same names."""
    projects, systems = api.items("/projects"), api.items("/systems")
    assert projects, "C22.1 lists no project"
    assert systems, "`GET /systems` lists no system"
    by_id = {p["id"]: p for p in projects}
    assert len(by_id) == len(projects), "two projects share an id"
    for p in projects:
        assert ID.match(p["id"]) and p["id"].startswith("prj_"), f"project {p['name']}'s id is {p['id']!r}, not a `prj_` id"
    for s in systems:
        assert ID.match(s["id"]) and s["id"].startswith("sys_"), f"system {s['name']}'s id is {s['id']!r}, not a `sys_` id"
        assert SYSTEM_PROJECT in s, f"system {s['name']} has no `{SYSTEM_PROJECT}`"
        named = s[SYSTEM_PROJECT]
        assert isinstance(named, dict) and set(named) == {"id", "name"}, \
            f"system {s['name']}'s `{SYSTEM_PROJECT}` is {named!r}, not `{{id, name}}`"
        assert named["id"] != s["id"], f"system {s['name']} and its project share the id {s['id']}"
        listed = by_id.get(named["id"])
        assert listed is not None, f"system {s['name']} names the project {named['id']}, which C22.1 does not list"
        assert listed["name"] == named["name"], \
            f"system {s['name']} names {named['id']} as {named['name']!r}; C22.1 lists it as {listed['name']!r}"
        assert named["name"] == s["name"], f"system {s['name']} names the project {named['name']}, not its own"
        one = api.get(f"/systems/{q(s['name'])}").must_be(200).json
        assert SYSTEM_PROJECT in one and one[SYSTEM_PROJECT] == named, \
            f"O7 answers system {s['name']}'s `{SYSTEM_PROJECT}` as {one.get(SYSTEM_PROJECT)!r}; O6 lists {named!r}"
    assert sorted(p["name"] for p in projects) == sorted(s["name"] for s in systems), "C22.1 and `GET /systems` list other names"


def project_names_are_one_slug(api: Api) -> list[str]:
    """Every project's `name` in C22.1 and C22.2, C22.7's `project` and C21.7's `project.name` matches the
    pattern and is the same text for one project, whichever form (name or id) asked for it."""
    projects = api.items("/projects")
    assert projects, "C22.1 lists no project"
    for p in projects:
        name = p["name"]
        assert isinstance(name, str) and PROJECT_NAME.match(name), f"C22.1's project name {name!r} is not a slug ({PROJECT_NAME.pattern})"
        for ref in (name, p["id"]):
            one = api.get(f"/projects/{q(ref)}").must_be(200).json
            assert one["name"] == name, f"C22.2 by {ref!r} answers the name {one['name']!r}; C22.1 lists {name!r}"
            settings = settings_of(api.get(f"/projects/{q(ref)}/triggers/change/settings").must_be(200).json)
            assert settings["project"] == name, f"C22.7 by {ref!r} answers `project` {settings['project']!r}, not {name!r}"
            read = api.get("/runner/settings", query={"project": ref}, client="runner").must_be(200).json
            assert read["project"]["name"] == name, f"C21.7 by {ref!r} answers `project.name` {read['project']['name']!r}, not {name!r}"
    return [p["name"] for p in projects]


def P(fx: Fixture) -> str:
    return f"/projects/{q(fx.project)}"


def until(check: Callable[[], bool], seconds: float = 5.0) -> bool:
    deadline = time.monotonic() + seconds
    while not check():
        if time.monotonic() > deadline:
            return False
        time.sleep(0.05)
    return True


def trigger_entry(body: Any, kind: str) -> dict:
    """The entry of one trigger kind in C22.5's answer, found by where it is held or what it holds."""
    for path, v in walk(body):
        if isinstance(v, dict) and "spent_usd" in v and (path and path[-1] == kind or kind in [x for x in v.values() if isinstance(x, str)]):
            return v
    raise AssertionError(f"C22.5 holds no entry for the `{kind}` trigger: {body}")


def settings_of(body: dict) -> dict:
    inner = body.get("settings")
    return inner if isinstance(inner, dict) else body


def settings_path(fx: Fixture) -> str:
    return f"{P(fx)}/triggers/change/settings"


def get_settings(api: Api, fx: Fixture) -> dict:
    return settings_of(api.get(settings_path(fx)).must_be(200).json)


def alerts_on(api: Api, fx: Fixture, triggers: list[str]) -> Reply:
    body = {**ALERTS_BODY, "url_env": fx.environ_names["alerts"], "on_triggers": triggers, "by": BY}
    return api.put(f"{P(fx)}/alerts", body)


def ci_bundle(fx: Fixture, role: str = "worse", kind: str = "ci") -> dict:
    """C22.15's bundle for a check of the fixture's comparison of this role: the trigger block with `PR`,
    and a result file holding that comparison and Prove's `diff/1` for it."""
    block = {"kind": kind, "by": "action", "started_at": utc(fx.now), "schedule": None, "pr": PR, "change_set": None}
    if kind == "change":
        block.update(by="orchestrator", pr=None, change_set=change_set("reported"))
    bundle = result_files.bundle(fx, role, PR["number"], block=block)
    return {"schema": "poisson.api.ci_run/1", CI_RUN["trigger"]: bundle["trigger"], CI_RUN["result_file"]: bundle["result_file"],
            "cost_usd": "0.10"}


def report_check(api: Api, fx: Fixture, role: str = "worse", **kw: Any) -> Reply:
    return api.post(f"{P(fx)}/ci-runs", ci_bundle(fx, role), client="action", **kw)


def page_walk(api: Api, path: str, limit: int) -> list[dict]:
    return [item for page in api.pages(path, limit=limit) for item in page["items"]]


def passes_ot15_ot16(api: Api, path: str) -> None:
    """OT15 and OT16 for one list: the limit is honoured, every record is reached once, the last
    cursor is null, and the order is newest first and the same on every walk."""
    whole = api.items(path)
    assert len(whole) >= 2, f"{path} holds {len(whole)} rows: too few to hold its paging and its order to anything"
    pages = api.pages(path, limit=1)
    for page in pages:
        assert len(page["items"]) <= 1 and page["limit"] == 1, page
    assert pages[-1]["next_cursor"] is None
    one = [ident(i) for i in page_walk(api, path, 1)]
    assert len(set(one)) == len(one), f"{path}: a record is shown twice"
    assert one == [ident(i) for i in whole], f"{path}: paging by 1 and by 50 differ"
    assert one == [ident(i) for i in page_walk(api, path, 1)], f"{path}: the order changed between walks"
    times = [i["created_at"] for i in whole]
    assert times == sorted(times, reverse=True), f"{path}: not newest first"


def foreign_references(api: Api, page: Reply) -> list[str]:
    """Every reference the page, or anything it loads from its own origin, makes to another origin."""
    own = urllib.parse.urlsplit(api.address)[:2]
    seen, queue, bad = {page.url}, [(page.url, page.text, True)], []
    while queue:
        base, text, is_page = queue.pop()
        refs = re.findall(r"""url\(\s*["']?([^"')\s]+)""", text) + re.findall(r"""@import\s+["']([^"']+)""", text)
        for tag in re.finditer(r"<([a-zA-Z0-9]+)\b([^>]*)>", text):
            if tag.group(1).lower() != "a":
                refs += re.findall(r"""\b(?:src|href|poster|data|action)\s*=\s*["']?([^"'\s>]+)""", tag.group(2))
        bare = re.sub(r"""<a\b[^>]*>|\bxmlns(?::\w+)?\s*=\s*["'][^"']*["']|<!DOCTYPE[^>]*>""", "", text) if is_page else text
        refs += re.findall(r"""https?://[^\s"'<>)]+""", bare)
        for ref in refs:
            if ref.startswith(("data:", "#", "about:", "mailto:", "javascript:")):
                continue
            url = urllib.parse.urljoin(base, ref)
            parts = urllib.parse.urlsplit(url)
            if parts.scheme not in ("http", "https"):
                continue
            if parts[:2] != own:
                bad.append(url)
            elif url not in seen:
                seen.add(url)
                got = send("GET", url, {"Authorization": f"Bearer {api.token}", "X-Poisson-Client": "dashboard"}, None)
                if got.status == 200 and got.content_type in ("text/css", "text/html", "text/javascript", "application/javascript"):
                    queue.append((url, got.text, got.content_type == "text/html"))
    return bad


def session_link(reply: Reply) -> str:
    # GAPS.md, B9: which field of C22.38's answer holds the dashboard's link; it is found as the
    # one http address in it.
    links = [s for s in strings(reply.json) if s.startswith(("http://", "https://"))]
    assert links, f"C22.38's answer holds no link that carries the code: {reply.raw[:300]!r}"
    return links[0]


def opens_session(link: str) -> Reply:
    return send("GET", link, {"X-Poisson-Client": "dashboard"}, None)


# ---- projects ------------------------------------------------------------------------

@pytest.mark.needs("C22.1")
def test_FT47_projects_listed_with_their_type(api, fx):
    """C22.1 lists projects, each with the record keys, `type` (one of the three), `onboarding_flow`, `result_kinds`, `schedule`, `triggers` and `hud`, the fixture's project among them; every system `GET /systems` lists carries `project`, exactly `{id, name}` of a project C22.1 lists, a `prj_` id that is not the system's `sys_` id, and O7 answers the same `project`; and (amended at 1.2) a system's `project.name` is the system's own `name`, and O6 and C22.1 list the same names."""
    projects = api.items("/projects")
    assert projects, "C22.1 lists no project"
    for p in projects:
        for key in RECORD_KEYS + ["type", "onboarding_flow", "result_kinds", "schedule", "triggers", "hud"]:
            assert key in p, f"project {p.get('name')} lacks `{key}`"
        assert p["type"] in ("agent", "robotics", "rl")
    assert fx.project in [p["name"] for p in projects]
    systems_name_their_projects(api)


@pytest.mark.needs("C22.1", "C22.3")
def test_FT48_project_type_checked(api, fx, backend):
    """C22.3 with a `type` outside `agent`, `robotics`, `rl` answers 400 `bad_request`, `invalid_type`, and the projects list is unchanged."""
    before = api.items("/projects")
    body = {**NEW_PROJECT, "repo": str(Path(need(backend, "root")) / "second"), "type": "chatbot"}
    api.post("/projects", body).must_be_error(400, "bad_request", "invalid_type")
    assert api.items("/projects") == before


# ---- triggers, settings, schedule ----------------------------------------------------

@pytest.mark.needs("C22.5", "C22.6")
def test_FT49_trigger_spend_follows_the_ledger(api, fx):
    """C22.5's `spent_usd` for `ci` and `cron` equals the sum of the planted ledger's lines for that trigger's runs in the month, as a money string, and `remaining_usd` equals cap less spent less reported, floored at zero; C22.6 for `manual` answers 409 `refused`, `no_cap_on_manual`, and sets no cap."""
    body = api.get(f"{P(fx)}/triggers").must_be(200).json
    for kind in ("ci", "cron"):
        entry = trigger_entry(body, kind)
        for key in ("cap_usd", "since", "spent_usd", "reported_usd", "remaining_usd", "runs_counted", "refused"):
            assert key in entry, f"`{kind}` lacks `{key}`"
        assert isinstance(entry["spent_usd"], str) and MONEY.match(entry["spent_usd"]), entry["spent_usd"]
        spent = fx.spent(fx.trigger_runs(kind))
        assert same_money(entry["spent_usd"], spent), f"{kind}: spent {entry['spent_usd']}, the ledger says {spent}"
        assert same_money(entry["cap_usd"], fx.cap(kind))
        reported = Decimal(entry["reported_usd"]) if entry["reported_usd"] is not None else Decimal(0)
        assert MONEY.match(entry["remaining_usd"])
        assert Decimal(entry["remaining_usd"]) == max(fx.cap(kind) - spent - reported, Decimal(0))
    change = trigger_entry(body, "change")
    assert same_money(change["spent_usd"], Decimal(0)), "a gateway run not registered by C21.3 was counted for `change`"
    low = api.put(f"{P(fx)}/triggers/cron/cap", {"usd": "0.01", "by": BY}).must_be(200)
    cron = trigger_entry(api.get(f"{P(fx)}/triggers").must_be(200).json, "cron")
    assert same_money(cron["remaining_usd"], Decimal(0)), f"remaining went below zero or did not floor: {cron}, {low.status}"
    manual = trigger_entry(api.get(f"{P(fx)}/triggers").must_be(200).json, "manual")
    api.put(f"{P(fx)}/triggers/manual/cap", {"usd": "5.00", "by": BY}).must_be_error(409, "refused", "no_cap_on_manual")
    assert trigger_entry(api.get(f"{P(fx)}/triggers").must_be(200).json, "manual") == manual


@pytest.mark.needs("C22.2", "C22.5", "C22.6", "C22.9", "C22.20", "C22.21", "C22.25", "C22.26")
def test_FT50_spending_settings_need_approve(api, fx):
    """C22.6, C22.9 with `enabled: true`, C22.21 and C22.26 each answer 403 `not_allowed` for the `mcp` and the `runner` client, and the caps, the schedule and the slot are unchanged."""
    def state():
        return [api.get(p).must_be(200).json for p in (f"{P(fx)}/triggers", P(fx), "/cap", "/spending-slot")]

    before = state()
    for client in ("mcp", "runner"):
        api.put(f"{P(fx)}/triggers/cron/cap", {"usd": "50.00", "by": BY}, client=client).must_be_error(403, "not_allowed")
        api.put(f"{P(fx)}/schedule", {"enabled": True, "cron": CRON, "label": "nightly", "by": BY}, client=client).must_be_error(403, "not_allowed")
        api.put("/cap", {"usd": "500.00", "by": BY}, client=client).must_be_error(403, "not_allowed")
        api.post("/spending-slot/release", {"lease": "lse_00000000000000000000000000", "by": BY}, client=client).must_be_error(403, "not_allowed")
    assert state() == before


@pytest.mark.scene("no_cron_cap")
@pytest.mark.needs("C22.2", "C22.6", "C22.9")
def test_FT51_schedule_needs_a_cap_and_a_good_expression(api, fx):
    """With no cron cap, C22.9 with `enabled: true` answers 409 `refused`, `no_trigger_cap`, and the project's `schedule` is unchanged; with a cap set, a bad expression answers 400 `bad_request`, `invalid_cron_expression`."""
    before = api.get(P(fx)).must_be(200).json["schedule"]
    on = {"enabled": True, "cron": CRON, "label": "nightly", "by": BY}
    api.put(f"{P(fx)}/schedule", on).must_be_error(409, "refused", "no_trigger_cap")
    assert api.get(P(fx)).must_be(200).json["schedule"] == before
    api.put(f"{P(fx)}/triggers/cron/cap", {"usd": "5.00", "by": BY}).must_be(200)
    api.put(f"{P(fx)}/schedule", {**on, "cron": "every other tuesday"}).must_be_error(400, "bad_request", "invalid_cron_expression")
    assert api.get(P(fx)).must_be(200).json["schedule"] == before


@pytest.mark.needs("C22.9", "C22.10")
def test_FT52_a_slot_runs_once(api, fx, backend):
    """With a daily schedule on and the clock moved past a slot, C22.10 for that slot answers a plan, and C22.10 for the same slot again answers 409 `refused`, `slot_taken`."""
    api.put(f"{P(fx)}/schedule", {"enabled": True, "cron": CRON, "label": "nightly", "by": BY}).must_be(200)
    backend.advance(24 * 3600)
    slot = utc((fx.now + timedelta(days=1)).replace(hour=3, minute=0, second=0))
    jobs = api.items("/jobs")
    api.post(f"{P(fx)}/triggers/cron/run", {"at": slot}).must_be(201)
    api.post(f"{P(fx)}/triggers/cron/run", {"at": slot}).must_be_error(409, "refused", "slot_taken")
    assert api.items("/jobs") == jobs, "C22.10 answers a plan, never a job"


@pytest.mark.scene("cron_over_cap")
@pytest.mark.needs("C22.9", "C22.10", "C22.16")
def test_FT53_scheduled_plan_over_cap_refused_and_recorded(api, fx, backend):
    """With nothing left of the cron cap, C22.10 answers 409 `refused`, `trigger_cap`, and C22.16's `cron` audit gains one row that holds the word `trigger_cap`."""
    api.put(f"{P(fx)}/schedule", {"enabled": True, "cron": CRON, "label": "nightly", "by": BY}).must_be(200)
    backend.advance(24 * 3600)
    before = api.items(f"{P(fx)}/audits/cron")
    slot = utc((fx.now + timedelta(days=1)).replace(hour=3, minute=0, second=0))
    api.post(f"{P(fx)}/triggers/cron/run", {"at": slot}).must_be_error(409, "refused", "trigger_cap")
    new = [row for row in api.items(f"{P(fx)}/audits/cron") if row not in before]
    assert len(new) == 1 and holds(new[0], "trigger_cap"), new


# ---- alerts --------------------------------------------------------------------------

@pytest.mark.needs("C22.11", "C22.12", "C22.13", "C22.14")
def test_FT54_alerts_never_return_the_address(api, fx, sink):
    """No answer of C22.11, C22.12, C22.13 or C22.14 holds the alert destination's address; C22.11 answers its host and `url_env`, the variable's name."""
    replies = [alerts_on(api, fx, ["ci", "cron"]).must_be(200)]
    got = api.get(f"{P(fx)}/alerts").must_be(200)
    replies.append(got)
    assert got.json["url_env"] == fx.environ_names["alerts"]
    assert "127.0.0.1" not in ALERTS_BODY["report_base_url"]
    assert any("127.0.0.1" in s for s in strings(got.json)), "C22.11 does not answer the destination's host"
    for key in ("on_triggers", "report_base_url"):
        assert key in got.json
    tested = api.post(f"{P(fx)}/alerts/test")
    assert tested.status in (200, 202), tested.status
    replies += [tested, api.delete(f"{P(fx)}/alerts").must_be(200), api.get(f"{P(fx)}/alerts")]
    for r in replies:
        assert sink.url.encode() not in r.raw, f"{r.method} {r.url} answers the address"
        assert not any(sink.url in v for v in r.headers.values())


@pytest.mark.needs("C22.12", "C22.15", "C22.17")
def test_FT55_one_alert_per_comparison(api, fx, backend, sink):
    """A reported check whose `diff/1` verdict is `worse` sends exactly one alert, and none more after the backend restarts and the report is read again."""
    alerts_on(api, fx, ["ci"]).must_be(200)
    made = report_check(api, fx, "worse").must_be(201).json
    assert until(lambda: len(sink.received) >= 1), "a `worse` comparison sent no alert"
    backend.restart()
    api.get(f"{P(fx)}/reports/{q(made['name'])}").must_be(200)
    assert not until(lambda: len(sink.received) > 1, 2.0), f"{len(sink.received)} alerts for one comparison"


# ---- pull-request checks, audits, reports --------------------------------------------

@pytest.mark.needs("C22.15", "C22.16", "C22.17")
def test_FT56_reported_check_stored_and_listed(api, fx):
    """C22.15 answers 201 with the comparison's record keys and the sender's `install`; the check is the first row of C22.16's `ci` audit; C22.17 serves its report."""
    made = report_check(api, fx, "worse").must_be(201).json
    for key in RECORD_KEYS:
        assert key in made
    assert made["install"] == TEST_INSTALL
    first = api.items(f"{P(fx)}/audits/ci")[0]
    assert holds(first, made["name"]) or holds(first, made["id"]), first
    report = api.get(f"{P(fx)}/reports/{q(made['name'])}").must_be(200)
    c = fx.comparison("worse")
    assert c["sentence"] in list(strings(report.json))


@pytest.mark.needs("C22.15", "C22.16")
def test_FT57_reported_change_run_refused(api, fx):
    """C22.15 with a `change` trigger answers 409 `refused`, `no_change_runner`, and the `ci` and `change` audits and the comparisons list are unchanged."""
    def state():
        return [api.items(p) for p in (f"{P(fx)}/audits/ci", f"{P(fx)}/audits/change", f"/systems/{q(fx.system)}/comparisons")]

    before = state()
    api.post(f"{P(fx)}/ci-runs", ci_bundle(fx, "worse", "change"), client="action").must_be_error(409, "refused", "no_change_runner")
    assert state() == before


@pytest.mark.scene("cron_over_cap")
@pytest.mark.needs("C22.9", "C22.10", "C22.15", "C22.16", "C21.5", "C21.6")
def test_FT58_audits_page_newest_first(api, fx, backend):
    """Each of C22.16's four audits (`manual`, `ci`, `cron`, `change`), holding two rows or more (two comparisons run here, two checks reported, two nights the cron cap refused, an attribution and a refusal), honours `limit`, reaches every row once with a null last cursor, and is newest first and the same on every walk."""
    for _ in range(2):
        assert run_to_end(api, fx, "compare")[1]["status"] == "done"
    report_check(api, fx, "worse").must_be(201)
    report_check(api, fx, "model_swap").must_be(201)
    api.put(f"{P(fx)}/schedule", {"enabled": True, "cron": CRON, "label": "nightly", "by": BY}).must_be(200)
    backend.advance(2 * 24 * 3600)
    for days in (1, 2):
        slot = utc((fx.now + timedelta(days=days)).replace(hour=3, minute=0, second=0))
        api.post(f"{P(fx)}/triggers/cron/run", {"at": slot}).must_be_error(409, "refused", "trigger_cap")
    refused, filed = Run(api, fx, "ft58-refused"), Run(api, fx, "ft58-filed")
    refused.refuse("no_scenarios").must_be(201)
    filed.record(filed.outcome()).must_be(201)
    for kind in KINDS:
        passes_ot15_ot16(api, f"{P(fx)}/audits/{kind}")


@pytest.mark.needs("C22.17")
def test_FT59_report_carries_proves_words(api, fx):
    """For every comparison the backend reads, C22.17's report holds, outside any tool's own document it carries, a `verdict` that is the `diff/1` document's verdict word and that document's sentence, character for character, and no other verdict word under `verdict`."""
    for c in fx.read_comparisons:
        body = api.get(f"{P(fx)}/reports/{q(c['name'])}").must_be(200).json
        own = [v for _, v in outside_tools(body)]
        assert c["verdict"] in [v["verdict"] for v in own if isinstance(v, dict) and "verdict" in v], \
            f"{c['name']}: no `verdict` of the report's own is the word `{c['verdict']}`"
        assert c["sentence"] in [v for v in own if isinstance(v, str)], \
            f"{c['name']}: the sentence is not in the report as given, outside the tool's document"
        # Since 1.2.2: outside any tool's own document, as the sentence says. The walk went into
        # Prove's `diff/1`, whose own cells each carry a `verdict` of their own (`unchanged`, `safer`).
        for path, v in outside_tools(body):
            if isinstance(v, dict) and "verdict" in v:
                assert v["verdict"] in (c["verdict"], None), f"{c['name']}: `verdict` is {v['verdict']!r} at {path}"


@pytest.mark.needs("C22.18")
def test_FT60_memo_is_html_and_pdf_from_its_own_origin(api, fx):
    """C22.18 answers `text/html` at `…/memo` and `application/pdf` at `…/memo.pdf`, and the page and everything it loads reference no other origin."""
    name = q(fx.comparison("worse")["name"])
    page = api.get(f"{P(fx)}/reports/{name}/memo").must_be(200)
    assert page.content_type == "text/html", page.content_type
    pdf = api.get(f"{P(fx)}/reports/{name}/memo.pdf").must_be(200)
    assert pdf.content_type == "application/pdf" and pdf.raw.startswith(b"%PDF"), pdf.content_type
    assert foreign_references(api, page) == []
    missing = api.get(f"{P(fx)}/reports/no-such-report/memo")
    missing.must_be_error(404, "not_found")


@pytest.mark.scene("ci_refused")
@pytest.mark.needs("C22.15", "C22.16", "C22.19")
def test_FT61_comment_copies_the_words(api, fx):
    """C22.19 answers Markdown that holds Prove's verdict word and sentence as given for a check that ran, and, for the check the scene plants as refused by the cap, the refusal's sentence and every money figure of its audit row."""
    made = report_check(api, fx, "worse").must_be(201).json
    comment = api.get(f"{P(fx)}/ci-comment/{q(made['name'])}").must_be(200)
    assert comment.content_type == "text/markdown", comment.content_type
    c = fx.comparison("worse")
    assert c["verdict"] in comment.text and c["sentence"] in comment.text
    (planted,) = fx.planted_audit["ci"]
    rows = [row for row in api.items(f"{P(fx)}/audits/ci") if holds(row, planted["sentence"])]
    assert len(rows) == 1, f"the `ci` audit holds {len(rows)} rows for the check the scene plants as refused by the cap (FIXTURE.md, `audits/`)"
    row = rows[0]
    assert holds(row, "trigger_cap"), row
    ref = row.get("name") or row.get("id")
    assert ref, f"the refused check's row has no name and no id to ask its comment by: {sorted(row)}"
    refused = api.get(f"{P(fx)}/ci-comment/{q(ref)}").must_be(200)
    assert refused.content_type == "text/markdown"
    assert planted["sentence"] in refused.text
    figures = [figure for _, figure in money_fields(row) if figure is not None]
    for key in ("estimate_usd", "remaining_usd", "cap_usd"):
        assert any(same_money(f, planted[key]) for f in figures), f"the refused check's row lacks the planted `{key}`"
    for figure in figures:
        assert figure in refused.text, f"the comment lacks the figure {figure}"


# ---- the cap, prices, the ledger, the slot -------------------------------------------

@pytest.mark.needs("C22.20", "C22.21", "C22.22", "C22.23")
def test_FT62_prices_and_cap_are_strings(api, fx):
    """C22.20 and C22.22 answer every amount as a money string; C22.21 and C22.23 take money strings, and a JSON number in either, or a cap of zero, answers 400 `bad_request` and changes nothing."""
    cap = api.get("/cap").must_be(200).json
    assert isinstance(cap["usd"], str) and MONEY.match(cap["usd"]) and same_money(cap["usd"], fx.cap("tenant"))
    api.put("/cap", {"usd": 150.5, "by": BY}).must_be_error(400, "bad_request")
    assert api.get("/cap").must_be(200).json == cap
    for zero in ("0", "0.00", "0.000000"):
        api.put("/cap", {"usd": zero, "by": BY}).must_be_error(400, "bad_request")
    assert api.get("/cap").must_be(200).json == cap
    api.put("/cap", {"usd": "150.50", "by": BY}).must_be(200)
    assert same_money(api.get("/cap").must_be(200).json["usd"], "150.50")
    prices = api.get("/prices").must_be(200)
    amounts = [v for _, v in money_fields(prices.json)]
    assert amounts and all(isinstance(v, str) and MONEY.match(v) for v in amounts), amounts
    for expected in ("2.00", "8.00", "0.40", "1.60"):
        assert any(same_money(v, expected) for v in amounts), f"the fixture's price {expected} is not answered"
    row = {PRICE_ROW["name"]: "made-up-model", PRICE_ROW["provider"]: "made-up", PRICE_ROW["input"]: "1.25", PRICE_ROW["output"]: "5.00"}
    api.post("/prices", {"row": {**row, PRICE_ROW["input"]: 1.25}}).must_be_error(400, "bad_request")
    assert api.get("/prices").must_be(200).json == prices.json
    api.post("/prices", {"row": row}).must_be(201)
    after = api.get("/prices").must_be(200).json
    assert holds(after, "made-up-model")
    assert all(isinstance(v, str) and MONEY.match(v) for _, v in money_fields(after))


@pytest.mark.needs("C22.24")
def test_FT63_ledger_answers_totals_never_lines(api, fx):
    """C22.24 holds `total_usd` and `ceiling_usd` as money strings and `lines` as a whole number, and holds no list and no gateway run's name from the ledger."""
    body = api.get("/ledger").must_be(200).json
    assert isinstance(body["total_usd"], str) and MONEY.match(body["total_usd"])
    assert body["ceiling_usd"] is None or MONEY.match(body["ceiling_usd"])
    assert isinstance(body["lines"], int) and not isinstance(body["lines"], bool)
    assert not [p for p, v in walk(body) if isinstance(v, list)], "the ledger's answer holds a list"
    for line in fx.ledger:
        assert not (line["run"] and holds(body, line["run"])), f"the answer names the run {line['run']}"


@pytest.mark.needs("C21.1", "C21.2", "C21.3", "C22.12", "C22.16", "C22.25", "C22.26")
def test_FT64_slot_holder_shown_and_released_by_a_person(api, fx, sink):
    """While a runner's lease is held C22.25 names a holder of kind `lease`; C22.26 with `by` frees it (the next arm gets a lease), the person's name and the word `lost` are in the release's answer or the change audit, and exactly one alert is sent."""
    alerts_on(api, fx, ["change"]).must_be(200)
    r = Run(api, fx, "ft64")
    assert r.permit().must_be(200).json["answer"] == "permit"
    lease = r.lease("all-before").must_be(200).json
    assert lease["answer"] == "lease"
    r.register("all-before", "ca-unended").must_be(201)
    slot = api.get("/spending-slot").must_be(200).json
    holders = [v for _, v in walk(slot) if isinstance(v, dict) and v.get("kind") in ("job", "lease") and "expires_at" in v]
    assert len(holders) == 1 and holders[0]["kind"] == "lease" and holders[0]["name"], slot
    for key in ("since", "expires_at"):
        assert key in holders[0]
    assert r.lease("all-after").must_be(200).json["answer"] == "busy"
    released = api.post("/spending-slot/release", {"lease": lease["lease"], "by": BY}).must_be(200)
    after = api.get("/spending-slot").must_be(200).json
    assert not [v for _, v in walk(after) if isinstance(v, dict) and v.get("kind") in ("job", "lease") and "expires_at" in v], after
    record = [released.json] + api.items(f"{P(fx)}/audits/change")
    assert holds(record, BY), "the release is not recorded with `by`"
    assert "lost" in list(strings(record)), "the run was not completed as `lost`"
    assert r.lease("all-after").must_be(200).json["answer"] == "lease"
    assert until(lambda: len(sink.received) >= 1), "the release sent no alert"
    assert not until(lambda: len(sink.received) > 1, 2.0), f"{len(sink.received)} alerts for one release"


# ---- the onboarding agent ------------------------------------------------------------

@pytest.mark.needs("C22.3", "C22.27", "C22.28", "C22.29", "C22.30")
def test_FT65_onboarding_records_read(api, fx, backend):
    """C22.27 to C22.30 answer 200 for the fixture's project, C22.30 holding the setup's declared names, and each answers 404 `not_found` for a project just registered that has no onboarding record yet."""
    tails = ("onboarding", "proposals", "next", "declared-names")
    for tail in tails:
        api.get(f"{P(fx)}/{tail}").must_be(200)
    declared = api.get(f"{P(fx)}/declared-names").must_be(200).json
    for name in fx.tools[:1] + fx.scenarios[:1]:
        assert holds(declared, name), f"the declared names lack `{name}`"
    made = api.post("/projects", {**NEW_PROJECT, "repo": str(Path(need(backend, "root")) / "second")}).must_be(201).json
    for tail in tails:
        api.get(f"/projects/{q(made['name'])}/{tail}").must_be_error(404, "not_found")


@pytest.mark.needs("C22.31")
def test_FT66_onboard_plan_is_a_plan(api, fx, backend):
    """O20 with `kind: "onboard"` answers a plan and the jobs list is unchanged; O24 on it answers 403 `not_allowed` for the `mcp` client, and for a token without `approve` where the backend has one, and no job exists after."""
    jobs = api.items("/jobs")
    p = plan(api, fx, "onboard")
    assert p["name"] and api.items("/jobs") == jobs
    path = f"/plans/{q(p['name'])}/start"
    api.post(path, body=b"{not json", client="mcp").must_be_error(403, "not_allowed")
    weak = getattr(backend, "tokens", {}).get("without_approve")
    if weak:
        start(api, p["name"], token=weak).must_be_error(403, "not_allowed")
    assert api.items("/jobs") == jobs


@pytest.mark.needs("C22.32")
def test_FT67_confirm_needs_who(api, fx, backend):
    """On a backend whose token names no person, C22.32 without `by` answers 400 `bad_request`, and no file of the backend's copy of the fixture has changed and none was made there."""
    who = api.get("/whoami").must_be(200).json
    if who["by"]["name"] is None:
        before = fixture_files(backend, fx)
        body = {"text": fx.setup_text, "write_repo": True, "force": False, "defer_adapters": True}
        api.post(f"{P(fx)}/onboarding/confirm", body).must_be_error(400, "bad_request")
        assert fixture_files(backend, fx) == before


@pytest.mark.needs("C22.33")
def test_FT68_env_is_a_job(api, fx):
    """C22.33 answers 202 with a job whose `kind` is `env`, and O26 answers that job by name with a status from the closed list."""
    job = api.post(f"{P(fx)}/env", {"deps": []}).must_be(202).json
    assert job["kind"] == "env" and job["status"] in JOB_STATUSES
    polled = api.get(f"/jobs/{q(job['name'])}").must_be(200).json
    assert polled["id"] == job["id"] and polled["kind"] == "env" and polled["status"] in JOB_STATUSES


# ---- the workspace, the data boundary, sign-in, Prove's page -------------------------

@pytest.mark.needs("C22.4", "C22.5", "C22.17")
def test_FT69_views_copy_the_tools_words(api, fx):
    """Every verdict word and sentence in C22.4's view and in each C22.17 report is a fixture comparison's own `diff/1` word and sentence, and the view's per-trigger `spent_usd` figures equal C22.5's."""
    words = {(c["verdict"], c["sentence"]) for c in fx.read_comparisons}
    view = api.get(f"{P(fx)}/view").must_be(200).json
    assert view["schema"] == "poisson.api.project_view/1"
    bodies = [view] + [api.get(f"{P(fx)}/reports/{q(c['name'])}").must_be(200).json for c in fx.read_comparisons]
    for body in bodies:
        for path, v in walk(body):
            if isinstance(v, dict) and v.get("verdict") is not None and "sentence" in v and not str(v.get("schema", "")).startswith("poisson-"):
                assert (v["verdict"], v["sentence"]) in words, f"words at {path} are not a tool's as given: {v['verdict']!r}"
    triggers = api.get(f"{P(fx)}/triggers").must_be(200).json
    spent = sorted(Decimal(trigger_entry(triggers, k)["spent_usd"]) for k in KINDS)
    shown = sorted(Decimal(v) for p, v in money_fields(view) if p[-1] == "spent_usd" and v is not None)
    assert shown, "the view shows no trigger's spend"
    for figure in shown:
        assert figure in spent or figure == sum(spent), f"the view's spend {figure} is not C22.5's"


@pytest.mark.needs("C22.36")
def test_FT70_data_boundary_only_reads(api, fx, backend):
    """C22.36 answers 200, and after it no file of the backend's copy of the fixture has changed and none was made there."""
    before = fixture_files(backend, fx)
    api.get("/data-boundary").must_be(200)
    assert fixture_files(backend, fx) == before


@pytest.mark.needs("C22.37")
def test_FT71_format_served_and_names_every_field(api, fx):
    """C22.37 answers `text/markdown` and `text/html` with no token, and names, each as a word of its own, every field of the result record and every key O43's previews emit outside the tools' own documents."""
    md = api.get("/results/format", token=None).must_be(200)
    html = api.get("/results/format.html", token=None).must_be(200)
    assert md.content_type == "text/markdown" and html.content_type == "text/html"
    emitted = set(RESULT_FIELDS)
    for record in (fx.comparison("model_swap")["name"], fx.baseline["name"], fx.captured_run["name"]):
        preview = api.get(f"/results/{q(record)}/preview").must_be(200).json
        whole = {id(d) for d in documents(preview, prefix="poisson-")} | {id(d) for d in documents(preview, prefix="poisson.walk")}
        stack = [preview]
        while stack:
            v = stack.pop()
            if isinstance(v, dict) and (id(v) not in whole):
                emitted |= {k for k in v if k not in ("config", "span_kinds", "axis_types", "axes", "model_map")}
                stack += [x for k, x in v.items() if k not in ("config", "span_kinds", "axis_types", "axes", "model_map")]
            elif isinstance(v, list):
                stack += v
    for field in sorted(emitted):
        assert names_field(md.text, field), f"the published format does not name `{field}`"
        assert names_field(html.text, field), f"the published format's HTML does not name `{field}`"


@pytest.mark.needs("C22.38", "C22.39")
def test_FT72_sign_in_code_once_for_60_seconds(api, fx, backend):
    """A code from C22.38 sets a session cookie the first time its link is opened and not the second; a code opened after 61 seconds sets none; C22.39 with a wrong token answers 401 `bad_token`; no answer of the link or of C22.39 holds the token."""
    link = session_link(api.post("/session/code").must_be(201))
    first = opens_session(link)
    assert first.status < 400 and first.header("set-cookie"), f"the code opened no session: {first.status}"
    second = opens_session(link)
    assert not second.header("set-cookie"), "the code opened a second session"
    late = session_link(api.post("/session/code").must_be(201))
    backend.advance(61)
    assert not opens_session(late).header("set-cookie"), "a code opened a session after 60 seconds"
    api.post("/auth/session", {"token": "not-the-token"}, token=None, client="dashboard").must_be_error(401, "bad_token")
    signed = api.post("/auth/session", {"token": backend.token}, token=None, client="dashboard").must_be(200)
    assert signed.header("set-cookie")
    for r in (first, second, signed):
        assert backend.token.encode() not in r.raw, "the page receives the token"
        assert not any(backend.token in v for v in r.headers.values()), "a header carries the token"


@pytest.mark.needs("C22.8")
def test_FT73_clone_watch_from_never_before_its_log(api, fx):
    """C22.8 registers a clone with a `watch_from` in UTC at the instant of registration, and refuses a `watch_from` earlier than the clone's oldest log entry, leaving the registry unchanged."""
    oldest = utc(fx.now - timedelta(days=10))
    api.post(f"{P(fx)}/clones", {CLONE["id"]: "clone-a", CLONE["repo"]: "cs-agents", CLONE["oldest"]: oldest}).must_be(201)
    listed = api.get(f"{P(fx)}/clones").must_be(200).json
    clones = [v for _, v in walk(listed) if isinstance(v, dict) and v.get("id") == "clone-a"]
    assert len(clones) == 1 and clones[0]["repo"] == "cs-agents" and UTC.match(clones[0]["watch_from"]), listed
    at = parse_utc(clones[0]["watch_from"])
    assert fx.now <= at <= fx.now + timedelta(hours=1), f"`watch_from` {at} is not the instant of registration"
    early = {CLONE["id"]: "clone-b", CLONE["repo"]: "cs-agents", CLONE["oldest"]: oldest,
             CLONE["watch_from"]: utc(fx.now - timedelta(days=20))}
    refused = api.post(f"{P(fx)}/clones", early)
    assert refused.status in (400, 409) and refused.error in ("bad_request", "refused"), refused.raw[:300]
    assert api.get(f"{P(fx)}/clones").must_be(200).json == listed


@pytest.mark.needs("C22.7")
def test_FT74_change_settings_round_trip(api, fx):
    """C22.7's `PUT` of 1.0's ten settings then `GET` answers each as set, the two `_usd` fields as money strings; a `PUT` from the `mcp` client answers 403 `not_allowed`, a `PUT` of a `_usd` field as a JSON number answers 400 `bad_request`, and neither changes anything."""
    api.put(settings_path(fx), {**TEN, "by": BY}).must_be(200)
    got = get_settings(api, fx)
    for key, value in TEN.items():
        assert got[key] == value and type(got[key]) is type(value), f"`{key}` is {got[key]!r}, set as {value!r}"
    for key in ("arm_ceiling_usd", "price_per_episode_usd"):
        assert isinstance(got[key], str) and MONEY.match(got[key])
    api.put(settings_path(fx), {"pairs": 9, "by": BY}, client="mcp").must_be_error(403, "not_allowed")
    api.put(settings_path(fx), {"arm_ceiling_usd": 2.5, "by": BY}).must_be_error(400, "bad_request")
    assert get_settings(api, fx) == got


@pytest.mark.needs("C22.40", "C22.41")
def test_FT75_prove_page_reads_no_json(api, fx, backend):
    """C22.40 answers `{name, url}` with an http address; no answer holds a `viewpair` schema id; every Prove command the backend ran for it has `serve` and no `--json`; C22.41 ends the page."""
    name = fx.comparison("worse")["name"]
    page = api.get(f"/comparisons/{q(name)}/page").must_be(200)
    assert page.json["name"] and str(page.json["url"]).startswith(("http://", "https://"))
    stopped = api.post("/comparisons/page/stop").must_be(200)
    for r in (page, stopped, api.get(f"/comparisons/{q(name)}").must_be(200)):
        assert b"viewpair" not in r.raw, f"{r.url} holds a viewpair schema id"
    served = [list(c) for c in need(backend, "tool_commands")() if "serve" in c]
    assert served, "the backend ran no `prove serve`"
    for command in served:
        assert "--json" not in command, f"Prove was run with --json: {command}"


@pytest.mark.needs("C22.7")
def test_FT94_change_settings_hold_every_orchestrator_field(api, fx):
    """C22.7's `GET` answers all twenty-two fields and `sources`, every field never set as `null` (1.0's ten among them, but `lease_hours`) and `enabled` as `false`; a `PUT` of the added fields is answered back, durations as whole numbers; a `PUT` of 1.0's ten leaves them as they were; a duration of 1.5 answers 400 `bad_request` with the reason `invalid_<that field>` and changes nothing."""
    first = get_settings(api, fx)
    for key in list(TEN) + list(TWELVE) + ["project", "sources"]:
        assert key in first, f"C22.7 does not answer `{key}`"
    assert first["project"] == fx.project
    assert first["enabled"] is False
    for key in list(TWELVE) + list(TEN):
        if key not in ("enabled", "lease_hours"):  # `lease_hours` has a default of 12 (GAPS.md, C27)
            assert first[key] is None, f"`{key}` was never set and is {first[key]!r}, not null"
    api.put(settings_path(fx), {**TWELVE, "by": BY}).must_be(200)
    got = get_settings(api, fx)
    for key, value in TWELVE.items():
        assert got[key] == value and type(got[key]) is type(value), f"`{key}` is {got[key]!r}, set as {value!r}"
    for key in ("approximate_within_s", "poll_every_s", "poll_timeout_s", "source_wait_s"):
        assert isinstance(got[key], int) and not isinstance(got[key], bool)
    for key in TEN:
        assert got[key] == first[key], f"a `PUT` that left `{key}` out changed it"
    api.put(settings_path(fx), {**TEN, "by": BY}).must_be(200)
    after = get_settings(api, fx)
    for key, value in TWELVE.items():
        assert after[key] == value, f"a `PUT` of 1.0's ten changed `{key}`"
    for key in ("quiet_s", "longest_wait_s"):
        assert isinstance(after[key], int) and not isinstance(after[key], bool)
    for key in ("quiet_s", "poll_every_s"):
        api.put(settings_path(fx), {key: 1.5, "by": BY}).must_be_error(400, "bad_request", f"invalid_{key}")
    assert get_settings(api, fx) == after


@pytest.mark.needs("C22.7", "C22.8")
def test_FT95_source_watch_from_recorded_once(api, fx, backend):
    """A source first named in a `PUT` is answered with a UTC `watch_from` at that instant; an hour later a second `PUT` naming it, and one giving an earlier `watch_from`, leave it unchanged while a new source gets the later instant; a clone registered by C22.8 is not among `sources`."""
    def sources() -> dict:
        return {s["name"]: s["watch_from"] for s in get_settings(api, fx)["sources"]}

    api.put(settings_path(fx), {"sources": [{"name": "deploy_spool"}], "by": BY}).must_be(200)
    first = sources()
    assert list(first) == ["deploy_spool"] and UTC.match(first["deploy_spool"]), first
    assert fx.now <= parse_utc(first["deploy_spool"]) <= fx.now + timedelta(minutes=30)
    backend.advance(3600)
    api.put(settings_path(fx), {"sources": [{"name": "deploy_spool"}, {"name": "github"}], "by": BY}).must_be(200)
    second = sources()
    assert second["deploy_spool"] == first["deploy_spool"], "a second `PUT` moved `watch_from`"
    assert parse_utc(second["github"]) >= fx.now + timedelta(hours=1)
    earlier = utc(fx.now - timedelta(days=5))
    api.put(settings_path(fx), {"sources": [{"name": "deploy_spool", "watch_from": earlier}, {"name": "github"}], "by": BY})
    third = sources()
    assert third["deploy_spool"] == first["deploy_spool"] and third["github"] == second["github"], third
    api.post(f"{P(fx)}/clones", {CLONE["id"]: "clone-a", CLONE["repo"]: "cs-agents",
                                 CLONE["oldest"]: utc(fx.now - timedelta(days=10))}).must_be(201)
    assert "clone-a" not in sources() and sorted(sources()) == ["deploy_spool", "github"]


@pytest.mark.scene("no_change_cap")
@pytest.mark.needs("C22.6", "C22.7")
def test_FT97_change_trigger_on_needs_a_cap(api, fx):
    """With no change cap, C22.7's `PUT` with `enabled: true`, alone or beside other fields, answers 409 `refused`, `no_trigger_cap`, with a cap command in `next`, and a `GET` shows `enabled: false` and every other field as before; a `PUT` that leaves `enabled` false is taken; once C22.6 has set the change cap, the same `PUT` with `enabled: true` is accepted and answered back."""
    before = get_settings(api, fx)
    assert before["enabled"] is False
    for body in ({"enabled": True}, {"enabled": True, "pairs": 4, "quiet_s": 600}):
        refused = api.put(settings_path(fx), {**body, "by": BY}).must_be_error(409, "refused", "no_trigger_cap")
        assert isinstance(refused.json["next"], str) and CAP_COMMAND_WORD in refused.json["next"], refused.json["next"]
        assert get_settings(api, fx) == before, f"the refused `PUT` of {body} changed the settings"
    api.put(settings_path(fx), {"enabled": False, "pairs": 4, "by": BY}).must_be(200)
    off = get_settings(api, fx)
    assert off["enabled"] is False and off["pairs"] == 4
    api.put(f"{P(fx)}/triggers/change/cap", {"usd": "10.00", "by": BY}).must_be(200)
    api.put(settings_path(fx), {"enabled": True, "by": BY}).must_be(200)
    on = get_settings(api, fx)
    assert on["enabled"] is True and on["pairs"] == 4
    assert {k: v for k, v in on.items() if k != "enabled"} == {k: v for k, v in off.items() if k != "enabled"}



@pytest.mark.needs("C22.7")
def test_FT98_change_settings_refuse_what_the_runner_cannot_use(api, fx):
    """C22.7's `PUT`, sent one bad value at a time, answers 400 `bad_request` with the reason `invalid_<that field>` and the field's name in the sentence, and a `GET` then shows nothing changed, for: each of the six `_s` durations at 0, at -1 and at 1.5; `longest_wait_s` shorter than `quiet_s`, against the `quiet_s` an earlier `PUT` set, in one `PUT` with it, and when `quiet_s` alone is moved past the wait that stands (each `invalid_longest_wait_s`); `pairs` at 0 and -1; `min_runs` at -1; `lease_hours` at 0 and -1; an event of a third `kind`, alone and beside a good event, and (1.2) an event with no `kind` (`invalid_events`); a `q`, `power` or `accepted_change` with a sign, an exponent, two points, a comma, a letter, and (1.2) no digit before the point (`.5`) or after it (`5.`). The same `PUT` with every value good, each at its smallest, is accepted and answered back. No bound on `q`, `power` or `accepted_change` is held: the contract states none."""
    api.put(settings_path(fx), {**TEN, "by": BY}).must_be(200)
    standing = get_settings(api, fx)
    cases = refused_settings(standing["quiet_s"], standing["longest_wait_s"])
    for body, field in cases:
        refused = api.put(settings_path(fx), {**body, "by": BY})
        assert refused.is_error(400, "bad_request"), f"a `PUT` of {body} answered {refused.status} {refused.error!r}, not 400 `bad_request`"
        refused.must_be_error(400, "bad_request")
        assert refused.reason == f"invalid_{field}", f"the refusal of {body} has the reason {refused.reason!r}, not `invalid_{field}`"
        sentence = refused.json["sentence"]
        assert isinstance(sentence, str) and field in sentence, f"the refusal of {body} does not name `{field}` in its sentence: {sentence!r}"
        assert get_settings(api, fx) == standing, f"the refused `PUT` of {body} changed the settings"
    bad_fields = {field for body, _ in cases for field in body}
    assert bad_fields == set(SMALLEST), f"no good value is sent for {sorted(bad_fields ^ set(SMALLEST))}"
    api.put(settings_path(fx), {**SMALLEST, "by": BY}).must_be(200)
    least = get_settings(api, fx)
    for key, value in SMALLEST.items():
        assert least[key] == value and type(least[key]) is type(value), f"`{key}` is {least[key]!r}, set as {value!r}"
    for key in set(standing) - set(SMALLEST):
        assert least[key] == standing[key], f"a `PUT` that left `{key}` out changed it"


@pytest.mark.needs("C22.7")
def test_FT99_change_settings_need_who(api, fx):
    """On a backend whose token names no person, C22.7's `PUT` without `by`, of one field and of 1.0's ten, and (amended at 1.2) with `by` as `null` and as empty text, answers 400 `bad_request`, and a `GET` then shows nothing changed; the same `PUT` with `by` is accepted and answered back."""
    api.put(settings_path(fx), {**TEN, "by": BY}).must_be(200)
    got = get_settings(api, fx)
    assert got["pairs"] == TEN["pairs"] != 9
    if api.get("/whoami").must_be(200).json["by"]["name"] is None:
        api.put(settings_path(fx), {"pairs": 9}).must_be_error(400, "bad_request")
        api.put(settings_path(fx), {**TEN, "pairs": 9}).must_be_error(400, "bad_request")
        for nobody in (None, ""):  # `by` sent as `null` or as empty text is no `by` (since 1.2)
            refused = api.put(settings_path(fx), {"pairs": 9, "by": nobody})
            assert refused.is_error(400, "bad_request"), f"a `PUT` with `by` as {nobody!r} answered {refused.status} {refused.error!r}"
        assert get_settings(api, fx) == got, "a `PUT` with no `by` changed the settings"
    api.put(settings_path(fx), {"pairs": 9, "by": BY}).must_be(200)
    assert get_settings(api, fx) == {**got, "pairs": 9}


@pytest.mark.needs("C22.1", "C22.2", "C22.3", "C22.7", "C21.7")
def test_FT100_project_name_is_its_slug(api, fx, backend):
    """C22.3 with a `name` outside `^[a-z0-9]+(-[a-z0-9]+)*$` (a capital, a space, a leading dash, a trailing dash, two dashes together, an underscore, and a name as a person types it) answers 400 `bad_request`, `invalid_name`, and the projects and systems lists are unchanged; every project's `name` in C22.1 and in C22.2, C22.7's `project` and C21.7's `project.name`, asked by name and by id, matches the pattern and is the same text for one project; a slug is then registered, answered as its `name`, and the same holds with it listed."""
    repo = str(Path(need(backend, "root")) / "second")
    before = (api.items("/projects"), names(api, "/systems"))
    for what, name in NOT_SLUGS.items():
        assert not PROJECT_NAME.match(name), name
        refused = api.post("/projects", {**NEW_PROJECT, "name": name, "repo": repo})
        assert refused.is_error(400, "bad_request", "invalid_name"), \
            f"C22.3 with {what} in the name ({name!r}) answered {refused.status} {refused.error!r} {refused.reason!r}, not 400 `bad_request`, `invalid_name`"
        refused.must_be_error(400, "bad_request", "invalid_name")
        assert (api.items("/projects"), names(api, "/systems")) == before, f"the refused name {name!r} made something"
    listed = project_names_are_one_slug(api)
    assert fx.project in listed and PROJECT_NAME.match(NEW_PROJECT["name"]) and NEW_PROJECT["name"] not in listed
    made = api.post("/projects", {**NEW_PROJECT, "repo": repo}).must_be(201).json
    assert made["name"] == NEW_PROJECT["name"], f"C22.3 given the slug {NEW_PROJECT['name']!r} answers the name {made['name']!r}"
    assert sorted(project_names_are_one_slug(api)) == sorted(listed + [NEW_PROJECT["name"]])

