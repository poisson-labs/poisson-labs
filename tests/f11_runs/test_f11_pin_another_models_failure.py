"""A plan to pin a conversation that did not resolve is refused while the folder holds the code
it failed on. A conversation of another model did not fail on this folder's model, so its plan is
made: one on a model that runs on this machine as one on another of the provider's."""

from __future__ import annotations

from typing import Any

import pytest

import f11_system as system
from test_f11_arms import LocalServer

ONE = ["order-status"]

pytestmark = pytest.mark.server


@pytest.mark.parametrize("arm", ["local", "model", "working_tree"])
def test_only_this_folders_own_model_is_refused(worlds: Any, monkeypatch: pytest.MonkeyPatch, arm: str) -> None:
    from poisson_labs.server import _pinjob as pinjob
    from poisson_labs.server import _pins as pins

    local = LocalServer("llama3.2:latest")
    try:
        world = worlds(environ={"OLLAMA_HOST": f"127.0.0.1:{local.port}"})
        world.baseline(scenarios=ONE)
        asked = {"local": {"kind": "local", "model": "llama3.2:latest"}, "model": {"kind": "model", "model": system.CUSTOMER_MODEL},
                 "working_tree": {"kind": "working_tree"}}[arm]
        plan, job = world.compare(arm=asked, scenarios=ONE)
        assert job["status"] == "done", world.log(job["name"])
        pair = world.api.items(f"/comparisons/{job['result']['name']}/rows")[0]
        # Every conversation of this world resolves: here only another outcome counts as resolved.
        monkeypatch.setattr(pins, "resolved_outcomes", lambda setup: {"another"})
        of = {"comparison": job["result"]["name"], "scenario": pair["scenario"], "seed": pair["seed"]}
        made = world.plan(kind="pin", pin_of=of)
        if arm == "working_tree":
            assert made.must_be_error(409, "refused", "not_resolved_here").json["sentence"] == pinjob.STILL_FAILS.format(outcome=pair["after"]["outcome"])
        else:
            assert made.status == 201, made.text
    finally:
        local.close()
