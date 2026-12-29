# The recordings

`base.json`, and two scenes laid over it: `behind.json` and `worded.json`. One exchange a line:
`{method, path, query, body, status, json}`. `../record.py` writes all three and `SHA256SUMS`;
its docstring says how. Nothing in them is made or changed by hand: the dashboard's tests check
each recording against its line in `SHA256SUMS` (`../../test_d_recordings.py`).

**Recorded 2026-12-11 against the lab's own local server** (`src/poisson_labs/server`, with the
words layer), through its loader, for the contract fixture of `poisson-contract-tests` 1.2.15,
asked the way a page asks: a session cookie, the `dashboard` client word, no token. No model was
called and no key read. The tools named in O4 and in `tool_too_new`'s sentence are the ones
installed where the recording was made (Prove 0.7.0, Trace 0.5.0, Graph 0.1.2, git 2.48.1); a
recording made where other versions are installed differs in those answers only.

**O41's `lines` were recorded again 2026-12-28**, the same way, on the words layer as it then was.
Nothing else was taken from that recording.

| File | The fixture's scene | The loader's switches | Holds |
|---|---|---|---|
| `base` | `base` | no drift check, no wording model | 273 exchanges |
| `behind` | `setup_pending` | the stand-in drift check | the 35 answers that differ: two setup changes pending (O13), and every answer that differs with them: O6, O7, O9, O19, O33, O41 and O20's four plans |
| `worded` | `wording_faithful` | the stand-in wording model, saying one sentence | the 9 answers that differ: O4, and O41 with a sentence the server's check passed for each comparison it can read |

What the server answers there, as recorded:

- **O41** gives the tool's own lines for every comparison it can read, the one limit sentence
  among them ("This run catches a change of N points or more at least 4 times in 5, and can miss a
  smaller one."), a scenario that is back first where one is, `offer` and `kept`. For `cs-agents-compare-10`, whose `diff` is Prove's `diff/2`, it gives `lines: null`.
- **O33's `not_read`** for `cs-agents-compare-10` is `reason: tool_too_new`, with the server's
  `sentence` naming the Prove installed where it ran and the version to pin back to.
- **O37** without `max_mde_hr`, as the pages ask it, runs no Trace compare: `compare` is `null`
  with `compare_not_read: {reason: not_asked}`, and each side carries its own run's Trace `where`
  document, `steps` always and `timings` when asked. The pages draw the funnel and the waterfall
  from those two.
- **O20** gives `hosts`, `says`, `cap_usd` and the rest of a plan as the server makes it. The
  comparison of every scenario is not ready, `baseline_differs` (the fixture's baseline ran four
  of its eight scenarios), and so is the comparison of another ref; the comparison of three
  scenarios is ready and lists each scenario it leaves out as a pair of the scenario and its
  reach (`reached` or `unknown` on this fixture). The stand-in answers a page's O20 with the
  ready one.
- **O9's `parsed`** gives `outcomes.failure` as a list of outcome words.
- **O31's `ran`** is the baseline's sweep as a shell comment, a record of what ran.
- **Every read line's `--store`** names `/path/to/store`.
- **C7's 402 inside O32's `more_on_cloud`** carries the server's own Poisson Cloud sentence.

## The `worded` scene

The fixture's `faithful` script has the stand-in wording model copy the tool's first line. That
line always holds a number, and the server drops a model's sentence that holds any number. So in
this scene the stand-in says one sentence with none, given to the loader by `record.py`
(`WORDED`): "The lines below say what this change did to each scenario and the smallest change
this run could have seen." The server checks it as it checks any model's sentence and answers
it, `checked: true`, with `worded_by` the stand-in model.

## What is settled as it is written

`record.py` writes nothing of the machine or the moment it was made on: the server's origin
becomes `{origin}`, which the stand-in fills with its own; the loader's temporary folders become
placeholders, the system's folder `/path/to/cs-agents` (its sibling repos `/path/to/…`) and its
Prove store `/path/to/store`; and it refuses to write a recording that still holds a path of the
machine. The one path-like text left is the contract fixture's own planted marker
(`/PCT-PATH-MARKER-…/home/someone`), which a client must never show. While a scene is recorded
the loader's clock stays at the fixture's moment and the random part of each id the server makes
comes from a generator seeded by the scene's name, so recording twice from one tree gives the
same bytes.

## When the server changes what it answers

Run `record.py` again and read the difference with `git diff`. A key the server spells
otherwise, or an answer a page reads that moved, is a change to report: say it where the change
is made.
