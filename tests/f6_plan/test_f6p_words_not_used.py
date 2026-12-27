"""No line of the package says that a change does not reach a scenario, or that one is clear of it.

"Not seen" is what recorded runs showed, and they may be of older code: it is no proof that an
edit cannot reach a scenario. The package is read whole: each string of its Python as the program
holds it, pieces joined, and every comment, and the text of its pages' JavaScript, HTML and
templates. Then each line of a plan is held to the words the lab's sentences never use.
"""

from __future__ import annotations

import ast
import importlib.util
import io
import re
import sys
import tokenize
from pathlib import Path

import pytest

import f6p_support as s

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "f5_words"))

NOT_USED = {
    "does not reach it": r"\b(?:does|do|did) not reach (?:it|them)\b|\bdoesn't reach\b",
    "cannot reach it": r"\bcannot reach (?:it|them|a scenario|the scenario)\b",
    "clear of the change": r"\bclear of (?:this|the|that) (?:change|edit)\b|\bnot clear\b",
    "none could be left out": r"\bcould be left out\b",
    "none used what the edit touches": r"\bused what the edit touches\b",
    "none reached this change": r"\bnone (?:of them )?reached this change\b",
    "the scenarios that reach, with those not known left unsaid": r"\bthe scenarios the change reaches(?! or whose reach is not known)(?!,? or may)\b",
}
READ = (".py", ".js", ".html", ".template", ".toml", ".txt", ".md")


def package() -> Path:
    spec = importlib.util.find_spec("poisson_labs")
    assert spec is not None and spec.origin is not None
    return Path(spec.origin).parent


def joined(node: ast.JoinedStr) -> str:
    """An f-string's text, with `{}` where a value goes."""
    return "".join(str(part.value) if isinstance(part, ast.Constant) else "{}" for part in node.values)


def of_python(source: str) -> list[str]:
    """Each string of a module as the program holds it, and each run of comment lines."""
    out: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.JoinedStr):
            out.append(joined(node))
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            out.append(node.value)
    comments = [token.string.lstrip("#: ") for token in tokenize.generate_tokens(io.StringIO(source).readline) if token.type == tokenize.COMMENT]
    return [*out, " ".join(comments)]


def of_text(source: str) -> list[str]:
    """The text whole, with the marks between one piece of a string or a comment and the next gone."""
    text = re.sub(r"[\"'`]\s*\+\s*[\"'`]", "", source)
    return [re.sub(r"\n\s*(?:\*|//|#)\s?", " ", text)]


def said(file: Path) -> list[str]:
    source = file.read_text(encoding="utf-8")
    return [" ".join(one.split()) for one in (of_python(source) if file.suffix == ".py" else of_text(source))]


def hits(texts: list[str]) -> list[str]:
    found = []
    for text in texts:
        for name, pattern in NOT_USED.items():
            found += [f"{name}: …{text[max(0, m.start() - 60):m.end() + 40]}…" for m in re.finditer(pattern, text, re.I)]
    return found


def test_no_line_of_the_package_says_a_change_does_not_reach_a_scenario() -> None:
    files = sorted(file for file in package().rglob("*") if file.is_file() and file.suffix in READ)
    assert {".py", ".js", ".template"} <= {file.suffix for file in files}
    found = [f"{file.relative_to(package())}: {hit}" for file in files for hit in hits(said(file))]
    assert found == [], "\n".join(found)


@pytest.mark.parametrize("source", [
    'A = ("5 scenarios are left out: the change does "\n     "not reach them in recorded runs.")',
    'def f(n):\n    return f"{n} are left out, each clear " f"of this change"',
    "# a request left out because the change\n# does not reach it\nA = 1",
])
def test_the_search_reads_a_line_through_its_joins(source: str) -> None:
    """The search itself: a sentence broken over two strings or two comment lines is still found."""
    assert hits([" ".join(one.split()) for one in of_python(source)]), source


@pytest.mark.parametrize("source", ['x = "none of its recorded conversations used what " +\n  "the edit touches."',
                                    "/** Why.\n   * left out because the change\n   * does not reach it says so. */"])
def test_the_search_reads_a_pages_line_through_its_joins(source: str) -> None:
    assert hits([" ".join(one.split()) for one in of_text(source)]), source


def test_each_line_of_a_plan_holds_no_word_the_labs_sentences_never_use() -> None:
    import f5_text

    when = s.recorded(1510, "2026-12-10", "2026-12-25")
    lines = [s.in_plan(n, when, way) for n in (1, 5) for way in (s.BY_COMMAND, s.BY_CALL, None)]
    lines += [s.left_out(n, when, what) for n in (1, 5) for what in ("this change", "refunds-api")]
    lines += ["No scenario was seen to reach this change, in 240 conversations recorded 2026-12-25, so the smaller comparison has nothing to run.",
              "6 scenarios are left out, as asked. Whether the change reaches 1 of them is not known."]
    for line in lines:
        words = set(re.findall(r"[a-z']+", line.lower()))
        assert words & {word.lower() for word in f5_text.FORBIDDEN if " " not in word} == set(), line
        assert not [phrase for phrase in (*f5_text.NEVER_PHRASES, *(word for word in f5_text.FORBIDDEN if " " in word)) if phrase in line.lower()], line


def test_the_servers_instructions_name_the_call_to_make_after_an_edit_and_are_read_whole() -> None:
    """The sentence stands once, after what the server can do and before what it cannot. A coding
    agent's client cuts instructions at 4,096 characters, so all of them are under that."""
    from poisson_labs import mcp_plan

    sentence = "After an edit to a file of the agent's system, call downstream with ask files to learn what the edit reaches."
    assert mcp_plan.INSTRUCTIONS == s.INSTRUCTIONS
    assert mcp_plan.INSTRUCTIONS.count(f"It can plan a run. {sentence} It cannot start a run") == 1
    assert len(mcp_plan.INSTRUCTIONS) < 4096 and len(mcp_plan.INSTRUCTIONS.encode()) < 4096
