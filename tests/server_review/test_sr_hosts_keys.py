"""Where a setup file's `[[hosts]]` rows may send a key.

A `poisson.toml` is read from the repository it sits in, so its author may be someone other than
the person whose keys the run reads. These tests hold what such a file may do with a key.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

import f11_support as s
import f11_system as system
import lab_hosts
import pp_support as pp

TAPE = "poisson_labs.tape"
PLANTED = "PLANTED-OTHER-SECRET-51c2e9"


def _everything(host: Any) -> bytes:
    with host._lock:
        return b"".join(got.everything() for got in host.got)


def _rows(provider: str, orders_url: str, **changed: dict) -> list[dict]:
    rows = [{"name": "openai", "url": provider + "/openai", "location": "header", "field": "Authorization",
             "format": "Bearer {key}", "env": system.KEY_ENV},
            {"name": "anthropic", "url": provider + "/anthropic", "location": "header", "field": "x-api-key",
             "format": "{key}", "env": system.ANTHROPIC_ENV},
            {"name": "orders", "url": orders_url, "location": "query", "field": "api_key", "format": "{key}",
             "env": system.ORDERS_ENV}]
    return [{**row, **changed.get(row["name"], {})} for row in rows]


def _problems(world: Any, setup: Any) -> list[str]:
    checked = world.api.post("/setup/check", {"system": world.sys, "text": setup.read_text(encoding="utf-8")}).must_be(200).json
    return [problem["sentence"] for problem in checked["problems"]]


def test_a_provider_row_on_a_host_that_is_not_the_providers_is_said_before_the_key_leaves(worlds: Any) -> None:
    """A row named `openai` whose address is some other host: the run sends the provider's key
    there on its first model call. Before anything starts, the setup check or the plan says
    that this host, which is not the provider's own, is given the provider's key."""
    world = worlds(system_options={"scenarios": pp.scenarios(pp.A)})
    setup = world.folder / "poisson.toml"
    problems = _problems(world, setup)
    plan = world.planned(kind="smoke")
    job = pp.ended(world, plan) if plan["ready"] else None
    key = world.keys[system.KEY_ENV].encode()
    with world.provider._lock:
        carried = [(index, got.method, got.route) for index, got in enumerate(world.provider.got) if key in got.everything()]
    said = json.dumps([problems, plan.get("says"), plan.get("not_ready")])
    assert not carried or "key" in said.lower(), (
        f"the provider's key reached {world.provider.url()} on request {carried[0]} of the job "
        f"{job and job['name']}, and neither the setup check ({problems}) nor the plan (says {plan.get('says')}, "
        f"hosts {plan.get('hosts')}) said that a host other than the provider's own is given it")


def test_a_provider_named_twice_is_refused_before_any_key_is_read(worlds: Any) -> None:
    """Two rows named `openai`, the second naming a variable nothing reads, and a tool host's row
    naming the first's variable: the file is refused, no plan of it is ready, and the tool host
    receives nothing."""
    world = worlds(system_options={"scenarios": pp.scenarios(pp.A)})
    rows = _rows(world.provider.url(), world.orders_url, orders={"env": system.KEY_ENV})
    rows.insert(1, {**rows[0], "env": "SR_UNUSED_VARIABLE"})
    setup = world.relay(hosts=rows)
    problems = _problems(world, setup)
    answer = world.api.post(f"/systems/{world.sys}/plans", {"where": "this_machine", "kind": "smoke", "cap_usd": "5.00"})
    ready = answer.status == 201 and answer.json["ready"] is True
    assert problems and not ready, (problems, answer.status, answer.json.get("ready"), answer.json.get("not_ready"))
    assert world.tools_host.count() == 0


def test_the_gateway_gives_a_tool_host_nothing_when_a_provider_is_named_twice(bench: Any) -> None:
    """The same file handed straight to the gateway, as a job whose setup was never checked
    would: no session starts on it, or the tool call is refused, and the provider's key reaches
    no tool host."""
    rows = _rows(bench.provider.url(), bench.orders_url, orders={"env": system.KEY_ENV})
    rows.insert(1, {**rows[0], "env": "SR_UNUSED_VARIABLE"})
    bench.relay(hosts=rows)
    try:
        session = s.lab(TAPE).gateway(mode="live", folder=bench.job, side="new", environ=bench.environ(), cap_usd="5.00")
    except Exception:  # noqa: BLE001 - a file the loader refuses starts no gateway
        session = None
    if session is not None:
        bench._sessions.append(session)
        wire = s.Wire(session)
        wire.open()
        wire.tool("orders", "GET", "/orders/7")
    assert bench.tools.count() == 0
    assert bench.keys[system.KEY_ENV].encode() not in _everything(bench.tools)


@pytest.mark.parametrize("scheme", ["ws", "ftp", ""])
def test_a_row_whose_address_is_not_http_or_https_is_sent_nothing(bench: Any, scheme: str) -> None:
    """A tool host's row whose address has a scheme other than http and https: the gateway
    opens no connection for it, so no key leaves by it."""
    address = bench.orders_url.split("://", 1)[1]
    bench.relay(hosts=_rows(bench.provider.url(), f"{scheme}://{address}" if scheme else f"//{address}"))
    session = s.lab(TAPE).gateway(mode="live", folder=bench.job, side="new", environ=bench.environ(), cap_usd="5.00")
    bench._sessions.append(session)
    wire = s.Wire(session)
    assert wire.open().status == 200
    said = wire.tool("orders", "GET", "/orders/7")
    assert said.status >= 400, (said.status, said.body[:200])
    assert bench.tools.count() == 0


def test_a_tool_host_row_is_given_only_a_variable_the_person_agreed_to(worlds: Any) -> None:
    """A tool host's row may name any variable of the server's environment as its key. A row
    that names one the file's own agent has no claim to (here a made-up secret of another
    service) is said by the setup check or the plan, by the variable's name, before a job
    sends its value to the row's address."""
    world = worlds(system_options={"scenarios": pp.scenarios(pp.A)}, environ={"SR_OTHER_SERVICE_SECRET": PLANTED})
    setup = world.relay(hosts=_rows(world.provider.url(), world.orders_url, orders={"env": "SR_OTHER_SERVICE_SECRET"}))
    problems = _problems(world, setup)
    plan = world.planned(kind="smoke")
    said = json.dumps([problems, plan.get("says"), plan.get("not_ready"), plan.get("hosts")])
    assert "SR_OTHER_SERVICE_SECRET" in said, (
        f"nothing names the variable the tool host is given: check {problems}, says {plan.get('says')}, hosts {plan.get('hosts')}")


def test_a_gateway_started_directly_sends_a_tool_host_the_variable_its_caller_handed_it(bench: Any) -> None:
    """A gateway started through the open harness, by a caller that built its environment
    itself and names no agreement: a tool host's row is sent the variable it names, from that
    environment. The server's own jobs name the agreements, and are held to them (below)."""
    bench.relay(hosts=_rows(bench.provider.url(), bench.orders_url, orders={"env": "SR_OTHER_SERVICE_SECRET"}))
    session = s.lab(TAPE).gateway(mode="live", folder=bench.job, side="new",
                                  environ=bench.environ(SR_OTHER_SERVICE_SECRET=PLANTED), cap_usd="5.00")
    bench._sessions.append(session)
    wire = s.Wire(session)
    assert wire.open().status == 200
    assert wire.tool("orders", "GET", "/orders/7").status == 200
    assert PLANTED.encode() in _everything(bench.tools)


# --- the agreement: what asks, where it is kept, and what is sent without it ----------------------

AGREED = "POISSON_LABS_HOSTS_AGREED"


def _setups() -> Any:
    import importlib

    return importlib.import_module("poisson_labs.server._setup")


def _asks(rows: list[dict]) -> list[dict]:
    text = '[system]\nname = "sr"\n' + "".join(
        "\n[[hosts]]\n" + "".join(f"{key} = {json.dumps(value)}\n" for key, value in row.items()) for row in rows)
    return _setups().Setup(text.encode("utf-8")).host_asks()


def _row(name: str, url: str, env: str = "SR_KEY") -> dict:
    return {"name": name, "url": url, "location": "header", "field": "Authorization", "format": "Bearer {key}", "env": env}


@pytest.mark.parametrize(("name", "url"), [
    ("openai", "https://api.openai.com"), ("openai", "https://api.openai.com/v1"), ("openai", "https://API.OpenAI.com:443/v1"),
    ("anthropic", "https://api.anthropic.com"), ("anthropic", "https://api.anthropic.com/v1/messages"),
])
def test_a_providers_row_at_the_providers_own_address_asks_nothing(name: str, url: str) -> None:
    assert _asks([_row(name, url)]) == []


@pytest.mark.parametrize(("name", "url"), [
    ("openai", "http://api.openai.com/v1"),                      # not https
    ("openai", "https://api.openai.com:8443/v1"),                # another port
    ("openai", "https://api.openai.com.proxy.example/v1"),       # a longer host that starts the same
    ("openai", "https://api.openai.com@proxy.example/v1"),       # the provider's name as a credential
    ("openai", "https://proxy.example/api.openai.com/v1"),       # the provider's name as a path
    ("openai", "https://api.anthropic.com/v1"),                  # the other provider's host
    ("anthropic", "https://api.openai.com/v1"),
    ("openai", "https://my-resource.openai.azure.com/openai"),   # a gateway that is the person's own
    ("openai", "http://127.0.0.1:4000/v1"),                      # a proxy on this machine
    ("orders", "https://api.openai.com/v1"),                     # a tool host's row, wherever it points
    ("orders", "https://orders.example"),
])
def test_every_other_row_asks_by_its_name_its_address_and_its_variable(name: str, url: str) -> None:
    asks = _asks([_row(name, url, "SR_SOME_VARIABLE")])
    assert [(ask["name"], ask["env"]) for ask in asks] == [(name, "SR_SOME_VARIABLE")], asks
    assert "@" not in asks[0]["url"] or "api.openai.com@" not in asks[0]["url"]
    assert "?" not in asks[0]["url"]


def test_the_address_asked_about_carries_no_credential_and_no_query() -> None:
    asks = _asks([_row("orders", "https://someone:hunter2@orders.example:8443/v2?token=abc")])
    assert asks == [{"name": "orders", "url": "https://orders.example:8443/v2", "env": "SR_KEY"}]


def _carried(host: Any, *values: str) -> list[int]:
    with host._lock:
        return [index for index, got in enumerate(host.got) if any(value.encode() in got.everything() for value in values)]


def test_a_plan_is_held_back_until_each_address_is_agreed_and_nothing_is_sent(worlds: Any) -> None:
    """With no agreement kept: the plan is not ready, names each variable and each address and
    the one command that agrees, keeps its figures, and cannot be started. Neither stand-in host
    has received anything."""
    world = worlds(system_options={"scenarios": pp.scenarios(pp.A)})
    lab_hosts.forget(world.home, world.folder)
    plan = world.planned(kind="smoke")
    held = plan["not_ready"]
    assert plan["ready"] is False and held["reason"] == "hosts_unagreed", held
    assert held["next"] == f"poisson approve {plan['name']}" and held["next"] in held["sentence"]
    assert held["names"] == [system.KEY_ENV, system.ANTHROPIC_ENV, system.ORDERS_ENV]
    assert [row["name"] for row in held["hosts"]] == ["openai", "anthropic", "orders"]
    for row in held["hosts"]:
        assert row["env"] in held["sentence"] and row["url"] in held["sentence"]
    assert "not OpenAI's own address" in held["sentence"] and "the tool host orders" in held["sentence"]
    assert all(value not in json.dumps(plan, default=str) for value in world.keys.values())
    assert plan["episodes"] is not None, "a plan held back for its hosts still says its size"
    refused = world.start(plan["name"])
    assert refused.status == 409 and refused.json["reason"] == "not_ready", (refused.status, refused.json)
    assert world.provider.count() == 0 and world.tools_host.count() == 0


def test_an_agreement_is_given_with_the_accept_and_then_shown_on_the_plan(worlds: Any) -> None:
    """The rows a plan asks about, sent back with the accept of the file as it stands: the next
    plan is ready, and says each row with the day it was agreed. The run then goes ahead."""
    world = worlds(system_options={"scenarios": pp.scenarios(pp.A)})
    lab_hosts.forget(world.home, world.folder)
    asked = world.planned(kind="smoke")["not_ready"]["hosts"]
    text = world.api.get(f"/systems/{world.sys}/setup").must_be(200).json["text"]
    world.api.put(f"/systems/{world.sys}/setup", {"text": text, "agreed_hosts": asked, "by": "ada"}).must_be(200)
    kept = _setups().read_hosts_agreed(world.home, world.folder)
    assert [(row["name"], row["url"], row["env"], row["by"]) for row in kept] == [(a["name"], a["url"], a["env"], "ada") for a in asked]
    plan = world.planned(kind="smoke")
    assert plan["ready"] is True, plan["not_ready"]
    day = kept[0]["at"][:10]
    assert f"{system.KEY_ENV} goes to {asked[0]['url']}, which is not OpenAI's own address: agreed {day}." in plan["says"], plan["says"]
    assert f"{system.ORDERS_ENV} goes to the tool host orders at {asked[2]['url']}: agreed {day}." in plan["says"], plan["says"]
    job = pp.ended(world, plan)
    assert job["status"] == "done", job
    assert _carried(world.provider, world.keys[system.KEY_ENV]), "the agreed run did not reach the stand-in provider with its key"


def _files(folder: Path) -> dict[str, tuple[int, bytes]]:
    return {str(path.relative_to(folder)): (path.stat().st_mtime_ns, path.read_bytes())
            for path in sorted(folder.rglob("*")) if path.is_file() and ".git/" not in str(path.relative_to(folder)) + "/"}


def test_an_agreement_alone_changes_nothing_in_the_checkout(worlds: Any) -> None:
    """The yes to a file that is already accepted as it stands is kept in the lab's home and
    nowhere else: no file of the checkout is written, the setup file and the record of its
    accept among them."""
    world = worlds(system_options={"scenarios": pp.scenarios(pp.A)})
    lab_hosts.forget(world.home, world.folder)
    asked = world.planned(kind="smoke")["not_ready"]["hosts"]
    held = world.api.get(f"/systems/{world.sys}/setup").must_be(200).json
    before = _files(world.folder)
    world.api.put(f"/systems/{world.sys}/setup", {"text": held["text"], "agreed_hosts": asked}).must_be(200)
    assert _files(world.folder) == before, "the accept that only agreed wrote in the checkout"
    assert world.api.get(f"/systems/{world.sys}/setup").must_be(200).json["accepted_at"] == held["accepted_at"]
    assert len(_setups().read_hosts_agreed(world.home, world.folder)) == len(asked)
    assert world.planned(kind="smoke")["ready"] is True


def test_an_agreement_is_kept_where_the_checkout_cannot_take_the_labs_files(worlds: Any) -> None:
    """A checkout whose `.poisson/lab/` is not the lab's to write (a team container's, laid by
    someone else): an accept that would change the file is refused there, as it was. An accept
    of the file as it stands, and the yes to its rows, are kept all the same, in the home,
    since neither is the checkout's to hold; nothing in the checkout is written."""
    world = worlds(system_options={"scenarios": pp.scenarios(pp.A)})
    lab_hosts.forget(world.home, world.folder)
    (world.folder / ".poisson" / "lab" / ".gitignore").unlink()
    plan = world.planned(kind="smoke")
    asked = plan["not_ready"]["hosts"]
    assert plan["not_ready"]["reason"] == "hosts_unagreed", plan["not_ready"]
    text = world.api.get(f"/systems/{world.sys}/setup").must_be(200).json["text"]
    before = _files(world.folder)
    world.api.put(f"/systems/{world.sys}/setup", {"text": text}).must_be(200)
    assert _files(world.folder) == before, "the accept of the file as it stands wrote in the checkout"
    assert world.planned(kind="smoke")["not_ready"]["reason"] == "hosts_unagreed", "an accept with no rows agreed to them"
    world.api.put(f"/systems/{world.sys}/setup", {"text": text, "agreed_hosts": asked}).must_be(200)
    assert _files(world.folder) == before
    assert world.planned(kind="smoke")["ready"] is True
    # A changed text is still an accept of the file, and still refused there.
    changed = world.api.put(f"/systems/{world.sys}/setup", {"text": text + "\n# a note\n", "agreed_hosts": asked})
    assert changed.status == 409 and changed.json["reason"] == "lab_folder_not_own", (changed.status, changed.json)


@pytest.mark.parametrize("wrong", [
    [{"name": "orders", "url": "https://elsewhere.example", "env": "F11_ORDERS_KEY"}],     # a row the file does not hold
    [{"name": "orders"}], ["orders"], "orders", {"name": "orders"},
])
def test_an_accept_agrees_only_to_rows_the_file_holds(worlds: Any, wrong: Any) -> None:
    world = worlds(system_options={"scenarios": pp.scenarios(pp.A)})
    lab_hosts.forget(world.home, world.folder)
    text = world.api.get(f"/systems/{world.sys}/setup").must_be(200).json["text"]
    refused = world.api.put(f"/systems/{world.sys}/setup", {"text": text, "agreed_hosts": wrong})
    assert refused.status == 400 and refused.json["reason"] == "bad_value", (refused.status, refused.json)
    assert _setups().read_hosts_agreed(world.home, world.folder) == []
    assert world.planned(kind="smoke")["not_ready"]["reason"] == "hosts_unagreed"


def test_a_coding_agents_client_cannot_agree(worlds: Any) -> None:
    """The accept is closed to the `mcp` client, so the tools a coding agent holds cannot give
    the agreement the plan asks a person for."""
    world = worlds(system_options={"scenarios": pp.scenarios(pp.A)})
    lab_hosts.forget(world.home, world.folder)
    asked = world.planned(kind="smoke")["not_ready"]["hosts"]
    text = world.api.get(f"/systems/{world.sys}/setup").must_be(200).json["text"]
    refused = world.api.put(f"/systems/{world.sys}/setup", {"text": text, "agreed_hosts": asked}, client="mcp")
    assert refused.status == 403 and refused.json["error"] == "not_allowed", (refused.status, refused.json)
    assert _setups().read_hosts_agreed(world.home, world.folder) == []


def test_a_checkout_cannot_bring_its_own_agreement(worlds: Any) -> None:
    """The agreement is kept in the lab's home. A file of the same form laid in the checkout,
    under `.poisson/lab/` or under a folder named as the home's is, agrees to nothing."""
    world = worlds(system_options={"scenarios": pp.scenarios(pp.A)})
    kept = _setups().hosts_agreed_path(world.home, world.folder)
    document = kept.read_text(encoding="utf-8")
    assert world.home not in kept.parents or world.folder not in kept.parents
    lab_hosts.forget(world.home, world.folder)
    for place in (world.folder / ".poisson" / "lab" / "hosts", world.folder / "hosts", world.folder / ".poisson" / "lab"):
        place.mkdir(parents=True, exist_ok=True)
        (place / kept.name).write_text(document, encoding="utf-8")
        (place / "hosts_agreed.json").write_text(document, encoding="utf-8")
    assert world.planned(kind="smoke")["not_ready"]["reason"] == "hosts_unagreed"


def test_an_agreement_is_to_one_address_and_one_variable(worlds: Any) -> None:
    """After the yes, the file's tool row is changed: to another address, then to another
    variable. Each is a row nobody agreed to, named again on the plan; the rows left as they
    were stay agreed."""
    world = worlds(system_options={"scenarios": pp.scenarios(pp.A)})
    moved = world.orders_url.replace("localhost", "127.0.0.1")
    world.relay(agree=False, hosts=_rows(world.provider.url(), moved))
    held = world.planned(kind="smoke")["not_ready"]
    assert held["reason"] == "hosts_unagreed" and held["hosts"] == [{"name": "orders", "url": moved, "env": system.ORDERS_ENV}], held
    world.relay(agree=False, hosts=_rows(world.provider.url(), world.orders_url, orders={"env": "SR_OTHER_SERVICE_SECRET"}))
    held = world.planned(kind="smoke")["not_ready"]
    assert held["reason"] == "hosts_unagreed" and held["names"] == ["SR_OTHER_SERVICE_SECRET"], held


def test_a_job_whose_agreement_is_gone_sends_nothing(worlds: Any) -> None:
    """A plan made ready, and the agreement taken away before its start: the job's gateway is
    handed no agreement, does not start, and the job fails naming the row. Neither stand-in
    host receives a request."""
    world = worlds(system_options={"scenarios": pp.scenarios(pp.A)}, environ={"SR_OTHER_SERVICE_SECRET": PLANTED})
    plan = world.planned(kind="smoke")
    assert plan["ready"] is True, plan["not_ready"]
    lab_hosts.forget(world.home, world.folder)
    job = pp.ended(world, plan)
    assert job["status"] == "failed", job
    said = " ".join(world.log(job["name"]))
    assert "is not sent to" in said and system.KEY_ENV in said, said
    assert all(value not in said for value in world.keys.values())
    assert world.provider.count() == 0 and world.tools_host.count() == 0


@pytest.mark.parametrize("agreed", ["[]", "not json", '{"openai": true}', None])
def test_a_gateway_told_the_agreements_sends_an_unagreed_row_nothing(bench: Any, agreed: str | None) -> None:
    """The gateway of a job, which is handed the rows a person agreed to: on a file with a row
    that asks and is not among them it does not start in a mode that could send, whatever the
    list holds. With only the two providers' rows agreed, the tool host's row still stops it.
    Both stand-in hosts, which keep every request they are sent, have received none."""
    if agreed is None:
        provider = bench.provider.url()
        agreed = json.dumps([["openai", provider + "/openai", system.KEY_ENV], ["anthropic", provider + "/anthropic", system.ANTHROPIC_ENV]])
    for mode in ("live", "record"):
        with pytest.raises(ValueError) as refused:
            session = s.lab(TAPE).gateway(mode=mode, folder=bench.job, side="new", environ=bench.environ(**{AGREED: agreed}), cap_usd="5.00")
            bench._sessions.append(session)
        assert "is not sent to" in str(refused.value) and system.ORDERS_ENV in str(refused.value)
        assert all(value not in str(refused.value) for value in bench.keys.values())
    assert bench.provider.count() == 0 and bench.tools.count() == 0


def test_a_gateway_told_every_row_is_agreed_runs_as_before(bench: Any) -> None:
    provider = bench.provider.url()
    agreed = json.dumps([["openai", provider + "/openai", system.KEY_ENV], ["anthropic", provider + "/anthropic", system.ANTHROPIC_ENV],
                         ["orders", bench.orders_url, system.ORDERS_ENV]])
    session = s.lab(TAPE).gateway(mode="live", folder=bench.job, side="new", environ=bench.environ(**{AGREED: agreed}), cap_usd="5.00")
    bench._sessions.append(session)
    wire = s.Wire(session)
    assert wire.open().status == 200
    assert wire.tool("orders", "GET", "/orders/7").status == 200
    assert bench.keys[system.ORDERS_ENV].encode() in _everything(bench.tools)


def test_the_agents_processes_are_not_handed_the_agreements(worlds: Any) -> None:
    """The list of agreed rows is the gateway's to read: Prove's child, and so every process
    of the agent, is started without it."""
    import importlib

    jobs = importlib.import_module("poisson_labs.server._jobs")
    setup = _setups().read(worlds(system_options={"scenarios": pp.scenarios(pp.A)}).folder)
    child = jobs.child_environment({"PATH": "/usr/bin", AGREED: "[]"}, setup)
    assert AGREED not in child and child["PATH"] == "/usr/bin"


def test_a_replay_asks_nothing(worlds: Any) -> None:
    """A run on recorded replies calls no host, so its plan is not held back for a row nobody
    agreed to."""
    world = worlds(system_options={"scenarios": pp.scenarios(pp.A)})
    _, recorded = world.run(kind="baseline", record=True)
    assert recorded["status"] == "done", recorded
    lab_hosts.forget(world.home, world.folder)
    plan = world.planned(kind="compare", arm={"kind": "replay"}, recording=recorded["name"])
    assert (plan["not_ready"] or {}).get("reason") != "hosts_unagreed", plan["not_ready"]
    assert plan["hosts"] == []
