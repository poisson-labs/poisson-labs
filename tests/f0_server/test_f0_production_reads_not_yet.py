"""Reading production traces is not in this version, and every way in says so in one line.

The server holds the calls that read a team's production traces and pick a conversation from
them (`POST` and `GET /systems/{system}/production`, `GET /production/{read}`,
`POST /production/{read}/cases`, `GET /production-cases/{case}`). They are not part of this
release. Until they are:

- `GET /contract` lists each of the five as not served;
- each path answers 404 `not_in_this_version` with the one sentence below, with a token or
  without, and starts no job, starts no Trace command and writes nothing;
- the chat's `/production` answers the same sentence.

The code behind the calls is kept: with the one switch on, the five are served as before.
"""

from __future__ import annotations

from typing import Any

import pytest

from f0_support import Lab

SENTENCE = "Reading production traces is not available yet."
IDS = ("O55", "O56", "O57", "O58", "O59")


def _asks(lab: Lab) -> list[tuple[str, str, Any]]:
    return [
        ("POST", f"/systems/{lab.s}/production", {"reader": "langfuse", "paths": ["export.jsonl"], "flags": []}),
        ("GET", f"/systems/{lab.s}/production", None),
        ("GET", "/production/prd_made_up", None),
        ("POST", "/production/prd_made_up/cases", {"conversation": "c1"}),
        ("GET", "/production-cases/case_made_up", None),
    ]


def _served(lab: Lab) -> dict[str, bool]:
    listed = lab.api.get("/contract", token=None).must_be(200).json["calls"]
    return {call["id"]: call["served"] for call in listed if call["id"] in IDS}


def test_the_contract_lists_the_five_production_calls_as_not_served(lab: Lab) -> None:
    assert _served(lab) == dict.fromkeys(IDS, False)


def test_each_production_path_answers_the_one_sentence_and_starts_nothing(lab: Lab, monkeypatch: pytest.MonkeyPatch) -> None:
    import subprocess

    started: list[Any] = []
    real = subprocess.Popen

    class Noted(real):  # type: ignore[misc, valid-type]
        def __init__(self, args: Any, *more: Any, **kw: Any) -> None:
            started.append(args)
            super().__init__(args, *more, **kw)

    monkeypatch.setattr(subprocess, "Popen", Noted)
    jobs_before = lab.api.get("/jobs").must_be(200).json
    for token in (lab.backend.token, None):
        for method, path, body in _asks(lab):
            reply = lab.api.get(path, token=token) if method == "GET" else lab.api.post(path, body, token=token)
            reply.must_be_error(404, "not_in_this_version")
            assert reply.json["sentence"] == SENTENCE, f"{method} {path} said {reply.json['sentence']!r}"
            assert reply.json["reason"] is None and reply.json["next"] is None
    assert lab.api.get("/jobs").must_be(200).json == jobs_before, "a job was started"
    assert started == [], f"a program was started: {started}"
    assert not (lab.home / "production").exists(), "something was written for a production read"


def test_any_other_unserved_path_keeps_its_own_sentence(lab: Lab) -> None:
    reply = lab.api.get("/no-such-call").must_be_error(404, "not_in_this_version")
    assert reply.json["sentence"] != SENTENCE


def test_the_code_behind_the_calls_is_kept_behind_one_switch(lab: Lab, monkeypatch: pytest.MonkeyPatch) -> None:
    from poisson_labs.server import _production as production

    assert production.AVAILABLE is False
    monkeypatch.setattr(production, "AVAILABLE", True)
    served = _served(lab)
    assert all(served[id] for id in ("O55", "O56", "O57", "O59")), served
    assert lab.api.get(f"/systems/{lab.s}/production").must_be(200).json["items"] == []


@pytest.mark.parametrize("line", ["/production", "/production prd_1", "/production read langfuse export.jsonl"])
def test_the_chats_production_command_answers_the_one_sentence(line: str) -> None:
    from poisson_labs.chat import _text as text

    assert "/production" not in text.NAMES, "the command is listed before it does anything"
    assert text.no_command(line.split()[0]) == SENTENCE


def test_the_three_places_hold_the_same_sentence() -> None:
    from poisson_labs import cli
    from poisson_labs.chat import _text as text
    from poisson_labs.server import _production as production

    assert production.NOT_YET == text.PRODUCTION_NOT_YET == cli.PRODUCTION_NOT_YET == SENTENCE
