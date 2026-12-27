# The tests of signing in and sending

`poisson login`, `poisson logout`, `poisson cloud` and its `send` forms, and what the chat and `poisson approve`
send, run as a person runs them, each in a process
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
  with a certificate for the names the test gives. Here it gives a second token with each sign-in, so that a
  test can look for one in every place it must not be.
- **The stand-in proxy** (`poisson_contract_tests.proxy`): opens the tunnels it is asked for to
  places the test chose, and keeps everything it was sent before one.
- **The stand-in local server** (`f3_lab.py`): the lab's own server as a client of it sees it: a system's setting and
  who changed it, its jobs with each one's `record`, the record's bytes, and a plan `poisson approve` can start. It
  keeps every request. `test_f3_send_real.py` holds its answers to the real server's, key for key, and sends what the
  real one writes.
- **The box** (`f3_support.py`): one machine in one folder, with all of these in it. `at_terminal` types at a pseudo-terminal
  of its own, one answer a question, and a question nobody answers, or an answer nobody asked for, fails the test;
  `chat` is the same at the chat's prompt.

`poisson approve`, the chat and the coding agent's server run inside the same box, so the guard, the stand-in keychain and
the scratch home are round them too: `test_f3_guards.py`, `test_f3_send_clean.py` and `test_f3_elsewhere.py` hold that.

## The lines

Every line a person reads about sending is in `f3_lines.py`, once, character for character. A test compares what was
printed with it, and never writes a line of its own.

## The shared client tests

`f3_clients.py` drives the lab's command, chat and coding agent's server for the client tests of `contract-tests/`
(KT17 to KT30), and `test_f3_shared_clients.py` runs them.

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
