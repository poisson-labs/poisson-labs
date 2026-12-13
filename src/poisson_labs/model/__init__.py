"""The chat's model: the open model through Ollama by default, any model API as an option, or
none.

A model reads questions and words answers. It never decides a verdict, a number or a bound. It
does two kinds of call, ROUTE and WORD, each one request whose answer is held to a schema, and
it runs nothing itself. Every sentence it writes goes through the words layer's guard before
anyone sees it; that is the chat's to do with what `word` gives back.

Importing this package opens no connection, reads no file and imports no provider's package.
"""

from __future__ import annotations

from ._lab import (
    choice,
    choose,
    command,
    cost_line,
    doctor_lines,
    download,
    first_run_step,
    home_line,
    prices,
)
from ._objects import (
    DEFAULT_BYTES,
    DEFAULT_MANIFEST,
    DEFAULT_MODEL_LAYER,
    DEFAULT_TAG,
    KEY_VARIABLES,
    OLLAMA_ADDRESS,
    PULL_MARGIN_BYTES,
    ROUTE_SECONDS,
    WORD_SECONDS,
    Choice,
    Command,
    Download,
    LastAnswer,
    Model,
    RouteRequest,
    RouteResult,
    Step,
    Usage,
    WordRequest,
    WordResult,
)
from ._text import route_system_text, word_system_text

__all__ = [
    "DEFAULT_BYTES",
    "DEFAULT_MANIFEST",
    "DEFAULT_MODEL_LAYER",
    "DEFAULT_TAG",
    "KEY_VARIABLES",
    "OLLAMA_ADDRESS",
    "PULL_MARGIN_BYTES",
    "ROUTE_SECONDS",
    "WORD_SECONDS",
    "Choice",
    "Command",
    "Download",
    "LastAnswer",
    "Model",
    "RouteRequest",
    "RouteResult",
    "Step",
    "Usage",
    "WordRequest",
    "WordResult",
    "choice",
    "choose",
    "command",
    "cost_line",
    "doctor_lines",
    "download",
    "first_run_step",
    "home_line",
    "prices",
    "route_system_text",
    "word_system_text",
]
