"""The masker of a production case: what it leaves in the clear and what it puts in a value's
place. It is reached only through a production case, which this version keeps switched off."""

from __future__ import annotations

import importlib
import ipaddress
import json
from typing import Any

import pytest

EMAIL = "jane.roe@example.test"
KEY = "sk-srmadeupkey00000000000000000000"


def mask(arguments: Any, result: Any = None, turns: Any = ()) -> dict[str, Any]:
    masks = importlib.import_module("poisson_labs.server._mask")
    doc = {"turns": list(turns), "tool_calls": [{"name": "lookup", "arguments": arguments, "result": result}]}
    return masks.mask_case(doc, keep_customer_text=False, environ={"SR_MADE_UP_API_KEY": KEY})


@pytest.mark.parametrize(("what", "value"), [("a customer's address", EMAIL), ("a key's value", KEY), ("a card number", "4242424242424242")])
def test_a_value_that_names_a_field_is_masked_as_any_other(what: str, value: str) -> None:
    """A tool's result keyed by a customer's address, a card number or a key: the masked case
    holds none of them, as it holds none where they are a field's value."""
    made = mask({"by": "id"}, {value: {"plan": "pro"}})
    assert value not in json.dumps(made), f"the masked case still holds {what}, where it named a field"


@pytest.mark.parametrize("number", [1234567890, -1234567890, 4242424242424242])
def test_a_long_whole_number_stays_a_whole_number_of_its_length(number: int) -> None:
    """A whole number long enough to be masked: its stand-in is a whole number still, as long
    as the one it stands for, and never the number itself."""
    put = mask({"account": number})["tool_calls"][0]["arguments"]["account"]
    assert put != number
    assert isinstance(put, int) and len(str(abs(put))) == len(str(abs(number))), (
        f"{number} became {put!r} ({type(put).__name__})")


def test_every_ip_address_stand_in_is_an_address() -> None:
    """A case with three hundred different addresses: every stand-in is an IPv4 address."""
    made = mask({"hosts": [f"10.1.{n // 250}.{n % 250 + 1}" for n in range(300)]})["tool_calls"][0]["arguments"]["hosts"]
    bad = []
    for one in made:
        try:
            ipaddress.IPv4Address(one)
        except ValueError:
            bad.append(one)
    assert bad == [], f"{len(bad)} of 300 stand-ins are no address, the first {bad[:2]}"


def test_a_bank_account_stand_in_is_one_a_form_takes() -> None:
    """A bank account number's stand-in holds its own check, as a card number's does."""
    masks = importlib.import_module("poisson_labs.server._mask")
    iban = "GB82 WEST 1234 5698 7654 32"
    assert masks.iban_ok(iban)
    put = masks.Masker().text(f"pay to {iban} today")
    stood = put.removeprefix("pay to ").removesuffix(" today")
    assert iban not in put and masks.iban_ok(stood), f"the stand-in {stood!r} fails the bank account check"


@pytest.mark.parametrize("text", ["values[1::2] are kept", "call std::cafe(x) first", "use a::b here"])
def test_code_with_two_colons_is_no_ip_address(text: str) -> None:
    """A slice or a qualified name in a customer's turn is left as written and counted as no
    address."""
    made = mask({}, turns=[text])
    assert made["turns"] == [text] and made["masked"]["ip"] == 0, f"{text!r} became {made['turns'][0]!r}, ip={made['masked']['ip']}"
