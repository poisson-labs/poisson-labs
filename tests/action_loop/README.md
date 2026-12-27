# The action loop's stand-in Prove

`prove_cli.py` stands in for the `poisson-prove` command in the action loop's three test folders:
fix plans (`tests/f15_fix/`), experiments (`tests/f16_experiment/`) and pinned tests
(`tests/f17_pinned/`). All three use this one stand-in, so a refusal, a sweep's scenarios, pairing,
the cost cap, a person's stop and the cost object behave the same in each folder.

It runs no model, reads no key and spends nothing. Nothing here is a test: no file is collected,
and nothing here is run on its own. Each folder's support puts `prove_cli.py` on `PATH` as
`poisson-prove`, with that folder's fixture named, and its tests run it from there.

## What it needs

Python 3.11 or later, the standard library, and the loader's own stand-in Prove,
`tests/contract/standins/prove_cli.py`, which it loads from beside this folder.

| variable | what it names |
|---|---|
| `POISSON_PROVE_FIXTURE` | the folder's fixture, a Python file (required for `sweep`) |
| `POISSON_PROVE_DOCUMENTS` | another folder of Prove's documents, in place of `documents/prove/` (optional) |
| `POISSON_PROVE_STORE` | the run store, when the command line gives no `--store` (optional) |

## What it does, the same for all three folders

Every verb but `sweep` is answered by the loader's stand-in. For `sweep`, everything a build
sees is done here:

| | |
|---|---|
| the options | Prove's: `--store`, `--json`, `--dry-run`, `--yes`, `--max-cost`, `--max-mde`, `--pair-with`, `--replicates`, `--name`; and `--seed`, a STAND-IN until Prove documents its own way to fix a sweep's seed |
| the scenarios a sweep runs | STAND-IN, as Prove has no option that picks scenarios; see below |
| a refusal | printed as Prove prints it (standard output, standard error, the exit code), from the files in `documents/prove/`: `refusal_underpowered.json` (the power gate), `refusal_baseline.json` (an earlier run too short to pair with), `refusal_text_only.json` (a refusal that carries its number only in a command's text; never changes) and `run_extra.json` (what a run's document carries beyond today's). Each holds what Prove prints today. When a Prove release changes what it prints, the file is replaced and the tests that wait on that release go green with no other change |
| `--yes` | a sweep that runs needs it, or it is refused, exit 1 |
| pairing | `--pair-with` names an earlier run by its id or its name; one not in the store is refused, exit 1; the new run takes the earlier run's `run_salt`, so the two share their seeds |
| the cap | `--max-cost` is an amount above nothing; a run whose spend reaches it with conversations left stops, prints its `sweep/1` with `stopped_by: "max_cost"` and exits 3 (STAND-IN, as the loader's stand-in does; real Prove prints no document then) |
| a person's stop | SIGINT or SIGTERM ends the run `partial`, prints the stopped document, exit 130; a stop that comes while the stand-in is still starting is held from its first statement and ends the run the same way, before any conversation; one that comes after the run's last conversation, or after another stop, is ignored, so what the run was is always written down |
| the store | `<store>/<run>/manifest.json` (`run_id`, `run_name`, `created_at`, `run_salt`, `pair_with`), `events.jsonl` (`planned`, `started`, one `progress` for each conversation, `finished` or `interrupted`), `rows.jsonl`, `entry.json` whole or absent |
| the run's document | `sweep/1`'s keys in Prove's order |
| one conversation | `sweep --try SPEC --config JSON\|@PATH --seed N --yes --json`, as Prove 0.6.0 takes it: the run spec's `target` is imported and called once, nothing is stored, and the document is `ok` or `failed` (exit 1); options that do not go with `--try` are a wrong command line (exit 2) |

**Which scenarios a sweep runs** (STAND-IN): every scenario id on the command line (an argument
of its own, in a comma list or in a `name=value` pair), or quoted in the text of a file the
command line names (a sweep file, or the Prove run spec the lab writes into the job's folder), in
the setup's order. With none found, every scenario of the setup.

## What each folder keeps: its fixture

What a folder's tests script is its fixture, named by `$POISSON_PROVE_FIXTURE`, and the fixture
holds no Prove behaviour of its own: `tests/f15_fix/f15_prove.py`,
`tests/f16_experiment/f16_prove.py`, `tests/f17_pinned/f17_prove.py`. A fixture answers, from its
folder's own control file, the questions `prove_cli.Fixture` lists: the setup's replicates,
whether the gate or a pairing refuses and with what, a dry run's document, a run's refusal, the
run id's label, what a conversation ends with and costs (the pinned tests' fixture runs the
stand-in system for real), the run document's `plan`, `cost` and `design_mde`, and what the
folder writes down of each sweep.
