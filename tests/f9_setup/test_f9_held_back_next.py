"""What to type after a plan that is held back.

`poisson approve NAME` is said only where that command can still start the plan: it asks for the
file, the cap and the servers itself, and looks at the plan again once a key or a package is there.
A plan held back for anything else stays so whatever is put right. Where it names no next step of
its own, `poisson init` and `poisson approve` say to put that right and plan again, in the chat.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

import f9_repos as repos
import f9_support as s

NAME = "shop-smoke-1"
APPROVE = f"poisson approve {NAME}"
PUT_RIGHT = "put that right, then poisson, then /plan smoke"

#: Each reason a first plan can be held back for, the next step it names itself, and what is said.
REASONS = [
    ("setup_unaccepted", APPROVE, [APPROVE]),
    ("no_cap", APPROVE, [APPROVE]),
    ("hosts_unagreed", APPROVE, [APPROVE]),
    ("key_missing", APPROVE, [APPROVE]),
    ("key_missing", None, [APPROVE]),
    ("capture_missing", "pip install a-package", ["pip install a-package", APPROVE]),
    ("capture_missing", None, [APPROVE]),
    ("over_cap", f"{APPROVE} --cap <amount>", [f"{APPROVE} --cap <amount>"]),
    ("cap_under_hold", f"{APPROVE} --cap <amount>", [f"{APPROVE} --cap <amount>"]),
    ("tool_missing", "pip install poisson-prove", ["pip install poisson-prove"]),
    ("setup_invalid", None, [PUT_RIGHT]),
    ("metric_adapter_missing", None, [PUT_RIGHT]),
    ("cannot_record", None, [PUT_RIGHT]),
    ("cannot_price", None, [PUT_RIGHT]),
    ("not_a_checkout", None, [PUT_RIGHT]),
    ("local_model_missing", None, [PUT_RIGHT]),
    ("prove_refused", None, [PUT_RIGHT]),
    ("schema", None, [PUT_RIGHT]),
]


@pytest.mark.parametrize("reason, step, said", REASONS, ids=[f"{reason}{'' if step else ' with no step'}" for reason, step, _ in REASONS])
def test_init_says_a_next_step_that_works(capsys: pytest.CaptureFixture[str], reason: str, step: str | None, said: list[str]) -> None:
    import poisson_labs.setup_cli as cli

    plan = {"name": NAME, "system": "shop", "ready": False, "not_ready": {"reason": reason, "sentence": "Something holds it back.", "next": step}}
    none: Any = None
    assert cli._first_conversation(none, plan, "") == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == "not ready  Something holds it back."
    assert [" ".join(line.split()) for line in lines[1:]] == [f"{word} {one}" for word, one in zip(("next", "then"), said, strict=False)]


def test_init_ends_on_a_step_that_works_where_the_code_is_in_the_way(served: Any, tmp_path: Path) -> None:
    """The agent's model client has an address written in the code, so no run can stand between it
    and the model: the plan can never start, whatever `poisson approve` is given."""
    lab = served()
    repo = repos.chat(tmp_path / repos.SYSTEM, fixed_address=True)
    term = s.Term(["init", "--dir", str(repo.folder)], env=lab.environ(), cwd=repo.folder)
    term.read(quiet=1.5, limit=60)
    term.key("A")
    term.wait_for(s.CAP_PROMPT)
    term.line("2.00")
    term.wait_for(s.WROTE)
    assert term.end() == 0
    lines = [line.rstrip() for line in s.plain(term.out).splitlines() if line.strip()]
    held = next(n for n, line in enumerate(lines) if line.startswith("not ready  "))
    assert lines[held + 1:] == [f"next       {PUT_RIGHT}"], lines[-8:]
    assert "poisson approve" not in "\n".join(lines[held:])
