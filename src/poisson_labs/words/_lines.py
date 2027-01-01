"""The lab's own lines and the one limit sentence."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import Any

from . import _text as text
from ._clean import clean, slot
from ._numbers import points_up
from ._read import count, get
from ._refs import axes_of, cells_of, name_of, number

#: The words `lab_line` takes for `about`, with the fields each line needs and may take.
_FIELDS: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "no_model": (("command",), ()),
    "downloading": (("pct", "size", "command"), ()),
    "no_route": (("command",), ()),
    "newer_version": ((), ()),
    "folder": (("folder",), ("system",)),
    "worded_by": (("model", "where", "kind"), ()),
    "cost": ((), ("cost", "provider", "date", "tokens_in", "tokens_out")),
    "guard_note": (("reason",), ()),
    "first_run": ((), ()),
}


def lab_line(about: str, **fields: Any) -> str:
    """One of the lab's own lines, slot for slot. `about` is one of nine words: `no_model`,
    `downloading`, `no_route`, `newer_version`, `folder`, `worded_by`, `cost`, `guard_note`,
    `first_run`. Any other word is a `ValueError`; a field the line needs and was not given,
    or one it does not have, is a `TypeError`."""
    if not isinstance(about, str) or about not in _FIELDS:
        raise ValueError(f"lab_line has no line about {about!r}; the words are {', '.join(_FIELDS)}")
    needed, optional = _FIELDS[about]
    missing = [name for name in needed if fields.get(name) is None]
    extra = [name for name in fields if name not in needed and name not in optional]
    if missing or extra:
        raise TypeError(f"lab_line({about!r}): " + "; ".join(part for part in (missing and f"needs {', '.join(missing)}", extra and f"has no {', '.join(extra)}") if part))
    said = {name: clean(value) for name, value in fields.items() if value is not None}
    if about == "no_model":
        return text.NO_MODEL.format(**said)
    if about == "downloading":
        return text.DOWNLOADING.format(**said)
    if about == "no_route":
        return text.NO_ROUTE.format(**said)
    if about == "newer_version":
        return text.NEWER_VERSION
    if about == "folder":
        if "system" in said:
            # `{system}` is a name from the setup file: cleaned, and cut past 80.
            return text.FOLDER_FOUND.format(folder=said["folder"], system=slot(fields["system"]))
        return text.FOLDER_NONE.format(**said)
    if about == "worded_by":
        if fields["kind"] not in text.WHOSE:
            raise ValueError(f"lab_line('worded_by'): no kind {fields['kind']!r}; the kinds are {', '.join(text.WHOSE)}")
        return text.WORDED_BY.format(model=said["model"], where=said["where"], whose=text.WHOSE[fields["kind"]])
    if about == "cost":
        if all(name in said for name in ("cost", "provider", "date")):
            return text.COST_PRICED.format(**said)
        if all(name in said for name in ("tokens_in", "tokens_out")):
            return text.COST_NOT_KNOWN.format(**said)
        raise TypeError("lab_line('cost') needs cost, provider and date, or tokens_in and tokens_out")
    if about == "guard_note":
        return text.GUARD_NOTE.format(**said)
    return text.FIRST_RUN


def older_server_line(version: str) -> str:
    """The line for a local server of an older contract: the call asked answered
    `not_in_this_version`, so the server is older than this client, and the line names the
    contract version the call needs. It is the lab's own line, said in place of the server's
    sentence."""
    return text.OLDER_SERVER.format(version=clean(version))


def limit_sentence(max_mde_unchanged: float | None, *, of: str = "run", without: int = 0, first: str | None = None) -> str | None:
    """The one limit sentence, for every surface, and the only function that words the run's
    limit: the limit as points, rounded up, and how often a change of that size is caught, which
    is the power Prove works it out at. `of` names what ran when it was not one run against a
    baseline: an experiment's two sides are "This experiment".

    With `None` there is no number to state. When `without` is above 0, that many scenarios
    showed no significant change and have no detection limit, and the sentence says so, naming
    `first`, the first of them, as the caller writes it (a name or its reference). Otherwise
    Prove marked every scenario, no limit is left to state, and there is no sentence. A number is
    stated whatever `without` holds."""
    if max_mde_unchanged is None:
        if isinstance(without, int) and not isinstance(without, bool) and without > 0:
            if first and without == 1:
                return text.UNCHANGED_NO_LIMIT_ONE.format(first=first, what=of)
            if first:
                return text.UNCHANGED_NO_LIMIT_MANY.format(n=without, first=first, what=of)
            return text.UNCHANGED_NO_LIMIT_COUNTED.format(scenarios=f"{without} scenario" if without == 1 else f"{without} scenarios",
                                                          have="has" if without == 1 else "have", what=of)
        return None
    said = text.LIMIT.format(L=points_up(max_mde_unchanged))
    return said if of == "run" else f"This {of}" + said.removeprefix("This run")


def unchanged_without_limit(panel: Any, axes: Sequence[str] | None = None) -> tuple[int, str | None]:
    """How many scenarios of a `diff/1` panel showed no significant change and have no detection
    limit, and the name of the first of them; `(0, None)` when there are none to say.

    It is the one place the lab decides what a null `max_mde_unchanged` means. From
    poisson-prove 0.7.2 the value is also null when such a scenario exists:
    `n_unchanged_without_limit` counts them and `max_mde_unchanged_cell` holds the
    `config_hash` of the first. The count is read only when the limit is null. A count of 0, or
    none (0.7.1 and older print none), leaves the null meaning that Prove marked every scenario. The
    name is what a line calls the panel's cell with that `config_hash`, `None` when no cell has it:
    `axes` are the document's (`axes_of`), and the panel's own where they are not given."""
    if not isinstance(panel, Mapping) or panel.get("max_mde_unchanged") is not None:
        return 0, None
    held = count(panel.get("n_unchanged_without_limit"))
    if not held:
        return 0, None
    cell_hash = panel.get("max_mde_unchanged_cell")
    cell = next((one for one in cells_of(panel) if isinstance(cell_hash, str) and get(one, "config_hash") == cell_hash), None)
    return held, name_of(cell, axes_of(cells_of(panel)) if axes is None else axes)


def panel_limit(panel: Any, *, of: str = "run", scenario: Callable[[str], str] = slot, axes: Sequence[str] | None = None) -> str | None:
    """The limit sentence for a `diff/1` panel, as `limit_sentence` words it: `None` when the
    panel has no `max_mde_unchanged`, holds one that is not a number or null, or leaves no limit
    to state. `scenario`
    writes the name of the first scenario with no detection limit: the name itself, or the
    caller's reference to it, by the name `unchanged_without_limit` gives it with `axes`."""
    if not isinstance(panel, Mapping) or "max_mde_unchanged" not in panel:
        return None
    held = panel.get("max_mde_unchanged")
    if held is not None and number(held) is None:
        return None
    without, first = unchanged_without_limit(panel, axes)
    return limit_sentence(held, of=of, without=without, first=None if first is None else scenario(first))
