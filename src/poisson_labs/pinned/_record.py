"""The Prove call a pinned conversation is recorded with."""

from __future__ import annotations

from pathlib import Path


def one_conversation(spec: Path | str, condition: Path | str, seed: int) -> tuple[str, ...]:
    """Prove's arguments for one conversation of `spec` under the condition in the file
    `condition` at `seed`. The call stores no run, so it is given no run name, and it is given no
    cap: the recorder it runs under holds the cap."""
    return ("sweep", "--try", str(spec), "--config", f"@{condition}", "--seed", str(seed), "--yes")
