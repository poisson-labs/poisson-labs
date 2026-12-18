"""Setup: what the page says of a person's accept, and what Accept on one change sends.

The server's setup answer holds the file's digest (`sha256`), when a person accepted a file
(`accepted_at`) and which file that was (`accepted_sha256`). The time is said only of the file as
it stands: when the two digests differ the file was edited since, and the page says it is not
accepted as it stands. Accept on one proposed change names the file the change was shown against
(`setup_sha256`). When the server refuses it because the file is not accepted, or has changed,
the page says the server's sentence on that change, offers the command the server names, and
leaves the change where it is.
"""

from __future__ import annotations

from typing import Any

import pytest

import d_support as d
from d_support import ROUTES, S, Dash, Standin

OTHER = "0" * 64
UNACCEPTED = ("poisson.toml has not been accepted by a person as it stands, so a change to it cannot be accepted on its own. "
              "Accept the file first, with poisson approve.")
MOVED = "poisson.toml has changed since this change was shown. Look at the pending changes again."


def fact(page: Any, key: str) -> str:
    return d.text_of(page.locator(f'main [data-fact="{key}"] [data-piece="value"]'))


def refusal(reason: str, sentence: str, next_: str | None) -> dict:
    return {"schema": "poisson.api.error/1", "error": "refused", "reason": reason, "sentence": sentence, "next": next_}


def test_setup_says_when_the_file_as_it_stands_was_accepted(dash: Dash, standin: Standin) -> None:
    """A file whose digest is the accepted one: the band says when it was accepted."""
    setup = standin.get(f"/systems/{S}/setup")
    assert setup["accepted_at"] and setup["accepted_sha256"] == setup["sha256"], "the stand-in's file is not an accepted one"
    page = dash.open(ROUTES["P10"], ready="P10")
    said = fact(page, "accepted")
    assert "not accepted" not in said and "not recorded" not in said and "2026" in said, said
    assert d.part(page, "not-accepted").count() == 0


def test_setup_does_not_say_accepted_of_a_file_edited_since(dash: Dash, standin: Standin) -> None:
    """A file edited after it was accepted (its digest is not the accepted one): the band says
    it is not accepted as it stands, and says no time."""
    standin.get(f"/systems/{S}/setup").update(accepted_sha256=OTHER)
    page = dash.open(ROUTES["P10"], ready="P10")
    said = fact(page, "accepted")
    assert said == "not accepted as it stands", said
    assert "2026" not in said and "Nov" not in said, said


def test_setup_says_not_recorded_of_a_file_never_accepted(dash: Dash, standin: Standin) -> None:
    """A file no person accepted: no time, as before."""
    standin.get(f"/systems/{S}/setup").update(accepted_at=None, accepted_sha256=None)
    page = dash.open(ROUTES["P10"], ready="P10")
    assert fact(page, "accepted") == "not recorded"


@pytest.mark.scene("behind")
def test_accept_names_the_file_the_change_was_shown_against(dash: Dash, standin: Standin) -> None:
    """Accept on a change sends the digest of the file the page read, and the accepted change
    leaves the page."""
    digest = standin.get(f"/systems/{S}/setup")["sha256"]
    change = standin.lists[f"/systems/{S}/setup/changes"]["items"][0]["id"]
    page = dash.open(ROUTES["P10"], ready="P10")
    page.locator(f'[data-setup-change="{change}"]').get_by_role("button", name="Accept", exact=True).click()
    page.wait_for_function('id => !document.querySelector(`[data-setup-change="${id}"]`)', arg=change)
    standin.settle()
    sent = standin.calls("O14")
    assert len(sent) == 1 and sent[0].body == {"setup_sha256": digest}, [one.body for one in sent]


@pytest.mark.scene("behind")
@pytest.mark.parametrize(("reason", "sentence", "next_"), [
    ("setup_unaccepted", UNACCEPTED, "poisson approve cs-agents-smoke-3"),
    ("setup_unaccepted", UNACCEPTED, None),
    ("setup_changed", MOVED, None),
])
def test_a_refused_accept_says_why_and_names_the_command(dash: Dash, standin: Standin, reason: str, sentence: str,
                                                         next_: str | None) -> None:
    """The server refuses an accept of one change (the file is not accepted as it stands, or
    has changed since the change was shown): the change stays on the page with the server's
    sentence, the approve command where the server names one, and Skip still to hand."""
    standin.get(f"/systems/{S}/setup").update(accepted_sha256=OTHER)
    change = standin.lists[f"/systems/{S}/setup/changes"]["items"][0]["id"]
    standin.answer("POST", f"/systems/{S}/setup/changes/[^/]+/accept", 409, refusal(reason, sentence, next_))
    page = dash.open(ROUTES["P10"], ready="P10")
    sheet = page.locator(f'[data-setup-change="{change}"]')
    sheet.get_by_role("button", name="Accept", exact=True).click()
    said = d.part(page, "accept-refused", sheet)
    said.wait_for()
    standin.settle()
    assert d.words(sentence) in d.text_of(said)
    assert reason != "setup_unaccepted" or "poisson approve" in d.text_of(said)
    assert [one.get_attribute("data-copy") for one in said.locator("[data-copy]").all()] == ([next_] if next_ else [])
    assert sheet.count() == 1 and sheet.get_by_role("button", name="Skip", exact=True).is_enabled()
    assert sheet.get_by_role("button", name="Accept", exact=True).is_disabled()
    assert len(standin.calls("O14")) == 1
