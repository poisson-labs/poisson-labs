"""The model server on this machine, for the `local` arm.

The address is the one the model access reads: `127.0.0.1:11434`, or `OLLAMA_HOST` when it names
this machine. Nothing here starts a program, and the only request made is one `GET /api/tags`.
"""

from __future__ import annotations

import http.client
import json
from collections.abc import Mapping

#: The longest the one request waits.
LIST_SECONDS = 2.0


def _address(environ: Mapping[str, str]) -> tuple[str, int] | None:
    from poisson_labs.model import _ollama

    found = _ollama.address(environ)
    return None if found is None else (found.connect_to, found.port)


def local_address(environ: Mapping[str, str]) -> str | None:
    """The local model server's loopback address, as `http://<host>:<port>`, to hand to
    `gateway(local=...)`; `None` when `OLLAMA_HOST` points away from this machine."""
    found = _address(environ)
    if found is None:
        return None
    host, port = found
    return f"http://[{host}]:{port}" if ":" in host else f"http://{host}:{port}"


def local_models(environ: Mapping[str, str]) -> tuple[str, ...] | None:
    """The names of the models the local server holds, asked with exactly one request,
    `GET /api/tags`; `None` when there is no local address, nothing answers, or the answer
    cannot be read."""
    found = _address(environ)
    if found is None:
        return None
    connection = http.client.HTTPConnection(found[0], found[1], timeout=LIST_SECONDS)
    try:
        connection.request("GET", "/api/tags", headers={"Accept": "application/json"})
        answer = connection.getresponse()
        if answer.status != 200:
            return None
        listed = json.loads(answer.read())
    except (OSError, http.client.HTTPException, ValueError):
        return None
    finally:
        connection.close()
    models = listed.get("models") if isinstance(listed, Mapping) else None
    if not isinstance(models, list):
        return None
    names = [one.get("name") or one.get("model") for one in models if isinstance(one, Mapping)]
    return tuple(name for name in names if isinstance(name, str) and name)
