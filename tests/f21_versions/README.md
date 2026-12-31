# Which agent ran: tests of the version every run carries

Two runs of one system can be of two agents: a prompt was edited, a file was added, another model
was asked for. Every run the lab makes therefore carries an agent version, a digest of the agent's
code, its part of `poisson.toml`, its prompt files and the model asked for. When the lab cannot
tell which agent ran, the run has no version and the record says why. These tests hold:

- **What the version is made of** (`test_f21_identity.py`). The digest of a folder is worked out
  here a second time, by rules written apart from the lab's code (`f21_rules.py`), and one digest
  is worked out by hand. An edit to the agent moves it, and to the one part the edit is in. An
  edit to what the agent is measured with, to a label or to a comment does not.
- **What a run keeps** (`test_f21_runs.py`). A smoke, a full run, a comparison, a fix check, an
  experiment and a replay each keep the version of the files they ran, worked out as they started
  and read again as they ended. A save in between costs the run its version.
- **The files nobody named** (`test_f21_unnamed.py`, `test_f21_accounted.py`,
  `test_f21_watch.py`). A run whose agent opened a file of the repository that `poisson.toml` does
  not name has no version, and its record names the file, whichever way it was opened. The second
  file holds what costs a run nothing. The third holds the watch itself: a child ended early,
  threads, a line that could not be written, old bytecode.
- **The first run** (`test_f21_first_shapes.py`). Six ordinary systems as `poisson init` leaves
  them: which have a version on their first run, and which have to name a file first.
- **What a repository holds, however it came to hold it** (`test_f21_sources.py`). A file or a folder
  where a submodule was, a name with a `\` or a byte that is no letter, an accent written two ways,
  links, a module that was moved, a named pipe, and a git that fails. The folder, a commit and the
  commit's copy are read alike, and a commit is offered for a run only where it can be copied whole.
- **How a file is found** (`test_f21_found.py`). Every link is part of the version by its text, and is
  followed only to find a module, the settings, and what a part of the setup names. A name is the one
  its folder's list has, a path is read however it is written, the packages above a module are read
  with it, and a scenario's files are the same ones to all who look.
- **The watch in the agent's process** (`test_f21_process.py`, with `f21_watched.py`). A list that is
  not whole costs the version however the process ends, turning the watch on runs nobody else's code
  and displaces no other import hook, and a module of the checkout runs from its source by whatever
  way it is found. No server is started.
- **What the watch does with trouble** (`test_f21_heard.py`). Once a line is lost it writes no more, an
  error the system did not give goes on to the agent, what an event is given is never asked to run
  code, and a Python started anew costs the version.
- **What is read back** (`test_f21_reader.py`). Where a version can be run again from, and whether
  two runs were measured alike.
- **The lines a person reads** (`test_f21_words.py`), word for word, and in the chat as a full run
  ends. Their places on a page and in a pull request's summary are held in `tests/f0_dashboard` and
  `tests/f10_checks`.
- **An environment and the runs' folder** (`test_f21_environment.py`). What is installed for Python and
  what runs leave behind are never the agent's files, whatever git says of them: not in the version,
  not in what changed, not in what a run used. A real environment of this Python is made for one test.
- **The time it takes** (`test_f21_time.py`), on a repository of a few thousand files.
- **A Break hunt's runs** (`test_f21_hunts.py`). `poisson break hunt`, `confirm`, `recheck` and
  `rate` hand Break the folder's version as the command begins, and Break writes it on each run it
  makes: through a save, a kill and Ctrl-C. A target the version does not cover, or trouble of the
  lab's own, hands over none and never stops the hunt. Any other word of Break's goes through
  untouched. These hunts are real ones of Break's scripted desk agent, in the world of
  `tests/f23_hunts`.
- **When a hunt is handed no version** (`test_f21_hunt_versions.py`). Every file Python runs on the way
  to the function a hunt calls has to be one of the version's, each package's own among them. With
  no function to look at there is no version, and `--version` is left to Break.

A test's name starts with the check it holds.

## Run them

    PYTHONPATH="$PWD/src" python -m pytest tests/f21_versions

From the repo's top, one Python at a time, 3.11 to 3.13, on macOS or Linux. A run takes about seven
minutes. No test runs Prove or a model, reads a key, spends, touches the network beyond the loopback
address, or writes outside pytest's own temporary folders.

The needs are those of `tests/f11_runs` and `tests/f22_workflows`, whose world these tests use. The
tests of a name in another letter case are skipped on a disk that tells the two names apart.

## What is stood in

- **The repository** (`f21_repos.py`) is made for each test in its own scratch folder. Its agent
  does what each scenario's own message tells it: read a file, load a module, open a database,
  start a child, save a file.
- **git** is real, and reads a home folder made for the test.
- **Prove** is the runs tests' stand-in. `standins/prove_cli.py` can also end a conversation at its
  time limit, or give a row back without the lab's word that its list of files is whole.
- **The server** is real, and so are the three jobs that write runs.

## What the tests name

The function that says which agent a folder holds is `poisson_labs.server.engines.identity`: a
folder in, the document or one reason word out. The tests also read
these keys:

| where | key | what it holds |
|---|---|---|
| a run, as the server gives it | `agent_version` | `id`, `short` and `tags`, or null |
| | `not_versioned` | null, or the one reason the run has no version |
| | `not_versioned_files` | null, or `count` and at most 20 paths in `first`, from the repository's top |
| a job's own file, for each run | `agent_version` | `digest`, `identity`, `measured_with` (`rules`, `scenarios`), `declared` and `at_commit`, or null |
| a conversation's row | `meta.lab.files_seen` | true when the list of the files its process opened is whole |
| a run in a result record | `agent_version` | the digest, or null |
