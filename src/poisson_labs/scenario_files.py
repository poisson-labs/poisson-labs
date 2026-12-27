"""A scenario's own files: the `files` key of a `[[scenarios]]` table in `poisson.toml`.

`files` is a list of patterns, each matched against a file's path written with `/` from the
setup file's folder. One convention, the one GitHub Actions' `paths` filters use, anchored:

    scenarios/refunds.toml   that file and no other
    *.toml                   a pattern with no `/` matches in the setup file's folder only
    *                        any run of characters inside one path segment; it never crosses a `/`
    **                       any run of characters, `/` included: any number of segments, none too
    ?                        one character, never a `/`
    [abc] [a-z] [!a-z]       one character of the class (or, after `!`, not of it), never a `/`
    scenarios/               a pattern ending in `/` covers everything under that folder

A pattern is matched whole, from its first character to its last, and letters match by case.
There are no exclusions: a pattern that starts with `!` is refused where the file is checked and
matches nothing. A path outside the setup file's folder matches no pattern.

The standard library alone, and nothing of the repo is opened here: callers bring the paths.
"""

from __future__ import annotations

import bisect
import functools
import posixpath
import re
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

#: What the setup's check says of a pattern that starts with `!`. The pattern is not repeated.
EXCLUSION = ("A scenario's files pattern starts with '!'. Patterns only name files: there are no exclusions. "
             "Take the '!' pattern out.")


#: What a pattern says word for word before the first character that stands for others.
_BEFORE_A_WILDCARD = re.compile(r"[^*?\[]*", re.DOTALL)


def is_exclusion(pattern: str) -> bool:
    return pattern.startswith("!")


def _class(pattern: str, at: int) -> tuple[str, int] | None:
    """The character class that opens at `pattern[at]`, as a regular expression, and where it
    ends; `None` when the `[` is never closed and so stands for itself."""
    end = at + 1
    if end < len(pattern) and pattern[end] in "!^":
        end += 1
    if end < len(pattern) and pattern[end] == "]":
        end += 1
    end = pattern.find("]", end)
    if end < 0:
        return None
    inner = pattern[at + 1:end]
    negated = inner[:1] in ("!", "^")
    if negated:
        inner = inner[1:]
    body = inner.replace("\\", "\\\\").replace("[", "\\[")
    if body.startswith("^"):
        body = "\\" + body
    if not body:
        return None
    return (f"(?!/)[^{body}]" if negated else f"(?!/)[{body}]"), end + 1


@functools.lru_cache(maxsize=512)
def compiled(pattern: str) -> re.Pattern[str] | None:
    """The pattern as a regular expression over a whole path, or `None` for one that matches
    nothing: an empty pattern, an exclusion, or a class that is no class."""
    if not pattern or is_exclusion(pattern):
        return None
    if pattern.endswith("/"):
        pattern += "**"
    out, at = [], 0
    while at < len(pattern):
        ch = pattern[at]
        if pattern.startswith("**/", at):
            out.append("(?:.*/)?")
            at += 3
        elif pattern.startswith("**", at):
            out.append(".*")
            at += 2
        elif ch == "*":
            out.append("[^/]*")
            at += 1
        elif ch == "?":
            out.append("[^/]")
            at += 1
        elif ch == "[":
            held = _class(pattern, at)
            if held is None:
                out.append(re.escape(ch))
                at += 1
            else:
                out.append(held[0])
                at = held[1]
        else:
            out.append(re.escape(ch))
            at += 1
    try:
        return re.compile("".join(out), re.DOTALL)
    except re.error:
        return None


def matches(pattern: str, path: str) -> bool:
    """Whether a pattern matches a path given from the setup file's folder, written with `/`."""
    found = compiled(pattern)
    return found is not None and found.fullmatch(path) is not None


def patterns(setup: Mapping[str, Any] | None) -> list[str]:
    """Every pattern of every `[[scenarios]]` table of a parsed setup file, in the file's order.
    A scenario with no `files` has none; a `files` that is not a list of text gives none."""
    tables = (setup or {}).get("scenarios")
    out: list[str] = []
    for table in tables if isinstance(tables, list) else []:
        held = table.get("files") if isinstance(table, Mapping) else None
        if isinstance(held, list):
            out += [one for one in held if isinstance(one, str)]
    return out


def found(held: Iterable[str], paths: Sequence[str]) -> list[str]:
    """The paths any of the patterns matches, of a sorted list of paths from the setup file's
    folder. A pattern is tried on the paths alone that begin as it does."""
    out: set[str] = set()
    for pattern in dict.fromkeys(held):
        rule = compiled(pattern)
        if rule is None:
            continue
        begins = _BEFORE_A_WILDCARD.match(pattern).group()  # type: ignore[union-attr]
        for at in range(bisect.bisect_left(paths, begins), len(paths)):
            if not paths[at].startswith(begins):
                break
            if rule.fullmatch(paths[at]):
                out.add(paths[at])
    return sorted(out)


def inside(name: str, folder: str = "") -> str | None:
    """A path git gave from a checkout's top, as a path from the setup file's folder (itself
    given from that top, `""` for the top); `None` for a path outside that folder. git writes `/`
    between two folders and nothing else: a `\\` in a path is a letter of a name."""
    path = posixpath.normpath(name)
    if path.startswith(("../", "/")) or path in ("..", "."):
        return None
    base = posixpath.normpath(folder) if folder else ""
    if base in ("", "."):
        return path
    return path[len(base) + 1:] if path.startswith(base + "/") else None


def is_scenario_file(held: Iterable[str], path: str | None) -> bool:
    """Whether any of the patterns matches this path from the setup file's folder."""
    return path is not None and any(matches(one, path) for one in held)
