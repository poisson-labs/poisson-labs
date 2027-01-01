"""The chat's three commands that read results: `/verdict`, `/where` and `/stats`.

Each reads the local server through the lab's API client, by the rules the MCP server's read
tools read by (`poisson_labs.reads`), and prints the words layer's answer in the chat's form:
the names in their slots, the verdict word leading the first fixed line, then the rows `next`,
`open`, `more` and `ran`. None of them plans, starts or spends, and none decides a verdict, a
number or a bound.

What the local server refuses is printed as the contract's own sentence, with its `next`.
"""

from __future__ import annotations

import dataclasses
import math
import re
from collections.abc import Mapping, Sequence
from typing import Any
from urllib.parse import quote

from . import _text as text
from ._screen import Item, rows, under, word
from ._text import clean

CLIENT_WORD = "chat"
#: How long the chat waits to learn whether the local server answers, before it lists the three.
PROBE_SECONDS = 2.0
PROVE_VERDICTS = ("worse", "safer", "trade", "no significant change", "too small to tell", "higher", "lower", "mixed")
TRACE_PHRASES = ("no significant difference", "too small to tell", "different")


class Wrong(ValueError):
    """A line in a form its command does not have."""


@dataclasses.dataclass(frozen=True)
class WhereAsk:
    scenario: str | None = None
    change: str | None = None
    run: str | None = None
    hazard_ratio: str | None = None


def parse_change(args: Sequence[str]) -> str | None:
    """`/verdict` and `/stats`: nothing, or one change, by its name or its number."""
    if not args:
        return None
    if len(args) > 1 or args[0].startswith("-"):
        raise Wrong
    return args[0]


def hazard_value(typed: str) -> float | None:
    """A hazard ratio as typed: a number above 1 and at most 100."""
    try:
        value = float(typed)
    except ValueError:
        return None
    return value if math.isfinite(value) and 1 < value <= 100 and typed.strip() == typed and typed[:1].isdigit() else None


def parse_where(args: Sequence[str]) -> WhereAsk:
    """`/where`, `/where SCENARIO`, each with at most one of `--change CHANGE` and
    `--run RUN`, and `--hazard-ratio X` with a change. Anything else is `Wrong`."""
    held: dict[str, str] = {}
    rest = list(args)
    while rest:
        one = rest.pop(0)
        if one in ("--change", "--run", "--hazard-ratio"):
            key = one[2:].replace("-", "_")
            if key in held or not rest or rest[0].startswith("--"):
                raise Wrong
            held[key] = rest.pop(0)
        elif one.startswith("-") or "scenario" in held:
            raise Wrong
        else:
            held["scenario"] = one
    if "change" in held and "run" in held:
        raise Wrong
    if "hazard_ratio" in held and ("run" in held or hazard_value(held["hazard_ratio"]) is None):
        raise Wrong
    return WhereAsk(scenario=held.get("scenario"), change=held.get("change"), run=held.get("run"), hazard_ratio=held.get("hazard_ratio"))


def without_made_up_ratio(args: Sequence[str], question: str) -> list[str]:
    """A model's `/where` choice, with a hazard ratio the question does not hold taken out: the
    number is copied from the question or it is not given."""
    args = list(args)
    if "--hazard-ratio" not in args:
        return args
    at = args.index("--hazard-ratio")
    value = hazard_value(args[at + 1]) if at + 1 < len(args) else None
    said = set()
    for token in question.split():
        try:
            said.add(float(token.strip("?.,;:!\"'()[]{}<>`")))
        except ValueError:
            continue
    if value is not None and value in said:
        return args
    return args[:at] + args[at + 2 :]


# --- `/plan fix` and `/fixcheck` ------------------------------------------------------------------


@dataclasses.dataclass(frozen=True)
class FixAsk:
    """`/plan fix` as typed: each part given, or `None`."""

    failing_from: str | None = None
    scenarios: tuple[str, ...] = ()
    detect: str | None = None
    base: str | None = None
    cap: str | None = None
    old_size: str | None = None


def max_mde_of(points: str) -> str | None:
    """`--detect POINTS` as the plan's `max_mde`: the points as a fraction, in decimal, written
    as they were typed (`10` is `0.10`, `12.5` is `0.125`). `None` for anything that is not a
    plain number above 0 and at most 100."""
    from decimal import Decimal, InvalidOperation

    if not points or not points[:1].isdigit() or not all(ch.isdigit() or ch == "." for ch in points) or points.count(".") > 1 \
            or points.endswith("."):
        return None
    try:
        held = Decimal(points)
    except InvalidOperation:
        return None
    if not Decimal(0) < held <= Decimal(100):
        return None
    return format(held.scaleb(-2), "f")


def parse_fix(args: Sequence[str]) -> FixAsk:
    """`/plan fix [--from CHANGE|RUN] [--scenario NAME]… --detect POINTS [--base COMMIT]
    [--cap USD] [--old-size N]`. Each option once, but `--scenario`. Anything else is `Wrong`.
    `--detect` left out is a form: the plan is then shown not ready, and nothing is invented."""
    held: dict[str, str] = {}
    scenarios: list[str] = []
    rest = list(args)
    while rest:
        one = rest.pop(0)
        if one not in ("--from", "--scenario", "--detect", "--base", "--cap", "--old-size") or not rest or rest[0].startswith("--"):
            raise Wrong
        value = rest.pop(0)
        if one == "--scenario":
            scenarios.append(value)
            continue
        key = one[2:].replace("-", "_")
        if key in held:
            raise Wrong
        held[key] = value
    if "detect" in held and max_mde_of(held["detect"]) is None:
        raise Wrong
    if "old_size" in held and not (held["old_size"].isascii() and held["old_size"].isdigit() and int(held["old_size"]) >= 1):
        raise Wrong
    return FixAsk(failing_from=held.get("from"), scenarios=tuple(scenarios), detect=held.get("detect"), base=held.get("base"),
                  cap=held.get("cap"), old_size=held.get("old_size"))


def without_made_up_numbers(args: Sequence[str], question: str) -> list[str]:
    """A model's `/plan fix` choice, with each number the question does not hold taken out: the
    size to detect, the cap and the old side's size are copied from the question or they are not
    given. So a question with no number gives the same not-ready plan
    a person typing no `--detect` gets."""
    said = set()
    for token in question.split():
        try:
            said.add(float(token.strip("?.,;:!\"'()[]{}<>`$%")))
        except ValueError:
            continue
    out: list[str] = []
    rest = list(args)
    while rest:
        one = rest.pop(0)
        if one in ("--detect", "--cap", "--old-size") and rest and not rest[0].startswith("--"):
            value = rest.pop(0)
            try:
                number = float(value)
            except ValueError:
                number = None
            if number is not None and math.isfinite(number) and number in said:
                out += [one, value]
            continue
        out.append(one)
    return out


# --- an experiment: `/plan experiment`, and `/verdict` with an experiment's name ----------------------

ARM_WORDS = ("ref", "model", "local")
#: An experiment's name, or its id: what `/verdict` reads as an experiment and not as a change.
EXPERIMENT_NAME = re.compile(r"(.+-experiment-[0-9]+|exp_[0-9A-Za-z]{26})")


@dataclasses.dataclass(frozen=True)
class ExperimentAsk:
    """`/plan experiment` as typed: the two sides, and each option given, or `None`."""

    a: Mapping[str, Any] | None = None
    b: Mapping[str, Any] | None = None
    scenarios: tuple[str, ...] = ()
    part: str | None = None
    detect: str | None = None
    cap: str | None = None


def parse_arm(typed: str) -> dict[str, Any]:
    """One side as typed: `working-tree`, `ref:REF`, `model:NAME` or `local:NAME`. A name may
    hold a colon of its own. Anything else is `Wrong`."""
    if typed == "working-tree":
        return {"kind": "working_tree"}
    kind, colon, name = typed.partition(":")
    if kind not in ARM_WORDS or not colon or not name:
        raise Wrong
    return {"kind": kind, "ref": name} if kind == "ref" else {"kind": kind, "model": name}


def parse_experiment(args: Sequence[str]) -> ExperimentAsk:
    """`/plan experiment ARM [vs ARM] --detect POINTS [--scenario NAME]… [--part NAME] [--cap USD]`.
    One ARM is the working tree against it. Each option once, but `--scenario`, and scenarios
    are named or a part is, not both. Anything else is `Wrong`. `--detect` left out is a form:
    the plan is then asked for with no size, and nothing is put in its place."""
    rest = list(args)
    sides: list[dict[str, Any]] = []
    while rest and not rest[0].startswith("--"):
        one = rest.pop(0)
        if len(sides) == 1 and one == "vs" and rest and not rest[0].startswith("--"):
            one = rest.pop(0)
        elif sides:
            raise Wrong
        sides.append(parse_arm(one))
    if not sides:
        raise Wrong
    held: dict[str, str] = {}
    scenarios: list[str] = []
    while rest:
        one = rest.pop(0)
        if one not in ("--detect", "--scenario", "--part", "--cap") or not rest or rest[0].startswith("--"):
            raise Wrong
        value = rest.pop(0)
        if one == "--scenario":
            scenarios.append(value)
            continue
        if one[2:] in held:
            raise Wrong
        held[one[2:]] = value
    if "detect" in held and max_mde_of(held["detect"]) is None:
        raise Wrong
    if scenarios and "part" in held:
        raise Wrong
    a, b = (None, sides[0]) if len(sides) == 1 else (sides[0], sides[1])
    return ExperimentAsk(a=a, b=b, scenarios=tuple(scenarios), part=held.get("part"), detect=held.get("detect"), cap=held.get("cap"))


def parse_plan(args: Sequence[str]) -> dict[str, Any]:
    """`/plan smoke`, `/plan baseline [--replicates N]`, `/plan compare [--all | --reached]`, as the one
    body each sends to make a plan. `--replicates N`, a whole number of at least 1, is a baseline's
    alone: the size a fix plan names when its baseline is too short to pair with. Anything else
    is `Wrong`."""
    kind, rest = (args[0] if args else None), list(args[1:])
    if kind == "compare" and rest in ([], ["--all"], ["--reached"]):
        return {"kind": "compare", **({"all": rest == ["--all"]} if rest else {})}
    if kind == "smoke" and not rest:
        return {"kind": "smoke"}
    if kind == "baseline" and not rest:
        return {"kind": "baseline"}
    if kind == "baseline" and len(rest) == 2 and rest[0] == "--replicates" and rest[1].isascii() and rest[1].isdigit() and int(rest[1]) >= 1:
        return {"kind": "baseline", "replicates": int(rest[1])}
    raise Wrong


def parse_fixcheck(args: Sequence[str]) -> str | None:
    """`/fixcheck`: nothing, or one fix check by its name."""
    if not args:
        return None
    if len(args) > 1 or args[0].startswith("-"):
        raise Wrong
    return args[0]


class Results:
    """The three commands, for one session."""

    def __init__(self, session: Any) -> None:
        self.session = session
        #: The change of this session's last verdict answer, which `/stats` alone reads.
        self.last_verdict: str | None = None
        #: The fix check of this session's last `/fixcheck` answer, when that came after the last
        #: verdict: `/stats` then prints what stands behind it.
        self.last_fix: str | None = None
        #: The experiment of this session's last answer, when that was an experiment's: `/stats` then
        #: prints what stands behind it.
        self.last_experiment: str | None = None
        #: An experiment the probe read this turn, by name, for the command that reads it.
        self._read: tuple[str, Any] | None = None

    # --- the local server ---------------------------------------------------------------------------

    def _api(self) -> Any:
        from poisson_labs import client

        return client.at_home(CLIENT_WORD)

    def server_is_down(self) -> bool:
        """Whether nothing answers where the local server would be. A server that answers at all,
        whatever it says of its health or of a command it does not serve, is not down."""
        from poisson_labs import client

        api = self._api()
        return api is None or api.get("/health", timeout=client.HEALTH_SECONDS) is None

    def probe(self, line: str = "") -> None:
        """List the three when the local server answers their first call for this folder's
        system, and only then. Nothing is started: a server that is down is not the chat's to
        start at this stage.

        A line that reads one experiment by name asks for that experiment and nothing else: the
        server's answer to it is what lists the commands, and it is kept for the command, so
        the experiment is read once."""
        system = self.session.system
        api = self._api() if system else None
        listed = False
        parts = line.split()
        if api is not None and len(parts) == 2 and parts[0] == "/verdict" and EXPERIMENT_NAME.fullmatch(parts[1]):
            reply = api.experiment(parts[1])
            self._read = (parts[1], reply)
            listed = reply is not None
        elif api is not None:
            from poisson_labs import client

            reply = api.get(client._path("/systems/", system, "/comparisons"), timeout=PROBE_SECONDS)
            listed = reply is not None and reply.ok
        text.list_results(listed)

    def probe_cloud(self) -> None:
        """List `/cloud` when the local server answers its read of the send setting. Asked only
        on the turns that read the listing (`/help`, `/cloud`, a question), so a command whose
        calls are fixed asks nothing more."""
        system = self.session.system
        api = self._api() if system else None
        cloud = False
        if api is not None:
            from poisson_labs import client

            reply = api.get(client._path("/systems/", system, "/send"), timeout=PROBE_SECONDS)
            cloud = reply is not None and reply.ok
        text.list_cloud(cloud)

    # --- printing -----------------------------------------------------------------------------------

    def _page(self, api: Any, route: str | None) -> str | None:
        """A page's address: the home address's origin, the system as the folder names it, then
        the words layer's route. This machine is named `localhost`, as the server names it in the
        address it opens the dashboard at: a browser keeps the dashboard's session for that
        name, so a link on it opens the page with no second code."""
        if route is None:
            return None
        origin = str(api.origin)
        if origin.startswith("http://127.0.0.1:"):
            origin = "http://localhost:" + origin[len("http://127.0.0.1:"):]
        return f"{origin}/{quote(self.session.system, safe='')}{route}"

    def _refused(self, refused: Any) -> None:
        """A refusal: the contract's own sentence, and its `next`."""
        session = self.session
        said = text.REFUSAL_WORDS.get(refused.error, text.REFUSED)
        items = [Item(prefix=said.ljust(10) + "  ", text=clean(refused.sentence))]
        if refused.next:
            items += rows("next", [refused.next])
        session.emit(items)
        session.next = None

    @staticmethod
    def _next(step: str | None, note: str | None = None) -> list[Item]:
        """What to type next, last of all: the command alone, and under it what is said of it."""
        if not step:
            return []
        printed = rows("next", [step])
        return [*printed, *([Item(prefix=" " * len(printed[0].prefix), text=clean(note), style="dim")] if note else [])]

    def _show(self, api: Any, answer: Any, *, item: str | None, label: Item | None, question: str | None, kind: str,
              above: str | None = None) -> None:
        """One answer in the chat's shape: the label line when something was named, the
        teaching note the first time, the word and the fixed lines, the data rows, a model's
        sentences for free text, then what comes last."""
        session = self.session
        words = session.words
        notes, done = session.files.learn()
        teaches = item is not None and notes and item in words.LEARN and item not in done
        items = [label] if label is not None else []
        if teaches:
            items.append(word("learn", words.LEARN[item], style="dim", lead="dim"))
        if above is not None:
            # A line that stands above the verdict, in the words layer's words.
            items.append(under(above))
        tool = next((line.tool for line in answer.lines if line.tool), None)
        headed = False
        for at, line in enumerate(answer.lines):
            if kind == "where" and line.about == "cannot_say" and not headed:
                # Trace's sentences say what it cannot say without saying that they do.
                from poisson_labs import reads

                items.append(under(reads.CANNOT_SAY))
                headed = True
            if at == 0 and answer.word:
                # The word leads the first fixed line, bold and uncoloured.
                items.append(Item(prefix=clean(answer.word).ljust(10) + "  ", text=clean(line.text), lead="bold", tool=tool))
            else:
                strong = next((phrase for phrase in TRACE_PHRASES if line.text.startswith("Trace: ") and phrase in line.text), "")
                items.append(under(line.text, strong=strong))
        for row in answer.rows:
            items += rows(row.label, row.values)
        session.emit(items)

        if question is not None and item is not None and session.model is not None:
            session._worded(question, answer, kind=kind)

        tail: list[Item] = []
        for label_, value in (("open", self._page(api, answer.open)), ("more", answer.more), ("ran", answer.ran)):
            if value:
                tail += rows(label_, [value])
        # The note is of the answer's own step: a step the chat puts in its place has none.
        step = session.next_line(answer.next)
        note = answer.next_note if step == answer.next else None
        tail += self._next(step, note)
        if teaches:
            done = [*done, item]
            session.files.write_learn(notes, done)
            listed = session._listed_items()
            tail.append(under(text.learned(len([one for one in listed if one in done]), len(listed)), style="dim"))
        session.emit(tail)
        # A step for later ("after your next edit") is said, and is not what Enter runs now.
        session.next = None if note else step
        names = [clean(value).split(" · ")[0][:80] for row in answer.rows for value in row.values]
        session.last = session.f8.LastAnswer(kind=str(answer.kind), label=clean(answer.label or kind)[:80], names=tuple(names[:40]))

    # --- the commands -------------------------------------------------------------------------------

    def run(self, name: str, args: list[str], question: str | None) -> None:
        from poisson_labs import reads

        session = self.session
        session.next = None
        try:
            asked: Any = parse_where(args) if name == "/where" else parse_fixcheck(args) if name == "/fixcheck" else parse_change(args)
        except Wrong:
            forms = {"/verdict": text.VERDICT_FORMS, "/stats": text.STATS_FORMS, "/fixcheck": text.FIXCHECK_FORMS}.get(name)
            session.emit([Item(text=text.WRONG_WHERE if forms is None else text.takes(forms))])
            return
        api = self._api()
        try:
            if api is None:
                raise reads.refused(None)
            {"/verdict": self._verdict, "/where": self._where, "/stats": self._stats, "/fixcheck": self._fixcheck}[name](api, asked, question)
        except reads.Refused as refused:
            self._refused(refused)

    def _label(self, kind: str, comparison: Mapping[str, Any]) -> Item:
        words = self.session.words
        name = str(comparison.get("name") or "")
        return word(kind, text.label_change(words.change_number(name), name))

    def _not_measured(self, api: Any, baseline: Any) -> None:
        """Nothing measured: the not-measured lines, with the baseline's when there is one."""
        from poisson_labs import reads

        system = None
        if baseline is not None:
            _, _, system = reads.system_named(api, self.session.system)
        answer = self.session.words.not_measured(baseline=None if baseline is None else baseline.doc, system=system)
        self._show(api, answer, item=None, label=None, question=None, kind="verdict")

    def of_the_run(self) -> None:
        """What a person can act on of the full run that just ended: why it has no agent version, and
        that its results only tell an answer from no answer."""
        from poisson_labs import reads

        try:
            held = reads.baseline_of(self._api(), self.session.system)
        except reads.Refused:
            return
        lines = self.session.words.baseline(held.doc if held is not None else None, None).lines
        self.session.emit([under(line.text) for line in lines if line.about in ("no_version", "any_answer")])

    def _verdict(self, api: Any, change: str | None, question: str | None) -> None:
        from poisson_labs import reads

        if change is not None and EXPERIMENT_NAME.fullmatch(change):
            self._experiment(api, change)
            return
        made = reads.verdict(api, self.session.system, change)
        if made.comparison is None:
            self._not_measured(api, made.baseline)
            return
        comparison = made.comparison.doc
        answer = made.answer()
        self.last_verdict = comparison.get("name") if isinstance(comparison.get("name"), str) else None
        self.last_fix = self.last_experiment = None
        answered = answer.word in PROVE_VERDICTS
        prove = comparison.get("prove")
        # Prove's own statement that the two runs' seeds did not match.
        unpaired = answered and isinstance(prove, Mapping) and prove.get("seed_identity_match") is False
        above = None
        if unpaired:
            from poisson_labs.words._plan import NOT_SAME

            above = NOT_SAME
        self._show(api, answer, item="verdict" if answered else None, label=self._label("verdict", comparison) if change is not None else None,
                   question=question, kind="verdict", above=above)

    def _experiment(self, api: Any, name: str) -> None:
        """`/verdict NAME` for an experiment: its record is read, and nothing else is asked.
        What the person asked is shown first, quoted, as data; then Prove's word and the
        lines. No model words it: the lines are Prove's own."""
        from poisson_labs import reads

        held, self._read = self._read, None
        record = reads.need(held[1] if held is not None and held[0] == name else api.experiment(name)).doc
        answer = self.session.words.experiment(record)
        self.last_verdict = self.last_fix = None
        self.last_experiment = name
        label = word("asked", answer.label, style="dim") if answer.label else None
        self._show(api, answer, item=None, label=label, question=None, kind="experiment")

    def _stats(self, api: Any, change: str | None, question: str | None) -> None:
        from poisson_labs import reads

        del question  # its rows are the held numbers: no model words them
        if change is None and self.last_fix is not None:
            self._fix_stats(api, self.last_fix)
            return
        if change is None and self.last_experiment is not None:
            answer = self.session.words.experiment_stats(reads.need(api.experiment(self.last_experiment)).doc)
            self._show(api, answer, item=None, label=None, question=None, kind="stats")
            return
        made = reads.verdict(api, self.session.system, change if change is not None else self.last_verdict, check=False, pairs=False,
                             more=False)
        if made.comparison is None:
            self._not_measured(api, made.baseline)
            return
        comparison = made.comparison.doc
        answer = self.session.words.stats(comparison)
        self._show(api, answer, item=None, label=self._label("stats", comparison) if change is not None else None, question=None, kind="stats")

    # --- a fix check's answer, and what stands behind it ------------------------------------------

    def _fixcheck(self, api: Any, name: str | None, question: str | None) -> None:
        """`/fixcheck [NAME]`: whether the scenarios are back, then a fix check's answer in two
        parts, each marked with its tool. It reads the system's fix checks, the one fix check, its
        comparison and the one of the change it is for, and nothing else. No model words it: the
        lines are the tools' own."""
        from poisson_labs import reads

        del question
        session = self.session
        made = reads.fix_check(api, session.system, name)
        if made.fix is None:
            session.emit([Item(text=text.NO_FIX_CHECK), *rows("next", [text.NO_FIX_CHECK_NEXT]), under(text.NO_FIX_CHECK_SIZE)])
            session.next = None
            return
        fix = made.fix.doc
        answer = made.answer()
        for lead, tool, lines in made.parts(answer):
            items = [Item(prefix=clean(lead).ljust(10) + "  ", text=clean(line), lead="bold", tool=tool) if at == 0 and lead
                     else under(line, tool=tool if at == 0 else None) for at, line in enumerate(lines)]
            # A tool's name that did not fit at the edge of its line stands under its part.
            unplaced = session.emit(items)
            session.emit([under(one, style="dim") for one in dict.fromkeys(unplaced or [])])
        tail: list[Item] = []
        for label_, value in (("more", answer.more), ("ran", answer.ran)):
            if value:
                tail += rows(label_, [value])
        session.emit([*tail, *self._next(answer.next)])
        session.next = answer.next
        held = fix.get("name") if isinstance(fix.get("name"), str) else None
        self.last_fix, self.last_verdict, self.last_experiment = held, None, None
        session.last = session.f8.LastAnswer(kind=str(answer.kind), label=clean(held or "fixcheck")[:80], names=())

    def _fix_stats(self, api: Any, name: str) -> None:
        """`/stats` after a fix check: the size asked and Prove's design limit for each side, then
        what Trace cannot say, its own sentences whole."""
        from poisson_labs import reads

        fix = reads.need(api.fix(name))
        plan_name = fix.get("plan")
        plan = api.plan(plan_name) if isinstance(plan_name, str) and plan_name else None
        answer = self.session.words.fix_stats(fix.doc, plan.doc if plan is not None and plan.ok else None)
        self._show(api, answer, item=None, label=None, question=None, kind="stats")

    def _where(self, api: Any, asked: WhereAsk, question: str | None) -> None:
        from poisson_labs import reads

        session = self.session
        made = reads.where(api, session.system, scenario=asked.scenario, change=asked.change, run=asked.run, max_mde_hr=asked.hazard_ratio)
        if made.kind == "none_yet":
            self._not_measured(api, None)
            return
        answer = reads.where_answer(made, names=True)
        label = None
        if asked.scenario is not None:
            named = None
            if asked.change is not None and made.name is not None:
                named = text.label_change(made.number, made.name)
            label = word("where", text.label_where(asked.scenario, named, asked.run))
        self._show(api, answer, item="where" if answer.word == "ended" else None, label=label, question=question, kind="where")
