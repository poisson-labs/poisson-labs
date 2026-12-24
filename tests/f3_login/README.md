# The tests of signing in

`poisson login`, `poisson logout` and `poisson cloud`, run as a person runs them, each in a process
of its own in a scratch home. `python -m pytest tests/f3_login` runs them. Nothing here holds
product code, and nothing here imports `poisson_labs`, so the tests collect without them.

## What they stand on

Each has tests of its own, and none lets a test reach a network, a real keychain or an account.

- **The guard** (`f3_site/`): a `sitecustomize` in every process a test starts, and in every process
  that one starts. A connection to another machine, or a name looked up, is refused and written down
  with its host and port. `/usr/bin/security` is never started: a try is refused, written down, and
  fails the test whatever the command did next. One test reads that name, and starts nothing.
  It can also send Ctrl-C at the Nth line the package runs, or refuse the Nth thing done to a file
  of the sign-in, so a test can walk all of them. `F3_EVERY_TIME=on` walks each line every time it
  runs, not only the first and the last.
- **The clock**: a file that holds how many seconds have passed. A wait adds to it and returns at
  once, so five minutes of polling take no time and each gap is exact.
- **The stand-in keychain** (`f3_keychain.py`): macOS's `security` command, which keeps its items in
  one file of the test's own. An item is known by its service and its account together. It records
  every command line it was run with, and apart from them each command typed to it, so a test can
  look for a token among the first; and it can be told to refuse.
- **The stand-in cloud** (`poisson_contract_tests.cloud`, in `contract-tests/`): a loopback server
  that answers the calls contract 1.3 makes at a cloud address, over TLS where a test asks for it,
  with a certificate for the names the test gives.
- **The stand-in proxy** (`poisson_contract_tests.proxy`): opens the tunnels it is asked for to
  places the test chose, and keeps everything it was sent before one.
- **The box** (`f3_support.py`): one machine in one folder, with all of these in it.

## The names the tests need of the package

The guard replaces the first three, and stops the process where one is missing from a module it
finds, so that a test cannot pass by missing it. One test calls the fourth.

| Name | What it is |
|---|---|
| `poisson_labs.cloud._keep.SECURITY` | the keychain's program, by its full path: the one place it is named |
| `poisson_labs.cloud._clock` | `monotonic()`, `now()` (in UTC, with its zone) and `sleep(seconds)`: the only way the package tells the time or waits |
| `poisson_labs._released.CLOUD` | whether this version names the three commands |
| `poisson_labs.cloud._http` | the one file that opens a connection. `call(address, method, path, *, client, token=None, body=None)` makes a call, and `CallFailed` is what it raises where no answer came |

A wait on a connection needs no name: the guard writes down what each socket was told to wait, and
`F3_TIMEOUT` cuts it short.
