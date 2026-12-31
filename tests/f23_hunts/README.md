# The record of a Break hunt

Break finds where an agent fails by running it many times while it changes what the tools do and
what the user asks. It keeps those runs in a store of its own. The lab builds a result record for
each run of a hunt, and `poisson results write --hunt NAME --to FOLDER` writes them as files.
These tests hold what such a record says, what it never says, and what the command does.

- **An ordinary run is untouched** (`test_f23_ordinary.py`). The record of a run, a baseline and a
  comparison is the bytes it was before, also when the run's rows hold something of Break's. A run
  is a hunt's by Break's mark in its manifest and by nothing else.
- **Each field** (`test_f23_fields.py`). The stage, the condition and each change of it, how a run
  was chosen and with what probability, the calls, the failure and its signals, the mix a hunt drew
  from and each row's place in it, the function Break called, the outcome words, and what is
  `null` when Break's own reader does not take a row.
- **Nothing leaks** (`test_f23_leaks.py`). A hunt that varied a setting gives no record at all.
  Under keyed names no tool's name and no digest made from names is plain. A word the team wrote
  for Break, a fault, a strategy or a check's verdict, is written `own`. A mark planted in each
  place of Break's files that a record never reads is in no record.
- **The name, the ids and the place** (`test_f23_names.py`). A hunt's run is named and numbered
  from its own files, so a hunt opened again, moved or copied keeps both, and two hunts of one
  name made apart share neither. A hunt is found in Break's output folder by name and by id, and
  joins no list. A hunt begun with Break 0.3.1 and confirmed now is read, with `null` on the rows
  the older Break made and on no other.
- **The command** (`test_f23_command.py`). It writes each record exactly as the server answers it,
  all of them or none, leaves a file that is already right, and refuses a folder that holds
  something else. A hunt that was cut short is written as it is, with its number of runs; a hunt
  with a file missing or broken is refused whole. It reads no consent, no send setting and no
  sign-in, and reaches nothing but the local server.
- **The floors** (`test_f23_floors.py`). Break 0.3.9 and Prove 0.7.1, in each place the repository
  names them, and the two tables of tested versions at those or above.
- **The edges** (`test_f23_edges.py`). A row Break has no answer for, a tool with no name, the
  runs `recheck --fixed` throws away, the folder a killed command leaves, and what a person is told
  when a hunt is not there, a folder cannot be written to, or the lab has no version to hand over.
- **Which hunt's records** (`test_f23_which_hunt.py`). A hunt's folder that was copied holds runs of the
  same names, so the command names its hunt to the server and writes that one's records and no
  other's. A name that is no hunt of the system finds nothing. A word that begins with a dash is no
  option's value.
- **Damage** (`test_f23_damage.py`). A manifest, a folder of rows or a store that leads nowhere, is of
  another type or cannot be read is refused, and the hunt's other runs are not written without it.
- **Asking Break** (`test_f23_asking_break.py`). A verdict that is none of Break's is `own`. The process
  that asks Break is given no key, whatever its variable is called, and an answer of another shape
  is no answer.
- **One hunt written out** (`test_f23_worked.py`). The two records of a small hunt, value by value
  and type by type, against `kept/worked/`.

The version a hunt's runs carry is held in `tests/f21_versions/test_f21_hunts.py`.

A test's name starts with the check it holds.

## Run them

    PYTHONPATH="$PWD/src" python -m pytest tests/f23_hunts

From the repo's top, one Python at a time, 3.11 to 3.13, on macOS or Linux, with Break 0.3.9 or
later installed. A run takes about forty minutes on a busy machine. No test calls a model, reads a
key, spends, touches the network beyond the loopback address, or writes outside pytest's own
temporary folders.

## What is real and what is made up

- **Every hunt is a real one**, made by the installed Break on its own scripted desk agent
  (`f23_desk.py`), which answers from a script and calls two tools. The lab's server is real, and
  so is git. Each world (`f23_world.py`) has a home folder, a lab home and a server of its own.
- **A hunt is cut short as a kill cuts it**: the agent counts its runs and ends Break's process
  before a given one. Nothing of Break is patched. `f23_journey.py` takes one hunt through every
  command that stores runs, cuts each once, and writes the records at each cut.
- **What is expected is worked out apart** (`f23_rules.py`), from Break's own files with Break's own
  reader and its function for the mix, and with ids made by the contract's stand-in.
- **Made-up files** (`f23_made.py`) are used only where no real hunt gives the case: a stage word
  Break does not write, a row its reader refuses, a mark in a place a record must not read, a file
  that is missing or broken. Each starts from a real hunt, and the hunt is put back after.
- **`kept/begun_0_3_1/`** is a hunt made with Break 0.3.1: its control and its search. It holds no
  path and no name of the machine that made it, and a test says so.
- **`kept/ordinary/`** holds the records of ordinary runs as they were before a hunt had one.
- **Every Python a world starts leaves a note** of its command line and of each address it
  connects to. A test reads the notes to say that a program was not started or that nothing but
  the local server was reached. The same note-taker can slow each write under one folder, so that
  a kill lands while the command still writes; it sees a write by Python's `open` and `os.rename`.
