"""The cloud address: Poisson Cloud's own, or the one set where `poisson login` is typed.

`poisson login` alone reads the variable. The address a sign-in was made at is kept with it, and
every other command uses that one."""

from __future__ import annotations

import os
import re

VARIABLE = "POISSON_CLOUD_ADDRESS"
PATH = "/api/v1"
DEFAULT = "https://cloud.poissonlabs.ai" + PATH
#: The three ways to write this machine's own address, the only hosts plain http is taken for.
LOOPBACK = ("127.0.0.1", "localhost", "[::1]")
_FORM = re.compile(rf"(https?)://([A-Za-z0-9.-]+|\[[0-9A-Fa-f:.]+\])(?::([0-9]{{1,5}}))?{re.escape(PATH)}")


class NotAnAddress(Exception):
    """The address is refused. The message is the one line said."""


def split(address: str) -> tuple[str, str, int]:
    """An address's scheme, host and port, or `NotAnAddress` for one the lab does not call."""
    found = _FORM.fullmatch(address)
    if found is None or not is_place(found[2], found[3]):
        raise NotAnAddress(f"{VARIABLE}: not a cloud address. It reads like {DEFAULT}.")
    if found[1] == "http" and found[2] not in LOOPBACK:
        raise NotAnAddress(f"{VARIABLE}: plain http is only for this machine (localhost). Use https.")
    return found[1], found[2], int(found[3] or (443 if found[1] == "https" else 80))


def is_place(host: str, port: str | None) -> bool:
    """Whether a host in brackets holds an IPv6 address, and a port, where one is given, is one."""
    if port is not None and not 1 <= int(port) <= 65535:
        return False
    if not host.startswith("["):
        return True
    import ipaddress

    try:
        ipaddress.IPv6Address(host[1:-1])
    except ValueError:
        return False
    return True


def chosen() -> str:
    """The address to sign in at."""
    address = os.environ.get(VARIABLE) or DEFAULT
    split(address)
    return address


def shown(address: str) -> str:
    return address.removesuffix(PATH)
