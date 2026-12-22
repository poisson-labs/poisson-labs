"""An address that names the system by its id opens the same page as the one that names it by
its name.

The `verdict` tool gives a change's address with the system's id in it. The dashboard's pages
read by the system's name, so that address is taken to the name's own address before anything
is read: the change it names opens, and the address bar holds the name.
"""

from __future__ import annotations

import pytest

import d_support as d
from d_support import S, SWAP, Dash, Standin


def system_id(standin: Standin) -> str:
    held = standin.lists["/systems"]["items"][0]
    assert held["name"] == S and held["id"].startswith("sys_") and held["id"] != S
    return held["id"]


def test_a_changes_address_by_the_systems_id_opens_the_change(dash: Dash, standin: Standin) -> None:
    page = dash.open(f"/{system_id(standin)}/changes/{d.number_of(SWAP)}", ready="P2")
    assert d.state(page) == "read", d.main_text(page)[:400]
    assert "not on this machine" not in d.main_text(page)
    assert d.path_of(page) == d.change_route(SWAP)
    held = d.comparison(standin, SWAP)
    d.part(page, "how-sure").click()                # the verdict's sheet is inside "How sure"
    assert d.text_of(d.part(page, "badge", d.part(page, "verdict-line"))) == held["verdict"]


@pytest.mark.parametrize("tail, ready", [("/changes", "P1"), ("/runs", "P3"), ("", "P1")])
def test_any_page_by_the_systems_id_opens_by_its_name(dash: Dash, standin: Standin, tail: str, ready: str) -> None:
    page = dash.open(f"/{system_id(standin)}{tail}", ready=ready)
    assert d.path_of(page) == f"/{S}{tail or '/changes'}"


def test_an_id_no_system_has_is_left_as_it_is(dash: Dash, standin: Standin) -> None:
    page = dash.open("/sys_nobody00000000000000000000/changes/1", ready="P2")
    assert d.path_of(page) == "/sys_nobody00000000000000000000/changes/1" and d.state(page) != "read"


def test_with_two_systems_the_id_opens_its_own_system(dash: Dash, standin: Standin) -> None:
    other = d.second_system(standin)
    page = dash.open(f"/{other['id']}/changes", ready="P1")
    assert d.path_of(page) == f"/{other['name']}/changes"
