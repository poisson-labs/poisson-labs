"""F9.16 and F9.17 with Graph's reader: O10 holds the file to Graph's own reader.

O10 runs `poisson_graph.map.check_setup` on every text it checks and places Graph's problem on its
own line and key: a `[depends]` refusal at the key or table it names, a scenario id listed twice
at the first `[[scenarios]]`. F9.17's five checks (a key's value, an absolute path, a `..`
segment, a commit, a date-time) run inside `[depends]` too, and where one finds a value there O10
gives its own sentence and leaves Graph's out, so the value is never repeated. Lane S: the served
lab, O10 as F9.16's and F9.17's own tests ask it.
"""

from __future__ import annotations

import json
import tomllib
from pathlib import Path

import f9_repos as repos
import f9_support as s


def _clean(served, tmp_path: Path) -> tuple[object, str, str]:
    lab = served()
    repo = repos.chat(tmp_path / repos.SYSTEM)
    name = lab.register(repo.folder)["name"]
    return lab, name, s.accepted_text(s.propose(repo.folder))


def _problems(lab: object, name: str, text: str) -> list[dict]:
    return lab.api.post("/setup/check", {"system": name, "text": text}).must_be(200).json["problems"]


def _graph(text: str) -> tuple:
    import poisson_graph.map as sysmap

    return sysmap.check_setup(text)


def _line(text: str, wanted: str) -> int:
    return next(n for n, line in enumerate(text.splitlines(), start=1) if line.strip() == wanted)


def test_graph_switch_the_proposal_passes_graphs_own_check(served, tmp_path: Path) -> None:
    """F9.16: the proposed file, as accepted, is one Graph's reader takes, and O10 says nothing."""
    lab, name, text = _clean(served, tmp_path)
    assert _graph(text) == ()
    assert _problems(lab, name, text) == []


def test_graph_switch_a_scenario_id_listed_twice_is_refused(served, tmp_path: Path) -> None:
    """Graph's reader refuses a scenario id listed twice: O10 gives Graph's sentence at the
    first `[[scenarios]]` line, key `scenarios`, once.

    The check also runs the loader, which refuses the id given twice at the repeated row's own
    line, key `scenarios.id`; that is another line and key, so both are given, Graph's first,
    and no value is repeated."""
    lab, name, text = _clean(served, tmp_path)
    first = tomllib.loads(text)["scenarios"][0]
    twice = text + "\n[[scenarios]]\n" + f"id = {json.dumps(first['id'])}\n" + f"input = {json.dumps(first['input'])}\n"
    graph = _graph(twice)
    assert len(graph) == 1 and graph[0].reason == "scenarios", graph
    problems = _problems(lab, name, twice)
    assert problems[0] == {"line": _line(twice, "[[scenarios]]"), "key": "scenarios", "sentence": graph[0].sentence}
    last_row = max(n for n, line in enumerate(twice.splitlines(), start=1) if line.strip() == "[[scenarios]]")
    assert problems[1:] == [{"line": last_row + 1, "key": "scenarios.id", "sentence": problems[1]["sentence"]}], problems
    assert first["id"] not in problems[1]["sentence"]
    assert [p["sentence"] for p in problems].count(graph[0].sentence) == 1
    assert lab.accept(name, twice).status == 400


def test_graph_switch_a_depends_refusal_is_on_its_table_and_key(served, tmp_path: Path) -> None:
    """A `[depends]` table Graph refuses for one key: Graph's own sentence, on that key's line,
    keyed `depends.<table>.<key>`."""
    lab, name, text = _clean(served, tmp_path)
    table = tomllib.loads(text)
    agent = table["system"]["name"]
    edge = next(key for key in ("reads", "uses", "consumes", "writes") if key not in table["depends"][agent])
    header = f"[depends.{agent}]"
    lines = text.splitlines(keepends=True)
    at = next(i for i, line in enumerate(lines) if line.strip() == header)
    lines.insert(at + 1, f'{edge} = ["no-such-part"]\n')
    planted = "".join(lines)
    graph = _graph(planted)
    assert len(graph) == 1 and (graph[0].reason, graph[0].table, graph[0].key) == ("depends", agent, edge), graph
    assert _problems(lab, name, planted) == [{"line": at + 2, "key": f"depends.{agent}.{edge}", "sentence": graph[0].sentence}]


def test_graph_switch_s5_inside_depends_and_graphs_sentence_left_out(served, tmp_path: Path) -> None:
    """F9.17 inside `[depends]`: an absolute path in the agent's `paths` is F9.17's problem, on
    that key, and Graph's sentence for the same table is left out."""
    lab, name, text = _clean(served, tmp_path)
    agent = tomllib.loads(text)["system"]["name"]
    planted = text.replace('paths = ["', 'paths = ["/Users/made-up/shop-agent/agent", "', 1)
    assert planted != text
    graph = _graph(planted)
    assert graph and graph[0].table == agent, graph
    problems = _problems(lab, name, planted)
    assert [p["key"] for p in problems] == [f"depends.{agent}.paths"], problems
    assert problems[0]["sentence"] == "This is an absolute path. poisson.toml holds paths relative to the repo's top."
    assert "/Users/made-up" not in json.dumps(problems)


def test_graph_switch_a_keys_value_inside_depends_is_never_repeated(served, tmp_path: Path) -> None:
    """F9.17 inside `[depends]`: a key's value planted in a `[depends]` table is F9.17's problem
    with its line and key, and no sentence of O10's or of Graph's repeats it."""
    lab, name, text = _clean(served, tmp_path)
    agent = tomllib.loads(text)["system"]["name"]
    value = s.KEY_VALUES[0]
    header = f"[depends.{agent}]"
    lines = text.splitlines(keepends=True)
    at = next(i for i, line in enumerate(lines) if line.strip() == header)
    lines.insert(at + 1, f"names = [{json.dumps(value)}]\n")
    planted = "".join(lines)
    problems = _problems(lab, name, planted)
    mine = [p for p in problems if p["key"] == f"depends.{agent}.names"]
    assert len(mine) == 1 and mine[0]["line"] == at + 2, problems
    assert value not in json.dumps(problems, ensure_ascii=False) and "F9KEYMARKER" not in json.dumps(problems), problems
