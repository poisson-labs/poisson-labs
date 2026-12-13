"""Group F: the change runner's tests, FT16 to FT46 and FT80 to FT93."""

from __future__ import annotations

import re
import threading
import time
from contextlib import contextmanager
from datetime import timedelta
from decimal import Decimal

import pytest

from .. import calls
from ..fixture import Fixture, build, same_money, utc
from ..loader import need
from ..plugin import TEST_INSTALL
from ..wire import CLIENT_WORDS, ID, MONEY, UTC, WORD, Api, fields, holds, money_fields, q, strings, walk
from .support import OUTCOME_KEYS, REFUSAL_REASONS, Run, fixture_files, names, plan, runner, sorted_keys, start, wait

AUDIT = "/projects/{p}/audits/change"          # C22.16
#: A lease id of the right form that no backend gave (FT31, FT80).
NO_SUCH_LEASE = "lse_00000000000000000000000000"
SETTINGS = "/projects/{p}/triggers/change/settings"  # C22.7
CLONES = "/projects/{p}/clones"                # C22.8
CAP = "/projects/{p}/triggers/change/cap"      # C22.6

# GAPS.md, B18: C22.12's body is written `{…, by}`; the names of the destination's kind and of the
# other fields are taken from C22.11's words (kind, `url_env`, `on_triggers`, `report_base_url`).
ALERTS_BODY = {"kind": "webhook", "on_triggers": ["change"], "report_base_url": "http://127.0.0.1:9/reports", "by": "Sam Tester"}
# GAPS.md, B21: the words of "the cap command" a `no_trigger_cap` refusal carries in `next`;
# held only to name a cap.
CAP_COMMAND_WORD = "cap"
# GAPS.md, B20: the body of C22.8's POST; the contract names a clone's `id` and `repo`.
CLONE_BODY = {"id": "clone-a", "repo": "cs-agents"}
# GAPS.md, B22: where a runner's run record (C21.3's `run_…`) is read once a lease has lapsed;
# O30 by its id.
RUN_RECORD = "/runs/{run}"
# GAPS.md, B23: where "its project's results" are listed (FT46); the change audit, which the
# contract says shows every attribution.
RESULTS = AUDIT
# GAPS.md, B24: the audit row's key for "the attempt's number"; ORC1's own key.
AUDIT_ATTEMPT = "attempt"

SETTINGS_FIELDS = [  # C22.7's table
    "q", "power", "accepted_change", "arm_ceiling_usd", "price_per_episode_usd", "pairs", "quiet_s", "longest_wait_s",
    "interim", "lease_hours", "project", "environment", "enabled", "kinds", "config_nodes", "approximate_within_s",
    "min_runs", "scenarios", "events", "poll_every_s", "poll_timeout_s", "source_wait_s", "sources",
]
REFUSAL_SENTENCES = {  # the contract's draft sentences
    "nothing_to_test": "Change set {set} had nothing to test, so nothing ran.",
    "no_before_point": "Change set {set} was not checked: no baseline has been stated for this project.",
    "no_events": "Change set {set} was not checked: the settings name no event with a declared kind.",
    "no_scenarios": "Change set {set} was not checked: there is no scenario to run.",
    "plan_refused": "Change set {set} was not checked: its arms could not be planned ({detail}).",
    "not_plannable": "Change set {set} was not checked: this kind of change cannot be planned yet.",
    "instrument_error": "Change set {set} was not checked: something failed before the gate was read ({detail}).",
    "arm_lost": "Change set {set} was not checked: an arm of its gate did not finish. What it spent counts.",
    "arm_spoiled": "Change set {set} was not checked: the model under an arm of its gate changed during the run.",
    "arm_stopped": "Change set {set} was not checked: an arm of its gate stopped at its ceiling ({detail}). What it spent counts.",
    "statistics_refused": "Change set {set} was not checked: the statistics refused it ({detail}).",
}
NO_TRIGGER_CAP = "Change set {set} was not run: the change trigger has no cap."
LEASE_TRIGGER_CAP = "Change set {set} stopped before an arm started: nothing was left of this month's change cap."
PERMIT_TRIGGER_CAP = "Change set {set} was not run: its estimate of ${estimate} is more than the ${left} left of this month's change cap."


def says(template: str, text: str, cs: dict, detail: str = "") -> bool:
    """The text is the fixed sentence, with the set's short id, the detail and any amounts filled in."""
    pattern = re.escape(template)
    pattern = pattern.replace(re.escape("{set}"), "(?P<set>[0-9a-f]{1,16})").replace(re.escape("{detail}"), re.escape(detail))
    pattern = re.sub(r"\\\$\\\{\w+\\\}", r"\\$[0-9]+(\\.[0-9]{1,6})?", pattern)
    m = re.search(pattern, text)
    return bool(m) and cs["id"].startswith(m.group("set"))


def rows(api: Api, fx: Fixture, cs: dict) -> list[dict]:
    """The change audit's rows for one change set."""
    return [i for i in api.items(AUDIT.format(p=q(fx.project))) if holds(i, cs["id"])]


def alerts_on(api: Api, fx: Fixture) -> None:
    api.put(f"/projects/{q(fx.project)}/alerts", {**ALERTS_BODY, "url_env": fx.environ_names["alerts"]}).must_be(200)


def alerts(sink, at_least: int = 0, seconds: float = 5.0) -> int:
    """How many alerts have arrived, waiting for `at_least` and then a moment more for one too many."""
    deadline = time.monotonic() + seconds
    while len(sink.received) < at_least and time.monotonic() < deadline:
        time.sleep(0.05)
    time.sleep(0.3)
    return len(sink.received)


def alert_lines(sink, cs: dict) -> list[str]:
    """The four lines of the newest alert about this set."""
    for text in reversed(sink.texts):
        lines = [l for l in text.splitlines() if l.strip()]
        for i, line in enumerate(lines):
            m = re.search(r" · change set ([0-9a-f]+) · ", line)
            if m and cs["id"].startswith(m.group(1)):
                return lines[i:i + 4]
    raise AssertionError(f"no alert names change set {cs['id']}")


def answered(reply, word: str) -> dict:
    body = reply.must_be(200).json
    assert body["answer"] == word, body
    return body


def is_money(value) -> bool:
    return type(value) is str and bool(MONEY.match(value))


def has_word(body, word: str) -> bool:
    """Some value of the document is exactly this word."""
    return any(v == word for _, v in walk(body) if isinstance(v, str))


def settings_fields(body) -> dict:
    """The object that holds C22.7's fields, wherever the answer keeps it."""
    return next(v for _, v in walk(body) if isinstance(v, dict) and "q" in v and "pairs" in v)


def clone_entries(body) -> list[dict]:
    return [{k: v[k] for k in ("id", "repo", "watch_from")} for _, v in walk(body)
            if isinstance(v, dict) and {"id", "repo", "watch_from"} <= set(v)]


@contextmanager
def loaded(scene: str, contract_loader, tmp_path, sink):
    """A second backend, loaded with another scene of the fixture, for a test that holds over more than one."""
    f = Fixture(build(scene, tmp_path / f"fixture-{scene}"))
    n = f.environ_names
    env = {n["alerts"]: sink.url, n["names_key"]: f.markers["names_key"], n["key"]: f.markers["key"]}
    work = tmp_path / f"backend-{scene}"
    work.mkdir()
    b = contract_loader.start(f.folder, work, env)
    try:
        yield Api(b.address, b.token, TEST_INSTALL), f, b
    finally:
        b.close()


def whole_reference(api: Api, fx: Fixture, tag: str = "ref", run: str | None = "prove-run-ref") -> dict:
    """An arm registered as `ca-ref-whole` and ended `whole`: its run record."""
    r = Run(api, fx, tag)
    answered(r.permit((("all-before", fx.planted["ca-ref-whole"]["episodes"]),)), "permit")
    lease = answered(r.lease("all-before"), "lease")
    record = r.register("all-before", "ca-ref-whole").must_be(201).json
    r.end(lease["lease"], "all-before", "whole", run).must_be(200)
    return record


# ---- C21.1, the permit ----------------------------------------------------------------

@pytest.mark.scene("no_change_cap")
@pytest.mark.needs("C21.1", "C22.16", "C22.24")
def test_FT16_permit_without_cap_refused_and_recorded(api, fx, backend):
    """With no change cap C21.1 answers `refused`, `no_trigger_cap`, with a refusal id that is in the change audit, the fixed sentence and a cap command in `next`; the ledger and the jobs list are unchanged."""
    ledger, jobs = api.get("/ledger").must_be(200).json, names(api, "/jobs")
    r = Run(api, fx, "ft16")
    body = answered(r.permit(), "refused")
    assert body["schema"] == "poisson.api.runner_permit/1"
    assert body["reason"] == "no_trigger_cap"
    assert ID.match(body["refusal"]) and body["refusal"].startswith("rfs_")
    assert any(holds(row, body["refusal"]) for row in rows(api, fx, r.cs))
    assert says(NO_TRIGGER_CAP, body["sentence"], r.cs)
    assert isinstance(body["next"], str) and CAP_COMMAND_WORD in body["next"]
    assert api.get("/ledger").must_be(200).json == ledger
    assert names(api, "/jobs") == jobs


@pytest.mark.needs("C21.1", "C21.2", "C21.3", "C21.4")
def test_FT17_permit_without_price_refused(api, fx, backend):
    """C21.1 with no price and no reference, with a reference not yet ended, and with one that ended `lost`, each answers `refused`, `no_estimate`."""
    assert answered(Run(api, fx, "ft17-none").permit(price=None), "refused")["reason"] == "no_estimate"
    a = Run(api, fx, "ft17-a")
    answered(a.permit(), "permit")
    lease = answered(a.lease("all-before"), "lease")
    record = a.register("all-before", "ca-lost").must_be(201).json
    assert answered(Run(api, fx, "ft17-open").permit(price=None, reference=record["id"]), "refused")["reason"] == "no_estimate"
    a.end(lease["lease"], "all-before", "lost", None).must_be(200)
    assert answered(Run(api, fx, "ft17-lost").permit(price=None, reference=record["id"]), "refused")["reason"] == "no_estimate"


def _a_cent_over(api: Api, fx: Fixture, tag: str) -> dict:
    left = min(fx.trigger_left(), fx.tenant_left())
    episodes = int(left / Decimal("0.01")) + 1
    return answered(Run(api, fx, tag).permit((("all-before", episodes),), price="0.01"), "refused")


@pytest.mark.needs("C21.1")
def test_FT18_permit_checks_the_smaller_left(api, fx, backend, contract_loader, tmp_path, sink):
    """An estimate one cent over the smaller left answers `trigger_cap` where the trigger's left is the smaller and `cap` where the tenant's is, and `checked_against` names the same."""
    assert fx.trigger_left() < fx.tenant_left()
    body = _a_cent_over(api, fx, "ft18-trigger")
    assert body["reason"] == "trigger_cap" and body["checked_against"] == "trigger_cap"
    with loaded("tenant_smaller", contract_loader, tmp_path, sink) as (api2, fx2, _):
        assert fx2.tenant_left() < fx2.trigger_left()
        body = _a_cent_over(api2, fx2, "ft18-tenant")
        assert body["reason"] == "cap" and body["checked_against"] == "cap"


@pytest.mark.needs("C21.1")
def test_FT19_permit_equal_to_left_starts(api, fx, backend):
    """An estimate exactly equal to the smaller of the two lefts answers `permit`, with that estimate."""
    left = min(fx.trigger_left(), fx.tenant_left())
    episodes = int(left / Decimal("0.01"))
    assert episodes * Decimal("0.01") == left
    body = answered(Run(api, fx, "ft19").permit((("all-before", episodes),), price="0.01"), "permit")
    assert is_money(body["estimate_usd"]) and same_money(body["estimate_usd"], left)
    assert ID.match(body["permit"]) and body["permit"].startswith("pmt_")


@pytest.mark.scene("no_change_cap")
@pytest.mark.needs("C21.1", "C22.6", "C22.16")
def test_FT20_permit_remembered_per_try(api, fx, backend):
    """The same key answers the first refusal again with `Idempotent-Replayed: true` and no second audit row; after the change cap is set, try 2 answers `permit`."""
    r = Run(api, fx, "ft20")
    first = r.permit()
    assert answered(first, "refused")["reason"] == "no_trigger_cap"
    n = len(rows(api, fx, r.cs))
    again = r.permit()
    assert again.must_be(200).json == first.json
    assert again.header("Idempotent-Replayed") == "true"
    assert len(rows(api, fx, r.cs)) == n
    api.put(CAP.format(p=q(fx.project)), {"usd": "10.00", "by": "Sam Tester"}).must_be(200)
    assert r.permit().json == first.json
    second = r.again(2).permit()
    answered(second, "permit")
    assert second.header("Idempotent-Replayed") != "true"


@pytest.mark.needs("C21.1", "C21.2", "C21.3", "C21.4")
def test_FT21_estimate_from_the_reference_arm(api, fx, backend):
    """Priced from a reference, `estimate_usd` is that arm's planted ledger spend over its permitted episodes, times the stage's episodes, exactly, as a money string."""
    record = whole_reference(api, fx)
    body = answered(Run(api, fx, "ft21").permit((("all-before", 6), ("all-after", 6)), price=None, reference=record["id"]), "permit")
    expected = fx.planted_usd("ca-ref-whole") / fx.planted["ca-ref-whole"]["episodes"] * 12
    assert is_money(body["estimate_usd"]) and same_money(body["estimate_usd"], expected)


# ---- C21.2, the lease -----------------------------------------------------------------

@pytest.mark.needs("C21.1", "C21.2")
def test_FT22_lease_needs_a_permit(api, fx, backend):
    """C21.2 for an arm no permit of the try names answers 409 `refused`, `no_permit`, and the slot is still free for a permitted arm."""
    r = Run(api, fx, "ft22")
    answered(r.permit(), "permit")
    r.lease("only-" + r.cs["candidates"][0]["key"]).must_be_error(409, "refused", "no_permit")
    answered(r.lease("all-before"), "lease")


def _ceiling(api: Api, fx: Fixture, tag: str, arm_ceiling: str) -> tuple[dict, Decimal, str]:
    r = Run(api, fx, tag)
    answered(r.permit(), "permit")
    body = answered(r.lease("all-before", arm_ceiling), "lease")
    sweep, total, left, own = fx.cap("sweep_cap"), fx.ledger_total(), fx.trigger_left(), Decimal(arm_ceiling)
    expected = min(sweep, total + min(own, left))
    bound = "cap" if expected == sweep else "trigger_cap" if left < own else "arm_ceiling"
    return body, expected, bound


@pytest.mark.needs("C21.1", "C21.2")
def test_FT23_lease_ceiling_and_its_bound(api, fx, backend, contract_loader, tmp_path, sink):
    """Over three scenes `usd` equals `min(sweep_cap, ledger_total + min(arm_ceiling, trigger_left))` exactly, and `bound_by` is `cap`, `trigger_cap` and `arm_ceiling` in turn."""
    seen = []
    for scene, ceiling in (("bound_cap", "2.00"), ("bound_trigger_cap", "2.00")):
        with loaded(scene, contract_loader, tmp_path, sink) as (api2, fx2, _):
            body, expected, bound = _ceiling(api2, fx2, "ft23-" + scene, ceiling)
            assert is_money(body["usd"]) and same_money(body["usd"], expected), (scene, body)
            assert body["bound_by"] == bound
            assert body["schema"] == "poisson.api.runner_lease/1" and UTC.match(body["expires_at"])
            seen.append(bound)
    body, expected, bound = _ceiling(api, fx, "ft23-base", "0.25")
    assert is_money(body["usd"]) and same_money(body["usd"], expected)
    assert body["bound_by"] == bound
    assert seen + [bound] == ["cap", "trigger_cap", "arm_ceiling"]


@pytest.mark.needs("C21.1", "C21.2", "C21.3", "C21.4")
def test_FT24_lease_is_the_tenants_one_slot(api, fx, backend):
    """While a lease is held a second arm's C21.2 answers `busy` and a started spending job stays `queued` behind it; once that job runs, C21.2 answers `busy` with `held_by.kind` `job`."""
    r = Run(api, fx, "ft24")
    answered(r.permit(), "permit")
    lease = answered(r.lease("all-before"), "lease")
    busy = answered(r.lease("all-after"), "busy")
    assert busy["held_by"]["kind"] == "lease"
    job = start(api, plan(api, fx, "slow")["name"]).must_be(202).json
    time.sleep(1.0)
    held = api.get(f"/jobs/{q(job['name'])}").must_be(200).json
    assert held["status"] == "queued"
    assert isinstance(held["queued_behind"], str) and held["queued_behind"]
    r.register("all-before", "ca-unended").must_be(201)
    r.end(lease["lease"], "all-before").must_be(200)
    wait(api, job["name"], until=lambda j: j["status"] != "queued", seconds=30)
    assert api.get(f"/jobs/{q(job['name'])}").json["status"] == "running"
    busy = answered(r.lease("all-after"), "busy")
    assert busy["held_by"]["kind"] == "job"
    api.post(f"/jobs/{q(job['name'])}/stop").must_be(200)


@pytest.mark.needs("C21.1", "C21.2", "C21.3", "C21.4")
def test_FT25_busy_is_not_remembered(api, fx, backend):
    """The key that answered `busy` answers `lease` once the slot is free."""
    r = Run(api, fx, "ft25")
    answered(r.permit(), "permit")
    held = r.arm("all-before", "ca-unended", ended=None)
    answered(r.lease("all-after"), "busy")
    r.end(held["lease"]["lease"], "all-before").must_be(200)
    answered(r.lease("all-after"), "lease")


@pytest.mark.needs("C21.1", "C21.2", "C21.3", "C21.4")
def test_FT26_same_lease_while_held(api, fx, backend):
    """The same key answers the same lease while it is held, and a new lease after C21.4 ended it."""
    r = Run(api, fx, "ft26")
    answered(r.permit(), "permit")
    first = answered(r.lease("all-before"), "lease")
    assert answered(r.lease("all-before"), "lease")["lease"] == first["lease"]
    r.register("all-before", "ca-unended").must_be(201)
    r.end(first["lease"], "all-before").must_be(200)
    assert answered(r.lease("all-before"), "lease")["lease"] != first["lease"]


@pytest.mark.scene("nothing_left")
@pytest.mark.needs("C21.1", "C21.2", "C21.3", "C21.4")
def test_FT27_nothing_left_refused_at_the_lease(api, fx, backend):
    """With the change cap used up by a registered run, C21.2 answers `refused`, `trigger_cap`, with a refusal id and the lease's sentence, not the permit's."""
    r = Run(api, fx, "ft27")
    answered(r.permit(), "permit")
    r.arm("all-before", "ca-unended")
    assert fx.trigger_left(["ca-unended"]) == 0
    body = answered(r.lease("all-after"), "refused")
    assert body["reason"] == "trigger_cap"
    assert ID.match(body["refusal"]) and body["refusal"].startswith("rfs_")
    assert says(LEASE_TRIGGER_CAP, body["sentence"], r.cs)
    assert not says(PERMIT_TRIGGER_CAP, body["sentence"], r.cs)


# ---- C21.3 and C21.4 ------------------------------------------------------------------

@pytest.mark.needs("C21.1", "C21.2", "C21.3", "C21.4")
def test_FT28_register_needs_a_lease_and_is_once(api, fx, backend):
    """C21.3 with no lease answers 409 `no_lease`; twice with a lease it answers one run record; another arm naming the same gateway run answers 409 `run_taken`."""
    r = Run(api, fx, "ft28")
    answered(r.permit(), "permit")
    r.register("all-before", "ca-unended").must_be_error(409, "refused", "no_lease")
    lease = answered(r.lease("all-before"), "lease")
    first = r.register("all-before", "ca-unended").must_be(201).json
    assert first["schema"] == "poisson.api.runner_run/1" and first["status"] == "registered"
    assert first["gateway_run"] == "ca-unended" and first["arm"] == "all-before"
    assert first["id"].startswith("run_") and first["by"]["id"] == "runner"
    assert r.register("all-before", "ca-unended").json["id"] == first["id"]
    r.end(lease["lease"], "all-before").must_be(200)
    answered(r.lease("all-after"), "lease")
    r.register("all-after", "ca-unended").must_be_error(409, "refused", "run_taken")


@pytest.mark.needs("C21.1", "C21.2", "C21.3")
def test_FT29_registered_run_counts_before_it_exists(api, fx, backend):
    """Lines planted for a gateway run registered and never ended count as the change trigger's spend: the next permit's `trigger_left_usd` is less by exactly their sum."""
    r = Run(api, fx, "ft29")
    before = answered(r.permit(), "permit")["trigger_left_usd"]
    assert same_money(before, fx.trigger_left())
    r.arm("all-before", "ca-unended", ended=None)
    after = answered(Run(api, fx, "ft29-next").permit(), "permit")["trigger_left_usd"]
    assert is_money(after) and Decimal(before) - Decimal(after) == fx.planted_usd("ca-unended")
    assert same_money(after, fx.trigger_left(["ca-unended"]))


@pytest.mark.needs("C21.1", "C21.2", "C21.3", "C21.4")
def test_FT30_lost_arm_still_counts(api, fx, backend):
    """C21.4 with `ended: "lost"` and `run: null` frees the slot, and the lost run's planted lines still lower the next permit's `trigger_left_usd`."""
    r = Run(api, fx, "ft30")
    before = answered(r.permit(), "permit")["trigger_left_usd"]
    held = r.arm("all-before", "ca-lost", ended=None)
    ended = r.end(held["lease"]["lease"], "all-before", "lost", None).must_be(200).json
    assert ended["schema"] == "poisson.api.runner_ended/1" and ended["lease"] == "ended" and has_word(ended, "lost")
    answered(r.lease("all-after"), "lease")
    after = answered(Run(api, fx, "ft30-next").permit(), "permit")["trigger_left_usd"]
    assert Decimal(before) - Decimal(after) == fx.planted_usd("ca-lost")


@pytest.mark.needs("C21.1", "C21.2", "C21.3", "C21.4")
def test_FT31_ended_frees_the_slot_once(api, fx, backend):
    """C21.4 for a lease that is not of that arm, that try, that change set, or any lease at all, answers 404 `not_found` and frees nothing; for its own lease it frees the slot; asked again with the same key it answers the same document and a lease taken since is still held."""
    r = Run(api, fx, "ft31")
    answered(r.permit(), "permit")
    held = r.arm("all-before", "ca-unended", ended=None)
    lease = held["lease"]["lease"]
    r.end(lease, "all-after").must_be_error(404, "not_found")
    r.again(2).end(lease, "all-before").must_be_error(404, "not_found")
    Run(api, fx, "ft31-stranger").end(lease, "all-before").must_be_error(404, "not_found")
    r.end("lse_00000000000000000000000000", "all-before").must_be_error(404, "not_found")
    answered(r.lease("all-after"), "busy")
    first = r.end(lease, "all-before").must_be(200)
    second = answered(r.lease("all-after"), "lease")
    again = r.end(held["lease"]["lease"], "all-before").must_be(200)
    assert again.json == first.json
    assert answered(r.lease("all-after"), "lease")["lease"] == second["lease"]
    other = Run(api, fx, "ft31-other")
    answered(other.permit(), "permit")
    answered(other.lease("all-before"), "busy")


@pytest.mark.scene("lease_lapse")
@pytest.mark.needs("C21.1", "C21.2", "C21.3", "C21.4", "C22.12")
def test_FT32_lease_lapses_only_past_term_and_quiet(api, fx, backend, sink):
    """Past its term with a ledger line 10 minutes old the lease still holds; 30 minutes quiet it lapses: the slot is free, the run is `lost`, one `lease_lapsed` alert is sent, its spend still counts, and a later C21.4 answers `lapsed`."""
    alerts_on(api, fx)
    hours = fx.manifest["money"]["lease_hours"]
    r = Run(api, fx, "ft32")
    before = answered(r.permit(), "permit")["trigger_left_usd"]
    held = r.arm("all-before", "ca-quiet", ended=None)
    assert fx.manifest["money"]["planted"]["ca-quiet"]["at"] == utc(fx.now + timedelta(hours=hours))
    backend.advance(hours * 3600 + 10 * 60)
    answered(r.lease("all-after"), "busy")
    assert not any(b"lease_lapsed" in a["raw"] for a in sink.received)
    backend.advance(21 * 60)
    answered(r.lease("all-after"), "lease")
    alerts(sink, 1)
    assert sum(1 for a in sink.received if b"lease_lapsed" in a["raw"]) == 1
    record = api.get(RUN_RECORD.format(run=q(held["run"]["id"]))).must_be(200).json
    assert has_word(record, "lost")
    after = answered(Run(api, fx, "ft32-next").permit(), "permit")["trigger_left_usd"]
    assert Decimal(before) - Decimal(after) == fx.planted_usd("ca-quiet")
    late = r.end(held["lease"]["lease"], "all-before", "whole").must_be(200).json
    assert late["lease"] == "lapsed"
    answered(Run(api, fx, "ft32-other").permit(), "permit")
    assert sum(1 for a in sink.received if b"lease_lapsed" in a["raw"]) == 1


@pytest.mark.needs("C21.1", "C21.2")
def test_FT33_lease_survives_a_restart(api, fx, backend):
    """After the backend restarts the lease still holds the slot: C21.2 for another arm answers `busy`, and the same key answers the same lease."""
    r = Run(api, fx, "ft33")
    answered(r.permit(), "permit")
    lease = answered(r.lease("all-before"), "lease")
    backend.restart()
    busy = answered(r.lease("all-after"), "busy")
    assert busy["held_by"]["kind"] == "lease"
    assert answered(r.lease("all-before"), "lease")["lease"] == lease["lease"]


# ---- C21.5 and C21.6, and what the control plane does with them ---------------------------

@pytest.mark.needs("C21.5", "C22.12", "C22.16")
def test_FT34_record_filed_once_per_try(api, fx, backend, sink):
    """C21.5 twice with one key answers one attribution id, leaves one audit row, and sends at most one alert."""
    alerts_on(api, fx)
    r = Run(api, fx, "ft34")
    outcome = r.outcome(gate="worse")
    first = r.record(outcome).must_be(201).json
    assert first["schema"] == "poisson.api.runner_filed/1" and first["kind"] == "attribution"
    assert first["id"].startswith("att_") and first["red"] is True
    second = r.record(outcome)
    assert second.json["id"] == first["id"] and second.header("Idempotent-Replayed") == "true"
    assert len(rows(api, fx, r.cs)) == 1
    assert alerts(sink, 1) <= 1


@pytest.mark.needs("C21.5", "C21.6", "C22.12")
def test_FT35_alert_key_is_set_and_try(api, fx, backend, sink):
    """While `change` is not among the project's `on_triggers` a red attribution sends no alert and says `alerted: null`; with it there, a set refused with a blocking reason on try 1 and red on try 2 alerts twice, the red record sent twice on one try alerts once, and an attribution that is not red sends none and says `alerted: false`."""
    api.put(f"/projects/{q(fx.project)}/alerts", {**ALERTS_BODY, "on_triggers": ["ci"], "url_env": fx.environ_names["alerts"]}).must_be(200)
    off = Run(api, fx, "ft35-off")
    assert off.record(off.outcome(gate="worse")).must_be(201).json["alerted"] is None
    assert alerts(sink, 1, 2.0) == 0, "a red attribution alerted while `change` was not among `on_triggers`"
    alerts_on(api, fx)
    r = Run(api, fx, "ft35")
    r.refuse("no_events").must_be(201)
    assert alerts(sink, 1) == 1
    two = r.again(2)
    outcome = two.outcome(gate="worse")
    assert two.record(outcome).must_be(201).json["alerted"] is True
    assert alerts(sink, 2) == 2
    two.record(outcome)
    assert alerts(sink, 2) == 2
    calm = Run(api, fx, "ft35-calm")
    assert calm.record(calm.outcome()).must_be(201).json["alerted"] is False
    assert alerts(sink, 3, 2.0) == 2, "an attribution that is not red alerted"


@pytest.mark.needs("C21.5", "C22.12")
def test_FT36_alert_lines_are_the_reports(api, fx, backend, sink):
    """A red attribution's alert has four lines: the project, the set's short id and its candidate count; the gate's word with the report's first sentence as given, and no other word (no headline); the counts line as given; and a link."""
    alerts_on(api, fx)
    r = Run(api, fx, "ft36")
    outcome = r.outcome(gate="worse", sentence="Every change applied made wrong_refund more likely in 2 of 4 scenarios.",
                        counts="2 candidates: 1 worse, 1 not tested")
    r.record(outcome).must_be(201)
    alerts(sink, 1)
    lines = alert_lines(sink, r.cs)
    assert len(lines) == 4
    m = re.fullmatch(re.escape(fx.project) + r" · change set ([0-9a-f]+) · 2 candidates", lines[0].strip())
    assert m and r.cs["id"].startswith(m.group(1))
    assert "worse" in lines[1] and outcome["sentence"] in lines[1]
    rest = lines[1].replace(outcome["sentence"], "", 1).replace("worse", "", 1)
    assert not re.search(r"[A-Za-z0-9]", rest), f"line 2 holds more than the gate's word and the report's first sentence: {rest.strip()!r}"
    assert outcome["counts"] in lines[2]
    assert re.search(r"https?://\S+", lines[3])


@pytest.mark.needs("C21.5", "C22.16")
def test_FT37_red_must_match_the_words(api, fx, backend):
    """An outcome whose `red` is not "the gate or any candidate is `worse`", either way round, answers 400 `bad_request`, `red_mismatch`, and no audit row is made."""
    r = Run(api, fx, "ft37")
    r.record(r.outcome(gate="worse", red=False)).must_be_error(400, "bad_request", "red_mismatch")
    r.record(r.outcome(words=["worse", "safer"], red=False)).must_be_error(400, "bad_request", "red_mismatch")
    r.record(r.outcome(red=True)).must_be_error(400, "bad_request", "red_mismatch")
    assert rows(api, fx, r.cs) == []


@pytest.mark.needs("C21.1", "C21.2", "C21.3", "C21.4", "C21.5", "C21.6", "C22.16")
def test_FT38_record_holds_only_orc1s_keys(api, fx, backend):
    """An outcome carrying `set`, `pins` or another key outside the outcome's eighteen answers 400 `unknown_field`, the contract's error word and not a reason of `bad_request`, and no audit row is made; and a body of any of the six `POST` calls carrying a field the call does not name answers 400 `unknown_field` and does nothing."""
    r = Run(api, fx, "ft38")
    for extra in ({"set": r.cs["id"]}, {"pins": "pins-1"}, {"headline": "made up"}):
        r.record(r.outcome(**extra)).must_be_error(400, "unknown_field")
    assert rows(api, fx, r.cs) == []
    s, refusal, more = Run(api, fx, "ft38-body"), Run(api, fx, "ft38-body-refused"), {"surprise": 1}
    s.permit(more=more).must_be_error(400, "unknown_field")
    answered(s.permit(), "permit")
    s.lease("all-before", more=more).must_be_error(400, "unknown_field")
    lease = answered(s.lease("all-before"), "lease")["lease"]
    s.register("all-before", "ca-unended", more=more).must_be_error(400, "unknown_field")
    s.register("all-before", "ca-unended").must_be(201)
    s.end(lease, "all-before", more=more).must_be_error(400, "unknown_field")
    answered(s.lease("all-after"), "busy")
    s.end(lease, "all-before").must_be(200)
    s.record(s.outcome(), more=more).must_be_error(400, "unknown_field")
    refusal.refuse("nothing_to_test", more=more).must_be_error(400, "unknown_field")
    assert rows(api, fx, s.cs) == [] and rows(api, fx, refusal.cs) == []


@pytest.mark.needs("C21.6", "C22.12")
def test_FT39_outside_refusal_alerts_as_inside(api, fx, backend, sink):
    """Each blocking reason filed by C21.6 answers its fixed sentence and `blocks`, and sends one alert holding that sentence; `nothing_to_test` sends none; `arm_stopped` sends one."""
    alerts_on(api, fx)
    for reason, blocks in REFUSAL_REASONS.items():
        r = Run(api, fx, "ft39-" + reason)
        detail = "arm_ceiling" if reason == "arm_stopped" else "some_reason" if "{detail}" in REFUSAL_SENTENCES[reason] else None
        had = alerts(sink)
        body = r.refuse(reason, detail).must_be(201).json
        assert body["schema"] == "poisson.api.runner_filed/1" and body["kind"] == "refusal" and body["reason"] == reason
        assert body["id"].startswith("rfs_") and body["blocks"] is blocks
        assert says(REFUSAL_SENTENCES[reason], body["sentence"], r.cs, detail or "")
        if blocks:
            assert alerts(sink, had + 1) == had + 1, reason
            assert body["alerted"] is True
            assert says(REFUSAL_SENTENCES[reason], sink.texts[-1], r.cs, detail or ""), reason
        else:
            assert alerts(sink) == had and body["alerted"] is False


@pytest.mark.needs("C21.6", "C22.16")
def test_FT40_refusal_reason_and_detail_checked(api, fx, backend):
    """C21.6 with a reason outside the eleven answers 400 `unknown_reason`; a `detail` that is neither a word nor a known refusal id (a sentence, a capital, a hyphen, a leading digit, 65 characters) answers 400 `bad_request`; nothing is filed."""
    r = Run(api, fx, "ft40")
    r.refuse("made_up_reason").must_be_error(400, "bad_request", "unknown_reason")
    details = ("Not a word at all.", "Capital", "rfs-00000000000000000000000000", "9_starts_with_a_digit", "a" * 65)
    for detail in details:
        # Each breaks the contract's word pattern, and none is a refusal record's id. An id of the `rfs_`
        # shape is itself a word, so the contract refuses none for being unknown.
        assert not WORD.match(detail) and not ID.match(detail)
        r.refuse("plan_refused", detail).must_be_error(400, "bad_request")
    assert rows(api, fx, r.cs) == []


@pytest.mark.needs("C21.5", "C21.6", "C22.16")
def test_FT41_change_audit_one_row_per_set_and_try(api, fx, backend):
    """The change audit holds exactly one row per change set and try, a refused try included, and the row of a second attempt carries its number."""
    a, b = Run(api, fx, "ft41-a"), Run(api, fx, "ft41-b")
    a.refuse("no_scenarios").must_be(201)
    a2 = a.again(2)
    a2.record(a2.outcome(attempt=2)).must_be(201)
    b.record(b.outcome()).must_be(201)
    a_rows, b_rows = rows(api, fx, a.cs), rows(api, fx, b.cs)
    assert len(a_rows) == 2 and len(b_rows) == 1
    assert sum(1 for row in a_rows if has_word(row, "no_scenarios")) == 1
    assert sum(1 for row in a_rows if 2 in fields(row, AUDIT_ATTEMPT)) == 1


@pytest.mark.needs("C21.5", "C22.12", "C22.16", "C22.17")
def test_FT42_interim_shown_as_interim(api, fx, backend, sink):
    """An outcome with `interim: true` is marked interim in its audit row, in its report, and at the end of its alert's first line."""
    alerts_on(api, fx)
    r = Run(api, fx, "ft42")
    filed = r.record(r.outcome(gate="worse", interim=True)).must_be(201).json
    (row,) = rows(api, fx, r.cs)
    assert True in fields(row, "interim")
    report = api.get(f"/projects/{q(fx.project)}/reports/{q(filed['id'])}").must_be(200)
    assert "interim" in report.text.lower()
    alerts(sink, 1)
    assert alert_lines(sink, r.cs)[0].rstrip().endswith(" · interim")


@pytest.mark.needs("C21.1", "C21.2", "C21.3", "C21.4", "C21.5", "C21.6")
def test_FT43_runner_money_is_strings(api, fx, backend):
    """Every `_usd` field the six calls answer is a money string or null, never a number; a number for `price_per_episode_usd` or `arm_ceiling_usd` answers 400 `bad_request`."""
    r = Run(api, fx, "ft43")
    r.permit(price=0.01).must_be_error(400, "bad_request")
    replies = [r.permit()]
    r.lease("all-before", 2).must_be_error(400, "bad_request")
    replies.append(r.lease("all-before"))
    replies.append(r.register("all-before", "ca-unended"))
    replies.append(r.end(replies[1].json["lease"], "all-before"))
    replies.append(r.record(r.outcome()))
    replies.append(Run(api, fx, "ft43-refused").refuse("nothing_to_test"))
    replies.append(Run(api, fx, "ft43-over").permit((("all-before", 10 ** 6),)))
    seen = 0
    for reply in replies:
        assert reply.status in (200, 201), reply
        for path, value in money_fields(reply.exact):
            assert value is None or is_money(value), (reply.url, path, value)
            seen += 1
    assert seen >= 4


def _six(r: Run, lease: str, outcome: dict, refusal: Run) -> dict:
    """Each of the six `POST` calls as a function of its key."""
    return {
        "C21.1": lambda **kw: r.permit(**kw),
        "C21.2": lambda **kw: r.lease("all-before", **kw),
        "C21.3": lambda **kw: r.register("all-before", "ca-unended", **kw),
        "C21.4": lambda **kw: r.end(lease, "all-before", **kw),
        "C21.5": lambda **kw: r.record(outcome, **kw),
        "C21.6": lambda **kw: refusal.refuse("nothing_to_test", **kw),
    }


_LAST = {"C21.1": ("gate",), "C21.2": ("all-before",), "C21.3": ("all-before",), "C21.5": (), "C21.6": ()}


def _walk_six(api: Api, fx: Fixture, tag: str, wrong) -> None:
    """Go through one try in order; before each call is made rightly, make it with each wrong key and hold the refusal."""
    r, refusal = Run(api, fx, tag), Run(api, fx, tag + "-refused")
    lease = "lse_00000000000000000000000000"
    for id in ("C21.1", "C21.2", "C21.3", "C21.4", "C21.5", "C21.6"):
        who = refusal if id == "C21.6" else r
        last = ("all-before", lease) if id == "C21.4" else _LAST[id]
        call = _six(r, lease, r.outcome(), refusal)[id]
        for key in wrong(id, who, last):
            reply = call(key=key)
            if key is None:
                reply.must_be_error(400, "bad_request")
            else:
                reply.must_be_error(400, "bad_request", "idempotency_key_mismatch")
        good = call()
        assert good.status in (200, 201), (id, good.raw)
        if id == "C21.2":
            lease = answered(good, "lease")["lease"]


@pytest.mark.needs("C21.1", "C21.2", "C21.3", "C21.4", "C21.5", "C21.6")
def test_FT44_runner_key_is_the_canonical_key(api, fx, backend):
    """On each of the six `POST` calls a key other than the body's canonical key answers 400 `idempotency_key_mismatch`, a call with no key answers 400 `bad_request`, and the canonical key is accepted."""
    def wrong(id, who, last):
        word = calls.RUNNER_WORDS[id][0]
        return ["contract-tests-not-canonical", who.key(word, *last) + "/extra",
                "/".join(["runner", word, who.project, who.cs["id"], str(who.try_ + 1), *last]), None]
    _walk_six(api, fx, "ft44", wrong)


@pytest.mark.needs("C22.5", "C22.6", "C22.20", "C22.21")
def test_FT45_runner_word_reaches_nothing_else(api, fx, backend):
    """O24, O28, C22.6 and C22.21 with `X-Poisson-Client: runner` each answer 403 `not_allowed`; no job starts, the running job is not stopped, and the caps read the same after."""
    as_runner, p = runner(api), q(fx.project)
    made = plan(api, fx, "slow")
    jobs = names(api, "/jobs")
    start(as_runner, made["name"]).must_be_error(403, "not_allowed")
    assert names(api, "/jobs") == jobs
    job = start(api, made["name"]).must_be(202).json
    as_runner.post(f"/jobs/{q(job['name'])}/stop").must_be_error(403, "not_allowed")
    now = api.get(f"/jobs/{q(job['name'])}").must_be(200).json
    assert now["status"] in ("queued", "running") and now["stop_reason"] is None
    triggers, cap = api.get(f"/projects/{p}/triggers").must_be(200).json, api.get("/cap").must_be(200).json
    as_runner.put(CAP.format(p=p), {"usd": "99.00", "by": "Sam Tester"}).must_be_error(403, "not_allowed")
    as_runner.put("/cap", {"usd": "99.00", "by": "Sam Tester"}).must_be_error(403, "not_allowed")
    after = api.get(f"/projects/{p}/triggers").must_be(200).json
    assert [v for path, v in money_fields(after) if path[-1] == "cap_usd"] == [v for path, v in money_fields(triggers) if path[-1] == "cap_usd"]
    assert api.get("/cap").must_be(200).json == cap
    api.post(f"/jobs/{q(job['name'])}/stop").must_be(200)


@pytest.mark.needs("C21.5", "C22.2", "C22.16", "C22.17")
def test_FT46_attribution_is_a_saved_kind(api, fx, backend):
    """A filed attribution is listed among its project's results with kind `attribution`, named `<project>-attribution-<n>`, `attribution` is among the project's `result_kinds`, and C22.17 serves its report by name and by id."""
    r = Run(api, fx, "ft46")
    filed = r.record(r.outcome()).must_be(201).json
    assert "attribution" in api.get(f"/projects/{q(fx.project)}").must_be(200).json["result_kinds"]
    assert re.fullmatch(re.escape(fx.project) + r"-attribution-[0-9]+", filed["name"])
    listed = [i for i in api.items(RESULTS.format(p=q(fx.project))) if holds(i, filed["id"])]
    assert len(listed) == 1 and has_word(listed[0], "attribution")
    for ref in (filed["id"], filed["name"]):
        report = api.get(f"/projects/{q(fx.project)}/reports/{q(ref)}").must_be(200)
        assert outcome_sentence(r) in report.text


def outcome_sentence(r: Run) -> str:
    return r.outcome()["sentence"]


# ---- added in 1.1 -----------------------------------------------------------------------

@pytest.mark.needs("C21.1", "C21.2", "C21.3", "C21.4")
def test_FT80_ended_takes_spoiled_and_its_spend_counts(api, fx, backend):
    """An `ended` word outside the four answers 400 `bad_request` and frees nothing, for the arm's own lease and, the body being checked before the lease, for a lease that does not exist (which a good word answers 404 `not_found`); `ended: "spoiled"` answers 200, frees the slot and completes the run as spoiled; its planted lines lower the next permit's `trigger_left_usd` by exactly their sum."""
    r = Run(api, fx, "ft80")
    before = answered(r.permit(), "permit")["trigger_left_usd"]
    held = r.arm("all-before", "ca-spoiled", ended=None)
    r.end(held["lease"]["lease"], "all-before", "ruined").must_be_error(400, "bad_request")
    r.end(NO_SUCH_LEASE, "all-before", "ruined").must_be_error(400, "bad_request")
    r.end(NO_SUCH_LEASE, "all-before", "spoiled").must_be_error(404, "not_found")
    answered(r.lease("all-after"), "busy")
    ended = r.end(held["lease"]["lease"], "all-before", "spoiled").must_be(200).json
    assert ended["lease"] == "ended" and has_word(ended, "spoiled")
    answered(r.lease("all-after"), "lease")
    after = answered(Run(api, fx, "ft80-next").permit(), "permit")["trigger_left_usd"]
    assert Decimal(before) - Decimal(after) == fx.planted_usd("ca-spoiled")


@pytest.mark.needs("C21.1", "C21.2", "C21.3", "C21.4")
def test_FT81_spoiled_arm_never_prices_an_estimate(api, fx, backend):
    """With no price, a `reference` naming an arm that ended `spoiled` answers `refused`, `no_estimate`, though it spent; a reference naming an arm that ended `whole` answers `permit`."""
    r = Run(api, fx, "ft81")
    answered(r.permit((("all-before", 8), ("all-after", 8))), "permit")
    spoiled = r.arm("all-before", "ca-spoiled", "spoiled")["run"]
    assert fx.planted_usd("ca-spoiled") > 0
    assert answered(Run(api, fx, "ft81-spoiled").permit(price=None, reference=spoiled["id"]), "refused")["reason"] == "no_estimate"
    whole = r.arm("all-after", "ca-ref-whole", "whole")["run"]
    priced = answered(Run(api, fx, "ft81-whole").permit(price=None, reference=whole["id"]), "permit")
    assert is_money(priced["estimate_usd"])
    assert answered(Run(api, fx, "ft81-still").permit(price=None, reference=spoiled["id"]), "refused")["reason"] == "no_estimate"


def _project_id(api: Api, fx: Fixture) -> str:
    return api.get(f"/projects/{q(fx.project)}").must_be(200).json["id"]


@pytest.mark.needs("C21.1", "C22.2")
def test_FT82_key_names_the_project_as_the_body_sends_it(api, fx, backend):
    """A body sending the project's name is refused `idempotency_key_mismatch` with the id in the key and accepted with the name there; a body sending the id is refused with the name in the key and accepted with the id."""
    pid = _project_id(api, fx)
    assert pid.startswith("prj_") and pid != fx.project
    by_name, by_id = Run(api, fx, "ft82-name"), Run(api, fx, "ft82-id", project=pid)
    by_name.permit(key=_as(by_name, pid).key("permit", "gate")).must_be_error(400, "bad_request", "idempotency_key_mismatch")
    answered(by_name.permit(), "permit")
    by_id.permit(key=_as(by_id, fx.project).key("permit", "gate")).must_be_error(400, "bad_request", "idempotency_key_mismatch")
    answered(by_id.permit(), "permit")


def _as(r: Run, project: str) -> Run:
    """The same set and try, naming the project in another form."""
    return r.again(r.try_, project=project)


@pytest.mark.needs("C21.1", "C21.2", "C22.2")
def test_FT83_a_try_keeps_one_form_of_project(api, fx, backend):
    """After a try's first call names the project by name, a call of that try naming it by id with its own right key answers 409 `refused`, `project_differs`, and holds no slot; a new try by id is accepted and sees the same `trigger_left_usd` and `tenant_left_usd`."""
    pid = _project_id(api, fx)
    r = Run(api, fx, "ft83")
    first = answered(r.permit(), "permit")
    _as(r, pid).lease("all-before").must_be_error(409, "refused", "project_differs")
    _as(r, pid).permit().must_be_error(409, "refused", "project_differs")
    answered(r.lease("all-before"), "lease")
    second = answered(r.again(2, project=pid).permit(), "permit")
    assert second["trigger_left_usd"] == first["trigger_left_usd"]
    assert second["tenant_left_usd"] == first["tenant_left_usd"]
    r.again(2).permit().must_be_error(409, "refused", "project_differs")


@pytest.mark.needs("C21.1", "C21.2", "C21.3", "C21.4", "C21.5", "C21.6")
def test_FT84_key_call_words_are_the_six(api, fx, backend):
    """Each of the six calls is accepted with its own word in the key, and answers `idempotency_key_mismatch` with its route's word there and with each other call's word."""
    def wrong(id, who, last):
        own, route = calls.RUNNER_WORDS[id]
        others = [w for i, (w, _) in calls.RUNNER_WORDS.items() if i != id]
        return [who.key(word, *last) for word in [route, *others] if word != own]
    _walk_six(api, fx, "ft84", wrong)


@pytest.mark.needs("C21.1", "C21.5", "C21.6", "C22.12", "C22.16")
def test_FT85_second_outcome_of_the_other_kind_refused(api, fx, backend, sink):
    """After an attribution, a refusal for the same project, set and try answers 409 `refused`, `outcome_differs`, and the reverse; the audit rows and the alerts are unchanged; the next try may end the other way; an attribution after the control plane refused the candidates' stage is filed."""
    alerts_on(api, fx)
    a, b = Run(api, fx, "ft85-a"), Run(api, fx, "ft85-b")
    a.record(a.outcome(gate="worse")).must_be(201)
    b.refuse("no_events").must_be(201)
    had = alerts(sink, 2)
    a_rows, b_rows = rows(api, fx, a.cs), rows(api, fx, b.cs)
    a.refuse("no_events").must_be_error(409, "refused", "outcome_differs")
    b.record(b.outcome(gate="worse")).must_be_error(409, "refused", "outcome_differs")
    assert rows(api, fx, a.cs) == a_rows and rows(api, fx, b.cs) == b_rows
    assert alerts(sink) == had
    a.again(2).refuse("nothing_to_test").must_be(201)
    b2 = b.again(2)
    b2.record(b2.outcome()).must_be(201)
    c = Run(api, fx, "ft85-c")
    answered(c.permit(), "permit")
    keys = [k["key"] for k in c.cs["candidates"]]
    refused = answered(c.permit([("only-" + k, 10 ** 6) for k in keys], stage="candidates"), "refused")
    assert refused["reason"] in ("trigger_cap", "cap")
    outcome = c.outcome(words=[None, None], not_tested=[refused["reason"]] * 2, stage_refusals=[["candidates", refused["refusal"]]])
    c.record(outcome).must_be(201)


@pytest.mark.needs("C21.5", "C22.16")
def test_FT86_record_takes_the_eighteen_keys(api, fx, backend):
    """An outcome with any one of the eighteen keys missing, or with an arm ended by a fifth word, or whose `change_set` or `try` is not the body's, answers 400 `bad_request`, and one with a nineteenth key answers 400 `unknown_field`, the error word, and none is filed; exactly the eighteen is filed, and an arm with `ended: "spoiled"` is accepted; the eighteen written in another order, `schema` not first, are filed the same: the order of a request's keys is not checked."""
    r = Run(api, fx, "ft86")
    whole = r.outcome()
    assert set(whole) == set(OUTCOME_KEYS) and len(whole) == len(OUTCOME_KEYS) == 18
    for key in OUTCOME_KEYS:
        r.record({k: v for k, v in whole.items() if k != key}).must_be_error(400, "bad_request")
    r.record({**whole, "nineteenth": None}).must_be_error(400, "unknown_field")
    fifth = r.outcome()
    fifth["arms"][0]["ended"] = "ruined"
    r.record(fifth).must_be_error(400, "bad_request")
    stranger = Run(api, fx, "ft86-stranger")
    r.record(r.outcome(change_set=stranger.cs["id"])).must_be_error(400, "bad_request")
    r.record(r.outcome(**{"try": r.try_ + 1})).must_be_error(400, "bad_request")
    assert rows(api, fx, r.cs) == [] and rows(api, fx, stranger.cs) == []
    r.record(whole).must_be(201)
    assert len(rows(api, fx, r.cs)) == 1
    s = Run(api, fx, "ft86-spoiled")
    spoiled = s.outcome()
    spoiled["arms"][1]["ended"] = "spoiled"
    s.record(spoiled).must_be(201)
    for tag, reverse in (("ft86-sorted", False), ("ft86-reversed", True)):
        o = Run(api, fx, tag)
        ordered = sorted_keys(o.outcome(), reverse)
        assert next(iter(ordered)) != "schema" and ordered == o.outcome()
        o.record(ordered).must_be(201)
        assert len(rows(api, fx, o.cs)) == 1, "an outcome whose keys are written in another order was not filed"


@pytest.mark.needs("C21.5", "C22.16")
def test_FT87_not_tested_reasons_are_open_words(api, fx, backend):
    """A candidate with `not_tested: "gate_not_moved"` is filed and its audit row shows the word; a word no list holds is filed and shown as given; a sentence, a number or a capitalised name answers 400 `bad_request` and files nothing."""
    made_up = "zz_made_up_reason_7"
    assert WORD.match(made_up)
    for word in ("gate_not_moved", made_up):
        r = Run(api, fx, "ft87-" + word)
        r.record(r.outcome(words=[None, None], not_tested=[word, word])).must_be(201)
        (row,) = rows(api, fx, r.cs)
        assert has_word(row, word) or holds(row, word)
    bad = Run(api, fx, "ft87-bad")
    for value in ("nothing moved, so no replay ran", 7, "Capital"):
        bad.record(bad.outcome(words=[None, None], not_tested=[value, "gate_not_moved"])).must_be_error(400, "bad_request")
    assert rows(api, fx, bad.cs) == []


@pytest.mark.needs("C21.1", "C21.2", "C21.3", "C21.4")
def test_FT88_reference_is_the_registered_runs_record_id(api, fx, backend):
    """Priced from a reference, C21.1 answers `permit` when `reference` is the id C21.3 answered for an arm that ended `whole`, and `refused`, `no_estimate`, when it is that arm's `gateway_run` name or its Prove run id."""
    record = whole_reference(api, fx, "ft88-ref", run="prove-run-ref")
    assert ID.match(record["id"]) and record["id"].startswith("run_")
    answered(Run(api, fx, "ft88-id").permit(price=None, reference=record["id"]), "permit")
    for other in ("ca-ref-whole", "prove-run-ref"):
        body = answered(Run(api, fx, "ft88-" + other).permit(price=None, reference=other), "refused")
        assert body["reason"] == "no_estimate"


@pytest.mark.needs("C21.1", "C21.2", "C21.3", "C21.4", "C21.5", "C21.6")
def test_FT89_trigger_block_taken_whole(api, fx, backend):
    """Each of the six calls is accepted carrying all six keys of the trigger block; a later call of the same try whose `started_at` differs answers 409 `refused`, `trigger_differs`; a try whose block is written with its keys in another order is accepted, and the same block in the first order is the same block: the order of a request's keys is not checked."""
    r, refusal = Run(api, fx, "ft89"), Run(api, fx, "ft89-refused")
    assert set(r.trigger) == {"kind", "by", "started_at", "schedule", "pr", "change_set"} and len(r.trigger) == 6
    later = {"started_at": utc(fx.now + timedelta(seconds=1))}
    answered(r.permit(), "permit")
    r.again(1, trigger=later).lease("all-before").must_be_error(409, "refused", "trigger_differs")
    lease = answered(r.lease("all-before"), "lease")
    r.register("all-before", "ca-unended").must_be(201)
    r.end(lease["lease"], "all-before").must_be(200)
    r.again(1, trigger=later).record(r.again(1, trigger=later).outcome()).must_be_error(409, "refused", "trigger_differs")
    r.record(r.outcome()).must_be(201)
    refusal.refuse("nothing_to_test").must_be(201)
    refusal.again(1, trigger=later).permit().must_be_error(409, "refused", "trigger_differs")
    o, plain = Run(api, fx, "ft89-ordered"), Run(api, fx, "ft89-ordered")
    o.trigger = sorted_keys(o.trigger, reverse=True)
    assert next(iter(o.trigger)) != "kind" and list(o.trigger) != list(plain.trigger) and o.trigger == plain.trigger
    answered(o.permit(), "permit")
    lease = answered(plain.lease("all-before"), "lease")
    o.register("all-before", "ca-ft89-ordered").must_be(201)
    plain.end(lease["lease"], "all-before").must_be(200)
    o.record(o.outcome()).must_be(201)


def _settings(api: Api, fx: Fixture, project: str | None = None, **kw):
    return runner(api).get("/runner/settings", query={"project": project or fx.project}, **kw)


def _set(api: Api, fx: Fixture, **fields_) -> None:
    api.put(SETTINGS.format(p=q(fx.project)), {**fields_, "by": "Sam Tester"}).must_be(200)


@pytest.mark.needs("C21.7", "C22.7", "C22.8")
def test_FT90_settings_read_answers_one_snapshot(api, fx, backend):
    """C21.7 answers 200 with `poisson.api.runner_settings/1`: the same `project` `{id, name}` asked by name or by id; `settings` equal field for field to C22.7's `GET`, each `_usd` a money string or null and each `_s` a whole number or null; `clones` equal to C22.8's entries with UTC times; a source with no clone under `settings.sources` with its `watch_from`."""
    p = q(fx.project)
    _set(api, fx, arm_ceiling_usd="2.00", price_per_episode_usd="0.01", quiet_s=600, poll_every_s=30, sources=[{"name": "deploy_spool"}])
    api.post(CLONES.format(p=p), CLONE_BODY).must_be(201)
    by_name = _settings(api, fx).must_be(200)
    doc = by_name.json
    assert by_name.first_key == "schema" and doc["schema"] == "poisson.api.runner_settings/1"
    assert set(doc["project"]) == {"id", "name"} and doc["project"]["name"] == fx.project and doc["project"]["id"].startswith("prj_")
    by_id = _settings(api, fx, doc["project"]["id"]).must_be(200).json
    assert by_id["project"] == doc["project"] and by_id["settings"] == doc["settings"] and by_id["clones"] == doc["clones"]
    theirs = settings_fields(api.get(SETTINGS.format(p=p)).must_be(200).json)
    for name, value in doc["settings"].items():
        assert name in theirs and theirs[name] == value, name
    assert set(SETTINGS_FIELDS) <= set(doc["settings"])
    exact = by_name.exact["settings"]
    for name, value in exact.items():
        if name.endswith("_usd"):
            assert value is None or is_money(value), name
        if name.endswith("_s"):
            assert value is None or re.fullmatch(r"[0-9]+", value) and type(value) is not str, name
    assert doc["settings"]["quiet_s"] == 600 and doc["settings"]["arm_ceiling_usd"] == "2.00"
    held = clone_entries(api.get(CLONES.format(p=p)).must_be(200).json)
    assert doc["clones"] and all(set(c) == {"id", "repo", "watch_from"} and UTC.match(c["watch_from"]) for c in doc["clones"])
    assert sorted(doc["clones"], key=lambda c: c["id"]) == sorted(held, key=lambda c: c["id"])
    (source,) = [s for s in doc["settings"]["sources"] if s["name"] == "deploy_spool"]
    assert UTC.match(source["watch_from"])
    assert not any(s["name"] == CLONE_BODY["id"] for s in doc["settings"]["sources"])


@pytest.mark.needs("C21.7", "C22.7", "C22.8")
def test_FT91_settings_version_moves_with_any_field(api, fx, backend):
    """`version` is non-empty text, the same on two reads with nothing changed; it differs after C22.7's `PUT` changes a field, again after C22.8 registers a clone, again after a source is added; and every read, those made while `PUT`s of two fields are being answered among them, holds both fields of one `PUT` or neither."""
    _set(api, fx, pairs=3, quiet_s=600)
    one = _settings(api, fx).must_be(200).json
    assert isinstance(one["version"], str) and one["version"]
    assert _settings(api, fx).json["version"] == one["version"]
    seen = [one["version"]]
    _set(api, fx, pairs=4, quiet_s=900)
    read = _settings(api, fx).json
    assert (read["settings"]["pairs"], read["settings"]["quiet_s"]) == (4, 900)
    seen.append(read["version"])
    api.post(CLONES.format(p=q(fx.project)), CLONE_BODY).must_be(201)
    read = _settings(api, fx).json
    assert read["clones"] and (read["settings"]["pairs"], read["settings"]["quiet_s"]) == (4, 900)
    seen.append(read["version"])
    _set(api, fx, sources=[{"name": "deploy_spool"}])
    read = _settings(api, fx).json
    assert [s["name"] for s in read["settings"]["sources"]] == ["deploy_spool"] and read["clones"]
    seen.append(read["version"])
    assert len(set(seen)) == 4
    assert _settings(api, fx).json["version"] == seen[-1]
    pairs, reads, stop = [(3, 600), (4, 900)], [], threading.Event()

    def read() -> None:
        while not stop.is_set():
            got = _settings(api, fx).must_be(200).json
            reads.append((got["settings"]["pairs"], got["settings"]["quiet_s"], got["version"]))

    reader = threading.Thread(target=read, daemon=True)
    _set(api, fx, pairs=pairs[1][0], quiet_s=pairs[1][1])
    reader.start()
    try:
        for n in range(24):
            _set(api, fx, pairs=pairs[n % 2][0], quiet_s=pairs[n % 2][1])
    finally:
        stop.set()
        reader.join(30)
    assert len(reads) >= 3, f"only {len(reads)} reads were answered while 24 `PUT`s were, too few to have met one"
    torn = [r for r in reads if (r[0], r[1]) not in pairs]
    assert not torn, f"a read held one field of a `PUT` beside a field of another: {torn[:3]}"
    versions = {}
    for p, quiet, version in reads:
        assert versions.setdefault(version, (p, quiet)) == (p, quiet), f"one `version` ({version}) was answered with two settings"


@pytest.mark.needs("C21.7", "C22.16", "C22.24")
def test_FT92_settings_read_makes_nothing_and_takes_no_key(api, fx, backend, sink):
    """C21.7 answers 200 without an `Idempotency-Key` and the same document with one; after it the ledger's totals, the change audit, the jobs list and the alerts are as before, and no file of the backend's copy of the fixture has changed and none was made there."""
    p = q(fx.project)
    before = (api.get("/ledger").must_be(200).json, api.items(AUDIT.format(p=p)), names(api, "/jobs"), alerts(sink))
    files = fixture_files(backend, fx)
    plain = _settings(api, fx).must_be(200)
    keyed = _settings(api, fx, key="contract-tests-any-key").must_be(200)
    assert keyed.json == plain.json and keyed.header("Idempotent-Replayed") != "true"
    after = (api.get("/ledger").must_be(200).json, api.items(AUDIT.format(p=p)), names(api, "/jobs"), alerts(sink))
    assert after == before
    assert fixture_files(backend, fx) == files


@pytest.mark.needs("C21.7", "C22.8")
def test_FT93_settings_read_is_the_runners_and_holds_no_more(api, fx, backend):
    """C21.7 answers 403 `not_allowed` for every client word but `runner`, 404 `not_found` for a project that does not exist, 400 `bad_request` with no `project`, 400 `unknown_field` for another query field, and its body holds no planted key, prompt, output or path marker, and no local path: not the backend's root, not the folder the fixture was loaded from, not the folder the registration gives for a declared repo's clone."""
    api.post(CLONES.format(p=q(fx.project)), CLONE_BODY).must_be(201)
    for word in CLIENT_WORDS:
        if word != "runner":
            _settings(api, fx, client=word).must_be_error(403, "not_allowed")
    _settings(api, fx, "no-such-project").must_be_error(404, "not_found")
    runner(api).get("/runner/settings").must_be_error(400, "bad_request")
    runner(api).get("/runner/settings", query={"project": fx.project, "limit": 10}).must_be_error(400, "unknown_field")
    good = _settings(api, fx).must_be(200)
    for name in ("key", "names_key", "prompt", "output", "path"):
        assert not holds(good.raw, fx.markers[name]), name
    local = [str(need(backend, "root")), str(fx.folder), *[str(v) for v in fx.registration["repos"].values()]]
    assert len(local) >= 3 and all(p.startswith("/") for p in local), local
    for path in local:
        assert not holds(good.raw, path), f"C21.7 answers the local path {path}"
    assert not any(s.startswith("/") and s.count("/") > 1 for s in strings(good.json))
