"""The frozen F0 tests that the ban on numbers at O41 replaces, and what takes their place.

The local server's O41 shows a model's sentence exactly when F5's `guard_no_numbers` passes
it: `guard` stays as it is, and the chat and O41 call the ban beside it. That changes what
three of F0.55's frozen tests hold. The frozen files are left as they are. This file lists each
frozen test the ban changes, with the test that takes its place, and takes the listed tests out
of a run. `test_f0_number_ban.py` holds the tests that replace them and loads this file as a
pytest plugin, so the list is in force whenever the folder is run by its path.

The shared contract test OT70 (`poisson_contract_tests`), as contract 1.1 wrote it, asks that a
wording model which copies Prove's own sentence is shown. Prove's sentence holds numbers, so
under the ban it never is. OT70 is not changed here: contract 1.2 amends it to ask for no
number at all, and a server with the ban fails contract 1.1's form.
"""

from __future__ import annotations

import pytest

_DECISION = "test_f0_calls.py::test_f0_55_the_decision_is_f5s_guard[planted {n}]"

#: Each frozen test the ban changes, by its id under `tests/f0_server/`, with what takes its
#: place in `test_f0_number_ban.py`.
SUPERSEDED: dict[str, str] = {
    **{_DECISION.format(n=n): f"test_f0_55_the_decision_is_f5s_number_ban[planted {n}]" for n in range(1, 17)},
    "test_f0_calls.py::test_f0_55_the_faithful_model": "test_f0_55_the_faithful_model_is_never_shown_under_the_ban",
    "test_f0_calls.py::test_f0_55_holds_ot70_and_ot71": "test_f0_55_holds_ot71; OT70 holds only as contract 1.2 amends it",
}

#: The listed tests this run found in the frozen files, and whether it looked at those files.
FOUND: set[str] = set()
LOOKED: set[str] = set()


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    gone = []
    for item in items:
        _, _, under = item.nodeid.partition("f0_server/")
        LOOKED.add(under.split("::")[0])
        if under in SUPERSEDED:
            FOUND.add(under)
            gone.append(item)
    if gone:
        config.hook.pytest_deselected(items=gone)
        items[:] = [item for item in items if item not in gone]
