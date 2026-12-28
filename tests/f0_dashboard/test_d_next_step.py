"""A plan that cannot start says its next step on its own page, as the terminal and the chat do."""

from __future__ import annotations

from typing import Any

import d_support as d
import pytest
from d_support import Dash, Standin

NEEDS = {"reason": "prove_refused", "sentence": "Planted: Prove refused this plan."}


@pytest.mark.parametrize(("step", "said"), [
    ("/plan baseline --replicates 214", "Next, in the chat: /plan baseline --replicates 214"),
    ('pip install "openinference-instrumentation-langchain==0.1.76"', 'Next: pip install "openinference-instrumentation-langchain==0.1.76"'),
    (None, None), ({"kind": "smoke", "scenarios": ["refund-simple"]}, None)])
def test_the_step_is_beside_the_sentence(dash: Dash, standin: Standin, step: Any, said: str | None) -> None:
    plan = d.planned(standin, ready=False, not_ready={**NEEDS, "next": step, "names": None})
    page = dash.open(d.run_route(plan["name"]), ready="P4")
    callout = " ".join(d.text_of(page.query_selector(".callout")).split())
    assert NEEDS["sentence"] in callout
    assert callout.endswith(said) if said is not None else "Next" not in callout and "[object" not in callout, callout
