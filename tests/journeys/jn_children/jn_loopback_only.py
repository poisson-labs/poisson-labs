"""Bars the network, but for this machine's loopback, in every Python of a journey's environment:
it is copied into the environment's own packages and imported by a `.pth` file there, so it holds
in a child started with an environment of its own too (JN.1). A connection, a datagram or a
name lookup for anything but a loopback address raises. A Unix socket is this machine's own and is
left alone.

Each thing refused is also written, one line each, into the file `JN_LOOPBACK_ONLY_LOG` names,
when it is set: a refusal the program caught and went on from is still seen there.
"""

import ipaddress
import os
import sys

_LOG = os.environ.get("JN_LOOPBACK_ONLY_LOG")


def _loopback(host):
    if host is None:
        return True
    if isinstance(host, (bytes, bytearray)):
        host = bytes(host).decode("ascii", "replace")
    name = str(host).strip("[]").split("%")[0].lower()
    if name in ("localhost", ""):
        return True
    try:
        return ipaddress.ip_address(name).is_loopback
    except ValueError:
        return False


def _refuse(what):
    if _LOG:
        try:
            with open(_LOG, "a", encoding="utf-8") as log:
                log.write(f"{os.getpid()} {what}\n")
        except OSError:
            pass
    raise OSError(f"the journeys bar the network, but for loopback: {what}")


def _host_of(address):
    """The host of a socket address, or `None` for an address that names no host (a Unix
    socket's path)."""
    if isinstance(address, tuple) and len(address) >= 2:
        return address[0]
    return None


def _audit(event, args):
    if event in ("socket.connect", "socket.sendto", "socket.sendmsg"):
        address = args[1] if len(args) > 1 else None
        if isinstance(address, tuple) and len(address) >= 2 and not _loopback(_host_of(address)):
            _refuse(f"connect {address[0]}:{address[1]}")
    elif event in ("socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr"):
        if args and not _loopback(args[0]):
            _refuse(f"lookup {args[0]!r}")
    elif event == "socket.getnameinfo":
        address = args[0] if args else None
        if isinstance(address, tuple) and len(address) >= 2 and not _loopback(_host_of(address)):
            _refuse(f"lookup {address[0]!r}")


sys.addaudithook(_audit)
