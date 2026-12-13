"""F7.36 and F7.37: the sandbox, and the sandbox's table of questions asked on it.

The sandbox is made by its own maker, `examples/downstream-sandbox/make_sandbox.py` in this
repo. Its path is read from the environment variable `POISSON_SANDBOX_MAKER`, as F6.35's
tests read it. With it unset these tests fail and say so; they never skip.

The rows are asked through F7's own functions, with the record written as `poisson mcp install`
writes it. Driving them from a coding agent is F7.38, a hands-on test.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tomllib
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

import f7_support as s
import f7_words as words
from f7_world import ACCEPTED, GIT_ENV, NOW, git, write

CHECKOUTS = ("cs-agents", "pricing-service", "booking-service", "cs-agents-today")
TOOLS = "python-backend/airline/tools.py"


class Sandbox:
    def __init__(self, root: Path, *options: str) -> None:
        maker = os.environ.get("POISSON_SANDBOX_MAKER")
        if not maker or not Path(maker).is_file():
            pytest.fail(
                "F7.36 and F7.37 need the sandbox's maker: set POISSON_SANDBOX_MAKER to the path of "
                "examples/downstream-sandbox/make_sandbox.py in this repo"
            )
        self.root = root / "sandbox"
        made = subprocess.run(
            [sys.executable, maker, str(self.root), *options],
            env={**os.environ, **GIT_ENV},
            cwd=str(root),
            capture_output=True,
            text=True,
            timeout=300,
        )
        assert made.returncode == 0, made.stdout + made.stderr
        self.said = made.stdout
        self.cs = self.root / "cs-agents"
        self.today = self.root / "cs-agents-today"
        self.pricing = self.root / "pricing-service"
        self.booking = self.root / "booking-service"

    def install(self) -> None:
        """The sandbox's first step: this checkout is `cs-agents`, and where the other two are."""
        written = s.lab().write_registration(
            str(self.cs / "poisson.toml"),
            here="cs-agents",
            repos={"pricing-service": str(self.pricing), "booking-service": str(self.booking)},
            accept=True,
            now=ACCEPTED,
        )
        assert isinstance(written, s.lab().Registration)

    def ask(self, asked: Any, *, at: Path | None = None) -> Any:
        return s.lab().answer(project=str(self.cs if at is None else at), setup=None, question=asked, now=NOW)


def checked(result: Any, root: Path, *, setup_changed: bool = False) -> Any:
    """Every answer on the sandbox says the fixed sentences for DWN1's document, and its `ran` line
    prints that document (row 13)."""
    result = s.answered(result)
    doc = s.doc_of(result)
    assert s.words_of(result) == words.expected_words(doc, setup_changed=setup_changed)
    assert s.lists_of(result) == words.expected_lists(doc)
    code, printed = s.run_ran(result.ran, root)
    assert printed == result.envelope + "\n"
    assert code == s.ran_code(1 if doc["asked"]["ask"] == "node" and doc["counts"]["not_on_map"] else 0)
    return result


# --- F7.36 ------------------------------------------------------------------------------------------


def test_f7_36_the_maker_writes_four_checkouts_each_with_one_commit_and_a_clean_tree(root: Path) -> None:
    sandbox = Sandbox(root)
    assert sorted(path.name for path in sandbox.root.iterdir()) == sorted(CHECKOUTS)
    for name in CHECKOUTS:
        folder = sandbox.root / name
        assert (folder / ".git").exists(), name
        assert git(folder, "rev-parse", "--show-toplevel").strip() == str(folder)
        assert git(folder, "rev-list", "--count", "HEAD").strip() == "1", name
        assert git(folder, "rev-parse", "--abbrev-ref", "HEAD").strip() == "main", name
        assert git(folder, "status", "--porcelain", "--ignored") == "", name
        assert git(folder, "remote") == "", name
    assert sorted(path.name for path in root.iterdir()) == ["home", "sandbox", "system-tmp"], "the maker wrote outside its folder"


def test_f7_36_the_checkouts_hold_what_section_12_says(root: Path) -> None:
    sandbox = Sandbox(root)
    for path in (
        sandbox.cs / "poisson.toml", sandbox.cs / TOOLS, sandbox.cs / "python-backend/airline/agents.py",
        sandbox.pricing / "app/routes.py", sandbox.pricing / "app/pricing.py",
        sandbox.booking / "app/routes.py", sandbox.booking / "README.md",
        sandbox.today / "poisson.toml", sandbox.today / TOOLS,
    ):  # fmt: skip
        assert path.is_file(), path
    demo = tomllib.loads((sandbox.cs / "poisson.toml").read_text(encoding="utf-8"))
    assert demo["system"]["name"] == "cs-agents"
    assert [one["id"] for one in demo["scenarios"]] == ["refund_request", "flight_cancellation"]
    kinds = sorted(table["kind"] for table in demo["depends"].values())
    assert kinds == ["agent", "model", "model", "service", "service"]
    assert {name for name, table in demo["depends"].items() if table["kind"] == "service"} == {"pricing", "booking"}
    assert demo["depends"]["pricing"]["repo"] == "pricing-service"
    assert demo["depends"]["booking"]["repo"] == "booking-service"
    agent = next(table for table in demo["depends"].values() if table["kind"] == "agent")
    assert agent["repo"] == "cs-agents" and "paths" not in agent
    today = tomllib.loads((sandbox.today / "poisson.toml").read_text(encoding="utf-8"))
    assert list(today["depends"]) == ["pricing"]
    assert today["depends"]["pricing"]["repo"] == "pricing-service"
    assert today["depends"]["pricing"].get("kind") != "agent"
    assert [one["id"] for one in today["scenarios"]] == ["refund_request", "flight_cancellation"]


def citations(value: Any) -> list[str]:
    found: list[str] = []
    if isinstance(value, dict):
        for key, held in value.items():
            if key in ("cited", "dependent", "dependency") and isinstance(held, list):
                found.extend(one for one in held if isinstance(one, str))
            else:
                found.extend(citations(held))
    return found


@pytest.mark.parametrize("which", ["cs-agents", "cs-agents-today"])
def test_f7_36_every_cited_path_is_there_and_every_cited_line_is_within_its_file(which: str, root: Path) -> None:
    sandbox = Sandbox(root)
    declared = tomllib.loads((sandbox.root / which / "poisson.toml").read_text(encoding="utf-8"))
    cited = citations(declared["depends"])
    assert cited
    for one in cited:
        repo, rest = one.split(":", 1)
        path, line = rest.rsplit(":", 1)
        folder = sandbox.root / (which if repo == "cs-agents" else repo)
        assert (folder / path).is_file(), one
        assert len((folder / path).read_text(encoding="utf-8").splitlines()) >= int(line) >= 1, one


def test_f7_36_the_sandbox_holds_no_key_and_nothing_that_runs_an_agent(root: Path) -> None:
    sandbox = Sandbox(root, "--with-runs")
    for folder, _, names in os.walk(sandbox.root):
        if os.sep + ".git" in folder:
            continue
        for name in names:
            assert not name.startswith(".env"), name
            text = Path(folder, name).read_text(encoding="utf-8", errors="replace")
            for sign in ("sk-", "api_key", "API_KEY", "import openai", "import anthropic"):
                assert sign not in text, f"{name} holds {sign}"


def test_f7_36_with_runs_the_runs_file_gives_the_demos_rows_and_says_they_are_made_up(root: Path) -> None:
    sandbox = Sandbox(root, "--with-runs")
    layer = s.dwn().read_layer(str(sandbox.cs / ".poisson" / "upstream" / "layer.json"))
    assert (layer.system, layer.environment) == ("cs-agents", "local")
    runs: dict[str, int] = {}
    reaching: dict[str, int] = {}
    for run in layer.runs:
        runs[run.scenario] = runs.get(run.scenario, 0) + run.count
        if "quote_refund" in run.tools:
            reaching[run.scenario] = reaching.get(run.scenario, 0) + run.count
    assert runs == {"refund_request": 24, "flight_cancellation": 24}
    assert reaching == {"refund_request": 22, "flight_cancellation": 9}
    assert "made up" in sandbox.said.lower() or "made-up" in sandbox.said.lower()
    assert git(sandbox.cs, "status", "--porcelain") == "", "the runs file shows as a change"
    assert len(s.SPY.writes) == 0, "the maker runs in its own process"
    assert not (sandbox.today / ".poisson").exists()


def test_f7_36_the_maker_ends_by_printing_the_install_command_for_each_checkout(root: Path) -> None:
    sandbox = Sandbox(root)
    assert sandbox.said.count("poisson mcp install") >= 2
    assert "--here cs-agents" in sandbox.said
    assert "made up" not in sandbox.said.lower(), "nothing was made up without --with-runs"
    assert not (sandbox.cs / ".poisson").exists()


def test_f7_36_big_adds_a_fifth_checkout(root: Path) -> None:
    sandbox = Sandbox(root, "--big")
    assert sorted(path.name for path in sandbox.root.iterdir()) == sorted([*CHECKOUTS, "big-system"])
    big = sandbox.root / "big-system"
    assert (big / "poisson.toml").is_file()
    assert git(big, "rev-list", "--count", "HEAD").strip() == "1"
    assert git(big, "status", "--porcelain") == ""


# --- F7.37 ------------------------------------------------------------------------------------------

NO_RUN_LINES = (
    ("unknown_no_runs", "2 scenarios: not known. No run has been recorded."),
    ("layer_none", "No run has been recorded here, so how often a scenario reaches a part is not known."),
)
ROW_1 = "This part reaches 1 tool. Of 2 scenarios: 0 reached, 0 not seen in recorded runs, 2 not known."


def test_f7_37_row_1_the_pricing_service_before_any_run(root: Path) -> None:
    sandbox = Sandbox(root)
    sandbox.install()
    result = checked(sandbox.ask(s.node("pricing")), root)
    assert result.words.headline == ROW_1
    for about, sentence in NO_RUN_LINES:
        assert s.line(result, about).sentence == sentence
    assert result.words.whole is True
    assert "reaches no scenario" not in " ".join(s.sentences(result))
    assert s.lists_of(result)["reaches"]["items"] == [{"node": "tool:quote_refund", "kind": "tool"}]


def test_f7_37_row_2_the_agents_model_by_its_alias(root: Path) -> None:
    sandbox = Sandbox(root)
    sandbox.install()
    result = checked(sandbox.ask(s.node("gpt-4.1-mini")), root)
    assert result.words.headline == (
        "This part reaches 1 agent and 2 tools. Of 2 scenarios: 2 reached, 0 not seen in recorded runs, 0 not known."
    )
    assert s.line(result, "core").sentence == (
        "The change is on every run's path, so every scenario is reached whether or not a run has been recorded."
    )
    items = s.lists_of(result)["scenarios"]["items"]
    assert len(items) == 2 and all(item["runs"] is None and item["reaching"] is None for item in items)


def test_f7_37_row_3_a_name_that_is_not_on_the_map(root: Path) -> None:
    sandbox = Sandbox(root)
    sandbox.install()
    result = checked(sandbox.ask(s.node("pricng")), root)
    assert result.words.headline == "That name is not on the map."
    assert s.lists_of(result)["not_on_map"]["items"] == [{"name": "pricng", "reason": "no_match", "nearest": ["pricing"]}]


def test_f7_37_row_4_a_file_of_the_agents_own_just_edited(root: Path) -> None:
    sandbox = Sandbox(root)
    sandbox.install()
    write(sandbox.cs / TOOLS, (sandbox.cs / TOOLS).read_text(encoding="utf-8") + "# edited\n")
    result = checked(sandbox.ask(s.files(TOOLS)), root)
    assert result.words.headline.startswith("This file reaches ")
    assert result.words.headline.endswith(" Of 2 scenarios: 2 reached, 0 not seen in recorded runs, 0 not known.")
    assert "core" in s.abouts(result)
    assert [item["node"] for item in s.lists_of(result)["changed"]["items"]] == ["agent:cs-agents"]


def test_f7_37_row_5_the_uncommitted_changes_with_the_pricing_service_edited(root: Path) -> None:
    sandbox = Sandbox(root)
    sandbox.install()
    write(sandbox.pricing / "app" / "pricing.py", "# edited\n")
    result = checked(sandbox.ask(s.working_tree()), root)
    assert result.words.headline == (
        "The uncommitted changes reach 1 tool. Of 2 scenarios: 0 reached, 0 not seen in recorded runs, 2 not known."
    )
    for about, sentence in NO_RUN_LINES:
        assert s.line(result, about).sentence == sentence
    assert s.doc_of(result)["counts"]["repos"]["looked_at"] == 3
    assert result.words.whole is True


def test_f7_37_row_6_the_same_question_with_nothing_edited(root: Path) -> None:
    sandbox = Sandbox(root)
    sandbox.install()
    result = checked(sandbox.ask(s.working_tree()), root)
    assert result.words.headline == "Nothing has changed in the repos Poisson read."
    assert result.words.whole is True


def test_f7_37_row_7_a_pull_request_in_the_pricing_service_against_main(root: Path) -> None:
    sandbox = Sandbox(root)
    sandbox.install()
    git(sandbox.pricing, "checkout", "-q", "-b", "faster-quotes")
    write(sandbox.pricing / "app" / "pricing.py", "# edited\n")
    git(sandbox.pricing, "add", "-A")
    git(sandbox.pricing, "commit", "-q", "-m", "an edit")
    result = checked(sandbox.ask(s.pull_request(repo="pricing-service", base="main")), root)
    assert result.words.headline == (
        "This pull request reaches 1 tool. Of 2 scenarios: 0 reached, 0 not seen in recorded runs, 2 not known."
    )
    for about, sentence in NO_RUN_LINES:
        assert s.line(result, about).sentence == sentence
    refused = s.refused(sandbox.ask(s.pull_request(repo="pricing-service")))
    assert refused.reason == "base_unknown"
    assert refused.sentence == (
        "No base was named, and this clone records no default branch for its remote. Name the base."
    )


def test_f7_37_row_8_the_pricing_service_with_recorded_runs(root: Path) -> None:
    sandbox = Sandbox(root, "--with-runs")
    sandbox.install()
    result = checked(sandbox.ask(s.node("pricing")), root)
    assert result.words.headline == (
        "This part reaches 1 tool. Of 2 scenarios: 2 reached, 0 not seen in recorded runs, 0 not known."
    )
    counted = {item["scenario"]: (item["reaching"], item["runs"]) for item in s.lists_of(result)["scenarios"]["items"]}
    assert counted == {"refund_request": (22, 24), "flight_cancellation": (9, 24)}
    read = s.line(result, "layer_read").sentence
    assert read.startswith("Run counts come from 48 runs recorded between ")
    assert read.endswith(". They are history, not runs of this change.")
    assert s.line(result, "reached").sentence == "2 scenarios are reached."


def test_f7_37_row_9_with_runs_and_the_agents_own_code_edited(root: Path) -> None:
    sandbox = Sandbox(root, "--with-runs")
    sandbox.install()
    before = checked(sandbox.ask(s.node("pricing")), root)
    assert "core_time_now" not in s.abouts(before)
    write(sandbox.cs / TOOLS, (sandbox.cs / TOOLS).read_text(encoding="utf-8") + "# edited\n")
    result = checked(sandbox.ask(s.node("pricing")), root)
    assert result.words.headline == before.words.headline
    assert s.lists_of(result)["scenarios"] == s.lists_of(before)["scenarios"]
    assert s.line(result, "core_time_now").sentence == (
        "The agent or a core part has uncommitted changes, or that could not be checked, so runs "
        "recorded before now are not taken as proof of 'not seen'."
    )


def test_f7_37_row_10_todays_setup_file_and_the_agents_own_code_is_not_known_never_nothing(root: Path) -> None:
    sandbox = Sandbox(root)
    s.lab().write_registration(str(sandbox.today / "poisson.toml"), here="cs-agents", repos={}, accept=True, now=ACCEPTED)
    write(sandbox.today / TOOLS, (sandbox.today / TOOLS).read_text(encoding="utf-8") + "# edited\n")
    result = checked(sandbox.ask(s.files(TOOLS), at=sandbox.today), root)
    assert result.words.headline == (
        "What this file reaches is not known: 1 file changed in a repo that poisson.toml does not describe."
    )
    assert result.words.whole is False
    for sentence in s.sentences(result):
        assert "nothing" not in sentence.lower() and "reaches none" not in sentence and "no scenario" not in sentence
    tree = checked(sandbox.ask(s.working_tree(), at=sandbox.today), root)
    assert tree.words.headline.startswith("What the uncommitted changes reach is not known: 1 file changed")


def test_f7_37_row_11_todays_setup_file_with_no_here_the_working_tree_is_refused(root: Path) -> None:
    sandbox = Sandbox(root)
    s.lab().write_registration(str(sandbox.today / "poisson.toml"), here=None, repos={}, accept=True, now=ACCEPTED)
    write(sandbox.today / TOOLS, "# edited\n")
    result = s.refused(sandbox.ask(s.working_tree(), at=sandbox.today))
    assert (result.error, result.reason) == ("refused", "repo_unknown")
    assert result.sentence == (
        "Poisson does not know which repo this checkout is, so it will not answer from the working tree "
        "or a pull request. It does not guess from a folder's name."
    )
    assert result.next == "poisson mcp install --here NAME"
    assert all(call["home"] is None for call in s.SPY.calls), "the checkout was taken to be some repo"
    assert s.run_ran(result.ran, root) == (s.ran_code(4), "")


@pytest.mark.parametrize("kind", ["node", "files", "working_tree"])
def test_f7_37_row_12_an_edit_to_poisson_toml_is_said_under_every_answer(kind: str, root: Path) -> None:
    sandbox = Sandbox(root)
    sandbox.install()
    setup = sandbox.cs / "poisson.toml"
    setup.write_bytes(setup.read_bytes() + b"\n")
    asked = {"node": s.node("pricing"), "files": s.files(("pricing-service", "app/pricing.py")), "working_tree": s.working_tree()}[kind]
    result = checked(sandbox.ask(asked), root, setup_changed=True)
    line = s.line(result, "setup_changed")
    assert line.sentence == "poisson.toml has changed since it was accepted on this machine."
    assert line.next == "poisson mcp install --accept"


def test_f7_37_row_13_the_ran_line_under_an_answer_prints_the_same_document(root: Path) -> None:
    sandbox = Sandbox(root, "--with-runs")
    sandbox.install()
    for asked in (s.node("pricing"), s.files(TOOLS), s.working_tree()):
        result = s.answered(sandbox.ask(asked))
        assert result.ran.startswith("poisson-graph downstream ")
        assert s.run_ran(result.ran, sandbox.booking) == (0, result.envelope + "\n")
