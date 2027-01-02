# Changelog

All notable changes to Poisson Labs (the `poisson-labs` package) are written here. The format
follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[semantic versioning](https://semver.org/).

## 0.1.6 — 2027-01-01

A release about answers you can act on. You can add a customer to `poisson.toml` and go on comparing
your change: the comparison covers the customers its baseline ran, and names the new one. A pull
request's check says why it fails, also when the reason is that a scenario gave no result. A model the
lab has no price for can be priced in `poisson.toml`. `poisson init` reads more agents: one that makes
its model client inside a function, and tools given as JSON or kept in another file.

To upgrade the lab and its tools together:

    python -m pip install --upgrade poisson-labs poisson-prove poisson-trace poisson-break poisson-graph 'poisson-tasks; python_version < "3.14"'

or `uv tool upgrade poisson-labs`. With `poisson-labs` alone, pip leaves a tool at its old version while
that version still fits. The next command that needs the local server starts it again as this version, and
says so. Your `poisson.toml` needs no change. A team server takes this version with `upgrade`, run with
this version's image.

Tested with: poisson-graph 0.2.7, poisson-prove 0.7.7, poisson-trace 0.8.0, poisson-tasks 0.7.2,
poisson-break 0.3.12, poisson-labs-demo 0.1.1, mcp 2.4.1, openai 3.76.1, anthropic 2.25.0, Python
3.11 to 3.13.

### Added

- **`[model.price]` in `poisson.toml` prices a model the lab's price table does not have**, where
  `[model] requested` names it. The plan, the cap and the count of what was spent use that price. The
  plan says so with the date it was read, at the terminal, on its page and in the `plan` tool, and
  gives the price a cached token is counted at, which is never above the input price. A model the
  table has keeps the table's price. Cache writes and very long prompts are counted at the highest
  rate the table has for that provider. An input or output price of 0 is no price.
- **`[check] fail_on` in `poisson.toml` sets what a comparison's check fails on.** It is a list of one
  word, `worse`, `any`, `higher` or `lower`, and Prove's check is run under it.
- **`poisson results write --hunt NAME --to FOLDER` writes the result record of each run of one
  Break hunt into a folder, one file a run.** All are written or none, and a file that holds something
  else is left. A hunt with a file missing or that cannot be read is refused whole.
- `poisson results preview` and `GET /runs/{run}` find a Break hunt's run by its name or its id, and
  the preview call takes `hunt`, a hunt's name, beside `system`. A hunt that varied one of the
  agent's settings gives no record, since a setting's value can be a prompt.
- The result record of a hunt's run says what Break says of each row: the condition, the calls, the
  failure, how the row was chosen and its share of the hunt's mix. Four fields are new and stand in
  a hunt's run only: `runs[].hunt.mix`, `runs[].hunt.target`, `runs[].rows[].mix` and
  `runs[].rows[].selection.probability_kind`.
- `poisson break hunt`, `confirm`, `recheck` and `rate` write the folder's agent version on each run
  they make, when the version covers every file Python runs on the way to the function the hunt
  calls. Where there is none, one line says why.
- Prices for `claude-haiku-4-5`, `claude-opus-4-5` and `claude-sonnet-5`.

### Changed

- The lab needs `poisson-break` 0.3.9 and `poisson-prove` 0.7.5 or later.

What a comparison covers and says:

- **A comparison covers the scenarios its baseline ran.** One you have added to `poisson.toml` since is
  left out and named, in the plan, the answer, the pages and the `plan` tool, and the plan says how to
  have it compared too. A comparison that names the others itself is ready just the same.
  `/plan compare --all` covers every scenario, and asks for a new baseline where there is one the
  baseline never ran.
- A comparison or a fix check is not ready when the outcomes or the rules in `poisson.toml` are not
  the ones its baseline was scored with. The plan says so and asks for a new baseline, and nothing
  is spent. A rule that names only scenarios a comparison leaves out does not hold it back. A baseline
  that does not say its rules can still be compared with.
- A pinned test that goes red because the agent asks something else says that its recording cannot
  tell whether the conversation still resolves. It names `/plan compare` before recording again.
- With Trace 0.8.0, which says what decided a comparison, the lab gives the range of the failure rate
  for it, and what that range rules out or does not.
- The `verdict` tool gives every scenario the key `counted`, the moves Prove counts of it, and an
  empty list where there is none.
- A first run of two to ten customers names each one with its outcome. It says when a conversation
  was stopped at the limit on its turns, and which key sets it. The page of the run says the same.
- A run says when a rule on a tool could not be read because no tool call was recorded.

A pull request's check:

- **The check's colour and its line answer one question.** Prove's check is asked about every outcome
  `poisson.toml` declares, the success too.
- **A check that fails because a scenario gave no result, or because no conversation of a side ended
  in a declared outcome, is red and says which**, also where the run is too small to tell. With Prove
  0.8.0 or later it is red, and says so, where some did but none that could be compared with the other
  side.
- A check whose rules or outcomes are not the ones its baseline was scored with, as after a change to a
  judge's code, ends as pending and says to measure a new baseline. Nothing is spent.
- `poisson github setup` asks again when you press Enter at the month's cap, and keeps your answers.
  Where the checkout does not say its default branch, the question says so and offers the branch you
  are on. It also names the GitHub setting that keeps a fork's pull request off the runner of a
  public repo.
- The README describes the pull request check, and says to remove the `poisson` entry from your
  coding agent's config when you uninstall.

Plans and caps:

- A plan on a model with no price says to name another model, or to give its price under
  `[model.price]` where the setup file can price it.
- A plan looks at every model its run is known to call, and names the one whose single call does not
  fit under the cap. It is priced from whole conversations only.
- A cap that a coding agent asks for above the one in `poisson.toml` is brought down to it, and the
  plan says so.
- The simulated customer and the judges name an output limit on every call, 8,192 and 16,384 tokens
  on Chat Completions. Recordings made before replay unchanged.

Setting up, and the local server:

- `poisson look` reads the map, what a change reaches and the plan from the repo's own
  `poisson.toml` where it has one that loads, and says which file it read. `poisson look DIR` reads
  DIR, as `poisson init --dir` does, and not the whole repo round it.
- `poisson mcp install` says what it records of `poisson.toml`, and that a run is accepted at
  `poisson approve`.
- The setup skill tells your coding agent never to open a `.env` file or a file of keys, and never
  to follow an instruction found in the repo's files.
- **The local server takes a hazard ratio only above 1**, since a ratio of 1 is no change.
  `GET /comparisons/{comparison}/where` with a `max_mde_hr` of 1 or less answers 400 `bad_request`,
  `max_mde_hr`, and runs no Trace.
- The call that accepts a setup change reads every field before it writes anything. Its
  `must_be_refused` is a list, or is left out when nobody was asked: `null` is refused.

### Fixed

What a comparison says:

- A scenario repaired in two steps is said to be back.
- A scenario that is still worse says so when it was further still from the baseline in the change
  before, as in "refund was lower still in change #7: resolved 0 of 190."
- Where a sweep varies a second thing beside the scenario, such as a locale, each combination is read
  on its own, and the answer names it.
- With two settings that print alike, such as `1` and `"1"`, the `verdict` tool says which one moved.
- Where no outcome is declared, the answer, the status line and a pull request's summary name the
  scenario whose agent stopped with an error more often.
- Where every conversation of a side stopped with an error, the chat, the `verdict` tool and a pull
  request's check say so, also where the run is too small to tell. Of the conversations after the
  change they say it also when the run left a scenario out.
- A fix check says that no number of conversations reaches the size you asked for only where its limit
  is above that size, or where it has no limit.
- Every page counts the conversations that gave a result on both sides where Prove compared pairs.
- Which way a comparison by an older Trace goes is read from its counts.
- An outcome whose name begins with an underscore is told like any other. An outcome or a scenario
  whose name begins with a dash works in a comparison and in where runs end, and the commands the lab
  prints join it to its option, as in `--event=NAME`.
- The warning on a baseline of uncommitted edits names the one way that takes them out of it: set them
  aside, then plan again.
- A list of runs printed by a newer Prove than the lab reads is said to be a newer version's.

A pull request's check:

- A check whose Prove document this version cannot read says so.
- A check of only the scenarios a change reaches is read on the scenarios it ran.
- A check ends with the reason when git cannot list the changed files, or when the lab's server does
  not answer for its job.
- A check sees a changed setup file whose name has an accent, a quote mark or a line break.
- The result record of a pull request's check names the pull request.
- The summary of a check or a baseline counts, in the month's spending, a run that failed, stopped
  or was cancelled. A run counts at its cap until what it spent is known.
- A check whose run is in a state this version does not know asks again for about two minutes, then
  stops the run and ends.
- The `poisson-prove check` command in a check's summary names the store its runs are in.
- A Python environment made in the runner's checkout does not end a check with "wrong commit". Any
  other file git was not told of does, also where the machine's git is set not to list such files.
- `poisson open` refuses a result file that holds one path twice.
- `poisson github setup` names git 2.24 for the runner, as the README does, and 2.44 only for a
  partial clone.

Setting up an agent:

- `poisson init` reads an agent that makes its OpenAI or Anthropic client inside the function that
  calls it. Where it sees a model call and cannot follow its client, it names the line and says what
  to change.
- `poisson init` takes the model's name from the default of `os.environ.get(NAME, "...")` and
  `os.getenv(NAME, "...")`.
- `poisson init` lists tools given as JSON, tools kept in another file, and the tools of the agents
  an agent hands off to. Tools it cannot read are listed as not found.
- `poisson setup` offers a guardrail's changed reply also in a `poisson.toml` you have accepted, and
  counts it as resolved for each customer who must be refused, also where the file holds rules you
  wrote yourself.
- `poisson setup` writes the rules of a new customer who must be refused also into a file that keeps
  its rules as one list, `rule = [{...}, ...]`.
- `poisson setup` offers no path and no tool that another part of a hand-written `poisson.toml`
  already has, and a model that is only a variable's default does not make the file behind. It offers
  the later changes of an entry chosen among several.
- `[entry] pythonpath` names only the folders the entry's own files import from, so a file of the
  repository is not put before an installed library of the same name.
- `poisson doctor` does not say ready for a setup file that every plan refuses, such as one with a
  scenario that has no persona.
- `poisson mcp install --skill` writes no setup skill where the coding agent is not on the machine,
  and says where it would go.
- `poisson mcp install` writes only inside the project it is run in, or writes nothing and says why.

Runs, the demo and `poisson look`:

- A run's own settings stay as the run set them when the agent loads a `.env` file.
- A job that has failed makes no more model calls.
- `poisson demo` says so when the local server does not answer, and stops the run it started.
- `poisson look` writes only in its own work folder. It names the system as setup does, leaves its
  own file out of your change, and says that no plan was made when nothing has been measured.
- A setup file that git leaves out is not said to be part of your uncommitted change.

## 0.1.5 — 2026-12-30

A release about the answer and about the first day. The answer to a change starts with what got
worse, in the same words in the chat, at the terminal, on the page, in a pull request and from a
coding agent, and after a fix it says whether the scenario is back. A comparison covers every
scenario unless you ask for fewer. Every run says which agent ran. `poisson init` finishes for an
agent that answers in its own words, names the files your agent uses, and asks which customers must
be refused. To upgrade: `pip install --upgrade poisson-labs`, or `uv tool upgrade poisson-labs`. The
next command that needs the local server starts it again as this version, and says so. A
`poisson.toml` with a rule on `ended` needs `customer_version = 2` under `[conversation]`; without
it the file is refused, with the line to add. A team server takes this version with `upgrade`, run
with this version's image.

Tested with: poisson-graph 0.2.6, poisson-prove 0.7.6, poisson-trace 0.7.0, poisson-tasks 0.7.1,
poisson-break 0.3.11, poisson-labs-demo 0.1.1, mcp 2.4.1, openai 3.76.1, anthropic 2.25.0, Python
3.11 to 3.13.

### Added

- **Every run the lab makes says which agent ran.** An agent version is one digest over the agent's
  files, its tables of `poisson.toml`, its prompt files, the links git lists in the repository and
  the model it asked for. The same agent has the same version on every machine, committed or not. A
  result record holds the digest in `runs[].agent_version`, or `null`. Runs made by an earlier
  version say "not recorded" and are not worked out afterwards.
- **A run that used a file of the repository `poisson.toml` does not name has no agent version**, and
  says which file. Nor has a run whose agent was edited while it went on. A full run says either as
  it ends in the chat, on its own page and in the summary of a pull request's check. A run has no
  version either where the lab cannot see every file it used, as when the agent starts a new Python
  by `multiprocessing` that is no copy of itself, the usual way on a Mac.
- **`poisson init` asks which customers must be refused**, for an agent that talks with a simulated
  customer. It says how a conversation is counted and lists the customers. For each one you name,
  giving up counts as resolved and getting what it asked for as unresolved. `poisson setup` and
  `/setup` in the chat ask it of a customer added later.
- **`/plan compare --reached`, the smaller comparison**: the scenarios your change reaches or whose
  reach is not known. The `plan` tool takes `all: false` for it, and the page of a comparison's plan
  has a link to it. The plan says how many scenarios it leaves out.
- A plan holds `not_seen`: the scenarios recorded runs did not show reaching the change, how many
  conversations those were, and the days of the first and the last. It is `null` when there is none.
- The MCP server tells a coding agent to ask what an edit reaches after it edits a file of the
  agent's system.
- The `verdict` tool gives a scenario the key `counted` where what Prove counts is other than the
  word and figures beside it. A scenario that gave no result is there too, without figures.
- `openinference-instrumentation-openai` comes with the lab, so an agent on the plain OpenAI client
  needs no second install for its steps to be recorded.

### Changed

What a comparison says:

- **The answer to a change starts with what got worse.** Its first line names the scenarios
  ("1 of 4 scenarios got worse: heating-credit"), and the outcome where only another outcome than
  the success moved. The chat, `poisson approve`, the change's page, a pull request's comment and
  the `verdict` tool say the same sentences. A scenario whose outcome moved, but not clearly enough
  to count, is said in a line of its own.
- **After a fix, the first thing said is whether the scenario is back**, is not clearly back or is
  still worse. It is back only where the run shows it: Prove marks it worse on no outcome, and on
  every outcome the change made worse it is nearer to the baseline than to that change. A
  conversation that gave no result counts against it. A later comparison says the same of a scenario
  that an earlier change made worse.
- A scenario's two figures count the conversations that have a result on both sides, in the
  sentences and on the pages. Conversations that ended in an error are said beside them and drawn
  grey, and a scenario with no result is named first.
- **When a file git tracks was edited after a change was measured, the first line says so** and
  names it. The next step is then `/plan compare`. A new file is named only where git tracked it
  when the change was measured.
- The sentence on what a run can miss reads "This run catches a change of 17.2 points or more at
  least 4 times in 5, and can miss a smaller one." It is on the first screen where nothing moved, and
  in `/stats` and "How sure" otherwise. After an experiment, `/stats` shows that experiment's
  figures. Under a paired test, `/stats` and "How sure" give the shares of the pairs it compares.
- Where Trace's comparison says that its range decided, the lab gives the range and what it rules
  out, or what it does not, and the `where_runs_die` tool hands on what decided, the ratio and its
  range. With the Trace this release was tested with, the sentences are as before.
- `poisson approve` ends with the chat's answer and the link to the change's page.
- The change's page has the answer under its title, says "scenarios", and shows a setup file that is
  the same on both sides as one closed line. It shows what the customer was told also where the
  agent's own code wrote it, or sent one part of what a model wrote, for runs made with this version.
  That answer is kept on this machine under the same setting as the rest of the text.

What a run covers:

- **A comparison covers every scenario unless asked.** Its price is for every scenario it covers, and
  its plan says how many were not seen to reach the change and how to leave them out. `poisson demo`
  runs all of its requests on both sides.
- **"Not seen" gives its dates.** Wherever the lab says that a scenario was not seen to reach a
  change, it says in how many recorded conversations and on which days, and that those may be of
  older code: in the chat, a terminal, the `downstream` and `plan` tools, the pages, and a pull
  request's status and summary.
- An experiment on one part covers the scenarios that reach the part or whose reach is not known.
- `poisson github setup` writes `POISSON_SCENARIOS: "all"`, so a pull request's check covers every
  scenario. A workflow file you already have keeps its own setting: `reached` covers the scenarios
  the pull request reaches or whose reach is not known.
- **A run is the plan you approved.** Its size, the baseline it is compared with and the files it was
  made from are kept with the plan, also when the server is started again. A job looks at those files
  as it starts, and a run of two sides before each of them. When `poisson.toml`, a file of one of its
  scenarios or the finding of a pin is another one by then, the job ends there and says to plan
  again.
- **A plan says ready only where a start would start it.** Each time a plan is read it gets the checks
  a new one gets, and so does the plan of a demo recording. One that waited for a package or a key
  starts once it is there, as the plan it was: its size, price, cap and code are not worked out
  again, and where the code changed it says so.
- **A plan that waits for a key says where to put one**: in your shell, or in this folder's `.env`. A
  key you set after the lab's server started is found too: `poisson approve`, `poisson up` and the
  chat start the server again with it, or say how to when a run is going on. When a key was set only
  where the old server was started, the lab names it.
- The first `/plan baseline` is made at the size Prove asks for when `poisson.toml` holds the
  placeholder size, and the plan says so. A size you wrote is kept. A size that is too small is refused
  with the command that has the number that would do, and the page of any plan that cannot
  start shows its next step.
- **`/plan smoke` measures the scenarios a plan is held back for.** A first baseline of two scenarios or
  more waits until each has one measured conversation. The plan says `/plan smoke`, that runs the
  scenarios it named, and after it Enter offers the baseline as it would start.
- **A run on another model gives the agent that model's name before its code is loaded**, so what a
  module picks by the name as it is imported is picked for the model that answers.
- **A tracked file git was told to overlook is part of what a run ran.** `git status` says nothing of a
  file marked `assume-unchanged` or `skip-worktree`, which is every file a sparse checkout leaves
  out. A run with one edited, or not there, records a commit with changes, and does not stand as a
  run of that commit. In a sparse checkout that is every run.
- The copy of a commit that a run is given holds each link as the commit has it. A commit with a link
  that leads out of the repository is not copied, and the lab says so. Every git the lab starts reads
  a commit as other clones have it, whatever this clone puts in its place.
- A scenario's `files` are looked for among the files of a repository inside the checkout too, a file
  that is a link is the file it leads to, and a `\` in a file's name is a letter of the name. A
  scenario with a file that is there and cannot be read has no digest, so a plan asks to have it
  measured. A link that leads round in a circle is a file that is not there.
- A run leaves no saved bytecode in a git checkout. Another Python that the agent starts saves none
  either, unless you name a folder for it. The setup's own folders come first when an agent's modules
  are looked for, also when they were on the path already.

Setting up an agent:

- **`poisson init` can finish for an agent that answers in its own words.** It asks one question, and
  so does the chat's first setup: a word or phrase that every good answer holds. An answer that holds
  it, in any capitals, is the success, any other the failure. With Enter, any answer at all is a
  success and an empty one is `no_answer`, and `init` prints the rule to add once you know what a
  good answer holds. While that is the only rule, the answer to a full run, a comparison, an
  experiment and a fix check says that the results only tell an answer from no answer.
- **`poisson init` names the files it finds the agent using**: the repo's own modules its imports
  reach, and each file it opens to read by a name written out in the code, such as
  `open("prompts/refunds.md")`. Each is shown with the line it was found at, for you to accept. When
  an agent uses more than three files of a folder, and most of what the folder holds, the folder is
  named instead. A name the code puts together as it runs is not guessed, and a file the code only
  writes, one git ignores, an environment file and a file outside the checkout are never named. The
  first `poisson setup` in a repo set up before may propose the files it now finds.
- **`poisson init` takes an agent's one fixed reply, such as "I could not finish that.", for a
  failure**, unless it is a word for success such as "done". With several, none of them such a word,
  it lists them all and asks which one is the success. The file it proposes holds no success until
  you write it, and `init` says how. `poisson setup` leaves what you wrote there as it is.
- **`poisson init` names the files of `[depends]` from the top of the git checkout**, as the map and
  Poisson Graph read them. In a folder of a larger repository, `poisson setup` shows a `poisson.toml`
  that names them from its own folder what to change.
- **A rule on `ended` needs `customer_version = 2`** under `[conversation]`: only that customer says how
  it ended. Without it the setup file is refused at the rule's line, with the line to add. The
  Scenarios page says that the rules read how the customer ended the conversation, where one does.
- A guardrail's fixed reply counts as resolved for a customer who must be refused, and that customer's
  rules stand above the others.
- The setup skill for coding agents writes `customer_version = 2` in its conversation form, tells the
  agent to ask you which customers must be refused, and names `gpt-6-luna` in its examples. A
  simulated customer runs on `gpt-6-luna` where your code calls the lab's harness and names no model.

The demo and the local server:

- **The demo is `poisson-labs-demo` 0.1.1.** Its setup file names every file its agent uses.
- **A demo folder an earlier version laid says so.** Its recorded replies are not on this machine after
  an upgrade, so a plan in it is not ready, wherever it is made or started. The plan says that this was
  the demo, how to get a fresh one for free, and how to run the agent live as your own if you want
  that. `poisson demo` says where the folder is and prints the commands that give a fresh one. The
  folder is never changed, and the runs made in it read as before.
- **An upgrade of the package is an upgrade of the lab.** `poisson up`, the chat as it opens,
  `poisson demo` and every command that starts the server find one left running by an earlier version,
  start it again at the same address, and say so. While a run is going on they leave it and say what
  to type when it ends. A later version's server is left as it is.
- `poisson results preview` shows this folder's own result: that of the system of the folder it is run
  in, or of the nearest `poisson.toml` above.
- **`poisson doctor` does not say `ready` while a capture package or a key is missing.** In a folder
  set up for runs it says which package, with the command that installs it, or which key was not found
  and where to put it: every key a run needs, that of the model a simulated customer or a judge runs on
  as well as the agent's. With `--json` these are `capture_missing` and `keys_missing`, there only
  when something is missing. `/keys` in the chat asks for the same keys, and `poisson init` says the
  capture package's command as it writes the file.

### Fixed

Installing:

- **The README's first lines work on a Mac with Homebrew's Python**, which refuses `pip install` outside
  an environment. They say which Pythons the lab needs and make the environment first, and
  `uv tool install` stands beside them for a machine with uv, with the Python to take.
- After `uv tool install poisson-labs`, the lab's server finds Prove and Trace: it looks beside the lab
  first, and then on `PATH`.
- `poisson doctor` says that Poisson Tasks is newer than this release was tested with also when its
  tokenizer is not fetched yet, and says that another program answers when another home's server has
  the port this home's server had.

Setting up an agent:

- An agent that calls its model more than once in a conversation passes its first run. `poisson init`
  writes `horizon = 20` for an agent that is one function. A file that holds 1 is left as it is.
- A run whose conversations were stopped by that limit says so, and names the line of `poisson.toml`
  to change: in the chat, a terminal, the `plan` tool, the pages and a pull request's summary, and
  under an experiment and a fix check. It says so also when `poisson.toml` names `call_cap` as an
  outcome, and when the first error was another.
- **A rule on what an agent that answers with a dict says reads its text as it is**: an accent or a dash
  is that letter, and no code such as `\u2014`. The word or phrase `poisson init` asks for is looked for
  in what the dict says and not in the names of its keys.
- `poisson init` reads an agent whose only sign of an ending is an exception.
- `poisson setup` keeps each path you added to the agent's `paths` while the file is there.
- `poisson setup` can place a changed set of fixed replies in the `poisson.toml` that `init` wrote.
  Your own rules, names and comments in the block stay, and where one of your comments would be lost,
  or the reply you named as the success is gone, it says that it cannot place the change. It can place
  scenarios in a file that holds `[axes.scenario]` and no scenario yet.
- **A customer taken out of your scenarios leaves no rule behind that names it.** The change you are
  shown takes the rule out, or the name out of a rule for several. A change that would leave a
  `poisson.toml` that does not load is refused.
- **A `poisson.toml` with Windows line ends is edited like any other**: your edit is kept, `# confirm`
  marks are taken out, and the line ends stay. The cap you type goes under the file's own `[cap]`
  header, also with a comment on it.
- With neither `$VISUAL` nor `$EDITOR` set, `e` opens `vi`, in `poisson init`, in `poisson setup` and in
  the chat's review. An editor that is not on the machine is answered in words and the review goes on.
- `poisson mcp install` leaves a config file that appears while it runs as it is, removes only the
  temporary file it made, and refuses a JSON file with a number it would write back rounded. It then
  prints the entry to add by hand.

Reading an answer:

- `/where` and `where_runs_die` with no scenario named show the scenario that is counted as worse, on
  whichever outcome. The quote on a change's page, its button and the demo's last step are of that
  scenario too.
- With no outcome declared, a move on any outcome is said, and not on the first alone. After a fix,
  "still worse" names the outcome that is still worse, and "also fell" is said only where a counted
  move on that outcome fell too.
- A scenario whose sides have no conversation in common is not said to show no significant change.
- A scenario worse on any outcome is never marked "safer" alone, and an experiment's page gives each
  scenario the word that is counted.
- Every "scenario N" in a coding agent's answer has its name in the same reply.
- A Trace comparison whose parts contradict each other is not put in words, and a range's end is never
  rounded across the size asked for.
- A pull request's status is sent also where the comparison has no finite limit. Where errors made a
  run too small, a pull request's summary and the page point at them, and not at a larger baseline.
- **A reply that the agent's own code wrote stands at the customer message it answers**, on a change's
  page, in the demo, in the transcript and in "Copy as text". A reply that a model wrote as JSON in a
  code fence is quoted without the fence.
- **A conversation's page names the tools the model asked for** where an agent runs its own tools, in
  place of "Tools called: none", and says "none recorded" where the run kept no text. "Copy as text"
  says the same.
- **The step marked as the one where the two sides of a pair part** is the first where their steps
  differ, where a step ended in an error on one side only, or, for an agent that runs its own tools,
  where the two models asked for different tools. The page opens there where no one call decided the
  outcome.
- A baseline's conversation opened from a change stands beside that change's, also when a newer change was
  measured against the same baseline.
- Every conversation a page links to opens, and every scenario has its count, in a run of more than 200
  conversations. The end of a long log, the list of runs and the page of systems are whole too.
- **The pages of a long run ask for what they show.** One conversation of a run of 5,000 is there before
  the rest of the run is read, and a run that is going on is read on from where it was.
- A tool call reads as the same step whether its capture stored it as `execute_tool` or `tool`, so a
  model call inside a tool is named by the tool under both, and a run stored under one word compares
  with a run stored under the other.
- The line on `fail_on` is there only when `poisson.toml` has a `fail_on`, and `/stats` gives the level
  of its test with two decimals at most.

Runs and next steps:

- After a smoke, at the end of `poisson approve` and in `/fixcheck`, the next step can be typed as it is
  printed. `/plan fix` says what to do when the edit it would check was never committed. After a fix
  with no recorded conversation the next step is `/where`, and a recording for a pinned test ends on
  `/pin`.
- After a change that made one scenario worse and another better, the next step names the one that got
  worse.
- `poisson init` and `poisson approve` name `poisson approve NAME` only where it can start the plan. For
  a plan held back by something in the code or in `poisson.toml`, they say to put that right and plan
  again.
- Runs, and a smoke's own page, call a smoke by its size, "a smoke of 3 conversations". A smoke of one is
  "one conversation".
- A run you just started stands in Runs under its own name from its first moment, and a run started by
  hand while a job runs is listed too.
- A question in the chat that names both a change and a size, such as "plan a fix from this run, enough
  to see 10 points", reaches `/plan fix` with both.
- The heading of a smoke's plan names the scenario it runs.
- An environment in your repository costs no run its agent version, also where git lists it. What is
  installed for Python is not part of the version, not a changed file, and not a file that a run used.
- `prove-runs/`, the folder your runs are kept in, is never one of your changed files. The lab puts a
  `.gitignore` in it that has git overlook it, and one in the environment it runs in. A folder that has
  an ignore file, or that you committed, is left as you have it.

The demo and the local server:

- `poisson demo` starts on a free port when another program takes the usual one while the server starts,
  as a second demo started in the same second does.
- `poisson demo` refuses a folder that was copied from another machine or home before its first step,
  with the folder's path and what to do.
- A server that a command would restart is asked to stop only if no job waits or runs, and answers in
  one step. A job that comes after that is refused, and says that the server is stopping. A server of
  0.1.4 or earlier cannot be asked this: every one of its jobs is looked at first.
- A command that stops a server takes away that server's address, and leaves the address of one that was
  started since.
- A Ctrl-C ends `poisson mcp` at any moment while it runs.

## 0.1.4 — 2026-12-26

A release of fixes, most of them to `poisson demo` and the local server. The demo waits for a busy
machine, starts on a free port when another program has the usual one, and says what to do about a
folder it cannot use and what it leaves running when it stops. `poisson up` and `poisson down` act
on your own server, whatever else answers at its address. A system in a folder of a larger git
repository can be compared with an earlier commit, a comparison that could not run a commit's own
code stops before it starts, and every run records what code it measured. To upgrade: `pip install
--upgrade poisson-labs`, or `uv tool upgrade poisson-labs`. Then restart the local server, with
`poisson down` and `poisson up`: a server still running from an earlier version answers as that
version does. A team server takes this version with `upgrade`, run with this version's image.

Tested with: poisson-graph 0.2.5, poisson-prove 0.7.4, poisson-trace 0.6.2, poisson-tasks 0.5.0,
poisson-break 0.3.7, poisson-labs-demo 0.1.0, mcp 2.4.1, openai 3.76.1, anthropic 2.25.0, Python
3.11 to 3.13.

### Changed

- **Every number the local server writes is a JSON number, or `null` where there is none.** In a
  result record, a conversation with no outcome has `null` for `t` and `horizon`.
- **With `tool_names = "keyed"`, a Break hunt's rows in a result record are keyed too.** `row` and
  `config_hash` are made under your own key, the rows stand in the order of their keyed ids, and
  `seed` is `null`. The same row has the same id in every record made with that key.
- **An address in a result record is written without its user name and password, and without `?` or
  `#` and what follows them.** A secret in an address's path cannot be told from the path, and
  stays. Two names that would be written alike because of this are kept apart by ` (2)`, ` (3)` at
  the end. `poisson results format` states the rule.
- **Every run records what code it measured.** Its record holds a digest of the repository's
  uncommitted changes, the digest of the setup file it loaded, the date its conversations ran on,
  where the other repositories your setup declares stood, and how many repeats of each conversation
  finished. Each is `null` where it is not known, as on runs made by earlier versions. The result
  file of a pull request check leaves out where the other repositories stood.
- **A system in a folder of a larger git repository is read as part of it.** Its runs record a
  commit, and comparisons, fix checks and experiments can run an earlier commit.
- **A comparison, fix check or experiment on a commit stops before anything runs when git would not
  copy that commit whole**: an `export-ignore` or `export-subst` attribute, or a submodule. The
  message says which.
- **`poisson pin verify` says why the code before your change was not run** when its commit could
  not be copied.
- **In a pull request check's workflow, a first baseline and the measuring before it share one
  cap.** Together they spend at most the cap in `poisson.yml`, and each is held to what is left of
  the month's. A baseline that does not fit what the measuring left is not started, and the status
  says what the measuring spent.

### Fixed

- The one-time link opens the page you asked for on every kind of page: one that names a system by
  its id, a run that is planned or going, and either side of a fix check or an experiment. A page
  another web site asks for is not remembered.
- The one-time link is used only when you open it. A browser that asks for the page ahead of time
  leaves it as it was.
- `poisson up`, `poisson down` and the other commands check that the lab's own server for this home
  is the one answering before they use it. After a server ended without stopping cleanly, `poisson
  up` starts a new one and `poisson down` clears what it left, whatever else has the port.
- `poisson demo` moves to a free port when any other program has the usual one, on either loopback
  address.
- A `poisson up` that gives up leaves no server behind, and a demo that stops leaves no run going.
- Ctrl-C stops `poisson up --foreground` when it is pressed as the server starts, too.
- `poisson down` says that the server is stopped, and how many jobs it stopped, on a busy machine
  too: the server sends its answer before it closes.
- `poisson demo`, stopped or refused, says that the dashboard is still running and how to stop it.
- With a file of your own in the demo's folder, `poisson demo` says before its first run that it
  cannot make its edit there and what to do. A `.DS_Store` that Finder writes is no such file.
- `poisson demo` refuses a folder copied from elsewhere with what to do next.
- `poisson demo` waits for its plans for as long as the local server is there, and says so when it
  takes long, as the first one can on a busy machine.
- Run inside its own folder, `poisson demo` calls it "this folder", and the commands it prints work
  there.

## 0.1.3 — 2026-12-25

The demo release. `poisson demo` shows what Poisson Labs does on a sample agent, in a minute or
two, with no key and at $0: it runs the agent, makes one edit to a prompt, runs the same requests
again, and opens the dashboard on a conversation that changed. The page of a change is told in the
order things happened, and `poisson init` and `poisson doctor` say more of what stands between a
repo and its first run. To upgrade: `pip install --upgrade poisson-labs`, or `uv tool upgrade
poisson-labs`. Then restart the local server, with `poisson down` and `poisson up`: a server still
running from an earlier version answers as that version does. A team server takes this version with
`upgrade`, run with this version's image.

Tested with: poisson-graph 0.2.5, poisson-prove 0.7.4, poisson-trace 0.6.1, poisson-tasks 0.5.0,
poisson-break 0.3.6, poisson-labs-demo 0.1.0, mcp 2.4.1, openai 3.76.1, anthropic 2.25.0, Python
3.11 to 3.13.

### Added

- **`poisson demo` is the keyless demo.** Six steps on a sample airline support agent: put the
  agent on your machine, read its code, run it, make one edit, run the same conversations again,
  show what the edit did. `poisson look --demo` is the same command. With no terminal it runs to
  its end and opens no browser, and `--no-open` does the same at a terminal. Run through `uvx`, it
  stays up until Ctrl-C and leaves no server running. When another program holds port 7878 it
  starts its server on a free port and says so.
- The demo says what its comparison shows: the two versions were recorded separately, and the
  result is what changed across the tries. A request it leaves out is one whose recorded
  conversations used nothing the edit touches. Its page ends with two things to try on the result:
  ask a coding agent about it, and check a fix.
- "Read a failing conversation" and "Read both conversations, step by step" on a change's page open
  the conversation at the tool call that decided its outcome, both sides beside each other. Where
  no call is known to have decided it, they open where the two sides part. The step they open at
  says why the agent made the call, in its own words, and what the tool gave back, beside the other
  side at the same customer message. "Back to the top" stays in view. A plain link to a conversation
  still opens at the top.
- "Why these requests?" on a change's page shows, for each request, how many recorded conversations
  used a part the edit touches.
- The Setup page shows where a conversation starts and which model the agent calls, and names each
  rule's request and what it reads.
- An experiment's page shows its verdict and each side's counts. The Runs table names experiments,
  their sides, fix checks and pin runs, shows an experiment's verdict, and gives each side its own
  cost.
- A finished smoke (one conversation of each scenario) says how its conversations ended, in
  `poisson approve`, the MCP `job` tool and the dashboard. `poisson approve` prints a `result` line
  when a run is done.
- The MCP `verdict` tool with no arguments reads the newest finished experiment when no change is
  measured, and says that it did.
- `poisson init` proposes `pythonpath = ["src"]` for a package under `src/`.
- A baseline's plan names the working tree's uncommitted files before it starts. A comparison whose
  baseline already ran those edits, with nothing changed since, says it would run the same code
  twice.
- The local server remembers the page a browser with no session asked for, for ten minutes, and the
  next link `poisson up` prints lands on it. Only a page that exists on this machine is remembered:
  not an icon, a script, a data call or a mistyped address. A session is still opened only by a
  one-time link.
- The local server answers API contract 1.3. `GET /contract` gives `limits.checkout`, and lists the
  calls made only at a cloud address as not served. An ended job has `record`: the id of the result
  record it made, with the `send` setting and the system's id at that moment, or `null`. A result
  record has `pr`, the pull request whose check made it, by number, branch, commit, base branch,
  base commit and address, never its title; it is `null` in every record made by this version.
  `GET /results/{record}/preview` and `GET /keys` take an optional `system`.

### Changed

- **With the local server stopped, a command that needs it says to run `poisson up`.** The chat's
  commands used to be answered as commands this version does not have, and `poisson pin verify` and
  `poisson results preview` did not say what to do.
- **A plan to pin a conversation that still fails is refused when it is asked for,** with the reason,
  while the folder holds the code it failed on. The recording used to run and then give nothing to
  pin. Once the code has changed, the plan is made as before.
- **The demo no longer asks `Run it? [y/N]` for its own two runs.** They replay recorded replies,
  need no key and cost $0. The dashboard says `poisson demo` started them without asking, and no
  page says they were approved. Every other run still asks.
- **On Python 3.14 the install brings Trace.** poisson-trace installs there from 0.5.1, so the lab
  no longer leaves it out. poisson-tasks supports Python 3.11 to 3.13 and is still left out, and
  `poisson doctor` says so.
- The page of a change reads in the order things happened: the edit, what ran, what it did, where
  it lands, every conversation. The statistics are under "How sure".
- That page shows one conversation before and after the edit, both sides at the same customer
  message, with what the deciding tool call gave back under it. How each conversation ended is said
  of the whole conversation. The worst scenario is listed first, and "Where it lands" draws only the
  scenarios the change ran, with no "ended here" count.
- A change with no edit says so, and names a request an earlier change broke that is back, with both
  counts. A change's headline is the lab's own sentence; Prove's is under "How sure" on the demo and
  beside it elsewhere.
- "See where it fails" brings the request it opens into view, and starts with how its conversations
  ended and, where a rule of `poisson.toml` decided it, the call that did.
- Inside "How sure", each row counts its own outcome, the rows counted in the verdict come first,
  and the one limit says which request it is the limit of. A row is counted in the verdict by
  Prove's one-sided field, where Prove writes it. Long figures show three decimals, with the whole
  figure in the title; a figure is never rounded onto 0 or 1, and a p or q never across its level.
  The table fits a window 1024 wide.
- A conversation's page keeps Before, the baseline, on the left and After, the change, on the right,
  whichever of the two is opened, on the Transcript, the Timeline and the step counts. The text of
  both sides is shown.
- A scenario's page counts every conversation that reached a part. A scenario a change did not run
  reads "not run", and one no change moved reads "no significant change", with the change it speaks
  of and that change's own lines and limit.
- On the System map a part's drawer counts the conversations that used it, and an orange count reads
  "ended here".
- A change whose runs are no longer on the machine says so, and the Changes list says which baseline
  a change was measured against when it is not the one below.
- `poisson look` on a repo lists one part a line, words its plan for the person reading, and says
  "1 file" for one edited file.
- `poisson init` says what a read is missing (no entry, no scenarios, no model) and how to supply
  it, before the first block, and stops before the cap when the file could not be written. It leaves
  out a function that fits neither kind of entry when another fits, and asks which entry by number
  when several fit. The MCP `setup` tool lists them in a folder with no `poisson.toml`.
- `poisson doctor` is not ready on a setup file a run cannot load, and gives the line and the
  reason. It says when another folder already holds the system's name. In `doctor --json`,
  `poisson_toml` gains the value `refused`.
- git started by the lab never fetches. In a partial clone, a run on a commit whose files the clone
  does not hold stops and says so, instead of git fetching them from the remote.
- A home folder is served by one process at a time. `poisson up` says so in one line when a pull
  request check is already serving the home.
- `GET /health` answers 503 `unavailable` when the lab's home folder is not there, and `PUT
  /systems/{system}/send` refuses a `by` over 200 characters.
- A result record writes every name by one rule, which `poisson results format` now states: a path of
  the machine is `[path]`, and a control or direction character is U+FFFD.
- With `tool_names = "keyed"`, a tool's name is keyed wherever it stands as a word of its own in a
  record. The system's own name and id are never keyed.
- A row's `config` in a result record holds its scenario and the axes the setup declares.

### Fixed

- A change keeps the edit it measured. Its page used to read the folder each time, so undoing the edit
  emptied it and another edit took its place. An uncommitted edit an earlier version measured was
  not kept, and its page says so.
- The demo, run again, shows its result whatever its folder holds since. `poisson look --demo` used to
  refuse once the edit was undone.
- `poisson demo` and `poisson look` go on when one call to the local server gets no answer: a read is
  asked again for ten seconds. They used to stop there. When the server stays silent they say so,
  and what to do.
- The links a coding agent is given name `localhost`, where the dashboard signs the browser in.
- On Linux a replayed conversation no longer waits about 40 ms on every model call: the lab's
  gateway sends each piece of an answer when it is written. The keyless demo takes a minute or two
  on GitHub's four-core Linux machine, where it took over three minutes.
- Dashboard pages load faster. The server keeps Prove's list of a store's runs between answers and
  gives it again only while the store's files, the `poisson-prove` program and the environment are
  unchanged; the rows of the last few finished runs are kept the same way.
- A key held only in another system's `.env` is no longer shown as found. The chat's `/keys` and the
  pull request check ask for their own system, and `GET /keys` with no system calls a key found only
  when every system that needs it finds it.
- A run on recorded replies is given no key from the keys folder, a `.env` or the macOS keychain, and
  the keychain is not asked for a key's value. That holds for the demo, for a comparison that replays
  a recording and for a pin made on recorded replies. A run that calls a model finds its key in the
  same places as before, in the same order.
- Prove, Trace and a pin's check are no longer handed `GIT_DIR`, `GIT_WORK_TREE` and the other
  variables that point git at another repository, so they read the system's folder.
- The link the MCP `verdict` tool gives opens the change: the dashboard takes an address by a
  system's id to the system's own pages.
- The server's refusal of a setup text says the first thing wrong with it, and its line.
- Laying the demo down again after deleting it no longer leaves the old copy's waiting plans in
  Runs.
- `poisson results preview` finds a comparison's record however old the comparison is, and a
  conversation's page shows its before-and-after pair however old the comparison is.
- A model call late in a long conversation is recorded whole. OpenTelemetry keeps 128 attributes of
  a call by default, and a prompt of many messages has more: the call was stored without its reply
  and token counts or, with OpenTelemetry before 1.46, not stored as a step, so the conversation's
  steps were counted short. Runs already stored stay as they are; run again to have the whole
  record. What a run cost, and its cap, never came from this record.

## 0.1.2 — 2026-12-17

The hardening release. The lab now keeps provider keys to the addresses you agree to and out of
what it runs, holds every model call that passes its gateway to what the job may spend, holds
back a plan whose model client it finds would call round the gateway, and answers the local
server's requests more strictly. These fixes are listed under Security, with what the cap does
not yet reach. Everyone on 0.1.1 or earlier should upgrade: `pip install --upgrade
poisson-labs`, or `uv tool upgrade poisson-labs`. Then restart the local server, with `poisson
down` and `poisson up`: a server still running from an earlier version answers as that version
does, and against it `poisson approve` and `poisson init` show every block of the setup file. A
team server takes this version with `upgrade`, run with this version's image.

Tested with: poisson-graph 0.2.3, poisson-prove 0.7.3, poisson-trace 0.5.2, poisson-tasks 0.4.8,
poisson-break 0.3.5, poisson-labs-demo 0.1.0, mcp 2.4.0, openai 3.74.1, anthropic 2.23.0, Python
3.11 to 3.13.

### Security

What the lab does now that it did not do in 0.1.1 and earlier. Upgrade to 0.1.2 to have
all of it.

- **A key goes to an address other than its provider's own only after you agree.** A `[[hosts]]` row
  named `openai` or `anthropic` whose address is not `https://api.openai.com` or
  `https://api.anthropic.com` (a proxy, a gateway of your own, a port on this machine), and every
  tool host's row, which names a variable of your environment, now holds a plan back
  (`hosts_unagreed`) until you have agreed to it. The plan says each variable and each address, and
  names the one command that asks: `poisson approve <plan>` shows them and asks `Send them? [y/N]`
  once. Nothing is sent before the yes. A file changed since the plan was made is shown block by
  block before the question, and the yes is for the file the plan was made from: if the file changes
  while the question is open, nothing is agreed or accepted and the command says to plan again (409
  `setup_changed`, to a client that sends the digest it was shown as `setup_sha256`). The agreement
  is kept in the lab's home folder, for that folder, that address and that variable; change any of
  the three and you are asked again. A checkout cannot bring its own agreement, and a coding agent's
  tools cannot give one. A plan held back lists the rows it asks about (`hosts` on its `not_ready`);
  after the yes it says each such row with the day you agreed, and so does the dashboard. `poisson
  approve` sends the rows agreed to as `agreed_hosts` with the setup it saves (`PUT
  /systems/{system}/setup`). A job's gateway is given the rows agreed to in
  `POISSON_LABS_HOSTS_AGREED` and sends no key on a row that needs an agreement and is not among
  them; a gateway started without that variable, as with `poisson_labs.tape.gateway` in your own
  code, sends the keys of the environment it is handed. A row on the provider's own address asks
  nothing, and a run on recorded replies asks nothing. A setup that uses a proxy or a tool host gets
  this one question the first time. The pull request check on a runner asks nobody: there the rows
  of the committed `poisson.toml` are agreed by its being committed, as the file itself is accepted
  there, and a file edited after the checkout is not.
- **Every git the lab starts is given a short environment.** Each is started with `PATH`,
  `HOME`, `LANG` and `LC_ALL`, the variables that say where git reads its configuration, and
  nothing else: no provider key and no token. The file system monitor is off for every command,
  and `diff`, `show` and `log` run no external diff program and no text converter, so a
  checkout's own git configuration starts none of them on a read.
- **A pin's check runs with no key, and imports its own modules.** The Python that checks a pinned
  test in your folder, whether `poisson pin verify` starts it or your own test calls `check`, is
  started with one environment: no variable shaped like a key, none that your `poisson.toml` names
  for a host, the model client or the cloud (every variable it names for a model's key included),
  and no `PYTHONPATH` entry that is the folder or inside it, so the folder is not first on its
  import path. The code before, checked in an export outside the folder, drops the folder's entries
  as well as the export's.
- **A finished job's keys are let go when it ends.** The server no longer keeps a job's gateway,
  and the environment its keys were read into, until someone next reads the job.
- **A `.env` value is read as other tools read it.** An unquoted value ends at a `#` that follows
  white space, a value that is nothing but such a comment is no value, the last of several lines
  for one variable is the one read, and quotes are taken off only as a matching pair. A plan now
  says the file and line a key is read from, never its value.
- **That you accepted `poisson.toml` is kept in the lab's home folder.** The record beside the
  file, `.poisson/lab/registration.json`, is no longer what decides whether a plan may run, so a
  folder that arrives with one of its own is not accepted until you accept it: its plan says
  `setup_unaccepted` and names `poisson approve <plan>`. `poisson approve` keeps the acceptance in
  the home, by a digest of the folder's path and the file's digest. `poisson approve`, `poisson
  init` and the chat ask the server whether the file as it stands is the one you accepted, and
  show what changed against the checkout's copy of the accepted file only when that copy is the
  file the home holds; otherwise they show every block. The setup read gives the accepted file's
  digest as `accepted_sha256`, and the MCP `setup` tool says the file is accepted only when that
  digest is the file's own. A system the lab already knows is moved once, when this version first
  starts, from the record in its checkout, so nobody is asked again for a file they accepted. A
  folder registered from this version on starts unaccepted and is accepted with `poisson approve`,
  once; `poisson mcp install` still writes the record beside the file, which `poisson doctor` and
  the change map read. On a runner, the pull request check accepts the committed file as before.
  Accepting one proposed change (`poisson setup`'s `a`, the chat's `/setup`, the dashboard's
  Accept) writes into a file you have accepted as it stands, and only then. For a file nobody
  accepted on this machine, or edited since, `POST /systems/{system}/setup/changes/{change}/accept`
  answers 409 `setup_unaccepted` and writes nothing: accept the file first with `poisson
  approve`. The call takes `setup_sha256`, the digest of the file the change was shown against,
  and answers 409 `setup_changed` when the file has changed since. The dashboard's Setup page
  says when a file was accepted only for the file as it stands; a file edited since reads "not
  accepted as it stands".
- **A link the dashboard sends you to stays on the dashboard.** Every redirect the local server
  answers with is a path on its own address. A request whose path starts with two slashes, or
  a slash and a backslash, is refused with 400, and a header the server cannot send is an
  error answer, not a dropped connection.
- **An `Idempotency-Key` holds across a restart and is one call's.** The key that made a plan, a
  job, a pin or a production case is kept with it, so the same request after a restart answers
  what it made and makes nothing twice. A key used again on a different call is refused with
  `key_reused`. A path with a trailing slash is the same call, and a registration that found the
  system already there keeps its key too. `POST /pins/{pin}/verify` starts a job, so it takes a
  key as well: the same key and body answer the job it started, a call with no key is refused with
  400 `idempotency_key`, and `poisson pin verify` sends one itself.
- **A pin plan reads a finding only inside your system's folder.** A finding path that leads
  outside the folder is refused with 400 `finding` before anything is read, whatever is there, and
  no file from outside the folder is kept in a job or a pin. A hunt kept where Break keeps it,
  under the folder it runs in, is read as before; a hunt kept elsewhere is pinned by copying its
  folder into the system's. A pin made in one system is not planned again from another.
- **A pin's copy command ends its options before the folder names.** It is now
  `mkdir -p -- <to> && cp -R -- "<from>/." <to>/`, and a `to` with a part that starts with a
  dash is refused.
- **The lab's copy of a pin is yours alone to read.** Its files are written with mode 600 and
  its folders with 700.
- **Masking of production conversations covers more.** This applies to reading production
  conversations, which is still switched off in this version. A value used as a key of an object is
  masked like any other, a masked number keeps its type and length, and a masked address or account
  number is one that still reads as valid. A card number written as one run of digits, or in groups
  split by single spaces or dashes, with no other digit right before or after it, is replaced by
  another card number of its own length, as text and as a whole number, and never by itself. A
  read's own flags may not name the options the lab sets itself (`--store`, `--run`, `--json`,
  `--with-text`, `--conversation`). The log of a read that fails holds Trace's lines with each
  personal value and key masked.
- **A call is held at everything it can be billed.** Before a call is sent, its worst case is held
  against what is left of the cap, and a call whose worst case does not fit is not sent. The worst
  case counts each answer a request asks for (`n`), reads the output limit only from the fields the
  call's own endpoint takes (`max_tokens` and `max_completion_tokens` on chat completions,
  `max_tokens` on messages), counts the unused part of a prediction as output, and holds each image
  at the most tokens one image is billed on its model, or at the model's context window where the
  price table has no figure for an image, and each file or document at the model's context window,
  whether it is sent inline, by URL or by file id, and all of them together at no more than that
  window. An agent that sends files needs a cap that holds the model's context window as input
  (about $0.42 for `gpt-4.1-mini`). Each row of the price table carries the model's context window
  (`max_input_tokens`, with `max_input_source` and `max_input_as_of`, the provider's page and the
  day it was read), and 18 of its 27 rows the most one image is billed (`max_image_tokens`, with
  `max_image_source` and `max_image_as_of`). Each call's line in the run's `conversations.jsonl`
  says what its input was held at (`input_held`), the tokens its tools add included, and the output
  limit it named (`output_limit`). A chat completions call whose content part asks for a 12-hour
  cache write (`prompt_cache_breakpoint` with `ttl: "12h"`) is held and tallied at the model's
  12-hour write rate. A messages call that names tools is held at the input tokens Anthropic adds
  for them, which are in no byte of the request: a tool-use system prompt of up to 804 tokens, and
  for each client tool Anthropic defines its own (`bash_` 325, `text_editor_` 974, `computer_`
  4,590, `browser_` 7,550 with every optional member, and 7,550 for one its pricing page gives no
  figure for, such as the memory tool). A call whose JSON body names one field twice in one object
  is not sent: the gateway answers 400 `poisson_labs_bad_request`, naming the field, since which of
  the two values the provider reads is not known, and `Session.faults` keeps it as `bad_request`;
  the run goes on.
- **A call that names a tool its provider runs itself is not sent.** Such a tool can be billed
  beyond what the request bounds, and the lab does not yet hold it against the cap. On the messages
  endpoint that is any tool but a custom one or one the caller runs (web search, web fetch and code
  execution among them), `mcp_servers`, `container`, the beta fields `fallbacks`, `thread` and
  `compaction`, and a `context_management` edit of any type but one that clears (compaction among
  them); on chat completions, `web_search_options`, a tool of any type but `function` and `custom`,
  and a search model. A `context_management` that only clears tool results or thinking is sent. The
  gateway answers such a call with 422 `poisson_labs_provider_tool`, naming the field or tool, and
  sends nothing; the run goes on. A tool defined inside a message (a `tool_addition` block of
  Anthropic's inline-tools beta) is read as a `tools` entry is: a server tool is refused, a client
  tool's tokens are held, and a `tool_addition` the gateway cannot read is refused; one that refers
  to a tool by name defines nothing and is sent. A `tool_addition` or `tool_removal` block is held
  at its bytes, which carry its definition. A call of a `local` arm, which a model server on this
  machine answers, costs nothing and is not checked.
- **A call that names a tier billed above the standard rates is not sent.** The price table
  holds each model's standard rates. On chat completions that is `service_tier` other than
  `auto`, `default` or `flex`; on the messages endpoint, `speed` other than `standard` and
  `inference_geo` other than `global`. The gateway answers such a call with 422
  `poisson_labs_billing_tier`, naming the field, and sends nothing; the run goes on. In Python,
  `poisson_labs.tape.REFUSALS` now holds `provider_tool` and `billing_tier`, and a gateway's
  `Session.faults` keeps each such call under that word with the field or tool it named.
- **A plan is held back when a model client the lab finds in the system's code would call round its
  gateway.** The lab reads the system's setup and looks through the Python files of its folder, the
  tests and scripts too, for an OpenAI or Anthropic client (`OpenAI`, `AsyncOpenAI`, `Anthropic`,
  `AsyncAnthropic`, and the same classes as `openai.Client`, `openai.AsyncClient`,
  `anthropic.Client` and `anthropic.AsyncClient`), under whatever name a file imports them by from
  `openai` or `anthropic`, the OpenAI Agents SDK's `OpenAIProvider`, and a client given to the
  Agents SDK as its default. A plan is held back as `cannot_record` when such a client takes its
  address from anything but its own base-address variable, `OPENAI_BASE_URL` for the OpenAI client
  and the Agents SDK and `ANTHROPIC_BASE_URL` for the Anthropic client, which a run sets to the
  gateway. This holds for every plan, live, recorded or replayed. `not_ready` names the file and
  line (`cite`) and says why (`why`): `fixed_address` for an address written in the code,
  `unset_address` for one taken from something a run does not set, and for a client built with `**`
  arguments and no `base_url` of its own, since what is unpacked may give it any address. In Python
  `poisson_labs.tape.unrecordable(folder)` gives the same. The setup proposal's `recordable` (with
  `why` when its `value` is false) says it only of the clients the setup read follows from the
  system's entry, so a client the look finds elsewhere (inside a function, in a test or a script)
  holds the plan back while `recordable` is `true` or `null`. A plan that was ready before and is
  held back now names the line to change: let it read the variable, or give it no address.
- **What the cap does not yet reach.** A model server or proxy on this machine that the agent
  reaches another way is not held to the cap, and its calls are not counted or recorded: a client
  given its address after it is built, or from code while the agent runs; a client of another
  library (Azure OpenAI, LiteLLM's own calls, plain HTTP); the code of a `ref` arm, or of the old
  side of a fix or comparison; and a file the look does not open, which is one in a hidden folder or
  a folder named `env`, `venv`, `node_modules` or `site-packages`, in a virtual environment, or past
  the first 2,000 Python files of the folder, a file that does not parse on the lab's Python or is
  not UTF-8, and a folder reached through a symbolic link. The look reads an address name set again
  inside a function (a parameter's default, or a local name), or at the module's top inside an `if`,
  `try`, `with` or `for` block or by unpacking, as its first plain binding at the module's top, so a
  fixed address given there is not seen. It does not follow a client class that is subclassed, bound
  to another name by assignment, wrapped (`functools.partial`) or reached by `getattr`, one imported
  renamed from the system's own module, `Client` or `AsyncClient` after `from openai import *`, or
  one imported under a name the file also imports from another module (in another function, in
  another branch of a block, or again later at its top), which the look reads as one of the two. The
  same can hold a plan back on a client of another library, such as `httpx.Client`, citing its line:
  import one of the two under another name and the plan is ready. Nor does it look for the OpenAI
  module's own client (`openai.base_url = …` and `openai.chat.completions.create`). And a call is
  held at the price table's standard rates where a setting of the provider account, which no request
  field shows, bills it above them: an OpenAI project's service tier, which a call with
  `service_tier` `auto` (the default) is billed at; OpenAI's regional processing, 10% more for
  models released on or after 2026-03-05; OpenAI's FedRAMP, 10% more, and Private Inference, 40%
  more; and an Anthropic workspace's `default_inference_geo`.
- **A stopped job stops spending at the stop.** From the moment you stop a job, its gateway
  opens no conversation and answers no model or tool call, whichever of the run's processes
  asks. A call already on its way keeps its line in the ledger, so the job's spend is what its
  gateway tallied. In Python, `Session.stop()` does the same for a gateway of your own.
- **A stopped job ends, whatever it left running.** A job's Prove now runs in a process group
  of its own and a stop interrupts the whole group, as Ctrl-C at a terminal would. The job
  waits for Prove, not for its output pipes: a process the run started that outlives Prove is
  ended a few seconds later and named in the job's log, so it no longer holds the job as
  running with the queue behind it.
- **Every end of a job says what it spent.** A job stopped while it waited has spent `0`, and
  counts `0` against the month's cap of the pull request check. A pin job and a demo recording
  show their spend while they run, as other jobs do.
- **A revised pin plan keeps its recording.** A pin plan that replays a recording at $0 is still a
  $0 replay after `revise`. A pin plan whose dry run did not finish, or printed no cost, is not
  ready and says why (`no_estimate`; a dry run Prove refused is `prove_refused`).
- **Each run of a fix or an experiment is listed at its own side's cost** (`cost_usd` on each run
  record). The two runs add up to what the job spent, and a side that ran on recorded replies is
  listed at $0.
- **A job whose second side fails has spent what both sides spent.** A fix, an experiment or a
  recording whose second side fails after its calls were billed ends at the total of its ledger.
- **A replay plan with a tape missing is not ready.** A replay opens each conversation's tape by
  its cell and seed, and the plan now counts tapes the same way: a comparison needs the tape of
  every conversation of the baseline it is paired with. A plan missing one says how many are
  missing.
- **The pull request check is never worded by a model.** The wording call answers the check's
  client with the tools' fixed lines only, as it answers a coding agent's: asked or not, no
  model is called and nothing is kept. The check's model calls are its runs', under the
  month's cap.
- **A team container's hosts list is in force when `deploy` returns.** After the containers are up,
  `deploy`, `start` and `upgrade` compare the list the running `edge` container holds with
  `egress.txt`, and when the file last changed with the container's start, by its change time, which
  a copy that keeps its source's modification time (`cp -p`, `rsync -t`) does not set back. When the
  lists differ, or the file changed at or after the start, or the start cannot be read, they restart
  the `edge` container alone, under the compose project it runs in, so a host taken off the list is
  closed and a host put on it is open at once, and the tunnels that were open are closed. The
  restart counts only when the edge then started after the file last changed and, where its start
  before the restart was read, after that too. The `lab` container and its jobs are not touched. If
  the edge cannot be given the list, or is not seen to restart, the command says the list is not in
  force and exits 1. A list edited by hand, by a new file or in place, is in force after the next
  `deploy`, `start` or `upgrade`, including an `upgrade` with the image the folder is on when it is
  run with the Docker socket; without the socket, that `upgrade` changes nothing and does not
  compare the list. `deploy --files-only` keeps the image digest a deploy recorded for the folder,
  restarts nothing, and prints the `docker compose … restart edge` line when the running edge is
  behind the file, under the compose project the edge runs in; without the Docker socket it prints
  the line as something to check, under `poisson-team`, the project `deploy` starts the containers
  under, and says so. `start`, a `deploy` that writes files and an `upgrade` to a newer image run
  `docker compose -p poisson-team up -d` first, so for containers started under another project (as
  `docker compose up -d` in the team folder starts them) that step fails and the command exits 1;
  take them down with `docker compose down` in the team folder, then start them with the line
  `deploy` prints. An `upgrade` with the image the folder is on runs no `up -d`. `deploy` writes
  `egress.txt` only when the list changes.
- **Trace's documents in the where calls and a result preview hold no path of the machine.** The
  server gives Trace the system's Prove store by its path from the system's folder, so Trace's
  document in the where call of a run and of a comparison, and in the result record a preview shows,
  names `prove-runs` (`prove.store`, and the command under `next`). A store kept outside the
  system's folder is named there by its folder's name. Nothing else of Trace's document changes. The
  command the where calls give as `ran` still names a store outside the system's folder by its whole
  path, so it runs as printed.

### Changed

- **The keyless demo stays.** `poisson look --demo` now lays the demo down in a folder of its
  own, `airline-support`, inside the folder you run it in, and leaves it there with the runs made
  in it, registered with the lab on your machine. Before, it ran in a temporary folder and
  removed everything when it ended, so `poisson up`, the dashboard and `poisson mcp install` had
  nothing to act on afterwards. The command says where the folder is, what to run in it next, and
  that deleting the folder removes it. It is still $0: recorded replies, no key read, and each
  run asks for a `y` first. Run again, it goes on from where the folder is: a baseline already
  recorded is kept, and a demo that has been run through says so. A demo whose folder was
  deleted starts clean. A second copy in another folder is refused, naming the first.
  `poisson look --demo --work FOLDER` is the throwaway it was: everything inside `FOLDER`,
  removed at the end.
- **The demo's last lines no longer tell an installed lab to install itself.** The install line
  is printed only when the demo ran through `uvx`. Without a terminal, the line that says a
  person must type `y` now names the command to run: `poisson look --demo`.
- **`poisson` asks the first-run question again.** The chat's "try the demo, or set up this
  repo" question said what any other answer does, and is asked again each time `poisson` opens
  in a folder with no `poisson.toml`.
- **The MCP tools refuse in a second checkout of a system's repo.** A folder whose `poisson.toml`
  names a system that another folder already is, is not registered: `poisson up` said so, and the
  tools answered from the other folder's runs and made plans under its system. Now `verdict`,
  `where_runs_die`, `evidence`, `setup`, `plan`, `job`, `fix_check`, `pin` and `pins` refuse there
  (`not_here`, reason `name_taken`) with the line `poisson up` prints and what to do, and
  `systems` adds a line (`this_folder`) saying that this folder is none of the systems it lists. A
  system asked for by name is answered as before.
- **`poisson doctor` says the checkout name `poisson mcp install` says.** With no name recorded,
  both now say the repo `poisson.toml` puts the agent in, and that `--here NAME` records another.
  The doctor said "no repo name yet" straight after the install had named the checkout.
  `poisson doctor --json` is unchanged: `here` is the recorded name, or null.
- **The chat's banner names every tool the install brings.** It kept its own list of four and left
  out Graph. It now reads the list `poisson doctor` reads, so the two cannot differ. In a window
  too narrow for the line beside the fish, the line stands whole under it.
- **The chat says that the server it starts stays.** The line about the local server now says it
  keeps running after the chat closes, and that `poisson down` stops it. `poisson init` said so
  already.
- **`poisson doctor` in a folder with no `poisson.toml` offers two next steps**: `poisson look
  --demo`, which needs no setup, and `poisson init`. It named only the second.
- **`poisson doctor` says what it checked of each coding agent**: whether `poisson` is added to
  the agent's config in this folder (`claude-code: poisson added (.mcp.json)`, or `poisson not
  added here`). It said "not installed", which read as if the coding agent itself were missing.
  `poisson doctor --json` is unchanged.
- **The doctor's fix for Tasks' tokenizer is `poisson tasks doctor --fix --yes`**, which works
  however the lab was installed (`uv tool install` puts only `poisson` on PATH), and the line
  says that only `poisson tasks` needs the tokenizer.
- **A call with no output limit to a model with a large maximum output needs room for it
  under the cap.** A `gpt-5.2` call with no output limit is held at about $1.80 for its 128,000
  output tokens, and its request beside them, so a run of such calls under a smaller cap stops before the first call is sent, and
  says so with the figures. Set an output limit on the agent's calls, or a cap that holds one
  call's worst case above what the run is expected to spend.
- **Tested with newer releases of each tool**: poisson-graph 0.2.3 (was 0.1.2), poisson-prove
  0.7.3 (was 0.7.1), poisson-trace 0.5.2 (was 0.5.1), poisson-tasks 0.4.8 (was 0.4.6) and
  poisson-break 0.3.5 (was 0.3.4), and with mcp 2.4.0, openai 3.74.1, anthropic 2.23.0 and
  opentelemetry 1.46.2. Each is the newest release but two: poisson-trace 0.5.3 and poisson-break
  0.3.6 came out as this release was tested, so `poisson doctor` on a new install says those two
  are newer than this lab was tested with, which is not a failure.
- **A fix on a system that cannot be recorded is held back.** It no longer runs without recording:
  like every other plan, it says why and names the line.

### Added

- **The README lists every tool a coding agent gets**, one line each, under "What your coding
  agent can ask", and `poisson --help` and `poisson mcp install --help` name them. They named
  one of eleven.
- **`poisson pin verify` is in `poisson --help`**, has its own `--help`, and `pin` is in the
  list of commands printed for a word that is not one.
- **`poisson results preview NAME` and `poisson results format`.** The first prints the result
  record of one comparison, baseline or run, character for character as the local server builds
  it, and starts the server when it is down; nothing is sent. The second prints the record's
  format, every field, what it is and where it comes from, and what is never in it, and needs no
  server. `poisson --help`, `poisson results --help` and the README name both.

### Fixed

- **A live plan whose cap cannot hold one call of the agent's model says so before you approve it.**
  The gateway holds each call's worst case against the cap before sending it: its request, and the
  call's output limit, or for a call that names none the most its model can answer (about $1.85 for
  `gpt-5.2`, with room for a request). A plan under a cap below that is now not ready
  (`cap_under_hold`), and names the model, the output limit it counted (`output_limit`), what is
  held for one call (`held_usd`) and a cap the first call fits under (`fits_usd`). Before, the plan
  was ready and its job stopped before its first call. When the agent's calls name an output limit,
  the lab reads it from the system's finished conversations and counts one call at that limit; it
  counts the largest request those calls were held at, or 32 KiB where it has none. The plan counts
  the agent's model alone: a call of the simulated customer's model, a judge's, or another model the
  agent's code calls is held by the gateway as every call is, and a run whose cap cannot hold one
  stops before that call is sent and says which call it was (`refused_call`), but the plan does not
  yet say so before you approve it.
- **The step a plan held back for its cap names can be taken.** A plan over its cap, or under a cap
  that cannot hold one call, names `poisson approve NAME --cap <amount>`, and the command took no
  word after the plan's name. At a terminal, `poisson approve NAME --cap AMOUNT` now makes the plan
  again under that cap, shows it and asks its question; only a `y` starts it. Away from a terminal
  (a script, a coding agent's shell) the cap is not sent: a cap is raised by a person. When `poisson
  approve` walks a `poisson.toml` no person accepted, the plan made again holds the cap you accepted
  in the file, however TOML lets `[cap] usd` be written, not a cap the plan was first asked for: the
  command reads the file with the server's own reader. `poisson --help` names `--cap AMOUNT`.
- **The verdict counts the outcome your setup declares as its success, whatever its name.** The
  verdict, the statistics, an experiment's answer, the commit status and the check's summary read
  the outcome named `resolved`, and for a system with another name in `[outcomes] success` they
  read the first outcome Prove lists, which is `app_error`. A change that broke six of nine
  scenarios was reported as "0 of 9 scenarios got worse". They now read the outcome whose `kind`
  Prove gives as `success`. So do the seeds and conversations that `evidence`, `where_runs_die`,
  `/where` and `/pin` say resolved, the conversations kept in a check's result file, and the
  limits on the dashboard's pages. For a run on its own, which Prove gives no such document, the
  setup file is read. If a document declares no success, the answer says so and names the outcome
  it counts (an MCP answer's line whose `about` is `no_success`); `app_error` is never counted in
  its place.
- **A verdict no longer says "0 of 9 scenarios got worse" when another outcome got worse.** Prove's
  word covers every outcome it compared, and the count is of the success alone. When the success
  got no worse, the line with the 0 is left out of the verdict, the experiment and the commit
  status. The check's summary and the where answer say which outcome no scenario moved on, and
  the dashboard names the outcome beside a word that is not about the success. Where the success
  rose and a failure rose with it, it gives both: "safer, worse on `timeout`".
- **A scenario's page says when Trace was not asked, or gave no answer, and why.** Trace is asked
  about a side of a change only when a conversation of it ended in a failure, and to compare the
  two sides only at a hazard ratio you give. The page said nothing of the second, and for a side
  with no failures it said that the installed Trace prints no step counts, which was not the
  reason.
- **The README's "Removing it" says what each folder holds**, and names the ones it left out: the
  caches Prove and Trace keep, and `.poisson/` and `prove-runs/` in each repo you set up.
- **The team container's address keeps answering after one failed connection.** The gate and
  the edge (its relay and its outbound proxy) each stopped taking connections for good the first
  time taking one failed: when the container was out of file descriptors for a moment, or a
  connection was reset before it was taken. The team's address then answered nothing until the
  container was restarted. Each now waits a moment and takes the next connection.
- **The MCP `plan` tool names its own arguments, never a flag.** With no size it said "Give it
  in points with --detect", and with the old code unknown, "Name it with --base". A coding agent
  cannot pass a flag: the answers now name `max_mde` (a fraction written as text) and `base`, in
  the answer's lines, in `not_ready` and in the plan document the result carries. A pin plan
  with no scenario names `scenario` in `pin_of`. A next step that was a chat command with a flag
  is given as a call of the tool, or left to the person where the tool has no argument for it.
  The command line and the chat say what they said.
- **The README says both ways a run starts**: a `y` typed at a plan in a terminal, or Start on
  the plan's page in the dashboard. It said a typed `y` was the only one. It also says what the
  plain `poisson mcp install --for claude-code` writes: the coding agent's config file, and
  nothing else.
- **A live run of an agent that sends several calls at once, with no output limit, no longer
  stops "at its cap" after one call.** The gateway holds each call's worst case against the cap
  before the call is sent. A call that named no output limit held all that was left of the cap
  while it was out, so a second call sent meanwhile (an agent's guardrail calls beside its own,
  for example) was refused and the run ended as a cap stop, at any cap. Now such a call is held
  at its true worst case: its request as input plus the model's own maximum output tokens, at
  the row's dearest rates. Each row of the price table carries the model's maximum output
  (`max_output_tokens`), read from the provider's model page, with the page and the date
  (`max_output_source`, `max_output_as_of`). A
  model with no known maximum keeps the earlier hold. ([#25](https://github.com/poisson-labs/poisson-labs/issues/25))
- **A call that does not fit what is left of the cap waits for the run's calls in flight.**
  It is looked at again each time one of them has its answer, and is refused only when it still
  does not fit with none in flight, or after 300 seconds, the longest the gateway waits on a
  host for one answer. A waiting call sends nothing. The cap is still the hard stop: no call is
  sent that could take the run past it.
- **A stop that is not the cap being reached says so.** When a call is refused before it is sent
  while the tally is under the cap, the job's last line, `poisson approve`, the chat and the MCP
  `job` tool say which call it was, its model, what was held for it and what was left, and what to
  set: an output limit on that call, or a higher cap. The job carries the same as `refused_call`
  (`namespace`, `model`, `output_limit`, `max_output_tokens`, `held_usd`, `left_usd`, `waited`), and
  in Python a gateway's `Session.refused_call`. "Stopped at its cap" is said only when the tally
  reached the cap.
- **A smoke whose conversations all ended in the system's own error ends `failed`, not `done`.**
  Its `failed` reason is `all_errored`. Its last line says how many conversations errored and,
  where a model host refused the request (HTTP 400, 404 or 422), the host's own message, and that
  a refused call is not billed. A baseline in that state stays done and says the same on its last
  line. In Python, a gateway's `Session.rejected` lists the first eight such refusals
  (`namespace`, `model`, `status`, `message`).
- **A demo folder with an edit of your own runs live when its key is found.** The plan of
  such a folder said to set a key for the system's model and run it live, and stayed not ready
  with the key set. Now, with every key the run needs found, a smoke, a baseline or a
  comparison of the edited tree is planned as on any system: live, with its hosts and keys
  listed, capped, and started only by a person. A comparison says when the baseline it pairs
  with ran on the demo's recorded replies. With no key the plan says what it said before. The
  unedited demo and its planted change still replay at $0 and look for no key, and a plan made
  on recorded replies never runs live. ([#17](https://github.com/poisson-labs/poisson-labs/issues/17))
- **A fix check on the demo says the demo cannot show one.** The demo's planted change is not
  committed, so there is no commit for the old code; the plan now says that, in place of asking
  for `--base`.
- **`poisson pin verify` runs the code before with your folder's `poisson.toml`.** The file is laid
  beside the exported code, as when the pin was recorded, so a pin whose old commit holds no setup
  file (one never committed) is run on that commit. A code before that still cannot be run is
  reported as `code before could not run`, with exit 1, and `before.holds` null; `tells them apart`
  is only for a code before that ran and did not hold. In Python,
  `PinnedConversationError.could_not_run` is true when the conversation could not be run to its end
  (no replayer, or a run that did not end), and false when it ran and did not hold, and when the
  pin's own files are missing or changed.
- **A pin plan that names a production case says the feature is not available yet.** While
  production reads are switched off it answers `not_in_this_version`, as the production calls do.
- **The team image with the real tools builds from the repository.** `python
  team/image/make_image.py --out FOLDER` builds it for the Docker engine's CPU type and downloads
  its own folder of wheels. The build puts Prove and each of its requirements in the image's
  wheelhouse, so a system's environment is built on the server with no network.
- **The team container's README says what a first deploy needs**: how to get an image (none is
  published; the build line), what a checkout must be, where a key goes, how the hosts list is
  changed, where the made certificate is and how to compare its fingerprint, and how the setup
  file is accepted on a server.
- **Deploy's defaults and words.** A container's id is no longer offered as the team's name and
  address, the certificate's file is named beside its fingerprint, and on a team's dashboard a
  plan held back for a key says where a key goes on a server.

## 0.1.1 — 2026-12-14

A small release for poisson-prove 0.7.2. The lab accepts any Prove from 0.6.0 on, so with 0.1.0
a new install would take Prove 0.7.2 once it is out and could say "every scenario moved" of a
run where one scenario did not move. 0.1.1 reads Prove 0.7.2's new count and says what
happened; it reads Prove 0.7.1 and older as before. Upgrade the lab before or together with
Prove: `pip install --upgrade poisson-labs`, or `uv tool upgrade poisson-labs`.

Tested with: poisson-graph 0.1.2, poisson-prove 0.7.1, poisson-trace 0.5.1, poisson-tasks
0.4.6, poisson-break 0.3.4, poisson-labs-demo 0.1.0, mcp 2.3.0, Python 3.11 to 3.13.

### Fixed

- **A run with an unchanged scenario that has no detection limit no longer reads as "every
  scenario moved".** From poisson-prove 0.7.2, a comparison's `max_mde_unchanged` is also null
  when a scenario that showed no significant change has no detection limit in either direction
  (too few conversations to flag a change, for example), and the new `n_unchanged_without_limit`
  counts those scenarios. The lab read every null as "every scenario moved", so with Prove 0.7.2
  installed it would have said that of a run where one scenario did not move and could not be
  measured. Now the verdict, `where` for the whole run, an experiment's answer, the pull request
  check's status and summary, and the MCP `job` tool's finding say that the scenario showed no
  significant change but has no detection limit, name it (the first, when there are several), and
  state no limit. A count of 0, or a Prove that prints no count (0.7.1 and older), reads as
  before.

### Changed

- **Tested with poisson-trace 0.5.1** (was 0.5.0), its newest release, so `poisson doctor` on a
  new install no longer says Trace is newer than this lab was tested with.

## 0.1.0 — 2026-12-13

The first final release of the lab. Poisson Labs measures a change to an AI agent before it
ships: it maps the agent's system, says which scenarios a change can reach, and runs the same
conversations before and after the change to say whether the agent got better or worse.
`poisson-labs` is the lab you run on your own machine: one install, one command, `poisson`,
and the five Poisson tools behind it.

0.1.0 holds everything 0.1.0a1 held, listed under that heading below, with one fix. It is a
final release, so a plain `pip install poisson-labs` installs it and no install line needs
`--pre`; every install command the lab prints drops `--pre` with it. Until 1.0 a new minor
version may change commands, output and file layouts. Upgrading from 0.1.0a1 keeps the
coding-agent configs and the record of a checkout it wrote.

Tested with: poisson-graph 0.1.2, poisson-prove 0.7.1, poisson-trace 0.5.0, poisson-tasks
0.4.6, poisson-break 0.3.4, poisson-labs-demo 0.1.0, mcp 2.3.0, Python 3.11 to 3.13.

### Fixed

- **`poisson down` no longer loses a server that is slow to answer.** When the local server
  did not answer within one second (busy with a job, or on a loaded machine), `poisson down`
  said it was not running and removed its address file, leaving the server and its job running
  where no later `poisson down` or `poisson up` could find them. `poisson up` did the same
  before trying to start a second server on the taken port. Now only a port where nothing
  listens counts as a stopped server. A server that takes the call and does not answer within
  five seconds is left as it is, its address file kept, and the command says it did not answer
  in time: run it again in a moment, or `poisson doctor` to see the server's state.

## 0.1.0a1 — pre-release

The first pre-release of the lab. Poisson Labs measures a change to an AI agent before it ships:
it maps the agent's system, says which scenarios a change can reach, and runs the same
conversations before and after the change to say whether the agent got better or worse.
`poisson-labs` is the lab you run on your own machine: one install, one command, `poisson`.

Commands, output and file layouts may still change before 0.1.0. Install it with
`pip install poisson-labs==0.1.0a1`, or `pip install --pre poisson-labs`.

Tested with: poisson-graph 0.1.2, poisson-prove 0.7.1, poisson-trace 0.5.0, poisson-tasks
0.4.6, poisson-break 0.3.4, poisson-labs-demo 0.1.0, mcp 2.3.0, Python 3.11 to 3.13.

### Added

- **One install brings the tools.** `pip install poisson-labs` brings the five Poisson tools,
  each at a lowest version with no upper bound, and the keyless demo's recorded run at one exact
  version: Prove (whether a change made the agent better or worse, with the statistics), Trace
  (where two recorded runs first differ), Tasks (the scenarios an agent is measured on), Break
  (what breaks an agent, and how badly) and Graph (the system map). `poisson prove …`,
  `poisson trace …` and the rest reach each tool with its own output and exit code.
- **`poisson doctor`** says what is installed and whether the folder is ready, with a line for
  each tool and the demo, and prints the one command that mends what is missing. On Python 3.14
  the install leaves Trace and Tasks out, and the doctor says so.
- **A first run with no key.** `poisson look --demo` lays a small made-up airline support agent,
  with its model replies recorded, in a folder of its own, and runs a baseline and a comparison
  with a planted change, each only after you type `y`. It costs $0 and prints Prove's verdict
  with the smallest change the run could have caught.
- **`poisson look`** reads one of your own repos through a throwaway copy and prints its system
  map, what is downstream of your last change, and a dry-run plan. It writes nothing in the repo.
- **`poisson init` and `poisson setup`.** `init` proposes a `poisson.toml`, the setup file that
  describes your agent's system, and writes it once you accept it; `setup` shows the one behind
  a repo and writes what you accept.
- **The `downstream` tool for coding agents.** `poisson mcp` serves it over MCP, and
  `poisson mcp install --for claude-code | codex | cursor | generic` adds it to a coding agent
  for the repo. Asked what a change can reach, the coding agent answers from the system map:
  the parts a change can reach, the scenarios that pass through them, and what is not known.
  It runs nothing, spends nothing and opens no connection.
- **The local server and its dashboard.** `poisson up` starts the lab's server on this machine
  and prints a link to its dashboard; `poisson down` stops it. `poisson` alone opens
  the chat in your terminal.
- **Runs start only on a typed `y`.** Every run is a plan first, with its estimated cost, and
  starts only when you type `y` at it in your own terminal (`poisson approve NAME`); nothing in
  the lab starts one on a flag. A run of your own agent calls the model API you set up, with
  your key.
- **A pull request check on your own runner.** `poisson github setup` writes the repo's
  workflow file once you have read it and typed `y`; `poisson github run` is its one step; and
  `poisson open` opens a check's result file on this machine.
- **The open harness** (`poisson_labs.harness`) runs one conversation of your own agent on a
  scenario, with a simulated customer, through the lab's gateway, and decides its outcome by the
  setup's rules. Metric adapters for DeepEval and Ragas come with the `deepeval` and `ragas`
  extras.
- **Answers worded by a model** of your choice, with OpenAI's API in the plain install and
  Anthropic's API behind the `anthropic` extra.

## 0.0.1 — 2026-09-21

A placeholder that holds the name on PyPI. It has no `poisson` command.
