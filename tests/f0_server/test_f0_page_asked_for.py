"""Which page the next one-time link lands on, and what uses that link up.

A browser with no session is told to run `poisson up`, and the link that prints lands on the page
the person had asked for. Every kind of page the lab gives an address of is remembered: the ones a
coding agent's answers link to, which name the system by its id, and the pages of a run that is
planned or still going.

What the server answers a browser with no session does not depend on what is on this machine: the
address is remembered by its form alone, and whether it names anything here is looked at only when
a one-time link is used. A page another web site asks for is not remembered.

A one-time link is used up by a person's opening it and by nothing else: a `HEAD`, or a request
the browser marks as made ahead of time, leaves it as it was.
"""

from __future__ import annotations

import urllib.parse
from typing import Any

import pytest
from f0_support import OPENS_FROM_TERMINAL, USED_OR_OLD, Lab, q, send, shared_support, wait, words_of
from test_f0_jobs import TERMINAL, slower, start_slow

#: What Chrome sends with a page a person opens from the address bar or from a terminal.
PAGE = {"Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8", "Upgrade-Insecure-Requests": "1",
        "Sec-Fetch-Site": "none", "Sec-Fetch-Mode": "navigate", "Sec-Fetch-User": "?1", "Sec-Fetch-Dest": "document"}
#: How browsers mark a page they ask for before the person opens it.
AHEAD = {"chrome-prerender": {"Sec-Purpose": "prefetch;prerender", "Purpose": "prefetch"}, "prefetch": {"Sec-Purpose": "prefetch"},
         "older-chrome-and-safari": {"Purpose": "prefetch"}, "safari-preview": {"X-Purpose": "preview"}, "older-firefox": {"X-Moz": "prefetch"}}


def served(lab: Lab) -> Any:
    """The lab the server under test serves, in this process."""
    return lab.backend._running.lab


def link(lab: Lab) -> str:
    """The link `poisson up` prints, which names no page of its own."""
    made = lab.api.post("/session/code").must_be(201).json["url"]
    assert urllib.parse.urlsplit(made).path == "/"
    return made


def opened(url: str) -> Any:
    return send("GET", url, dict(PAGE), None)


def lands(lab: Lab) -> str:
    reply = opened(link(lab))
    assert reply.status == 302 and reply.header("set-cookie"), reply.status
    return reply.header("location")


def ask(lab: Lab, path: str, **more: str) -> Any:
    return send("GET", lab.origin + path, {**PAGE, **more}, None)


def system_id(lab: Lab) -> str:
    return next(one["id"] for one in lab.api.items("/systems") if one["name"] == lab.fx.system)


# ---- every kind of page

@pytest.mark.parametrize("n", range(10))
def test_a_page_that_names_the_system_by_its_id_is_remembered(lab: Lab, n: int) -> None:
    """The addresses in a coding agent's answers name the system by its id."""
    page = lab.backend.pages[n].removeprefix(lab.origin)
    by_id = f"/{system_id(lab)}" + page.removeprefix(f"/{lab.s}")
    assert by_id != page
    ask(lab, by_id)
    assert lands(lab) == by_id


@pytest.mark.parametrize("kind,page", [("baseline", "/{s}/baselines/{plan}"), ("baseline", "/{s}/runs/{plan}"), ("compare", "/{s}/runs/{arm}")])
def test_the_pages_of_a_planned_run_are_remembered(lab: Lab, kind: str, page: str) -> None:
    plan = lab.api.post(f"/systems/{lab.s}/plans", {"kind": kind, "where": "this_machine"}).must_be(201).json["name"]
    path = page.format(s=lab.s, plan=plan, arm=plan.replace("-compare-", "-arm-"))
    ask(lab, path)
    assert lands(lab) == path


def test_the_pages_of_a_run_that_is_going_are_remembered(labs: Any) -> None:
    """The run's own page and one of its conversations, while its job writes it."""
    lab = labs(script=slower(None, 4000))
    job = start_slow(lab)
    running = wait(lab.api, job, until=lambda j: j["status"] in TERMINAL or (j["progress"]["episodes_done"] or 0) >= 1)
    assert running["status"] == "running", running["status"]
    run = f"/{lab.s}/runs/{job.replace('-compare-', '-arm-')}"
    for path in (run, f"{run}/conversations/sc-slow:101", f"/{lab.s}/runs/{job}"):
        ask(lab, path)
        assert lands(lab) == path
    lab.api.post(f"/jobs/{q(job)}/stop").must_be(200)
    wait(lab.api, job)


@pytest.mark.parametrize("kind,sides", [("fix", ("old", "new")), ("experiment", ("a", "b"))])
def test_the_page_of_one_side_of_a_running_job_is_remembered(lab: Lab, kind: str, sides: tuple[str, str]) -> None:
    """A fix check and an experiment make two runs, each named for its side."""
    name = f"{lab.fx.system}-{kind}-97"
    served(lab).jobs[name] = {"job": {"name": name, "kind": kind, "system": lab.fx.system, "status": "running"}, "runs": []}
    try:
        for side in sides:
            for path in (f"/{lab.s}/runs/{name}-{side}", f"/{lab.s}/runs/{name}-{side}/conversations/x:1"):
                ask(lab, path)
                assert lands(lab) == path
        ask(lab, f"/{lab.s}/runs/{name}-other")
        assert lands(lab) == "/"
    finally:
        del served(lab).jobs[name]


# ---- nothing on this machine is looked at for a browser with no session

LOOKS = ("folders", "system", "run", "runs", "comparison", "setup_of", "run_in_flight")


@pytest.mark.parametrize("path", ["/{s}/changes", "/{s}/runs/x", "/{s}/runs/{run}", "/{s}/runs/x/conversations/a:1", "/{s}/scenarios/x",
                                  "/{s}/changes/1", "/{s}/baselines/x", "/no-such-system/runs/x", "/no-such-system", "/{id}/runs/x"])
def test_a_browser_with_no_session_is_answered_without_a_look(lab: Lab, monkeypatch: pytest.MonkeyPatch, path: str) -> None:
    """Whether a name is on this machine cannot be told from how long the answer takes: nothing
    of the machine is read before the answer is sent. The look comes with the one-time link."""
    path = path.format(s=lab.s, id=system_id(lab), run=lab.captured)
    url, looked = link(lab), []
    for name in LOOKS:
        real = getattr(served(lab), name)
        monkeypatch.setattr(served(lab), name, lambda *a, _name=name, _real=real, **k: (looked.append(_name), _real(*a, **k))[1])
    reply = ask(lab, path)
    assert reply.status == 200 and OPENS_FROM_TERMINAL in words_of(reply.text)
    assert looked == [], f"{path} was looked up for a browser with no session: {looked}"
    assert opened(url).status == 302 and looked, "the link was used with no look at the page it lands on"


def test_every_address_is_answered_the_same_whatever_it_names(lab: Lab) -> None:
    answers = {(r.status, r.text, r.header("location"), r.header("set-cookie"))
               for r in (ask(lab, path) for path in (f"/{lab.s}/changes", f"/{lab.s}/runs/no-such-run", "/no-such-system/changes", "/nonsense/x/y/z"))}
    assert len(answers) == 1


def test_a_look_that_fails_still_opens_the_dashboard(lab: Lab, monkeypatch: pytest.MonkeyPatch) -> None:
    """The link has been used by the time the page is looked for: whatever goes wrong there, the
    person is in, on the page a link with nothing remembered lands on."""
    def broken(*a: Any, **k: Any) -> Any:
        raise OSError("planted")

    ask(lab, f"/{lab.s}/runs/{lab.captured}")
    url = link(lab)
    for name in ("system", "run"):
        monkeypatch.setattr(served(lab), name, broken)
    reply = opened(url)
    assert reply.status == 302 and reply.header("set-cookie") and reply.header("location") == "/"


# ---- the page the person asked for, and no other web site

@pytest.mark.parametrize("site", ["cross-site", "same-site"])
def test_a_page_another_web_site_asks_for_is_not_remembered(lab: Lab, site: str) -> None:
    """Neither another site nor a program on another port of this machine (`same-site`) changes
    where the person's link lands."""
    page = lab.backend.pages[1].removeprefix(lab.origin)
    ask(lab, page)
    for _ in range(20):
        ask(lab, f"/{lab.s}/setup", **{"Sec-Fetch-Site": site})
    assert lands(lab) == page
    ask(lab, f"/{lab.s}/setup", **{"Sec-Fetch-Site": site})
    assert lands(lab) == "/"


def test_a_link_followed_on_the_servers_own_page_is_remembered(lab: Lab) -> None:
    """A dashboard whose session has ended: the page followed there is the person's own asking."""
    page = f"/{lab.s}/setup"
    ask(lab, page, **{"Sec-Fetch-Site": "same-origin"})
    assert lands(lab) == page


def test_a_mistyped_address_and_many_more_leave_a_bounded_list(lab: Lab) -> None:
    """What names nothing here is passed over for the page asked for before it, and the server
    keeps no more than a few addresses however many are asked for."""
    page = lab.backend.pages[1].removeprefix(lab.origin)
    ask(lab, page)
    for n in range(3):
        ask(lab, f"/{lab.s}/runs/no-such-run-{n}")
    assert lands(lab) == page
    for n in range(500):
        ask(lab, f"/{lab.s}/runs/no-such-run-{n}")
    app = lab.backend._running._server.app
    held = [value for one in (app, served(lab)) for name, value in vars(one).items() if "asked" in name and hasattr(value, "__len__")]
    assert held and all(len(one) <= 16 for one in held), [len(one) for one in held]


@pytest.mark.parametrize("path", ["//example.invalid/{s}/changes", "/\\example.invalid/{s}/changes", "/%2F%2Fexample.invalid/changes",
                                  "/{s}/runs/%0d%0aLocation:%20http:%2F%2Fexample.invalid", "/{s}/runs/..%2F..%2F%2Fexample.invalid",
                                  "/{s}/changes?next=//example.invalid"])
def test_what_is_remembered_never_leads_off_this_server(lab: Lab, path: str) -> None:
    send("GET", lab.origin + path.format(s=lab.s), dict(PAGE), None)
    where = lands(lab)
    split = urllib.parse.urlsplit(where)
    assert where[:1] == "/" and where[1:2] not in ("/", "\\") and not split.netloc and not split.scheme, where
    assert "\r" not in where and "\n" not in where


# ---- what uses the one-time link up

def test_a_head_uses_nothing_and_changes_nothing(lab: Lab) -> None:
    page = lab.backend.pages[1].removeprefix(lab.origin)
    ask(lab, page)
    url = link(lab)
    for _ in range(3):
        reply = send("HEAD", url, {}, None)
        assert reply.header("set-cookie") is None and reply.header("location") is None, "a HEAD opened a session"
    send("HEAD", lab.origin + f"/{lab.s}/setup", dict(PAGE), None)
    reply = opened(url)
    assert reply.status == 302 and reply.header("set-cookie"), "a HEAD used the link up"
    assert reply.header("location") == page, "a HEAD changed which page is remembered"


@pytest.mark.parametrize("marks", AHEAD.values(), ids=AHEAD.keys())
def test_a_page_asked_for_ahead_of_time_uses_nothing_and_changes_nothing(lab: Lab, marks: dict[str, str]) -> None:
    """The link and the remembered page are as they were. The answer is no success, so a browser
    that asks ahead drops it and asks again when the person opens the page."""
    page = lab.backend.pages[1].removeprefix(lab.origin)
    ask(lab, page)
    url = link(lab)
    for reply in (send("GET", url, {**PAGE, **marks}, None), ask(lab, f"/{lab.s}/setup", **marks)):
        assert reply.header("set-cookie") is None and reply.header("location") is None
        assert reply.status == 503, reply.status
        words = words_of(reply.text)
        assert USED_OR_OLD not in words and "Reload" in words, words
    reply = opened(url)
    assert reply.status == 302 and reply.header("set-cookie"), "a request made ahead of time used the link up"
    assert reply.header("location") == page


def test_the_page_opened_after_it_was_asked_for_ahead_is_remembered(lab: Lab) -> None:
    page = f"/{lab.s}/setup"
    ask(lab, page, **AHEAD["chrome-prerender"])
    ask(lab, page)
    assert lands(lab) == page


def test_a_signed_in_browser_that_asks_ahead_uses_no_link_either(lab: Lab) -> None:
    url, cookie = link(lab), lab.cookie()
    reply = send("GET", url, {**PAGE, **AHEAD["chrome-prerender"], "Cookie": cookie}, None)
    assert reply.header("set-cookie") is None
    assert opened(url).header("set-cookie"), "the link was used up"
