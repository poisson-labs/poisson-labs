"""A watch on the gateways a job starts, for tests that run the local server in their own process.

A job holds its cap by giving it to its gateway, and no Prove command carries it. What a gateway
was given is seen here, at the two public places a job starts one.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Mapping, Sequence


class _Tallied:
    """A gateway's session whose `spent_usd` is a scripted figure. Everything else is the session's."""

    def __init__(self, session: Any, spent: str) -> None:
        self._session, self._spent = session, spent

    def __getattr__(self, name: str) -> Any:
        return getattr(self._session, name)

    @property
    def spent_usd(self) -> str:
        return self._spent


def watch_gateways(monkeypatch: Any, spent: Mapping[str, str] | Sequence[str] | None = None) -> list[dict[str, Any]]:
    """Write down each gateway a job of this process starts: its `side`, its `mode` and the
    `cap_usd` it was given, in the order they started. Both ways a job starts one are watched:
    `poisson_labs.tape.gateway(...)` and the recorder at the server's seam,
    `poisson_labs.server.engines.recorder.record(...)`, whose side is its tapes folder's name.
    A recorder that starts its gateway through `tape.gateway` is written down once.

    `spent` scripts what a gateway then reports as its tally (`spent_usd`): by side, or as a list
    in the order the gateways start. A stand-in Prove calls no model, so a gateway in front of one
    tallies nothing of its own. Nothing else of a session is changed. Call it after the lab is
    made."""
    import threading

    import poisson_labs.tape as tape
    from poisson_labs.server import engines

    seen: list[dict[str, Any]] = []
    inside = threading.local()

    def note(side: Any, mode: Any, cap: Any, start: Callable[[], Any]) -> Any:
        if getattr(inside, "on", False):
            return start()
        inside.on = True
        try:
            session = start()
        finally:
            inside.on = False
        seen.append({"side": side, "mode": mode, "cap_usd": None if cap is None else str(cap)})
        if isinstance(spent, Mapping):
            return _Tallied(session, spent[side]) if side in spent else session
        if spent is not None and len(seen) <= len(spent):
            return _Tallied(session, spent[len(seen) - 1])
        return session

    real = tape.gateway

    def gateway(**given: Any) -> Any:
        return note(given.get("side"), given.get("mode"), given.get("cap_usd"), lambda: real(**given))

    monkeypatch.setattr(tape, "gateway", gateway)
    recorder = getattr(engines, "recorder", None)
    if recorder is not None:
        class Watched:
            def __getattr__(self, name: str) -> Any:
                return getattr(recorder, name)

            def record(self, **given: Any) -> Any:
                return note(Path(given["tapes"]).name, "record", given.get("cap_usd"), lambda: recorder.record(**given))

        monkeypatch.setattr(engines, "recorder", Watched())
    return seen
