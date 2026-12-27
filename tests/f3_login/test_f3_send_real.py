"""Sending what the lab's own local server serves, and that the stand-in for it answers as it does."""

from __future__ import annotations

import json
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import f3_lab
import f3_lines as lines
import pytest
from f3_support import Box, StandIn

from f3_real import Real, ran

import f0_planted as planted  # isort: skip

USER, PASSWORD, KEY, MARK = "zquser", "zqpass", "zqkey", "zqmark"
#: An address with a marked user name, password, key and fragment, and what a record holds of it.
ADDRESS, LEFT = f"https://{USER}:{PASSWORD}@tools.example/v1/refund?key={KEY}#{MARK}", "https://tools.example/v1/refund"
TOOL = "zq_cancel_flight"


@pytest.fixture
def real(box: Box) -> Iterator[Real]:
    made = Real(box)
    try:
        yield made
    finally:
        made.lab.close()


def a_hunts_rows(real: Real, before: set[str]) -> None:
    """The run just made, as a hunt under keyed names leaves one: its rows' cells named by a condition,
    rows with no outcome among them, and an address with what is secret in it as its case and its model."""
    from test_f0_record_names import hunted

    (made,) = [folder.name for folder in real.lab.tools.store.iterdir() if folder.name not in before and (folder / "rows.jsonl").is_file()]

    def change(index: int, row: dict[str, Any]) -> None:
        held = hunted(ADDRESS, None, TOOL)
        row.update(config={"case": ADDRESS, "condition": f"tool:{TOOL}#{index}=lost_reply"}, seed=1995755379 + index)
        row["meta"] = {**(row["meta"] or {}), **held["meta"], "lab": {"mode": "live", "model": ADDRESS, "pinned_date": "2026-11-01"}}
        if index % 2:
            row.update(outcome=None, t=None, horizon=None, error="TimeoutError: 60 s")

    planted.edit_rows(real.lab, made, change)
    real.lab.backend.restart()
    real.found()


def test_f3_28_a_record_as_the_local_server_writes_it_today_is_sent_byte_for_byte(box: Box, cloud: StandIn, real: Real) -> None:
    """One record that holds each of the newer forms: `t` and `horizon` are null where a conversation has
    no outcome, a hunt's row under keyed names has a keyed id and no seed, and an address is written
    without what may be secret in it."""
    planted.keyed(real.lab)
    real.turned_on(cloud)
    before = {folder.name for folder in real.lab.tools.store.iterdir()}
    name = ran(real)
    a_hunts_rows(real, before)
    raw = real.record(name)
    held = json.loads(raw)
    rows = held["runs"][0]["rows"]
    assert held["tool_names"] == "keyed" and any(row["t"] is None and row["horizon"] is None for row in rows) and any(row["t"] is not None for row in rows)
    assert all(row["seed"] is None for row in rows) and len({row["row"] for row in rows}) == len(rows)
    assert not any(word.encode() in raw for word in (USER, PASSWORD, KEY, MARK, TOOL, "1995755379"))
    said = real.typed("cloud", "send", "now")
    assert said.out == lines.sent(name)
    (sent,) = cloud.received("C1")
    assert sent.raw == raw and cloud.unsaid == [] and list(cloud.records().values()) == [raw]


def test_f3_28_an_address_in_clear_names_is_sent_as_the_record_holds_it(box: Box, cloud: StandIn, real: Real) -> None:
    real.turned_on(cloud)
    before = {folder.name for folder in real.lab.tools.store.iterdir()}
    name = ran(real)
    a_hunts_rows(real, before)
    raw = real.record(name)
    assert LEFT.encode() in raw and not any(word.encode() in raw for word in (USER, PASSWORD, KEY, MARK))
    assert real.typed("cloud", "send", name).out == lines.sent(name)
    assert cloud.received("C1")[0].raw == raw


def test_f3_51_f3_32_the_real_servers_jobs_are_taken_by_the_same_rules(box: Box, cloud: StandIn, real: Real) -> None:
    earlier = ran(real, "smoke")
    box.clock.advance(5)
    cloud.project(real.id, real.name, send=True)
    box.signed_in(cloud, cwd=real.lab.folder, env=real.env)
    box.clock.advance(5)
    assert real.typed("cloud", "send", "on", typed=("n\n",)).code == 0
    box.clock.advance(5)
    since = ran(real)
    assert real.job(earlier)["record"]["id"] and real.typed("cloud", "send", "now").out == lines.sent(since)
    assert real.typed("cloud", "send", "off").code == 0
    box.clock.advance(5)
    off = ran(real, "smoke")
    assert real.job(off)["record"]["send"] is False
    assert real.typed("cloud", "send", "on", typed=("n\n",)).code == 0
    box.clock.advance(5)
    assert "Nothing is waiting" in real.typed("cloud", "send", "now").out
    assert [one.json["name"] for one in cloud.received("C1")] == [since]


def test_f3_25_the_real_server_keeps_the_persons_line(box: Box, cloud: StandIn, real: Real) -> None:
    file = real.lab.folder / ".poisson" / "lab" / "consent.jsonl"
    before = file.read_text(encoding="utf-8").splitlines() if file.exists() else []
    real.turned_on(cloud)
    added = [json.loads(line) for line in file.read_text(encoding="utf-8").splitlines()[len(before):]]
    assert [(line["switch"], line["value"]) for line in added] == [("send", True)] and "by" in added[0]


# --- the stand-in for it -----------------------------------------------------------------------------------------------


def shape(value: Any) -> Any:
    """The keys of a document and the kind of each value, `None` standing for any."""
    if isinstance(value, dict):
        return {key: shape(inner) for key, inner in value.items()}
    return type(value).__name__


def alike(ours: Any, theirs: Any, at: str = "") -> list[str]:
    if isinstance(ours, dict) and isinstance(theirs, dict):
        return [f"{at}.{key}" for key in ours.keys() - theirs.keys()] + [
            one for key in ours.keys() & theirs.keys() for one in alike(ours[key], theirs[key], f"{at}.{key}")]
    return [] if ours is None or theirs is None or type(ours) is type(theirs) else [f"{at}: {type(ours).__name__}, not {type(theirs).__name__}"]


def test_the_stand_in_for_the_local_server_answers_as_it_does(tmp_path: Path, box: Box, real: Real) -> None:
    """Every key the stand-in writes is one the real server writes, with a value of its kind."""
    other = Box(tmp_path / "another")
    try:
        stand = other.lab()
        stand.made(lines.RESULT)
        name = ran(real)
        theirs = real.lab.api
        ours = f3_lab.client(stand)
        for path, real_path in {
            "/health": "/health", "/systems/cs-agents/send": f"/systems/{real.lab.s}/send", f"/jobs/{lines.RESULT}": f"/jobs/{name}",
            "/systems/cs-agents/setup": f"/systems/{real.lab.s}/setup",
            "/results/no-such/preview?system=cs-agents": f"/results/no-such/preview?system={real.lab.s}",
            "/jobs?system=no-such": "/jobs?system=no-such", "/jobs?system=cs-agents&limit=201": f"/jobs?system={real.lab.s}&limit=201",
            "/jobs/no-such": "/jobs/no-such",
        }.items():
            status, held = ours("GET", path)
            answer = theirs.get(real_path)
            assert (status, alike(held, answer.json)) == (answer.status, []), path
        listed, real_listed = ours("GET", "/jobs?system=cs-agents")[1], theirs.get(f"/jobs?system={real.lab.s}").json
        assert alike(listed, real_listed) == [] and alike(listed["items"][0], next(one for one in real_listed["items"] if one["name"] == name)) == []
        assert set(json.loads(real.record(name))) == set(json.loads(stand.record(lines.RESULT))), "a record's own keys"
        body = {"send": True, "tool_names": "clear", "key_env": None}
        assert alike(ours("PUT", "/systems/cs-agents/send", body)[1], theirs.put(f"/systems/{real.lab.s}/send", body).must_be(200).json) == []
        real_line = (real.lab.folder / ".poisson" / "lab" / "consent.jsonl").read_text(encoding="utf-8").splitlines()[-1]
        assert alike(stand.consent()[-1], json.loads(real_line)) == []
    finally:
        other.close()
