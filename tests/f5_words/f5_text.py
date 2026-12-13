"""The words layer's fixed text, held as a fixture.

Every string here is written out by hand, with Markdown's code marks taken off. It shares no code
with any build, and nothing here imports `poisson_labs`. A disagreement between this file and
the build is a defect to raise.
"""

from __future__ import annotations

# --- The downstream answer and the kinds of answer ------------------------------------------------

TOOL = "poisson-graph"
ROW_CAP = 8
ROW_LABELS = ("changed", "reaches", "scenarios", "not on map", "unmatched")
OUTCOME_WORDS = {"reached": "reached", "not_seen": "not seen", "unknown": "not known"}
#: The kinds of answer.
KINDS = (
    "downstream", "verdict", "baseline", "where", "stats", "plan",
    "running", "stopped", "failed", "refusal", "cloud", "lab",
)  # fmt: skip
ANSWER_FIELDS = ("kind", "word", "label", "lines", "rows", "next", "open", "more", "ran", "allowed")
#: The four fields of `Allowed`, as the chat's stand-in has them.
ALLOWED_FIELDS = ("numbers", "verdict_words", "bounds", "names")
#: The classes a number is entered in the allowed set with.
CLASSES = ("count", "points", "percent", "money", "q", "seed", "step")
#: F7's lines that mean "this is not the whole answer".
NOT_WHOLE = (
    "repo_not_described",
    "unplaced",
    "not_looked_at_not_known",
    "not_looked_at_not_a_checkout",
    "not_looked_at_other_repo",
)

# --- The lab's own lines --------------------------------------------------------------------------

NO_MODEL = "I have no model to read that with. Closest command: {command}. Add one with /model."
DOWNLOADING = "The model is still downloading ({pct}% of {size}). Closest command: {command}."
NO_ROUTE = "I could not match that to a command. Closest command: {command}."
NEWER_VERSION = "This result was written in a format this version does not read. Upgrade poisson-labs."
FOLDER_FOUND = "this folder  {folder} · poisson.toml found, system {system}"
FOLDER_NONE = "this folder  {folder} · no poisson.toml here"
WORDED_BY = "worded by {model} {where} · {whose}"
WHOSE = {
    "downstream": "the sentences and counts above are poisson-graph's and the lab's",
    "verdict": "the verdict, counts and limit are Prove's",
    "where": "the counts are Trace's",
    "plan": "the figures are Prove's",
}
COST_PRICED = "{cost} for this question · {provider}'s prices of {date}"
COST_NOT_KNOWN = "{tokens_in} in, {tokens_out} out tokens · price not known for this model"
GUARD_NOTE = "the model's sentence was left out: {reason}."
FIRST_RUN = "Poisson tells you whether a change made your system better or worse, and how sure the measurement is."

#: The words `lab_line` takes for `about`, and each line's fields. They match the chat's stand-in
#: (`tests/f4_chat/f4_words.py`), which takes each of these words.
LAB_LINES = {
    "no_model": ("command",),
    "downloading": ("pct", "size", "command"),
    "no_route": ("command",),
    "newer_version": (),
    "folder": ("folder", "system"),
    "worded_by": ("model", "where", "kind"),
    "cost": ("cost", "provider", "date", "tokens_in", "tokens_out"),
    "guard_note": ("reason",),
    "first_run": (),
}

# --- The glossary ---------------------------------------------------------------------------------

GLOSSARY = (
    ("system", "the whole thing under test: what one poisson.toml describes", '"the agent" for the whole'),
    (
        "part",
        "one thing on the system map: an agent, a tool, a service, a prompt, a model, and the other kinds",
        '"node"',
    ),
    ("agent", "one kind of part: one agent inside the system", "the whole system"),
    ("scenario", "one kind of customer request, from the scenario files", ""),
    (
        "simulate",
        "what a run does: it simulates conversations with a simulated customer",
        '"run the agent", "an episode"',
    ),
    (
        "conversation",
        'one simulated conversation: one scenario, one seed, named by its seed ("seed 03")',
        '"episode", "run" for one conversation',
    ),
    (
        "run",
        "one batch of simulated conversations: a baseline run, a comparison run, or one conversation at setup",
        "one conversation",
    ),
    ("baseline", "the run every change is measured against", ""),
    ("change", 'one edit and its verdict, numbered on this machine ("#3")', '"comparison" as a page\'s name'),
    ("resolved, not resolved", "a conversation's outcome", '"passed", "failed" as outcomes'),
    ("started by", "who or what started a run and how", ""),
    ("the dashboard, the system map", "the local web pages; the System map tab", '"the graph"'),
)

# --- The first level's teaching notes -------------------------------------------------------------
# key: (a listing number, the note). The lab lists the notes numbered 4 or below, and the
# `conversation` note, which the first run's plan shows. `downstream` is the chat's stand-in's.

LEARN = {
    "downstream": (
        2,
        "Downstream reads the system map in poisson.toml and follows what a change can reach: parts, "
        "then scenarios. It runs nothing. A scenario is reached, not seen in recorded runs, or not "
        "known, and not known is never the same as none.",
    ),
    "verdict": (
        4,
        "A change is measured by simulating the same scenarios on the same seeds as the baseline and "
        "comparing them scenario by scenario. The verdict word is Prove's. The last line says the "
        "smallest change this run could have seen; anything smaller would not have shown.",
    ),
    "where": (
        4,
        "Where runs die follows the conversations that did not resolve and finds the step most of "
        "them ended at. Trace says what it cannot see, such as a step that was never recorded.",
    ),
    "conversation": (
        6,
        "A conversation is a simulated customer talking to your system, start to finish. It is "
        "named by its seed, so the same seed replays the same customer. A run is a batch of "
        "conversations.",
    ),
    "baseline": (
        6,
        "A baseline simulates every scenario many times on your code as it is now. Every later "
        "change is measured against it, conversation by conversation, on the same seeds.",
    ),
}
STAGE = 2

# --- Words no line may hold -----------------------------------------------------------------------

NEVER_COLUMN = ("episode", "episodes", "node", "nodes", "the graph", "passed", "failed")
COMMANDS_AND_JUDGEMENTS = (
    "ship", "block", "safe", "unsafe", "pass", "should", "must", "recommend", "revert", "roll back",
    "merge", "deploy",
)  # fmt: skip
CHANCE = ("chance", "random", "luck", "noise", "fluke")
FORBIDDEN = frozenset(NEVER_COLUMN + COMMANDS_AND_JUDGEMENTS + CHANCE)
#: The glossary's "never" column, where a phrase can be looked for in a line. `"the agent" for the
#: whole`, `"run" for one conversation` and `"comparison" as a page's name` name a use of a word
#: the lab does use, so no search of a line can hold them.
NEVER_PHRASES = ("run the agent", "an episode")

# --- How sure -------------------------------------------------------------------------------------

HOW_SURE = ((0.001, "very sure"), (0.01, "sure"), (0.05, "fairly sure"))

# --- What a sentence is broken into ---------------------------------------------------------------

NUMBER_WORDS = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
    "sixteen seventeen eighteen nineteen twenty thirty forty fifty sixty seventy eighty ninety "
    "hundred thousand half twice double dozen"
).split()
ORDINALS = "first second third fourth fifth sixth seventh eighth ninth tenth".split()
VERDICT_WORDS = (
    "worse", "safer", "trade", "no significant change", "too small to tell", "higher", "lower",
    "mixed", "unchanged", "very sure", "sure", "fairly sure", "resolved", "not resolved", "reached",
    "not seen", "not known", "unknown",
)  # fmt: skip
BOUND_PHRASES = (
    "smaller than", "larger than", "greater than", "less than", "fewer than", "more than", "under",
    "over", "below", "above", "at least", "at most", "up to", "within",
)  # fmt: skip
#: The directions a bound of each kind may be said with.
DIRECTIONS = {"limit": ("smaller than", "under", "below", "less than"), "cap": ("at most", "up to")}
APPROXIMATIONS = (
    "about", "around", "roughly", "approximately", "nearly", "almost", "close to", "some", "~",
    "just over", "just under",
)  # fmt: skip
QUANTIFIERS = (
    "all", "every", "none", "no", "both", "most", "many", "few", "several", "majority", "minority",
    "half of", "entire", "whole",
)  # fmt: skip
JUDGEMENT_WORDS = (
    "better", "improved", "improvement", "regressed", "regression", "degraded", "broke", "broken",
    "fixed", "likely", "probably", "confident", "confidence", "certain", "definitely", "proves",
    "proof", "guarantee", "significant",
)  # fmt: skip

# --- What the guard gives back --------------------------------------------------------------------

REASONS = {
    1: "it was not one or two plain sentences",
    2: "it held a number the tool did not give",
    3: "it held a verdict word the tool did not give",
    4: "it held a bound the tool did not give",
    5: "it approximated a number",
    6: "it said all, none, most or the like",
    7: "it held a name the tool did not give",
    8: "it used a word the lab does not use",
}
SENTENCE_CAP = 240
