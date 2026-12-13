"""Bars the network in a Python process that has this folder first on its path (F1.38): making a
socket of any family but the machine's own (`AF_UNIX`) and every name lookup raise. Lane E runs
each step that needs no install this way, and holds the output to what it is with the network
allowed. A socket of the machine's own family reaches no network: Python's event loop makes a
pair of them to wake itself, so a terminal app could not open if they were refused."""

import socket

_OWN = getattr(socket, "AF_UNIX", None)


def _refuse(*args, **kwargs):
    raise OSError("F1's tests bar the network at this step")


class _NoSocket(socket.socket):
    def __init__(self, family=-1, *args, **kwargs):
        if _OWN is None or family != _OWN:
            _refuse()
        super().__init__(family, *args, **kwargs)


socket.socket = _NoSocket
for _name in ("create_connection", "create_server", "fromfd", "getaddrinfo", "gethostbyname",
              "gethostbyname_ex", "gethostbyaddr", "getnameinfo"):
    setattr(socket, _name, _refuse)
