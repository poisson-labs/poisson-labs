"""The stand-in for `poisson_labs.model` (F8), with a pull to ask about and a download to report.

It serves `test_f4_model_screen.py`. The frozen stand-in (`f4_model.py`) never asks
`/model ollama`'s question and its `download` gives nothing, so no test of the frozen files can
see either on the drawn screen. A test hands this file to the child in the frozen one's place
(`F4_MODEL`). Everything here is the frozen stand-in's, but two
names:

- `command`: `/model ollama` gives F8's lines for a model that is not on this machine, and
  the question `Pull it now? [y/N]`, whose `yes` is the frozen stand-in's (it notes a `pull`
  and returns the pulling line). Every other form is the frozen stand-in's.
- `download`: read from the JSON file `F4_DOWNLOAD` names, `{"lines": [...], "pct": N or null,
  "size": TEXT or null}`. Each line is handed out once, in the file's order, so a test adds a
  line to the file to have it handed out later. With no file it gives nothing.

It imports nothing but the standard library, and nothing of the lab's.
"""

from __future__ import annotations

import importlib.util
import json
import os
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

_spec = importlib.util.spec_from_file_location("f4_model_frozen", Path(__file__).with_name("f4_model.py"))
assert _spec is not None and _spec.loader is not None
_frozen = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = _frozen  # its dataclasses look their own module up by name
_spec.loader.exec_module(_frozen)
globals().update({name: value for name, value in vars(_frozen).items() if not name.startswith("__")})

ASK_LINES = (
    f"model     {_frozen.DEFAULT_TAG} through Ollama is not on this machine yet:",
    "          a 2.5 GB download (11.5 GB free here).",
)

_handed = 0


def command(args: Sequence[str], *, environ: Mapping[str, str], state_dir: Path) -> Any:
    if list(args)[:1] != ["ollama"]:
        return _frozen.command(args, environ=environ, state_dir=state_dir)
    _frozen._note("command", args=list(args))
    return _frozen.Step(lines=ASK_LINES, question=_frozen.STEP_QUESTION, yes=_frozen._pull)


def download(*, environ: Mapping[str, str], state_dir: Path) -> Any:
    global _handed
    file = os.environ.get("F4_DOWNLOAD")
    if not file or not os.path.exists(file):
        return _frozen.Download(lines=(), pct=None, size=None)
    try:
        held = json.loads(Path(file).read_text(encoding="utf-8"))
    except ValueError:  # the test is in the middle of writing it
        return _frozen.Download(lines=(), pct=None, size=None)
    lines = tuple(held.get("lines", ()))[_handed:]
    _handed += len(lines)
    for line in lines:
        _frozen._note("download line", line=line)
    return _frozen.Download(lines=lines, pct=held.get("pct"), size=held.get("size"))
