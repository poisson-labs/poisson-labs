"""What the wording call writes and whom it calls, beside what the server's modules say of
themselves: the files the server keeps, the connections it opens, the log it keeps, and what a
call that reads may write."""

from __future__ import annotations

import importlib
import importlib.util
import stat
import sys
from pathlib import Path
from typing import Any

import pytest

_PATH = Path(__file__).resolve().parents[1] / "money_paths" / "test_mp_wording.py"
_SPEC = importlib.util.spec_from_file_location("sr_mp_wording", _PATH)
mp = importlib.util.module_from_spec(_SPEC)
sys.modules["sr_mp_wording"] = mp
_SPEC.loader.exec_module(mp)
provider, labs = mp.provider, mp.labs


def kinds_in(home: Path) -> set[str]:
    return {path.name for path in home.iterdir()}


def test_what_an_asked_wording_leaves_is_what_the_server_says_it_keeps(labs: Any, provider: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """One wording asked for and kept, and one that fails: each thing the call left in the lab's
    home, and the call it made, is one the server's own description allows."""
    lab = labs(mp.url_of(provider))
    before = kinds_in(lab.home)
    names = mp.read_comparisons(lab)
    mp.ask_o41(lab.api, names[0], ask=True).must_be(200)
    sent = mp.calls(provider)
    chooser = importlib.import_module("poisson_labs.model._lab")
    real = chooser.choose

    def refusing(**kw: Any) -> Any:
        model = real(**kw)
        monkeypatch.setattr(type(model), "word", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("the provider refused")), raising=False)
        return model

    importlib.import_module("poisson_labs.model").choose = refusing
    mp.ask_o41(lab.api, names[1], ask=True).must_be(200)
    new = sorted(kinds_in(lab.home) - before)
    server = importlib.import_module("poisson_labs.server")
    files = importlib.import_module("poisson_labs.server._files")
    calls = importlib.import_module("poisson_labs.server._calls")
    said = " ".join((server.__doc__ or "").split()), " ".join((files.__doc__ or "").split()), " ".join((calls.__doc__ or "").split())
    against = []
    if "wording" in new and "No others" in said[1] and "wording" not in said[1]:
        against.append("`wording/` is kept, and the files module lists its kinds and says `No others`")
    if "server.log" in new and "server.log" not in said[1]:
        against.append("`server.log` is kept, and the files module names no log")
    if sent and "opens no connection to anywhere" in said[0]:
        against.append(f"{sent} request(s) went to the wording model, and the server says it `opens no connection to anywhere`")
    if new and "A call that reads writes nothing" in said[2] and "wording" not in said[2]:
        against.append("the wording call is a read, and the calls module says a read writes nothing but one")
    assert against == [], f"the call left {new} in the lab's home; " + "; ".join(against)


def test_a_kept_wording_is_the_persons_own_to_read(labs: Any, provider: Any) -> None:
    """What holds today: the kept wording is a file only its owner reads, in a folder only its
    owner opens, and no half-written file is left beside it."""
    lab = labs(mp.url_of(provider))
    mp.ask_o41(lab.api, lab.swap["name"], ask=True).must_be(200)
    folder = lab.home / "wording"
    kept = list(folder.iterdir())
    assert len(kept) == 1 and kept[0].suffix == ".json", [p.name for p in kept]
    assert stat.S_IMODE(kept[0].stat().st_mode) == 0o600 and stat.S_IMODE(folder.stat().st_mode) == 0o700


def test_the_pull_request_checks_client_can_ask_and_so_spend(labs: Any, provider: Any) -> None:
    """What holds today, written down for the ruling it needs: the `action` client, which
    starts runs only under a month's cap, may ask for a wording, which calls the API model
    once with no cap of its own."""
    lab = labs(mp.url_of(provider))
    reply = mp.ask_o41(lab.api.with_(client="action"), lab.swap["name"], ask=True)
    assert (reply.status, mp.calls(provider)) == (200, 1), (reply.status, mp.calls(provider))
