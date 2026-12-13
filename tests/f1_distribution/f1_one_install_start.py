"""Every one-install test of F1 starts by looking for a one-install build, inside the test's own
call: the built wheel holds `poisson_labs/_tested.py` or the test is a plain failure with that
one reason. So no one-install test passes before the one install is built, the ones that hold
"it never does this" included. The one-install test modules load this file as a pytest plugin.
"""

from __future__ import annotations

import pytest

import f1_support as s


@pytest.hookimpl(tryfirst=True)
def pytest_pyfunc_call(pyfuncitem: pytest.Function) -> None:
    if not pyfuncitem.module.__name__.startswith("test_f1_one_install"):
        return
    wheel = s.the_build().wheel
    if f"{s.PACKAGE}/_tested.py" not in wheel.files:
        pytest.fail("no one-install build: the wheel holds no poisson_labs/_tested.py", pytrace=False)
