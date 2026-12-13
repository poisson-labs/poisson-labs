"""After the first run's one conversation the chat opens the dashboard once, on the system's
changes. The one-time code is asked for at that moment and goes to the browser alone; what the
chat prints is the page's plain address, and it prints it on a machine with no browser too."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

CODE = "c0de-9f31a7e2b4d8-never-printed"
ORIGIN = "http://localhost:7878"
SYSTEM = "airline-support"


class Reply:
    def __init__(self, status: int, body: Any) -> None:
        self.status, self.body, self.ok = status, body, 200 <= status < 300

    def sentence(self) -> str:
        return "refused"


class Lab:
    """A stand-in for the local server's client: one finished job, one run of one conversation,
    and a one-time code. Every call is noted."""

    def __init__(self, *, code: bool = True, outcome: str = "resolved") -> None:
        self.asked: list[tuple[str, str]] = []
        self.code, self.outcome = code, outcome

    def get(self, path: str, **_: Any) -> Reply:
        self.asked.append(("GET", path))
        if path.startswith("/jobs/"):
            return Reply(200, {"status": "done", "result": {"name": f"{SYSTEM}-smoke-1"}})
        if path.startswith("/runs/"):
            return Reply(200, {"items": [{"outcome": self.outcome}], "next_cursor": None})
        return Reply(404, None)

    def post(self, path: str, body: Any = None, **_: Any) -> Reply:
        self.asked.append(("POST", path))
        if path == "/session/code" and self.code:
            return Reply(201, {"schema": "poisson.api.session_code/1", "code": CODE, "url": f"{ORIGIN}/?code={CODE}"})
        return Reply(503, None)


class Out:
    script = False
    drawn = False

    def __init__(self) -> None:
        self.lines: list[str] = []

    def emit(self, items: Any) -> list[str]:
        self.lines += [item.plain for item in items]
        return []


def _session(tmp_path: Path) -> Any:
    from poisson_labs.chat._session import Session

    folder = tmp_path / SYSTEM
    folder.mkdir(parents=True)
    (folder / "poisson.toml").write_text(f'[system]\nname = "{SYSTEM}"\n\n[outcomes]\nsuccess = "resolved"\n', encoding="utf-8")
    return Session(str(folder), Out(), {"XDG_STATE_HOME": str(tmp_path / "state"), "HOME": str(tmp_path)})


@pytest.fixture
def browser(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """A browser that takes every address it is given, and notes it."""
    import webbrowser

    opened: list[str] = []
    monkeypatch.setattr(webbrowser, "open", lambda url, *a, **k: opened.append(url) or True)
    return opened


@pytest.fixture
def no_browser(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """A machine with no browser: every address is refused, and noted."""
    import webbrowser

    asked: list[str] = []
    monkeypatch.setattr(webbrowser, "open", lambda url, *a, **k: bool(asked.append(url)))
    return asked


def test_the_dashboard_is_opened_once_on_the_systems_changes_with_a_one_time_code(tmp_path: Path, browser: list[str]) -> None:
    session, lab = _session(tmp_path), Lab()
    session._first_result(lab, f"{SYSTEM}-smoke-1")
    assert browser == [f"{ORIGIN}/{SYSTEM}/changes?code={CODE}"]
    assert [call for call in lab.asked if call == ("POST", "/session/code")] == [("POST", "/session/code")]


def test_the_code_is_asked_for_only_after_the_conversation_ended(tmp_path: Path, browser: list[str]) -> None:
    session, lab = _session(tmp_path), Lab()
    session._first_result(lab, f"{SYSTEM}-smoke-1")
    at = lab.asked.index(("POST", "/session/code"))
    assert any(method == "GET" and path.startswith("/jobs/") for method, path in lab.asked[:at])
    assert any(method == "GET" and path.startswith("/runs/") for method, path in lab.asked[:at])


def test_the_chat_prints_the_plain_address_and_never_the_code(tmp_path: Path, browser: list[str]) -> None:
    session, lab = _session(tmp_path), Lab()
    session._first_result(lab, f"{SYSTEM}-smoke-1")
    said = "\n".join(session.out.lines)
    assert f"{ORIGIN}/{SYSTEM}/changes" in said
    assert CODE not in said and "code=" not in said
    assert CODE not in "\n".join(session._printed), "the code would be written to the transcript"


def test_with_no_browser_the_address_is_printed_and_the_chat_says_nothing_was_opened(tmp_path: Path, no_browser: list[str]) -> None:
    from poisson_labs.chat import _text as text

    session, lab = _session(tmp_path), Lab()
    session._first_result(lab, f"{SYSTEM}-smoke-1")
    said = "\n".join(session.out.lines)
    assert len(no_browser) == 1, "the browser was asked more than once, or not at all"
    assert f"{ORIGIN}/{SYSTEM}/changes" in said and CODE not in said
    assert text.DASHBOARD_NOT_OPENED in said and text.DASHBOARD_OPENED not in said


def test_the_count_is_the_runs_own_and_no_verdict_is_said(tmp_path: Path, browser: list[str]) -> None:
    import re

    for outcome, k in (("resolved", 1), ("max_turns", 0)):
        session, lab = _session(tmp_path / outcome), Lab(outcome=outcome)
        session._first_result(lab, f"{SYSTEM}-smoke-1")
        said = "\n".join(session.out.lines)
        assert f"{SYSTEM} resolved {k} of 1 conversation." in said
        assert re.search(r"\b(worse|better|mixed|unchanged|too small to tell)\b", said) is None, said


def test_with_no_code_made_no_browser_is_opened_and_the_chat_says_so(tmp_path: Path, browser: list[str]) -> None:
    from poisson_labs.chat import _text as text

    session, lab = _session(tmp_path), Lab(code=False)
    session._first_result(lab, f"{SYSTEM}-smoke-1")
    assert browser == []
    assert text.DASHBOARD_NO_LINK in "\n".join(session.out.lines)


def test_a_run_that_did_not_end_done_opens_nothing(tmp_path: Path, browser: list[str]) -> None:
    session, lab = _session(tmp_path), Lab()
    lab.get = lambda path, **_: Reply(200, {"status": "failed"})  # type: ignore[method-assign]
    session._first_result(lab, f"{SYSTEM}-smoke-1")
    assert browser == [] and ("POST", "/session/code") not in lab.asked
    assert "failed" in "\n".join(session.out.lines)
