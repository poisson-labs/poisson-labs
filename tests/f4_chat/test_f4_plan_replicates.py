"""`/plan baseline --replicates N`: the step a fix plan names when its baseline is too short to
pair with. The chat reads it into one O20 body, `{"kind": "baseline", "replicates": N}`, N a whole
number of at least 1. Every other plan form is read as before, and a bad size is no form."""

from __future__ import annotations

import pytest


def body(*args: str) -> dict:
    from poisson_labs.chat._results import parse_plan

    return parse_plan(list(args))


def test_a_baseline_at_a_size() -> None:
    assert body("baseline", "--replicates", "194") == {"kind": "baseline", "replicates": 194}


@pytest.mark.parametrize("args, sent", [
    (("smoke",), {"kind": "smoke"}),
    (("baseline",), {"kind": "baseline"}),
    (("compare",), {"kind": "compare"}),
    (("compare", "--all"), {"kind": "compare", "all": True}),
])
def test_the_other_forms_are_as_they_were(args: tuple[str, ...], sent: dict) -> None:
    assert body(*args) == sent


@pytest.mark.parametrize("args", [
    ("baseline", "--replicates"), ("baseline", "--replicates", "0"), ("baseline", "--replicates", "-3"),
    ("baseline", "--replicates", "3.5"), ("baseline", "--replicates", "three"), ("baseline", "--replicates", "3", "--replicates", "4"),
    ("smoke", "--replicates", "3"), ("compare", "--replicates", "3"), ("baseline", "--all"), ("baseline", "3"), ("nothing",),
])
def test_anything_else_is_no_form(args: tuple[str, ...]) -> None:
    from poisson_labs.chat._results import Wrong

    with pytest.raises(Wrong):
        body(*args)


def test_the_help_names_the_form() -> None:
    from poisson_labs.chat import _text as text

    assert "/plan baseline --replicates N" in text.PLAN_FORMS
