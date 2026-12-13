"""The blocks and the cap (F9.11 to F9.15, F9.24, F9.31).
Lanes U and C.

The commands run as `python -m poisson_labs` against the contract fixture served in this process
with F9's engines bound, reached through a recording proxy, so every call they send is seen
(`Served.calls()`). At a terminal they run in a pseudo-terminal and get one key at a time.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import f9_repos as repos
import f9_support as s

TITLES = {"system": ("system", "how the system is called"), "scenarios": ("scenarios",),
          "outcomes": ("outcomes", "not resolved"), "cap": ("cap", "spending cap")}
BAD_CAPS = ("", "0", "0.00", "-1.00", "two dollars", "2.0.0", "$")


# ---------------------------------------------------------------- F9.11: four blocks

@pytest.mark.parametrize("kind", ["chat", "agents", "anthropic", "unknown"])
def test_f9_11_a_proposal_has_four_blocks_in_order_and_two_confirm_markers(tmp_path: Path, kind: str) -> None:
    """F9.11: exactly four blocks in order, `system`, `scenarios`, `outcomes`, `cap`; blocks 2
    and 3 carry `# confirm` at the end of their first line; blocks 1 and 4 do not."""
    repo = repos.unknown(tmp_path / repos.SYSTEM) if kind == "unknown" else repos.BUILDERS[kind](tmp_path / repos.SYSTEM)
    proposal = s.propose(repo.folder)
    assert set(proposal) == {"schema", "system", "text", "blocks", "recordable", "keys", "read"}, sorted(proposal)
    assert [b["block"] for b in proposal["blocks"]] == list(s.BLOCKS)
    assert [b["confirm"] for b in proposal["blocks"]] == [False, True, True, False]
    lines = proposal["text"].splitlines()
    for one in proposal["blocks"]:
        assert set(one) == {"block", "key_lines", "confirm", "findings", "not_found"}, sorted(one)
        assert one["key_lines"] and all(line in lines for line in one["key_lines"]), one["block"]
        first = one["key_lines"][0]
        assert first.rstrip().endswith(s.CONFIRM) is one["confirm"], (one["block"], first)
        assert sum(s.CONFIRM in line for line in one["key_lines"]) == int(one["confirm"])
    assert proposal["text"].count(s.CONFIRM) == 2
    assert proposal["system"] == s.system_name(repo.folder) == repos.SYSTEM


def test_f9_11_every_table_belongs_to_its_block(tmp_path: Path) -> None:
    """Each table of the text is in one block's lines, the block its table belongs to."""
    repo = repos.chat(tmp_path / repos.SYSTEM)
    proposal = s.propose(repo.folder)
    owner: dict[str, str] = {}
    for one in proposal["blocks"]:
        for line in one["key_lines"]:
            if s.HEADER.match(line):
                assert owner.get(line, one["block"]) == one["block"], f"{line} is in two blocks"
                owner[line] = one["block"]
    for header in s.headers(proposal["text"]):
        assert header in owner, f"{header} is in no block"
        assert owner[header] == s.TABLE_BLOCK[s.table_of(header)], (header, owner[header])
    assert s.block(proposal, "cap")["key_lines"] == ["[cap]"], "the cap block is not the bare [cap] table"


# ---------------------------------------------------------------- F9.24, F9.31: what a change is

def _drifted(tmp_path: Path) -> tuple[repos.Repo, list[dict]]:
    """A repo set up by hand from its proposal, then moved in every way the reader reads."""
    repo = repos.agents(tmp_path / repos.SYSTEM)
    (repo.folder / "poisson.toml").write_text(s.accepted_text(s.propose(repo.folder)), encoding="utf-8")
    repo.commit("set up")
    app = repo.read("agent/app.py").replace(f'model="{repos.MODEL}"', 'model="gpt-4.1-mini"')
    app = app.replace("def answer(message):", "def reply_to(message):")
    app = app.replace('return {"status": "escalated"}', 'return {"status": "handed_over"}')
    app = app.replace("tools=[lookup_order, issue_refund]", "tools=[lookup_order, issue_refund, rebook_flight]")
    app = app.replace("\n\nshop = Agent(", "\n\n@function_tool\ndef rebook_flight(order_id: str) -> dict:\n    return {\"id\": order_id}\n\n\nshop = Agent(")
    repo.write("agent/app.py", app)
    repo.write("agent/helpers.py", '"""A helper of the agent. Made up."""\n\nfrom agent.app import shop\n')
    repo.write("scenarios/cases.jsonl", repo.read("scenarios/cases.jsonl") + repos.scenario_lines(("late-parcel",)))
    return repo, s.pending(repo.folder, None)


def test_f9_24_alters_is_meaning_for_the_four_meaning_keys_and_graph_for_the_map(tmp_path: Path) -> None:
    """F9.24: `alters` is `meaning` for `scenarios`, `outcomes`, `system.entry` and
    `system.model`, and `graph` for `agent.paths` and each `depends.<name>`."""
    _, changes = _drifted(tmp_path)
    keys = {c["key"] for c in changes}
    assert {"scenarios", "system.model", "system.entry", "outcomes"} <= keys, sorted(keys)
    assert any(k.startswith("depends.") for k in keys), sorted(keys)
    for change in changes:
        assert set(change) == {"key", "hunk", "evidence", "alters", "citation_only"}, sorted(change)
        key = change["key"]
        assert key in s.MEANING_KEYS or key == "agent.paths" or key.startswith("depends."), key
        assert change["alters"] == ("meaning" if key in s.MEANING_KEYS else "graph"), (key, change["alters"])


def test_f9_24_each_change_carries_its_sentence_first_then_its_findings(tmp_path: Path) -> None:
    """`evidence` is a list of `{what, value, cited}`; the first is `what: "change"` with the
    one line saying what moved; every other cites a line."""
    repo, changes = _drifted(tmp_path)
    assert changes
    for change in changes:
        first, *rest = change["evidence"]
        assert first["what"] == "change" and isinstance(first["value"], str) and first["value"], first
        assert set(first) == {"what", "value", "cited"}
        assert rest, f"{change['key']} has no finding behind it"
        for finding in rest:
            assert set(finding) == {"what", "value", "cited"} and finding["cited"], finding
            assert all(s.cite_exists(repo.folder, c) for c in finding["cited"]), finding


def test_f9_31_no_change_ever_names_the_cap(tmp_path: Path) -> None:
    """F9.31: the cap is never the subject of a change, even edited by hand."""
    repo, _ = _drifted(tmp_path)
    file = repo.folder / "poisson.toml"
    file.write_text(file.read_text(encoding="utf-8").replace("usd = 2.00", "usd = 9.00"), encoding="utf-8")
    for accepted in (None, s.digest(file.read_bytes())):
        for change in s.pending(repo.folder, accepted):
            assert change["key"] not in ("cap", "cap.usd"), change
            hunk = change["hunk"] or {"old": "", "new": ""}
            assert "[cap]" not in hunk["old"] + hunk["new"] and "usd =" not in hunk["old"] + hunk["new"], change


# ---------------------------------------------------------------- the terminal walk

def _init(lab, repo: repos.Repo) -> s.Term:
    term = s.Term(["init", "--dir", str(repo.folder)], env=lab.environ(), cwd=repo.folder)
    term.read(quiet=1.5, limit=60)
    return term


def _cap_asked(term: s.Term) -> None:
    term.wait_for(s.CAP_PROMPT)


def _no_file(repo: repos.Repo, lab, mark: int) -> None:
    assert not (repo.folder / "poisson.toml").exists(), "poisson.toml was written"
    assert "O12" not in lab.calls(since=mark), lab.calls(since=mark)


def test_f9_12_the_cap_block_holds_no_amount_on_screen(served, tmp_path: Path) -> None:
    """F9.12: the cap block holds no amount in the proposal and on the screen that shows it."""
    lab = served()
    repo = repos.chat(tmp_path / repos.SYSTEM)
    proposal = s.propose(repo.folder)
    cap = s.toml(s.unmarked(proposal["text"]))["cap"]
    assert cap == {}, f"the proposal's cap holds {cap}"
    term = _init(lab, repo)
    for _ in range(3):
        term.key("a")
    shown = s.plain(term.out)
    assert "[cap]" in shown
    after = shown[shown.rindex("[cap]"):]
    assert "usd" not in after.split(s.CAP_PROMPT)[0] and "2.00" not in after, after[:400]
    term.send("\x03")
    term.end()


@pytest.mark.parametrize("bad", BAD_CAPS)
def test_f9_12_a_on_the_cap_asks_for_an_amount_and_refuses_what_is_not_one(served, tmp_path: Path, bad: str) -> None:
    """F9.12: `a` on the cap block asks `cap, in dollars:`; an empty answer, zero, a negative
    amount and text that is not a money string are each refused and nothing is written."""
    lab = served()
    repo = repos.chat(tmp_path / repos.SYSTEM)
    mark = lab.mark()
    term = _init(lab, repo)
    for _ in range(3):
        term.key("a")
    term.key("a")
    _cap_asked(term)
    term.line(bad)
    term.read(quiet=1.0)
    _no_file(repo, lab, mark)
    term.send("\x03")
    term.end()
    _no_file(repo, lab, mark)


def test_f9_12_capital_a_stops_at_the_cap_block(served, tmp_path: Path) -> None:
    """F9.12: `A` accepts what remains but stops at the cap, asking for it."""
    lab = served()
    repo = repos.chat(tmp_path / repos.SYSTEM)
    mark = lab.mark()
    term = _init(lab, repo)
    term.key("A")
    _cap_asked(term)
    _no_file(repo, lab, mark)
    term.line("")
    term.read(quiet=1.0)
    _no_file(repo, lab, mark)
    term.send("\x03")
    term.end()
    _no_file(repo, lab, mark)


@pytest.mark.parametrize("skipped", s.BLOCKS)
def test_f9_13_a_skipped_block_at_first_setup_leaves_no_file_and_says_what_is_left(served, tmp_path: Path, skipped: str) -> None:
    """F9.13: with any block skipped no `poisson.toml` exists afterwards,
    and the command says which blocks are left."""
    lab = served()
    repo = repos.chat(tmp_path / repos.SYSTEM)
    mark = lab.mark()
    term = _init(lab, repo)
    last = 0
    for name in s.BLOCKS:
        if term.process.poll() is not None:
            break
        if name == skipped:
            last = len(term.out)
            term.key("s")
        elif name == "cap":
            term.key("a")
            _cap_asked(term)
            last = len(term.out)
            term.line("2.00")
        else:
            last = len(term.out)
            term.key("a")
    code = term.end()
    _no_file(repo, lab, mark)
    said = s.plain(term.out).lower()
    tail = s.plain(term.out[last:]).lower()
    assert any(word in tail for word in TITLES[skipped]), f"the left block {skipped} is not named:\n{tail[-1500:]}"
    assert s.WROTE not in said
    assert code in (0, 1), code


def test_f9_14_with_all_four_accepted_o12_is_sent_once_with_the_text_shown(served, tmp_path: Path) -> None:
    """F9.14: with all four accepted, O12 is sent once, the file on disk equals the text shown
    with the `# confirm` markers removed and the typed cap in place, and `wrote poisson.toml`
    is printed."""
    lab = served()
    repo = repos.chat(tmp_path / repos.SYSTEM)
    want = s.accepted_text(s.propose(repo.folder), "2.00")
    mark = lab.mark()
    term = _init(lab, repo)
    for _ in range(3):
        term.key("a")
    term.key("a")
    _cap_asked(term)
    term.line("2.00")
    term.wait_for(s.WROTE)
    # The plan for one conversation is asked about after the write: Enter starts nothing.
    term.wait_for(s.RUN_IT)
    term.send("\r")
    code = term.end()
    sent = lab.calls(since=mark)
    assert sent.count("O12") == 1 and "O24" not in sent, sent
    assert "O8" in sent and "O11" in sent and sent.index("O8") < sent.index("O11") < sent.index("O12"), sent
    assert (repo.folder / "poisson.toml").read_text(encoding="utf-8") == want
    o12 = [c for c in lab.proxy.seen[mark:] if s.call_id(c["method"], c["path"]) == "O12"][0]
    assert json.loads(o12["body"])["text"] == want
    assert code == 0
    record = s.registration(repo.folder)
    assert record["accepted_at"] is not None and record["setup_sha256"] == s.digest(want.encode("utf-8"))


def test_f9_14_capital_a_then_the_cap_writes_the_file_once(served, tmp_path: Path) -> None:
    lab = served()
    repo = repos.agents(tmp_path / repos.SYSTEM)
    want = s.accepted_text(s.propose(repo.folder), "12.50")
    mark = lab.mark()
    term = _init(lab, repo)
    term.key("A")
    _cap_asked(term)
    term.line("12.50")
    term.wait_for(s.WROTE)
    # The plan for one conversation is asked about after the write: Enter starts nothing.
    term.wait_for(s.RUN_IT)
    term.send("\r")
    term.end()
    assert lab.calls(since=mark).count("O12") == 1 and "O24" not in lab.calls(since=mark)
    assert (repo.folder / "poisson.toml").read_text(encoding="utf-8") == want


# ---------------------------------------------------------------- F9.15: not a terminal

@pytest.mark.parametrize("piped", ["", "a\na\na\na\n2.00\n", "A\n2.00\n"])
def test_f9_15_poisson_init_with_input_not_a_terminal_prints_and_writes_nothing(served, tmp_path: Path, piped: str) -> None:
    """F9.15: with standard input not a terminal, `poisson init` prints the proposal and writes
    nothing: no O12, O14 or O15 is sent, whatever is piped in."""
    lab = served()
    repo = repos.chat(tmp_path / repos.SYSTEM)
    proposal = s.propose(repo.folder)
    mark = lab.mark()
    done = s.poisson("init", "--dir", str(repo.folder), env=lab.environ(), cwd=repo.folder, stdin=piped)
    assert done.returncode == 0, done.stderr
    assert not {"O12", "O14", "O15"} & set(lab.calls(since=mark)), lab.calls(since=mark)
    assert not (repo.folder / "poisson.toml").exists()
    for line in s.block(proposal, "scenarios")["key_lines"][:1] + ["[cap]"]:
        assert line in done.stdout, f"{line!r} was not printed"


@pytest.mark.parametrize("piped", ["", "a\n", "A\n", "s\n"])
def test_f9_15_poisson_setup_with_input_not_a_terminal_prints_and_writes_nothing(served, tmp_path: Path, piped: str) -> None:
    """F9.15: `poisson setup` with pending changes and input not a terminal sends no O14 or O15
    and leaves the file and the skipped list as they were."""
    lab = served()
    repo = repos.chat(tmp_path / repos.SYSTEM)
    lab.up(repo.folder)
    repo.write("scenarios/cases.jsonl", repo.read("scenarios/cases.jsonl") + repos.scenario_lines(("late-parcel",)))
    before = s.snapshot(repo.folder)
    mark = lab.mark()
    done = s.poisson("setup", "--dir", str(repo.folder), env=lab.environ(), cwd=repo.folder, stdin=piped)
    assert done.returncode == 0, done.stderr
    assert not {"O12", "O14", "O15"} & set(lab.calls(since=mark)), lab.calls(since=mark)
    assert s.snapshot(repo.folder) == before
    assert "late-parcel" in done.stdout, "the pending change was not printed"


def test_f9_15_poisson_setup_says_up_to_date_and_with_no_file_names_init(served, tmp_path: Path) -> None:
    """`poisson setup`: with nothing pending, `up to date  poisson.toml matches this repo`; with
    no setup file, `next  poisson init`."""
    lab = served()
    repo = repos.chat(tmp_path / repos.SYSTEM)
    bare = s.poisson("setup", "--dir", str(repo.folder), env=lab.environ(), cwd=repo.folder)
    assert "next  poisson init" in bare.stdout, bare.stdout + bare.stderr
    lab.up(repo.folder)
    done = s.poisson("setup", "--dir", str(repo.folder), env=lab.environ(), cwd=repo.folder)
    assert done.returncode == 0 and s.UP_TO_DATE in done.stdout, done.stdout + done.stderr
