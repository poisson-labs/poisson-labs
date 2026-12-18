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


def test_two_fields_named_by_two_keys_are_both_kept() -> None:
    """Two fields named by two different key values have one stand-in: both fields are kept."""
    other = "sk-srothermadeupkey1111111111111111"
    made = mask({}, {KEY: {"plan": "pro"}, other: {"plan": "free"}})["tool_calls"][0]["result"]
    assert len(made) == 2 and sorted(held["plan"] for held in made.values()) == ["free", "pro"], made
    assert KEY not in json.dumps(made) and other not in json.dumps(made)


def test_a_whole_number_written_with_a_point_stays_a_number() -> None:
    """`4242424242424242.0` is masked as the whole number it is, and stays a float; a number
    that is no whole number is left."""
    put = mask({"card": 4242424242424242.0, "rate": 12.5})["tool_calls"][0]["arguments"]
    assert isinstance(put["card"], float) and put["card"] != 4242424242424242.0 and put["card"].is_integer()
    assert put["rate"] == 12.5


def test_the_same_number_is_the_same_stand_in_and_two_are_two() -> None:
    put = mask({"a": 1234567890, "b": [1234567890, 1234567891, -1234567890]})["tool_calls"][0]["arguments"]
    assert put["b"][0] == put["a"] and put["b"][1] != put["a"] and put["b"][2] == -put["a"], put
    assert 1234567890 not in (put["a"], put["b"][1])


def test_a_number_that_is_its_own_first_stand_in_is_still_masked() -> None:
    """The first stand-in of a ten-digit number is 1000000001: that number itself gets another."""
    put = mask({"a": 1000000001})["tool_calls"][0]["arguments"]["a"]
    assert put != 1000000001 and isinstance(put, int) and len(str(put)) == 10


def test_an_ip_address_of_three_groups_or_more_is_still_masked() -> None:
    made = mask({}, turns=["I connect from 2001:db8:85a3::8a2e:370:7334 and from 10.20.30.40."])
    assert "2001:db8:85a3::8a2e:370:7334" not in made["turns"][0] and "10.20.30.40" not in made["turns"][0]
    assert made["masked"]["ip"] == 2


def test_every_ip_address_stand_in_is_its_own() -> None:
    made = mask({"hosts": [f"10.1.{n // 250}.{n % 250 + 1}" for n in range(900)]})["tool_calls"][0]["arguments"]["hosts"]
    assert len(set(made)) == 900 and all(ipaddress.IPv4Address(one) for one in made)


def test_with_the_text_kept_a_key_that_names_a_field_is_still_removed() -> None:
    """With a person's word to keep the customer's text, a number stays and a key's value goes,
    also where it names a field."""
    masks = importlib.import_module("poisson_labs.server._mask")
    doc = {"turns": [], "tool_calls": [{"name": "lookup", "arguments": {"account": 1234567890}, "result": {KEY: EMAIL}}]}
    made = masks.mask_case(doc, keep_customer_text=True, environ={"SR_MADE_UP_API_KEY": KEY})["tool_calls"][0]
    assert made["arguments"] == {"account": 1234567890} and KEY not in json.dumps(made) and EMAIL in json.dumps(made)


CARDS = [4242424242424242, 5555555555554444, 378282246310005, 4222222222222, 6011000990139424009]


@pytest.mark.parametrize("number", CARDS, ids=[f"{len(str(n))}-digits-{str(n)[0]}" for n in CARDS])
def test_a_card_number_held_as_a_whole_number_gets_a_stand_in_that_holds_its_check(number: int) -> None:
    """A card number in a JSON number: its stand-in is a whole number of its length that holds
    the card check, as the stand-in of the same number written as text does."""
    masks = importlib.import_module("poisson_labs.server._mask")
    assert masks.luhn_ok(str(number))
    put = mask({"card": number})["tool_calls"][0]["arguments"]["card"]
    assert isinstance(put, int) and put != number and len(str(put)) == len(str(number)), f"{number} became {put!r}"
    assert masks.luhn_ok(str(put)), f"{number} became {put}, which fails the card check"


def test_a_card_number_is_one_stand_in_as_a_whole_number_and_as_text() -> None:
    """The same sixteen-digit card number as a JSON number, as a float and as text, in one case:
    one stand-in, and another card number gets another."""
    made = mask({"number": 4242424242424242, "text": "4242424242424242", "float": 4242424242424242.0, "said": "card 4242 4242 4242 4242",
                 "other": 5555555555554444, "less": -4242424242424242})["tool_calls"][0]["arguments"]
    assert str(made["number"]) == made["text"] == str(int(made["float"])) == made["said"].removeprefix("card "), made
    assert made["less"] == -made["number"] and isinstance(made["float"], float)
    assert made["other"] != made["number"]
    assert mask({"n": 4242424242424242})["masked"]["card"] == 1


def test_the_whole_number_form_alone_gets_the_stand_in_its_text_form_gets() -> None:
    """Asked apart, in two cases, the two forms of one card number get one stand-in."""
    as_number = mask({"card": 4242424242424242})["tool_calls"][0]["arguments"]["card"]
    as_text = mask({"card": "4242424242424242"})["tool_calls"][0]["arguments"]["card"]
    assert str(as_number) == as_text, (as_number, as_text)


def test_a_long_number_that_is_no_card_number_is_masked_as_before() -> None:
    """A whole number that fails the card check keeps its length and is never itself."""
    made = mask({"a": 1234567890123456, "b": 1234567890123456, "c": 9876543210})["tool_calls"][0]["arguments"]
    assert made["a"] == made["b"] != 1234567890123456 and len(str(made["a"])) == 16 and len(str(made["c"])) == 10


def _luhn(digits: str) -> bool:
    total = 0
    for place, char in enumerate(reversed(digits)):
        digit = int(char)
        if place % 2 == 1:
            digit = digit * 2 - 9 if digit * 2 > 9 else digit * 2
        total += digit
    return total % 10 == 0


#: Card numbers that are the masker's own first stand-ins, at sixteen and at fifteen digits, and
#: card numbers of every other length a card has.
OWN_STAND_INS = ("4000000000000010", "400000000000014")
OTHER_LENGTHS = ("4222222222222", "378282246310005", "6304000000000000000")


@pytest.mark.parametrize("card", OWN_STAND_INS + OTHER_LENGTHS)
@pytest.mark.parametrize("form", ["a whole number", "text"])
def test_a_card_number_is_masked_to_another_card_number_of_its_length(card: str, form: str) -> None:
    """A card number, the masker's own stand-in among them, as a whole number and as text: what
    is put in its place is a different number of as many digits that holds the card check."""
    assert _luhn(card), "the test's own number is no card number"
    value: Any = int(card) if form == "a whole number" else card
    made = mask({"card": value})
    put = made["tool_calls"][0]["arguments"]["card"]
    assert type(put) is type(value), f"{value!r} became {put!r}"
    assert str(put) != card, f"the card number {card} was left as it is"
    assert len(str(put)) == len(card) and str(put).isdigit(), f"{card} ({len(card)} digits) became {put!r}"
    assert _luhn(str(put)), f"{card} became {put!r}, which does not hold the card check"
    assert made["masked"]["card"] == 1


def test_a_card_number_is_one_stand_in_as_text_and_as_a_whole_number() -> None:
    """One card number in a case, written both ways, and a second card: the first is the same
    stand-in both times, and the second is another."""
    first, second = OWN_STAND_INS[1], "378282246310005"
    put = mask({"a": int(first), "b": first, "c": second, "d": int(second)})["tool_calls"][0]["arguments"]
    assert str(put["a"]) == put["b"] and str(put["d"]) == put["c"], put
    assert put["b"] not in (first, second) and put["c"] not in (first, second) and put["b"] != put["c"], put
    assert all(_luhn(str(one)) and len(str(one)) == 15 for one in put.values()), put
