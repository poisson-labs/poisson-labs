"""The rules of an agent version, written out a second time, by hand.

`expected(top, place, …)` works out the identity document of a made-up repository from its files
and nothing of the lab's: what a file's content is, which files are the agent's code, which of the
setup's tables are the agent's. A test holds the lab's document against this one, so a mistake the
lab makes the same way everywhere is still a mistake here.

The files that belong to the version are named by the test, never found by a rule: a test says
"these files and no others", and the lab has to agree.
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import stat
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

SCHEMA = "poisson.lab.agent_version_identity/1"
KEYS = {"schema", "system", "code", "setup", "models", "prompt_files"}
CROCKFORD = "0123456789abcdefghjkmnpqrstvwxyz"
#: Every reason a run may have for having no agent version, the first of two that both hold first.
REASONS = ("files_not_read", "files_not_named", "version_changed")


def canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def digest(value: Any) -> str:
    return sha(canonical(value))


def id_of(hexdigest: str) -> str:
    """`agv_` and the first 128 bits, in lowercase Crockford base 32: 26 letters, the first
    holding the two bits left over."""
    number, out = int(hexdigest[:32], 16), ""
    for _ in range(26):
        out = CROCKFORD[number & 31] + out
        number >>= 5
    return "agv_" + out


def content_of(kind: str, data: bytes) -> str:
    """A file's content: the word for its kind, a zero byte and its bytes, where a line ends one
    way whatever the disk has, unless the file holds a zero byte itself or is a link."""
    if kind != "link" and b"\x00" not in data:
        data = data.replace(b"\r\n", b"\n")
    return sha(kind.encode("ascii") + b"\x00" + data)


def content(file: Path) -> str:
    """The content of a file on a disk that keeps who may run it."""
    held = os.lstat(file)
    if stat.S_ISLNK(held.st_mode):
        return content_of("link", os.fsencode(os.readlink(file)))
    return content_of("runnable" if held.st_mode & stat.S_IXUSR else "plain", file.read_bytes())


def code_of(top: Path, files: Iterable[str]) -> str:
    return digest([[path, content(top / path)] for path in sorted(files)])


def setup_of(doc: Mapping[str, Any]) -> str:
    """The digest of the agent's tables of a setup, given as it parses."""
    kept: dict[str, Any] = {name: copy.deepcopy(doc[name]) for name in ("entry", "hosts", "env", "agent", "depends") if name in doc}
    for part in kept.get("depends", {}).values():
        part.pop("cited", None)
        part.pop("cites", None)
    if "turn_target" in doc.get("conversation", {}):
        kept["conversation"] = {"turn_target": doc["conversation"]["turn_target"]}
    kept["model"] = {key: doc["model"][key] for key in ("client", "model_env") if key in doc["model"]}
    return digest(kept)


def expected(top: Path, doc: Mapping[str, Any], code: Iterable[str], prompts: Iterable[str] = (), *, model: str | None = None) -> dict[str, Any]:
    """The whole identity document of the files as they stand."""
    return {"schema": SCHEMA, "system": doc["system"]["id"], "code": code_of(top, code), "setup": setup_of(doc),
            "models": {"agent": model or doc["model"]["requested"]},
            "prompt_files": [{"path": path, "content": content(top / path) if os.path.lexists(top / path) else None} for path in sorted(prompts)]}


def moved(before: Mapping[str, Any], after: Mapping[str, Any]) -> set[str]:
    """The inputs that differ between two identity documents."""
    assert set(before) == set(after) == KEYS, (sorted(before), sorted(after))
    return {key for key in KEYS if before[key] != after[key]}
