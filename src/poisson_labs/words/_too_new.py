"""A tool's document newer than the lab reads: the one rule that says so, and the one sentence
for it.

The lab reads seven of the tools' documents, each at one major. A document of one of those
families at a higher major is `tool_too_new`: the tool is newer than this lab, and pinning the
tool back, or a newer lab, puts it right. Any other id the lab does not know is `schema`:
nothing says a newer lab would read it.

The sentence names the tool and its installed version, the id it printed, the id the lab reads,
and the one command that pins the tool back to the version this release was tested with. The
server builds it where it reads the document and hands it on, and a client prints it as given.
Where no server stands between the tool and the words, the sentence is built here from the
versions of this environment, which are read once, when this module is loaded: no call reads a
file.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from importlib import metadata
from types import MappingProxyType
from typing import Any

REASON = "tool_too_new"
OTHER = "schema"

#: The id the lab reads of each family, and the distribution that prints it.
READS: Mapping[str, str] = MappingProxyType(
    {
        "poisson-prove.diff/1": "poisson-prove",
        "poisson-prove.sweep/1": "poisson-prove",
        "poisson-prove.check/1": "poisson-prove",
        "poisson-prove.runs/1": "poisson-prove",
        "poisson-trace.where/1": "poisson-trace",
        "poisson-trace.compare/1": "poisson-trace",
        "poisson.downstream/1": "poisson-graph",
    }
)



def _tested() -> Mapping[str, str]:
    """The three tools' rows of the release's tested-with table, `poisson_labs._tested.TESTED`,
    where they are written once. That module is plain text with no import and no call, so its
    table is read from its source, not imported: this package loads nothing of the lab's outside
    itself. Read once, when this module is loaded."""
    import ast
    import importlib.util

    spec = importlib.util.find_spec("poisson_labs._tested")
    source = spec.loader.get_source(spec.name) if spec is not None and spec.loader is not None else None  # type: ignore[attr-defined]
    if not isinstance(source, str):
        raise ImportError("poisson_labs._tested could not be read")
    for node in ast.parse(source).body:
        if isinstance(node, ast.Assign) and [getattr(target, "id", None) for target in node.targets] == ["TESTED"]:
            table = ast.literal_eval(node.value)
            return MappingProxyType({tool: table[tool] for tool in sorted(set(READS.values()))})
    raise ImportError("poisson_labs._tested holds no TESTED table")


#: The version of each tool this release was tested with: the rows of the three tools whose
#: documents the lab reads.
TESTED: Mapping[str, str] = _tested()

_MAJOR = re.compile(r"[0-9]{1,6}", re.ASCII)
_VERSION = re.compile(r"[0-9A-Za-z][0-9A-Za-z.+!_-]{0,63}", re.ASCII)

SENTENCE = '{tool}{version} printed {found}, and this poisson-labs reads {reads}; a newer poisson-labs may read it. run: pip install "{tool}=={tested}"'


def _version(text: Any) -> str | None:
    """A version as it may stand in the sentence, or `None`: one word of a version's characters."""
    return text if isinstance(text, str) and _VERSION.fullmatch(text) else None


def _installed(tool: str) -> str | None:
    try:
        return _version(metadata.version(tool))
    except Exception:  # noqa: BLE001 - not installed here, or metadata that cannot be read
        return None


#: Each tool's version in this environment, or `None`. Read here, once.
INSTALLED: Mapping[str, str | None] = MappingProxyType({tool: _installed(tool) for tool in TESTED})


def too_new(found: Any, reads: str) -> bool:
    """Whether `found` is the family of `reads`, one of the seven ids the lab reads, at a higher
    major. Another family's id, an older or equal major, and an id with no major are not."""
    return reads in READS and newer(found, reads)


def newer(found: Any, reads: str) -> bool:
    """Whether `found` is the family of `reads` at a higher major, for any id the lab reads."""
    if not isinstance(found, str):
        return False
    family, _, major = found.rpartition("/")
    own, _, read = reads.rpartition("/")
    return family == own and _MAJOR.fullmatch(major) is not None and int(major) > int(read)


def sentence_of(tool: str, found: Any, reads: str, *, installed: str | None = None, tested: str | None = None) -> str | None:
    """The same sentence for a document of `tool`'s that is not one of the seven, such as Trace's
    fix-check document: `None` unless `found` is the family of `reads` at a higher major."""
    if tool not in TESTED or not newer(found, reads):
        return None
    version = _version(installed) or INSTALLED.get(tool)
    return SENTENCE.format(tool=tool, version=f" {version}" if version else "", found=found, reads=reads,
                           tested=_version(tested) or TESTED[tool])


def reason(found: Any, reads: str) -> str:
    """Why a document that is not `reads` is not read: `tool_too_new` or `schema`."""
    return REASON if too_new(found, reads) else OTHER


def sentence(found: Any, reads: str, *, installed: str | None = None, tested: str | None = None) -> str | None:
    """The one sentence for a document `found` newer than `reads`, or `None` when it is not.

    `installed` is the version of the tool that printed it and `tested` the version to pin back
    to; the server gives both. Left out, they are this environment's. A version nobody knows is
    left out of the sentence, which is otherwise the same."""
    if not too_new(found, reads):
        return None
    tool = READS[reads]
    version = _version(installed) or INSTALLED.get(tool)
    return SENTENCE.format(tool=tool, version=f" {version}" if version else "", found=found, reads=reads,
                           tested=_version(tested) or TESTED[tool])


def not_read(found: Any, reads: str, *, installed: str | None = None, tested: str | None = None) -> dict[str, Any]:
    """What a record says of a document that is not `reads`: the reason and the id found, and for
    `tool_too_new` the sentence."""
    out: dict[str, Any] = {"reason": reason(found, reads), "found": found if isinstance(found, str) else None}
    said = sentence(found, reads, installed=installed, tested=tested)
    if said is not None:
        out["sentence"] = said
    return out


__all__ = ["INSTALLED", "OTHER", "READS", "REASON", "TESTED", "newer", "not_read", "reason", "sentence", "sentence_of", "too_new"]
