"""The repository's prose says what the code does, in plain words.

Comments, docstrings, docs and the lines a program prints or writes name no decider, decision
record, planning session, planning note or its path, document section or title, or review
finding. Product code and the user-facing docs also leave out the short ids the planning records
use (F5, O41 and the like), and no file is named after a planning step. Test names keep the id
of the check they make.

Every failure lists each place found, with the file, the line, the kind of prose and the term.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import repo_text_scan as rt  # noqa: E402

SHOWN = 200


def _report(hits: list[rt.Hit]) -> str:
    lines = [str(h) for h in hits[:SHOWN]]
    more = len(hits) - SHOWN
    if more > 0:
        lines.append(f"... and {more} more")
    files = len({h.file for h in hits})
    return f"{len(hits)} found, in {files} files:\n" + "\n".join(lines)


def test_rt_1_prose_names_no_internal_process() -> None:
    hits = [h for h in rt.scan() if h.term != "code"]
    assert not hits, _report(hits)


def test_rt_2_product_code_and_user_docs_hold_no_internal_ids() -> None:
    hits = [h for h in rt.scan() if h.term == "code"]
    assert not hits, _report(hits)


def test_rt_3_no_file_is_named_after_a_planning_step() -> None:
    names = rt.file_names()
    assert not names, f"{len(names)} files:\n" + "\n".join(names)


# The scanner itself: each kind of prose is read, each term is caught, and what is allowed stays
# narrow. A scanner that read nothing would pass the three checks above.

PLANTED_PY = '''"""Module docstring: as Taylor's ruling 3 says."""

# A comment citing Lab — Spec F5 Words §4.2.


def f():
    """Docstring: from Session B's brief."""
    log("written by the dispatch chat, finding 6; see the vault")
    return "O41"
'''


def test_rt_4_the_scanner_reads_every_kind_of_prose() -> None:
    hits = rt.scan_parts("src/poisson_labs/planted.py", rt.python_parts(PLANTED_PY))
    found = {(h.kind, h.term) for h in hits}
    assert ("docstring", "person") in found and ("docstring", "decision") in found
    assert ("comment", "document") in found and ("comment", "section") in found and ("comment", "code") in found
    assert ("docstring", "session") in found
    assert ("string", "planning") in found and ("string", "finding") in found
    # A string that is a code and nothing else is a key on the wire.
    assert not [h for h in hits if h.kind == "string" and h.term == "code"]


@pytest.mark.parametrize(
    ("text", "term"),
    [
        ("per Taylor, 2026-11-26", "person"),
        ("(rulings R1 and R8)", "decision"),
        ("as ruled on 2026-11-23", "decision"),
        ("yes/no 7", "decision"),
        ("OWED: the floor", "decision"),
        ("frozen by Session A", "session"),
        ("the Build B pull request", "session"),
        ("as the session's brief says", "session"),
        ("the dispatch chat", "planning"),
        ("in the vault", "planning"),
        ("poisson labs/projects/flagship/log/x/README.md", "planning"),
        ("contract §18.3", "section"),
        ("Lab — Spec F14 Team Container", "document"),
        ("Flagship — Decisions", "document"),
        ("review finding 4", "finding"),
    ],
)
def test_rt_5_each_term_is_caught(text: str, term: str) -> None:
    hits = rt.scan_parts("tests/f0_server/planted.md", [("text", 1, text)])
    assert term in {h.term for h in hits}, f"{text!r} not caught as {term}"


@pytest.mark.parametrize(
    "text",
    [
        "Copyright (c) 2026 Taylor Kolasinski / Poisson Labs",
        "that path is ruled out",
        "the MCP server asks for the brief form",
        "on: workflow_dispatch",
        "F1.28 installs each scorer extra",  # a test's own id, outside product code
    ],
)
def test_rt_6_plain_words_pass(text: str) -> None:
    assert not rt.scan_parts("tests/f0_server/planted.md", [("text", 1, text)])


@pytest.mark.parametrize(
    ("name", "code"),
    [("src/poisson_labs/x.py", True), ("team/src/poisson_team/x.py", True), ("README.md", True),
     ("docs/for-agents.md", True), ("tests/f5_words/test_x.py", False), ("contract-tests/README.md", False)],
)
def test_rt_7_ids_are_checked_in_product_code_and_user_docs_only(name: str, code: bool) -> None:
    hits = rt.scan_parts(name, [("comment", 1, "# F5's guard holds (O41)")])
    assert bool(hits) is code


PLANTED_JS = """// A comment citing O41.
const url = "http://example.test/P9";  /* the map's page, ruled 2026-11-24 */
show(ctx, "P9", "shown");
const s = 'it is // not a comment: F5';
"""


def test_rt_8a_browser_code_is_held_to_ids_in_its_comments_only() -> None:
    hits = rt.scan_parts("src/poisson_labs/dashboard/planted.js",
                         rt.file_parts_of_text("planted.js", PLANTED_JS))
    found = {(h.line, h.kind, h.term) for h in hits}
    assert (1, "comment", "code") in found
    assert (2, "source", "decision") in found
    assert not [h for h in hits if h.line in (3, 4)], [str(h) for h in hits]


@pytest.mark.parametrize(
    ("name", "caught"),
    [("tests/f4_chat/test_f4_stage_4_rulings.py", True), ("tests/f2/test_f2_build_b.py", True),
     ("contract-tests/UNSAID.md", True), ("tests/f6_mcp/TRIAL.md", True),
     ("tests/f0_dashboard/test_d_contract_1_2.py", True), ("src/poisson_labs/chat/_session.py", False),
     ("src/poisson_labs/runs/_spec.py", False), ("tests/f4_chat/test_f4_more.py", False)],
)
def test_rt_8_file_names(name: str, caught: bool) -> None:
    assert bool(rt.FILE_NAME.search(name)) is caught


def test_rt_9_allowances_stay_narrow() -> None:
    for (name, kind, term), why in rt.ALLOWED.items():
        assert (rt.ROOT / name).is_file(), f"allowed file {name} is gone: drop its entry"
        assert kind == "string" and why
    for name, why in rt.NOT_PROSE.items():
        assert (rt.ROOT / name).is_file() and why
    assert len(rt.ALLOWED) + len(rt.NOT_PROSE) <= 5


CATALOGUE = "contract-tests/src/poisson_contract_tests/catalogue.py"


@pytest.mark.parametrize(
    ("name", "text"),
    [(CATALOGUE, "OT3|contract_lists_every_call|§3.1|the open calls"),
     (CATALOGUE, "§18.12"),
     ("contract-tests/harness/test_harness.py", "§5.5")],
)
def test_rt_9c_the_contract_catalogue_and_its_harness_have_no_section_allowance(
    name: str, text: str
) -> None:
    assert rt.scan_parts(name, [("string", 1, text)])
