"""A provider's model, asked through the provider's own package.

The package builds the request and reads the reply. The lab hands it the key and the address
as explicit arguments at each call, and moves the bytes itself (`_Transport`), which is where
it holds three things the package would not:

- **only the lab's key goes out.** The request leaves with the headers the package needs and
  the one credential the lab read from the named variable. A header the package picked up from
  anywhere else (`ANTHROPIC_CUSTOM_HEADERS`, `OPENAI_CUSTOM_HEADERS`, an organisation or a
  project variable, a profile) does not leave the machine;
- **the time limit and cancelling** (`_wire.Line`): the connection can be shut from the
  calling thread;
- **no proxy and no other host**: the one connection is to the address the request names.

Neither package is imported until its provider is asked, and neither is left to start a
program: OpenAI's would have Python run `uname -p` and `file -b` to describe the machine, so
the lab describes it instead.
"""

from __future__ import annotations

import http.client
import importlib
import importlib.util
import logging
import os
import platform
import sys
from collections.abc import Mapping
from typing import Any
from urllib.parse import urlsplit

from . import _text
from ._objects import KEY_VARIABLES, Choice, Usage
from ._ollama import loopback
from ._wire import Line, Stopped, shut

MAX_TOKENS = 1_024
RETRIES = 2
ADDRESSES = {"anthropic": "https://api.anthropic.com", "openai": "https://api.openai.com/v1"}
PACKAGES = {"anthropic": "anthropic", "openai": "openai", "url": "openai"}
NAMES = {"anthropic": "Anthropic", "openai": "OpenAI"}

#: What the lab lets a provider's package send, beside the one credential.
_SENT = frozenset({"accept", "content-type", "user-agent", "anthropic-version", "anthropic-beta"})
_CREDENTIALS = ("authorization", "x-api-key")
_PLANTED = {"anthropic": "ANTHROPIC_CUSTOM_HEADERS", "openai": "OPENAI_CUSTOM_HEADERS", "url": "OPENAI_CUSTOM_HEADERS"}


def package_installed(provider: str) -> bool:
    """Whether the provider's extra is installed. Looked for, never imported."""
    try:
        return importlib.util.find_spec(PACKAGES[provider]) is not None
    except (ImportError, ValueError):
        return False


def good_url(url: str) -> str | None:
    """Why `url` is not taken, or None: `https://`, or `http://` to this machine, and no user
    or password part. `"user"` and `"address"` are the two reasons."""
    try:
        parts = urlsplit(url)
        host = parts.hostname or ""
        parts.port  # noqa: B018 - a port that is no number is no address
    except ValueError:
        return "address"
    if parts.username is not None or parts.password is not None or "@" in parts.netloc:
        return "user"
    if not host:
        return "address"
    if parts.scheme == "https":
        return None
    if parts.scheme == "http" and loopback(host):
        return None
    return "address"


def host_of(url: str) -> str:
    return urlsplit(url).hostname or ""


def where(choice: Choice) -> str:
    """`through Anthropic's API`, `through OpenAI's API`, `through <host>`."""
    if choice.provider in NAMES:
        return f"through {NAMES[choice.provider]}'s API"
    return f"through {host_of(choice.url or '')}"


def provider_name(choice: Choice) -> str:
    return NAMES.get(choice.provider or "", host_of(choice.url or ""))


def _quiet(package: str) -> None:
    """A provider's package logs requests and error bodies when asked to. An error body can
    repeat the key, so the lab never lets these loggers speak."""
    logging.getLogger(package).setLevel(logging.CRITICAL + 1)


def _planted(provider: str) -> dict[str, str]:
    """The headers the package will have read from its custom-headers variable, by lower-cased
    name, so that none of them is sent."""
    found: dict[str, str] = {}
    for line in (os.environ.get(_PLANTED[provider]) or "").split("\n"):
        name, colon, value = line.partition(":")
        if colon:
            found[name.strip().lower()] = value.strip()
    return found


def _transport(httpx2: Any, line: Line, provider: str, key: str | None) -> Any:
    class _Transport(httpx2.BaseTransport):  # type: ignore[misc, name-defined]
        """One request to the address it names, with the standard library."""

        def handle_request(self, request: Any) -> Any:
            url = request.url
            planted = _planted(provider)
            headers: list[tuple[str, str]] = []
            for name, value in request.headers.items():
                lower = name.lower()
                if lower in _CREDENTIALS or planted.get(lower) == value:
                    continue
                if lower in _SENT or lower.startswith("x-stainless-"):
                    headers.append((name, value))
            if key is not None:
                named = [name.lower() for name, value in request.headers.items() if name.lower() in _CREDENTIALS and key in value]
                if "x-api-key" in named or (not named and provider == "anthropic"):
                    headers.append(("X-Api-Key", key))
                else:
                    headers.append(("Authorization", f"Bearer {key}"))
            body = request.read()
            try:
                connection = line.connect(url.scheme, url.host, url.port or (443 if url.scheme == "https" else 80), context=httpx2.create_ssl_context())
            except OSError:
                line.left()
                raise httpx2.ConnectError("no connection") from None
            try:
                connection.putrequest(request.method, url.raw_path.decode("ascii"), skip_host=True, skip_accept_encoding=True)
                connection.putheader("Host", url.netloc.decode("ascii"))
                connection.putheader("Accept-Encoding", "identity")
                connection.putheader("Content-Length", str(len(body)))
                for name, value in headers:
                    connection.putheader(name, value)
                connection.endheaders(body)
                answer = connection.getresponse()
                data = answer.read()
            except (OSError, http.client.HTTPException):
                line.left()
                raise httpx2.ReadError("the reply did not arrive") from None
            finally:
                shut(connection)
            line.left()
            kept = [(name, value) for name, value in answer.getheaders() if name.lower() not in ("transfer-encoding", "content-length", "connection")]
            return httpx2.Response(answer.status, headers=kept, content=data, request=request)

    return _Transport()


def _machine() -> dict[str, str]:
    """What OpenAI's package tells its API about the machine, without asking Python's
    `platform.platform()`, which starts `uname -p` and `file -b` to answer."""
    system = platform.system().lower()
    names = {"darwin": "MacOS", "linux": "Linux", "windows": "Windows", "freebsd": "FreeBSD", "openbsd": "OpenBSD"}
    machine = platform.machine().lower()
    if machine in ("arm64", "aarch64"):
        arch = "arm64"
    elif machine == "x86_64":
        arch = "x64"
    elif machine == "arm":
        arch = "arm"
    elif sys.maxsize <= 2**32:
        arch = "x32"
    else:
        arch = f"other:{machine}" if machine else "unknown"
    return {
        "X-Stainless-Lang": "python",
        "X-Stainless-OS": names.get(system, f"other:{system}" if system else "Unknown"),
        "X-Stainless-Arch": arch,
        "X-Stainless-Runtime": platform.python_implementation(),
        "X-Stainless-Runtime-Version": platform.python_version(),
    }


def ask(
    line: Line,
    choice: Choice,
    environ: Mapping[str, str],
    *,
    kind: str,
    system: str,
    user: str,
    schema: Any,
) -> tuple[str | None, Usage | None]:
    """One ROUTE or WORD request to the provider `choice` names. Gives the model's text when it
    ended of itself, None when it was refused or cut, and the tokens the provider
    reported either way. The key is read here, from the variable, at each call, and is held by
    nothing once the call ends. With the variable unset or empty no request is made."""
    provider = choice.provider or ""
    key: str | None = None
    if choice.key_env:
        key = environ.get(choice.key_env) or None
        if key is None:
            return None, None
    if provider == "anthropic":
        return _anthropic(line, choice, key or "", system=system, user=user, schema=schema)
    return _openai(line, choice, key, kind=kind, system=system, user=user, schema=schema)


def _anthropic(line: Line, choice: Choice, key: str, *, system: str, user: str, schema: Any) -> tuple[str | None, Usage | None]:
    anthropic = importlib.import_module("anthropic")
    httpx2 = importlib.import_module("httpx2")
    _quiet("anthropic")
    client = anthropic.Anthropic(
        api_key=key,
        base_url=ADDRESSES["anthropic"],
        max_retries=RETRIES,
        open_telemetry=False,
        http_client=anthropic.DefaultHttpxClient(transport=_transport(httpx2, line, "anthropic", key)),
    )
    try:
        reply = client.messages.create(
            model=choice.model,
            max_tokens=MAX_TOKENS,
            system=system,
            messages=[{"role": "user", "content": user}],
            output_config={
                "effort": "low",
                "format": {"type": "json_schema", "schema": _text.without(schema, _text.ANTHROPIC_LEAVES_OUT)},
            },
        )
    except Stopped:
        raise
    except Exception:  # noqa: BLE001 - a provider's error text can repeat the key: none of it is kept
        return None, None
    finally:
        client.close()
    used = anthropic_usage(getattr(reply, "usage", None))
    if getattr(reply, "stop_reason", None) not in ("end_turn", "stop_sequence"):
        return None, used
    texts = [block.text for block in reply.content or () if getattr(block, "type", None) == "text" and isinstance(getattr(block, "text", None), str)]
    if len(texts) != 1:
        return None, used
    return texts[0], used


def _openai(line: Line, choice: Choice, key: str | None, *, kind: str, system: str, user: str, schema: Any) -> tuple[str | None, Usage | None]:
    openai = importlib.import_module("openai")
    httpx2 = importlib.import_module("httpx2")
    _quiet("openai")
    provider = choice.provider or "url"

    class OpenAI(openai.OpenAI):  # type: ignore[misc, name-defined]
        def platform_headers(self) -> dict[str, str]:
            return {**_machine(), "X-Stainless-Package-Version": str(openai.__version__)}

    client = OpenAI(
        # The package will not be made without a credential. With no `--key-env` it is given a
        # word that is no key, and the lab sends no credential at all (`_Transport`).
        api_key=key or "no-key",
        base_url=ADDRESSES["openai"] if provider == "openai" else choice.url,
        max_retries=RETRIES,
        http_client=openai.DefaultHttpxClient(transport=_transport(httpx2, line, provider, key)),
    )
    cap = {"max_completion_tokens": MAX_TOKENS} if provider == "openai" else {"max_tokens": MAX_TOKENS}
    try:
        reply = client.chat.completions.create(
            model=choice.model,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
            response_format={
                "type": "json_schema",
                "json_schema": {"name": kind, "strict": True, "schema": _text.without(schema, _text.OPENAI_LEAVES_OUT)},
            },
            **cap,
        )
    except Stopped:
        raise
    except Exception:  # noqa: BLE001 - a provider's error text can repeat the key: none of it is kept
        return None, None
    finally:
        client.close()
    used = openai_usage(getattr(reply, "usage", None))
    choices = getattr(reply, "choices", None) or []
    if len(choices) != 1:
        return None, used
    message = choices[0].message
    if choices[0].finish_reason != "stop" or getattr(message, "refusal", None) or not isinstance(message.content, str):
        return None, used
    return message.content, used


def anthropic_usage(held: Any) -> Usage | None:
    """What a Messages reply says it used. Its `input_tokens` holds neither the tokens read from
    the cache nor those written to it; `cache_creation` splits the writes by how long they are
    kept, and writes it does not split were kept for five minutes, the provider's default."""
    if held is None:
        return None
    written = getattr(held, "cache_creation_input_tokens", None)
    written = written if isinstance(written, int) and not isinstance(written, bool) and written > 0 else 0
    split = getattr(held, "cache_creation", None)
    hour = getattr(split, "ephemeral_1h_input_tokens", None)
    five = getattr(split, "ephemeral_5m_input_tokens", None)
    hour = hour if isinstance(hour, int) and not isinstance(hour, bool) and hour > 0 else 0
    five = five if isinstance(five, int) and not isinstance(five, bool) and five > 0 else 0
    five += max(written - five - hour, 0)
    return _text.usage_by_kind(getattr(held, "input_tokens", None), getattr(held, "output_tokens", None),
                               read=getattr(held, "cache_read_input_tokens", None), written_5m=five, written_1h=hour, cache_in_input=False)


def openai_usage(held: Any) -> Usage | None:
    """What a chat completions reply says it used. Its `prompt_tokens` already holds the tokens
    read from the cache, which `prompt_tokens_details.cached_tokens` counts."""
    if held is None:
        return None
    details = getattr(held, "prompt_tokens_details", None)
    return _text.usage_by_kind(getattr(held, "prompt_tokens", None), getattr(held, "completion_tokens", None),
                               read=getattr(details, "cached_tokens", None), cache_in_input=True)


def key_variable_for(provider: str) -> str | None:
    return KEY_VARIABLES.get(provider)
