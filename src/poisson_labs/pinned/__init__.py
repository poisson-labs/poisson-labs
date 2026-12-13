"""The pinned test: `check(folder)`, the one function a pinned test calls, and `source`,
the text of the test file for a `pin.json` document.

Importing this starts nothing. `check` needs the standard library only, reads no key and spends
nothing. What is not released yet is reached through `poisson_labs.pinned.engines`.
"""

from __future__ import annotations

from . import engines
from ._check import PinnedConversationError, check
from ._source import file_name, function_name, source

__all__ = ["PinnedConversationError", "check", "engines", "file_name", "function_name", "source"]
