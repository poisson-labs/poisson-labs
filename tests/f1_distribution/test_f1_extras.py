"""F1 for the extras and the lab's model access, beside the other files of F1's tests.

The chat's model is spoken to with the standard library (Ollama, on this machine), with the
official `anthropic` package only under `poisson-labs[anthropic]`, and with the official
`openai` package only under `poisson-labs[openai]`, each imported only when that provider is in
use. So:

- the wheel and the sdist define the two extras `anthropic` and `openai`. Each brings one
  requirement, the provider's own package, with a floor at the version this release's tests
  ran against and no cap. The other two extras, `deepeval` and `ragas`, are the open harness's
  (`test_f1_dependencies.py`);
- the open harness needs `openai`, so the plain install requires it and brings it; a plain
  install never brings `anthropic`;
- F1.7's two rules, "no network module" and "no third-party module but mcp and
  poisson-graph's two", hold for every file outside `poisson_labs/server/` and
  `poisson_labs/model/`. Inside `poisson_labs/model/` the standard library's network modules
  are allowed, and the only third-party modules are `anthropic`, `openai` and `httpx2` (which
  both are built on), each named only in a text handed to `import_module`, never in an import
  statement, so that importing the lab's model access imports none of them.

The open harness's three folders, `poisson_labs/harness/`, `poisson_labs/tape/` and
`poisson_labs/runs/`, are left out of the rules above too, each of those three read against a
list of its own, and `poisson_labs/harness/` may name `openai`
(`test_f1_open_harness.py`).

Lane I installs the wheel with each extra from the folder of wheels, which must hold
`anthropic` and `openai` and what they need.
"""

from __future__ import annotations

import ast
import tomllib
from decimal import Decimal

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

import f1_support as s
from f1_support import Env, Lab

MODEL = f"{s.PACKAGE}/model/"
SERVER = f"{s.PACKAGE}/server/"
EXTRAS = {"anthropic": ("anthropic", "2.14.0"), "openai": ("openai", "3.59.0")}
#: What the model access may name beyond the rest of the package, and only through `import_module`.
PROVIDER_MODULES = ("anthropic", "openai", "httpx2")
#: The standard library's network modules, as F1.7 lists them.
NETWORK = ("socket", "socketserver", "ssl", "http", "urllib.request", "ftplib", "smtplib", "smtpd",
           "poplib", "imaplib", "nntplib", "telnetlib", "xmlrpc", "asyncore", "asynchat")  # fmt: skip
BARRED_IN_THE_MODEL = ("mcp", "mcp_types", "requests", "httpx", "urllib3", "aiohttp", "ollama", "litellm", "langchain",
                       "poisson_prove", "poisson_trace", "flask", "fastapi", "starlette", "uvicorn")  # fmt: skip


def _under(module: str, package: str) -> bool:
    return module == package or module.startswith(package + ".")


def _is_network(module: str) -> bool:
    return any(_under(module, barred) for barred in NETWORK)


def _is_third_party(module: str) -> bool:
    """F1.7's reading, with no file named: outside the standard library, the lab, the MCP SDK
    and poisson-graph's two."""
    return s.third_party(module)


def _imports(lab: Lab) -> list[tuple[str, int, str]]:
    return [(name, line, module) for name, source in sorted(lab.wheel.sources().items()) for line, module in s.imported(source)]


def _extra_lines(lab: Lab) -> dict[str, list[Requirement]]:
    found: dict[str, list[Requirement]] = {}
    for required in lab.wheel.requires:
        if s.for_an_extra(required):
            for extra in EXTRAS:
                if required.marker is not None and required.marker.evaluate({"extra": extra}):
                    found.setdefault(extra, []).append(required)
    return found


# --- the metadata ---------------------------------------------------------------------------------


def test_f1_s2_the_wheel_and_the_sdist_define_exactly_the_two_extras(lab: Lab) -> None:
    # These two, and the open harness's `deepeval` and `ragas`: four in all, whatever the
    # test's name says.
    for held in (lab.wheel.metadata, lab.sdist.metadata):
        assert sorted(held.get_all("Provides-Extra") or []) == ["anthropic", "deepeval", "openai", "ragas"]


def test_f1_s2_the_plain_installs_requirements_are_still_exactly_two(lab: Lab) -> None:
    # Thirteen, whatever the test's name says: `poisson-graph` and `mcp`, the open harness's six
    # (`openai` among them, never `anthropic`), the demo's wheel at one exact version, and the
    # four other tools. Tasks carries the one marker.
    thirteen = sorted([s.SDK, s.UPSTREAM, "httpx", "openai", "openinference-instrumentation-openai", "opentelemetry-api",
                     "opentelemetry-sdk", "poisson-labs-demo", "requests",
                     "poisson-prove", "poisson-trace", "poisson-tasks", "poisson-break"])
    plain = [one for one in lab.wheel.requires if not s.for_an_extra(one)]
    assert sorted(canonicalize_name(one.name) for one in plain) == thirteen
    for required in plain:
        marked = canonicalize_name(required.name) in s.MARKED
        assert (str(required.marker) == s.MARKER) if marked else (required.marker is None), str(required)
        assert not required.extras and required.url is None, str(required)
    assert lab.wheel.requirement_names == set(thirteen)


def test_f1_s2_each_extra_brings_one_requirement_the_providers_own_package(lab: Lab) -> None:
    lines = _extra_lines(lab)
    assert sorted(lines) == ["anthropic", "openai"]
    for extra, (package, _floor) in EXTRAS.items():
        (required,) = lines[extra]
        assert canonicalize_name(required.name) == package
        assert not required.extras and required.url is None, str(required)
        assert str(required.marker).replace("'", '"') == f'extra == "{extra}"', str(required.marker)
    # Four extras' lines: these two and `deepeval`'s and `ragas`'s.
    every = [one for one in lab.wheel.requires if s.for_an_extra(one)]
    assert len(every) == 4, [str(one) for one in every]
    # Seventeen lines in all, with the plain install's thirteen.
    assert len(lab.wheel.metadata.get_all("Requires-Dist") or []) == 17


def test_f1_s2_each_extra_has_a_floor_at_the_tested_version_and_no_cap(lab: Lab) -> None:
    lines = _extra_lines(lab)
    for extra, (_package, floor) in EXTRAS.items():
        (required,) = lines[extra]
        assert [one.operator for one in required.specifier] == [">="], str(required)
        assert s.same_bound(required, f">={floor}"), str(required)
        assert not s.has_upper_bound(required), str(required)
        major = int(floor.split(".")[0])
        assert required.specifier.contains(floor) and required.specifier.contains(f"{major + 3}.0.0")
        below = floor.rsplit(".", 2)[0] + f".{int(floor.split('.')[1]) - 1}.99"
        assert not required.specifier.contains(below), below


def test_f1_s2_only_mcp_carries_a_cap_still(lab: Lab) -> None:
    capped = sorted(canonicalize_name(one.name) for one in lab.wheel.requires
                    if s.has_upper_bound(one) and canonicalize_name(one.name) not in s.PINNED)
    assert capped == [s.SDK]
    assert s.releases()["capped"] == ["mcp"]


# --- the files ------------------------------------------------------------------------------------


def test_f1_s2_the_wheel_holds_the_model_access_and_its_price_table(lab: Lab) -> None:
    files = lab.wheel.files
    assert f"{MODEL}__init__.py" in files and f"{MODEL}prices.toml" in files
    held = [name for name in files if name.startswith(MODEL)]
    assert all(name.endswith(".py") or name == f"{MODEL}prices.toml" for name in held), held
    assert {name: why for name in held if (why := s.not_packaged(name))} == {}


def test_f1_s2_the_sdist_holds_the_same_model_files(lab: Lab) -> None:
    in_wheel = sorted(name for name in lab.wheel.files if name.startswith(MODEL))
    in_sdist = sorted(name[name.index(MODEL):] for name in lab.sdist.inside() if MODEL in name)
    assert in_sdist == in_wheel


def test_f1_s2_the_price_table_in_the_wheel_is_dated_rows_and_holds_no_key(lab: Lab) -> None:
    rows = tomllib.loads(lab.wheel.files[f"{MODEL}prices.toml"].decode("utf-8"), parse_float=Decimal)["price"]
    assert rows
    for row in rows:
        # A row may also carry the optional rates.
        optional = {"cache_read_usd_per_mtok", "cache_write_5m_usd_per_mtok", "cache_write_1h_usd_per_mtok",
                    "long_input_usd_per_mtok", "long_output_usd_per_mtok",
                    # The cache rates of a prompt above `long_above_tokens`, where the provider publishes them.
                    "long_cache_read_usd_per_mtok", "long_cache_write_5m_usd_per_mtok", "long_cache_write_1h_usd_per_mtok",
                    # OpenAI's published cache-write rates (kept 30 minutes, kept 12 hours), short and long prompts.
                    "cache_write_30m_usd_per_mtok", "cache_write_12h_usd_per_mtok",
                    "long_cache_write_30m_usd_per_mtok", "long_cache_write_12h_usd_per_mtok"}
        required = {"provider", "model", "input_usd_per_mtok", "output_usd_per_mtok", "as_of", "source"}
        # The most output tokens the model gives in one answer, with the page and the date it was read on.
        most = {"max_output_tokens", "max_output_as_of", "max_output_source"}
        # The model's context window, and the most one image is billed where the provider gives it: what
        # a part of a request that its bytes do not bound is held at. Each with its page and date.
        window = {"max_input_tokens", "max_input_as_of", "max_input_source"}
        image = {"max_image_tokens", "max_image_as_of", "max_image_source"}
        assert required | window <= set(row) <= required | optional | most | window | image | {"long_above_tokens"}, row
        assert not (image & set(row)) or image <= set(row), row
        for group in (window, image):
            if group <= set(row):
                tokens, as_of, source = (row[key] for key in sorted(group, key=lambda key: ("tokens" not in key, "as_of" not in key)))
                assert type(tokens) is int and tokens > 0 and source.startswith("https://") and hasattr(as_of, "isoformat"), row
        if most & set(row):
            assert most <= set(row) and type(row["max_output_tokens"]) is int and row["max_output_tokens"] > 0, row
            assert row["max_output_source"].startswith("https://"), row
        for key in optional & set(row):
            assert isinstance(row[key], (Decimal, int)) and not isinstance(row[key], bool) and row[key] >= 0, row
        if "long_above_tokens" in row:
            assert type(row["long_above_tokens"]) is int and row["long_above_tokens"] >= 0, row
        assert row["provider"] in EXTRAS and row["source"].startswith("https://")


# --- what may be imported, and where --------------------------------------------------------------


def test_f1_s2_outside_the_server_and_the_model_no_file_imports_a_network_module(lab: Lab) -> None:
    """Two files of the open lab connect to another machine. The pull request's status on
    GitHub's API is in `github/_hub.py`, which may import the standard library's `http.client`,
    `ssl` and `urllib` (`s.HUB`, `s.HUB_NETWORK`); the calls to a Poisson Cloud address are in
    `cloud/_http.py`, which may import `http.client` and `ssl` (`s.CLOUD_CLIENT`,
    `s.CLOUD_NETWORK`). Neither may import another network module. The rest of both folders, a file
    beside them and another folder's `_hub.py` or `_http.py` stay in the rule."""
    # The harness and the tape are two more folders that may, and so is the lab's API client;
    # `runs/` is not one. What each may import is held by test_f1_open_harness.py.
    found = [f"{name}:{line} {module}" for name, line, module in _imports(lab)
             if not name.startswith((SERVER, MODEL, *s.OPEN_NETWORK)) and name != s.CLIENT and _is_network(module)
             and not s.hub_lets(module, name) and not s.cloud_lets(module, name)]  # fmt: skip
    assert found == []
    s.the_cloud_clients_place((name, module) for name, _, module in _imports(lab))
    assert s.HUB == f"{s.PACKAGE}/github/_hub.py" and s.HUB_NETWORK == ("http.client", "ssl", "urllib")
    assert [m for m in ("http.server", "socket", "httpx", "requests") if s.hub_lets(m, s.HUB)] == []
    assert not s.hub_lets("http.client", f"{s.PACKAGE}/github/_lab.py") and not s.hub_lets("ssl", f"{s.PACKAGE}/github_hub.py")


def test_f1_s2_outside_the_model_no_file_names_a_providers_package(lab: Lab) -> None:
    # The harness's list names `openai`, so a file of `poisson_labs/harness/` may name that one
    # provider's package, in any form; it may not name `anthropic` or `httpx2`, and no other file
    # may name any.
    found = [f"{name}:{line} {module}" for name, line, module in _imports(lab)
             if not name.startswith(MODEL) and module.split(".")[0] in PROVIDER_MODULES
             and not (name.startswith(s.HARNESS) and module.split(".")[0] in s.OPEN_THIRD_PARTY[s.HARNESS])]  # fmt: skip
    assert found == []


def test_f1_s2_outside_the_server_and_the_model_no_file_imports_a_third_party_module_but_the_two(lab: Lab) -> None:
    # The harness's, the tape's and the runs' folders read their own lists, which
    # `s.third_party` takes from the file's name.
    found = [f"{name}:{line} {module}" for name, line, module in _imports(lab)
             if not name.startswith((SERVER, MODEL)) and s.third_party(module, name)]  # fmt: skip
    assert found == []


def test_f1_s2_the_model_access_names_no_third_party_module_but_the_providers(lab: Lab) -> None:
    inside = [(name, line, module) for name, line, module in _imports(lab) if name.startswith(MODEL)]
    assert inside, "the wheel holds no import of the model access's to read"
    found = [f"{name}:{line} {module}" for name, line, module in inside
             if _is_third_party(module) and module.split(".")[0] not in PROVIDER_MODULES]  # fmt: skip
    assert found == []
    barred = [f"{name}:{line} {module}" for name, line, module in inside if module.split(".")[0] in BARRED_IN_THE_MODEL]
    assert barred == []


def test_f1_s2_a_providers_package_is_never_in_an_import_statement(lab: Lab) -> None:
    """Each is named only in a text handed to `import_module`, inside a function: importing the
    model access imports no provider's package (F8.12)."""
    for name, source in sorted(lab.wheel.sources().items()):
        if not name.startswith(MODEL):
            continue
        tree = ast.parse(source)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                named = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and not node.level:
                named = [node.module or ""]
            else:
                continue
            assert [one for one in named if one.split(".")[0] in PROVIDER_MODULES] == [], f"{name}:{node.lineno}"
        at_the_top = [node for node in tree.body if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
        called = [module for node in at_the_top for _, module in s.imported(ast.unparse(node))]
        assert [one for one in called if one.split(".")[0] in PROVIDER_MODULES] == [], name


def test_f1_s2_the_model_access_does_not_import_the_server_or_the_mcp_server(lab: Lab) -> None:
    found = [f"{name}:{line} {module}" for name, line, module in _imports(lab)
             if name.startswith(MODEL) and module.startswith((f"{s.PACKAGE}.server", f"{s.PACKAGE}.mcp"))]  # fmt: skip
    assert found == []


def test_f1_s2_the_package_and_the_command_line_do_not_import_the_model_access_at_the_top(lab: Lab) -> None:
    sources = lab.wheel.sources()
    for file in (f"{s.PACKAGE}/__init__.py", f"{s.PACKAGE}/__main__.py", f"{s.PACKAGE}/cli.py"):
        tree = ast.parse(sources[file])
        at_the_top = [node for node in tree.body if isinstance(node, (ast.Import, ast.ImportFrom))]
        named = [module for node in at_the_top for _, module in s.imported(ast.unparse(node))]
        assert [m for m in named if m.startswith(f"{s.PACKAGE}.model")] == [], file


def test_f1_s2_the_rules_can_still_fail() -> None:
    assert _is_network("socket") and _is_network("http.client") and _is_network("urllib.request")
    assert not _is_network("urllib.parse") and not _is_network("json")
    assert _is_third_party("anthropic") and _is_third_party("openai.types") and _is_third_party("httpx2")
    assert not _is_third_party("mcp.server") and not _is_third_party("tomllib")
    source = "import importlib\ndef ask():\n    return importlib.import_module('anthropic')\nimport openai\n"
    assert sorted(module for _, module in s.imported(source)) == ["anthropic", "importlib", "openai"]


# --- lane I: the wheel installed with and without an extra ----------------------------------------


def _with_extra(lab: Lab, extra: str) -> Env:
    def make() -> Env:
        env = s.venv(lab.folder(f"extra-{extra}"))
        done = lab.install(env, f"{lab.wheel.path}[{extra}]")
        assert done.code == 0, f"the wheel did not install with the extra {extra}\n{done}"
        return env

    return lab.once(f"extra-{extra}", make)


def _plain_openai(lab: Lab) -> Requirement:
    """The plain install's one `openai` line, beside the `openai` extra's own."""
    (required,) = [one for one in lab.wheel.requires if canonicalize_name(one.name) == "openai" and not s.for_an_extra(one)]
    return required


def test_f1_s2_a_plain_install_brings_neither_package(lab: Lab) -> None:
    # `openai` is a requirement of the plain install, so a plain install brings it, at a version
    # that requirement admits, and never `anthropic`, whatever the test's name says.
    held = lab.pip_env().versions()
    assert "anthropic" not in held and "openai" in held
    assert _plain_openai(lab).specifier.contains(held["openai"], prereleases=True)


def test_f1_s2_the_anthropic_extra_brings_anthropic_and_not_openai(lab: Lab) -> None:
    # `openai` comes with the plain install, at a version its plain requirement admits; the
    # extra adds `anthropic` and nothing of the other extra's, whatever the test's name says.
    held = _with_extra(lab, "anthropic").versions()
    assert "anthropic" in held and "openai" in held
    assert _plain_openai(lab).specifier.contains(held["openai"], prereleases=True)
    assert held["openai"] == lab.pip_env().versions()["openai"]
    (required,) = _extra_lines(lab)["anthropic"]
    assert required.specifier.contains(held["anthropic"], prereleases=True)


def test_f1_s2_the_openai_extra_brings_openai_and_not_anthropic(lab: Lab) -> None:
    held = _with_extra(lab, "openai").versions()
    assert "openai" in held and "anthropic" not in held
    (required,) = _extra_lines(lab)["openai"]
    assert required.specifier.contains(held["openai"], prereleases=True)


def test_f1_s2_with_an_extra_pip_check_reports_nothing_broken(lab: Lab) -> None:
    for extra in EXTRAS:
        ran = _with_extra(lab, extra).pip("check")
        assert ran.code == 0 and "No broken requirements found." in ran.out, str(ran)


def _plain_without_openai(lab: Lab) -> Env:
    """The plain install, made in an environment of its own, with `openai` then removed: the
    one place left where neither provider's package is installed."""

    def make() -> Env:
        env = s.venv(lab.folder("plain-without-openai"))
        done = lab.install(env, lab.wheel.path)
        assert done.code == 0, f"the wheel did not install\n{done}"
        gone = env.pip("uninstall", "--yes", "openai")
        assert gone.code == 0, str(gone)
        held = env.versions()
        assert "openai" not in held and "anthropic" not in held, sorted(held)
        return env

    return lab.once("plain-without-openai", make)


def test_f1_s2_the_installed_model_access_says_which_extra_is_missing(lab: Lab) -> None:
    """From the installed wheel, with no extra: importing the model access works and imports no
    provider's package, and choosing an API names the extra to install."""
    code = (
        "import json, os, sys, tempfile\n"
        "import poisson_labs.model as m\n"
        "state = tempfile.mkdtemp()\n"
        "environ = {'ANTHROPIC_API_KEY': 'not-a-key', 'OPENAI_API_KEY': 'not-a-key', 'OLLAMA_HOST': 'http://10.0.0.5:11434', 'PATH': ''}\n"
        "a = m.command(['api', 'anthropic', 'claude-haiku-5-5'], environ=environ, state_dir=state).lines\n"
        "o = m.command(['api', 'openai', 'gpt-5-mini'], environ=environ, state_dir=state).lines\n"
        "print(json.dumps({'a': list(a), 'o': list(o), 'saved': os.listdir(state),\n"
        "                  'loaded': sorted(n for n in sys.modules if n.split('.')[0] in ('anthropic', 'openai'))}))\n"
    )
    # A plain install brings `openai`, so the message is asked of a copy of the plain install
    # made here with `openai` removed, where neither package is installed.
    ran = _plain_without_openai(lab).py("-c", code)
    assert ran.code == 0, str(ran)
    import json

    said = json.loads(ran.out.strip().splitlines()[-1])
    assert said["a"] == ['the anthropic package is not installed. install it: pip install "poisson-labs[anthropic]"']
    assert said["o"] == ['the openai package is not installed. install it: pip install "poisson-labs[openai]"']
    assert said["saved"] == [] and said["loaded"] == []
