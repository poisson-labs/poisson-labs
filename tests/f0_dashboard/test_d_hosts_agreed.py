"""A plan whose run would send a key somewhere a person has not agreed to says so on its page in
the server's own words, with Start disabled; once agreed, the page shows where each key goes
and the file a key is read from, as the plan's own lines say it."""

from __future__ import annotations

import d_support as d
from d_support import Dash, Standin

ASKED = ("This run would send OPENAI_API_KEY to https://proxy.example/v1 as OpenAI's key, and that is not OpenAI's own address. "
         "Nothing is sent until you agree: poisson approve cs-agents-smoke-7.")
AGREED = "OPENAI_API_KEY goes to https://proxy.example/v1, which is not OpenAI's own address: agreed 2026-12-15."
FROM_FILE = "OPENAI_API_KEY is read from .env, line 3."
CAP = "The cap counts model calls; your agent's own tool hosts are not counted."


def test_a_plan_held_back_for_an_address_says_it_and_cannot_be_started(dash: Dash, standin: Standin) -> None:
    plan = d.planned(standin, ready=False, not_ready={
        "reason": "hosts_unagreed", "sentence": ASKED, "next": "poisson approve cs-agents-smoke-7", "names": ["OPENAI_API_KEY"],
        "hosts": [{"name": "openai", "url": "https://proxy.example/v1", "env": "OPENAI_API_KEY"}]})
    page = dash.open(d.run_route(plan["name"]), ready="P4")
    assert ASKED in d.main_text(page)
    start = page.get_by_role("button", name="Start", exact=True)
    assert start.is_disabled()
    start.dispatch_event("click")
    standin.settle()
    assert standin.calls("O24") == []
    assert page.locator('[data-fact="keys"]').count() == 0, "nothing is agreed, so the page lists no agreed address"


def test_an_agreed_address_and_the_file_a_key_is_read_from_are_on_the_plans_page(dash: Dash, standin: Standin) -> None:
    plan = d.planned(standin)
    plan["says"] = [CAP, AGREED, FROM_FILE]
    page = dash.open(d.run_route(plan["name"]), ready="P4")
    shown = d.text_of(d.fact(page, "keys"))
    assert AGREED in shown and FROM_FILE in shown, shown
    assert CAP not in shown, "the keys row holds only the plan's lines about keys"


def test_a_plan_with_no_line_about_keys_has_no_keys_row(dash: Dash, standin: Standin) -> None:
    plan = d.planned(standin)
    plan["says"] = [CAP]
    page = dash.open(d.run_route(plan["name"]), ready="P4")
    assert page.locator('[data-fact="keys"]').count() == 0
