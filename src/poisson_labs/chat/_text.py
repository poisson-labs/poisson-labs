"""The chat's own fixed text, and the cleaning of text that came from elsewhere.

Every sentence about a result is the words layer's or a tool's. What is here is the chat's own:
the commands and their one lines, the table for the closest command, the keys, the banner's
cells, and the lines the loop itself says.
"""

from __future__ import annotations

import re
import unicodedata

# --- the commands always listed, in the menu's order ----------------------------------------------

#: Each listed command with its one line in the menu.
LISTED: tuple[tuple[str, str], ...] = (
    ("/downstream", "what a change can reach"),
    ("/model", "which model words the answers, and switching"),
    ("/learn", "the first level of teaching"),
    ("/doctor", "what is installed, and whether this folder is ready"),
    ("/help", "the commands and the keys"),
    ("/exit", "leave the chat"),
)
NAMES: tuple[str, ...] = tuple(name for name, _ in LISTED)
ONE_LINE: dict[str, str] = dict(LISTED)
#: The commands whose line goes on after the word, so completing one leaves a space to type in.
TAKES_MORE: frozenset[str] = frozenset({"/downstream", "/model", "/learn", "/verdict", "/where", "/stats", "/plan", "/fixcheck", "/cloud",
                                        "/pin", "/pins", "/production"})

# --- the three commands that read results. They are listed the moment the local server answers
#     their calls on this machine, and not before.

RESULTS: tuple[tuple[str, str], ...] = (
    ("/verdict", "did a change make it worse"),
    ("/where", "where conversations that did not resolve ended"),
    ("/stats", "the statistics behind the last verdict"),
)
VERDICT_FORMS: tuple[str, ...] = ("/verdict", "/verdict CHANGE", "/verdict EXPERIMENT")
WHERE_FORMS: tuple[str, ...] = (
    "/where",
    "/where SCENARIO",
    "/where [SCENARIO] --change CHANGE",
    "/where [SCENARIO] --run RUN",
    "/where [SCENARIO] [--change CHANGE] --hazard-ratio X",
)
STATS_FORMS: tuple[str, ...] = ("/stats", "/stats CHANGE")

# --- `/plan`. It reaches the local server as the three do, so it is listed with
#     them, the moment the server answers, and not before.

PLANS: tuple[tuple[str, str], ...] = (("/plan", "plan a run before anything spends"),)
#: `/setup`, the review of poisson.toml. Listed with `/plan`; a model never names it.
SETUPS: tuple[tuple[str, str], ...] = (("/setup", "review what poisson.toml is behind this repo"),)
#: `/keys`, the keys a run needs and where each was found, from the server's key report. Listed
#: with `/setup`; a model may name its bare form, and nothing a model writes reaches its hidden
#: question.
KEYS_LISTED: tuple[tuple[str, str], ...] = (("/keys", "which keys a run needs, and which were found"),)
#: A fix check's plan, and the command that reads one.
PLAN_FIX_FORM = "/plan fix [--from CHANGE|RUN] [--scenario NAME]… --detect POINTS [--base COMMIT] [--cap USD] [--old-size N]"
#: An experiment's plan: two sides compared with each other. ARM is `working-tree`, `ref:REF`,
#: `model:NAME` or `local:NAME`; one ARM is the working tree against it.
PLAN_EXPERIMENT_FORM = "/plan experiment ARM [vs ARM] --detect POINTS [--scenario NAME]… [--part NAME] [--cap USD]"
PLAN_FORMS: tuple[str, ...] = ("/plan smoke", "/plan baseline", "/plan baseline --replicates N", "/plan compare", "/plan compare --all",
                               "/plan compare --reached", PLAN_FIX_FORM, PLAN_EXPERIMENT_FORM,
                               "/plan pin …")
FIXES: tuple[tuple[str, str], ...] = (("/fixcheck", "did your change help where conversations did not resolve"),)
FIXCHECK_FORMS: tuple[str, ...] = ("/fixcheck", "/fixcheck NAME")
#: The pinned-test commands, listed with the result commands. `/production` is listed with them
#: only in a version that reads production traces (`production_listed`).
PINS: tuple[tuple[str, str], ...] = (("/pin", "make a pinned test from a recorded conversation"),
                                     ("/pins", "the pinned tests made on this machine"))
PRODUCTION: tuple[tuple[str, str], ...] = (("/production", "production conversations that did not resolve"),)
PIN_FORMS: tuple[str, ...] = ("/pin JOB|FIX [--scenario NAME --seed N] [--to DIR]",)
PINS_FORMS: tuple[str, ...] = ("/pins", "/pins NAME")
PLAN_PIN_FORMS: tuple[str, ...] = ("/plan pin RUN|CHANGE|FIX --scenario NAME --seed N [--cap USD]", "/plan pin --finding PATH",
                                   "/plan pin PIN", "/plan pin --production CASE --scenario NAME [--base COMMIT] [--cap USD]")
PRODUCTION_FORMS: tuple[str, ...] = ("/production", "/production READ [--all]", "/production read READER PATH… -- FLAGS…",
                                     "/production pick READ N [--keep-customer-text]", "/production show CASE")
NO_FIX_CHECK = "No fix check has been made on this system yet."
NO_FIX_CHECK_NEXT = "/plan fix --detect 20"
NO_FIX_CHECK_SIZE = "20 is the change it will be sized to see, in points: 20 more conversations in 100 that resolve."
WRONG_WHERE = "that is not a form of /where. type /help for its forms."
#: A refusal's first word, by the contract's error word.
REFUSAL_WORDS: dict[str, str] = {"not_found": "not found", "not_allowed": "not allowed"}
REFUSED = "refused"

DOWNSTREAM_FORMS: tuple[str, ...] = (
    "/downstream",
    "/downstream PATH",
    "/downstream --file PATH [PATH…]",
    "/downstream --part NAME [--kind KIND]",
    "/downstream --pr [BASE]",
)
LEARN_FORMS: tuple[str, ...] = ("/learn", "/learn off", "/learn on")
#: Each command a model may choose, with the forms it may use.
MAY_NAME: dict[str, tuple[str, ...]] = {
    "/downstream": DOWNSTREAM_FORMS,
    "/learn": ("/learn",),
    "/doctor": ("/doctor",),
    "/help": ("/help",),
}
# --- `/cloud`, the send setting of this repo. It is listed the moment the local server answers
#     its read of the send setting for this folder's system, and not before; a model may name its
#     bare form only, so only a typed `send on` or `send off` writes.

CLOUD: tuple[tuple[str, str], ...] = (("/cloud", "the send setting, this repo's"),)
CLOUD_FORMS: tuple[str, ...] = ("/cloud", "/cloud send on", "/cloud send off")
#: The three lines `/cloud` answers with. Where the commands of Poisson Cloud are not open, the third says
#: that this version sends nothing; where they are, it is the first of the four below that holds.
CLOUD_IS = "[cloud] send is {state} in poisson.toml"
CLOUD_NOT_SET = "[cloud] send is not set in poisson.toml"
CLOUD_NOW = "[cloud] send is now {state} in poisson.toml"
CLOUD_WHOSE = "this is this repo's setting, so it is your team's."
CLOUD_NOTHING_SENT = "this version sends nothing from this machine, whatever the setting reads."
CLOUD_NOT_SIGNED_IN = "not signed in, so nothing is sent. run poisson login in a terminal."
CLOUD_OFF = "nothing of this repo is sent from this machine: the setting is off."
CLOUD_NO_YES = "nothing of this repo is sent from this machine: you have not said yes here. /cloud send on"
CLOUD_SENDS = "this machine sends this repo's results to Poisson Cloud (team {team})."
_STAGE_2 = (LISTED, dict(MAY_NAME))
#: What a model may name once the local server answers: the three result commands, `/fixcheck`,
#: `/keys`, and `/plan` in its fix and experiment forms alone.
_RESULT_FORMS: dict[str, tuple[str, ...]] = {"/verdict": VERDICT_FORMS, "/where": WHERE_FORMS, "/stats": STATS_FORMS,
                                             "/plan": (PLAN_FIX_FORM, PLAN_EXPERIMENT_FORM), "/fixcheck": FIXCHECK_FORMS,
                                             "/keys": ("/keys",)}


#: Which of the later commands the local server answers for now.
_LISTED_NOW: dict[str, bool] = {"results": False, "cloud": False}


def list_results(listed: bool) -> None:
    """List the three result commands, after `/downstream`, or take them off the list. The menu,
    `/help`, the closest-command table and what a model may name all read the list as it is
    when they are asked."""
    _LISTED_NOW["results"] = listed
    _relist()


def list_cloud(listed: bool) -> None:
    """List `/cloud` once the local server answers its read for this folder's system, or take
    it off the list."""
    _LISTED_NOW["cloud"] = listed
    _relist()


def _relist() -> None:
    global LISTED, NAMES, ONE_LINE, MAY_NAME
    base, may_name = _STAGE_2
    results = (*RESULTS, *PLANS, *SETUPS, *KEYS_LISTED, *FIXES, *PINS, *(PRODUCTION if production_listed() else ())) if _LISTED_NOW["results"] else ()
    cloud = CLOUD if _LISTED_NOW["cloud"] else ()
    LISTED = (base[0], *results, *cloud, *base[1:])
    NAMES = tuple(name for name, _ in LISTED)
    ONE_LINE = dict(LISTED)
    MAY_NAME = {**may_name, **(_RESULT_FORMS if _LISTED_NOW["results"] else {}), **({"/cloud": ("/cloud",)} if cloud else {})}


def results_listed() -> bool:
    return RESULTS[0][0] in NAMES


def production_listed() -> bool:
    """Whether this version reads production traces: the lab's one switch."""
    from poisson_labs import _released

    return bool(_released.PRODUCTION_READS)

# --- a line that is no command --------------------------------------------------------------------

NO_SUCH = "no such command. type / for the commands."
#: The commands the lab's local server answers, listed or not. While none is running they are not
#: listed, and one that is typed says what to start: it is a command of this version all the same.
SERVED: tuple[str, ...] = tuple(name for name, _ in (*RESULTS, *PLANS, *SETUPS, *KEYS_LISTED, *FIXES, *PINS, *CLOUD))
NOT_RUNNING = "{word} needs the lab's local server, which is not running. run poisson up, then type it again."
#: `/production` is not a command of this version. It answers the line the server's production
#: paths and `poisson production` give (`server._production.NOT_YET`), and is not listed.
PRODUCTION_NOT_YET = "Reading production traces is not available yet."
_SHOWN = re.compile(r"/[a-z0-9-]{1,32}")


def no_command(word: str) -> str:
    """The line for a word that is no command. The word is repeated only when it is 1 to 32
    lowercase letters, digits or hyphens after its slash."""
    if word == "/production" and word not in NAMES:
        return PRODUCTION_NOT_YET
    if _SHOWN.fullmatch(word):
        return f'no command "{word}" in this version. type / for the commands.'
    return NO_SUCH


def takes(forms: tuple[str, ...]) -> str:
    """The line for a listed command typed in a form it does not have."""
    return "that is not one of its forms: " + " · ".join(forms)


def takes_nothing(command: str) -> str:
    return f"{command} takes nothing after it."


# --- the closest command without a model ----------------------------------------------------------

CLOSEST: tuple[tuple[tuple[str, ...], str], ...] = (
    (("downstream", "reach", "reaches", "affect", "affects", "touch", "touches", "depend", "depends", "impact"), "/downstream"),
    (("worse", "better", "verdict", "regress", "regressed", "change", "changed", "broke", "improve", "improved"), "/verdict"),
    (("die", "dies", "died", "fail", "fails", "failing", "end", "ended", "where", "step"), "/where"),
    (("run", "runs", "running", "baseline", "simulate", "compare", "plan", "cost"), "/plan"),
    (("setup", "set", "config", "toml", "behind"), "/setup"),
    (("map", "part", "parts", "graph"), "/map"),
    (("model", "ollama", "qwen", "api", "key"), "/model"),
    (("learn", "teach", "how", "what"), "/learn"),
)
_WORD = re.compile(r"[a-z0-9]+")


def closest(line: str) -> str:
    """The command the table above gives a line: the first row holding one of the line's whole
    lowercase words whose command is listed now, else `/help`."""
    held = set(_WORD.findall(line.lower()))
    for row, command in CLOSEST:
        if command in NAMES and held & set(row):
            return command
    return "/help"


# --- the keys, as `/help` names them --------------------------------------------------------------

KEYS: tuple[tuple[str, str], ...] = (
    ("Enter", "runs the line. on an empty line, runs the last answer's next step"),
    ("Tab", "completes the highlighted command"),
    ("Esc", "closes the menu, then clears the line. cancels a model call"),
    ("Ctrl-C", "clears the line. twice on an empty line, leaves"),
    ("Ctrl-D", "on an empty line, leaves"),
    ("Up, Down", "recall the lines typed in this folder"),
    ("Ctrl-R", "searches them"),
)

# --- the loop's own lines ---------------------------------------------------------------------------

CTRL_C_AGAIN = "press Ctrl-C again to leave"
#: The first run's steps, in order. A header counts them only when there is more than one.
SETUP_STEPS = ("the model", "keys", "the repo")


def setup_header(step: str, steps: tuple[str, ...] = SETUP_STEPS) -> str:
    """A first-run step's header: `setup 2 of 3 · keys`, or `setup · keys` when it is the only step."""
    if len(steps) < 2:
        return f"setup · {step}"
    return f"setup {steps.index(step) + 1} of {len(steps)} · {step}"


#: Printed once, when the chat itself started the lab's local server. The chat never stops it, so
#: the line says that it stays, and what stops it.
SERVER_STARTED = "started the local server at localhost:{port}. it keeps running after the chat closes; poisson down stops it."
SERVER_NOT_STARTED = "The local server could not be started, so nothing can be run or opened yet."
#: The keys step: the variables a run reads a model's key from, and what each is for. Whether
#: one is set is said by its name alone.
KEY_VARIABLES = (("OPENAI_API_KEY", "for a system that calls OpenAI's models"),
        ("ANTHROPIC_API_KEY", "for the simulated customer, and a system that calls Anthropic's models"))
KEY_FOUND = "found in {where}"
KEY_MISSING = "missing"
KEY_IN_SHELL = "your shell"
KEY_IN_ENV_FILE = "this folder's .env"
KEY_IN_FILE = "the keys folder"
KEY_IN_KEYCHAIN = "the keychain"
KEYS_LOOKED = "Looked in your shell, this folder's .env and the keychain. A key is read only when a run needs it, and its value is never printed."
KEYS_DEMO = "The demo repo needs none."
#: The keys step's hidden question, one for each key found missing, and what it says after.
KEYS_ASK = "Paste a missing key to keep it in the keychain, or press Enter to skip it. Nothing you type is shown."
KEY_QUESTION = "{name} (hidden, Enter skips):"
KEY_STORED = "{name} stored in the keychain."
KEY_SKIPPED = "{name} skipped."
KEY_NOT_STORED = "{name} was not stored: the keychain did not take it. Set it in your shell or in this folder's .env."
KEYS_NO_KEYCHAIN = "There is no keychain here, so nothing is asked: set a missing key in your shell or in this folder's .env."
#: `/keys`: where the key report says a key was found, by its word; what a key the report names
#: for a model is for when the chat has no line of its own for it; a report with no key; and a
#: report that could not be read.
KEY_WHERE = {"shell": KEY_IN_SHELL, "env_file": KEY_IN_ENV_FILE, "keychain": KEY_IN_KEYCHAIN, "file": KEY_IN_FILE}
KEY_FOR_MODEL = "for the system's model"
KEYS_NONE = "No key is needed by a run of a system set up here."
KEYS_NOT_READ = "The lab's local server could not be reached, so no keys were read."
#: The first run's last step, in a folder with no poisson.toml: which repo to start on.
REPO_CHOICES = ("1 Use the demo repo    an airline support system with recorded model replies: no key, $0",
                "2 Use this repo")
#: The step's question. The answer is read from the next line typed, and from no later one.
REPO_QUESTION = ("Type 1 or 2 and press Enter. Anything else skips this for now: it is asked again each time poisson opens in a "
                 "folder with no poisson.toml.")
REPO_DEMO_AT = "The demo repo is at {folder}"
REPO_NO_SERVER = "The lab's local server could not be reached, so the demo repo was not laid down."
REPO_NOT_READ = "The lab's local server could not be reached, so this repo was not read. Run poisson up, then poisson init here."
#: The review of a setup file that ships accepted: its four decisions, each with where it is read from.
REVIEW_ACCEPTED = "poisson.toml comes accepted. Its four decisions, and where each is read from:"
REVIEW_MORE = "and {n} more"
FIRST_PLAN = "Next, one conversation, to see the setup work from end to end. On the demo it costs $0."
FIRST_PLAN_HERE = "Next, one conversation, to see the setup work from end to end."
#: The first run's one conversation: what the run's own rows show, and no verdict.
FIRST_RESOLVED = "{system} resolved {k} of {n} {things}."
FIRST_NOT_COUNTED = "The run ended. Its conversations could not be counted here."
#: After the first run's one conversation: the dashboard, opened once.
DASHBOARD_OPENED = "The dashboard is open in your browser at that address. Run a baseline there, or with /plan baseline here."
DASHBOARD_NOT_OPENED = "No browser could be opened on this machine. The dashboard is at that address."
DASHBOARD_NO_LINK = "The dashboard could not be opened: the local server made no link. Run poisson up to get one."
#: `o` at a plan's question: its page, opened once. Nothing is started from the chat by it.
PLAN_OPENED = "The plan is open in your browser at that address. Nothing was started: press Start there, or plan it again here."
PLAN_NOT_OPENED = "No browser could be opened on this machine. The plan is at that address. Nothing was started."
#: What the chat says after a demo system's baseline, from the demo's own record.
DEMO_MADE_EDIT = "The demo has now made one edit for you to measure: {label}, in {file}."
DEMO_NOT_MADE = "The demo's one edit was not made: this folder holds changes of your own. To make it yourself, run:"
HINT_MODEL = "ask about a change, or type /"
HINT_NO_MODEL = "type / for commands · /model adds a model"
NO_MODEL_NAME = "no model"
NOTES_OFF = "notes are off · /learn on brings them back"
NOTES_ON = "notes are on"
PULL_NEEDS_A_TERMINAL = "a pull starts only on a y typed at a terminal."
KEY_NOT_KEPT = "[a line holding a key was not kept]"


def hint_next(command: str) -> str:
    return f"Enter runs {command}"


def learned(done: int, listed: int) -> str:
    return f"learned {done} of {listed} · /learn shows the track"


def failure(kind: str, log: str) -> str:
    """The one line for an unexpected failure, after its `error:`."""
    return f"an unexpected failure inside poisson ({kind}); the details are in {log}"


# --- what the label line reads --------------------------------------------------------------------

LABEL_WORKING_TREE = "the uncommitted changes"
LABEL_PULL_REQUEST = "this pull request"


def label_file(path: str) -> str:
    return f"{path}, as a file"


def label_files(count: int) -> str:
    return f"{count} files"


def label_part(name: str) -> str:
    return f"{name}, as a part"


def label_against(base: str) -> str:
    return f"{LABEL_PULL_REQUEST}, against {base}"


def label_change(number: int | None, name: str) -> str:
    """`change #3`; a change with no number is named."""
    return f"change #{number}" if number is not None else name


def label_where(scenario: str, change: str | None, run: str | None) -> str:
    """`{scenario}`, with `, in change #{number}` or `, in {run}` when one was named."""
    return scenario + (f", in {change}" if change else f", in {run}" if run else "")


# --- the banner -----------------------------------------------------------------------------------

BARS = "▁▃▆██▆▄▂▁▁▁▁"
COBALT = (42, 77, 208)
#: The fish's ten pixel rows, two to a terminal row.
FISH: tuple[str, ...] = (
    ".......##.......",
    "......####......",
    "...##########...",
    "..############..",
    ".##ww######ww##.",
    ".##wp######pw##.",
    ".######ss######.",
    "#.####smms####.#",
    "##.####ss####.##",
    "....ssssssss....",
)
#: The same with its eyes closed: whites and pupils to body.
FISH_BLINKED: tuple[str, ...] = tuple(row.replace("w", "#").replace("p", "#") for row in FISH)
FISH_COLOURS: dict[str, tuple[int, int, int] | None] = {
    "#": (42, 77, 208),
    "s": (91, 130, 246),
    "w": (245, 244, 240),
    "p": (18, 18, 18),
    "m": (245, 244, 240),
    ".": None,
}
_CUBE = (0, 95, 135, 175, 215, 255)


def cube(rgb: tuple[int, int, int]) -> int:
    """The entry of the 256-colour palette's colour cube nearest a colour, by the smallest sum
    of squared differences."""
    best = min(
        ((r, g, b) for r in range(6) for g in range(6) for b in range(6)),
        key=lambda at: sum((_CUBE[level] - want) ** 2 for level, want in zip(at, rgb, strict=True)),
    )
    return 16 + 36 * best[0] + 6 * best[1] + best[2]


# --- text that came from elsewhere ----------------------------------------------------------------

REPLACEMENT = "�"
#: A whole escape sequence: a CSI sequence, an OSC sequence up to its end, or ESC and one more
#: character of the escape set. Each becomes one U+FFFD.
_ESCAPE = re.compile(
    r"\x1b\[[0-?]*[ -/]*[@-~]"
    r"|\x9b[0-?]*[ -/]*[@-~]"
    r"|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)?"
    r"|\x9d[^\x07\x1b\x9c]*(?:\x07|\x9c|\x1b\\)?"
    r"|\x1b[@-Z\\^_]?"
)


def clean(value: object) -> str:
    """Text as it may be printed: each escape sequence, and each control character left (DEL
    and the line and paragraph separators among them), is one U+FFFD. The text round them
    stays."""
    text = value if isinstance(value, str) else str(value)
    text = _ESCAPE.sub(REPLACEMENT, text)
    return "".join(REPLACEMENT if unicodedata.category(ch) in ("Cc", "Zl", "Zp") else ch for ch in text)


def cells(text: str) -> int:
    """How many columns a text takes on a terminal."""
    count = 0
    for ch in text:
        if unicodedata.combining(ch):
            continue
        count += 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
    return count


#: What stands in for a character the output cannot write.
ASCII = {"·": "-", "–": "-", "—": "-", "×": "x", "›": ">", "→": "->", "─": "-", "…": "...", "▁": "", "▂": "", "▃": "", "▄": "", "▆": "", "█": "", "▀": ""}


def ascii_only(text: str, encoding: str) -> str:
    """A text for an output that cannot write every character: the stand-ins above, then `?`."""
    swapped = "".join(ASCII.get(ch, ch) for ch in text)
    return swapped.encode(encoding, "replace").decode(encoding)
