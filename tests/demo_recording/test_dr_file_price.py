"""The cap of a recording whose model is priced in poisson.toml alone, under `[model.price]`."""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Any

import pytest

MODEL = "made-up-model-9"
#: $2 a million input tokens, $8 output.
PRICE = "\n[model.price]\ninput = 2.0\noutput = 8.0\n"


def priced_in_the_file(text: str) -> str:
    """The fork's setup file with a model the lab's price table has no row for, and its price."""
    text, put = re.subn(r'(?m)^requested = "[^"]+"', f'requested = "{MODEL}"', text)
    assert put == 1, "the fork's [model] table has moved"
    return text + PRICE


@pytest.mark.server
def test_a_recording_is_held_to_the_files_price(worlds: Any) -> None:
    """One call is held at a request of 32 KiB and at the most output any of the provider's models
    gives, at the file's price. Under a cap below that the plan is not ready; at the cap it names, it is."""
    world = worlds(setup_edit=priced_in_the_file)
    plan = world.planned_pilot(cap_usd="1.80")
    told = plan["not_ready"] or {}
    assert plan["ready"] is False and told["reason"] == "cap_under_hold", told
    assert told["names"] == [MODEL] and Decimal(told["held_usd"]) == Decimal("1.86368"), told
    again = world.planned_pilot(cap_usd=told["fits_usd"])
    assert again["ready"] is True, again["not_ready"]
