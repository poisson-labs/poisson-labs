"""A pytest plugin for one planted check: a machine that has no address but loopback.

`-p proof_only_loopback` makes LT6's own list of this machine's other addresses come back empty,
as it does on a machine with no network interface. LT6 as it stood then passed without having
tried anything; LT6 as it stands fails and says so. Used by `proofs.py`, problem 23.
"""

from __future__ import annotations


def pytest_configure(config) -> None:
    from poisson_contract_tests.tests import test_group_l

    test_group_l.other_addresses = lambda: set()
