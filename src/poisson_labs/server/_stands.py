"""Whether a run can use a setup file as it stands, asked where no server has to run.

The setup check lets some files pass that no run can use: a conversation's scenario with no `persona`
or no `goal`, which a person may still write, and a simulated customer or a judge on a model whose
provider has no `[[hosts]]` row. A plan says so (`_calls.setup_held_back`, `_runs.look`), and this
gives the same sentence for `poisson doctor`.
"""

from __future__ import annotations

from pathlib import Path

from . import _runs as runs
from . import _setup as setups


def held_back(folder: Path, data: bytes) -> str | None:
    """The sentence a plan on this folder says of its setup file, `data`, when the file passes the
    setup check and a run cannot use it; `None` when nothing of the file's stops a run."""
    gap = setups.Setup(data).scenario_gap(folder)
    if gap is not None:
        return runs.SENTENCES["setup_invalid"].format(why=gap["sentence"])
    harness, _ = runs.load_harness(folder)
    if harness is None or runs.demo_of(folder, None) is not None:      # a demo's recorded replies call no host
        return None
    rows = {row.name for row in harness.hosts}
    models = [*([harness.conversation.simuser_model] if harness.conversation is not None else []), *(rule.model for rule in harness.rules if rule.when == "metric" and rule.model)]
    return next((runs.SENTENCES["no_host"].format(name=runs.provider_of(model), model=model) for model in models if runs.provider_of(model) not in rows), None)


__all__ = ["held_back"]
