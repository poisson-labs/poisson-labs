"""Checks of a backend's loader, not of the contract.

`test_client_way_in` holds a backend's loader of the client's shape (LOADER.md, "The client's way
in") to what the change attribution client's any-backend tests use of it. They are not contract
tests: none is in the catalogue, and none is run by `--pyargs poisson_contract_tests.tests`.

    pytest --pyargs poisson_contract_tests.loader_checks --contract-client-loader=my_backend.contract:load
"""
