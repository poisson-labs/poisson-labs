"""The coding-agent route and the unaccepted file (F9.32 to F9.36). Lanes C, U, S and M.

`poisson approve`'s plan screen and the MCP `setup` tool's result are held by F6's plan tests;
here only F9's part is held: the decisions come before `Run it? [y/N]`, what is
sent and in what order (O12, then O23, never O24 before), and the registration (O8 once,
`accepted_at` null) and the refusals. The coding agent is a scripted MCP client over stdio.
"""

from __future__ import annotations

import importlib.resources
import json
import re
import sys
from pathlib import Path
from typing import Any

import pytest

import f9_repos as repos
import f9_support as s

FORBIDDEN = {  # the skill's rules, each a line of its own that forbids it
    "passing a yes flag": (("yes",), ("flag",)),
    "writing a key or reading a key file's contents": (("key",), ("write", "read")),
    "starting a run": (("start",), ("run",)),
    "accepting on the person's behalf": (("accept",), ("behalf", "for the person", "for them")),
    "choosing the cap": (("cap",), ("choose", "pick", "set", "fill")),
    "a verdict word or a threshold of its own": (("verdict",), ("threshold",)),
    "rewording a tool's sentence": (("reword", "rephrase", "paraphrase"), ("sentence",)),
    "editing anything under .poisson/": ((".poisson/",), ("edit", "change", "write", "touch")),
}
NEVER = re.compile(r"\b(never|do not|don't|must not)\b", re.I)


def skill_bytes() -> bytes:
    """The skill's bytes, as the wheel carries them: poisson_labs/setup_skill/SKILL.md."""
    s.lab(s.SKILL)
    return (importlib.resources.files("poisson_labs") / "setup_skill" / "SKILL.md").read_bytes()


def _project(tmp_path: Path) -> repos.Repo:
    return repos.chat(tmp_path / "project" / repos.SYSTEM)


def _install(lab: Any, repo: repos.Repo, client: str, *more: str, home: Path) -> Any:
    # The coding agent is on this machine: its folder is in the home folder.
    if client in s.SKILL_PATHS:
        (home / {"claude-code": ".claude", "codex": ".codex", "cursor": ".cursor"}[client]).mkdir(exist_ok=True)
    env = lab.environ({"HOME": str(home)})
    return s.poisson("mcp", "install", "--for", client, "--skill", *more, env=env, cwd=repo.folder)


# ---------------------------------------------------------------- F9.32: the skill's file

@pytest.mark.parametrize("client", sorted(s.SKILL_PATHS))
def test_f9_32_skill_writes_the_wheels_bytes_inside_the_project_only(served, tmp_path: Path, client: str) -> None:
    """F9.32: `poisson mcp install --skill` writes the skill's bytes as they are in
    the wheel, at the client's project skill folder, and nothing outside the project."""
    lab = served()
    repo = _project(tmp_path)
    home = tmp_path / "home"
    home.mkdir()
    outside = s.snapshot(tmp_path, skip=(".git", "project"))
    done = _install(lab, repo, client, home=home)
    assert done.returncode == 0, done.stdout + done.stderr
    file = repo.folder / s.SKILL_PATHS[client]
    assert file.read_bytes() == skill_bytes()
    assert s.snapshot(tmp_path, skip=(".git", "project")) == outside, "something was written outside the project"
    for other, path in s.SKILL_PATHS.items():
        if other != client:
            assert not (repo.folder / path).exists()


@pytest.mark.parametrize("client", sorted(s.SKILL_PATHS))
def test_f9_32_the_same_bytes_again_are_already_installed_and_other_bytes_need_repair(served, tmp_path: Path, client: str) -> None:
    """F9.32: the same bytes again are "already installed"; different bytes are refused
    without `--repair`, and replaced with it."""
    lab = served()
    repo = _project(tmp_path)
    home = tmp_path / "home"
    home.mkdir()
    file = repo.folder / s.SKILL_PATHS[client]
    assert _install(lab, repo, client, home=home).returncode == 0
    again = _install(lab, repo, client, home=home)
    assert again.returncode == 0 and "already installed" in again.stdout, again.stdout + again.stderr
    file.write_bytes(skill_bytes() + b"\nA line the person added.\n")
    held = file.read_bytes()
    refused = _install(lab, repo, client, home=home)
    assert refused.returncode == 1 and file.read_bytes() == held, refused.stdout + refused.stderr
    assert "--repair" in refused.stdout + refused.stderr
    repaired = _install(lab, repo, client, "--repair", home=home)
    assert repaired.returncode == 0 and file.read_bytes() == skill_bytes(), repaired.stdout + repaired.stderr


def test_f9_32_generic_prints_the_skill_and_says_where_it_was_not_written(served, tmp_path: Path) -> None:
    """For a client with no project skill folder, `--skill` prints the text
    and says it was not written."""
    lab = served()
    repo = _project(tmp_path)
    home = tmp_path / "home"
    home.mkdir()
    before = s.snapshot(repo.folder)
    done = _install(lab, repo, "generic", home=home)
    assert done.returncode == 0, done.stderr
    assert skill_bytes().decode("utf-8") in done.stdout
    assert "not written" in done.stdout
    assert s.snapshot(repo.folder) == before


# ---------------------------------------------------------------- F9.33: the skill's text

def test_f9_33_the_skill_names_every_rule_of_9_3_each_on_its_own_line() -> None:
    """F9.33: the skill's text names every rule it must keep, each as its own forbidding line."""
    lines = skill_bytes().decode("utf-8").splitlines()
    for rule, (first, second) in FORBIDDEN.items():
        held = [l for l in lines if any(w in l.lower() for w in first) and any(w in l.lower() for w in second) and NEVER.search(l)]
        assert held, f"no line forbids {rule}"
    matched = [next(i for i, l in enumerate(lines) if any(w in l.lower() for w in f) and any(w in l.lower() for w in g) and NEVER.search(l))
               for f, g in FORBIDDEN.values()]
    assert len(set(matched)) >= len(FORBIDDEN) - 1, "the rules are not each on a line of their own"


def test_f9_33_the_skill_shows_no_yes_flag_and_holds_nothing_of_9_4() -> None:
    """F9.33: no command carrying a yes flag; no price, key, machine path,
    internal id, session name or name of a feature that does not work in this version."""
    text = skill_bytes().decode("utf-8")
    for bad in ("--yes", "--assume-yes", " -y ", " -y\n", "--no-confirm", "--force"):
        assert bad not in text, f"the skill shows {bad!r}"
    assert not re.search(r"\$\s?\d|\b\d+(\.\d+)?\s?USD\b|usd\s*=\s*\d", text, re.I), "the skill holds a price"
    assert not re.search(r"sk-[A-Za-z0-9-]{6,}", text), "the skill holds a key"
    assert not re.search(r"(/Users/|/home/|[A-Z]:\\\\|/private/|/tmp/)", text), "the skill holds a machine's path"
    assert not re.search(r"\b(ins|job|pln|sys|chg|run|row|cmp)_[0-9a-hjkmnp-tv-z]{20,}\b", text), "the skill holds an internal id"
    assert not re.search(r"\bSession [AB]\b|\b20\d\d-\d\d-\d\d\b|\bruling\b", text, re.I), "the skill names a session"
    for unbuilt in ("history", "poisson login", "Poisson Cloud", "hosted", "own_cloud"):
        assert unbuilt not in text, f"the skill names {unbuilt!r}"


def test_f9_33_the_skill_has_its_frontmatter_and_one_commented_example() -> None:
    """A name and a one-line description in its frontmatter; one commented example of the file
    with the agent's `paths`, `cited` lines, the two `# confirm` markers and the cap left empty,
    and a second TOML block of the lines a conversation entry writes in its place."""
    text = skill_bytes().decode("utf-8")
    head = re.match(r"\A---\n(.*?)\n---\n", text, re.S)
    assert head, "no frontmatter"
    keys = dict(line.split(":", 1) for line in head.group(1).splitlines() if ":" in line)
    assert keys.get("name", "").strip() == "poisson-setup" and keys.get("description", "").strip()
    examples = re.findall(r"```toml\n(.*?)```", text, re.S)
    assert len(examples) == 2, f"{len(examples)} examples"
    whole = [one for one in examples if s.toml(one).get("schema")]
    assert len(whole) == 1, "one whole example"
    conversation = s.toml(next(one for one in examples if one is not whole[0]))
    assert conversation.get("entry", {}).get("kind") == "conversation" and "schema" not in conversation
    example = whole[0]
    table = s.toml(example)
    assert example.count(s.CONFIRM) == 2 and "#" in example.replace(s.CONFIRM, "")
    agent = [t for t in table.get("depends", {}).values() if t.get("kind") == "agent"]
    assert agent and agent[0].get("paths") and agent[0].get("cited")
    assert table.get("cap") == {}, "the example's cap is not left empty"


def _skill_examples() -> tuple[dict, dict]:
    examples = [s.toml(one) for one in re.findall(r"```toml\n(.*?)```", skill_bytes().decode("utf-8"), re.S)]
    whole = next(one for one in examples if one.get("schema"))
    lines = next(one for one in examples if not one.get("schema"))
    return whole, lines


@pytest.mark.parametrize("entry", ["call", "conversation"])
def test_f9_33_each_example_in_the_skill_loads_in_the_harness_loader_with_an_empty_cap(tmp_path: Path, entry: str) -> None:
    """The skill's call example, and the same file with the conversation lines put in its place,
    each load in the harness's loader with `[cap]` left empty: what the skill teaches, a run
    takes."""
    harness = s.lab("poisson_labs.harness.setup")
    whole, lines = _skill_examples()
    doc = whole if entry == "call" else {**whole, **lines}
    if entry == "conversation":
        assert set(lines) <= set(whole) | {"conversation"}, "the conversation lines replace tables, adding only [conversation]"
    assert doc.get("cap") == {}
    folder = tmp_path / "my-agent"
    folder.mkdir()
    loaded = harness.load_document(doc, folder / "poisson.toml", repo=folder, cap_typed=False)
    assert loaded.cap is None


def test_f9_33_the_skill_names_each_rule_kind_the_loader_knows() -> None:
    harness = s.lab("poisson_labs.harness.setup")
    text = skill_bytes().decode("utf-8")
    kinds = sorted(harness.RULE_KEYS)
    assert len(kinds) == 11, kinds
    assert [kind for kind in kinds if f"`{kind}`" not in text] == []
    for wrong in ("result_nonempty", "raises", "returned", "raised"):
        assert f"`{wrong}`" not in text, f"the skill names {wrong}, which the loader refuses"


def test_f9_33_the_skill_names_the_tables_a_run_needs() -> None:
    text = skill_bytes().decode("utf-8")
    whole, _ = _skill_examples()
    for table in ("capture", "hosts", "sweep"):
        assert table in whole, f"the example has no [{table}]"
    assert "[capture]" in text and "[[hosts]]" in text and "[sweep]" in text


def test_f9_33_every_command_the_skill_shows_parses_in_this_version(served, tmp_path: Path) -> None:
    """F9.33: every `poisson` command the skill shows parses in the installed version."""
    lab = served()
    text = skill_bytes().decode("utf-8")
    commands = sorted(set(re.findall(r"`(poisson [^`]+)`", text)))
    assert any(c.startswith("poisson approve") for c in commands), commands
    for command in commands:
        words = [w for w in command.split()[1:]]
        words = ["cs-agents-smoke-1" if re.fullmatch(r"<[^>]+>|NAME|PLAN", w) else w for w in words]
        done = s.poisson(*words, "--help", env=lab.environ(), cwd=tmp_path)
        assert done.returncode == 0, f"{command}: {done.stderr}"


# ---------------------------------------------------------------- F9.34: the unaccepted file

def _unaccepted_plan(lab: Any, name: str) -> dict[str, Any]:
    plan = lab.plan(name).must_be(201).json
    assert plan["ready"] is False, plan.get("not_ready")
    assert {k: plan["not_ready"][k] for k in ("reason", "sentence")} == s.UNACCEPTED, plan["not_ready"]
    assert plan["not_ready"]["next"] == f"poisson approve {plan['name']}"
    started = lab.api.post(f"/plans/{plan['name']}/start")
    assert started.status == 409 and started.json["error"] == "refused" and started.json["reason"] == "not_ready", started.text
    return plan


def test_f9_34_a_file_another_program_wrote_is_unaccepted(served, tmp_path: Path) -> None:
    """F9.34: a file written to disk by another program, never
    accepted, valid and with a cap, is unaccepted: the plan is `setup_unaccepted` and O24
    answers `refused`, `not_ready`."""
    lab = served()
    repo = repos.chat(tmp_path / repos.SYSTEM)
    text = s.accepted_text(s.propose(repo.folder))
    (repo.folder / "poisson.toml").write_text(text, encoding="utf-8")
    name = lab.register(repo.folder)["name"]
    assert lab.api.post("/setup/check", {"system": name, "text": text}).must_be(200).json["problems"] == []
    _unaccepted_plan(lab, name)


@pytest.mark.parametrize("how", ["changed since accepted", "a confirm marker", "no cap"])
def test_f9_34_a_changed_file_a_marked_file_and_a_capless_file_are_unaccepted(served, tmp_path: Path, how: str) -> None:
    """F9.34: a file changed since it was accepted, a file holding a `# confirm` marker,
    and a file that holds no cap (neither `[cap] usd` nor `[sweep] cap_usd`) are unaccepted."""
    lab = served()
    repo = repos.chat(tmp_path / repos.SYSTEM)
    name = lab.register(repo.folder)["name"]
    proposal = s.propose(repo.folder)
    if how == "changed since accepted":
        lab.accept(name, s.accepted_text(proposal)).must_be(200)
        file = repo.folder / "poisson.toml"
        file.write_text(file.read_text(encoding="utf-8").replace("usd = 2.00", "usd = 3.00"), encoding="utf-8")
    elif how == "a confirm marker":
        lab.accept(name, s.with_cap(proposal["text"])).must_be(200)
    else:
        lab.accept(name, s.unmarked(proposal["text"])).must_be(200)
    _unaccepted_plan(lab, name)


def test_f9_34_an_accepted_file_and_the_fixtures_file_are_not_unaccepted(served, tmp_path: Path) -> None:
    """The unaccepted file's other side: a file accepted as it stands, and the contract fixture's
    file (its cap in `[cap] usd` since poisson-contract-tests 1.1.7), give a plan that is not
    unaccepted.

    A file holding its cap in the older form, `[sweep] cap_usd` with a bare `[cap]`, is not
    tried here: accepting runs the loader check the setup check runs, and the loader does not
    read `[sweep] cap_usd`, so that file is refused at accept (`test_f9_accept_loads.py`)."""
    lab = served()
    repo = repos.chat(tmp_path / repos.SYSTEM)
    lab.up(repo.folder)
    for name in (repos.SYSTEM, lab.fx.system):
        plan = lab.plan(name).must_be(201).json
        assert (plan.get("not_ready") or {}).get("reason") != "setup_unaccepted", (name, plan.get("not_ready"))


# ---------------------------------------------------------------- F9.35: poisson approve

def _agent_wrote(lab: Any, tmp_path: Path) -> tuple[repos.Repo, str, dict]:
    """A repo whose file a coding agent wrote (markers kept, the cap empty), registered,
    with a plan on it."""
    repo = repos.chat(tmp_path / repos.SYSTEM)
    proposal = s.propose(repo.folder)
    (repo.folder / "poisson.toml").write_text(proposal["text"], encoding="utf-8")
    name = lab.register(repo.folder)["name"]
    plan = lab.plan(name).must_be(201).json
    assert plan["not_ready"]["reason"] == "setup_unaccepted"
    return repo, plan["name"], proposal


def _approve(lab: Any, repo: repos.Repo, plan: str) -> s.Term:
    term = s.Term(["approve", plan], env=lab.environ(), cwd=repo.folder)
    term.read(quiet=1.5, limit=60)
    return term


def test_f9_35_approve_walks_the_four_decisions_then_o12_then_o23_then_asks(served, tmp_path: Path) -> None:
    """F9.35: on a never-accepted file, `poisson approve` shows the four
    blocks before the plan; after an `a` on each (the cap typed) it sends O12, then O23, then
    asks `Run it? [y/N]`; O24 is never sent before."""
    lab = served()
    repo, plan, proposal = _agent_wrote(lab, tmp_path)
    mark = lab.mark()
    term = _approve(lab, repo, plan)
    for name in s.BLOCKS[:3]:
        assert "O24" not in lab.calls(since=mark) and s.RUN_IT not in s.plain(term.out)
        term.key("a")
    term.key("a")
    term.wait_for(s.CAP_PROMPT)
    term.line("2.00")
    term.wait_for(s.RUN_IT)
    shown = s.plain(term.out)
    asked = shown.index(s.RUN_IT)
    for name in s.BLOCKS:
        first = s.block(proposal, name)["key_lines"][0].replace(s.CONFIRM, "").strip()
        assert first in shown[:asked], f"block {name} was not shown before the question"
    sent = lab.calls(since=mark)
    assert "O24" not in sent, sent
    assert sent.count("O12") == 1 and "O23" in sent and sent.index("O12") < sent.index("O23"), sent
    o12 = [c for c in lab.proxy.seen[mark:] if s.call_id(c["method"], c["path"]) == "O12"][0]
    assert json.loads(o12["body"])["text"] == s.accepted_text(proposal)
    term.key("n")
    term.end()
    assert "O24" not in lab.calls(since=mark)


@pytest.mark.parametrize("ending", ["s", "enter", "end of input"])
def test_f9_35_any_s_enter_or_end_of_input_ends_it_with_nothing_sent(served, tmp_path: Path, ending: str) -> None:
    """F9.35: any `s`, Enter or end of input during the walk ends it with no O12 and no O24."""
    lab = served()
    repo, plan, _ = _agent_wrote(lab, tmp_path)
    before = s.snapshot(repo.folder)
    mark = lab.mark()
    term = _approve(lab, repo, plan)
    term.key("a")
    if ending == "s":
        term.key("s")
    elif ending == "enter":
        term.send("\r")
        term.read()
    else:
        term.close_input()
        term.read()
    code = term.end()
    sent = lab.calls(since=mark)
    assert "O12" not in sent and "O24" not in sent and "O23" not in sent, sent
    assert s.snapshot(repo.folder) == before
    assert s.RUN_IT not in s.plain(term.out)
    assert code is not None


#: Another model than the setup's own (`repos.MODEL`), one the price table holds (F11.51).
PRICED_OTHER_MODEL = "gpt-4.1-mini"


def test_f9_35_a_file_changed_since_acceptance_shows_only_the_changed_decisions(served, tmp_path: Path) -> None:
    """F9.35: for a file changed since acceptance, only the decisions whose lines differ from
    the accepted text are shown, as a diff, before the plan. The changed model is one the lab's
    price table holds, `gpt-4.1-mini`: a model the table lacks makes the plan not ready by
    F11.51, `cannot_price`, so the walk would never reach its question. F11.51's refusal is held
    by its own tests (`tests/f11_runs`, test_f11_51_…). The walk holds the changed line itself,
    `+requested = "gpt-4.1-mini"`, not only a `+` anywhere and the model's name anywhere, which a
    walk with no diff can also show."""
    lab = served()
    repo = repos.chat(tmp_path / repos.SYSTEM)
    lab.up(repo.folder)
    file = repo.folder / "poisson.toml"
    file.write_text(file.read_text(encoding="utf-8").replace(f'requested = "{repos.MODEL}"', f'requested = "{PRICED_OTHER_MODEL}"'), encoding="utf-8")
    plan = lab.plan(repos.SYSTEM).must_be(201).json
    assert plan["not_ready"]["reason"] == "setup_unaccepted"
    mark = lab.mark()
    term = _approve(lab, repo, plan["name"])
    term.key("a")
    term.wait_for(s.RUN_IT)
    shown = s.plain(term.out)
    walk = shown[: shown.index(s.RUN_IT)]
    assert f'+requested = "{PRICED_OTHER_MODEL}"' in walk, walk[-1500:]
    assert "[[scenarios]]" not in walk and s.CAP_PROMPT not in walk, "an unchanged decision was shown again"
    sent = lab.calls(since=mark)
    assert sent.count("O12") == 1 and sent.index("O12") < sent.index("O23") and "O24" not in sent, sent
    term.key("n")
    term.end()


# ---------------------------------------------------------------- F9.36: the MCP client

def test_f9_36_from_the_mcp_client_o12_o14_and_o15_are_not_allowed(served, tmp_path: Path) -> None:
    """F9.36 (OT22): from the `mcp` client, O12, O14 and O15 answer `not_allowed` and change no
    file."""
    lab = served()
    repo = repos.chat(tmp_path / repos.SYSTEM)
    lab.up(repo.folder)
    repo.write("scenarios/more.jsonl", repos.scenario_lines(("late-parcel",)))
    item = lab.changes(repos.SYSTEM)["items"][0]
    before = s.snapshot(repo.folder)
    replies = [lab.mcp.call("PUT", f"/systems/{repos.SYSTEM}/setup", json_body={"text": "[system]\nname = \"shop-agent\"\n"}),
               lab.mcp.post(f"/systems/{repos.SYSTEM}/setup/changes/{item['id']}/accept"),
               lab.mcp.post(f"/systems/{repos.SYSTEM}/setup/changes/{item['id']}/skip")]
    for reply in replies:
        assert reply.status == 403 and reply.json["error"] == "not_allowed", reply.text
    assert s.snapshot(repo.folder) == before


def _mcp_setup(lab: Any, repo: repos.Repo, *asks: dict) -> list[dict]:
    import anyio
    from mcp import Client, StdioServerParameters

    env = lab.environ()
    params = StdioServerParameters(command=sys.executable, args=["-m", "poisson_labs", "mcp", "--dir", str(repo.folder)], env=env,
                                   cwd=str(repo.folder))

    async def talk() -> list[dict]:
        out = []
        async with Client(params, read_timeout_seconds=60) as client:
            for ask in asks:
                result = await client.call_tool("setup", dict(ask))
                out.append(result.structured_content or {})
        return out

    return anyio.run(talk)


def test_f9_36_a_passing_check_registers_the_folder_once_and_accepts_nothing(served, tmp_path: Path) -> None:
    """F9.36: after a passing check on an unregistered folder the MCP
    server sends O8 once, and `accepted_at` is `null` afterwards; it never sends O11, O12, O14,
    O15 or O17."""
    lab = served()
    repo = repos.chat(tmp_path / repos.SYSTEM)
    (repo.folder / "poisson.toml").write_text(s.propose(repo.folder)["text"], encoding="utf-8")
    mark = lab.mark()
    first, second = _mcp_setup(lab, repo, {"check": True}, {"check": True})
    sent = [(s.call_id(c["method"], c["path"]), c["client"]) for c in lab.proxy.seen[mark:]]
    assert [c for c in sent if c[0] == "O8"] == [("O8", "mcp")], sent
    assert not {"O11", "O12", "O14", "O15", "O17", "O24"} & {c[0] for c in sent}, sent
    assert first.get("registered") is True and second.get("registered") is False, (first, second)
    record = s.registration(repo.folder)
    assert record is None or record["accepted_at"] is None, record
    assert (lab.home / "systems" / f"{repos.SYSTEM}.json").is_file()


def test_f9_36_a_check_of_a_text_never_registers(served, tmp_path: Path) -> None:
    """As F9.36 leans on it: a `check` given as text never sends O8."""
    lab = served()
    repo = repos.chat(tmp_path / repos.SYSTEM)
    (repo.folder / "poisson.toml").write_text(s.propose(repo.folder)["text"], encoding="utf-8")
    mark = lab.mark()
    _mcp_setup(lab, repo, {"check": s.propose(repo.folder)["text"]})
    assert "O8" not in lab.calls(since=mark)


def test_f9_36_the_setup_tool_without_check_is_a_moment(served, tmp_path: Path) -> None:
    """F9.20, the MCP `setup` tool as a moment: the tool asks O13, so a moved citation is
    written."""
    lab = served()
    repo = repos.chat(tmp_path / repos.SYSTEM)
    lab.up(repo.folder)
    text = repo.read("agent/app.py")
    repo.write("agent/app.py", text.replace('"""\n', '"""\n\n\n\n', 1))
    before = (repo.folder / "poisson.toml").read_text(encoding="utf-8")
    mark = lab.mark()
    _mcp_setup(lab, repo, {})
    assert "O13" in lab.calls(since=mark)
    assert (repo.folder / "poisson.toml").read_text(encoding="utf-8") != before


def test_f9_35_the_accepted_text_is_kept_beside_every_move_of_the_digest(served, tmp_path: Path) -> None:
    """What `poisson approve`'s diff is against: `.poisson/lab/accepted.toml` holds the
    file as accepted, written by O12, O14, O13's citation write and O17, and never by a hand edit."""
    lab = served()
    repo = repos.chat(tmp_path / repos.SYSTEM)
    lab.up(repo.folder)
    kept = repo.folder / ".poisson" / "lab" / "accepted.toml"
    file = repo.folder / "poisson.toml"

    def same() -> None:
        assert kept.read_bytes() == file.read_bytes()
        assert s.digest(kept.read_bytes()) == s.registration(repo.folder)["setup_sha256"]

    same()
    text = repo.read("agent/app.py")
    repo.write("agent/app.py", text.replace('"""\n', '"""\n\n\n', 1))
    assert lab.changes(repos.SYSTEM)["applied"]
    same()
    repo.write("scenarios/more.jsonl", repos.scenario_lines(("late-parcel",)))
    item = lab.changes(repos.SYSTEM)["items"][0]
    lab.api.post(f"/systems/{repos.SYSTEM}/setup/changes/{item['id']}/accept").must_be(200)
    same()
    lab.api.call("PUT", f"/systems/{repos.SYSTEM}/send", json_body={"send": True, "tool_names": "clear"}).must_be(200)
    same()
    held = kept.read_bytes()
    file.write_text(file.read_text(encoding="utf-8").replace("usd = 2.00", "usd = 4.00"), encoding="utf-8")
    lab.setup_of(repos.SYSTEM)
    assert kept.read_bytes() == held, "a hand edit moved the accepted text"
