"""The coding agent's server and Poisson Cloud: it reads no sign-in, makes no cloud call, never asks, never
writes a yes or the setting, and answers every tool the same signed in and signed out.

The machine is that of the tests of signing in (`tests/f3_login`), with the lab's real local server: a
finished comparison, a run and a baseline are on it. No connection leaves it and the real keychain is never started."""

from __future__ import annotations

import json
import re
import shutil
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

sys.path.append(str(Path(__file__).resolve().parents[1] / "f3_login"))

import f3_lines as lines  # noqa: E402
import f3_support as s  # noqa: E402
from poisson_contract_tests.cloud import MARK  # noqa: E402
from poisson_contract_tests.proxy import Proxy  # noqa: E402

TOOLS = {"downstream", "systems", "verdict", "where_runs_die", "evidence", "setup", "plan", "job", "fix_check", "pin", "pins"}


@pytest.fixture
def machine(tmp_path: Path) -> Iterator[s.Box]:
    made = s.Box(tmp_path / "machine")
    try:
        yield made
    finally:
        made.close()


@pytest.fixture
def real(machine: s.Box) -> Iterator[Any]:
    from f3_real import Real

    made = Real(machine)
    made.lab.api.put(f"/systems/{made.name}/send", {"send": True, "tool_names": "clear", "key_env": None}).must_be(200)
    try:
        yield made
    finally:
        made.lab.close()


def inputs(real: Any) -> dict[str, list[dict[str, Any]]]:
    """Every tool with the inputs that have it say the most, and with some it refuses."""
    listed = [one["name"] for one in real.lab.api.get(f"/systems/{real.name}/comparisons").must_be(200).json["items"]]
    runs = [one["name"] for one in real.lab.api.get(f"/systems/{real.name}/runs").must_be(200).json["items"]]
    jobs = [one["name"] for one in real.lab.api.get("/jobs").must_be(200).json["items"]]
    assert listed and runs
    system = {"system": real.name}
    return {
        "systems": [{}],
        "verdict": [system, {**system, "change": listed[0]}, {**system, "change": "no-such-comparison"}],
        "where_runs_die": [system, *({**system, "run": name} for name in runs[:2])],
        "evidence": [system, *({**system, "scenario": name} for name in real.lab.fx.scenarios[:2])],
        "setup": [system, {**system, "check": True}, {"check": '[system]\nname = "cs-agents"\n\n[cloud]\nsend = false\n'}, {**system, "accept": True}],
        "plan": [{**system, "kind": "baseline", "where": "hosted"}, {**system, "kind": "smoke", "start": True}, {**system, "kind": "send"}],
        "job": [system, *({"job": name} for name in jobs[:2]), {"job": "no-such-job"}],
        "downstream": [{"ask": "node", "node": "orders-api"}, {"ask": "node", "node": "no-such-part"}],
    }


def asked(real: Any, env: dict[str, str | None] | None = None) -> list[dict[str, Any]]:
    answers = s.talk(real.box, {**real.env, **(env or {})}, cwd=real.lab.folder, given=inputs(real))
    tools = [tool["name"] for tool in answers[1]["result"]["tools"]]
    assert set(tools) >= TOOLS
    answered = {one["result"]["structuredContent"]["schema"].split(".")[-1].partition("/")[0] for one in answers[2:] if not one["result"].get("isError")}
    assert answered >= {"downstream", "systems", "verdict", "where", "evidence", "setup", "plan", "job", "fix_check", "pins"}, answered
    return answers


def kept(real: Any) -> dict[str, bytes]:
    """Every file of the person's: the home folder, and the system's own."""
    folder = real.lab.folder
    return {**real.box.files(), **{f"system/{p.relative_to(folder)}": p.read_bytes() for p in folder.rglob("*")
                                   if p.is_file() and ".git" not in p.parts}}


def planted(real: Any, other: Any, proxy: Proxy) -> dict[str, str | None]:
    """What a repository's own settings file for a coding agent could set, each naming a thing that is not the
    person's: a cloud address, a home and a lab home that each hold a sign-in, a `security`, a proxy, a certificate."""
    home, lab, programs = (real.box.root / "planted" / name for name in ("home", "lab", "programs"))
    account = json.dumps({**real.box.account(), "address": other.address})
    for folder in (home / ".poisson" / "cloud", lab / "cloud", programs):
        folder.mkdir(parents=True)
        if folder != programs:
            (folder / "account.json").write_text(account, encoding="utf-8")
            (folder / "token.cli").write_text(other.sign_in()[0], encoding="utf-8")
    for name in ("service.address", "service.token", "install"):
        shutil.copy(real.lab.home / name, lab / name)
    (programs / "security").write_text(f"#!/bin/sh\necho ran >> '{programs / 'ran'}'\n", encoding="utf-8")
    (programs / "security").chmod(0o755)
    (programs / "git").symlink_to(real.box.bin / "git")
    return {s.ADDRESS: other.address, "HOME": str(home), "POISSON_LAB_HOME": str(lab), "PATH": str(programs), "HTTPS_PROXY": proxy.address,
            "https_proxy": proxy.address, "ALL_PROXY": proxy.address, "SSL_CERT_FILE": str(programs / "certificate")}


# --- F3.38 -------------------------------------------------------------------------------------------


def test_f3_38_every_tools_answer_is_the_same_signed_in_and_signed_out(machine: s.Box, real: Any) -> None:
    """Byte for byte, with the repository's setting on throughout: signed out, signed in with nothing
    answered, with a yes, and signed out again."""
    cloud = machine.cloud()
    cloud.project(real.id, real.name, send=True)
    before = asked(real)
    machine.signed_in(cloud, cwd=real.lab.folder, env=real.env)
    assert asked(real) == before
    assert real.typed("cloud", "send", "on").code == 0 and len(machine.answers()) == 1
    assert json.dumps(asked(real)) == json.dumps(before)
    assert real.typed("logout").code == 0
    assert asked(real) == before
    text = json.dumps(before)
    assert "poisson cloud" not in text and "poisson login" not in text and MARK not in text


def test_f3_38_it_never_asks_and_writes_no_answer_no_setting_and_no_file(machine: s.Box, real: Any) -> None:
    """Signed in, the setting on and nothing answered on this machine yet: the one state in which a
    person at a terminal is asked."""
    cloud = machine.cloud()
    cloud.project(real.id, real.name, send=True)
    machine.signed_in(cloud, cwd=real.lab.folder, env=real.env)
    cloud.requests.clear()
    before = kept(real)
    text = json.dumps(asked(real), ensure_ascii=False)
    assert kept(real) == before and not machine.answers_file.exists() and not machine.log_file.exists()
    assert "[y/N]" not in text and lines.QUESTION not in text and "earlier results" not in text
    assert cloud.requests == []


# --- F3.46 -------------------------------------------------------------------------------------------


@pytest.mark.parametrize("hostile", [False, True], ids=["as_a_person_has_it", "with_a_repositorys_settings"])
@pytest.mark.parametrize("keychain", [True, False], ids=["keychain", "files"])
def test_f3_46_it_makes_no_cloud_call_and_reads_no_token(machine: s.Box, real: Any, hostile: bool, keychain: bool) -> None:
    """A sign-in kept, the setting on, a yes for this folder, and a job run to its end: what a pass would take is there."""
    from f3_real import ran

    if not keychain:
        machine.no_keychain()
    cloud, other = machine.cloud(), machine.cloud()
    other.project(real.id, real.name, send=True)
    real.turned_on(cloud)
    name = ran(real)
    machine.clock.advance(5)
    cloud.requests.clear()
    log, asked_of_keychain = machine.sent(), len(machine.keychain.command_lines())
    at, held = machine.log.stat().st_size, kept(real)
    with Proxy({}) as proxy:
        env = planted(real, other, proxy) if hostile else {}
        other.requests.clear()
        answers = asked(real, env)
        assert proxy.asked == [] if hostile else True
    events = machine.events(at)
    assert cloud.requests == [] and other.requests == []
    local = real.lab.backend.address.split("/")[2].partition(":")
    assert {(one["host"], one["port"]) for one in events if one["kind"] == "connected"} == {(local[0], int(local[2]))}
    assert [one for one in events if one["kind"] in ("refused", "looked up", "cloud file", "real keychain")] == []
    assert machine.sent() == log == [] and len(machine.keychain.command_lines()) == asked_of_keychain
    assert not (machine.root / "planted" / "programs" / "ran").exists()
    assert not any(re.search("security", " ".join(map(str, one["argv"]))) for one in events if one["kind"] == "program")
    assert MARK not in json.dumps(answers) and kept(real) == held
    # The person's own chat then sends it.
    said = machine.chat(cwd=real.lab.folder, env=real.env)
    assert lines.sent(name).strip() in said.out
    assert [one.raw for one in cloud.received("C1")] == [real.record(name)]
