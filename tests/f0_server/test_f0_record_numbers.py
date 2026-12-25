"""Every number the server writes is a JSON number, or `null` where there is none.

Prove's reader hands a run's rows over as a table, and a table holds an empty number as `NaN`: a
conversation that ended with no outcome has no `t` and no `horizon`. The rows here are written and
read by the installed Prove, not by the stand-in, which gives `None` for an empty number.
"""

from __future__ import annotations

import importlib
import json
import math
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

import f0_planted as planted
from f0_support import Lab, q
from test_f0_record_names import run_part

#: What a fault of the machine and a timeout leave on a stored row.
NO_OUTCOME = ("TimeoutError: 60 s", "ConnectionError: the machine went away")


def strict(raw: bytes) -> Any:
    """The document, read as a reader that takes JSON and nothing else reads it."""
    def refuse(word: str) -> None:
        raise AssertionError(f"{word} is no JSON number")

    return json.loads(raw, parse_constant=refuse)


def stored_by_prove(store: Any, root: Path, run: str, rows: list[dict[str, Any]]) -> None:
    """Write these rows as a run of Prove's own store."""
    made = store.Store(root)
    made.create_run(store.RunManifest(run_id=run, target_id="desk", t_unit="turns", run_salt="s", axis_types={"scenario": "categorical"},
                                      backend="local", environment={}))
    made.append(run, [store.EpisodeRecord(
        run_id=run, config_hash=row["config_hash"], config=row["config"], seed=row["seed"], replicate_index=row["replicate_index"],
        outcome=row["outcome"], t=row["t"], horizon=row["horizon"], confidence=None, meta=row["meta"] or {}, error=row["error"],
        wall_time=0.1, backend_meta={}) for row in rows])


@pytest.fixture
def prove_store() -> Any:
    """The installed Prove's own store, taken before any lab puts the stand-in in its place."""
    store = importlib.import_module("poisson_prove.store")
    assert not getattr(importlib.import_module("poisson_prove"), "STAND_IN", False), "this is the stand-in"
    return store


def a_run(ended: tuple[str | None, ...]) -> list[dict[str, Any]]:
    """One row for each: `None` is a conversation that settled, a text the error it ended with."""
    return [{"config_hash": "0299c1d35f8b504b", "config": {"scenario": "refund"}, "seed": 7 + index, "replicate_index": index,
             "outcome": "resolved" if error is None else None, "t": 3.0 if error is None else None,
             "horizon": 12.0 if error is None else None, "error": error, "meta": {}} for index, error in enumerate(ended)]


@pytest.mark.parametrize("ended", [(None, *NO_OUTCOME), NO_OUTCOME], ids=["one of them settled", "none of them settled"])
def test_a_conversation_with_no_outcome_has_no_t_and_no_horizon(prove_store: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
                                                                ended: tuple[str | None, ...]) -> None:
    from poisson_labs.server import _wire as wire

    stored_by_prove(prove_store, tmp_path, "run-1", a_run(ended))
    stored = prove_store.Store(tmp_path).read("run-1", trace="full").to_dict("records")
    assert any(isinstance(row["t"], float) and math.isnan(row["t"]) for row in stored), "Prove's reader gives no NaN here"
    part = run_part(monkeypatch, tmp_path, stored)
    held = [(row["outcome"], row["t"], row["horizon"]) for row in part["rows"]]
    assert held == [("resolved", 3.0, 12.0) if error is None else (None, None, None) for error in ended]
    assert [(type(row["seed"]), type(row["replicate_index"])) for row in part["rows"]] == [(int, int)] * len(ended)
    assert strict(wire.dumps(part).encode())["rows"][-1]["t"] is None


def test_every_call_that_serves_a_runs_rows_is_json(prove_store: Any, labs: Any, tmp_path: Path) -> None:
    """Two of the comparison's conversations have no outcome, and both its runs are read by Prove's own
    reader: each call that reads a row answers JSON, and the record says `null` for both numbers."""
    lab: Lab = labs()
    for run in planted.RUNS:
        rows = lab.stored(run)
        for row, error in zip(rows, NO_OUTCOME, strict=False):
            row.update(outcome=None, t=None, horizon=None, error=error)
        for row in rows[2:]:
            row.update(error=None if row["outcome"] is not None else row["error"] or NO_OUTCOME[0])
            if row["outcome"] is None:
                row.update(t=None, horizon=None)
        stored_by_prove(prove_store, tmp_path / "kept", run, rows)
    real, stand_in = prove_store.Store(tmp_path / "kept"), lab.backend.reader.Store
    asked: list[str] = []

    class Reader:
        def __init__(self, root: Any) -> None:
            self.root = root

        def read(self, run: str, **options: Any) -> Any:
            asked.append(run)
            return real.read(run, **options) if run in planted.RUNS else stand_in(self.root).read(run, **options)

    lab.backend.reader.Store = Reader
    try:
        lab.backend.restart()
        after, before, made = (q(lab.swap[side]) for side in ("after", "before", "name"))
        paths = [f"/results/{one}/preview" for one in (made, before, after)]
        paths += [f"/runs/{after}", f"/runs/{after}/rows", f"/runs/{after}/where", f"/systems/{lab.s}/runs", f"/systems/{lab.s}/map",
                  f"/comparisons/{made}", f"/systems/{lab.s}/comparisons"]
        listed = lab.rows(lab.swap["after"])
        paths += [f"/runs/{after}/rows/{q(listed[0]['id'])}", f"/runs/{after}/rows/{q(listed[-1]['id'])}"]
        for path in paths:
            strict(lab.api.get(path).must_be(200).raw)
        strict(lab.api.get(f"/runs/{after}/rows/{q(listed[0]['id'])}/content", headers={"X-Poisson-Content": "yes"}).must_be(200).raw)
        for path in paths[:3]:
            rows = [row for run in strict(lab.api.get(path).raw)["runs"] for row in run["rows"]]
            ended = [row for row in rows if row["outcome"] is None]
            assert ended and all(row["t"] is None and row["horizon"] is None for row in ended)
            assert all(isinstance(row["t"], (int, float)) for row in rows if row["outcome"] is not None)
        assert set(planted.RUNS) <= set(asked), "Prove's own reader was not asked"
    finally:
        lab.backend.reader.Store = stand_in


@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf, Decimal("NaN"), Decimal("Infinity"), Decimal("-Infinity")])
def test_the_writer_prints_null_for_a_number_that_is_none(value: Any) -> None:
    from poisson_labs.server import _wire as wire

    assert wire.dumps({"a": value, "b": [value, 1.5]}) == '{"a": null, "b": [null, 1.5]}'
    assert strict(wire.pretty({"a": value, "b": [value, 1.5]}).encode()) == {"a": None, "b": [None, 1.5]}


def test_a_tools_document_with_such_a_number_is_served_as_null_and_its_other_numbers_as_printed() -> None:
    from poisson_labs.server import _wire as wire

    printed = '{"hr": NaN, "upper": Infinity, "lower": -Infinity, "p": 0.050, "n": 1e3, "said": "NaN"}'
    assert wire.dumps(wire.loads_exact(printed)) == '{"hr": null, "upper": null, "lower": null, "p": 0.050, "n": 1e3, "said": "NaN"}'


def test_an_axis_value_and_a_sweep_that_hold_no_number_are_null(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """A setup file may write `inf` and `nan`: TOML has both."""
    from poisson_labs.server import _result as results
    from poisson_labs.server import _setup as setups
    from test_f0_record_names import SETUP

    row = {**a_run((None,))[0], "config": {"scenario": "refund", "wait": math.inf}}
    text = SETUP + b'[sweep]\nt_unit = "turns"\nhorizon = inf\n[axes.wait]\ntype = "continuous"\nvalues = [1, inf]\n'
    assert run_part(monkeypatch, tmp_path, [row], text)["rows"][0]["config"] == {"scenario": "refund", "wait": None}
    held = setups.Setup(text)
    assert results.setup_part(held, results.Names(held))["sweep"]["horizon"] is None


def test_a_request_that_holds_no_number_where_one_belongs_is_not_read_as_an_empty_one(lab: Lab) -> None:
    """A cap sent as `NaN` is refused as a cap, as any other wrong value is. It is not a request with no cap."""
    from poisson_labs.server import _wire as wire

    assert math.isnan(wire.plain(wire.loads_exact('{"cap_usd": NaN}'))["cap_usd"])
    assert wire.plain(wire.loads_exact('{"a": [1, 2.50, -Infinity, "x", null, true]}')) == {"a": [1, 2.5, -math.inf, "x", None, True]}
    lab.api.post(f"/systems/{lab.s}/plans", {"kind": "baseline", "cap_usd": math.nan}).must_be_error(400, "bad_request", "cap_usd")
