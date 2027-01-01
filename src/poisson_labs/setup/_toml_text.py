"""`poisson.toml` as the person wrote it: its tables found by line, and one table's lines edited in
place.

Nothing here writes TOML from a parsed table. A change is made on the text: a key's value is put
in place of the value it had, with the spacing before it and the comment after it kept; a key that
is missing is added after the table's last key. Lines inside a multi-line string or array are never
read as a table's header.
"""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass, field

from . import _render as render

_HEADER = re.compile(r"^\s*(\[\[?)\s*(.+?)\s*(\]\]?)\s*(#.*)?$")
_KEY = re.compile(r"^(\s*)((?:[A-Za-z0-9_-]+|\"[^\"\n]*\"|'[^'\n]*')(?:\s*\.\s*(?:[A-Za-z0-9_-]+|\"[^\"\n]*\"|'[^'\n]*'))*)(\s*=\s*)")


def _parts(inner: str) -> list[str]:
    out, word, quote = [], "", None
    for ch in inner:
        if quote:
            if ch == quote:
                quote = None
            else:
                word += ch
        elif ch in "\"'":
            quote = ch
        elif ch == ".":
            out.append(word.strip())
            word = ""
        else:
            word += ch
    out.append(word.strip())
    return out


def _name(key: str) -> str:
    return ".".join(_parts(key))


@dataclass
class Table:
    """One table of the text, by line index: `start` its header (0 and no header for the keys
    before the first table), `own_end` one past its last key line, `end` the next header."""

    path: str | None
    array: bool
    start: int
    own_end: int
    end: int
    keys: dict[str, tuple[int, int]] = field(default_factory=dict)


def _value_end(rest: str, state: dict[str, object]) -> int | None:
    """Walk one line's value, keeping how many brackets are open and whether a multi-line string
    is open, across lines. Gives where the line's comment starts, or `None`."""
    i = 0
    while i < len(rest):
        open_string = state.get("string")
        if open_string:
            at = rest.find(str(open_string), i)
            if at < 0:
                return None
            i = at + 3
            state["string"] = None
            continue
        ch = rest[i]
        if rest.startswith('"""', i) or rest.startswith("'''", i):
            state["string"] = rest[i:i + 3]
            i += 3
            continue
        if ch in "\"'":
            close = rest.find(ch, i + 1) if ch == "'" else _basic_end(rest, i + 1)
            i = (close + 1) if close >= 0 else len(rest)
            continue
        if ch == "#":
            return i
        if ch in "[{":
            state["depth"] = int(state.get("depth", 0)) + 1  # type: ignore[arg-type]
        elif ch in "]}":
            state["depth"] = max(0, int(state.get("depth", 0)) - 1)  # type: ignore[arg-type]
        i += 1
    return None


def _basic_end(rest: str, i: int) -> int:
    while i < len(rest):
        if rest[i] == "\\":
            i += 2
            continue
        if rest[i] == '"':
            return i
        i += 1
    return -1


def scan(text: str) -> tuple[list[str], list[Table]]:
    lines = text.splitlines(keepends=True)
    tables = [Table(None, False, 0, 0, 0)]
    state: dict[str, object] = {"depth": 0, "string": None}
    current_key: tuple[str, int] | None = None
    for index, line in enumerate(lines):
        inside = bool(state.get("string")) or int(state.get("depth", 0)) > 0  # type: ignore[arg-type]
        if inside:
            _value_end(line, state)
            if current_key is not None:
                tables[-1].keys[current_key[0]] = (current_key[1], index + 1)
                tables[-1].own_end = index + 1
            continue
        header = _HEADER.match(line)
        if header and header.group(1) == ("[[" if header.group(3) == "]]" else "["):
            tables[-1].end = index
            tables.append(Table(_canonical(header.group(2)), header.group(1) == "[[", index, index + 1, index + 1))
            current_key = None
            continue
        found = _KEY.match(line)
        if found:
            name = _name(found.group(2))
            current_key = (name, index)
            tables[-1].keys.setdefault(name, (index, index + 1))
            tables[-1].own_end = index + 1
            _value_end(line[found.end():], state)
    tables[-1].end = len(lines)
    return lines, tables


def _canonical(inner: str) -> str:
    return render.join_path(*_parts(inner))


def find(tables: list[Table], path: str, *, array: bool | None = None) -> list[Table]:
    return [t for t in tables if t.path == path and (array is None or t.array == array)]


def line_end(text: str) -> str:
    """How the lines of a text end: as its first does."""
    return "\r\n" if re.match(r"[^\n]*\r\n", text) else "\n"


def ended_as(text: str, new: str) -> str:
    """New lines for a text, ended as its own lines are where those all end one way."""
    if "\r\n" not in text or re.search(r"(?<!\r)\n", text):
        return new
    return re.sub(r"(?<!\r)\n", "\r\n", new)


def text_of(lines: list[str], start: int, end: int) -> str:
    return "".join(lines[start:end])


def comments(text: str) -> list[str]:
    """Each comment of a piece of the file, from its `#`, as it is written."""
    out: list[str] = []
    state: dict[str, object] = {"depth": 0, "string": None}
    for line in text.splitlines():
        at = _value_end(line, state)
        if at is not None:
            out.append(line[at:].rstrip())
    return out


#: What an array of texts is made of: a comment, or a text in single or double marks.
_IN_ARRAY = re.compile(r"""#[^\r\n]*|"(?:\\.|[^"\\])*"|'[^']*'""")


def without_items(value: str, start: int, items: list[tuple[int, int, bool]]) -> str:
    """A list's text with some of its items taken out, each with the comma after it: `items` holds
    where each begins and ends, and whether it goes. The other items, their spacing and the comments
    stay as they are; a line that held only an item taken out goes. Nothing before `start` is touched."""
    for at in range(len(items) - 1, -1, -1):
        begin, end, goes = items[at]
        if not goes:
            continue
        comma = re.compile(r"\s*,[ \t]*").match(value, end)
        if comma:
            end = comma.end()
        elif not any(one[2] for one in items[at + 1:]):
            before = re.compile(r",[ \t]*$").search(value, start, begin)     # the last of them: the comma before it
            begin = before.start() if before else begin
        line, after = value.rfind("\n", 0, begin) + 1, value.find("\n", end) + 1
        if after and line > start and not value[line:begin].strip() and not value[end:after].strip():
            begin, end = line, after
        value = value[:begin] + value[end:]
    return value


def without_names(lines: list[str], table: Table, key: str, gone: set[str]) -> str:
    """The table's own lines with these texts taken out of the array `key` holds. The other texts,
    their spacing and the comments stay as they are; a line that held only a text taken out goes."""
    first, last = table.keys[key]
    held = tomllib.loads(text_of(lines, table.start + 1, table.own_end))
    left = [one for one in held[key] if one not in gone]
    head, value = text_of(lines, table.start, first), text_of(lines, first, last)
    start = _KEY.match(value).end()  # type: ignore[union-attr]
    spans = [found for found in _IN_ARRAY.finditer(value, start) if not found.group().startswith("#")]
    value = without_items(value, start, [(*one.span(), tomllib.loads(f"one = {one.group()}")["one"] in gone) for one in spans])
    new = head + value + text_of(lines, last, table.own_end)
    try:
        if tomllib.loads("".join(new.splitlines(keepends=True)[1:])) == {**held, key: left}:
            return new
    except tomllib.TOMLDecodeError:
        pass
    return set_keys(lines, table, [(key, left)])


def _split_trailer(rest: str) -> tuple[str, str]:
    """A one-line value and what follows it: spaces, a comment, the line's end."""
    body = rest.rstrip("\r\n")
    ending = rest[len(body):]
    i = 0
    while i < len(body):
        ch = body[i]
        if ch in "\"'":
            close = body.find(ch, i + 1) if ch == "'" else _basic_end(body, i + 1)
            i = (close + 1) if close >= 0 else len(body)
            continue
        if ch == "#":
            break
        i += 1
    value_text = body[:i].rstrip()
    return value_text, body[len(value_text):] + ending


def set_keys(lines: list[str], table: Table, wanted: list[tuple[str, object]], *, until: int | None = None,
             dropped: tuple[str, ...] = ()) -> str:
    """The table's own lines (header to `until`, or to its last key) with each wanted key's value
    set: in place where the key is, keeping what is before and after the value; added after the
    last key where it is not. The lines of each `dropped` key the table holds are taken out."""
    stop = table.own_end if until is None else until
    held = list(lines[table.start:stop])
    if held and not held[-1].endswith(("\n", "\r")):
        held[-1] += "\n"
    added: list[str] = []
    for name, value in wanted:
        span = table.keys.get(name)
        line = f"{render.key(name)} = {render.value(value)}"
        if span is None or span[0] >= stop:
            added.append(line + "\n")
            continue
        first, last = span[0] - table.start, span[1] - table.start
        found = _KEY.match(held[first])
        assert found is not None
        if last - first == 1:
            _, trailer = _split_trailer(held[first][found.end():])
            held[first] = held[first][:found.end()] + render.value(value) + trailer
        else:
            held[first] = held[first][:found.end()] + render.value(value) + "\n"
            for at in range(first + 1, last):
                held[at] = ""
    for name in dropped:
        span = table.keys.get(name)
        if span is not None and span[0] < stop:
            for at in range(span[0] - table.start, span[1] - table.start):
                held[at] = ""
    return "".join(held) + "".join(added)
