"""The line under results that only tell an answer from no answer.

A setup file can start with one rule alone, which says that any answer is a success. A run made under
such a file says so on its record, and the answer of a full run, of a comparison, of an experiment
and of a fix check then carries this line."""

from __future__ import annotations

import dataclasses
from typing import Any

from ._objects import Answer, Line
from ._read import get

ANY_ANSWER = "These results only tell an answer from no answer: poisson.toml has no rule yet for what a good answer is."


def of_run(run: Any) -> str | None:
    """The line for one run's record, or `None` for a run made under any other rule."""
    return ANY_ANSWER if get(run, "any_answer") is True else None


def of_baseline(baseline: Any) -> str | None:
    """The line for a system's baseline, by its run."""
    return of_run(get(baseline, "run"))


def of_experiment(record: Any) -> str | None:
    """The line for an experiment that has a result: one the cap stopped has none to speak of."""
    return of_run(record) if get(record, "stopped") is None else None


def said(comparison: Any) -> str | None:
    """The line for a comparison: its change's run was made under the setup file as it is now."""
    return of_run(get(get(comparison, "runs"), "after"))


def under(answer: Answer, line: str | None) -> Answer:
    """The answer with that line as its last."""
    if line is None:
        return answer
    return dataclasses.replace(answer, lines=(*answer.lines, Line(text=line, tool=None, about="any_answer")))
