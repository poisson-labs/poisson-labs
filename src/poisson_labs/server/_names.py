"""How a name is written in a result record.

One cleaner takes a path of this machine and the characters no name should hold out of a text, and
`Names` writes every name of a record through it. Under keyed tool names it also writes a tool's
name as its keyed form, on its own and wherever it stands as a word of its own in another name.
"""

from __future__ import annotations

import getpass
import hashlib
import hmac
import os
import re
import unicodedata
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from . import _setup as setups
from . import _wire as wire

#: What stands where a path of the machine was.
PATH = "[path]"
_TOOL_IN_RULE = re.compile(r"\btool:([A-Za-z0-9_.\-]+)")
#: The attribute a model call's span names an asked-for tool by.
_ASKED_TOOL = re.compile(r"\.tool_call\.function\.name$")

# --- a path of the machine, and the characters no name should hold ---------------------------------

_PART = r"[^\s/\\'\"<>|:;,()\[\]{}]"
#: What is left of a path once its start is found. A folder's name may hold spaces: words are taken
#: with them only as far as the next separator.
_REST = rf"(?:[/\\]+(?:{_PART}+(?:[ ]+{_PART}+)*(?=[/\\])|{_PART}*))*"
#: Not inside a word, and not inside a longer path or an address.
_STARTS = r"(?<![\w.~/\\\-])"
#: Between two folders, and between them where a path is written flat.
_SLASH, _FLAT = r"[/\\]+", "[-_]"
#: At the first of a run of slashes, so a long run is read once.
_FIRST = r"(?<![/\\])"
#: The folders a path of a computer starts with. A path that starts with any other (`/api/orders`)
#: may be a route's, and is cleaned only when it is one of this machine's own folders.
_TOPS = ("Users|home|root|private|tmp|var|opt|etc|usr|mnt|media|Volumes|srv|Library|Applications|System|nix|snap"
         "|workspaces?|models|data")
_FORMS = (
    r"file://[^\s'\"<>|]*",
    r"\b[A-Za-z]:\\[^\s'\"<>|]*",
    r"(?<!\\)\\\\[^\s\\'\"<>|]+\\[^\s'\"<>|]*",
    rf"{_STARTS}~(?:[A-Za-z_][\w.\-]*)?(?=/){_REST}",
    rf"{_STARTS}/(?:{_TOPS})(?=/+{_PART}){_REST}",
)
#: Account names that name no one: a container's or a hosted machine's.
_NO_ONE = frozenset({"root", "runner", "nobody", "admin", "user", "ubuntu", "app", "poisson", "docker", "vscode", "codespace",
                     "ec2-user", "jenkins"})
_ESCAPE = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]|\x9b[0-?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)?"
                     r"|\x9d[^\x07\x1b\x9c]*(?:\x07|\x9c|\x1b\\)?|\x1b[@-Z\\^_]?")
#: The characters that change the direction a text is read in.
_DIRECTION = frozenset("\u061c\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069")


def _taken_out(ch: str) -> bool:
    return ch in _DIRECTION or unicodedata.category(ch) in ("Cc", "Zl", "Zp")


class Cleaner:
    """The cleaner for this machine: its home folder, its user's name, and the folders given."""

    def __init__(self, *folders: Path) -> None:
        home = os.path.expanduser("~")
        try:
            user = getpass.getuser()
        except (OSError, KeyError, ImportError):
            user = ""
        found = list(_FORMS)
        homes = dict.fromkeys((home, os.path.realpath(home)))
        for folder in dict.fromkeys((*homes, *(form for one in folders for form in (str(one), os.path.realpath(one))))):
            parts = [re.escape(part) for part in re.split(r"[/\\]+", folder) if part]
            if not parts or not os.path.isabs(folder):
                continue
            # A long path, or a person's own home, is no other name's: it is found inside a word
            # too. A short one (`/app`) or a shared account's could be, and is found where a path starts.
            a_persons = folder in homes and len(parts) > 1 and os.path.basename(folder).lower() not in _NO_ONE
            anywhere = a_persons or len(parts) > 2
            found.append(rf"(?i:{_FIRST if anywhere else _STARTS}{_SLASH}{_SLASH.join(parts)})(?![^\W_]){_REST}")
            if a_persons:
                # The same folder written flat, as a folder made from a path is named.
                found.append(rf"(?i:(?<![^\W_])[-_]?{_FLAT.join(parts)})(?![^\W_])")
        for name in dict.fromkeys((user, os.path.basename(home))):
            if len(name) > 2 and name.lower() not in _NO_ONE:
                found.append(rf"(?i:(?<![^\W_])(?:Users|home){_SLASH}{re.escape(name)})(?![^\W_]){_REST}")
        self._paths = re.compile("|".join(f"(?:{one})" for one in found))

    def clean(self, text: str) -> str:
        """`text` with each path of the machine written `[path]`, and each control character, whole
        escape sequence and character that changes the direction of text written U+FFFD. A text
        that holds none of them is returned as it is."""
        if text.isascii() and text.isprintable():
            return self._paths.sub(PATH, text)
        bare = "".join(ch for ch in _ESCAPE.sub("", text) if not _taken_out(ch) and unicodedata.category(ch) != "Cf")
        if self._paths.search(bare):
            # A path is looked for with every unseen character out, so none can hide one.
            return self._paths.sub(PATH, bare)
        return "".join("\ufffd" if _taken_out(ch) else ch for ch in _ESCAPE.sub("\ufffd", text))


# --- the names of one record -----------------------------------------------------------------------


def _plain(value: Any) -> bool:
    return value is None or isinstance(value, (str, bool, int, float))


def _any_of(names: Iterable[str]) -> re.Pattern[str] | None:
    """Any of these names where it stands as a word of its own: with no letter or digit of a longer
    word beside it. The longest is tried first."""
    ends = [(r"(?<![^\W_])" if one[0].isalnum() else "") + re.escape(one) + (r"(?![^\W_])" if one[-1].isalnum() else "")
            for one in sorted(names, key=lambda one: (-len(one), one))]
    return re.compile("|".join(ends)) if ends else None


class Names:
    """How the names of one record are written: cleaned, and with a tool's name in clear or keyed
    with the partner's own key, which is read from the variable the send setting names and is
    never written anywhere.

    The tools a record knows are those the setup file names and those `learn` was given: every
    row of the record's runs is learnt before any name is written."""

    def __init__(self, setup: setups.Setup, *folders: Path) -> None:
        cloud = setup.cloud
        self.keyed = cloud["tool_names"] == "keyed"
        self.word = "keyed" if self.keyed else "clear"
        self.clean = Cleaner(*folders).clean
        self._key: bytes | None = None
        self._tools: set[str] = set()
        #: Each name this record writes otherwise than its source does, and each it must not.
        self._written: dict[str, str] = {}
        self._patterns: tuple[re.Pattern[str] | None, re.Pattern[str] | None] | None = None
        if self.keyed:
            value = os.environ.get(cloud["key_env"] or "")
            if not value:
                raise wire.Refuse("refused", "no_names_key", name=cloud["key_env"] or "key_env")
            self._key = value.encode("utf-8")
            self._learn_setup(setup.table or {})

    # ---- the tools it knows

    def _know(self, *names: Any) -> None:
        self._tools.update(name for name in names if isinstance(name, str) and name.strip())
        self._patterns = None

    def _learn_setup(self, table: dict[str, Any]) -> None:
        depends = table.get("depends")
        for part in depends.values() if isinstance(depends, dict) else ():
            tools = part.get("tools") if isinstance(part, dict) else None
            self._know(*(tools if isinstance(tools, list) else ()))
        rules = table.get("rule")
        for rule in rules if isinstance(rules, list) else ():
            if isinstance(rule, dict) and rule.get("when") in ("tool_called", "tool_not_called"):
                value = rule.get("value")
                self._know(*(value if isinstance(value, list) else (value,)))

    def learn(self, stored: Iterable[dict[str, Any]]) -> None:
        """Know every tool these rows name: those their spans called, those a model asked for, and
        those a Break condition changed. Know the cells of a Break hunt, whose hash is made from
        the condition's name, so that a document names one as the hunt's rows do."""
        if not self.keyed:
            return
        stored = list(stored)
        if any(hunted(row) is not None for row in stored):
            self._written.update({row["config_hash"]: self._hmac(row["config_hash"]) for row in stored
                                  if isinstance(row.get("config_hash"), str) and row["config_hash"]})
        for row in stored:
            meta = row.get("meta") if isinstance(row.get("meta"), dict) else {}
            trace = meta.get("trace")
            spans = trace.get("spans") if isinstance(trace, dict) else None
            for span in spans if isinstance(spans, list) else ():
                if not isinstance(span, dict):
                    continue
                attrs = span["attrs"] if isinstance(span.get("attrs"), dict) else {}
                if span.get("kind") == "tool":
                    self._know(span.get("name"), attrs.get("tool.name"), attrs.get("gen_ai.tool.name"))
                self._know(*(value for key, value in attrs.items() if isinstance(key, str) and _ASKED_TOOL.search(key)))
            hunt = hunted(row)
            if hunt is not None:
                condition = hunt.get("condition")
                changes = condition.get("changes") if isinstance(condition, dict) else None
                for held in (changes, hunt.get("calls")):
                    self._know(*(one.get("tool") for one in (held if isinstance(held, list) else ()) if isinstance(one, dict)))

    def _keyed_in(self, text: str, own_words: bool = False) -> str:
        """`text` with each tool's name in it keyed. With `own_words`, `text` is not a person's to
        choose, and a tool named with one plain word (`higher`) is not looked for in it."""
        if self._patterns is None:
            told = [name for name in self._tools if re.search(r"[\W_]|[a-z0-9][A-Z]", name)]
            self._patterns = _any_of(self._tools), _any_of(told)
        pattern = self._patterns[1 if own_words else 0]
        return text if pattern is None else pattern.sub(lambda found: self._hmac(found.group()), text)

    def _hmac(self, name: str) -> str:
        assert self._key is not None
        return hmac.new(self._key, name.encode("utf-8"), hashlib.sha256).hexdigest()

    # ---- the names

    def tool(self, name: Any) -> Any:
        """A tool's name, or a step's."""
        if type(name) is not str:
            return wire.finite(name) if _plain(name) else None
        return self._hmac(name) if self.keyed else self.clean(name)

    def name(self, value: Any) -> Any:
        """A name a person chose, or a list of them."""
        if isinstance(value, list):
            return [self.name(one) for one in value if not isinstance(one, list)]
        if type(value) is not str:
            return wire.finite(value) if _plain(value) else None
        written = self.clean(self._keyed_in(value) if self.keyed else value)
        if written != value:
            self._written[value] = written
        return written

    def own(self, value: Any) -> Any:
        """The system's own name or id, or a name the lab made from it. It says which project the
        record belongs to, so it is cleaned and never keyed."""
        if type(value) is not str:
            return wire.finite(value) if _plain(value) else None
        written = self.clean(value)
        if value:
            self._written.setdefault(value, written)
        return written

    def text(self, value: Any) -> Any:
        """A word of the lab's or a tool's own, or a list of them."""
        if isinstance(value, list):
            return [self.text(one) for one in value if not isinstance(one, list)]
        if type(value) is not str:
            return wire.finite(value) if _plain(value) else None
        return self.clean(self._keyed_in(value, own_words=True) if self.keyed else value)

    def hunts(self, stored: list[dict[str, Any]]) -> bool:
        """Whether these rows are a Break hunt's and their ids are keyed: a run is a hunt's when any
        of its rows is, so a row Break kept nothing on is keyed with the rest."""
        return self.keyed and any(hunted(row) is not None for row in stored)

    def cell(self, config_hash: Any) -> Any:
        """The hash of a hunt's cell, keyed."""
        return self._hmac(config_hash) if isinstance(config_hash, str) else None

    def row(self, row_id: str) -> str:
        """The id of a hunt's row, keyed and in the form of a row's id."""
        assert self._key is not None
        return wire.keyed_id(self._key, row_id)

    def rule(self, when: Any) -> Any:
        """A rule's condition, with each tool in it keyed."""
        if self.keyed and type(when) is str:
            when = _TOOL_IN_RULE.sub(lambda found: "tool:" + self._hmac(found.group(1)), when)
        return self.text(when)

    def error(self, kind: Any) -> Any:
        """An error's type. A type begins with a capital letter; under keyed names one that does
        not may be a tool's name, and is keyed as one."""
        if self.keyed and type(kind) is str and not kind[:1].isupper():
            return self._hmac(kind)
        return self.name(kind)

    # ---- a tool's document

    def document(self, value: Any) -> Any:
        """A tool's document, or a sentence of one, with each name in it written as it is in the
        rest of the record. Everything else of it, every number's own characters among it, stays."""
        self._names_of(value)
        known = _any_of(self._written)

        def between(text: str) -> str:
            # A document's sentence may be laid out over lines: its own breaks and tabs are kept.
            return "".join(part if part in ("\n", "\t") else self.text(part) for part in re.split(r"([\n\t])", text))

        def written(text: str) -> str:
            out, at = [], 0
            for found in known.finditer(text) if known is not None else ():
                out += [between(text[at:found.start()]), self._written[found.group()]]
                at = found.end()
            return "".join(out) + between(text[at:])

        def walk(held: Any) -> Any:
            if type(held) is str:                    # a number kept as its characters is left as it is
                return written(held)
            if isinstance(held, dict):
                return {written(key): walk(inner) for key, inner in held.items()}
            if isinstance(held, list):
                return [walk(inner) for inner in held]
            return held

        return walk(value)

    def _names_of(self, value: Any) -> None:
        """Take in the names a document of Prove's holds: its events and its cells' axis values."""
        if isinstance(value, dict):
            for key, inner in value.items():
                if key in ("event", "events"):
                    self.name(inner)
                elif key == "config" and isinstance(inner, dict):
                    self.name([one for one in inner if one != "scenario"])
                    self.name(list(inner.values()))
                else:
                    self._names_of(inner)
        elif isinstance(value, list):
            for inner in value:
                self._names_of(inner)


def hunted(row: dict[str, Any]) -> dict[str, Any] | None:
    """What a Break hunt keeps on a row it ran, or `None` for a row of anything else."""
    meta = row.get("meta")
    held = meta.get("poisson_break") if isinstance(meta, dict) else None
    return held if isinstance(held, dict) else None
