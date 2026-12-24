"""F1.12 to F1.14: the README and the PyPI card, read from the built files (lane U).

The README is the long text the wheel's metadata carries, which is what PyPI shows as the card.
The card's summary is the metadata's one-line `Summary`.
"""

from __future__ import annotations

import re

import pytest
from packaging.version import InvalidVersion, Version

import f1_support as s
from f1_support import Lab


def _near(text: str, first: str, second: str, within: int = 240) -> bool:
    """Whether two phrases stand within a few lines of each other, whatever the case."""
    flat = " ".join(text.split()).lower()
    starts = [found.start() for found in re.finditer(re.escape(first.lower()), flat)]
    others = [found.start() for found in re.finditer(re.escape(second.lower()), flat)]
    return any(abs(one - other) <= within for one in starts for other in others)


# --- F1.12 ----------------------------------------------------------------------------------------


def test_f1_12_the_readme_holds_the_tested_with_table(lab: Lab) -> None:
    # Rows of cells split by `|`, a row for each requirement and one for Python.
    table = s.tested_with(lab.wheel.readme)
    # With the one install (F1.24): a row for each requirement, the two extras' packages among
    # them, and `Python`.
    assert set(table) == lab.wheel.requirement_names | {"anthropic", "openai", "Python"}


def test_f1_12_each_requirements_row_gives_one_exact_version(lab: Lab) -> None:
    table = s.tested_with(lab.wheel.readme)
    for name in lab.wheel.requirement_names:
        try:
            Version(table[name])
        except InvalidVersion:
            pytest.fail(f"the tested-with row for {name} is not one exact version: {table[name]!r}")


def test_f1_12_the_python_row_names_3_11_3_12_and_3_13(lab: Lab) -> None:
    table = s.tested_with(lab.wheel.readme)
    assert s.python_versions(table["Python"]) == list(s.PYTHONS)


def test_f1_12_the_sdists_readme_is_the_card(lab: Lab) -> None:
    inside = lab.sdist.inside()
    readmes = [name for name in inside if "/" not in name and name.split(".")[0] == "README"]
    assert len(readmes) == 1, readmes
    assert inside[readmes[0]].decode("utf-8").strip() == lab.wheel.readme.strip()
    assert s.body(lab.sdist.metadata).strip() == lab.wheel.readme.strip()


def test_f1_12_the_reading_of_the_table() -> None:
    # The check can fail, and a heading row is not a row.
    text = "Tested with:\n\n| | version |\n|---|---|\n| `poisson-graph` | 0.1.0 |\n| mcp | 2.3.0 |\n| Python | 3.11, 3.12, 3.13 |\n"
    assert s.tested_with(text) == {"poisson-graph": "0.1.0", "mcp": "2.3.0", "Python": "3.11, 3.12, 3.13"}
    assert s.tested_with("| mcp | 2.3.0 |\n| python | 3.11 to 3.13 |") == {"mcp": "2.3.0", "Python": "3.11 to 3.13"}
    with pytest.raises(AssertionError):
        s.tested_with("no table here")
    with pytest.raises(AssertionError):
        s.tested_with("| mcp | 2.3.0 | extra |")
    # Another section's table is not read, and the section is there once.
    other = "## First\n| a | b | c |\n|---|---|---|\n| 1 | 2 | 3 |\n"
    assert s.tested_with(other + "## Tested with\n| mcp | 2.3.0 |\n## Last\n| x | y |\n") == {"mcp": "2.3.0"}
    with pytest.raises(AssertionError):
        s.tested_with(other)
    with pytest.raises(AssertionError):
        s.tested_with(other + "## Tested with\n| mcp | 2.3.0 | extra |\n")


# --- F1.13 ----------------------------------------------------------------------------------------


@pytest.mark.parametrize("word", s.UNBUILT)
def test_f1_13_the_readme_names_nothing_that_does_not_work_yet(lab: Lab, word: str) -> None:
    # A whole word, whatever its case.
    found = s.word_pattern(word).search(lab.wheel.readme)
    assert found is None or not s.still_unbuilt(word, lab.wheel.version), f"the README says {found.group(0)!r}"


@pytest.mark.parametrize("word", s.UNBUILT)
def test_f1_13_the_cards_summary_names_nothing_that_does_not_work_yet(lab: Lab, word: str) -> None:
    for summary in (lab.wheel.summary, str(lab.sdist.metadata["Summary"] or "")):
        found = s.word_pattern(word).search(summary)
        assert found is None or not s.still_unbuilt(word, lab.wheel.version), f"the summary says {found.group(0)!r}"


def test_f1_13_a_word_leaves_the_list_only_at_the_version_that_makes_it_work() -> None:
    # The check can fail: the two words are held on every version before 0.1.0a1, and the other
    # two on every version.
    for word in ("chat", "dashboard"):
        assert s.still_unbuilt(word, "0.0.1") and s.still_unbuilt(word, "0.1.0.dev1")
        assert not s.still_unbuilt(word, "0.1.0a1") and not s.still_unbuilt(word, "0.1.0rc1")
        assert not s.still_unbuilt(word, "0.1.0") and not s.still_unbuilt(word, "0.2.0")
    for word in ("Poisson Cloud", "login"):
        assert s.still_unbuilt(word, "0.1.0") and s.still_unbuilt(word, "9.0")


def test_f1_13_the_cards_summary_is_one_plain_sentence(lab: Lab) -> None:
    summary = lab.wheel.summary
    assert summary.strip() == summary and summary, "there is no summary"
    assert "\n" not in summary
    assert summary.endswith(".") and not re.search(r"[.!?]\s", summary), "not one sentence"
    assert not re.search(r"[*_`#\[\]<>|]", summary), "the summary carries markup"
    assert lab.sdist.metadata["Summary"] == summary


def test_f1_13_the_readme_says_it_is_a_pre_release(lab: Lab) -> None:
    # A final release gives the plain install line, and `--pre` is on no line of its README.
    if s.is_final(lab.wheel.version):
        assert "--pre" not in lab.wheel.readme, "a final release's README still asks for --pre"
        return
    assert re.search(r"\bpre-?release\b", lab.wheel.readme, re.IGNORECASE)


def test_f1_13_the_readme_gives_the_install_command_with_pre(lab: Lab) -> None:
    if s.is_final(lab.wheel.version):
        assert re.search(r"pip install poisson-labs(?![\w=\[-])", lab.wheel.readme)
        return
    assert re.search(r"pip install --pre poisson-labs(?![\w-])", lab.wheel.readme)


def test_f1_13_the_reading_sees_a_whole_word_in_any_case() -> None:
    # The check can fail.
    assert s.word_pattern("chat").search("a chat in your terminal")
    assert s.word_pattern("dashboard").search("it opens no Dashboard.")
    assert s.word_pattern("Poisson Cloud").search("sent to poisson\ncloud later")
    assert s.word_pattern("login").search("`poisson login`")
    assert not s.word_pattern("Break").search("nothing breaks")
    assert not s.word_pattern("Trace").search("no traceback")
    assert not s.word_pattern("chat").search("chatter")


# --- F1.14 ----------------------------------------------------------------------------------------


def _needs(lab: Lab) -> str:
    """The README without its tested-with table: what a release was tested with is not a
    statement of what the package needs."""
    return "\n".join(line for line in lab.wheel.readme.splitlines() if "|" not in line)


def test_f1_14_the_readme_states_the_python_versions(lab: Lab) -> None:
    needs = _needs(lab)
    assert all(s.word_pattern(version).search(needs) for version in ("3.11", "3.13"))
    assert _near(needs, "Python", "3.11", within=60) and _near(needs, "Python", "3.13", within=60)


def test_f1_14_the_readme_states_git_2_24(lab: Lab) -> None:
    assert _near(_needs(lab), "git", "2.24", within=60)


def test_f1_14_the_readme_states_a_full_clone_for_a_pull_request_question(lab: Lab) -> None:
    assert _near(_needs(lab), "full clone", "pull request")


def test_f1_14_the_readme_states_git_2_44_for_a_partial_clone(lab: Lab) -> None:
    needs = _needs(lab)
    assert _near(needs, "git", "2.44", within=60)
    assert _near(needs, "2.44", "partial clone")
