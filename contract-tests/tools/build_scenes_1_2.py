"""Write the 1.2 scenes of the group O and L tests into `src/poisson_contract_tests/fixture_1_2/`.

    python tools/build_scenes_1_2.py      # from contract-tests/

Standard library only, and deterministic. It reads the base fixture (`fixture/`, which
`tools/build_fixture.py` writes whole) and writes, beside it and never into it:

- `fixture_1_2/scenes.json`: the scenes, the `plain` line of the wording script, and the manifest block
  `added.scenes` the tests read;
- `fixture_1_2/scenes/<scene>/...`: a scene's own files;
- `fixture_1_2/files/bare-agent/`: a folder with an agent and no setup file, in every built folder.

Run it again after `tools/build_fixture.py` changes the capture rows or Prove's runs document.
FIXTURE.md, "Added at 1.2", describes each scene.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "src" / "poisson_contract_tests"
BASE = ROOT / "fixture"
OUT = ROOT / "fixture_1_2"

#: The captured arm whose rows two scenes change: the model swap's.
ARM = "capture/cs-agents-arm-12/rows.json"
#: A stored span id longer than Trace writes as it is (80 characters), and one that is not printable.
LONG_ID = "span-" + "0123456789" * 9 + "-long"
UNPRINTABLE_ID = "s1-2\tstep"
#: The one sentence of the plain wording model: the model swap's own verdict word, and no number. The two
#: others add to it a verdict word the document does not hold, and a number, each alone (OT70: planted apart).
PLAIN = ["The verdict is higher."]
PLAIN_ADDS_WORD = ["The verdict is higher, and clearly safer."]
PLAIN_ADDS_NUMBER = ["The verdict is higher by 12 points."]
#: The comparison whose `diff` document is of no family a backend reads: another tool's document, at a higher
#: number than any Prove document a backend reads. The base fixture's `schema_2` comparison is Prove's `diff/2`, a family a backend
#: reads at a higher major, which is `tool_too_new`; this scene is the other reason, `schema` (OT37).
SCHEMA_2 = "prove/comparisons/cs-agents-compare-10/diff.json"
SCHEMA_OTHER = "acme.diff/2"
#: Prove's entry for a run no plan of the lab made, and with no cost.
#: Prove 0.5.0's eleven keys, as the fixture's own entries (1.2.8).
FOREIGN = {"number": 15, "run_id": "prove-run-outside-1", "run_name": "outside-1", "status": "complete", "backend": "local",
           "target_id": "cs-agents", "t_unit": "tool_calls", "rows": 2, "no_outcome": 0, "created_at": "2026-11-14T08:30:00Z",
           "poisson_prove_version": "0.5.0"}
#: An API wording model, as the `wording_api` scene names it: a row of the fixture's price table (1.2.13, OT125).
WORDING_API_MODEL = {"model": "gpt-4.1-mini", "provider": "openai"}
#: The `[[hosts]]` rows the `tool_hosts` scene adds after the setup file's own `openai` row: a tool host whose address
#: carries a credential and a query, and one on this machine over plain http (1.2.13, OT126).
TOOL_HOSTS = '\n[[hosts]]\nname = "orders-api"\nurl = "https://svc:made-up@orders.example.invalid/v1?region=eu"\n' \
             '\n[[hosts]]\nname = "notify-local"\nurl = "http://127.0.0.1:8765/notify"\n'
#: What a plan of the `tool_hosts` scene answers in `hosts`, in the setup file's order.
TOOL_HOSTS_SERVED = [{"name": "openai", "url": "https://api.openai.com/v1", "for": "model"},
                     {"name": "orders-api", "url": "https://orders.example.invalid/v1", "for": "tool"},
                     {"name": "notify-local", "url": "http://127.0.0.1:8765/notify", "for": "tool"}]
#: A `[[hosts]]` row over plain http to a host that is not this machine (1.2.13, OT126).
PLAIN_HTTP = "orders-api"
PLAIN_HTTP_ROW = f'\n[[hosts]]\nname = "{PLAIN_HTTP}"\nurl = "http://orders.example.invalid/v1"\n'


def write(rel: str, data: object | str) -> None:
    path = OUT / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data if isinstance(data, str) else json.dumps(data, indent=2) + "\n", encoding="utf-8")


def long_span_rows() -> dict:
    """The arm's rows with one stored span id of 100 characters, the root span's, so its children's `parent` names it,
    and one holding a tab, each changed with every `parent` that names it, in the first row."""
    doc = json.loads((BASE / ARM).read_text(encoding="utf-8"))
    row = doc["rows"][0]
    old = {row["spans"][0]["id"]: LONG_ID, row["spans"][2]["id"]: UNPRINTABLE_ID}
    for span in row["spans"]:
        span["id"] = old.get(span["id"], span["id"])
        span["parent"] = old.get(span["parent"], span["parent"])
    return doc


def one_scenario_rows() -> dict:
    """The arm's rows of one scenario alone: a captured run of that scenario only."""
    doc = json.loads((BASE / ARM).read_text(encoding="utf-8"))
    first = doc["rows"][0]["scenario"]
    doc["rows"] = [r for r in doc["rows"] if r["scenario"] == first]
    return doc


def tool_hosts_files() -> tuple[str, dict]:
    """The setup file with the two tool hosts added, committed, and the registration that accepted it."""
    text = (BASE / "repo" / "poisson.toml").read_text(encoding="utf-8") + TOOL_HOSTS
    registration = json.loads((BASE / "repo" / "dot-poisson" / "lab" / "registration.json").read_text(encoding="utf-8"))
    registration["setup_sha256"] = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return text, registration


def main() -> None:
    if OUT.joinpath("scenes").exists():
        for scene in ("span_ids_long", "one_scenario", "schema_other", "tool_hosts"):
            shutil.rmtree(OUT / "scenes" / scene, ignore_errors=True)
    shutil.rmtree(OUT / "files" / "bare-agent", ignore_errors=True)
    write(f"scenes/span_ids_long/{ARM}", long_span_rows())
    rows = one_scenario_rows()
    write(f"scenes/one_scenario/{ARM}", rows)
    other = json.loads((BASE / SCHEMA_2).read_text(encoding="utf-8"))
    other["schema"] = SCHEMA_OTHER
    write(f"scenes/schema_other/{SCHEMA_2}", other)
    setup, registration = tool_hosts_files()
    write("scenes/tool_hosts/repo/poisson.toml", setup)
    write("scenes/tool_hosts/repo/dot-poisson/lab/registration.json", registration)
    write("files/bare-agent/agent/app.py", "def answer(message):\n    return 'hello'\n")
    scenario = rows["rows"][0]["scenario"]
    block = {
        "about": "The scenes of contract 1.2's group O and L tests (FIXTURE.md, 'Added at 1.2'); written by tools/build_scenes_1_2.py.",
        "scenes": {
            "wording_plain": {"about": "a stand-in wording model whose sentence holds no number and only the document's own verdict word (OT70)",
                              "files": [], "flags": {"wording": "plain"}},
            "wording_plain_adds_word": {"about": "the plain sentence with a verdict word the document does not hold, and no number (OT70)",
                                        "files": [], "flags": {"wording": "plain_adds_word"}},
            "wording_plain_adds_number": {"about": "the plain sentence with a number, and no other verdict word (OT70)",
                                          "files": [], "flags": {"wording": "plain_adds_number"}},
            "span_ids_long": {"about": "the model swap's arm stores one span id of 100 characters and one holding a tab (OT111)",
                              "files": [ARM], "flags": {}},
            "one_scenario": {"about": f"the model swap's arm holds rows of `{scenario}` alone, and Prove has no scenario filter: a plan "
                                      "naming scenarios gets no dry-run document (OT99)",
                             "files": [ARM], "flags": {"scenario_filter": False}},
            "setup_unaccepted": {"about": "a line was added to the setup file since it was accepted (OT113)", "files": [], "flags": {},
                                 "appends": {"repo/poisson.toml": "\n# a line added after the setup was accepted\n"}},
            "setup_invalid": {"about": "the setup file holds a table that does not close (OT113)", "files": [], "flags": {},
                              "appends": {"repo/poisson.toml": "\n[not a table\n"}},
            "schema_other": {"about": f"the `schema_2` comparison's `diff` document says `{SCHEMA_OTHER}`, an id of no family a backend "
                                      "reads: not read for the reason `schema`, not `tool_too_new` (OT37)",
                             "files": [SCHEMA_2], "flags": {}},
            "foreign_run": {"about": "Prove's store holds a run no plan of the lab made, with no cost (OT118)", "files": [], "flags": {},
                            "json_appends": {"prove/runs.json": [["runs", FOREIGN]]}},
            "wording_api": {"about": f"an API wording model, `{WORDING_API_MODEL['model']}` of `{WORDING_API_MODEL['provider']}`, that says "
                                     "the plain sentence; the backend calls it only when asked (OT125)",
                            "files": [], "flags": {"wording": "plain", "wording_model": WORDING_API_MODEL}},
            "tool_hosts": {"about": "the setup file, accepted as it stands, adds two tool hosts after its model host: one whose address "
                                    "carries a credential and a query, one on this machine over plain http (OT126)",
                           "files": ["repo/poisson.toml", "repo/dot-poisson/lab/registration.json"], "committed": ["repo/poisson.toml"],
                           "flags": {}},
            "plain_http_host": {"about": "a `[[hosts]]` row over plain http to a host that is not this machine, added to the setup "
                                         "file (OT126)", "files": [], "flags": {}, "appends": {"repo/poisson.toml": PLAIN_HTTP_ROW}},
        },
        "wording": {"plain": PLAIN, "plain_adds_word": PLAIN_ADDS_WORD, "plain_adds_number": PLAIN_ADDS_NUMBER},
        "manifest": {"one_scenario": scenario, "long_span_ids": [LONG_ID, UNPRINTABLE_ID], "foreign_run": FOREIGN["run_id"], "schema_other": SCHEMA_OTHER,
                     "bare_folder": "bare-agent", "bare_slug": "bare-agent", "unregistered_slug": "cs-billing",
                     "wording_api": WORDING_API_MODEL, "tool_hosts": TOOL_HOSTS_SERVED, "plain_http_host": PLAIN_HTTP},
    }
    write("scenes.json", block)


if __name__ == "__main__":
    main()
