"""`poisson production` says in one line that reading production traces is not available yet.

Whatever follows the word (`read`, `list`, `pick`, `forget`, `--help`, nothing), the command
prints the one sentence on standard error, prints nothing else, starts nothing and exits 2. The
word is not among the commands a wrong line lists.
"""

from __future__ import annotations

import pytest
from f2_support import SCENES, Box

SENTENCE = "Reading production traces is not available yet."
LINES = [
    ("production",),
    ("production", "read", "langfuse", "export.jsonl"),
    ("production", "list"),
    ("production", "pick", "prd_1", "2", "--keep-customer-text"),
    ("production", "forget", "prd_1"),
    ("production", "--help"),
]


@pytest.mark.parametrize("line", LINES, ids=[" ".join(line) for line in LINES])
def test_poisson_production_answers_the_one_sentence(box: Box, line: tuple[str, ...]) -> None:
    SCENES["installed"][0](box)
    before = sorted(str(p) for p in box.project.rglob("*"))
    ran = box.run(*line)
    assert ran.code == 2, ran.said
    assert ran.err == SENTENCE + "\n", ran.said
    assert ran.out == ""
    assert sorted(str(p) for p in box.project.rglob("*")) == before, "the command wrote in the project"


def test_a_wrong_line_does_not_list_production(box: Box) -> None:
    SCENES["installed"][0](box)
    ran = box.run("no-such-word")
    assert ran.code == 2
    assert "production" not in ran.said
