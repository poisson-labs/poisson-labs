# What the tests of signing in stand on

Two stand-ins, each with tests of its own, so that no test of signing in or sending reaches a
network, a real keychain or an account.

- **The stand-in keychain** (`f3_keychain.py`): macOS's `security` command, to put first on `PATH`,
  which keeps its items in one file of the test's own. An item is known by its service and its
  account together. It records every command line it was run with, and apart from them each command
  typed to it, so a test can look for a token among the first; and it can be told to refuse.
- **The stand-in cloud** (`poisson_contract_tests.cloud`, in `contract-tests/`): a loopback server
  that answers the calls contract 1.3 makes at a cloud address.

`python -m pytest tests/f3_login` runs their tests. Nothing here holds product code.
