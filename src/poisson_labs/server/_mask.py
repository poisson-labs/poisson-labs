"""Masking a production conversation by code.

Emails, phone numbers, card numbers, bank account numbers, IP addresses, key-shaped text and
other long numbers become fixed stand-ins, the same value always the same stand-in within one
case. Names and anything else written in words are not found. Everything happens in memory.

A value is masked wherever it stands: in a turn, in a field's value, and where it names a field.
A whole number that is masked stays a whole number of its length, so a JSON field keeps its type.
Every stand-in is a value of its kind: an address is an address, a card number and a bank account
number hold their own checks.
"""

from __future__ import annotations

import ipaddress
import re
from typing import Any

KINDS = ("email", "phone", "card", "iban", "ip", "key_shaped", "long_number")
KEY_REMOVED = "[key-shaped text removed]"

_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
_IBAN = re.compile(r"(?<![A-Za-z0-9])[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){2,7}(?: ?[A-Z0-9]{1,3})?(?![A-Za-z0-9])")
_CARD = re.compile(r"(?<!\d)\d(?:[ -]?\d){12,18}(?!\d)")
_IPV4 = re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?!\d)(?!\.\d)")
_IPV6 = re.compile(r"(?<![A-Za-z0-9_:.])(?:[0-9A-Fa-f]{0,4}:){2,7}[0-9A-Fa-f]{0,4}(?![A-Za-z0-9_:])")
_KEY_RUN = re.compile(r"(?<![A-Za-z0-9_-])[A-Za-z0-9_-]{32,}(?![A-Za-z0-9_-])")
_KEY_PREFIX = re.compile(r"(?<![A-Za-z0-9_-])(?:sk-|xox[a-z]?-|ghp_|AKIA)[A-Za-z0-9_-]{4,}")
_PHONE = re.compile(r"(?<![\d+])(?:\+\d|\(?\d)[\d ().-]{5,}\d(?!\d)")
_LONG = re.compile(r"(?<!\d)\d{9,}(?!\d)")


def luhn_ok(digits: str) -> bool:
    total = 0
    for place, char in enumerate(reversed(digits)):
        digit = int(char)
        if place % 2 == 1:
            digit = digit * 2 - 9 if digit * 2 > 9 else digit * 2
        total += digit
    return total % 10 == 0


def iban_ok(value: str) -> bool:
    text = value.replace(" ", "").upper()
    if not 15 <= len(text) <= 34:
        return False
    moved = text[4:] + text[:4]
    return int("".join(str(int(char, 36)) for char in moved)) % 97 == 1


def _digits(text: str) -> str:
    return "".join(char for char in text if char.isdigit())


def _is_card(text: str) -> bool:
    digits = _digits(text)
    return 13 <= len(digits) <= 19 and luhn_ok(digits)


def _is_ipv4(text: str) -> bool:
    return all(int(part) <= 255 for part in text.split("."))


def _is_ipv6(text: str) -> bool:
    """An IPv6 address as a person's machine has one: at least three groups of digits. Two
    groups about a double colon (`1::2`, `a::b`) are a slice or a qualified name in code far
    more often than an address, and are left as written."""
    try:
        ipaddress.IPv6Address(text)
    except ValueError:
        return False
    return len([group for group in text.split(":") if group]) >= 3


def _is_key_run(text: str) -> bool:
    return any(c.isalpha() for c in text) and any(c.isdigit() for c in text)


def _is_phone(text: str) -> bool:
    return 7 <= len(_digits(text)) <= 15


#: The table of detectors, in the order a value is tried: the most specific kinds first,
#: then a phone number, then another long number. Each row: the kind, the stand-in's own counter,
#: how it is found, the check a find has to hold, and what makes two finds the same value.
DETECTORS: tuple[tuple[str, str, re.Pattern[str], Any, Any], ...] = (
    ("email", "email", _EMAIL, None, str.lower),
    ("iban", "iban", _IBAN, iban_ok, lambda t: t.replace(" ", "").upper()),
    ("card", "card", _CARD, _is_card, _digits),
    ("ip", "ipv4", _IPV4, _is_ipv4, str),
    ("ip", "ipv6", _IPV6, _is_ipv6, str.lower),
    ("key_shaped", "key", _KEY_PREFIX, None, str),
    ("key_shaped", "key", _KEY_RUN, _is_key_run, str),
    ("phone", "phone", _PHONE, _is_phone, lambda t: ("+" if t.strip().startswith("+") else "") + _digits(t)),
    ("long_number", "long_number", _LONG, None, str),
)
#: With the customer's text kept, key-shaped text is still removed.
KEYS_ONLY = ("key_shaped",)


_IPV4_BLOCKS = ("192.0.2", "198.51.100", "203.0.113")


def card_stand_in(n: int, length: int = 16) -> str:
    """The `n`th card number stand-in of `length` digits (13 to 19): one that holds the card
    check. A card number gets the stand-in of its own length, as text and as a whole number."""
    body = f"400000{n % 10 ** (length - 7):0{length - 7}d}"
    check = next(str(d) for d in range(10) if luhn_ok(body + str(d)))
    return body + check


def stand_in(counter: str, n: int, found: str) -> str:
    """The stand-in for the `n`th different value of a kind."""
    if counter == "email":
        return f"customer-{n}@example.com"
    if counter == "phone":
        return f"+1-555-{n:07d}"
    if counter == "card":
        return card_stand_in(n, len(_digits(found)))
    if counter == "iban":
        body = f"{n:012d}"
        check = 98 - int(body + "".join(str(int(char, 36)) for char in "XX00")) % 97
        return f"XX{check:02d}{body}"
    if counter == "ipv4":
        # The three blocks kept for documentation, 254 hosts each, then private addresses.
        block, host = divmod(n - 1, 254)
        if block < len(_IPV4_BLOCKS):
            return f"{_IPV4_BLOCKS[block]}.{host + 1}"
        rest = n - 1 - 254 * len(_IPV4_BLOCKS)
        return f"10.{rest // 65536 % 256}.{rest // 256 % 256}.{rest % 256}"
    if counter == "ipv6":
        return f"2001:db8::{n:x}" if n <= 0xFFFF else f"2001:db8::{n >> 16:x}:{n & 0xFFFF:x}"
    if counter == "key":
        return KEY_REMOVED
    return f"{n:0{len(found)}d}"


class Masker:
    """One case's masking: the same value is the same stand-in everywhere in the case, and two
    values are two. `counts` counts different values, by kind."""

    def __init__(self, key_values: Any = (), keep: bool = False) -> None:
        self.keys = sorted({str(v) for v in key_values if isinstance(v, str) and len(v) >= 6}, key=len, reverse=True)
        self.kinds = KEYS_ONLY if keep else KINDS
        self.seen: dict[tuple[str, str], str] = {}
        self.nth: dict[tuple[str, str], int] = {}
        self.numbers: dict[str, int] = {}
        self.whole: dict[str, int] = {}
        self.values: dict[str, set[str]] = {kind: set() for kind in KINDS}

    def counts(self) -> dict[str, int]:
        return {kind: len(self.values[kind]) for kind in KINDS}

    def _stand_in(self, kind: str, counter: str, same: str, found: str) -> str:
        self.values[kind].add(same)
        if (counter, same) not in self.seen:
            n = self.numbers.get(counter, 0) + 1
            put = stand_in(counter, n, found)
            # A card number that is itself the next stand-in would be left as written: it
            # takes the one after, and so does every later value.
            while counter == "card" and _digits(put) == same:
                n += 1
                put = stand_in(counter, n, found)
            self.numbers[counter] = self.nth[(counter, same)] = n
            self.seen[(counter, same)] = put
        return self.seen[(counter, same)]

    def text(self, text: str) -> str:
        """One string, masked. A place is taken by the first kind of the table that finds it."""
        taken: list[tuple[int, int, str]] = []

        def free(start: int, end: int) -> bool:
            return all(end <= a or start >= b for a, b, _ in taken)

        for value in self.keys:                       # the value of a key variable, wherever it is
            start = text.find(value)
            while start != -1:
                if free(start, start + len(value)):
                    taken.append((start, start + len(value), self._stand_in("key_shaped", "key", value, value)))
                start = text.find(value, start + len(value))
        for kind, counter, pattern, holds, same in DETECTORS:
            if kind not in self.kinds:
                continue
            for found in pattern.finditer(text):
                if free(found.start(), found.end()) and (holds is None or holds(found.group(0))):
                    taken.append((found.start(), found.end(), self._stand_in(kind, counter, same(found.group(0)), found.group(0))))
        out, at = [], 0
        for start, end, put in sorted(taken):
            out += [text[at:start], put]
            at = end
        return "".join(out) + text[at:]

    def number(self, value: int) -> int:
        """A whole number, masked when its digits are one of the kinds: its stand-in is a whole
        number with as many digits and the same sign, the same number always the same stand-in,
        and never the number itself."""
        digits = str(abs(value))
        masked = self.text(digits)
        if masked == digits:
            return value
        if digits not in self.whole and masked == self.seen.get(("card", digits)):
            # A card number: the stand-in its text form has in this case, which is of the
            # number's own length, holds the card check and is never the number itself.
            put = int(masked)
            if put not in self.whole.values():
                self.whole[digits] = put
        if digits not in self.whole:
            taken = set(self.whole.values())
            n = len(taken) + 1
            while True:
                put = 10 ** (len(digits) - 1) + n % (9 * 10 ** (len(digits) - 1))
                if put not in taken and put != abs(value):
                    break
                n += 1
            self.whole[digits] = put
        return -self.whole[digits] if value < 0 else self.whole[digits]

    def value(self, value: Any) -> Any:
        """A JSON value, masked: every string in it, a field's name as its value is, and a whole
        number long enough to be one of the kinds. Every value keeps its JSON type."""
        if isinstance(value, str):
            return self.text(value)
        if isinstance(value, bool) or value is None:
            return value
        if isinstance(value, int):
            return self.number(value)
        if isinstance(value, float):
            # A whole number written with a point is masked as the whole number it is.
            if value.is_integer() and abs(value) < 2 ** 53:
                return float(self.number(int(value)))
            return value
        if isinstance(value, list):
            return [self.value(one) for one in value]
        if isinstance(value, dict):
            masked: dict[str, Any] = {}
            for key, held in value.items():
                name = base = self.text(str(key))
                again = 1
                while name in masked:       # two names with one stand-in: both fields are kept
                    again += 1
                    name = f"{base} ({again})"
                masked[name] = self.value(held)
            return masked
        return value


_KEY_NAME = re.compile(r"(KEY|TOKEN|SECRET|PASSWORD)", re.IGNORECASE)


def _turn_text(turn: Any) -> str | None:
    if isinstance(turn, str):
        return turn
    if isinstance(turn, dict) and isinstance(turn.get("text"), str):
        return turn["text"]
    return None


def mask_case(conversation: Any, *, keep_customer_text: bool, environ: Any) -> dict[str, Any]:
    """`engines.case_masker`: Trace's conversation document's customer turns and tool
    calls, masked in memory, and the counts of different values by kind. With the customer's
    text kept, only key-shaped text and the values of key variables are taken out."""
    doc = conversation if isinstance(conversation, dict) else {}
    keys = [str(v) for k, v in dict(environ or {}).items() if v and _KEY_NAME.search(str(k))]
    masker = Masker(keys, keep=bool(keep_customer_text))
    turns = [masker.text(t) for t in (_turn_text(turn) for turn in doc.get("turns") or []) if t is not None]
    calls, seen = [], {}
    for call in doc.get("tool_calls") or []:
        if not isinstance(call, dict) or not isinstance(call.get("name"), str):
            continue
        seen[call["name"]] = seen.get(call["name"], 0) + 1
        calls.append({"name": call["name"], "arguments": masker.value(call.get("arguments")), "result": masker.value(call.get("result")),
                      "occurrence": seen[call["name"]]})
    return {"turns": turns, "tool_calls": calls, "masked": masker.counts()}
