"""The lab's own lines and the one limit sentence."""

from __future__ import annotations

from typing import Any

from . import _text as text
from ._clean import clean, slot
from ._numbers import points_up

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


def limit_sentence(max_mde_unchanged: float | None, *, of: str = "run") -> str:
    """The one limit sentence, for every surface, and the only function that words the run's
    limit: the limit as points, rounded up. With `None`, because every
    scenario moved, it says so and states no number. `of` names what ran when it was not one
    run against a baseline: an experiment's two sides are "This experiment"."""
    if max_mde_unchanged is None:
        return text.NO_LIMIT
    said = text.LIMIT.format(L=points_up(max_mde_unchanged))
    return said if of == "run" else f"This {of}" + said.removeprefix("This run")
