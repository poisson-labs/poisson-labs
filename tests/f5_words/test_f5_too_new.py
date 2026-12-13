"""A tool's document newer than the lab reads: the one rule, the one sentence, and whose sentence
is printed.

The rule: of the seven documents of the tools' the lab reads, each at one major, the same family
at a higher major is `tool_too_new`; any other id is `schema`. The sentence names the tool and its
installed version, the id found, the id read, and the command pinning the tool back to the version
the release was tested with. A server that read the document builds the sentence and hands it on
in `not_read.sentence`; the words layer prints that as given, and builds its own only where no
server did.
"""

from __future__ import annotations

import importlib
import re
from typing import Any

import pytest

import f5_documents as d
import f5_fixed_text as t
import f5_support as s
from f5_support import answered

SEVEN = {
    "poisson-prove.diff/1": "poisson-prove", "poisson-prove.sweep/1": "poisson-prove", "poisson-prove.check/1": "poisson-prove",
    "poisson-prove.runs/1": "poisson-prove", "poisson-trace.where/1": "poisson-trace", "poisson-trace.compare/1": "poisson-trace",
    "poisson.downstream/1": "poisson-graph",
}
GIVEN = ('poisson-prove 9.8.7 printed poisson-prove.diff/2, and this poisson-labs reads poisson-prove.diff/1; '
         'a newer poisson-labs may read it. run: pip install "poisson-prove==1.2.3"')


def rule() -> Any:
    return importlib.import_module("poisson_labs.words._too_new")


def test_the_rule_covers_the_seven_documents_and_names_each_ones_tool() -> None:
    assert dict(rule().READS) == SEVEN


@pytest.mark.parametrize("reads", sorted(SEVEN))
def test_a_higher_major_of_the_family_is_too_new_and_any_other_id_is_schema(reads: str) -> None:
    family = reads.rpartition("/")[0]
    for found in (f"{family}/2", f"{family}/9", f"{family}/10", f"{family}/999999"):
        assert rule().reason(found, reads) == "tool_too_new", found
        assert rule().too_new(found, reads) is True
    others = [reads, f"{family}/0", f"{family}/01x", f"{family}/", family, f"{family}x/2", f"{family}/2/", f"x{family}/2",
              f"{family}/-2", f"{family}/2.0", f"{family}/ 2", f"{family}/1234567", f"{family}/٢", f"{family}/²", "acme.diff/2",
              "", None, 2, {"schema": f"{family}/2"}]
    others += [f"{other.rpartition('/')[0]}/2" for other in SEVEN if other != reads]
    for found in others:
        assert rule().reason(found, reads) == "schema", found
        assert rule().sentence(found, reads) is None, found


def test_an_id_the_lab_does_not_read_has_no_newer_major() -> None:
    """The rule is for the seven: an id outside them is never `tool_too_new`, whatever is found."""
    for reads in ("poisson-prove.viewpair/7", "poisson.api.comparison/1", "acme.diff/1", ""):
        family = reads.rpartition("/")[0]
        assert rule().reason(f"{family}/8", reads) == "schema"
        assert rule().not_read(f"{family}/8", reads) == {"reason": "schema", "found": f"{family}/8"}


@pytest.mark.parametrize("reads", sorted(SEVEN))
def test_the_sentence_names_the_tool_both_ids_and_the_pin_back(reads: str) -> None:
    tool, found = SEVEN[reads], reads.rpartition("/")[0] + "/2"
    said = rule().sentence(found, reads, installed="0.7.0", tested="0.5.2")
    assert said == (f'{tool} 0.7.0 printed {found}, and this poisson-labs reads {reads}; a newer poisson-labs may read it. '
                    f'run: pip install "{tool}==0.5.2"')
    assert rule().not_read(found, reads, installed="0.7.0", tested="0.5.2") == {"reason": "tool_too_new", "found": found, "sentence": said}
    assert rule().not_read(f"acme.{found}", reads) == {"reason": "schema", "found": f"acme.{found}"}


def test_the_versions_nobody_gave_are_this_environments() -> None:
    """Left out, the installed version is the one this environment holds and the pin is the
    version the release was tested with."""
    r = rule()
    for reads, tool in SEVEN.items():
        found = reads.rpartition("/")[0] + "/2"
        installed = r.INSTALLED[tool]
        assert installed is not None, f"{tool} is not installed for this Python: the sentence would name no version"
        assert r.sentence(found, reads) == r.sentence(found, reads, installed=installed, tested=r.TESTED[tool])


def test_a_version_nobody_knows_is_left_out_and_never_made_up(monkeypatch: pytest.MonkeyPatch) -> None:
    r = rule()
    monkeypatch.setattr(r, "INSTALLED", {tool: None for tool in r.TESTED})
    said = r.sentence("poisson-trace.where/2", "poisson-trace.where/1")
    assert said == ('poisson-trace printed poisson-trace.where/2, and this poisson-labs reads poisson-trace.where/1; '
                    'a newer poisson-labs may read it. run: pip install "poisson-trace==' + r.TESTED["poisson-trace"] + '"')
    # A version that is not one word of a version's characters is not printed either.
    for odd in ("0.7.0 && rm", "0.7\n.0", "", "\x1b[31m1.0", 7, "v" * 65):
        assert r.sentence("poisson-trace.where/2", "poisson-trace.where/1", installed=odd, tested=odd) == said, odd


# --- whose sentence is printed ----------------------------------------------------------------------


def _marked(not_read: dict[str, Any]) -> list[Any]:
    lab = t.lab()
    held = d.comparison(d.worse_diff(), not_read=not_read)
    return [lab.verdict(held), lab.verdict(held, names=False), lab.stats(held)]


def test_the_servers_sentence_is_printed_as_given() -> None:
    """A comparison the server marks `tool_too_new` with its sentence: that sentence alone, as
    given. Its versions are not this environment's, so nothing was built here."""
    assert rule().INSTALLED["poisson-prove"] != "9.8.7"
    for answer in _marked({"reason": "tool_too_new", "found": "poisson-prove.diff/2", "sentence": GIVEN}):
        assert t.said(answer) == [GIVEN]
        assert [line.about for line in answer.lines] == ["tool_too_new"] and [line.tool for line in answer.lines] == [None]
        assert answer.word is None and answer.rows == () and answer.next is None
        assert answer.allowed.verdict_words == () and t.verdict_words_in(t.everything(answer)) == []


@pytest.mark.parametrize("given", [None, "", 7, ["x"], GIVEN + "\x1b[2J", GIVEN + "\nUpgrade", "x" * 401])
def test_a_sentence_that_cannot_be_printed_is_not_and_the_layer_builds_its_own(given: Any) -> None:
    for answer in _marked({"reason": "tool_too_new", "found": "poisson-prove.diff/2", "sentence": given}):
        assert t.is_too_new(t.said(answer), "poisson-prove.diff/2"), t.said(answer)
        assert rule().TESTED["poisson-prove"] in t.said(answer)[0]


@pytest.mark.parametrize("not_read", [
    {"reason": "schema", "found": "acme.diff/2", "sentence": GIVEN},
    {"reason": "verdict_word", "found": "regressed", "sentence": GIVEN},
    {"reason": "schema", "found": "poisson-prove.diff/2"},
    {"reason": "tool_too_new", "found": "acme.diff/2"},
    {"reason": "tool_too_new", "found": None},
    {"reason": None, "found": "poisson-prove.diff/2", "sentence": GIVEN},
])
def test_only_too_new_gets_the_sentence(not_read: dict[str, Any]) -> None:
    """Any other reason keeps the newer-version line, whatever else the record holds; and
    `tool_too_new` with no sentence and an id that is not Prove's `diff` at a higher major has
    nothing to build one from."""
    for answer in _marked(not_read):
        assert t.said(answer) == [t.NEWER_VERSION]


def test_evidence_and_where_say_it_for_a_comparison_marked_too_new() -> None:
    lab = t.lab()
    held = d.comparison(d.worse_diff(), not_read={"reason": "tool_too_new", "found": "poisson-prove.diff/2", "sentence": GIVEN})
    rows = {"schema": "poisson.api.list/1", "items": []}
    assert t.said(lab.evidence(rows, comparison=held, scenario="refund_request")) == [GIVEN]
    assert t.said(lab.where(d.worse_where(), comparison=held, scenario="refund_request")) == [GIVEN]


def test_the_too_new_answer_reads_nothing_during_a_call() -> None:
    """F5.3: with the clock, the files and the network closed, the same sentence, twice."""
    result = answered(document=s.envelope("poisson.downstream/2"))
    held = d.comparison(d.worse_diff(schema="poisson-prove.diff/2"), verdict="worse")
    for call in (lambda: s.lab().downstream(result, label="x"), lambda: s.lab().verdict(held), lambda: s.lab().stats(held)):
        first = t.said(call())
        with s.closed():
            assert t.said(call()) == first == t.said(call())
        assert len(first) == 1 and re.search(r" printed \S+/2, and this poisson-labs reads \S+/1; ", first[0])
