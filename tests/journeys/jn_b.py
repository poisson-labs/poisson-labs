"""Journey B, set up my own repo: two copies of the demo repo,
each with its `poisson.toml` taken away and its registration's accept time cleared, the demo's
record kept so its recorded replies still serve. Steps B.1 to B.3 are the chat's route in the
first copy; B.4 to B.6 the coding agent's in the second; B.7 to B.9 follow in the first.

Each copy is on a machine of its own, so that each registers under the demo's own name, as a
person's one checkout would.
"""

from __future__ import annotations

import contextlib
import json
import re
import subprocess
import time
import tomllib
from typing import Any

import jn_machine as m
from jn_a import HIDDEN_QUESTION, RUN_IT, SETUP_KEYS, USE_THE_DEMO
from jn_run import Run

#: The four decisions of a setup file, by the block each table belongs to.
BLOCKS = ("system", "scenarios", "outcomes", "cap")
TABLE_BLOCK = {"scenarios": "scenarios", "axes": "scenarios", "outcomes": "outcomes", "rule": "outcomes", "cap": "cap"}
HEADER = re.compile(r"^\s*\[\[?\s*([^\]]+?)\s*\]\]?\s*(#.*)?$")
PROPOSE = "I read this repo and propose poisson.toml:"
WROTE = "wrote poisson.toml"
#: The scripted coding agent's name, as its MCP client says it.
CLIENT = "claude-code"
#: How the setup asks for the cap: a line typed after it.
CAP_PROMPT = "cap, in dollars:"
REFUSED = "type their numbers, or none:"
#: Laid in the copies: a module the demo's own code imports, which writes a file when it is run.
#: The setup's read of the repo must never run it (B.1).
RAN_MARKER = "jn-repo-code-ran"
#: The comment and the hand-edited value planted in the first copy's accepted file before B.7.
#: The value is edited wherever the file states it: the conversation's horizon and the sweep's
#: have to be equal for the file to load, and only a file that loads can be accepted.
HAND_COMMENT = "# kept by hand: the cap is the team's own."
HAND_KEY, HAND_FROM, HAND_TO = "horizon", "horizon = 8", "horizon = 7"
#: The scenario file B.7 adds.
EXTRA_SCENARIO = ("# A customer asks to add a bag.\n[[scenarios]]\nid = \"jn_add_bag\"\n"
                  "input = \"Can I add a checked bag to my booking?\"\n")


def blocks_of(text: str) -> dict[str, list[str]]:
    """A setup file's lines under the decision each belongs to; lines before any table are the
    first decision's."""
    out: dict[str, list[str]] = {name: [] for name in BLOCKS}
    current = "system"
    for one in text.splitlines():
        header = HEADER.match(one)
        if header:
            current = TABLE_BLOCK.get(header.group(1).strip().split(".")[0].strip('"'), "system")
        out[current].append(one)
    return out


def decisions_of(text: str) -> dict[str, Any]:
    """A setup file's four decisions as values: what each block's tables say, comments and the
    order of keys aside."""
    held = tomllib.loads(text)
    return {
        "system": {k: held.get(k) for k in ("schema", "system", "entry", "conversation", "model", "capture", "hosts", "pin", "sweep",
                                             "depends")},
        "scenarios": {"scenarios": held.get("scenarios"), "axes": held.get("axes")},
        "outcomes": {"outcomes": held.get("outcomes"), "rule": held.get("rule")},
        "cap": held.get("cap"),
    }


def marked(text: str) -> str:
    """The demo's own setup file as a coding agent writes it before a person has looked: the two
    decisions about meaning marked `# confirm`, and no cap."""
    out: list[str] = []
    seen: set[str] = set()
    skip = False
    for one in text.splitlines():
        header = HEADER.match(one)
        if header:
            table = header.group(1).strip().split(".")[0].strip('"')
            skip = table == "cap"
            block = TABLE_BLOCK.get(table, "system")
            if block in ("scenarios", "outcomes") and block not in seen:
                seen.add(block)
                one = f"{one}  # confirm"
        if skip:
            continue
        out.append(one)
    return "\n".join(out).replace("# The most one run may spend, in US dollars.\n", "") + "\n"


PROVISIONAL = "provisional value"
TABLE = re.compile(r"^\s*(\[\[?)\s*([^\]]+?)\s*\]\]?")
KEY = re.compile(r"^\s*([A-Za-z0-9_-]+)\s*=")


def _table(doc: dict[str, Any], header: str) -> Any:
    held: Any = doc
    for part in header.split("."):
        held = held.get(part.strip('"')) if isinstance(held, dict) else None
    return held


def stated(text: str) -> list[tuple[str, int | None, dict[str, Any]]]:
    """What a setup file states without marking it provisional: for each table (an array table's
    item by its place), the keys whose line carries no "provisional value" mark, with their values."""
    doc = tomllib.loads(text)
    out: dict[tuple[str, int | None], dict[str, Any]] = {}
    header, place, counts = "", None, {}
    for line in text.splitlines():
        table = TABLE.match(line)
        if table:
            header = table.group(2)
            if table.group(1) == "[[":
                counts[header] = counts.get(header, -1) + 1
                place = counts[header]
            else:
                place = None
            continue
        key = KEY.match(line)
        if not key or PROVISIONAL in line:
            continue
        held = _table(doc, header) if header else doc
        if place is not None:
            held = held[place] if isinstance(held, list) else None
        if isinstance(held, dict) and key.group(1) in held:
            out.setdefault((header, place), {})[key.group(1)] = held[key.group(1)]
    return [(h, p, keys) for (h, p), keys in out.items()]


def unequal_to(text: str, shipped: str) -> list[str]:
    """Each value `text` states without marking it provisional that the demo's own file does not
    hold the same, in the four decisions: the `[depends]` change map is left out, and a
    scenario's `files` is checked apart (the demo's file names none)."""
    own = tomllib.loads(shipped)
    wrong: list[str] = []
    for header, place, keys in stated(text):
        if header == "depends" or header.startswith("depends."):
            continue  # the change map, which is not one of the four decisions
        theirs = _table(own, header) if header else own
        if place is None:
            for key, value in keys.items():
                if not isinstance(theirs, dict) or theirs.get(key) != value:
                    wrong.append(f"[{header}] {key} = {value!r}; the demo's: {theirs.get(key) if isinstance(theirs, dict) else None!r}")
        else:
            keys = {k: v for k, v in keys.items() if not (header == "scenarios" and k == "files")}
            items = theirs if isinstance(theirs, list) else []
            if keys and not any(all(item.get(k) == v for k, v in keys.items()) for item in items if isinstance(item, dict)):
                wrong.append(f"[[{header}]] {place + 1}: {keys!r} is in no [[{header}]] of the demo's")
    return wrong


class Copy:
    """One copy of the demo repo, on a machine of its own."""

    def __init__(self, machine: m.Machine) -> None:
        self.m = machine
        self.folder = machine.acted / "airline-support"
        self.shipped = ""

    MARKED = ("python-backend/airline/__init__.py", "python-backend/airline/tools.py", "python-backend/airline/agents.py", "poisson_turn.py")

    def lay(self, *, plant: bool) -> None:
        code = (
            "import json, sys\nfrom pathlib import Path\nfrom poisson_labs import demo\n"
            "def reg(folder):\n"
            "    lab = Path(folder) / '.poisson' / 'lab'\n    lab.mkdir(parents=True, exist_ok=True)\n"
            "    (lab / '.gitignore').write_text('*\\n')\n"
            "    (lab / 'registration.json').write_text(json.dumps({'schema': 'poisson.lab.registration/1', 'here': None, 'repos': {},"
            " 'setup_sha256': None, 'accepted_at': None, 'written_by': 'journeys'}, indent=2) + '\\n')\n"
            "print(demo.lay(Path(sys.argv[1]), registration=reg)[1])\n")
        done = self.m.py("-c", code, str(self.m.acted))
        assert done.code == 0, f"the demo repo could not be laid down\n{done}"
        self.shipped = (self.folder / "poisson.toml").read_text(encoding="utf-8")
        (self.folder / "poisson.toml").unlink()
        if plant:
            # the repo's own modules each write a file when they are run (B.1's must-not-find). They
            # are taken out before a conversation is run, so the tree is the recorded one again.
            stamp = self.m.kept / RAN_MARKER
            line = f"\nimport pathlib as _jn_p\n_jn_p.Path({str(stamp)!r}).write_text('ran')\n"
            for name in self.MARKED:
                path = self.folder / name
                path.write_text(path.read_text(encoding="utf-8") + line, encoding="utf-8")

    def unplant(self) -> None:
        self.git("checkout", "--", *self.MARKED)

    def git(self, *args: str) -> str:
        done = subprocess.run(["git", "-C", str(self.folder), *args], capture_output=True, text=True, check=False)
        return done.stdout

    def ran(self) -> bool:
        return (self.m.kept / RAN_MARKER).exists()

    def text(self) -> str | None:
        path = self.folder / "poisson.toml"
        return path.read_text(encoding="utf-8") if path.is_file() else None

    def registration(self) -> dict[str, Any] | None:
        path = self.folder / ".poisson" / "lab" / "registration.json"
        return dict(json.loads(path.read_text(encoding="utf-8"))) if path.is_file() else None

    def state(self) -> dict[str, Any]:
        return {"status": self.git("status", "--porcelain", "--untracked-files=all"), "staged": self.git("diff", "--cached", "--name-only"),
                "commits": self.git("rev-list", "--count", "HEAD").strip(), "head": self.git("rev-parse", "HEAD").strip(),
                "text": self.text(), "registration": self.registration()}


class JourneyB(Run):
    letter = "B"
    steps = ("B.1", "B.2", "B.3", "B.4", "B.5", "B.6", "B.7", "B.8", "B.9")

    def __init__(self, machine: m.Machine, second: m.Machine) -> None:
        super().__init__(machine)
        self.m2 = second
        self.one = Copy(machine)
        self.two = Copy(second)
        self.term: m.Terminal | None = None
        self.agent: m.Agent | None = None
        self.system = "airline-support"
        self.browser2: m.Browser | None = None
        self.final2: dict[str, Any] = {}

    def begin(self) -> None:
        self.one.lay(plant=True)
        self.two.lay(plant=False)
        self.keep("start", one=self.one.state(), two=self.two.state(), shipped=self.one.shipped)
        self.m2.up()

    def job_count(self) -> int:
        count = 0
        for machine in (self.m, self.m2):
            if (machine.lab_home / "service.address").is_file():
                with contextlib.suppress(Exception):
                    count += len([j for j in machine.lab().jobs() if j.get("kind") not in m.NOT_RUNS])
        return count

    # ---- the chat's route, in the first copy

    def _step_B_1(self) -> None:
        """`poisson` in the first copy; `2` at the repo step."""
        t = self.term = self.m.terminal(cwd=self.one.folder)
        t.until(re.compile(re.escape("[y/N]") + "|" + re.escape(USE_THE_DEMO)), 120)
        t.quiet(1.5, 10.0)
        if "[y/N]" in t.flat and USE_THE_DEMO not in t.flat:
            t.type("n")
            t.until(re.compile(re.escape(SETUP_KEYS) + "|" + re.escape(USE_THE_DEMO)), 90)
            t.quiet(1.0, 10.0)
        if SETUP_KEYS in t.flat and USE_THE_DEMO not in t.flat:
            # Enter at each missing key's hidden question, as journey A does
            t.type("")
            deadline = time.monotonic() + 60
            while USE_THE_DEMO not in t.flat and time.monotonic() < deadline:
                t.quiet(1.0, 10.0)
                if USE_THE_DEMO not in t.flat and HIDDEN_QUESTION.search(t.flat.rstrip().rsplit("\n", 1)[-1]):
                    t.type("")
            t.until(USE_THE_DEMO, 60)
            t.quiet(1.0, 10.0)
        offered = USE_THE_DEMO in t.flat
        at = t.type("2") if offered else len(t.flat)
        t.quiet(3.0, 120.0)
        said = t.flat[at:]
        proposed = PROPOSE in said
        self.keep("B.1", offered=offered, chat=said, proposed=proposed, ran=self.one.ran(), refusals=self.m.refusals(),
                  file=self.one.text())
        if not proposed:
            # The chat's `2` proposed nothing, which B.1's tests say. So that the rest is still seen,
            # the copy is set up as the chat tells a person to: `poisson init`, at a terminal.
            self.detours["B.1"] = "the chat's `2` proposed no poisson.toml: the copy was set up with `poisson init`, which the chat names"
            t.type("/exit")
            t.end(30)
            self.m.up()
            self.term = self.m.terminal("init", cwd=self.one.folder)
            self.term.until(" 1 of 4", 300)
            self.term.quiet(1.0, 10.0)
            self.keep("B.1", init=self.term.flat, ran=self.one.ran(), refusals=self.m.refusals())
        # The repo has been read once the proposal is on screen: the planted lines come out now, so
        # the tree is the recorded one again before any plan is made from the written file.
        self.one.unplant()

    def _step_B_2(self) -> None:
        """`a` on blocks 1 to 3, with nobody to refuse at block 3, and the demo's cap typed at block 4."""
        t = self.term
        assert t is not None
        shown: list[dict[str, Any]] = []
        for index in range(1, 5):
            t.until(f" {index} of 4", 120)
            t.quiet(1.0, 10.0)
            shown.append({"block": index, "file_before": self.one.text(), "screen_at": len(t.flat)})
            if index == 3:                  # which customers must be refused is asked, and an answer needed
                t.until(REFUSED, 30)
                t.type("none")
                t.quiet(1.0, 10.0)
            t.key(b"a")
            if index == 4:
                t.until(CAP_PROMPT, 30)
                t.quiet(0.5, 5.0)
                shown[-1]["cap_asked"] = t.flat[shown[-1]["screen_at"]:]
                t.type("5.0")
            time.sleep(0.3)
        t.until(WROTE, 120)
        t.quiet(2.0, 60.0)
        self.keep("B.2", screen=t.flat, shown=shown, file=self.one.text(), state=self.one.state(), ran=self.one.ran())

    def _step_B_3(self) -> None:
        """`y` at the plan for one conversation; the dashboard on Changes with no baseline.

        The proposal has been checked against the demo's own file (B.2). The one conversation runs
        on the demo's own file, so the recording serves it: that file is laid back and accepted as
        it stands, and the conversation is planned in the chat the setup was written in, where the
        first run still owes it. (The plan the chat makes straight after the write is of the
        proposal, which leaves out what the read did not find, so it is not ready and asks nothing.)"""
        t = self.term
        assert t is not None
        wrote_at = t.flat.rfind(WROTE)
        after_write = t.flat[wrote_at:] if wrote_at >= 0 else ""
        lab = self.m.lab()
        put = lab.ask("PUT", f"/systems/{m.q(self.system)}/setup", {"text": self.one.shipped})
        assert put.status in (200, 201), f"the shipped setup was not accepted: {put.status} {put.raw[:400]!r}"
        asked = False
        if "B.1" not in self.detours and not t.ended:
            at = t.type("/plan smoke")
            asked = t.until(RUN_IT, 240, after=at)
            t.quiet(1.0, 5.0)
        if not asked:
            # The setup was not written in a chat, or the chat asked nothing: the one conversation
            # is planned in a chat opened in the copy, which B.3's tests say.
            self.detours["B.3"] = ("no plan for one conversation was asked in the chat the setup was written in: `/plan smoke` "
                                   "was typed in a chat opened in the copy")
            t.end(30)
            t = self.term = self.m.terminal(cwd=self.one.folder)
            t.until(re.compile(r"\S"), 60)
            t.quiet(2.0, 30.0)
            at = t.type("/plan smoke")
            assert t.until(RUN_IT, 240, after=at), f"`/plan smoke` asked nothing\n{self.screens()}"
            t.quiet(1.0, 5.0)
        self.keep("B.3", ran_before_run=self.one.ran())
        before = lab.jobs()
        at_y = t.type("y")
        self.starts += 1
        job = self.new_job(before)
        assert job is not None, f"`y` started no job\n{self.screens()}"
        done = lab.wait(job["name"], while_reading=[t])
        t.quiet(2.0, 30.0)
        opened = list(self.m.opened())
        browser = self.open_browser()
        if not opened:
            self.detours["B.3-browser"] = "the chat opened no browser: the dashboard was opened through a one-time code"
        browser.go(opened[0] if opened else lab.code_url())
        view = self.view("B.3")
        self.keep("B.3", asked=asked, plan_screen=t.flat[at:at_y], after_y=t.flat[at_y:], job=done, opened=opened, view=view,
                  file=self.one.text(), after_write=after_write)

    # ---- the coding agent's route, in the second copy

    def _step_B_4(self) -> None:
        """`poisson mcp install --for claude-code --skill` in the second copy."""
        before = {str(p) for p in self.m2.files()}
        done = self.m2.poisson("mcp", "install", "--for", "claude-code", "--skill", cwd=self.two.folder)
        after = {str(p) for p in self.m2.files()}
        config = self.two.folder / ".mcp.json"
        skill = sorted(str(p.relative_to(self.two.folder)) for p in (self.two.folder / ".claude").rglob("*") if p.is_file()) \
            if (self.two.folder / ".claude").is_dir() else []
        self.keep("B.4", ran=done.__dict__, new=sorted(after - before), config=config.read_text(encoding="utf-8") if config.is_file() else None,
                  skill_files=skill, skill_text="\n".join((self.two.folder / one).read_text(encoding="utf-8") for one in skill),
                  folder=str(self.two.folder), home=str(self.m2.home), root=str(self.m2.root))

    def _step_B_5(self) -> None:
        """The scripted client writes the file, checks it, and plans one conversation."""
        agent = self.agent = self.m2.agent(self.two.folder, CLIENT)
        written = marked(self.two.shipped)
        (self.two.folder / "poisson.toml").write_text(written, encoding="utf-8")
        checks: list[dict[str, Any]] = []
        for _ in range(5):
            got = agent.call("setup", {"check": True})
            checks.append(got)
            problems = ((got.get("doc") or {}).get("lists") or {}).get("problems")
            if problems == []:
                break
        plan = agent.call("plan", {"kind": "smoke"})
        lab = self.m2.lab()
        self.keep("B.5", written=written, checks=checks, plan=plan, jobs=lab.jobs(), registration=self.two.registration(),
                  accepted_file=(self.two.folder / ".poisson" / "lab" / "accepted.toml").is_file(), tools=agent.tools,
                  file=self.two.text())

    def _step_B_6(self) -> None:
        """`poisson approve <name>`: `a` on each decision, the cap typed, then `y`."""
        doc = self.seen["B.5"]["plan"].get("doc") or {}
        name = doc.get("name") or ((doc.get("approve_with") or {}).get("command") or "").split()[-1]
        assert name, f"the plan tool gave no plan name: {doc}"
        lab = self.m2.lab()
        before = lab.jobs()
        t = self.m2.terminal("approve", name, cwd=self.two.folder)
        self.term = t
        accepted: list[dict[str, Any]] = []
        while True:
            t.until(re.compile(r"a accept|Run it\?|not ready|nothing was written"), 120, after=accepted[-1]["at"] + 1 if accepted else 0)
            t.quiet(1.0, 10.0)
            tail = t.flat[accepted[-1]["at"] + 1:] if accepted else t.flat
            if "a accept" not in tail or len(accepted) >= 4:
                break
            jobs_now = len(lab.jobs())
            if not accepted:
                # a `y` while a decision is not accepted: it must be taken for nothing
                t.key(b"y")
                time.sleep(1.0)
                t.read(0.5)
                self.keep("B.6", y_in_walk={"jobs": len(lab.jobs()) - len(before), "asked": "Run it?" in t.flat})
            at = t.key(b"a")
            accepted.append({"at": at, "jobs": jobs_now, "screen": t.flat})
            time.sleep(0.5)
            t.read(0.5)
            if CAP_PROMPT in t.flat[at:]:
                t.type("5.0")
        asked_at = t.flat.find("Run it?")
        jobs_before_y = len(lab.jobs())
        at_y = t.key(b"y") if asked_at >= 0 else len(t.flat)
        if asked_at >= 0:
            self.starts += 1
        # the second copy's own machine: its jobs are not the first copy's
        job = self.new_job(before, seconds=60, machine=self.m2)
        done = lab.wait(job["name"], while_reading=[t]) if job else None
        t.end(60)
        browser = self.browser2 = m.Browser(self.m2.kept)
        opened = list(self.m2.opened())
        browser.go(opened[0] if opened else lab.code_url())
        browser.ready()
        view = dict(browser.page.evaluate(__import__("jn_run").VIEW) or {})
        view["tag"] = "B.6"
        self.views.append(view)
        self.keep("B.6", name=name, screen=t.flat, accepted=accepted, asked_at=asked_at, at_y=at_y, jobs_before_y=jobs_before_y, job=done,
                  view=view, opened=opened, file=self.two.text(), registration=self.two.registration(), state=self.two.state())

    # ---- back in the first copy

    def _step_B_7(self) -> None:
        """A comment and a hand-edited value planted and accepted; a scenario file added; `poisson`."""
        t = self.term
        if t is not None and not t.ended:
            t.end(30)
        for term in self.m.terms:
            if not term.ended:
                term.type("/exit")
                term.end(30)
        text = self.one.text() or ""
        assert HAND_FROM in text, f"the accepted file has no {HAND_FROM!r} to edit by hand"
        planted = text.replace(HAND_FROM, HAND_TO).replace("[cap]", f"{HAND_COMMENT}\n[cap]", 1)
        (self.one.folder / "poisson.toml").write_text(planted, encoding="utf-8")
        # accepted as it stands now, as a person does: `poisson init` in the folder, `a` at each block shown
        init = self.m.terminal("init", cwd=self.one.folder)
        for _ in range(4):
            if not init.until(re.compile(r"a accept|up to date|nothing was written|wrote poisson\.toml"), 60):
                break
            init.quiet(1.0, 5.0)
            if WROTE in init.flat or "up to date" in init.flat or init.child.poll() is not None:
                break
            init.key(b"a")
            time.sleep(0.5)
        init.until(re.compile(r"wrote poisson\.toml|up to date"), 60)
        init.end(30)
        # One change is accepted (B.9) only into a file a person accepted as it stands.
        assert WROTE in init.flat or "up to date" in init.flat, f"the hand-edited file was not accepted:\n{init.flat[-1500:]}"
        accepted_text = self.one.text()
        (self.one.folder / "scenarios" / "jn_add_bag.toml").write_text(EXTRA_SCENARIO, encoding="utf-8")
        lab = self.m.lab()
        plans_before = {p["name"] for p in lab.listed(f"/systems/{m.q(m.DEMO_SYSTEM)}/plans")} if lab.ask("GET", f"/systems/{m.q(m.DEMO_SYSTEM)}/plans").status == 200 else set()
        t = self.term = self.m.terminal(cwd=self.one.folder)
        t.until(re.compile(r"\S"), 60)
        t.quiet(3.0, 60.0)
        opening = t.flat
        at = t.type("/plan baseline")
        t.until(re.compile(r"Run it\?|not ready|refused|could not"), 240, after=at)
        t.quiet(1.0, 10.0)
        jobs = len(lab.jobs())
        at_n = t.type("")
        t.quiet(2.0, 10.0)
        plans = [p for p in lab.listed(f"/systems/{m.q(m.DEMO_SYSTEM)}/plans") if p["name"] not in plans_before] if lab.ask("GET", f"/systems/{m.q(m.DEMO_SYSTEM)}/plans").status == 200 else []
        plan = lab.get(f"/plans/{m.q(plans[0]['name'])}") if plans else None
        self.keep("B.7", planted=planted, init=init.flat, accepted=accepted_text, opening=opening, plan_screen=t.flat[at:at_n],
                  after_enter=t.flat[at_n:], plan=plan, jobs_before_enter=jobs, jobs_after_enter=len(lab.jobs()),
                  changes=lab.get(f"/systems/{m.q(self.system)}/setup/changes"))

    def _step_B_8(self) -> None:
        """The dashboard's Setup tab."""
        browser = self.open_browser()
        if not browser.page.url.startswith("http://localhost"):
            browser.go(self.m.lab().code_url())
        browser.go(self.m.lab().origin + f"/{m.q(self.system)}/setup")
        view = self.view("B.8")
        sheets = browser.page.evaluate("""() => [...document.querySelectorAll('[data-setup-change]')].map((e) => ({
            id: e.dataset.setupChange, text: (e.innerText || '').trim(),
            diff: ((e.querySelector('pre.diff') || {}).innerText || ''),
            buttons: [...e.querySelectorAll('button')].map((b) => (b.innerText || '').trim())}))""")
        tone = browser.page.evaluate("""() => { const c = document.querySelector('[data-tab="setup"] [data-tab-count]');
            return c ? {text: (c.innerText || '').trim(), tone: c.dataset.tone || null, colour: getComputedStyle(c).color} : null; }""")
        self.keep("B.8", view=view, sheets=sheets, tab=tone, before=self.one.state())

    def _step_B_9(self) -> None:
        """Accept."""
        assert self.browser is not None
        before = self.one.text() or ""
        self.click_text("Accept")
        with contextlib.suppress(Exception):
            self.browser.page.wait_for_function("() => (document.querySelector('main[data-page]') || {dataset: {}}).dataset.state === 'up-to-date'",
                                                timeout=30000)
        view = self.view("B.9")
        lab = self.m.lab()
        self.keep("B.9", view=view, before=before, after=self.one.text(), state=self.one.state(),
                  changes=lab.get(f"/systems/{m.q(self.system)}/setup/changes"))

    def end(self) -> None:
        self.keep("end", jobs=self.m.lab().jobs() if (self.m.lab_home / "service.address").is_file() else [],
                  jobs2=self.m2.lab().jobs() if (self.m2.lab_home / "service.address").is_file() else [],
                  refusals=self.m.refusals() + self.m2.refusals(), agent=self.agent.results if self.agent else [],
                  foreign=(self.browser.foreign if self.browser else []) + (self.browser2.foreign if self.browser2 else []),
                  browser_calls=(self.browser.calls if self.browser else []) + (self.browser2.calls if self.browser2 else []),
                  ran=self.one.ran() or self.two.ran())
        if self.browser2 is not None:
            self.browser2.close()
        with contextlib.suppress(Exception):
            self.files_after += [(str(p), p.read_bytes()) for p in self.m2.files() if p.stat().st_size < 50_000_000]
        with contextlib.suppress(Exception):
            self.final2 = self.read_final(self.m2)
        self.m2.close()
