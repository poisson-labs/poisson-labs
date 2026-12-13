"""A stand-in for the open recorder, behind its seam: `poisson_labs.server.engines.recorder`.

    can_record(folder) -> (True, None) or (False, <a reason word>)
    record(*, tapes, scenarios, environ, cap_usd=None, script=None)
                       -> a session with `environ`, the variables to add to Prove's child
                          process, and `close()`, which returns None (no case is played)

The seam is one shape for fix plans and pinned tests: `cap_usd` (the cap the gateway holds) and
`script` (a production case's) are taken and written down, and nothing here acts on them. A fix
job may hand its recorder its cap; it plays no case.

It opens no gateway. What it is told is handed to the stand-in Prove through one variable, and
the stand-in Prove writes one tape for each conversation it was told to record, in the tape
format's own name and with its header line (`<config_hash>-<seed>.jsonl.gz`). Every call
is written down.

The lab's own recorder is behind the seam, and FP.29 is held against it, not against this
stand-in. `Watched`, at the end of this file, is the lab's own recorder used as it is, with each
call across the seam written down as this stand-in writes its own. This stand-in stays for FP.32's tests, which only need tapes for the fix record to
list (`World(recorder=Recorder())`); FP.29's three tests do not use it.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


class Session:
    def __init__(self, environ: dict[str, str], closed: list[str], tapes: str) -> None:
        self.environ = environ
        self._closed, self._tapes = closed, tapes

    def close(self) -> None:
        self._closed.append(self._tapes)
        return None


class Recorder:
    def __init__(self, can: bool = True, reason: str | None = None) -> None:
        self.can, self.reason = can, reason
        self.asked: list[str] = []
        self.sessions: list[dict[str, Any]] = []
        self.closed: list[str] = []

    def can_record(self, folder: Any) -> tuple[bool, str | None]:
        self.asked.append(str(folder))
        return (True, None) if self.can else (False, self.reason or "cannot_record")

    def record(self, *, tapes: Any, scenarios: Any, environ: Any, cap_usd: Any = None, script: Any = None) -> Session:
        told = {"tapes": str(Path(tapes)), "scenarios": None if scenarios is None else list(scenarios)}
        self.sessions.append({**told, "cap_usd": None if cap_usd is None else str(cap_usd),
                              "script": None if script is None else json.loads(json.dumps(script))})
        return Session({"POISSON_F15_RECORD": json.dumps(told)}, self.closed, told["tapes"])


# ---------------------------------------------------------------- the lab's own recorder, at the seam

class Watched:
    """The lab's own recorder (`poisson_labs.server.engines.recorder`), used as it is,
    with every call that crosses the seam written down as the stand-in above writes it down:
    `sessions` (each `record`: `tapes`, `scenarios`, `cap_usd`, `script`), `closed` (each
    session's `tapes`, once, at its first `close()`), `spent` (the session's `spent_usd` as it
    closed) and `sealed` (each `seal`). It answers nothing of its own and acts on nothing: the
    answers, the files and the gateway are the lab's."""

    def __init__(self, inner: Any) -> None:
        self._inner = inner
        self.asked: list[str] = []
        self.sessions: list[dict[str, Any]] = []
        self.closed: list[str] = []
        self.spent: list[str | None] = []
        self.sealed: list[dict[str, Any]] = []

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)

    def can_record(self, folder: Any) -> tuple[bool, str | None]:
        self.asked.append(str(folder))
        return self._inner.can_record(folder)

    def record(self, *, tapes: Any, scenarios: Any, environ: Any, cap_usd: Any = None, script: Any = None, **more: Any) -> Any:
        told = {"tapes": str(Path(tapes)), "scenarios": None if scenarios is None else list(scenarios),
                "cap_usd": None if cap_usd is None else str(cap_usd),
                "script": None if script is None else json.loads(json.dumps(script))}
        self.sessions.append(told)
        session = self._inner.record(tapes=tapes, scenarios=scenarios, environ=environ, cap_usd=cap_usd, script=script, **more)
        return _Seen(session, self, told["tapes"])

    def seal(self, *, tapes: Any, rows: Any, run: Any, salt: Any = None) -> Any:
        self.sealed.append({"tapes": str(Path(tapes)), "run": run})
        return self._inner.seal(tapes=tapes, rows=rows, run=run, salt=salt)


class _Seen:
    """One session of the lab's recorder, `close()` noted the first time it is made."""

    def __init__(self, inner: Any, recorder: Watched, tapes: str) -> None:
        self._inner, self._recorder, self._tapes, self._done = inner, recorder, tapes, False

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)

    def close(self) -> Any:
        answer = self._inner.close()
        if not self._done:
            self._done = True
            self._recorder.closed.append(self._tapes)
            self._recorder.spent.append(getattr(self._inner, "spent_usd", None))
        return answer
