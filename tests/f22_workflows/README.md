# What a run measured: tests of the record, of a system in a folder, and of an export

A run's record has to say exactly what code it measured, or a later comparison can be against the
wrong code. These tests hold three things:

- **F22.111, the record.** Every run's record says its tree, the digest of the setup file it
  loaded, its role, the date its conversations ran on, where the other repositories the system
  declares stood, and each conversation's finished repeats, counted in every cell of every other
  axis. A record that lacks one says it is not known, and is matched with nothing. A record an
  earlier version kept still reads, with nothing guessed.
- **F22.112, a system in a folder.** A system whose `poisson.toml` is in a folder of a larger
  repository has a commit and a tree like any other, an export of a commit holds the whole
  repository, and the setup file that is read is the system's own at its place.
- **F22.121, the export.** An export holds exactly its commit's files, or it is refused, nothing is
  run and the job says why: an `export-ignore` or `export-subst` rule of the repository, or a
  submodule. A rule that is only the person's own, or the machine's, changes nothing.

A test's name starts with the check it holds.

## Run them

    PYTHONPATH="$PWD/src" python -m pytest tests/f22_workflows

From the repo's top, one Python at a time, 3.11 to 3.13, on macOS or Linux. A run takes about eight
minutes, or three with `-n 4`. No test runs Prove or a model, reads a key, spends, touches the
network beyond the loopback address, or writes outside pytest's own temporary folders.

The needs are those of `tests/f11_runs`, whose world and stand-in system these tests use.

## What is stood in

- **The repositories** (`f22_repos.py`) are made for each test in its own scratch folder. The
  system is at the top of its repository, or in `agents/support` of one that has another system's
  `poisson.toml` at its top, which would load and answer too. The agent writes down which copy of
  it ran and what it read of the repository.
- **git** is real. It reads a home folder made for the test, writes down each command, and can
  fetch from this disk alone. One wrapper (`standins/git_machine.py`) stands for a machine whose
  own attributes file holds a rule: it is followed unless git is told not to read it.
- **Prove** is the runs tests' stand-in. `standins/prove_cli.py` first writes down what each sweep
  was given: its setup file, its folder, and the digest of every file of the export.

## What the tests name

The keys of a run's record these tests read, each `null` when it is not known:

| key | what it holds |
|---|---|
| `tree` | the digest of what the repository held beyond its commit as the run started |
| `setup_sha256` | the digest of the setup file the run's conversations loaded |
| `pinned_date` | the date every conversation ran on, `YYYY-MM-DD` |
| `repos` | for each other declared repository that is on this machine, by its name: `commit` (as a run's own `commit`) and `tree` |
| `repeats` | for each conversation, by its id: how many repeats finished in its emptiest cell |

A job's sentence about an export it refused holds one of the words `export-ignore`,
`export-subst` or `submodule`.
