"""The cap of a fix check whose model is priced in poisson.toml alone, under `[model.price]`."""

from __future__ import annotations

import re
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

import f15_support

MODEL = "made-up-model-9"
#: $2 a million input tokens, $8 output.
PRICE = "\n[model.price]\ninput = 2.0\noutput = 8.0\n"


def priced_in_the_file(built: Path) -> None:
    """The fixture's setup file with a model the lab's price table has no row for, and its price:
    committed and accepted as its own text was, with every run of the fixture on the new commit as it
    was on the one before."""
    repo, setup = built / "repo", built / "repo" / "poisson.toml"
    before = f15_support.head(repo)
    text, put = re.subn(r'(?m)^requested = "[^"]+"', f'requested = "{MODEL}"', setup.read_text(encoding="utf-8"))
    assert put == 1, "the fixture's [model] table has moved"
    setup.write_text(text + PRICE, encoding="utf-8")
    f15_support.git(repo, "add", "--", "poisson.toml")
    f15_support.git(repo, "-c", "user.name=Fixture Author", "-c", "user.email=fixture@example.invalid", "commit", "-q", "-m",
                    "price the model in the setup")
    f15_support._accept(built, setup)
    after = f15_support.head(repo)

    def moved(m: dict) -> None:
        for held in [run.get("commit") for run in m["prove"]["runs"]] + [m["prove"]["baseline"].get("commit")]:
            if isinstance(held, dict) and held.get("sha") == before:
                held["sha"] = after

    f15_support.edit_manifest(built, moved)


@pytest.mark.server
def test_a_fix_check_is_held_to_the_files_price(worlds: Any) -> None:
    """One call is held at a request of 32 KiB and at the most output any of the provider's models
    gives, at the file's price. Under a cap below that the plan is not ready; at the cap it names, it is."""
    world = worlds(mutate=priced_in_the_file)
    told = world.planned(cap_usd="1.80")["not_ready"] or {}
    assert told.get("reason") == "cap_under_hold", told
    assert told["names"] == [MODEL] and Decimal(told["held_usd"]) == Decimal("1.86368"), told
    plan = world.planned(cap_usd=told["fits_usd"])
    assert plan["ready"] is True, plan["not_ready"]
