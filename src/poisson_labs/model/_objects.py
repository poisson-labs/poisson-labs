"""The constants and the objects of the lab's model access.

Objects are frozen and built with keywords. Nothing here opens a file or a connection.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from threading import Event
from types import MappingProxyType
from typing import Any, Protocol

# --- the default model, as read from Ollama's registry --------------------------------------------

DEFAULT_TAG: str = "qwen3:4b-instruct-2507-q4_K_M"
DEFAULT_BYTES: int = 2_497_293_803
DEFAULT_MODEL_LAYER: str = "sha256:85e4a5b7b8ef0e48af0e8658f5aaab9c2324c76c1641493f4d1e25fce54b18b9"
DEFAULT_MANIFEST: str = "0edcdef34593eac1aa2be9c7d06c432dcf81945adca5eca2f27662c18f168ba0"
OLLAMA_ADDRESS: str = "http://127.0.0.1:11434"
PULL_MARGIN_BYTES: int = 1_000_000_000
ROUTE_SECONDS: int = 20
WORD_SECONDS: int = 30
KEY_VARIABLES: Mapping[str, str] = MappingProxyType({"anthropic": "ANTHROPIC_API_KEY", "openai": "OPENAI_API_KEY"})

#: The schema of `model.json`, the file that keeps the chat's choice of model.
SCHEMA: str = "poisson.chat.model/1"


@dataclass(frozen=True, kw_only=True)
class Choice:
    """What `model.json` keeps. Never a key's value."""

    kind: str
    provider: str | None
    model: str | None
    url: str | None
    key_env: str | None


@dataclass(frozen=True, kw_only=True)
class Usage:
    """The tokens of a call, or of a turn's calls together. `input_tokens` is every token of
    the prompt; the three cache counts say how many of those were read from the provider's
    prompt cache or written to it, each of which has its own price."""

    input_tokens: int
    output_tokens: int
    cache_read_tokens: int = 0
    cache_write_5m_tokens: int = 0
    cache_write_1h_tokens: int = 0


@dataclass(frozen=True, kw_only=True)
class Command:
    """One command a model may name: its name with its slash, the forms a model may use, each
    whole, and its one line in the chat's menu."""

    name: str
    forms: tuple[str, ...]
    line: str


@dataclass(frozen=True, kw_only=True)
class LastAnswer:
    """The session's last answer, as data: its kind, its label and its names."""

    kind: str
    label: str
    names: tuple[str, ...]


@dataclass(frozen=True, kw_only=True)
class RouteRequest:
    question: str
    commands: tuple[Command, ...]
    last: LastAnswer | None


@dataclass(frozen=True, kw_only=True)
class RouteResult:
    """`command` carries its slash, or is `none`; then `args` is `()`."""

    command: str
    args: tuple[str, ...]
    usage: Usage | None


@dataclass(frozen=True, kw_only=True)
class WordRequest:
    question: str
    tool: str
    lines: tuple[str, ...]
    fields: Mapping[str, Any]


@dataclass(frozen=True, kw_only=True)
class WordResult:
    """`sentences` is None when the reply was dropped."""

    sentences: tuple[str, ...] | None
    usage: Usage | None


@dataclass(frozen=True, kw_only=True)
class Step:
    """What a seam hands the chat: lines to print as they are, a `[y/N]` question or None, and
    `yes`, which the chat calls when a `y` is typed at a terminal and never otherwise."""

    lines: tuple[str, ...]
    question: str | None = None
    yes: Callable[[], tuple[str, ...] | None] | None = None


@dataclass(frozen=True, kw_only=True)
class Download:
    """Lines to print now, each handed out once; and the percent and the size while a download
    is under way, None otherwise."""

    lines: tuple[str, ...]
    pct: int | None
    size: str | None


class Model(Protocol):
    name: str
    where: str

    def route(self, request: RouteRequest, *, cancel: Event | None) -> RouteResult: ...

    def word(self, request: WordRequest, *, cancel: Event | None) -> WordResult: ...
