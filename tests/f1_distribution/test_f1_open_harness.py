"""The open harness's import rules, beside the other files of F1's tests.

The local runs ship three folders of the wheel, and exactly those three are exempt from F1.7's
two rules, as the server and the model access are, and nothing more:

- `poisson_labs/harness/`: the standard library's network modules are allowed; the third-party
  modules allowed are exactly `poisson_prove`, `opentelemetry`, `httpx`, `requests`, `openai`,
  `agents`, `deepeval` and `ragas`;
- `poisson_labs/tape/`: the network modules are allowed; no third-party module;
- `poisson_labs/runs/`: no network module; the third-party modules allowed are `poisson_prove`
  and `poisson_graph.map`, for Graph's `core_paths`; nothing else of Graph's, not
  `poisson_graph` alone and not its downstream package.

Everywhere else F1.7's rules stand. "Exactly" is read as it is said: inside the
three folders the MCP SDK and poisson-graph's two are on no list, so they are refused there
too. A folder is the folder and what is under it. `harness.py`, `harness_extra/` and another
folder's `harness/` are not it, and no folder's allowance is lent to another's.

Seven tests in `test_f1_built.py`, `test_f1_server.py` and `test_f1_extras.py` hold these rules
for the whole wheel. These tests hold the edges. On a build without the three folders the three
reads of the wheel below see no file, and they hold when the files arrive; the readings they
use are held by the tests that plant imports in sources of their own.
"""

from __future__ import annotations

import f1_support as s
from f1_support import Lab

P = s.PACKAGE
#: The harness's eight, written out here and not read from f1_support, so that a list changed
#: there is seen by these tests and not changed along with them.
THE_EIGHT = ("poisson_prove", "opentelemetry", "httpx", "requests", "openai", "agents", "deepeval", "ragas")
#: The standard library's network modules, each by a name a file would write.
NETWORK = ("socket", "socketserver", "ssl", "http.client", "http.server", "urllib.request")
#: A third-party module of every kind a folder might be asked about: the eight, the two other
#: tools, the providers' packages, the SDK and poisson-graph's, and some neither list holds.
#: (`poisson_graph.downstream` and `poisson_graph.map` are poisson-graph's two, which the reading
#: lets by outside the three folders; inside them only `runs/` takes the map.)
ASKED = ("poisson_prove", "poisson_trace", "opentelemetry", "httpx", "requests", "openai", "agents", "deepeval", "ragas",
         "anthropic", "httpx2", "mcp", "mcp_types", "poisson_graph.downstream", "poisson_graph.map", "pandas", "numpy",
         "flask")  # fmt: skip
#: What `runs/` takes beyond the standard library, written out here too.
RUNS_TAKE = ("poisson_prove", "poisson_graph.map")
FOLDER = {"harness": s.HARNESS, "tape": s.TAPE, "runs": s.RUNS}


def refused(sources: dict[str, str]) -> list[str]:
    """F1.7's reading of a mapping of file name to source: each import that a rule refuses in
    the file it is named in, as `file:line module (rule)`. The wheel's three folders are read
    with this, and so are the planted sources below."""
    found = []
    for name, source in sorted(sources.items()):
        for line, module in s.imported(source):
            if s.third_party(module, name):
                found.append(f"{name}:{line} {module} (third party)")
            if s.network(module, name):
                found.append(f"{name}:{line} {module} (network)")
    return found


def in_folder(lab: Lab, folder: str) -> dict[str, str]:
    return {name: source for name, source in lab.wheel.sources().items() if name.startswith(folder)}


# --- the three folders and their lists ------------------------------------------------------------


def test_f1_s6_the_three_folders_and_their_lists_are_the_rulings() -> None:
    assert (s.HARNESS, s.TAPE, s.RUNS) == ("poisson_labs/harness/", "poisson_labs/tape/", "poisson_labs/runs/")
    assert s.OPEN_THIRD_PARTY == {
        "poisson_labs/harness/": ("poisson_prove", "opentelemetry", "httpx", "requests", "openai", "agents", "deepeval", "ragas"),
        "poisson_labs/tape/": (),
        "poisson_labs/runs/": ("poisson_prove", "poisson_graph.map"),
    }  # fmt: skip
    assert s.OPEN_NETWORK == ("poisson_labs/harness/", "poisson_labs/tape/")


# --- what each folder may import: the reading ---------------------------------------------------


def test_f1_s6_the_harness_may_import_a_network_module_and_exactly_its_eight_third_party_modules() -> None:
    for file in (f"{s.HARNESS}lifecycle.py", f"{s.HARNESS}adapters/deepeval_adapter.py", f"{s.HARNESS}a/b/c/deep.py"):
        assert [m for m in NETWORK if s.network(m, file)] == [], file
        for module in THE_EIGHT:
            for named in (module, f"{module}.sub", f"{module}.sub.deeper"):
                assert not s.third_party(named, file), (file, named)
        not_named = [m for m in ASKED if m not in THE_EIGHT]
        assert [m for m in not_named if not s.third_party(m, file)] == [], file


def test_f1_s6_the_harness_refuses_a_module_whose_name_only_starts_like_one_on_its_list() -> None:
    file = f"{s.HARNESS}lifecycle.py"
    lookalikes = ("httpx2", "httpx_sse", "requests_toolbelt", "openai_agents", "agents_sdk", "ragas_extra", "deepevalx",
                  "opentelemetry_sdk", "poisson_prove_extra", "poisson_proved")  # fmt: skip
    assert [m for m in lookalikes if not s.third_party(m, file)] == []


def test_f1_s6_the_tape_may_import_a_network_module_and_no_third_party_module() -> None:
    for file in (f"{s.TAPE}gateway.py", f"{s.TAPE}formats/v1/writer.py"):
        assert [m for m in NETWORK if s.network(m, file)] == [], file
        assert [m for m in ASKED if not s.third_party(m, file)] == [], file
        assert [m for m in (*THE_EIGHT, "poisson_prove.store") if not s.third_party(m, file)] == [], file


def test_f1_s6_runs_may_import_poisson_prove_and_graphs_map_and_no_other_third_party_module_and_no_network_module() -> None:
    """`runs/` takes `poisson_graph.map` and what is under it, and refuses the rest of Graph."""
    for file in (f"{s.RUNS}arms.py", f"{s.RUNS}store/reader.py", f"{s.RUNS}_core.py"):
        assert [m for m in ("poisson_prove", "poisson_prove.store", "poisson_prove.store.Store") if s.third_party(m, file)] == []
        assert [m for m in ("poisson_graph.map", "poisson_graph.map.core_paths", "poisson_graph.map.CorePaths")
                if s.third_party(m, file)] == []  # fmt: skip
        assert [m for m in ASKED if m not in RUNS_TAKE and not s.third_party(m, file)] == [], file
        others = ("poisson_graph", "poisson_graph.downstream", "poisson_graph.git", "poisson_graph.setup", "poisson_graph.otel",
                  "poisson_graph.sets", "poisson_graph._map_file", "poisson_graph.mapx", "poisson_graph_map")  # fmt: skip
        assert [m for m in others if not s.third_party(m, file)] == [], file
        assert [m for m in NETWORK if not s.network(m, file)] == [], file


def test_f1_s6_each_folder_refuses_a_module_not_on_its_own_list() -> None:
    """Three refusals, and the neighbours of each: runs/ importing httpx, tape/ importing
    openai, harness/ importing a module no list names."""
    assert s.third_party("httpx", f"{s.RUNS}arms.py")
    assert s.third_party("httpx.AsyncClient", f"{s.RUNS}arms.py")
    assert s.third_party("openai", f"{s.TAPE}gateway.py")
    assert s.third_party("poisson_prove", f"{s.TAPE}gateway.py")
    assert s.third_party("pandas", f"{s.HARNESS}lifecycle.py")
    assert s.third_party("anthropic", f"{s.HARNESS}lifecycle.py")
    assert s.network("socket", f"{s.RUNS}arms.py") and s.network("http.client", f"{s.RUNS}arms.py")


def test_f1_s6_the_exemption_covers_the_folder_and_its_subfolders_and_nothing_beside_them() -> None:
    outside = (
        f"{P}/harness.py", f"{P}/harness_extra/x.py", f"{P}/harnesses/x.py", f"{P}/harness2/x.py",
        f"{P}/tape.py", f"{P}/tapes/x.py", f"{P}/tape_old/x.py",
        f"{P}/runs.py", f"{P}/runs_old/x.py", f"{P}/runs2/x.py",
        f"{P}/other/harness/x.py", f"{P}/other/tape/x.py", f"{P}/other/runs/x.py",
        f"{P}/downstream/harness/x.py", f"{P}/cli.py", f"{P}/__init__.py",
        "harness/x.py", "tape/x.py", "runs/x.py", f"x/{P}/harness/x.py",
    )  # fmt: skip
    for file in outside:
        assert s.network("socket", file), f"{file} may import a network module"
        for module in ("httpx", "openai", "poisson_prove", "opentelemetry", "pandas"):
            assert s.third_party(module, file), f"{file} may import {module}"


def test_f1_s6_no_folders_allowance_is_lent_to_another() -> None:
    """The matrix: for each folder, each module of `ASKED` is refused unless it is one that
    folder's rule allows, and each network module is refused unless the folder may."""
    lets_by = {"mcp", "poisson_graph.downstream", "poisson_graph.map"}  # F1.7's own, for every file not named here
    allowed = {
        "the server": (f"{s.SERVER}_tools.py", lets_by | {"poisson_prove", "poisson_trace"}),
        "the model access": (f"{s.MODEL}providers.py", lets_by | {"anthropic", "openai", "httpx2"}),
        "the harness": (f"{s.HARNESS}lifecycle.py", set(THE_EIGHT)),
        "the tape": (f"{s.TAPE}gateway.py", set()),
        "runs": (f"{s.RUNS}arms.py", set(RUNS_TAKE)),
        "any other file": (f"{P}/cli.py", lets_by),
    }
    for who, (file, ok) in allowed.items():
        assert [m for m in ASKED if s.third_party(m, file) != (m not in ok)] == [], who
    may_import_a_network_module = {"the server", "the model access", "the harness", "the tape"}
    for who, (file, _) in allowed.items():
        assert [m for m in NETWORK if s.network(m, file) != (who not in may_import_a_network_module)] == [], who


def test_f1_s6_the_other_folders_keep_what_stages_2_and_3_gave_them() -> None:
    """The server may still import Prove's and Trace's packages, the model access the providers'
    and httpx2, and neither gains the harness's list."""
    assert not s.third_party("poisson_trace", f"{s.SERVER}_tools.py") and not s.third_party("poisson_prove", f"{s.SERVER}_tools.py")
    assert [m for m in THE_EIGHT if m not in s.SERVER_TOOLS and s.third_party(m, f"{s.SERVER}_tools.py")] == [
        m for m in THE_EIGHT if m not in s.SERVER_TOOLS
    ]
    assert not s.third_party("anthropic", f"{s.MODEL}providers.py") and not s.third_party("httpx2", f"{s.MODEL}providers.py")
    assert s.third_party("httpx", f"{s.MODEL}providers.py") and s.third_party("poisson_prove", f"{s.MODEL}providers.py")


# --- the wheel: each folder's files, when the build ships them ----------------------------------


def test_f1_s6_no_file_of_the_harness_imports_a_module_off_the_harness_list(lab: Lab) -> None:
    assert refused(in_folder(lab, s.HARNESS)) == []


def test_f1_s6_no_file_of_the_tape_imports_a_third_party_module(lab: Lab) -> None:
    assert refused(in_folder(lab, s.TAPE)) == []


def test_f1_s6_no_file_of_runs_imports_a_network_module_or_a_third_party_module_but_poisson_prove_and_graphs_map(lab: Lab) -> None:
    assert refused(in_folder(lab, s.RUNS)) == []


# --- the readings can fail ----------------------------------------------------------------------


def test_f1_s6_the_reading_sees_what_each_folder_refuses_and_lets_what_it_allows() -> None:
    """Planted sources, one import each, through the reading the wheel's three folders and the
    seven whole-wheel tests use."""
    allowed = {
        f"{s.HARNESS}lifecycle.py": "import socket, http.client\nimport poisson_prove\nfrom opentelemetry.sdk.trace import X\n",
        f"{s.HARNESS}adapters/deep/x.py": "import httpx, requests\nfrom openai import AsyncOpenAI\nimport agents, deepeval, ragas\n",
        f"{s.HARNESS}late.py": "def f():\n    import urllib.request\n    from poisson_prove.chaos import y\n",
        f"{s.TAPE}gateway.py": "import http.server, socketserver, ssl\nfrom urllib import request\n",
        f"{s.TAPE}formats/v1/writer.py": "import json, hashlib\nfrom poisson_labs.server import engines\n",
        f"{s.RUNS}arms.py": "from poisson_prove.store import Store\nimport json\n",
        f"{s.RUNS}store/reader.py": "def f():\n    import poisson_prove\n",
        f"{s.RUNS}_core.py": "from poisson_graph.map import CorePaths, core_paths\n",
    }  # fmt: skip
    assert refused(allowed) == []
    planted = {
        f"{s.RUNS}a.py": "import httpx\n",
        f"{s.RUNS}b.py": "import socket\n",
        f"{s.RUNS}c/d.py": "def f():\n    from http.client import HTTPConnection\n",
        f"{s.TAPE}a.py": "import openai\n",
        f"{s.TAPE}b.py": "from poisson_prove import x\n",
        f"{s.TAPE}c.py": "import importlib\nimportlib.import_module('requests')\n",
        f"{s.HARNESS}a.py": "import pandas\n",
        f"{s.HARNESS}b.py": "import anthropic\n",
        f"{s.HARNESS}c.py": "import mcp\n",
        f"{s.HARNESS}d.py": "import httpx2\n",
        f"{s.HARNESS}e.py": "import poisson_trace\n",
        f"{s.HARNESS}f.py": "from poisson_graph.downstream import x\n",
        f"{s.HARNESS}g.py": "from poisson_graph.map import core_paths\n",
        f"{s.TAPE}d.py": "import poisson_graph.map\n",
        f"{s.RUNS}e.py": "import poisson_graph\n",
        f"{s.RUNS}f.py": "from poisson_graph.downstream import x\n",
        f"{P}/harness.py": "import socket\n",
        f"{P}/harness_extra/x.py": "import httpx\n",
        f"{P}/tapes/x.py": "import socket\n",
        f"{P}/runs_old/x.py": "import poisson_prove\n",
        f"{P}/other/harness/x.py": "import requests\n",
        f"{P}/cli.py": "import ssl\n",
    }  # fmt: skip
    assert refused(planted) == [
        f"{P}/cli.py:1 ssl (network)",
        f"{P}/harness.py:1 socket (network)",
        f"{s.HARNESS}a.py:1 pandas (third party)",
        f"{s.HARNESS}b.py:1 anthropic (third party)",
        f"{s.HARNESS}c.py:1 mcp (third party)",
        f"{s.HARNESS}d.py:1 httpx2 (third party)",
        f"{s.HARNESS}e.py:1 poisson_trace (third party)",
        f"{s.HARNESS}f.py:1 poisson_graph.downstream (third party)",
        f"{s.HARNESS}f.py:1 poisson_graph.downstream.x (third party)",
        f"{s.HARNESS}g.py:1 poisson_graph.map (third party)",
        f"{s.HARNESS}g.py:1 poisson_graph.map.core_paths (third party)",
        f"{P}/harness_extra/x.py:1 httpx (third party)",
        f"{P}/other/harness/x.py:1 requests (third party)",
        f"{s.RUNS}a.py:1 httpx (third party)",
        f"{s.RUNS}b.py:1 socket (network)",
        f"{s.RUNS}c/d.py:2 http.client (network)",
        f"{s.RUNS}c/d.py:2 http.client.HTTPConnection (network)",
        f"{s.RUNS}e.py:1 poisson_graph (third party)",
        f"{s.RUNS}f.py:1 poisson_graph.downstream (third party)",
        f"{s.RUNS}f.py:1 poisson_graph.downstream.x (third party)",
        f"{P}/runs_old/x.py:1 poisson_prove (third party)",
        f"{s.TAPE}a.py:1 openai (third party)",
        f"{s.TAPE}b.py:1 poisson_prove (third party)",
        f"{s.TAPE}b.py:1 poisson_prove.x (third party)",
        f"{s.TAPE}c.py:2 requests (third party)",
        f"{s.TAPE}d.py:1 poisson_graph.map (third party)",
        f"{P}/tapes/x.py:1 socket (network)",
    ]  # fmt: skip
