"""The fixed text of F10, held character for character (setup's lines and workflow file, the
status lines, the summary's fixed lines, the refusals and the reader's lines), and what a status
line must read for a comparison.

Nothing here imports `poisson_labs`: the lines are the tests' own, and share no code with the
code under test. Every name and number used as an example is made up.
"""

from __future__ import annotations

import re
from decimal import ROUND_CEILING, Decimal
from typing import Any, Mapping

#: GitHub's four states of a commit status, as GitHub's documentation gives them.
STATES = ("error", "failure", "pending", "success")
#: The lab's own bound on a status description (GitHub documents no number).
LIMIT = 140
#: A scenario name longer than this never enters the bracket.
BRACKET_NAME_LIMIT = 40
VERDICT_WORDS = ("worse", "safer", "trade", "no significant change", "too small to tell", "higher", "lower", "mixed")
KINDED = ("worse", "safer", "trade", "no significant change", "too small to tell")

# --- the lines of a refusal and of the reader -----------------------------------------------------

NOT_A_RUN = "This command runs inside the Poisson workflow on your runner."
WRONG_COMMIT = "The checkout is not the pull request's head commit with nothing else in it, so it was not simulated."
NO_LOG_SENTENCE = "did not finish: the job's last log line is in the run's summary."
READER = {
    "newer": "This result file is from a newer version of the lab.",
    "outside": "This result file names a path outside itself, so it was not opened.",
    "mismatch": "This result file does not match its own list of files, so it was not opened.",
    "too_large": "This result file is too large to open.",
}

# --- the lab's own lines. reason -> (state, line) ------------------------------------------------

BASELINE_COMMAND = "gh workflow run poisson.yml -f run=baseline"
NOTES: dict[str, tuple[str, str]] = {
    "starting": ("pending", "checking what this pull request reaches"),
    "running": ("pending", "simulating {N conversations} of {k scenarios}, capped at ${cap}"),
    "no_baseline": ("pending", "not ready: no baseline on this branch. Run: " + BASELINE_COMMAND),
    "baseline_not_on_branch": ("pending", "not ready: the baseline ran on a commit this branch does not hold. Run: " + BASELINE_COMMAND),
    "stopped_cap": ("pending", "stopped at the cap after {k} of {N conversations}, ${spent} of ${cap}. There is no verdict."),
    "no_estimate": ("pending", "not run: this check has no cost estimate, so it cannot be held to the cap. Nothing was spent."),
    "over_cap": ("pending", "not run: estimated at ${estimate}, over the ${cap} cap in poisson.yml. Nothing was spent."),
    "over_month_cap": ("pending", "not run: over this month's cap in poisson.yml. Nothing was spent."),
    "fork": ("pending", "not run: a pull request from a fork runs only when a maintainer starts it."),
    "setup_changed": ("pending", "not run: this pull request edits poisson.toml or a scenario file, so before and after would differ."),
    "not_paired": ("pending", "no verdict: before and after were not the same conversations."),
    "no_key": ("pending", "not ready: the runner has no {VARIABLE}."),
    "not_on_base": ("pending", "not run: poisson.yml is not on the base branch yet. Nothing was spent."),
    "settings_not_read": ("pending", "not run: the caps in the base branch's poisson.yml could not be read. Nothing was spent."),
    "hosted_runner": ("pending", "not run: Poisson runs on your own runner, never on a GitHub-hosted one."),
    "superseded": ("pending", "stopped: a newer commit of this pull request is being checked."),
    "stopped": ("pending", "stopped. {k} of {N conversations} finished and are kept. There is no verdict."),
    "reaches_none": ("success", "not run: this pull request reaches no scenario on the system map. Nothing was spent."),
}
#: The closed list of reasons: the eighteen above and `wrong_commit`, whose sentence is its own.
REASONS = (*NOTES, "wrong_commit")
BASELINE_RUNNING = "simulating a baseline: {N conversations}, capped at ${cap}"
BASELINE_DONE = "{system} resolved {a} of {b} conversations."
DID_NOT_FINISH = "did not finish: "

# --- the fixed lines of the summary ---------------------------------------------------------------

SAME_CONVERSATIONS = "The same {n} conversations, by scenario and seed, before and after."
BASELINE_BEHIND = "The baseline ran {n commits} before this pull request's base: what changed in them is counted here too."
ALSO_EDITS = ("This pull request also edits poisson.yml. The check ran under the base branch's copy; "
              "the edit takes effect once it is on the base branch.")
REST_IN_FILE = "The rest is in the result file."
STARTED_BY = "Started by the Poisson workflow"
BY_HAND = "a person started it by hand"
OPEN_IT = "poisson open poisson-result.zip"
SUMMARY_LIMIT = 900_000
PARTS = ("### 1. What changed", "### 2. What was simulated", "### 3. What it found", "### 4. What held the same")

# --- setup ---------------------------------------------------------------------------------------

WRITE_IT = "Write it? [y/N]"
ALREADY = "already set up"
WORKFLOW_PATH = ".github/workflows/poisson.yml"
BRANCH_RULE = "Whether a red status stops a merge is your repo's branch rule. The status to name there is `poisson / {slug}`."
CAP_LINES = "One check or one baseline may spend at most ${cap}. All of them together at most ${month} a calendar month."
HOSTED_LABELS = ("ubuntu-latest", "windows-2022", "macos-14", "ubuntu-24.04", "windows-latest", "macos-latest")
SETTINGS = ("POISSON_SYSTEMS", "POISSON_CAP_USD", "POISSON_MONTH_CAP_USD", "POISSON_BASELINE_ON_PUSH", "POISSON_SCENARIOS",
            "POISSON_RESULT_TEXT")
SETTING_LINE = re.compile(r'^      (POISSON_[A-Z_]+): "([^"\n]*)"$', re.M)
USES_LINE = re.compile(r"^(\s+- uses: actions/(?:checkout|upload-artifact))@([0-9a-f]{40})  # v(\d+)$", re.M)
PERMISSIONS = {"contents": "read", "statuses": "write", "actions": "read", "pull-requests": "read"}

#: The workflow file's template, to the byte. `@...@` are the answers; the two `uses:` lines are
#: compared with their commit SHA and version read by `USES_LINE`.
WORKFLOW = '''# Written by `poisson github setup` (poisson-labs @VERSION@).
# The numbers under env are yours: they are the most this workflow may spend.
# Poisson reads them from the base branch's copy of this file.
name: Poisson
on:
  pull_request:
    types: [opened, synchronize, reopened, ready_for_review]
  workflow_dispatch:
    inputs:
      run: {description: "check or baseline", type: choice, options: [check, baseline], default: check}
      pr: {description: "pull request number, for a check", type: string, required: false}
permissions:
  contents: read
  statuses: write
  actions: read
  pull-requests: read
concurrency:
  group: poisson-${{ github.event.pull_request.number || github.event.inputs.pr || github.ref }}
  cancel-in-progress: ${{ github.event_name == 'pull_request' }}
jobs:
  simulate:
    if: github.event.pull_request.draft != true
    runs-on: [@LABELS@]
    timeout-minutes: 120
    env:
      POISSON_SYSTEMS: "@SYSTEMS@"
      POISSON_CAP_USD: "@CAP@"
      POISSON_MONTH_CAP_USD: "@MONTH@"
      POISSON_BASELINE_ON_PUSH: "@PUSH@"
      POISSON_SCENARIOS: "all"
      POISSON_RESULT_TEXT: "no"
    steps:
      - uses: actions/checkout@<SHA>  # v<N>
        with:
          ref: ${{ github.event.pull_request.head.sha || (github.event.inputs.pr && format('refs/pull/{0}/head', github.event.inputs.pr)) || github.sha }}
          fetch-depth: 0
          persist-credentials: false
      - run: poisson github run
        env:
          GITHUB_TOKEN: ${{ github.token }}
      - uses: actions/upload-artifact@<SHA>  # v<N>
        if: always()
        with:
          name: poisson-result
          path: ${{ runner.temp }}/poisson-result/
          if-no-files-found: ignore
'''


def workflow(*, version: str, labels: str = "self-hosted, poisson", systems: str = ".", cap: str = "2.00", month: str = "40.00",
             push: bool = False) -> str:
    """The workflow file for these answers, without the `push:` line and without any secret's line:
    where those two go inside `on:` and the run step's `env` is not fixed, so a
    test takes them out of what setup wrote (`plain_workflow`) and holds them by parsing."""
    text = WORKFLOW
    for key, value in (("VERSION", version), ("LABELS", labels), ("SYSTEMS", systems), ("CAP", cap), ("MONTH", month),
                       ("PUSH", "yes" if push else "no")):
        text = text.replace(f"@{key}@", value)
    return text


PUSH_LINE = re.compile(r"^  push: \{branches: \[([^\]\n]+)\]\}\n", re.M)
SECRET_LINE = re.compile(r"^          ([A-Za-z_][A-Za-z0-9_]*): \$\{\{ secrets\.([A-Za-z_][A-Za-z0-9_]*) \}\}\n", re.M)


def plain_workflow(written: str) -> str:
    """What setup wrote, with its two `uses:` pins read as `<SHA>` and `<N>`, and the `push:` line
    and the secrets' lines taken out."""
    text = USES_LINE.sub(lambda m: f"{m.group(1)}@<SHA>  # v<N>", written)
    return SECRET_LINE.sub("", PUSH_LINE.sub("", text))


def settings_of(text: str) -> dict[str, list[str]]:
    """The six settings read back by `SETTING_LINE`'s shape, each with every value found."""
    found: dict[str, list[str]] = {}
    for name, value in SETTING_LINE.findall(text):
        found.setdefault(name, []).append(value)
    return found


# --- F5's forbidden words, and `fixed` (PR.40) ---------------------------------------------------

#: F5's forbidden words, and `fixed`. `safer` is Prove's word and is in none of them: the
#: lint matches whole words.
FORBIDDEN = ("episode", "episodes", "node", "nodes", "the graph", "passed", "failed",
             "ship", "block", "safe", "unsafe", "pass", "should", "must", "recommend", "revert", "roll back", "merge", "deploy",
             "chance", "random", "luck", "noise", "fluke", "fixed")


def forbidden_in(text: str, *, but: tuple[str, ...] = ()) -> list[str]:
    """Each forbidden word found in the text as a whole word, lower case."""
    low = text.lower()
    return [word for word in FORBIDDEN if word not in but and re.search(rf"(?<![A-Za-z0-9_]){re.escape(word)}(?![A-Za-z0-9_])", low)]


def verdict_words_in(text: str) -> list[str]:
    low = text.lower()
    return [word for word in VERDICT_WORDS if re.search(rf"(?<![A-Za-z0-9_]){re.escape(word)}(?![A-Za-z0-9_])", low)]


# --- counts and money, as F5 prints them ---------------------------------------------------------

def things(n: int, one: str, many: str | None = None) -> str:
    return f"{n:,} {one if n == 1 else (many or one + 's')}"


def money(value: str) -> str:
    """A money string of the contract, as a fixed line prints it: `$2.00`."""
    return f"${value}"


def points_up(fraction: Any) -> str:
    """F5's limit: as points, one decimal, rounded up. `0.1684` is `16.9`."""
    return f"{(Decimal(str(fraction)) * 100).quantize(Decimal('0.1'), rounding=ROUND_CEILING):.1f}"


def note(reason: str, **slots: Any) -> str:
    """The lab's own line for a reason, its slots filled: `conversations`, `scenarios`, `done`,
    `cap`, `spent`, `estimate`, `left`, `month_cap`, `variable`."""
    line = NOTES[reason][1]
    fill = {
        "{N conversations}": lambda: things(slots["conversations"], "conversation"),
        "{k scenarios}": lambda: things(slots["scenarios"], "scenario"),
        "{k}": lambda: f"{slots['done']:,}",
        "${cap}": lambda: money(slots["cap"]), "${spent}": lambda: money(slots["spent"]),
        "${estimate}": lambda: money(slots["estimate"]), "${left}": lambda: money(slots["left"]),
        "${month_cap}": lambda: money(slots["month_cap"]), "{VARIABLE}": lambda: slots["variable"],
    }
    for slot, value in fill.items():
        if slot in line:
            line = line.replace(slot, value())
    return line


def not_seen_days(first: str, last: str) -> str:
    return last if first == last else f"{first} to {last}"


def none_seen(conversations: int, first: str, last: str) -> str:
    """The status of a check that ran nothing because recorded runs showed no scenario reaching
    the pull request: of how many conversations, and of which days."""
    return (f"not run: no scenario was seen to reach this pull request, in {things(conversations, 'conversation')}, "
            f"{not_seen_days(first, last)}. Nothing was spent.")


def left_out(scenarios: int, conversations: int, first: str, last: str) -> str:
    """The summary's line above its table of the scenarios not run."""
    one = scenarios == 1
    return (f"{things(scenarios, 'scenario')} {'is' if one else 'are'} left out, by this workflow's setting. {'It was' if one else 'They were'} "
            f"not seen to reach this pull request, in {things(conversations, 'conversation')} recorded {not_seen_days(first, last)}. "
            "Those runs may be of older code.")


# --- the status line for a comparison -------------------------------------------------------------

def panel_of(prove: Mapping[str, Any]) -> tuple[str, Mapping[str, Any]]:
    """The event the comparison is about and Prove's figures for it: `resolved`, or
    the first event Prove's document holds."""
    by_event = prove["by_event"]
    event = "resolved" if "resolved" in by_event else next(iter(by_event))
    return event, by_event[event]


#: The two words whose line holds the run's limit. Under the others something moved, and the limit
#: is in the summary.
SAYS_ITS_LIMIT = ("no significant change", "too small to tell")


def status_lines(comparison: Mapping[str, Any], *, not_run: int = 0) -> tuple[str, str]:
    """The status line for a comparison, twice: with the bracketed scenario and without it. The
    status is the first when it fits 140 characters and the scenario's name is at most 40;
    otherwise the second, and nothing else is ever cut. The limit is in the line of the two words
    of `SAYS_ITS_LIMIT` alone, and in none where there is no limit to state."""
    word = comparison["verdict"]
    event, p = panel_of(comparison["prove"])
    # Prove's `kind` says whether the event is a failure or a success; with none, `n_safer` and
    # `n_worse` are null and the counts are `n_higher` and `n_lower`.
    n = sum(p[key] for key in (("n_safer", "n_worse", "n_unchanged") if p.get("kind") is not None else ("n_higher", "n_lower", "n_unchanged")))
    limit = p.get("max_mde_unchanged")
    tail = f"; catches {points_up(limit)} pts 4 times in 5" if limit is not None and word in SAYS_ITS_LIMIT else ""
    first = next((c for c in p["cells"] if c.get("verdict") not in (None, "unchanged")), None)
    moved = None if first is None else f"{first['config']['scenario']} {first['events_a']} → {first['events_b']} of {first['n_b']}"

    def line(bracket: str | None) -> str:
        b = f" ({bracket})" if bracket else ""
        if word == "worse":
            out = f"worse: {p['n_worse']} of {n} scenarios{b}{tail}"
        elif word == "safer":
            out = f"safer: {p['n_safer']} of {n} scenarios{b}{tail}"
        elif word == "trade":
            out = f"trade: {p['n_worse']} worse and {p['n_safer']} safer of {n} scenarios{tail}"
        elif word in SAYS_ITS_LIMIT:
            out = f"{word}: {n} scenarios{tail}"
        elif word == "higher":
            out = f"higher: {event} rate in {p['n_higher']} of {n} scenarios{b}{tail}"
        elif word == "lower":
            out = f"lower: {event} rate in {p['n_lower']} of {n} scenarios{b}{tail}"
        else:
            out = f"mixed: {event} rate higher in {p['n_higher']} and lower in {p['n_lower']} of {n} scenarios{tail}"
        return out + (f"; {not_run} not run" if not_run else "")

    long = line(moved if moved and len(first["config"]["scenario"]) <= BRACKET_NAME_LIMIT else None)
    return long, line(None)


def status_line(comparison: Mapping[str, Any], *, not_run: int = 0) -> str:
    long, short = status_lines(comparison, not_run=not_run)
    return long if len(long) <= LIMIT else short
