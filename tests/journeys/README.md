# The journeys' tests

Five journeys a person takes through the lab, end to end, each on a machine of its own with the
installed wheel, the demo and nothing else:

| journey | what the person does | file |
|---|---|---|
| A | tries the demo: the first screen, the model offer, the demo laid, one conversation, the baseline, a change, the comparison, where it fails, one conversation side by side, its timeline | `test_jn_a.py` |
| B | sets up their own repo: once through the chat and `poisson init`, once through a coding agent and `poisson approve`, then a hand edit and the Setup tab | `test_jn_b.py` |
| C | asks a coding agent whether a change made it worse: `verdict`, `plan`, `poisson approve`, `job`, `/verdict`, the dashboard | `test_jn_c.py` |
| D | asks where runs die: `/where`, `where_runs_die`, the scenario's page, its funnel, its conversations, a run with capture off | `test_jn_d.py` |
| F | plans, approves and watches: Run it? answered every way, `o`, the plan's page, Start, the chat closed and opened again, Stop | `test_jn_f.py` |

`test_jn_every.py` holds what every journey must keep: no model is called and no key is read, a
run starts only on a `y` or a Start, an answer that nothing moved carries its limit and any
other says where it is, no paid line shows where a person cannot pay, no `[object Object]`, the
numbers on screen are the numbers in the files, the saved states are made by journey A alone,
the versions recorded, and the pages drawn the same on Firefox and WebKit.

Each journey runs once a session, step by step, and its tests read what each step saw. A step
that could not be taken the person's way is taken the nearest way the product offers today, and
the tests of that step say so. A step that broke stops its journey: every later step's tests fail
naming it.

## Run them

    POISSON_LABS_INDEX=/path/to/wheels POISSON_LABS_DIST=/path/to/dist \
        python -m pytest tests/journeys -m "not waits"

From the repo's top, one Python at a time, 3.11 to 3.13. macOS or Linux. A run takes about
twenty minutes, most of it journey A.

| needs | tested on |
|---|---|
| `POISSON_LABS_INDEX`: a folder of wheels with everything the lab's wheel requires, the demo's wheel among them | as `tests/f1_distribution/README.md` says |
| `POISSON_LABS_DIST`: a folder holding the lab's wheel, built from this tree (`uv build --out-dir dist`) | |
| `pytest` | 9.2.0 |
| `playwright` with Chromium, Firefox and WebKit installed (`python -m playwright install`) | 1.65.2 |
| `mcp` (the tests' own MCP client, in each journey's machine, from the folder of wheels) | 2.3.0 |
| `git` | 2.33 or later |

Each machine is a fresh virtual environment under pytest's temporary folder with its own `HOME`.
No test reaches beyond the loopback address: a `.pth` in each machine refuses any other address and
writes down what it refused. No provider key is set; marker values are planted as keys in the
environment and in `.env` files, and must never be read back. `OLLAMA_HOST` points at a closed
port unless a test starts the stand-in model server, which answers on loopback and never pulls.
`POISSON_LAB_TEST_PORT` names a port of the machine's own (`tests/lab_ports.py`: a free one, or one
of the range `POISSON_LAB_PORT_BASE` starts), so the lab's local server never takes 7878
and two runs on one computer keep apart; the machine stops it when the journey ends.
The terminal is a real pseudo-terminal, 160 by 48, drawn, read through `tests/f4_chat`'s screen.

`-m journey_a` to `-m journey_f` run one journey's tests; `-m every` the checks across journeys
(they run every journey). `-m waits` runs the tests that wait on a build.

## What waits, and on what

A test marked `waits` names the build it waits on and what that build must add. It is red on
this tree for that reason alone:

| build | what it adds | tests |
|---|---|---|
| none | every build the journeys waited on is on this tree | 0 |

## Readings these tests stand on

- The setup's four blocks are found by what they hold, not by their header's words.
- The model-worded sentence and its mark are held on a change's page, with the stand-in wording model set: the lab words a
  comparison's verdict with a model and nothing else, so a conversation's page has no worded sentence.
- A page's own words are held to the rule on words, not the captured conversation text it shows; and Trace's sentence under a
  funnel read from one run, "On one run, this is a description.", names a run.
- "block" is banned as the verdict word only: a block of the setup file, and "never blocks a run",
  are other senses.
- The lab's home is its own folder, `~/.poisson`, and the chat's state folder, `~/.local/state/poisson-labs`.
- Journey A shows no sign-in and no paid line on a feature whose call is not live, except the two
  shown while their calls are reserved: a change's printable memo and the team's shared setup.
  "Poisson Cloud" is named only beside one of those two.
- On the demo, journey B's proposal is checked against the demo's own setup file in what it states
  without marking it "provisional": each such value is the demo's, the scenarios are the demo's by
  id and file, and persona and goal are named as not found. Values marked provisional may differ.
  The `[depends]` change map is not one of the four decisions and is not compared.
- The two copies of journey B agree in this way: every value the first copy's file states
  unmarked, the second holds the same, and both name the same scenarios.
- Journey B's dashboard is opened through the one-time code, as a person opens it.
- On the demo, journey B's one conversation runs on the demo's own setup file, laid back and
  accepted after the proposal is checked against it: the proposal leaves out what the read does
  not find (a scenario's persona and goal), so the plan made from it is not ready, and its
  provisional values would miss the recording. The conversation is planned with `/plan smoke` in
  the chat the setup was written in, where the first run still owes it.
- A file a coding agent writes with no cap is refused for the cap (`no_cap`) before its
  acceptance is looked at; `poisson approve` then walks its four decisions.
- "What it could catch" is the plan block's row `can see`. A plan's two sides are the two entries
  of the plan tool's `conversations.sides`.
- `/cloud` is not a reserved command: it reads and writes the repo's send setting on the local
  server.
- Journey D's conversation is a row the funnel counts as ended at the step it names; on the
  recording not every conversation that did not resolve ends at one tool.
- On the demo, "where do my runs die" names the step "Refunds and Compensation Agent": the
  conversations end with that agent's model call, and a model call's step is named by its agent.
  The tool, `issue_compensation`, is found one step further in, in the conversation D.5 opens.
- Journey D's capture-off run is a replay of one scenario with `[capture] instrument = []`, at no
  cost.
- A.13, D.1 and D.4 are held after the lab reads one scenario of a run of several.

## By hand

One journey is checked by a person, not here: a stranger, at their own machine, takes journey A
with no help and says where they stopped.
