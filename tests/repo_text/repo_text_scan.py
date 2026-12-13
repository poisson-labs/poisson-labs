"""Read the repository's prose and report the words that belong to the project's internal
planning records rather than to the code.

Prose is every comment and docstring of a Python file, every other string literal (the lines a
program prints, logs or writes into a generated file come from these), and the whole text of
every Markdown, text, TOML, YAML, JSON, JavaScript, CSS, HTML and Dockerfile in the tree.

Two lists are checked:

- PROCESS: people named as deciders, decision records and their ids, planning-session names,
  planning notes and their paths, document section signs and document titles, review finding
  ids. These are checked in all prose.
- CODES: the short ids the planning records give features, calls and checks (F5, O41, OT56,
  KD.18 and the like). Test names and test docstrings keep them, since a test is named by the
  check it makes; product code and the user-facing docs say what they mean in words instead.

The files are the ones git tracks, so the tree is read as it would be published.
"""

from __future__ import annotations

import ast
import io
import re
import subprocess
import tokenize
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# The scanner's own sources hold the patterns below; they are the one place the words may stand.
OWN = ("tests/repo_text/repo_text_scan.py", "tests/repo_text/test_repo_text.py")

PROCESS: dict[str, str] = {
    "person": r"\bTaylor\b(?! Kolasinski)",
    "decision": r"\b[Rr]ul(?:ing|ings|ed)\b(?! out)|\byes/nos?\b|\byeses\b|\bOWED\b|\bas recommended\b",
    "session": r"\b[Ss]essions? [AB]\b|\b(?:Build|build) B\b|\b(?:Tests|tests) A\b"
    r"|\b(?:the|session's|its|this) brief\b(?! form)|\bper the brief\b",
    "planning": r"\b[Dd]ispatch(?:ed|es|ing)?\b|\b[Vv]ault\b|Obsidian"
    r"|projects/(?:flagship|proofload|trace|keyless-demo|break|task-generator|change-attribution)"
    r"|engineering/(?:prompts|running|reviews|notes)",
    "section": r"§",
    "document": r"\b(?:Lab|Flagship|Trace|Prove|Tasks|Break|Graph|Local Product|Demo Stack|Keyless Demo"
    r"|Change Attribution|Standards|Poisson Labs|Contract|Repairs|Cloud Local) — "
    r"|\bSpec (?:F\d|[A-Z][a-z]+ [A-Z])",
    "finding": r"\b[Ff]indings? (?:\d|[A-Z]{1,3}\d)",
}

# In a string literal "dispatch" is also GitHub's `workflow_dispatch` event and a method name; only
# the planning sense is a hit there.
STRING_PROCESS = dict(PROCESS)
STRING_PROCESS["planning"] = PROCESS["planning"].replace(
    r"\b[Dd]ispatch(?:ed|es|ing)?\b", r"\b[Dd]ispatch (?:chats?|prompts?|decisions|rules)\b"
)

CODES = (
    r"\b(?:"
    r"F\d{1,2}[ab]?(?:\.\d+)?"  # features and their checks: F5, F14, F2b, F1.28
    r"|O\d{1,2}|C\d{1,2}(?:\.\d+)?"  # the API contract's calls: O41, C21.2
    r"|(?:OT|LT|FT|KT|PT|RF|FP|JN|KD|DR|TC|MP|PP|MF|MB|TF|PD|JW|DWN|ORC|PIN|PR|SS|TR|LF)\.?\d{1,3}"
    r"|[A-Z]\.\d{1,3}"  # lettered checks: M.41, D.35
    r"|[ABEHMNPQRSTUV]\d{1,2}"  # lettered decision and need ids: R22, V7, N19
    r"|UNSAID"
    r"|[Ss]tage \d"
    r")\b"
)

TEXT_SUFFIXES = {".md", ".txt", ".toml", ".yml", ".yaml", ".json", ".jsonl", ".js", ".css", ".html",
                 ".cfg", ".ini", ".sh", ".template"}
TEXT_NAMES = {"Dockerfile", "NOTICE", "LICENSE", ".gitignore", "SHA256SUMS", "LABEL"}

# Product code and the docs a user reads: these hold no internal codes either.
PRODUCT = ("src/", "team/", "README.md", "CHANGELOG.md", "docs/", "examples/")

# Files that are not the project's prose.
NOT_PROSE = {
    "team/src/poisson_team/eff_large_wordlist.txt": "the EFF's diceware word list, kept as published",
}

# (file, kind, term): one place where a word is the subject of the code and not a mention of it.
ALLOWED = {
    ("tests/f11_runs/test_f11_harness.py", "string", "person"):
        "the check that the harness's sources name no decider holds the phrase it looks for",
    ("tests/f11_runs/test_f11_harness.py", "string", "decision"):
        "the check that the harness's sources name no decision label holds the word it looks for",
    ("tests/keyless_demo/test_kd_prompt.py", "string", "section"):
        "the check that the agent prompt cites no section holds the sign it looks for",
}

NOQA = re.compile(r"#\s*(?:noqa|type:\s*ignore|fmt:|pragma)[^#]*")

PROCESS_RE = {k: re.compile(v) for k, v in PROCESS.items()}
STRING_PROCESS_RE = {k: re.compile(v) for k, v in STRING_PROCESS.items()}
CODES_RE = re.compile(CODES)
WHOLE_CODE = re.compile(rf"^\s*{CODES}\s*$")

FILE_NAME = re.compile(
    r"(?:^|[/_.-])(?:rulings?|build_b|tests_a|stage_\d|unsaid|contract_1_2|spec_reserved|trial\.md)(?:$|[/_.-])",
    re.IGNORECASE,
)


@dataclass(frozen=True, order=True)
class Hit:
    file: str
    line: int
    kind: str  # comment, docstring, string, text, source (browser code)
    term: str
    text: str

    def __str__(self) -> str:
        return f"{self.file}:{self.line}: [{self.kind}/{self.term}] {self.text}"


def tracked(root: Path = ROOT) -> list[str]:
    out = subprocess.run(["git", "ls-files", "-z"], cwd=root, capture_output=True, text=True, check=True).stdout
    return sorted(f for f in out.split("\0") if f)


def python_parts(source: str) -> list[tuple[str, int, str]]:
    """Each comment, each docstring line and each line of every other string literal, as
    (kind, line number, text)."""
    parts: list[tuple[str, int, str]] = []
    for tok in tokenize.generate_tokens(io.StringIO(source).readline):
        if tok.type == tokenize.COMMENT:
            parts.append(("comment", tok.start[0], NOQA.sub("", tok.string)))
    tree = ast.parse(source)
    docstrings: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = node.body
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
                    and isinstance(body[0].value.value, str):
                docstrings.add(id(body[0].value))
                for i, line in enumerate(body[0].value.value.split("\n")):
                    parts.append(("docstring", body[0].lineno + i, line))
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docstrings:
            for i, line in enumerate(node.value.split("\n")):
                parts.append(("string", node.lineno + i, line))
    return parts


#: Files of browser code: their prose is in their comments; the rest is code.
BROWSER = {".js", ".css", ".html"}


def browser_comments(text: str, line_comments: bool) -> list[tuple[int, str]]:
    """Each comment of a JavaScript, CSS or HTML file, line by line, as (line number, text).
    String literals are skipped, so a `//` inside a quoted address is not a comment."""
    out: list[tuple[int, str]] = []
    i, line, n = 0, 1, len(text)
    while i < n:
        c = text[i]
        if c in "'\"`":
            j = i + 1
            while j < n and text[j] != c:
                j += 2 if text[j] == "\\" else 1
            line += text.count("\n", i, j + 1)
            i = j + 1
        elif text.startswith("/*", i) or text.startswith("<!--", i):
            close = "*/" if c == "/" else "-->"
            j = text.find(close, i)
            j = n if j < 0 else j + len(close)
            for k, part in enumerate(text[i:j].split("\n")):
                out.append((line + k, part))
            line += text.count("\n", i, j)
            i = j
        elif line_comments and text.startswith("//", i):
            j = text.find("\n", i)
            j = n if j < 0 else j
            out.append((line, text[i:j]))
            i = j
        else:
            line += c == "\n"
            i += 1
    return out


def file_parts_of_text(name: str, text: str) -> list[tuple[str, int, str]]:
    """The parts of a browser file given as text (for the scanner's own tests)."""
    suffix = Path(name).suffix
    whole = [("source", i + 1, line) for i, line in enumerate(text.split("\n"))]
    return whole + [("comment", k, c) for k, c in browser_comments(text, suffix == ".js")]


def file_parts(root: Path, name: str) -> list[tuple[str, int, str]]:
    path = root / name
    if name.endswith(".py"):
        return python_parts(path.read_text(encoding="utf-8"))
    if path.suffix in BROWSER:
        return file_parts_of_text(name, path.read_text(encoding="utf-8"))
    if path.suffix in TEXT_SUFFIXES or path.name in TEXT_NAMES:
        return [("text", i + 1, line) for i, line in enumerate(path.read_text(encoding="utf-8").split("\n"))]
    return []


def is_product(name: str) -> bool:
    return name.startswith(PRODUCT)


def scan_parts(name: str, parts: list[tuple[str, int, str]]) -> list[Hit]:
    hits: list[Hit] = []
    product = is_product(name)
    for kind, line, text in parts:
        patterns = STRING_PROCESS_RE if kind == "string" else PROCESS_RE
        if kind == "comment" and name.endswith(tuple(BROWSER)):
            patterns = {}  # the whole file was read for these already, as source
        for term, rx in patterns.items():
            if rx.search(text) and (name, kind, term) not in ALLOWED:
                hits.append(Hit(name, line, kind, term, text.strip()[:160]))
        # Browser code is held to ids only in its comments.
        if product and kind != "source" and CODES_RE.search(text):
            # A string that is a code and nothing else is a key on the wire, not prose.
            if not (kind == "string" and WHOLE_CODE.match(text)):
                hits.append(Hit(name, line, kind, "code", text.strip()[:160]))
    return hits


def scan(root: Path = ROOT) -> list[Hit]:
    hits: list[Hit] = []
    for name in tracked(root):
        if name in OWN or name in NOT_PROSE or not (root / name).is_file():
            continue
        hits.extend(scan_parts(name, file_parts(root, name)))
    return sorted(set(hits))


def file_names(root: Path = ROOT) -> list[str]:
    return [name for name in tracked(root) if FILE_NAME.search(name)]
