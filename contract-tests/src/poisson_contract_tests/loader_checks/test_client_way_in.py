"""The client's way in, held to what the change attribution client's tests use of it.

Each check loads one or more folders of the client's layout (`client_folder.build`) through the
backend's own function, exactly as the client's tests do: the folder is made at `<scratch>/fixture`
and the function is called with that folder and `<scratch>`. It then talks to the backend over HTTP
as the `runner` client, and uses of the object only `address`, `token`, `limits`, `restart()`,
`advance(seconds)`, `plant(gateway_run=, cost_usd=, seconds_ago=)` and `close()`.

A check that needs a runner call is not run until `GET /contract` says the call is served, as a
group F test is not; it says which call it waits on.
"""

from __future__ import annotations

import socket
import urllib.parse
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any, Callable, Iterator

import pytest

from .. import client_folder
from ..fixture import parse_utc, same_money
from ..loader import CLIENT_FILES, check_client_backend
from ..plugin import TEST_INSTALL
from ..wire import ID, PROJECT_NAME, UTC, Api
from ..tests.support import Run, changes, runner, snapshot

PERMIT, LEASE, RUNS, END, SETTINGS = "C21.1", "C21.2", "C21.3", "C21.4", "C21.7"


class Loaded:
    """One load: the backend as handed over, the folder it was loaded from, and its scratch folder."""

    def __init__(self, backend: Any, folder: Path, scratch: Path):
        self.backend, self.scratch = backend, scratch
        self.fx = client_folder.ClientFolder(folder)
        self.closed = False

    @property
    def api(self) -> Api:
        return Api(self.backend.address, self.backend.token, TEST_INSTALL)

    def run(self, tag: str, try_: int = 1) -> Run:
        return Run(self.api, self.fx, tag, try_)

    def served(self) -> set[str]:
        document = self.api.get("/contract", token=None).must_be(200).json
        return {c.get("id") for c in document.get("calls", []) if c.get("served") is True}

    def needs(self, *ids: str) -> None:
        waiting = [i for i in ids if i not in self.served()]
        if waiting:
            pytest.skip(f"not run: GET /contract does not say {', '.join(waiting)} is served here yet")

    def settings(self, project: str | None = None, **kw: Any):
        return runner(self.api).get("/runner/settings", query={"project": project or self.fx.project}, **kw)

    def close(self) -> None:
        if not self.closed:
            self.closed = True
            self.backend.close()


@pytest.fixture
def load(client_load: Callable[[Path, Path], Any], tmp_path: Path) -> Iterator[Callable[..., Loaded]]:
    """Make a folder of the client's layout with these knobs and load it, as the client's tests do.
    `folder=` loads a folder already made, into a scratch folder of its own."""
    opened: list[Loaded] = []

    def make(folder: Path | None = None, **knobs: Any) -> Loaded:
        scratch = tmp_path / f"both-{len(opened)}"
        scratch.mkdir()
        if folder is None:
            folder = client_folder.build(scratch / "fixture", **knobs)
        backend = client_load(folder, scratch)
        loaded = Loaded(backend, folder, scratch)
        opened.append(loaded)
        check_client_backend(backend)
        return loaded

    yield make
    for loaded in opened:
        loaded.close()


def answered(reply, word: str) -> dict:
    body = reply.must_be(200).json
    assert body["answer"] == word, body
    return body


def lefts(loaded: Loaded, tag: str) -> tuple[Decimal, Decimal]:
    """What a fresh change set's permit says is left: of the change cap, and under the tenant's."""
    body = answered(loaded.run(tag).permit(), "permit")
    return Decimal(body["trigger_left_usd"]), Decimal(body["tenant_left_usd"])


def held_arm(loaded: Loaded, tag: str, gateway_run: str, arm: str = "all-before") -> tuple[Run, dict]:
    """A permitted try with one arm leased and its gateway run registered. The lease is still held."""
    r = loaded.run(tag)
    answered(r.permit(), "permit")
    lease = answered(r.lease(arm), "lease")
    r.register(arm, gateway_run).must_be(201)
    return r, lease


def test_the_way_in_hands_over_what_the_clients_tests_use(load):
    """The function, given a folder of the client's layout and a scratch folder that already holds it, returns an object with `address` ending `/api/v1`, `token`, `limits` holding `tenants` and `tokens` and equal to `GET /contract`'s, and `restart`, `advance`, `plant` and `close`; `GET /contract` answers with no token; the token is accepted from the `runner` client and another is `bad_token`."""
    one = load()
    backend = one.backend
    assert backend.address.rstrip("/").endswith("/api/v1") and backend.token
    document = one.api.get("/contract", token=None).must_be(200).json
    assert dict(document["limits"]) == dict(backend.limits), f"the loader's limits {dict(backend.limits)} are not GET /contract's {document['limits']}"
    assert (one.scratch / "fixture").is_dir(), "the scratch folder holds the fixture folder, as the client's tests make it"
    one.needs(SETTINGS)
    one.settings().must_be(200)
    one.settings(token="not-the-token").must_be_error(401, "bad_token")


def test_the_folder_loaded_is_the_one_served(load):
    """C21.7 answers the project under the name `repo/poisson.toml` gives, with a `prj_` id; `settings` equal, field for field, to `change/settings.json`, its `sources` and their `watch_from` among them; `clones` equal to `change/clones.json`; a folder that names another project serves that name and not the first."""
    one = load()
    one.needs(SETTINGS)
    doc = one.settings().must_be(200).json
    assert doc["project"]["name"] == one.fx.project and PROJECT_NAME.match(doc["project"]["name"])
    assert ID.match(doc["project"]["id"]) and doc["project"]["id"].startswith("prj_")
    for field, value in one.fx.settings.items():
        assert field in doc["settings"], f"C21.7's `settings` lacks `{field}`, which change/settings.json holds"
        assert doc["settings"][field] == value, f"`{field}` is {doc['settings'][field]!r}; change/settings.json says {value!r}"
    assert sorted(doc["clones"], key=lambda c: c["id"]) == sorted(one.fx.clones, key=lambda c: c["id"]), doc["clones"]
    assert all(UTC.match(c["watch_from"]) for c in doc["clones"])
    assert one.settings(doc["project"]["id"]).must_be(200).json["settings"] == doc["settings"]
    other = load(project="cs-returns")
    assert other.fx.project == "cs-returns"
    assert other.settings().must_be(200).json["project"]["name"] == "cs-returns"
    other.settings(one.fx.project).must_be_error(404, "not_found")


def test_other_caps_are_other_folders(load):
    """A folder with no change cap answers C21.1 `refused`, `no_trigger_cap`; the folder as it stands answers `permit`, with the change cap left whole and the tenant's left the smaller of its two caps less the folder's ledger; a change cap below the estimate answers `trigger_cap`; a tenant cap the ledger has nearly used answers `cap`, and a further ledger line of the folder is in what is left."""
    none = load(change_cap=None)
    none.needs(PERMIT)
    assert answered(none.run("caps-none").permit(), "refused")["reason"] == "no_trigger_cap"
    whole = load()
    trigger_left, tenant_left = lefts(whole, "caps-whole")
    assert trigger_left == whole.fx.cap("change") == Decimal("23.00")
    assert tenant_left == whole.fx.tenant_left() == Decimal("196.00"), f"the tenant's left is {tenant_left}: the folder's caps less its ledger is {whole.fx.tenant_left()}"
    small = load(change_cap="0.05")
    refused = answered(small.run("caps-small").permit(), "refused")
    assert refused["reason"] == "trigger_cap" and refused["checked_against"] == "trigger_cap", refused
    tight = load(tenant_cap="5.00", sweep_cap=None, ledger=(("cs-agents-compare-4", "0.50"),))
    assert tight.fx.tenant_left() == Decimal("0.50")
    assert lefts(tight, "caps-tight") == (Decimal("23.00"), Decimal("0.50"))
    over = answered(tight.run("caps-over").permit((("all-before", 51),), price="0.01"), "refused")
    assert over["reason"] == "cap" and over["checked_against"] == "cap", over


def test_nothing_is_kept_between_loads_and_the_folder_is_never_written(load):
    """After a load that registered a run and planted lines for it, the fixture folder holds the files it held, byte for byte, and no other; the same folder loaded again into another scratch folder, and a folder made alike, each answer as a folder never loaded: both lefts whole, the same key answered fresh, and the same gateway run registered anew."""
    first = load()
    first.needs(PERMIT, LEASE, RUNS, END)
    before = snapshot(first.fx.folder)
    assert sorted(before) == sorted(CLIENT_FILES)
    fresh = lefts(first, "kept-fresh")
    r, lease = held_arm(first, "kept", "ca-kept")
    first.backend.plant(gateway_run="ca-kept", cost_usd="3.00")
    r.end(lease["lease"], "all-before").must_be(200)
    assert lefts(first, "kept-after") == (fresh[0] - 3, fresh[1] - 3)
    first.close()
    assert changes(before, snapshot(first.fx.folder)) == [], "the loader, or `plant`, wrote into the fixture folder"
    for again in (load(folder=first.fx.folder), load()):
        assert lefts(again, "kept-fresh") == fresh, "a load holds what an earlier load spent"
        permit = again.run("kept").permit()
        answered(permit, "permit")
        assert permit.header("Idempotent-Replayed") != "true", "a load remembers an earlier load's key"
        held_arm(again, "kept-again", "ca-kept")


def test_plant_writes_one_ledger_line_for_the_gateway_run(load):
    """Each `plant` for a gateway run C21.3 registered takes its `cost_usd` once from the change cap's left and from the tenant's; a `plant` for a gateway run never registered takes it from the tenant's left alone."""
    one = load()
    one.needs(PERMIT, LEASE, RUNS, END)
    trigger_left, tenant_left = lefts(one, "plant-before")
    r, lease = held_arm(one, "plant", "ca-planted")
    one.backend.plant(gateway_run="ca-planted", cost_usd="1.25")
    one.backend.plant(gateway_run="ca-planted", cost_usd="0.50", seconds_ago=5)
    one.backend.plant(gateway_run="ca-never-registered", cost_usd="2.00")
    r.end(lease["lease"], "all-before").must_be(200)
    after = lefts(one, "plant-after")
    assert after[0] == trigger_left - Decimal("1.75"), f"the change cap's left fell by {trigger_left - after[0]}, not by the 1.75 planted for the registered run"
    assert after[1] == tenant_left - Decimal("3.75"), f"the tenant's left fell by {tenant_left - after[1]}, not by the 3.75 planted in all"


def test_plant_is_timed_seconds_ago_and_advance_moves_the_clock(load):
    """With a lease term of one hour, the lease's `expires_at` is one hour after the clock's start, the client's instant; moved past the term, with a line planted 10 minutes before the clock, the lease still holds and a second arm is `busy`; 21 minutes on, the line is 31 minutes old, the lease has lapsed and the second arm is leased."""
    one = load(lease_hours=1)
    one.needs(PERMIT, LEASE, RUNS)
    r, lease = held_arm(one, "timed", "ca-quiet")
    expires = parse_utc(lease["expires_at"])
    assert timedelta(0) <= expires - (one.fx.now + timedelta(hours=1)) <= timedelta(minutes=30), \
        f"the lease expires at {lease['expires_at']}: the clock did not start at {one.fx.now:%Y-%m-%dT%H:%M:%SZ}, or the folder's lease term of 1 hour was not loaded"
    answered(r.lease("all-after"), "busy")
    one.backend.advance(3600 + 60)
    one.backend.plant(gateway_run="ca-quiet", cost_usd="0.10", seconds_ago=600)
    assert answered(r.lease("all-after"), "busy")["held_by"]["kind"] == "lease", "past its term, with a line 10 minutes old, the lease lapsed"
    one.backend.advance(21 * 60)
    answered(r.lease("all-after"), "lease")


def test_restart_serves_the_same_data_at_the_same_address(load):
    """After `restart()` the address and the token are the same, the key that was answered a lease is answered the same lease, and a line planted before the restart still counts."""
    one = load()
    one.needs(PERMIT, LEASE, RUNS, END)
    trigger_left, _ = lefts(one, "restart-before")
    r, lease = held_arm(one, "restart", "ca-restart")
    one.backend.plant(gateway_run="ca-restart", cost_usd="0.75")
    address, token = one.backend.address, one.backend.token
    one.backend.restart()
    assert (one.backend.address, one.backend.token) == (address, token)
    assert answered(r.lease("all-before"), "lease")["lease"] == lease["lease"]
    r.end(lease["lease"], "all-before").must_be(200)
    assert lefts(one, "restart-after")[0] == trigger_left - Decimal("0.75")
    assert same_money(answered(one.run("restart-last").permit(), "permit")["trigger_left_usd"], trigger_left - Decimal("0.75"))


def test_close_stops_the_service_and_leaves_the_scratch_folder(load):
    """After `close()` nothing listens at the backend's address, and the scratch folder and the fixture folder inside it are still there."""
    one = load()
    one.api.get("/contract", token=None).must_be(200)
    parts = urllib.parse.urlsplit(one.backend.address)
    one.close()
    with pytest.raises(OSError):
        socket.create_connection((parts.hostname, parts.port), timeout=2).close()
    assert one.scratch.is_dir() and sorted(snapshot(one.fx.folder)) == sorted(CLIENT_FILES)
