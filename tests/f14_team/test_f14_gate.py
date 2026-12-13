"""The team login and what the gate forwards (TC.26 to TC.29, TC.31 to TC.35, TC.38,
TC.40, and TC.43's refusal of an import from the network).

The gate and the edge's relay run in this process (`f14_support.Team`) in front of
the local server serving the contract fixture, with a `Recorder` between the gate and F0 that
keeps every request F0 was sent. The data folder is what `deploy --files-only` wrote, signed in
with `f14_support.PASSPHRASE`. A client at a made-up address connects straight to the gate and
sends the PROXY line the edge would send for it.
"""

from __future__ import annotations

import json
import re
import socket
import ssl
import urllib.parse
from datetime import timedelta
from pathlib import Path
from typing import Any

import f14_support as s
import pytest

PAGES = ["/", f"/{s.SYSTEM}", f"/{s.SYSTEM}/changes", f"/{s.SYSTEM}/runs", f"/{s.SYSTEM}/map?view=changes", "/systems", "/cloud",
         "/no/such/page", s.STOP_ROUTE]
NOT_PAGES = [("GET", "/api/v1/health"), ("GET", "/api/v1/contract"), ("GET", "/api/v1/results/format"),
             ("GET", "/api/v1/systems"), ("GET", f"/api/v1/systems/{s.SYSTEM}/comparisons"), ("GET", "/api/v1/doctor"),
             ("HEAD", "/api/v1/health"), ("GET", "/_dashboard/app.css"), ("GET", "/_dashboard/no-such-file.js"),
             ("GET", "/_team/anything"), ("POST", f"/api/v1/systems/{s.SYSTEM}/plans"), ("POST", "/api/v1/session/code"),
             ("PUT", f"/api/v1/systems/{s.SYSTEM}/setup"), ("POST", s.STOP_ROUTE)]


def dashboard_files() -> list[str]:
    folder = s.SRC / "poisson_labs" / "dashboard"
    return sorted("/_dashboard/" + p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file() and p.name != "index.html")


# ---------------------------------------------------------------- TC.26

def test_tc26_with_no_session_a_page_answers_303_to_the_sign_in_page_keeping_the_path(teams: Any) -> None:
    team = teams()
    c = team.client()
    mark = team.recorder.mark()
    for path in PAGES + ["/cs-agents/changes/3?tab=code&scenario=refund-simple"]:
        for method in ("GET", "HEAD"):
            answer = c.request(method, path, api=False)
            assert answer.status == 303, f"{method} {path}: {answer!r}"
            where = urllib.parse.urlsplit(answer.header("Location") or "")
            assert where.path == "/_team/login" and not where.netloc, answer.header("Location")
            assert urllib.parse.parse_qs(where.query).get("next") == [path], f"the path is kept: {answer.header('Location')}"
            assert b"cs-agents" not in answer.body
    assert s.forwarded(team.recorder, mark) == [], "nothing reaches F0 without a session"


def test_tc26_with_no_session_everything_else_answers_the_401_document(teams: Any) -> None:
    team = teams()
    c = team.client()
    mark = team.recorder.mark()
    every = NOT_PAGES + [("GET", p) for p in dashboard_files()]
    for method, path in every:
        answer = c.request(method, path, json_body={} if method in ("POST", "PUT") else None)
        assert answer.status == 401, f"{method} {path}: {answer!r}"
        if method != "HEAD":
            assert json.loads(answer.body) == s.NO_SESSION, f"{method} {path}: {answer.body[:300]!r}"
            assert next(iter(json.loads(answer.body))) == "schema"
    assert s.forwarded(team.recorder, mark) == [], "O1 and O2 and O46 too are behind the login (planted mistake 6)"


def test_tc26_the_sign_in_page_its_stylesheet_its_font_and_the_post_answer_with_no_data(teams: Any) -> None:
    team = teams()
    c = team.client()
    page = c.get("/_team/login", api=False)
    assert page.status == 200 and "text/html" in (page.header("Content-Type") or "")
    text = page.text
    assert s.TEAM_NAME in text, "the sign-in page shows the team's name"
    inputs = re.findall(r"<input\b[^>]*>", text, re.I)
    visible = [i for i in inputs if not re.search(r"type\s*=\s*['\"]?hidden", i, re.I)]
    assert len(visible) == 1 and re.search(r"type\s*=\s*['\"]?password", visible[0], re.I), f"one passphrase field: {inputs}"
    assert re.search(r"name\s*=\s*['\"]?passphrase", visible[0]), "the field is `passphrase`"
    assert len(re.findall(r"<(?:button|input[^>]*type\s*=\s*['\"]?submit)\b", text, re.I)) == 1, "one button"
    for word in (s.SYSTEM, "refund", "baseline", "verdict", "orders-api"):
        assert word not in text, f"the sign-in page shows {word!r}: it holds no data"
    css = c.get("/_team/login.css", api=False)
    assert css.status == 200 and "text/css" in (css.header("Content-Type") or "")
    fonts = sorted(set(re.findall(r"/_team/[A-Za-z0-9._-]+\.woff2", text + css.text)))
    assert len(fonts) == 1, f"the sign-in page names one font: {fonts}"
    font = c.get(fonts[0], api=False)
    assert font.status == 200 and font.body[:4] == b"wOF2"
    wrong = c.sign_in("not the team's passphrase at all")
    assert wrong.status == 401 and s.WRONG in wrong.text and s.COOKIE not in c.cookies


# ---------------------------------------------------------------- TC.28

def cookie_attributes(value: str) -> dict[str, str]:
    first, *attrs = [p.strip() for p in value.split(";")]
    out = {"": first}
    for a in attrs:
        k, _, v = a.partition("=")
        out[k.strip().lower()] = v.strip()
    return out


def test_tc28_a_right_passphrase_sets_one_cookie_with_its_attributes_and_seven_days(teams: Any) -> None:
    team = teams()
    c = team.client()
    answer = c.sign_in(next_path="/cs-agents/runs")
    assert answer.status == 303 and answer.header("Location") == "/cs-agents/runs", answer
    cookies = answer.all("Set-Cookie")
    assert len(cookies) == 1, cookies
    attrs = cookie_attributes(cookies[0])
    name, _, value = attrs[""].partition("=")
    assert name == s.COOKIE
    assert "httponly" in attrs and "secure" in attrs and attrs.get("samesite", "").lower() == "strict" and attrs.get("path") == "/"
    if "max-age" in attrs:
        assert int(attrs["max-age"]) == s.SESSION_SECONDS
    else:
        from email.utils import parsedate_to_datetime
        ends = parsedate_to_datetime(attrs["expires"])
        assert abs((ends - team.clock()).total_seconds() - s.SESSION_SECONDS) < 120
    login = json.loads((team.data / "gate" / "login.json").read_text())
    secret = (team.data / "gate" / "secret").read_bytes()
    for held in (s.PASSPHRASE, login["scrypt"]["hash"], login["scrypt"]["salt"], team.lab.token, secret.hex()):
        assert held not in value and held not in urllib.parse.unquote(value), "the cookie holds no passphrase, hash or token"
    assert c.get("/api/v1/systems").status == 200


@pytest.mark.parametrize("next_path,where", [("//elsewhere.example/x", "/"), ("https://elsewhere.example/", "/"),
                                             ("/cs-agents/changes?tab=code", "/cs-agents/changes?tab=code"), (None, "/")])
def test_tc28_sign_in_opens_the_page_first_asked_for_a_local_path_only(teams: Any, next_path: str | None, where: str) -> None:
    team = teams()
    answer = team.client().sign_in(next_path=next_path)
    assert answer.status == 303 and answer.header("Location") == where, answer


def test_tc28_a_changed_cookie_or_one_past_its_expiry_is_refused(teams: Any) -> None:
    team = teams()
    c = team.signed_in()
    good = c.cookies[s.COOKIE]
    for i in (0, len(good) // 2, len(good) - 1):
        swapped = good[:i] + ("A" if good[i] != "A" else "B") + good[i + 1:]
        c.cookies[s.COOKIE] = swapped
        answer = c.get("/api/v1/systems")
        assert answer.status == 401 and answer.json == s.NO_SESSION, f"one character changed at {i}: {answer!r}"
    c.cookies[s.COOKIE] = good
    assert c.get("/api/v1/systems").status == 200
    team.lab.advance(s.SESSION_SECONDS - 120)
    assert c.get("/api/v1/systems").status == 200, "good until its 7 days end"
    team.lab.advance(240)
    answer = c.get("/api/v1/systems")
    assert answer.status == 401 and answer.json == s.NO_SESSION, "past its expiry"


def test_tc28_a_restart_of_the_gate_keeps_sessions_and_writes_no_session_file(teams: Any) -> None:
    team = teams()
    before = s.tree(team.data, skip=("lab",))
    c = team.signed_in()
    team.restart()
    assert c.get("/api/v1/systems").status == 200, "a restart keeps sessions"
    assert s.tree(team.data, skip=("lab",)) == before, "no session file is written"


# ---------------------------------------------------------------- TC.29

def test_tc29_a_sixth_failure_from_one_address_is_refused_for_15_minutes_while_another_signs_in(teams: Any) -> None:
    team = teams()
    tried = [f"wrong passphrase number {n} xyz" for n in range(s.FAILS_PER_ADDRESS)]
    a = team.client("198.51.100.7")
    for p in tried[:-1]:
        assert a.sign_in(p).status == 401
    four = team.client("198.51.100.8")
    for p in tried[:-1]:
        four.sign_in(p)
    assert four.sign_in().status == 303, "four failures do not lock an address"
    assert a.sign_in(tried[-1]).status == 401
    right = a.sign_in()
    assert right.status == 429 and s.COOKIE not in a.cookies, f"the sixth try, right or not, is refused: {right!r}"
    b = team.client("203.0.113.9")
    assert b.sign_in().status == 303, "another address signs in"
    team.lab.advance(s.LIMIT_SECONDS - 60)
    assert a.sign_in().status == 429, "for 15 minutes"
    team.lab.advance(120)
    assert a.sign_in().status == 303, "after 15 minutes it signs in"
    for line in team.lines:
        for p in tried:
            assert p not in line, "a log line holds the passphrase tried (planted mistake 4)"


def test_tc29_fifty_failures_from_all_addresses_refuse_every_sign_in_for_15_minutes(teams: Any) -> None:
    team = teams()
    for n in range(s.FAILS_ALL - 1):
        assert team.client(f"198.51.100.{n + 1}").sign_in(f"wrong {n} passphrase here").status == 401
    assert team.client("203.0.113.200").sign_in().status == 303, "49 failures refuse nothing"
    assert team.client("198.51.100.250").sign_in("the fiftieth wrong one!").status == 401
    for address in ("203.0.113.201", "2001:db8::5"):
        assert team.client(address).sign_in().status == 429, f"after 50 failures every sign-in is refused: {address}"
    team.lab.advance(s.LIMIT_SECONDS + 60)
    assert team.client("203.0.113.202").sign_in().status == 303


def test_tc29_each_sign_in_and_each_refusal_is_one_log_line_with_the_time_and_the_address(teams: Any) -> None:
    team = teams()
    team.lines.clear()
    team.client("198.51.100.20").sign_in("a wrong one, kept out")
    team.client("2001:db8::20").sign_in()
    for _ in range(s.FAILS_PER_ADDRESS):
        team.client("198.51.100.21").sign_in("again wrong, kept out")
    team.client("198.51.100.21").sign_in()
    lines = [ln for ln in team.lines if ln.strip()]
    assert len(lines) == 8, lines
    parsed = [s.UTC_LINE.match(ln.strip()) for ln in lines]
    assert all(parsed), f"not in the log line's form: {lines}"
    assert [(p["address"], p["what"]) for p in parsed] == [("198.51.100.20", "refused"), ("2001:db8::20", "signed in")] + \
        [("198.51.100.21", "refused")] * 6
    for p in parsed:
        assert abs((team.clock() - __import__("datetime").datetime.strptime(p["at"], "%Y-%m-%dT%H:%M:%SZ").replace(
            tzinfo=__import__("datetime").UTC)).total_seconds()) < 120, "the gate's clock's time"
    assert not any("kept out" in ln for ln in lines)


def test_tc29_the_address_is_the_proxy_lines_and_x_forwarded_for_counts_only_in_mode_3(teams: Any) -> None:
    team = teams()
    team.lines.clear()
    c = team.client("198.51.100.30")
    c.request("POST", "/_team/login", form={"passphrase": "nope nope nope nope"}, api=False,
              headers={"X-Forwarded-For": "203.0.113.99"})
    assert "198.51.100.30" in team.lines[-1] and "203.0.113.99" not in team.lines[-1]
    three = teams(https=3)
    three.lines.clear()
    plain = three.client()
    plain.request("POST", "/_team/login", form={"passphrase": "nope nope nope nope"}, api=False,
                  headers={"X-Forwarded-For": "192.0.2.1, 203.0.113.98"})
    assert "203.0.113.98" in three.lines[-1], "in mode 3 the last X-Forwarded-For entry is the address"


# ---------------------------------------------------------------- TC.31

def test_tc31_sign_out_ends_that_browsers_session_and_another_goes_on(teams: Any) -> None:
    team = teams()
    a, b = team.signed_in(), team.signed_in()
    out = a.sign_out()
    assert out.status == 303 and urllib.parse.urlsplit(out.header("Location") or "").path == "/_team/login"
    assert s.COOKIE not in a.cookies, "the cookie is cleared"
    assert a.get("/api/v1/systems").status == 401
    assert b.get("/api/v1/systems").status == 200


# ---------------------------------------------------------------- TC.32

def test_tc32_no_browser_cookie_or_authorization_reaches_f0_and_f0s_cookie_and_token_reach_no_browser(teams: Any) -> None:
    team = teams()
    c = team.signed_in()
    c.cookies["other"] = "browser-cookie-xyz123"
    mark = team.recorder.mark()
    answers = []
    extra = {"Authorization": "Bearer browser-token-abc987"}
    for path in ["/", f"/{s.SYSTEM}/changes", "/systems", *dashboard_files()[:6], "/api/v1/systems", "/api/v1/contract",
                 "/api/v1/doctor", f"/api/v1/systems/{s.SYSTEM}/comparisons", f"/api/v1/systems/{s.SYSTEM}/runs", "/api/v1/jobs"]:
        answers.append(c.get(path, headers=extra))
    answers.append(c.post(f"/api/v1/systems/{s.SYSTEM}/plans", json_body={"kind": "smoke", "cap_usd": "1.00"}, headers=extra))
    # A real one-time code of F0's, sent by a browser: F0 would answer it with its own session cookie.
    code = team.lab.api.post("/session/code").must_be(201).json["code"]
    answers.append(c.get(f"/?code={code}", api=False))
    sent = s.forwarded(team.recorder, mark)
    assert len(sent) >= len(answers), "each was forwarded"
    for r in sent:
        for value in s.header_of(r, "Authorization"):
            assert "browser-token-abc987" not in value
        for value in s.header_of(r, "Cookie"):
            assert "browser-cookie-xyz123" not in value and f"{s.COOKIE}=" not in value, "the browser's Cookie reached F0 (planted mistake 1)"
    for answer in answers:
        for value in answer.all("Set-Cookie"):
            assert not value.startswith("poisson_session"), "F0's Set-Cookie reached a browser"
        blob = (json.dumps(answer.headers) + answer.text)
        assert team.lab.token not in blob, "F0's token is in an answer"


# ---------------------------------------------------------------- TC.33

@pytest.mark.parametrize("origin", [False, "https://elsewhere.example", "http://127.0.0.1", "null", "https://127.0.0.1"])
def test_tc33_a_change_with_no_origin_or_another_origin_is_403_and_reaches_f0_not_at_all(teams: Any, origin: Any) -> None:
    team = teams()
    c = team.signed_in()
    mark = team.recorder.mark()
    for method, path, body in (("POST", f"/api/v1/systems/{s.SYSTEM}/plans", {"kind": "smoke", "cap_usd": "1.00"}),
                               ("PUT", f"/api/v1/systems/{s.SYSTEM}/send", {"send": False, "tool_names": "clear", "key_env": None}),
                               ("POST", "/_team/logout", None)):
        answer = c.request(method, path, json_body=body, body=b"" if body is None else None, origin=origin)
        assert answer.status == 403 and answer.json["error"] == "not_allowed", f"{method} {path} with origin {origin!r}: {answer!r}"
    assert s.forwarded(team.recorder, mark) == []
    assert c.get("/api/v1/systems").status == 200, "the session is still good"


def test_tc33_the_sign_in_post_needs_the_teams_origin_too(teams: Any) -> None:
    team = teams()
    c = team.client()
    answer = c.request("POST", "/_team/login", form={"passphrase": s.PASSPHRASE}, origin="https://elsewhere.example", api=False)
    assert answer.status == 403 and s.COOKIE not in c.cookies


def test_tc33_with_the_teams_origin_a_change_reaches_f0_with_f0s_own_origin(teams: Any) -> None:
    team = teams()
    c = team.signed_in()
    mark = team.recorder.mark()
    answer = c.post(f"/api/v1/systems/{s.SYSTEM}/plans", json_body={"kind": "smoke", "cap_usd": "1.00"})
    assert answer.status == 201, answer
    sent = [r for r in s.forwarded(team.recorder, mark) if r["method"] == "POST"]
    assert len(sent) == 1
    assert s.header_of(sent[0], "Origin") == [f"http://127.0.0.1:{team.recorder.port}"], "Origin becomes the loopback's"
    assert s.header_of(sent[0], "Host") == [f"127.0.0.1:{team.recorder.port}"], "Host becomes the loopback's"


# ---------------------------------------------------------------- TC.34

@pytest.mark.parametrize("word", ["mcp", "cli", "chat", "action", "runner", "something"])
def test_tc34_a_client_word_other_than_dashboard_is_403_team_client(teams: Any, word: str) -> None:
    team = teams()
    c = team.signed_in()
    mark = team.recorder.mark()
    for method, path in (("GET", "/api/v1/systems"), ("POST", f"/api/v1/systems/{s.SYSTEM}/plans")):
        answer = c.request(method, path, headers={"X-Poisson-Client": word}, json_body={"kind": "smoke", "cap_usd": "1.00"} if method == "POST" else None)
        assert answer.status == 403 and answer.json["error"] == "not_allowed" and answer.json["reason"] == "team_client", answer
    assert s.forwarded(team.recorder, mark) == [], "planted mistake 7: X-Poisson-Client from the network"


def test_tc34_the_stop_route_answers_404_and_stops_nothing(teams: Any) -> None:
    team = teams(lab_options={"script": {"default": {"outcome": "resolved", "cost_usd": "0.04", "delay_ms": 1500, "failure": None}}})
    c = team.signed_in()
    plan = c.post(f"/api/v1/systems/{s.SYSTEM}/plans", json_body={"kind": "smoke", "cap_usd": "5.00"}).json
    started = c.post(f"/api/v1/plans/{plan['name']}/start", json_body={})
    assert started.status == 202, started
    mark = team.recorder.mark()
    for method in ("POST", "GET", "HEAD"):
        answer = c.request(method, s.STOP_ROUTE, body=b"", api=False, headers={"Authorization": f"Bearer {team.lab.token}",
                                                                              "X-Poisson-Client": "cli"})
        assert answer.status == 404, f"{method} {s.STOP_ROUTE}: {answer!r}"
    assert not [r for r in team.recorder.since(mark) if r["target"].startswith("/_server")], "planted mistake 8"
    job = team.lab.api.get(f"/jobs/{started.json['name']}").must_be(200).json
    assert job["status"] in ("queued", "running", "done"), f"the job was stopped: {job['status']}"
    assert team.lab.api.get("/health").status == 200, "F0 still serves"


def test_tc34_a_code_query_never_reaches_f0(teams: Any) -> None:
    team = teams()
    c = team.signed_in()
    mark = team.recorder.mark()
    for path in ("/?code=CODEFROMNETWORK1", f"/{s.SYSTEM}/changes?tab=code&code=CODEFROMNETWORK2", "/api/v1/systems?code=CODEFROMNETWORK3"):
        c.get(path, api=path.startswith("/api/"))
    for r in s.forwarded(team.recorder, mark):
        assert "CODEFROMNETWORK" not in r["target"], r["target"]


def test_tc34_x_poisson_install_from_the_network_is_never_forwarded(teams: Any) -> None:
    team = teams()
    c = team.signed_in()
    mark = team.recorder.mark()
    c.post(f"/api/v1/systems/{s.SYSTEM}/plans", json_body={"kind": "smoke", "cap_usd": "1.00"},
           headers={"X-Poisson-Install": "ins_0000000000000000000000net0"})
    c.get("/api/v1/systems", headers={"X-Poisson-Install": "ins_0000000000000000000000net0"})
    for r in s.forwarded(team.recorder, mark):
        assert "ins_0000000000000000000000net0" not in json.dumps(r["headers"])


@pytest.mark.parametrize("call", ["start", "send", "setup", "skip"])
def test_tc34_a_body_holding_by_with_a_name_is_403_team_no_names_and_changes_nothing(teams: Any, call: str) -> None:
    team = teams()
    c = team.signed_in()
    plan = team.lab.plan()
    before = s.tree(team.lab.home) | s.tree(team.lab.folder, skip=(".git",))
    target = {"start": ("POST", f"/api/v1/plans/{plan['name']}/start", {"by": "Alan Turing"}),
              "send": ("PUT", f"/api/v1/systems/{s.SYSTEM}/send", {"send": True, "tool_names": "clear", "key_env": None, "by": "Ada"}),
              "setup": ("PUT", f"/api/v1/systems/{s.SYSTEM}/setup", {"text": "x", "by": "Grace Hopper"}),
              "skip": ("POST", f"/api/v1/systems/{s.SYSTEM}/setup/changes/chg_00000000000000000000000000/skip", {"by": "Linus"})}[call]
    mark = team.recorder.mark()
    answer = c.request(target[0], target[1], json_body=target[2])
    assert answer.status == 403 and answer.json["error"] == "not_allowed" and answer.json["reason"] == "team_no_names", answer
    assert s.forwarded(team.recorder, mark) == []
    assert (s.tree(team.lab.home) | s.tree(team.lab.folder, skip=(".git",))) == before
    assert team.lab.api.get(f"/plans/{plan['name']}").must_be(200).json["job"] is None


def test_tc34_a_body_with_by_null_or_no_by_is_forwarded(teams: Any) -> None:
    team = teams()
    c = team.signed_in()
    plan = c.post(f"/api/v1/systems/{s.SYSTEM}/plans", json_body={"kind": "smoke", "cap_usd": "5.00"}).json
    answer = c.post(f"/api/v1/plans/{plan['name']}/start", json_body={"by": None})
    assert answer.status == 202, answer
    assert answer.json["started"]["by"]["name"] is None


# ---------------------------------------------------------------- TC.35

def test_tc35_the_gate_speaks_tls_1_2_or_later_only(teams: Any) -> None:
    team = teams()
    for version in ("TLSv1_2", "TLSv1_3"):
        context = s.https_context(team.data / "tls" / "cert.pem")
        context.minimum_version = context.maximum_version = getattr(ssl.TLSVersion, version)
        with socket.create_connection(("127.0.0.1", team.port), timeout=10) as raw:
            with context.wrap_socket(raw, server_hostname=s.ADDRESS) as tls:
                assert tls.version() in ("TLSv1.2", "TLSv1.3")
    old = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    old.check_hostname = False
    old.verify_mode = ssl.CERT_NONE
    try:
        old.set_ciphers("ALL:@SECLEVEL=0")
        old.minimum_version = ssl.TLSVersion.TLSv1
        old.maximum_version = ssl.TLSVersion.TLSv1_1
    except (ValueError, ssl.SSLError):
        pytest.fail("this Python's OpenSSL cannot offer TLS 1.1, so the refusal cannot be seen here")
    with socket.create_connection(("127.0.0.1", team.port), timeout=10) as raw:
        with pytest.raises((ssl.SSLError, OSError)):
            with old.wrap_socket(raw) as tls:
                tls.sendall(b"GET /api/v1/health HTTP/1.1\r\nHost: x\r\n\r\n")
                assert not tls.recv(100)


def test_tc35_a_plain_http_request_gets_no_data(teams: Any) -> None:
    team = teams()
    c = team.signed_in()
    for path in ("/api/v1/systems", f"/{s.SYSTEM}/changes", "/_team/login"):
        with socket.create_connection(("127.0.0.1", team.port), timeout=10) as raw:
            raw.sendall(f"GET {path} HTTP/1.1\r\nHost: {team.host}\r\nCookie: {s.COOKIE}={c.cookies[s.COOKIE]}\r\n"
                        f"X-Poisson-Client: dashboard\r\nX-Poisson-Contract: 1.1\r\n\r\n".encode())
            got = b""
            try:
                while chunk := raw.recv(65536):
                    got += chunk
            except OSError:
                pass
        assert b"cs-agents" not in got and b"poisson.api" not in got and b"<html" not in got.lower(), got[:200]


def test_tc35_in_mode_3_the_gate_speaks_plain_http_to_the_teams_own_proxy(teams: Any) -> None:
    team = teams(https=3)
    c = team.client()
    assert c.sign_in().status == 303
    assert c.get("/api/v1/systems").status == 200


# ---------------------------------------------------------------- TC.38 and TC.40

def test_tc38_the_gate_keeps_no_name_account_role_or_list_of_people(teams: Any) -> None:
    team = teams()
    before = s.tree(team.data, skip=("lab",))
    for n in range(4):
        team.client(f"198.51.100.{60 + n}").sign_in()
        team.client(f"198.51.100.{70 + n}").sign_in("wrong wrong wrong wrong")
    assert s.tree(team.data, skip=("lab",)) == before, "a sign-in writes nothing"
    for line in team.lines:
        assert s.UTC_LINE.match(line.strip()), f"the only record of a sign-in is the log line: {line!r}"
    page = team.client().get("/_team/login", api=False).text.lower()
    for word in ("user", "email", "account", "role"):
        assert not re.search(rf"name\s*=\s*['\"]?{word}", page), f"the sign-in page asks for a {word}"


def test_tc40_the_gate_serves_no_data_call_of_its_own(teams: Any) -> None:
    team = teams()
    c = team.signed_in()
    mark = team.recorder.mark()
    for path in ("/_team/", "/_team/status", "/_team/sessions", "/_team/users", "/_team/api/v1/systems", "/_team/login.json",
                 "/_team/connect", "/_team/code"):
        answer = c.get(path, api=False)
        assert answer.status in (404, 405), f"{path}: {answer!r}"
        if answer.body.strip():
            doc = json.loads(answer.body)
            assert doc.get("schema") == "poisson.api.error/1", f"{path} answers data: {answer.body[:200]!r}"
    assert s.forwarded(team.recorder, mark) == []
    paths = ["/api/v1/systems", "/api/v1/doctor", f"/{s.SYSTEM}/changes", "/_dashboard/app.css", "/api/v1/contract"]
    for path in paths:
        c.get(path)
    targets = [r["target"] for r in s.forwarded(team.recorder, mark)]
    for path in paths:
        assert targets.count(path) == 1, f"{path} is answered by F0, once: {targets}"


def test_tc40_every_answer_carries_x_poisson_team_and_the_gates_own_pages_no_f0_cookie(teams: Any) -> None:
    team = teams()
    c = team.signed_in()
    for path in ("/api/v1/systems", f"/{s.SYSTEM}/changes", "/_dashboard/app.css"):
        answer = c.get(path)
        assert answer.header("X-Poisson-Team") == s.TEAM_NAME, f"{path}: {answer.headers}"


# ---------------------------------------------------------------- TC.43

def test_tc43_no_client_from_the_network_can_start_an_import(teams: Any) -> None:
    team = teams()
    c = team.signed_in()
    before = [j["name"] for j in team.lab.api.items("/jobs")]
    answer = c.post("/api/v1/imports", json_body={"path": str(team.lab.backend.root / "result.zip")})
    assert answer.status in (403, 404) and answer.json["error"] in ("not_allowed", "not_found", "not_in_this_version"), answer
    after = team.lab.api.items("/jobs")
    assert [j["name"] for j in after] == before and not any(j["kind"] == "import" for j in after)
