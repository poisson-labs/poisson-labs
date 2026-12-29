"""`/setup`: the setup review in the chat.

A setup file no person accepted as it stands is shown block by block, its two meaning blocks
marked `# confirm`; once each block shown is accepted, the text is written. Otherwise the changes
poisson.toml is behind this repo are shown one at a time, each with its evidence as `file:line`
and, when it alters what is measured, the words "changes what your results mean".

Keys, read one at a time from the terminal: `a` accepts (the whole file at the end of a walk, or
one change), `e` opens it in `$EDITOR` or `vi`, `s` skips (one change; at a walk, nothing is
written), `A` accepts all that remain. Only those keys write, and only at a terminal: in script
mode the review is shown and nothing is sent. Enter, Esc or Ctrl-C ends it with nothing more
written.
"""

from __future__ import annotations

import difflib
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Any
from urllib.parse import quote

from poisson_labs import _editor as editors
from poisson_labs import _first_rule as first_rule
from poisson_labs.chat import _text as text
from poisson_labs.chat._screen import BLANK, Item, clean

KEYS_LINE = "a accept · e edit · s skip · A accept all remaining"
WALK_HEAD = "poisson.toml has not been accepted by a person as it stands. accept it block by block:"
WALK_LEFT = "nothing was written. poisson.toml is accepted once each block shown is accepted."
WALK_PIPED = "nothing was written: the file's blocks are accepted at a terminal."
CHANGES_PIPED = "nothing was written: changes are accepted at a terminal."
NOTHING_MORE = "nothing more was written."
UP_TO_DATE = "poisson.toml matches this repo"
NO_FILE = "this folder has no poisson.toml yet, so there is nothing to review."
NO_SERVER = "The lab's local server could not be reached, so poisson.toml was not reviewed."
NOT_PLACED = "this change cannot be accepted as the file is now: skip it, or edit poisson.toml."
EDITED = "edited by hand. this change stays pending until the next look."
NO_EDITOR = "no editor: set $EDITOR, or edit poisson.toml yourself. this change stays pending."
CAP_PROMPT = "cap, in dollars:"
CAP_AGAIN = "a cap is an amount in dollars above zero, written with digits and at most one point."
CONFIRM = "   # confirm: Poisson cannot know this is right"
PROPOSE = "I read this repo and propose poisson.toml:"
FOUND = "found      {systems}, {scenarios}, {outcomes}"
PROPOSE_LEFT = "nothing was written. poisson.toml is written once all four blocks are accepted."
PROPOSE_PIPED = "nothing was written: the blocks are accepted at a terminal."
NOT_READ = "The repo could not be read, so nothing is proposed."
CAP_NO_DEFAULT = "the cap has no default: you type it."
#: How long the read of a repo may take before the chat stops waiting for it.
READ_SECONDS = 300.0


class Review:
    def __init__(self, session: Any) -> None:
        self.session = session

    def say(self, *items: Item) -> None:
        self.session.emit(list(items))

    def line(self, body: str, prefix: str = "") -> None:
        self.say(Item(prefix=prefix, text=clean(body), value=True, whole=True))

    # --- the command -----------------------------------------------------------------------------------

    def run(self, args: list[str]) -> None:
        session = self.session
        session.next = None
        if args:
            self.say(Item(text=text.takes_nothing("/setup")))
            return
        from poisson_labs.server import client as lab_client

        lab = lab_client.find("chat") if session.system else None
        if lab is None:
            self.say(Item(prefix=text.REFUSED.ljust(10) + "  ", text=NO_SERVER))
            return
        if not os.path.isfile(os.path.join(session.folder, "poisson.toml")):
            self.say(Item(text=NO_FILE))
            return
        from poisson_labs import setup_cli

        system = str(session.system)
        if setup_cli._unaccepted_system(lab, system):
            self._walk(lab, system)
        else:
            self._changes(lab, system)

    def _refused(self, reply: Any) -> None:
        self.session._lab_refused(reply)

    # --- a folder with no setup file -------------------------------------------------------------------

    def _proposal(self, lab: Any, system: str) -> dict[str, Any] | None:
        """The setup file the server's read of this repo proposes, with what each block was
        read from. The read runs none of the repo's code and calls no model."""
        import time

        job = lab.post(f"/systems/{quote(system, safe='')}/setup/proposals")
        name = job.body.get("name") if job.status == 202 and isinstance(job.body, dict) else None
        if not isinstance(name, str):
            self._refused(job)
            return None
        deadline = time.monotonic() + READ_SECONDS
        while time.monotonic() < deadline:
            held = lab.get(f"/jobs/{quote(name, safe='')}")
            body = held.body if held.ok and isinstance(held.body, dict) else {}
            if body.get("status") in ("done", "stopped", "failed"):
                proposal = (body.get("result") or {}).get("proposal") if isinstance(body.get("result"), dict) else None
                if body["status"] == "done" and isinstance(proposal, dict) and isinstance(proposal.get("text"), str):
                    return proposal
                break
            time.sleep(0.2)
        self.say(Item(prefix=text.REFUSED.ljust(10) + "  ", text=NOT_READ))
        return None

    @staticmethod
    def _found(blocks: dict[str, Any]) -> str:
        """How many systems, scenarios and outcomes the read found in the repo: a count of what
        it cites, so a value it only guessed is not counted."""
        def cited(block: str, what: str) -> int:
            return sum(1 for one in (blocks.get(block) or {}).get("findings") or []
                       if isinstance(one, dict) and one.get("what") == what and one.get("cited"))

        def things(n: int, one: str, many: str) -> str:
            return f"{n} {one if n == 1 else many}"

        return FOUND.format(systems=things(1, "system", "systems"), scenarios=things(cited("scenarios", "scenario"), "scenario", "scenarios"),
                            outcomes=things(cited("outcomes", "outcome"), "outcome", "outcomes"))

    def propose(self, lab: Any, system: str) -> bool:
        """The first run's `2`: this repo is read and a setup file proposed, block by block, each
        with its evidence as `file:line`, the two that decide what results mean marked
        `# confirm`, and the cap left for the person to type. The file is written once
        when all four are accepted, and never before. Gives back whether it was written."""
        from poisson_labs import setup_cli as cli
        from poisson_labs.setup import _must_refuse as must_refuse

        out = self.session.out
        proposal = self._proposal(lab, system)
        if proposal is None:
            return False
        blocks = {b.get("block"): b for b in proposal.get("blocks") or [] if isinstance(b, dict)}
        body = proposal["text"]
        parts = cli.split_blocks(body)
        self.say(Item(text=PROPOSE), Item(text=self._found(blocks), value=True, whole=True))
        problems = self._problems(lab, cli, system, body)
        cap: str | None = None
        all_rest = False
        ask_first_rule = first_rule.needed(proposal)
        for name in cli.BLOCKS:
            lines = (blocks.get(name) or {}).get("key_lines")
            if name == "outcomes" and ask_first_rule:
                copied = first_rule.to_copy(body)
                self._title(cli, name)
                self.say(Item(prefix="  ", text=first_rule.HEARD))
                if out.script:
                    self.say(*(Item(prefix="  ", text=one, value=True, whole=True) for one in copied))
                    continue
                phrase = out.read_line(f"  {first_rule.ASK}")
                if phrase is None:
                    self.say(BLANK, Item(text=PROPOSE_LEFT))
                    return False
                body = first_rule.begun(body, phrase)
                parts = cli.split_blocks(body)
                problems = self._problems(lab, cli, system, body)
                self._lines([one for one in parts[name] if one], blocks.get(name), None, found_all=True, problems=problems.get(name))
                if not phrase.strip():
                    self.say(Item(prefix="  ", text=first_rule.UNDER), BLANK, *(Item(prefix="    ", text=one, value=True, whole=True) for one in copied))
            elif name == "outcomes" and not out.script and (asked := must_refuse.to_ask(body)):
                self._title(cli, name)
                refused = self._must_be_refused(asked)
                if refused is None:
                    self.say(BLANK, Item(text=PROPOSE_LEFT))
                    return False
                body = must_refuse.begun(body, refused) or body
                parts = cli.split_blocks(body)
                problems = self._problems(lab, cli, system, body)
                self.say(BLANK)
                self._lines([one for one in parts[name] if one], blocks.get(name), None, problems=problems.get(name))
            else:
                self._block(cli, name, lines if isinstance(lines, list) else parts[name], blocks.get(name), None,
                            note=CAP_NO_DEFAULT if name == "cap" else None, problems=problems.get(name))
                if name == "outcomes" and must_refuse.to_ask(body):
                    self.say(Item(prefix="    ", text=must_refuse.AT_A_TERMINAL))
            if out.script:
                continue
            while True:
                choice = "a" if all_rest else self._key()
                if choice == "A":
                    all_rest, choice = True, "a"
                if choice == "e":
                    changed = self._edit_block("\n".join(parts[name]) + "\n")
                    if changed is not None:
                        body = body.replace("\n".join(parts[name]), changed.rstrip("\n"), 1)
                        parts = cli.split_blocks(body)
                        self._block(cli, name, parts[name], None, None)
                    continue
                if choice != "a":
                    self.say(BLANK, Item(text=PROPOSE_LEFT))
                    return False
                if name == "cap":
                    cap = self._cap()
                    if cap is None:
                        self.say(BLANK, Item(text=PROPOSE_LEFT))
                        return False
                break
        if out.script or cap is None:
            self.say(BLANK, Item(text=PROPOSE_PIPED))
            return False
        final = cli.with_cap(cli.unmarked(body), cap)
        wrote = lab.put(f"/systems/{quote(system, safe='')}/setup", {"text": final, **lab.decided_by()})
        if not wrote.ok:
            self._refused(wrote)
            for problem in (wrote.body or {}).get("problems") or [] if isinstance(wrote.body, dict) else []:
                self.line(f"line {problem.get('line')}  {problem.get('sentence')}", prefix="  ")
            return False
        self.say(BLANK, *(Item(text=line) for line in cli.wrote_lines(final)))
        return True

    def _must_be_refused(self, asked: list[tuple[str, str]]) -> list[str] | None:
        """The customers the person says must be refused, asked as `poisson init` asks it. An
        answer is needed: their numbers, or the word none. `None` at the end of input."""
        from poisson_labs.setup import _must_refuse as must_refuse

        self.say(Item(prefix="  ", text=must_refuse.COUNTED), BLANK,
                 *(Item(prefix="  ", text=clean(one), value=True, whole=True) for one in must_refuse.numbered(asked)), BLANK)
        while True:
            typed = self.session.out.read_line(f"  {must_refuse.ASK.rstrip()}")
            if typed is None:
                return None
            named = must_refuse.answered(typed, asked)
            if named is not None:
                self.say(*(Item(prefix="  ", text=clean(one), value=True, whole=True) for one in must_refuse.said(named)))
                return named

    # --- a file no person accepted ---------------------------------------------------------------------

    def _walk(self, lab: Any, system: str) -> None:
        from poisson_labs import setup_cli as cli

        session, out = self.session, self.session.out
        held = lab.get(f"/systems/{quote(system, safe='')}/setup")
        if not held.ok or not isinstance(held.body, dict) or not isinstance(held.body.get("text"), str):
            self._refused(held)
            return
        body = held.body["text"]
        # The checkout's copy of the accepted file is shown against only when it is the file
        # the lab's home holds as accepted. Otherwise every block is shown.
        accepted = cli.accepted_text(lab.folders().get(system), held.body)
        evidence: dict[str, Any] = {}
        try:
            from poisson_labs import setup as f9

            evidence = {b["block"]: b for b in f9.propose(session.folder)["blocks"]}
        except Exception:  # noqa: BLE001 - the evidence is shown when it can be read
            evidence = {}
        now = cli.split_blocks(body)
        has_cap = cli._has_cap(body)
        before = cli.split_blocks(accepted) if accepted is not None else None
        shown = list(cli.BLOCKS) if before is None else [
            b for b in cli.BLOCKS if now[b] != before[b] or any(cli._MARKER.search(one) for one in now[b]) or (b == "cap" and not has_cap)]
        self.say(Item(text=WALK_HEAD))
        cap: str | None = None
        all_rest = False
        for name in shown:
            diff = None
            if before is not None:
                diff = list(difflib.unified_diff(before[name], now[name], "accepted", "now", lineterm=""))[2:]
            self._block(cli, name, now[name], evidence.get(name), diff)
            if out.script:
                continue
            while True:
                choice = "a" if all_rest else self._key()
                if choice == "A":
                    all_rest, choice = True, "a"
                if choice == "e":
                    changed = self._edit_block("\n".join(now[name]) + "\n")
                    if changed is not None:
                        body = body.replace("\n".join(now[name]), changed.rstrip("\n"), 1)
                        now = cli.split_blocks(body)
                        self._block(cli, name, now[name], None, None)
                    continue
                if choice != "a":
                    self.say(BLANK, Item(text=WALK_LEFT))
                    return
                if name == "cap" and not has_cap:
                    cap = self._cap()
                    if cap is None:
                        self.say(BLANK, Item(text=WALK_LEFT))
                        return
                break
        if out.script:
            self.say(BLANK, Item(text=WALK_PIPED))
            return
        final = cli.unmarked(body)
        if cap is not None:
            final = cli.with_cap(final, cap)
        wrote = lab.put(f"/systems/{quote(system, safe='')}/setup", {"text": final, **lab.decided_by()})
        if not wrote.ok:
            self._refused(wrote)
            for problem in (wrote.body or {}).get("problems") or [] if isinstance(wrote.body, dict) else []:
                self.line(f"line {problem.get('line')}  {problem.get('sentence')}", prefix="  ")
            return
        self.say(BLANK, *(Item(text=line) for line in cli.wrote_lines(final)))

    @staticmethod
    def _problems(lab: Any, cli: Any, system: str, body: str) -> dict[str, list[dict[str, Any]]]:
        """The setup check's problems with the proposed file, each under the block its table
        belongs to: a decision the read did not find is a problem a run would meet, shown at that
        block. A check that cannot be made shows none."""
        held = lab.post("/setup/check", {"system": system, "text": body})
        found = (held.body or {}).get("problems") if held.ok and isinstance(held.body, dict) else None
        out: dict[str, list[dict[str, Any]]] = {}
        for one in found if isinstance(found, list) else []:
            if not isinstance(one, dict):
                continue
            key = one.get("key")
            table = key.split(".")[0] if isinstance(key, str) and key else ""
            out.setdefault(cli.TABLE_BLOCK.get(table, "system"), []).append(one)
        return out

    def _block(self, cli: Any, name: str, lines: list[str], block: Any, diff: list[str] | None, *, note: str | None = None,
               problems: list[dict[str, Any]] | None = None) -> None:
        self._title(cli, name)
        self._lines(lines, block, diff, note=note, problems=problems)

    def _title(self, cli: Any, name: str) -> None:
        index = cli.BLOCKS.index(name) + 1
        self.say(BLANK, Item(text=f" {index} of 4  {cli.TITLES[name]}" + (CONFIRM if name in ("scenarios", "outcomes") else "")))

    def _lines(self, lines: list[str], block: Any, diff: list[str] | None, *, note: str | None = None, found_all: bool = False,
               problems: list[dict[str, Any]] | None = None) -> None:
        """A block's lines, what each was read from, and what is wrong with it. `found_all` leaves out
        what the read did not find, where the person has since said it."""
        items = []
        for one in diff if diff is not None else lines:
            items.append(Item(prefix="  ", text=clean(one if diff is not None else f"+ {one}"), value=True, whole=True))
        if note is not None:
            items.append(Item(prefix="    ", text=note))
        if isinstance(block, dict):
            items += self._evidence(block.get("findings") or [], [] if found_all else block.get("not_found") or [])
        for problem in problems or []:
            at = problem.get("line")
            items.append(Item(prefix="    ", text=clean(f"problem  {'line ' + str(at) + '  ' if isinstance(at, int) else ''}"
                                                       f"{problem.get('sentence')}"), value=True, whole=True))
        self.say(*items)

    def _evidence(self, findings: list[Any], missing: list[Any]) -> list[Item]:
        items = []
        for found in findings:
            if not isinstance(found, dict):
                continue
            value = found.get("value")
            shown = value if isinstance(value, str) else value.get("id") if isinstance(value, dict) else value
            cited = ", ".join(str(c) for c in found.get("cited") or []) or "-"
            what = f"  {found['what']}" if isinstance(found.get("what"), str) else ""
            items.append(Item(prefix="    ", text=clean(f"{cited}{what}  {shown}"), value=True, whole=True))
        for gone in missing:
            if isinstance(gone, dict):
                items.append(Item(prefix="    ", text=clean(f"not found  {gone.get('what')}: looked for {gone.get('looked_for')}"),
                                  value=True, whole=True))
        return items

    def _cap(self) -> str | None:
        from poisson_labs import setup_cli as cli

        while True:
            typed = self.session.out.read_line(CAP_PROMPT)
            if typed is None or not typed.strip():
                return None
            if cli.MONEY.match(typed.strip()) and float(typed) > 0:
                return typed.strip()
            self.say(Item(prefix="  ", text=CAP_AGAIN))

    def _edit_block(self, body: str) -> str | None:
        editor = editors.command()
        if editor is None:
            self.say(Item(prefix="  ", text="no editor: set $EDITOR to edit a block here."))
            return None
        with tempfile.TemporaryDirectory(prefix="poisson-edit-") as folder:
            file = Path(folder) / "block.toml"
            file.write_text(body, encoding="utf-8")
            with self.session.out.outside():
                done = subprocess.run([*editor, str(file)], check=False)  # noqa: S603
            if done.returncode != 0:
                self.say(Item(prefix="  ", text="the editor stopped with an error. the block is as it was."))
                return None
            return file.read_text(encoding="utf-8")

    # --- the changes poisson.toml is behind ------------------------------------------------------------

    def _changes(self, lab: Any, system: str) -> None:
        session, out = self.session, self.session.out
        page = lab.get(f"/systems/{quote(system, safe='')}/setup/changes")
        if not page.ok or not isinstance(page.body, dict):
            self._refused(page)
            return
        applied = [a for a in page.body.get("applied") or [] if isinstance(a, dict)]
        items = [c for c in page.body.get("items") or [] if isinstance(c, dict)]
        if applied:
            self.say(Item(prefix="applied".ljust(10) + "  ",
                          text=f"{len(applied)} change{'s' if len(applied) != 1 else ''} that only moved a cited line"))
        if not items:
            self.say(Item(prefix="up to date".ljust(10) + "  ", text=UP_TO_DATE))
            return
        if out.script:
            for index, change in enumerate(items, start=1):
                self._change(index, len(items), change)
            self.say(BLANK, Item(text=CHANGES_PIPED))
            return
        from poisson_labs import setup_cli
        from poisson_labs.setup import _must_refuse as must_refuse

        all_rest = False
        # The file these changes were read against: an accept names it, as `poisson setup` does.
        shown = setup_cli.file_shown(lab, quote(system, safe=""))
        listed = setup_cli.file_text(lab, quote(system, safe=""))
        for index, change in enumerate(items, start=1):
            self._change(index, len(items), change)
            while True:
                choice = "a" if all_rest else self._key()
                if choice == "A":
                    all_rest, choice = True, "a"
                if choice == "e":
                    self._edit_file()
                    break
                if choice == "s":
                    done = lab.post(f"/systems/{quote(system, safe='')}/setup/changes/{quote(str(change.get('id')), safe='')}/skip",
                                    lab.decided_by())
                    self.line("skipped" if done.ok else done.sentence(), prefix="  ")
                    break
                if choice != "a":
                    self.say(Item(text=NOTHING_MORE))
                    return
                if change.get("hunk") is None:
                    self.say(Item(prefix="  ", text=NOT_PLACED))
                    all_rest = False
                    continue
                asked = must_refuse.to_ask_of(change, listed, lambda: setup_cli.file_text(lab, quote(system, safe="")))
                refused = self._must_be_refused(asked) if asked else []
                if refused is None:
                    self.say(BLANK, Item(text=NOTHING_MORE))
                    return
                done = lab.post(f"/systems/{quote(system, safe='')}/setup/changes/{quote(str(change.get('id')), safe='')}/accept",
                                {**lab.decided_by(), **setup_cli.file_named(shown), **({"must_be_refused": refused} if asked else {})})
                if not done.ok:
                    for line in setup_cli.accept_refused(done):
                        self.line(line, prefix="  ")
                    if setup_cli.accept_ends(done):
                        self.say(Item(text=NOTHING_MORE))
                        return
                    break
                self.line("accepted · wrote poisson.toml", prefix="  ")
                shown = setup_cli.file_shown(lab, quote(system, safe=""))
                break
        session.next = None

    def _change(self, index: int, total: int, change: dict[str, Any]) -> None:
        label = "changes what your results mean" if change.get("alters") == "meaning" else "changes the map"
        items = [BLANK, Item(text=f" {index} of {total}  {label}")]
        hunk = change.get("hunk")
        if hunk is None:
            items.append(Item(prefix="  ", text="Poisson could not place this change in poisson.toml as it is now."))
        else:
            items += [Item(prefix="  ", text=clean(one), value=True, whole=True) for one in str(hunk).splitlines()]
        evidence = [e for e in change.get("evidence") or [] if isinstance(e, dict)]
        items += self._evidence(evidence, [])
        self.say(*items)

    def _edit_file(self) -> None:
        editor = editors.command()
        if editor is None:
            self.say(Item(prefix="  ", text=NO_EDITOR))
            return
        with self.session.out.outside():
            subprocess.run([*editor, os.path.join(self.session.folder, "poisson.toml")], check=False)  # noqa: S603
        self.say(Item(prefix="  ", text=EDITED))

    # --- the keys --------------------------------------------------------------------------------------

    def _key(self) -> str:
        """One of `a`, `e`, `s`, `A` read from the terminal, or `""` for anything that ends the
        review (Enter, Esc, Ctrl-C, the end of input)."""
        return self.session.out.choose("  " + KEYS_LINE + "  ", "aesA")
