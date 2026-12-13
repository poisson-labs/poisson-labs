"""Make `tools/upstream/`: the change library's own documents for the fixture's system.

Run from `contract-tests/`, with `poisson-graph` 0.1.0 and this package installed and `git`
on PATH, after `tools/build_fixture.py` has written the repo's files:

    python tools/build_fixture.py
    python tools/build_upstream.py
    python tools/build_fixture.py

Until 1.1.4 the fixture's map, `declared` and downstream envelopes were made up. In 1.1.4 they
were what poisson-graph printed for a small mirror system, because the library refused the
fixture's own `repo/poisson.toml`. From 1.1.5 that setup file is one the library accepts, and
the documents are what the library prints for **the fixture itself**: this script builds the
`base` scene with the package's own builder (`poisson_contract_tests.fixture.build`, the folder
every test is handed), and asks the library the fixture's six questions there. Nothing is laid
over that folder but the file of recorded runs, which the library's own writer makes from the
fixture's capture rows (`capture/<run>/rows.json`: each conversation's scenario and the tools
it called). The mirror system is gone.

The inputs are the ones the lab's own downstream layer gives the library: the environment `local`;
the registration's `here`, `repos` and accept time, as built; the run layer beside the setup
file; when the agent's own code last changed, read from git as the last commit to touch the
file `[entry] target` names; 30 runs at least. Each envelope is kept as `to_json` printed it.
The map and `declared` are the ones inside the first envelope, so they are never a second copy.

`build_fixture.py` copies `tools/upstream/` into the fixture and stays standard library only;
the first run above gives this script the repo's files, the second copies what it printed.
`harness/test_real_setup.py` holds the two together: with the library installed, it asks the
same questions of a freshly built folder and fails when a kept document differs by a byte.
Nothing here runs an agent, a model or a key. No envelope holds a path of this machine.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import tomllib
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import build_fixture as B  # noqa: E402

OUT = HERE / "upstream"
ENVIRONMENT = "local"
MIN_RUNS = 30
#: A repo the setup file does not declare, for the question with a file that is on no part.
UNDECLARED = ("cs-billing", "billing/charge.py")
CASES = ("node", "node_kind", "files", "files_unmatched", "working_tree", "pull_request")


def git(repo: Path, *args: str) -> str:
    from poisson_contract_tests import fixture

    return fixture._git(repo, *args).strip()


def write_runs(built: Path) -> Path:
    """The file of recorded runs, made by the library's own writer from the fixture's capture
    rows: one run for each conversation of the baseline and of every arm, with its scenario,
    its run's time and the tools it called."""
    import poisson_graph.downstream as dwn1
    from poisson_contract_tests import fixture

    fx = fixture.Fixture(built)
    runs = []
    for run in fx.runs:
        at = fixture.parse_utc(run["created_at"])
        for row in fx.rows(run["name"]):
            runs.append(dwn1.LayerRun(scenario=row["scenario"], at=at, tools=tuple(row["tools_called"]), count=1))
    layer = built / "repo" / ".poisson" / "upstream" / "layer.json"
    dwn1.write_layer(str(layer), system=fx.system, environment=ENVIRONMENT, core_changed_at=None, runs=runs)
    return layer


def core_changed_at(home: Path):
    """When the agent's own code last changed: the last commit to touch the file the setup's
    entry names. From 1.1.7 the entry is a symbol, `module:function`, as the
    open harness's loader requires; its file is the module's, `agent.app` being `agent/app.py`."""
    target = tomllib.loads((home / "poisson.toml").read_text(encoding="utf-8"))["entry"]["target"]
    module = target.split(":", 1)[0]
    last = git(home, "log", "-1", "--format=%cI", "--", module.replace(".", "/") + ".py")
    assert last, f"no commit touched the entry's file, {module}"
    return datetime.fromisoformat(last).astimezone(timezone.utc)


def questions(home: Path, dwn1) -> list[tuple[str, dict, object]]:
    """The fixture's six questions: its name, the request body a client sends, and the ask the
    lab's own layer makes of it."""
    tools = str(home / "agent" / "tools.py")
    # The working tree is compared with the commit that was the tip five days before the clock.
    since = git(home, "rev-list", "-n", "1", "--before=" + B.utc(B.NOW - timedelta(days=5)), "HEAD")
    return [
        ("node", {"ask": "node", "node": "orders-api"}, dwn1.AskNode(name="orders-api", change_kind=None)),
        ("node_kind", {"ask": "node", "node": "orders-api", "change_kind": "code_deploy"},
         dwn1.AskNode(name="orders-api", change_kind="code_deploy")),
        ("files", {"ask": "files", "files": ["agent/tools.py"]}, dwn1.AskFiles(paths=(tools,), repo_paths=())),
        ("files_unmatched", {"ask": "files", "files": ["agent/tools.py", {"repo": UNDECLARED[0], "path": UNDECLARED[1]}]},
         dwn1.AskFiles(paths=(tools,), repo_paths=(UNDECLARED,))),
        ("working_tree", {"ask": "working_tree", "since": since}, dwn1.AskWorkingTree(since=since)),
        # The fixture's history is one branch, so the pull request asked about is its last commit.
        ("pull_request", {"ask": "pull_request", "base": "main~1", "head": "HEAD", "repo": B.HERE_REPO},
         dwn1.AskPullRequest(repo=B.HERE_REPO, base="main~1", head="HEAD")),
    ]


def ask_all(root: Path) -> dict[str, tuple[dict, str]]:
    """Build the fixture's `base` scene under `root` and ask the library the six questions there.
    Gives each case's request and the envelope as `to_json` printed it."""
    import poisson_graph.downstream as dwn1
    from poisson_contract_tests import fixture

    built = fixture.build("base", root / "fixture")
    fx = fixture.Fixture(built)
    home = built / "repo"
    registration = fx.registration
    layer = write_runs(built)
    changed_at = core_changed_at(home)
    made = {}
    for case, request, ask in questions(home, dwn1):
        answer = dwn1.downstream(setup=str(home / "poisson.toml"), map_file=None, ask=ask, environment=ENVIRONMENT,
                                 repos=dict(registration["repos"]), home=registration["here"], layer=str(layer),
                                 core_changed_at=changed_at, min_runs=MIN_RUNS,
                                 as_of=fixture.parse_utc(registration["accepted_at"]))
        text = dwn1.to_json(answer)
        assert str(root) not in text and str(root.resolve()) not in text, f"the {case} envelope holds a path of this machine"
        made[case] = (request, text)
    return made


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        made = ask_all(Path(tmp).resolve())
    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / "downstream").mkdir(parents=True)
    first = json.loads(made["node"][1])
    # The map and `declared` O18 carries are the ones inside an envelope, as printed there.
    (OUT / "system_map.json").write_text(json.dumps(first["map"], indent=2) + "\n", encoding="utf-8")
    (OUT / "declared.json").write_text(json.dumps(first["declared"], indent=2) + "\n", encoding="utf-8")
    requests = {}
    for case, (request, text) in made.items():
        (OUT / "downstream" / f"{case}.json").write_text(text + "\n", encoding="utf-8")
        requests[case] = request
    (OUT / "requests.json").write_text(json.dumps(requests, indent=2) + "\n", encoding="utf-8")
    print(f"wrote the map, declared and {len(made)} envelopes under {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
