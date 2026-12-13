"""Put first on a child's import path, this makes the network raise in that child and in every
Python it starts: a connection, a datagram or a name lookup for anything but loopback or a Unix
socket is refused and written down in the file `KD_NETOFF_LOG` names. It reads no key and calls
nothing.
"""

import ipaddress
import os
import socket
import sys

_LOG = os.environ.get("KD_NETOFF_LOG")


def _loopback(host):
    if host is None:
        return True
    if isinstance(host, bytes):
        host = host.decode("ascii", "replace")
    name = str(host).strip("[]").split("%")[0].lower()
    if name in ("localhost", ""):
        return True
    try:
        return ipaddress.ip_address(name).is_loopback
    except ValueError:
        return False


def _note(what):
    if _LOG:
        try:
            with open(_LOG, "a", encoding="utf-8") as f:
                f.write(f"{os.getpid()} {what}\n")
        except OSError:
            pass


def _audit(event, args):
    if event in ("socket.connect", "socket.sendto") and len(args) > 1 and isinstance(args[1], tuple) and len(args[1]) >= 2:
        host = args[1][0]
        if not _loopback(host):
            _note(f"connect {host}:{args[1][1]}")
            raise ConnectionRefusedError(61, "the network is made to raise in this test")
    elif event in ("socket.getaddrinfo", "socket.gethostbyname") and args and not _loopback(args[0]):
        _note(f"lookup {args[0]!r}")
        raise socket.gaierror(socket.EAI_NONAME, "the network is made to raise in this test")


if _LOG:
    sys.addaudithook(_audit)
