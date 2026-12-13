"""The passphrase, `login` and the handover (TC.27, TC.30, and the half of TC.56 that runs in
this process).

`login` runs as `python -m poisson_team login` with `POISSON_TEAM_DATA` naming the team's data
folder, in a pseudo-terminal, beside a gate in this process that keeps serving.
"""

from __future__ import annotations

import json
import os
from typing import Any

import f14_support as s

NEW = "the-customers-own-new-passphrase"


def test_tc27_login_json_holds_an_scrypt_hash_and_the_passphrase_is_in_no_file(teams: Any) -> None:
    team = teams()
    login = json.loads((team.data / "gate" / "login.json").read_text())
    assert login["schema"] == s.LOGIN_SCHEMA
    assert {k: login["scrypt"][k] for k in ("n", "r", "p")} == s.SCRYPT
    assert s.scrypt_matches(login, s.PASSPHRASE), "the hash is the passphrase's, under its salt and parameters"
    assert s.holds_bytes(team.folder, s.PASSPHRASE.encode(), skip=("data/lab",)) == [], "planted mistake 2"
    team.signed_in()
    team.client("198.51.100.4").sign_in("not it, not it, not it")
    assert not any(s.PASSPHRASE in line for line in team.lines)
    assert s.PASSPHRASE not in json.dumps(dict(os.environ))


def test_tc30_after_login_every_session_made_before_is_refused_and_only_login_json_changed(teams: Any) -> None:
    team = teams()
    a, b = team.signed_in(), team.signed_in("198.51.100.40")
    before = s.tree(team.data, skip=("lab",))
    epoch = json.loads((team.data / "gate" / "login.json").read_text())["epoch"]
    term, code = team.login_verb(NEW)
    assert code == 0, term.transcript
    assert NEW not in term.transcript, "a typed passphrase is never printed"
    after = s.tree(team.data, skip=("lab",))
    changed = sorted(rel for rel in set(before) | set(after) if before.get(rel) != after.get(rel))
    assert changed == ["gate/login.json"], f"login changed more than login.json: {changed}"
    login = json.loads((team.data / "gate" / "login.json").read_text())
    assert login["epoch"] != epoch, "a new epoch"
    assert s.scrypt_matches(login, NEW) and not s.scrypt_matches(login, s.PASSPHRASE)
    for c in (a, b):
        answer = c.get("/api/v1/systems")
        assert answer.status == 401 and answer.json == s.NO_SESSION, "an old session works after login (planted mistake 5)"
    assert team.client().sign_in().status == 401, "the old passphrase no longer signs in"
    assert team.client().sign_in(NEW).status == 303, "the new one does"


def test_tc30_login_can_make_the_passphrase_and_shows_it_once(teams: Any) -> None:
    team = teams()
    term, code = team.login_verb(None)
    assert code == 0, term.transcript
    made = s.MAKE_PASSPHRASE.findall(term.transcript)
    assert len(made) == 1, made
    assert team.client().sign_in(made[0]).status == 303
    assert s.holds_bytes(team.folder, made[0].encode(), skip=("data/lab",)) == []


def test_tc30_login_refuses_a_short_passphrase_and_two_that_differ(teams: Any) -> None:
    team = teams()
    env = {**os.environ, "POISSON_TEAM_DATA": str(team.data),
           "PYTHONPATH": os.pathsep.join([str(s.TEAM_SRC), str(s.SRC), os.environ.get("PYTHONPATH", "")])}
    before = (team.data / "gate" / "login.json").read_bytes()
    term = s.Term(s.team_command("login"), env=env)
    try:
        term.expect(r"(?mi)^[^\n]*passphrase[^\n]*: $")
        term.line("too-short-15chr")
        term.expect(r"(?mi)^[^\n]*passphrase[^\n]*: $")
        term.line(NEW)
        term.expect(r"(?mi)^[^\n]*again[^\n]*: $")
        term.line(NEW + "-not-the-same")
        term.expect(r"(?mi)^[^\n]*passphrase[^\n]*: $")
    finally:
        term.close()
    assert (team.data / "gate" / "login.json").read_bytes() == before, "nothing written for a refused passphrase"


def test_tc56_after_the_customers_login_nothing_made_before_signs_in(teams: Any) -> None:
    """The handover: the customer's `login` ends every session Poisson Labs held."""
    team = teams()
    held = [team.signed_in(f"198.51.100.{n}") for n in (90, 91, 92)]
    cookies = [dict(c.cookies) for c in held]
    team.login_verb(NEW)
    team.restart()
    for c, jar in zip(held, cookies):
        c.cookies = dict(jar)
        assert c.get("/api/v1/systems").status == 401
        assert c.get(f"/{s.SYSTEM}/changes", api=False).status == 303
    assert team.client().sign_in().status == 401
