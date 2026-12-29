"""`poisson init` on a repo its reader cannot finish alone, a repo with several possible entries,
and a repo laid out under `src/`.

- A proposal with a part missing (no entry, no scenario records, no model named) cannot be
  written. `init` says which part is missing and how to supply it before the first block is
  asked about, stops before the cap is asked for, and writes nothing. The server's refusal of
  such a text says the loader's reason.
- A function whose arguments fit neither kind of entry is left out when another fits. When
  several still fit, `init` asks which one by number, and the proposal is made for that one.
- A package under `src/` is imported from `src`: the proposal holds `pythonpath = ["src"]`.

Every repo here is made up, and nothing of one is run.
"""

from __future__ import annotations

from pathlib import Path

import pytest

import f9_repos as repos
import f9_support as s

TURN = '''"""A made-up desk agent. Made up."""
from agents import Agent, Runner

agent = Agent(name="desk", model={model})


def reply(history, message):
    result = Runner.run_sync(agent, history + [{{"role": "user", "content": message}}])
    return result.final_output
'''
LOOP = '''

def main():
    print(Runner.run_sync(agent, input("> ")).final_output)
'''
SECOND = '''

def reply_briefly(history, message):
    result = Runner.run_sync(agent, history + [{"role": "user", "content": "briefly: " + message}])
    return result.final_output
'''
RECORD = '{"id": "late-parcel", "input": "Order 9 is two weeks late.", "persona": "a customer in a hurry", "goal": "a refund"}\n'


def lay(folder: Path, files: dict[str, str]) -> repos.Repo:
    repo = repos.Repo(folder, "agents")
    for rel, text in files.items():
        repo.write(rel, text)
    repos.git(folder, "init", "-q", "-b", "main")
    repo.commit("the desk")
    return repo


def no_entry(folder: Path) -> repos.Repo:
    return lay(folder, {"app.py": 'print("no agent here")\n', "scenarios/desk.jsonl": RECORD})


def no_scenarios(folder: Path) -> repos.Repo:
    return lay(folder, {"turn.py": TURN.format(model='"gpt-4.1"')})


def no_model(folder: Path) -> repos.Repo:
    return lay(folder, {"turn.py": "import os\n" + TURN.format(model='os.environ["DESK_MODEL"]'), "scenarios/desk.jsonl": RECORD})


GAPS = {"entry": no_entry, "scenarios": no_scenarios, "model": no_model}
#: What `init` says is missing, and a word of how to supply it.
SAID = {"entry": ("no entry", "function"), "scenarios": ("no scenarios", "scenarios/"), "model": ("no model", "[model]")}
CANNOT = "poisson.toml cannot be written"
#: What `init` asks of a conversation's customers at the third block.
REFUSED = "type their numbers, or none:"


def _init(lab, repo: repos.Repo) -> s.Term:
    term = s.Term(["init", "--dir", str(repo.folder)], env=lab.environ(), cwd=repo.folder)
    term.read(quiet=1.5, limit=60)
    return term


# ---------------------------------------------------------------- what is missing is said

@pytest.mark.parametrize("gap", sorted(GAPS))
def test_init_says_what_is_missing_before_the_first_block_is_asked_about(served, tmp_path: Path, gap: str) -> None:
    """Before the first block's keys are offered, the missing part is named with how to supply it."""
    lab = served()
    repo = GAPS[gap](tmp_path / "desk")
    term = _init(lab, repo)
    try:
        first = s.plain(term.out)
        what, how = SAID[gap]
        assert CANNOT in first and what in first and how in first, first[-2500:]
        assert first.index(what) < first.index("a accept"), "the missing part is said after the first block is asked about"
    finally:
        term.close_input()
        term.end()


@pytest.mark.parametrize("gap", sorted(GAPS))
def test_init_stops_before_the_cap_when_the_file_could_not_be_written(served, tmp_path: Path, gap: str) -> None:
    """With every block accepted, the cap is never asked for: the command says what is missing
    and how to supply it, writes nothing and ends 1."""
    lab = served()
    repo = GAPS[gap](tmp_path / "desk")
    mark = lab.mark()
    term = _init(lab, repo)
    term.key("A")
    if gap == "model":                      # a conversation with a customer: who must be refused is asked
        term.wait_for(REFUSED)
        term.line("none")
    code = term.end()
    said = s.plain(term.out)
    assert s.CAP_PROMPT not in said, f"the cap was asked for:\n{said[-2000:]}"
    what, how = SAID[gap]
    tail = said[said.index("a accept"):]
    assert CANNOT in tail and what in tail and how in tail, tail[-2000:]
    assert "nothing was written" in tail
    assert "could not be read as a setup file" not in said
    assert not (repo.folder / "poisson.toml").exists() and "O12" not in lab.calls(since=mark)
    assert code == 1, code


def test_init_not_at_a_terminal_says_what_is_missing(served, tmp_path: Path) -> None:
    lab = served()
    repo = no_scenarios(tmp_path / "desk")
    done = s.poisson("init", "--dir", str(repo.folder), env=lab.environ(), cwd=repo.folder)
    assert CANNOT in done.stdout and "no scenarios" in done.stdout and "scenarios/" in done.stdout, done.stdout[-2000:]
    assert not (repo.folder / "poisson.toml").exists()


def test_init_on_a_whole_repo_says_nothing_is_missing(served, tmp_path: Path) -> None:
    lab = served()
    repo = repos.chat(tmp_path / repos.SYSTEM)
    term = _init(lab, repo)
    try:
        assert CANNOT not in s.plain(term.out)
    finally:
        term.close_input()
        term.end()


@pytest.mark.parametrize("gap, reason", [("entry", "[hosts] is missing."), ("scenarios", "[scenarios] is missing."),
                                         ("model", "simuser_model: missing.")])
def test_the_servers_refusal_of_a_setup_text_says_the_loaders_reason(served, tmp_path: Path, gap: str, reason: str) -> None:
    """`PUT /systems/{system}/setup` with a text the loader refuses answers `invalid_setup`, and
    its sentence holds the loader's reason."""
    lab = served()
    repo = GAPS[gap](tmp_path / "desk")
    name = lab.register(repo.folder)["name"]
    refused = lab.accept(name, s.accepted_text(s.propose(repo.folder)))
    assert refused.status == 400 and refused.json["reason"] == "invalid_setup", refused.json
    assert reason in refused.json["sentence"], refused.json["sentence"]
    assert not (repo.folder / "poisson.toml").exists()


# ---------------------------------------------------------------- which entry

def test_a_function_that_fits_neither_kind_is_left_out_when_another_fits(tmp_path: Path) -> None:
    """A terminal loop `main()` beside a turn function: only the turn function is an entry, and
    it is proposed."""
    repo = lay(tmp_path / "desk", {"turn.py": TURN.format(model='"gpt-4.1"') + LOOP, "scenarios/desk.jsonl": RECORD})
    proposal = s.propose(repo.folder)
    entries = [f["value"] for f in s.block(proposal, "system")["findings"] if f["what"] == "entry"]
    assert entries == ["turn:reply"], entries
    file = s.toml(s.accepted_text(proposal))
    assert file["entry"]["kind"] == "conversation" and file["conversation"]["turn_target"] == "turn:reply", file["entry"]


def test_a_function_that_fits_neither_kind_is_still_shown_when_it_is_the_only_one(tmp_path: Path) -> None:
    repo = lay(tmp_path / "desk", {"turn.py": TURN.format(model='"gpt-4.1"').split("def reply")[0] + LOOP.lstrip("\n")})
    entries = [f["value"] for f in s.block(s.propose(repo.folder), "system")["findings"] if f["what"] == "entry"]
    assert entries == ["turn:main"], entries


def two_fit(folder: Path) -> repos.Repo:
    return lay(folder, {"turn.py": TURN.format(model='"gpt-4.1"') + LOOP + SECOND, "scenarios/desk.jsonl": RECORD})


def test_a_proposal_can_be_made_for_one_of_several_entries(tmp_path: Path) -> None:
    repo = two_fit(tmp_path / "desk")
    lab = s.lab()
    bare = lab.propose(repo.folder)
    assert "turn_target" not in s.toml(s.accepted_text(bare)).get("conversation", {})
    chosen = lab.propose(repo.folder, entry="turn:reply_briefly")
    file = s.toml(s.accepted_text(chosen))
    assert file["conversation"]["turn_target"] == "turn:reply_briefly", file
    assert [f["value"] for f in s.block(chosen, "system")["findings"] if f["what"] == "entry"] == ["turn:reply_briefly"]


def test_init_asks_which_entry_by_number_and_writes_the_one_chosen(served, tmp_path: Path) -> None:
    """With two functions that fit, `init` lists them numbered and asks which; the number typed
    is the entry of the file it writes."""
    lab = served()
    repo = two_fit(tmp_path / "desk")
    term = _init(lab, repo)
    first = s.plain(term.out)
    assert "1  turn:reply" in first and "2  turn:reply_briefly" in first, first[-2000:]
    assert "main" not in first.split("which one")[0].split("could be the entry")[-1], "main() is offered as an entry"
    assert "a accept" not in first, "a block is asked about before the entry is chosen"
    term.line("7")
    assert "a accept" not in s.plain(term.out), "a number that names no entry was taken"
    term.line("2")
    term.wait_for("a accept")
    term.key("A")
    term.wait_for(REFUSED)
    term.line("none")
    term.wait_for(s.CAP_PROMPT)
    term.line("2.00")
    term.wait_for(s.WROTE)
    term.wait_for(s.RUN_IT)
    term.send("\r")
    term.end()
    written = s.toml((repo.folder / "poisson.toml").read_text(encoding="utf-8"))
    assert written["conversation"]["turn_target"] == "turn:reply_briefly", written


def test_init_not_at_a_terminal_lists_the_entries_to_choose_from(served, tmp_path: Path) -> None:
    lab = served()
    repo = two_fit(tmp_path / "desk")
    done = s.poisson("init", "--dir", str(repo.folder), env=lab.environ(), cwd=repo.folder)
    assert "1  turn:reply" in done.stdout and "2  turn:reply_briefly" in done.stdout, done.stdout[-2000:]
    assert not (repo.folder / "poisson.toml").exists()


# ---------------------------------------------------------------- a src layout

AGENTS_PY = '''"""The desk's agent. Made up."""
from agents import Agent

MODEL = "gpt-4.1"
desk = Agent(name="desk", model=MODEL)
'''
SRC_TURN = '''"""The desk's turn. Made up."""
from agents import Runner

from repair_desk.agents import desk


def reply(history, message):
    result = Runner.run_sync(desk, history + [{"role": "user", "content": message}])
    return result.final_output
'''
ALONE = '''"""The desk, in one file. Made up."""
from agents import Agent, Runner

desk = Agent(name="desk", model="gpt-4.1")


def reply(history, message):
    result = Runner.run_sync(desk, history + [{"role": "user", "content": message}])
    return result.final_output
'''


def test_a_src_layout_proposes_src_as_the_pythonpath_cited_at_the_entrys_imports(tmp_path: Path) -> None:
    repo = lay(tmp_path / "repair-desk", {"src/repair_desk/__init__.py": "", "src/repair_desk/agents.py": AGENTS_PY,
                                          "src/repair_desk/turn.py": SRC_TURN, "scenarios/desk.jsonl": RECORD})
    proposal = s.propose(repo.folder)
    file = s.toml(s.accepted_text(proposal))
    assert file["entry"].get("pythonpath") == ["src"], file["entry"]
    assert file["conversation"]["turn_target"] == "repair_desk.turn:reply"
    found = [f for f in s.block(proposal, "system")["findings"] if f["what"] == "pythonpath"]
    assert [f["value"] for f in found] == [["src"]], found
    line = repos.line_of(SRC_TURN, "from repair_desk.agents import desk")
    assert f"src/repair_desk/turn.py:{line}" in found[0]["cited"], found[0]["cited"]
    assert all(s.cite_exists(repo.folder, c) for c in found[0]["cited"])
    assert file["model"]["requested"] == "gpt-4.1"


def test_a_src_layout_with_no_import_of_its_own_package_still_proposes_src(tmp_path: Path) -> None:
    """One module under `src/` that imports nothing of its package is still imported from `src`:
    the line cited is the entry's own."""
    repo = lay(tmp_path / "repair-desk", {"src/repair_desk/__init__.py": "", "src/repair_desk/turn.py": ALONE,
                                          "scenarios/desk.jsonl": RECORD})
    proposal = s.propose(repo.folder)
    file = s.toml(s.accepted_text(proposal))
    assert file["entry"].get("pythonpath") == ["src"], file["entry"]
    found = [f for f in s.block(proposal, "system")["findings"] if f["what"] == "pythonpath"]
    assert found and found[0]["cited"] == [f"src/repair_desk/turn.py:{repos.line_of(ALONE, 'def reply')}"], found


def test_a_src_layout_proposal_loads_for_a_run(served, tmp_path: Path) -> None:
    """The proposed file passes the setup check, which holds it to the loader a run uses."""
    lab = served()
    repo = lay(tmp_path / "repair-desk", {"src/repair_desk/__init__.py": "", "src/repair_desk/agents.py": AGENTS_PY,
                                          "src/repair_desk/turn.py": SRC_TURN, "scenarios/desk.jsonl": RECORD})
    name = lab.register(repo.folder)["name"]
    lab.accept(name, s.accepted_text(s.propose(repo.folder))).must_be(200)


def test_a_package_at_the_top_still_writes_no_pythonpath(tmp_path: Path) -> None:
    repo = lay(tmp_path / "repair-desk", {"repair_desk/__init__.py": "", "repair_desk/agents.py": AGENTS_PY,
                                          "repair_desk/turn.py": SRC_TURN, "scenarios/desk.jsonl": RECORD})
    file = s.toml(s.accepted_text(s.propose(repo.folder)))
    assert "pythonpath" not in file["entry"], file["entry"]
