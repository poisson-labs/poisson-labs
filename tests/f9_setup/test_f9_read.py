"""The read (F9.1 to F9.10, F9.41). Lanes U and G.

The reader is asked on made-up repos (`f9_repos`). What it opened, started and imported is seen
from a child Python under an audit hook, so nothing here trusts the reader's own account.
"""

from __future__ import annotations

import ast
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import f9_repos as repos
import f9_support as s

FIXTURES = ("chat", "agents", "anthropic", "unknown", "customer")
NETWORK_MODULES = ("socket", "ssl", "http", "urllib", "urllib3", "requests", "httpx", "aiohttp", "websocket", "websockets",
                   "ftplib", "smtplib", "telnetlib", "xmlrpc", "imaplib", "poplib", "nntplib", "asyncio.streams")


def build(kind: str, folder: Path, **options):
    if kind == "unknown":
        return repos.unknown(folder, **options)
    if kind == "customer":
        return repos.with_customer(folder, fixed_address=True, **options)
    return repos.BUILDERS[kind](folder, **options)


def sources() -> dict[str, str]:
    """Every source file of `poisson_labs.setup` and `poisson_labs.setup_skill`."""
    out = {}
    for name in (s.SETUP, s.SKILL):
        module = s.lab(name)
        file = Path(module.__file__)
        files = sorted(file.parent.rglob("*.py")) if file.name == "__init__.py" else [file]
        out.update({str(p): p.read_text(encoding="utf-8") for p in files})
    assert out
    return out


# ---------------------------------------------------------------- F9.1: no network

@pytest.mark.parametrize("kind", FIXTURES)
def test_f9_1_propose_and_pending_run_to_the_end_with_the_network_made_to_raise(tmp_path: Path, kind: str) -> None:
    """F9.1: with connect, bind, listen and name lookup made to raise, `propose` and `pending`
    run to the end on every fixture."""
    repo = build(kind, tmp_path / repos.SYSTEM)
    with s.no_network() as tried:
        proposal = s.propose(repo.folder)
        (repo.folder / "poisson.toml").write_text(s.accepted_text(proposal), encoding="utf-8")
        s.pending(repo.folder, None)
        s.pending(repo.folder, s.digest((repo.folder / "poisson.toml").read_bytes()))
    assert tried == [], f"the network was tried: {tried}"
    assert proposal["schema"] == s.PROPOSAL_SCHEMA


def test_f9_1_the_modules_source_imports_no_network_module_and_no_http_client() -> None:
    """F9.1: the module's source imports no network module and no HTTP client."""
    for path, text in sources().items():
        for node in ast.walk(ast.parse(text)):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else \
                [node.module or ""] if isinstance(node, ast.ImportFrom) and node.level == 0 else []
            for name in names:
                assert not any(name == bad or name.startswith(bad + ".") for bad in NETWORK_MODULES), f"{path} imports {name}"
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "__import__":
                raise AssertionError(f"{path} imports by name at run time")
        assert "importlib.import_module(" not in text or "poisson_labs" in text.split("importlib.import_module(", 1)[1][:40], path


def test_f9_1_a_child_tries_no_network_on_any_fixture(tmp_path: Path) -> None:
    """F9.1, seen from outside: the read in a child process opens no socket and looks up no name."""
    for kind in FIXTURES:
        repo = build(kind, tmp_path / kind / repos.SYSTEM)
        assert s.watched(repo.folder)["seen"]["net"] == [], kind


# ---------------------------------------------------------------- F9.2: nothing of the repo runs

def test_f9_2_a_booby_trapped_repo_gives_the_same_proposal_and_runs_nothing(tmp_path: Path) -> None:
    """F9.2: a fixture whose every Python file raises at import and writes a marker file when
    run gives the same proposal as the plain repo, and no marker file exists."""
    marker = tmp_path / "MARKER-ran"
    plain = repos.chat(tmp_path / "plain" / repos.SYSTEM)
    trapped = repos.booby_trapped(tmp_path / "trapped" / repos.SYSTEM, marker)
    want = s.propose(plain.folder)
    seen = s.watched(trapped.folder)
    assert not marker.exists(), "a file of the repo was run"
    assert seen["out"] == want, "the trapped repo's proposal differs from the plain one's"
    for module in seen["seen"]["import"]:
        assert module.split(".")[0] not in ("agent", "sim", "conftest", "setup", "scenarios"), f"the repo's {module} was imported"
    for started in seen["seen"]["start"]:
        assert Path(started[0]).name.startswith("git"), f"a program other than git was started: {started}"
    assert not marker.exists()


def test_f9_2_the_modules_source_never_imports_or_executes_a_repos_file() -> None:
    """F9.2: no `exec`, `eval`, `compile` to run, `runpy`, `importlib` loader of a path, or
    interpreter started on a repo's file."""
    for path, text in sources().items():
        tree = ast.parse(text)
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                func = node.func
                name = func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else ""
                assert name not in ("exec", "eval", "execfile", "run_path", "run_module", "spec_from_file_location",
                                    "exec_module", "load_module", "SourceFileLoader"), f"{path}: {name}()"
        assert "runpy" not in text and "sys.executable" not in text, path


# ---------------------------------------------------------------- F9.3: only git (lane G)

def _git_words(argv: list[str]) -> str | None:
    words = list(argv[1:])
    while words and words[0].startswith("-"):
        flag = words.pop(0)
        if flag in ("-C", "-c") and words:
            words.pop(0)
    return words[0] if words else None


@pytest.mark.parametrize("call", ["propose", "pending"])
def test_f9_3_in_a_checkout_the_only_program_started_is_git_ls_files_or_rev_parse(tmp_path: Path, call: str) -> None:
    """F9.3: the only program started is `git`, with `ls-files` or `rev-parse`."""
    repo = repos.chat(tmp_path / repos.SYSTEM)
    if call == "pending":
        (repo.folder / "poisson.toml").write_text(s.accepted_text(s.propose(repo.folder)), encoding="utf-8")
    started = s.watched(repo.folder, call)["seen"]["start"]
    assert started, "a checkout was read without asking git which files it holds"
    for argv in started:
        assert Path(argv[0]).name == "git", f"started {argv}"
        assert _git_words(argv) in ("ls-files", "rev-parse"), f"git {_git_words(argv)} was run"
    lists = [a for a in started if _git_words(a) == "ls-files"]
    assert any({"-c", "-o", "--exclude-standard"} <= set(a) or "-co" in a for a in lists), started


@pytest.mark.parametrize("call", ["propose", "pending"])
def test_f9_3_in_a_folder_that_is_no_checkout_no_program_is_started(tmp_path: Path, call: str) -> None:
    """F9.3: in a folder that is no checkout no program is started, and the folder is walked."""
    repo = repos.chat(tmp_path / repos.SYSTEM, checkout=False)
    if call == "pending":
        (repo.folder / "poisson.toml").write_text(s.accepted_text(s.propose(repo.folder)), encoding="utf-8")
    seen = s.watched(repo.folder, call)
    assert seen["seen"]["start"] == [], seen["seen"]["start"]
    if call == "propose":
        assert repo.lines["entry"] in s.citations(seen["out"]), "the walked folder's entry was not found"


def test_f9_3_an_untracked_file_is_read_and_an_ignored_one_is_not(tmp_path: Path) -> None:
    """The files read in a checkout: tracked, and untracked but not ignored."""
    repo = repos.chat(tmp_path / repos.SYSTEM)
    repo.write("evals/new.jsonl", repos.scenario_lines(("late-parcel",)))
    repo.write(".gitignore", ".env\n.venv/\nignored/\n")
    repo.write("ignored/more.jsonl", repos.scenario_lines(("never-read",)))
    cited = s.citations(s.propose(repo.folder))
    assert any(c.startswith("evals/new.jsonl:") for c in cited)
    assert not any(c.startswith("ignored/") for c in cited)


# ---------------------------------------------------------------- F9.4: .env

def test_f9_4_a_dot_env_files_values_appear_nowhere_and_its_names_are_keys(tmp_path: Path) -> None:
    """F9.4: a `.env` file's right-hand sides appear in no finding and no proposal; its variable
    names appear in `keys`."""
    repo = repos.chat(tmp_path / repos.SYSTEM)
    repo.write(".env.local", f"SHOP_EXTRA_SECRET=F9-ENV-VALUE-local-77\n")
    proposal = s.propose(repo.folder)
    (repo.folder / "poisson.toml").write_text(s.accepted_text(proposal), encoding="utf-8")
    repo.write(".env", repo.read(".env") + "SHOP_NEW_TOKEN=F9-ENV-VALUE-new-88\n")
    changes = s.pending(repo.folder, None)
    blob = json.dumps(proposal) + json.dumps(changes)
    for marker in (*repos.ENV_MARKERS, "F9-ENV-VALUE-local-77", "F9-ENV-VALUE-new-88"):
        assert marker not in blob, f"a .env value is in what the read gave: {marker}"
    for name in (*repos.ENV_NAMES, "SHOP_EXTRA_SECRET"):
        assert name in proposal["keys"], f"{name} is not in keys: {proposal['keys']}"
    assert not any(c.startswith(".env") for c in s.citations(proposal) + s.citations(changes)), "a .env line was cited"
    assert all(isinstance(k, str) for k in proposal["keys"]) and proposal["keys"] == sorted(set(proposal["keys"]))


def test_f9_4_nothing_the_server_writes_or_logs_holds_a_dot_env_value(served, tmp_path: Path) -> None:
    """F9.4: through the server (O8, O11, O12, O13): no log line and no file written holds a
    marker."""
    lab = served()
    repo = repos.chat(tmp_path / repos.SYSTEM)
    name = lab.register(repo.folder)["name"]
    job = lab.api.post(f"/systems/{name}/setup/proposals").must_be(202).json
    from poisson_contract_tests.tests.support import wait

    ended = wait(lab.api, job["name"])
    assert ended["status"] == "done", ended
    lab.accept(name, s.accepted_text(ended["result"]["proposal"])).must_be(200)
    lab.changes(name)
    lines = [l["line"] for l in lab.api.items(f"/jobs/{job['name']}/log")]
    written = {**{f"home/{k}": v for k, v in s.snapshot(lab.home).items()},
               **{k: v for k, v in s.snapshot(repo.folder).items() if not k.startswith(".env")}}
    for marker in repos.ENV_MARKERS:
        assert all(marker not in line for line in lines)
        assert [k for k, v in written.items() if marker.encode() in v] == []
        assert marker not in json.dumps(ended)


# ---------------------------------------------------------------- F9.5: what is never opened

@pytest.mark.parametrize("checkout", [True, False], ids=["checkout", "no checkout"])
def test_f9_5_big_binary_linked_and_skipped_folders_are_never_opened(tmp_path: Path, checkout: bool) -> None:
    """F9.5: a file over 1,000,000 bytes, a binary file (known by its name), a file
    reached through a link out of the folder, and every file under `.git`, `.poisson`, a virtual
    environment and the Prove store are not opened; a data file holding NUL bytes gives nothing."""
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "far.jsonl").write_text(repos.scenario_lines(("from-outside",)), encoding="utf-8")
    repo = repos.chat(tmp_path / repos.SYSTEM, checkout=checkout)
    big = repos.scenario_lines(("big-one",))
    repo.write("scenarios/big.jsonl", big + " " * (1_000_001 - len(big)))
    for binary in ("scenarios/blob.pkl", "scenarios/blob.png", "agent/native.so", "scenarios/rows.parquet"):
        (repo.folder / binary).write_bytes(b'{"id": "binary-one", "input": "x"}\x00\x01\x02' * 10)
    (repo.folder / "scenarios" / "nul.json").write_bytes(b'{"id": "nul-one", "input": "x"}\x00\x01\x02')
    os.symlink(outside / "far.jsonl", repo.folder / "scenarios" / "far.jsonl")
    os.symlink(outside, repo.folder / "linked")
    client = repos.CHAT_APP.format(client_args="", model="gpt-planted", tool_list="lookup_order")
    for skipped in ((".git/hooks/agent.py",) if checkout else ()) + (".poisson/lab/agent.py", ".venv/lib/agent.py", "venv/lib/agent.py",
                    "node_modules/x/agent.py", "__pycache__/agent.py", "prove-runs/agent.py"):
        repo.write(skipped, client)
    seen = s.watched(repo.folder)
    root = os.path.realpath(repo.folder)
    opened = [os.path.realpath(p) for p in seen["seen"]["open"]]
    inside = [os.path.relpath(p, root) for p in opened if p.startswith(root + os.sep)]
    for rel in inside:
        parts = Path(rel).parts
        assert not set(parts) & {".git", ".poisson", ".venv", "venv", "node_modules", "__pycache__", "prove-runs"}, f"opened {rel}"
        assert rel not in ("scenarios/big.jsonl", "scenarios/blob.pkl", "scenarios/blob.png", "agent/native.so",
                           "scenarios/rows.parquet"), f"opened {rel}"
    assert not any(p.startswith(os.path.realpath(outside)) for p in opened), "a file out of the folder was opened"
    blob = json.dumps(seen["out"])
    for word in ("big-one", "binary-one", "nul-one", "from-outside", "gpt-planted"):
        assert word not in blob, f"{word} was read"
    assert repo.lines["entry"] in s.citations(seen["out"])


# ---------------------------------------------------------------- F9.6: the limit

def test_f9_6_over_twenty_thousand_files_the_read_stops_and_says_it_was_not_whole(tmp_path: Path) -> None:
    """F9.6: over 20,000 files the read stops with `too_many_files`, and the proposal says the
    read was not whole (its `read`)."""
    repo = repos.chat(tmp_path / repos.SYSTEM, checkout=False)
    data = repo.folder / "data"
    data.mkdir()
    for n in range(20_001):
        (data / f"n{n:05d}.txt").write_text("x\n", encoding="utf-8")
    proposal = s.propose(repo.folder)
    assert proposal["read"] == {"whole": False, "stopped": "too_many_files", "limit": 20000}, proposal["read"]
    assert proposal["schema"] == s.PROPOSAL_SCHEMA and len(proposal["blocks"]) == 4


def test_f9_6_a_folder_under_the_limit_is_read_whole(tmp_path: Path) -> None:
    repo = repos.chat(tmp_path / repos.SYSTEM)
    assert s.propose(repo.folder)["read"] == {"whole": True, "stopped": None, "limit": 20000}


# ---------------------------------------------------------------- F9.7: every finding cites

@pytest.mark.parametrize("kind", FIXTURES)
def test_f9_7_every_finding_cites_a_line_in_the_folder(tmp_path: Path, kind: str) -> None:
    """F9.7: every finding carries at least one citation `path:line` that exists in the folder,
    relative, with no `..` part."""
    repo = build(kind, tmp_path / repos.SYSTEM)
    proposal = s.propose(repo.folder)
    every = s.findings(proposal)
    assert every or kind == "unknown"
    for finding in every:
        assert set(finding) == {"what", "value", "cited"}, finding
        assert finding["cited"], f"a finding with no citation: {finding}"
        for cite in finding["cited"]:
            assert s.cite_exists(repo.folder, cite), f"{cite} is not a line of the folder"


def test_f9_7_the_chat_repos_findings_cite_the_lines_they_came_from(tmp_path: Path) -> None:
    """F9.7: the entry, the model, the client and each tool cite their own lines."""
    repo = repos.chat(tmp_path / repos.SYSTEM)
    cited = s.citations(s.propose(repo.folder))
    for name in ("entry", "model", "client", "lookup_order", "issue_refund"):
        assert repo.lines[name] in cited, f"{name}: {repo.lines[name]} not cited in {cited}"


def test_f9_7_a_model_name_in_a_variable_alone_is_not_proposed(tmp_path: Path) -> None:
    """F9.7: `GPT = "gpt-4.1"` in a file with no recognised client is no
    model; no block holds a value inferred from a name alone."""
    repo = repos.unknown(tmp_path / repos.SYSTEM)
    proposal = s.propose(repo.folder)
    assert "gpt-4.1" not in json.dumps(proposal), "a model was proposed from a variable's name"


# ---------------------------------------------------------------- F9.8: a shape outside the table

def test_f9_8_a_shape_outside_the_table_is_said_never_guessed(tmp_path: Path) -> None:
    """F9.8: a shape the reader does not know gives "not found" for that finding, naming what
    was looked for and the coding-agent route, and no value in its place."""
    repo = repos.unknown(tmp_path / repos.SYSTEM)
    proposal = s.propose(repo.folder)
    first = s.block(proposal, "system")
    missing = first["not_found"]
    assert missing, "nothing was said not found"
    for item in missing:
        assert isinstance(item["what"], str) and item["what"]
        assert any(s.ROUTE in text for text in s.all_strings(item)), f"no route named: {item}"
        said = [v for k, v in item.items() if k != "what" for v in s.all_strings(v)]
        assert any(s.ROUTE not in t and len(t.split()) >= 2 for t in said), f"what was looked for is not named: {item}"
    wanted = {"entry", "model"}
    assert wanted <= {item["what"] for item in missing}, missing
    entry = s.toml(s.accepted_text(proposal)).get("entry", {})
    assert "target" not in entry, f"an entry was put in its place: {entry}"
    assert not [f for f in first["findings"] if f["what"] in wanted]


def test_f9_8_a_recognised_repo_has_nothing_not_found_for_how_it_is_called(tmp_path: Path) -> None:
    for kind in ("chat", "agents", "anthropic"):
        repo = repos.BUILDERS[kind](tmp_path / kind / repos.SYSTEM)
        first = s.block(s.propose(repo.folder), "system")
        assert not {"entry", "model"} & {i["what"] for i in first["not_found"]}, (kind, first["not_found"])


# ---------------------------------------------------------------- F9.9: two candidates

def test_f9_9_two_entries_are_both_shown_and_neither_proposed(tmp_path: Path) -> None:
    """F9.9: two candidate entries give a block listing both and proposing neither."""
    repo = repos.two_entries(tmp_path / repos.SYSTEM)
    proposal = s.propose(repo.folder)
    cited = s.citations(s.block(proposal, "system"))
    assert any(c.startswith("agent/app.py:") for c in cited) and any(c.startswith("agent/other.py:") for c in cited)
    entry = s.toml(s.accepted_text(proposal)).get("entry", {})
    assert "target" not in entry, entry


def test_f9_9_two_scenario_folders_are_both_shown_and_neither_proposed(tmp_path: Path) -> None:
    """F9.9: two scenario folders give a block listing both and proposing neither."""
    repo = repos.two_scenario_folders(tmp_path / repos.SYSTEM)
    proposal = s.propose(repo.folder)
    cited = s.citations(s.block(proposal, "scenarios"))
    assert any(c.startswith("scenarios/") for c in cited) and any(c.startswith("evals/") for c in cited)
    assert s.toml(s.accepted_text(proposal)).get("scenarios") in (None, []), "a scenario folder was picked"


# ---------------------------------------------------------------- F9.10: the same bytes

def test_f9_10_the_same_folder_gives_the_same_bytes_on_every_read(tmp_path: Path) -> None:
    """F9.10: the same folder gives the same proposal bytes on every read, here and in children
    with other hash seeds."""
    repo = repos.agents(tmp_path / repos.SYSTEM)
    here = [json.dumps(s.propose(repo.folder)) for _ in range(3)]
    assert len(set(here)) == 1
    for seed in ("0", "1", "4242"):
        assert json.dumps(s.watched(repo.folder, env={"PYTHONHASHSEED": seed})["out"]) == here[0], f"seed {seed}"


def test_f9_10_the_same_folder_gives_the_same_bytes_on_each_python(tmp_path: Path) -> None:
    """F9.10: on each of Python 3.11, 3.12 and 3.13 found on this machine, the same bytes."""
    repo = repos.chat(tmp_path / repos.SYSTEM)
    want = json.dumps(s.propose(repo.folder))
    found = [p for p in (shutil.which(f"python3.{n}") for n in (11, 12, 13)) if p]
    assert found, "no Python 3.11 to 3.13 on PATH"
    code = "import json,sys; import poisson_labs.setup as m; sys.stdout.write(json.dumps(m.propose(sys.argv[1])))"
    for python in found:
        version = subprocess.run([python, "-c", "import sys; print(sys.version_info[:2] >= (3, 11))"], capture_output=True, text=True)
        if version.stdout.strip() != "True":
            continue
        done = subprocess.run([python, "-c", code, str(repo.folder)], capture_output=True, text=True,
                              env={**os.environ, "PYTHONPATH": str(s.REPO / "src")})
        assert done.returncode == 0, done.stderr[-2000:]
        assert done.stdout == want, f"{python} gave other bytes"


# ---------------------------------------------------------------- F9.41: recordable

@pytest.mark.parametrize("kind, fixed, value, which, line", [
    ("chat", False, True, None, None),
    ("chat", True, False, "system", "client"),
    ("anthropic", False, True, None, None),
    ("anthropic", True, False, "system", "client"),
    ("agents", False, True, None, None),
    ("customer-env", False, True, None, None),
    ("customer-fixed", True, False, "customer", "customer_client"),
])
def test_f9_41_recordable_holds_only_when_every_client_reads_the_base_address(tmp_path: Path, kind: str, fixed: bool,
                                                                              value: bool, which: str | None, line: str | None) -> None:
    """F9.41: `recordable` is true only when every model client
    the system uses, and the simulated customer's, read their address from the provider's
    variable; a fixed address names which client, and cites its line."""
    folder = tmp_path / repos.SYSTEM
    if kind.startswith("customer"):
        repo = repos.with_customer(folder, fixed_address=fixed)
    elif kind == "agents":
        repo = repos.agents(folder)
    else:
        repo = repos.BUILDERS[kind](folder, fixed_address=fixed)
    proposal = s.propose(repo.folder)
    recordable = proposal["recordable"]
    # `why` says what keeps a client from being recorded, and is there only when `value` is false.
    assert set(recordable) == {"value", "which", "cited"} | ({"why"} if value is False else set()), recordable
    assert recordable["value"] is value and recordable["which"] == which, recordable
    assert recordable["cited"], "recordable carries no citation"
    for cite in recordable["cited"]:
        assert s.cite_exists(repo.folder, cite), cite
    if line is not None:
        assert repo.lines[line] in recordable["cited"], (repo.lines[line], recordable)
    shown = [f for f in s.block(proposal, "system")["findings"] if f["what"] == "recordable"]
    assert len(shown) == 1 and shown[0]["value"] is value, "recordable is not shown in the first block"


def test_f9_41_a_customer_on_a_fixed_address_is_named_even_when_the_system_reads_the_variable(tmp_path: Path) -> None:
    """F9.41: a system whose customer client has a fixed address does not
    read recordable."""
    repo = repos.with_customer(tmp_path / repos.SYSTEM, fixed_address=True)
    recordable = s.propose(repo.folder)["recordable"]
    assert recordable["value"] is False and recordable["which"] == "customer"
    assert repo.lines["client"] not in recordable["cited"] or repo.lines["customer_client"] in recordable["cited"]
