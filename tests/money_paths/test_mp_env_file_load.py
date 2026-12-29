"""An agent that loads a `.env` file of its own runs on the run's settings all the same.

A run sets the agent's process up before the agent's code is imported: the gateway's address,
the placeholder where a provider's key would be, the model the conversation runs on, the setup's
own `[env]`, tracing off. An agent may read its `.env` at import, or in every conversation, and
ask for the file's values to replace what is there. Whichever way it imports the loader, the
run's own settings stay as the run set them, and everything else in the file is loaded as the
file says.

The loader is python-dotenv itself, and the agent is F11's stand-in system in the stand-in
Prove's child process. Every value here is made up; nothing is spent.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pytest

import f11_format as fmt
import f11_support as s
import f11_system as system

LOADERS = {
    "from dotenv": "from dotenv import load_dotenv",
    "from dotenv.main": "from dotenv.main import load_dotenv",
    "dotenv.load_dotenv": "import dotenv\nload_dotenv = dotenv.load_dotenv",
}
#: What the agent's own file says of settings that are the run's, and of the agent's own.
THE_RUNS = {
    "OPENAI_API_KEY": "sk-made-up-from-the-file",
    "ANTHROPIC_API_KEY": "sk-ant-made-up-from-the-file",
    system.KEY_ENV: "made-up-key-from-the-file",
    system.ORDERS_ENV: "made-up-orders-key-from-the-file",
    "OPENAI_BASE_URL": "https://models.example.invalid/v1",
    system.MODEL_ENV: "made-up-model-from-the-file",
    "SHOP_REGION": "region-from-the-file",
    "SHOP_TONE": "tone-from-the-file",
    fmt.GATEWAY_VAR: "http://127.0.0.1:9",
    fmt.MODE_VAR: "mode-from-the-file",
    "LANGSMITH_TRACING": "true",
    "LANGSMITH_TRACING_V2": "true",
    "LANGCHAIN_TRACING": "true",
    "LANGCHAIN_TRACING_V2": "true",
}
THE_AGENTS = {"APP_STAGE": "dev", "MAX_TOKENS": "4096", "SHOP_PAGE": "https://shop.example.invalid/help"}

LOAD = '''
import json as _json, os as _os
from pathlib import Path as _Path
{loader}


def _load():
    load_dotenv(_Path(__file__).with_name(".env"), override={override})
    with open(_os.environ["F11_SEEN"], "a", encoding="utf-8") as out:
        out.write(_json.dumps({{"what": "loaded", "env": {{name: _os.environ.get(name) for name in {names!r}}}}}) + "\\n")

'''


def agent_that_loads(bench: Any, loader: str, *, override: bool, when: str) -> None:
    """F11's agent with a `.env` beside its code, loaded as its module is imported or at the
    start of every conversation."""
    app = bench.folder / "agent" / "app.py"
    text = app.read_text(encoding="utf-8")
    head = LOAD.format(loader=loader, override=override, names=sorted({**THE_RUNS, **THE_AGENTS}))
    if when == "import":
        text = text.replace("PROMPT = ", head + "_load()\nPROMPT = ", 1)
    else:
        text = text.replace("PROMPT = ", head + "PROMPT = ", 1).replace("    held()\n    out = act(message)\n", "    _load()\n    out = act(message)\n", 1)
    assert text.count("_load()") == 2, "the agent's code is not the one this test changes"
    app.write_text(text, encoding="utf-8")
    (app.parent / ".env").write_text("".join(f"{name}={value}\n" for name, value in {**THE_RUNS, **THE_AGENTS}.items()), encoding="utf-8")


def bench_of(benches: Any) -> Any:
    return benches(env={"SHOP_REGION": "north"},
                   axes={"tone": {"type": "categorical", "values": ["plain"], "apply": {"env": "SHOP_TONE"}}})


@pytest.mark.parametrize("loader", LOADERS)
@pytest.mark.parametrize("when", ["import", "every conversation"])
def test_a_runs_own_settings_stay_as_the_run_set_them(benches: Any, loader: str, when: str) -> None:
    """The file is loaded over the environment, as the module is imported and again in each
    conversation: the address, the placeholders, the model, the setup's own variables and the
    axis are the run's, tracing is not on, the rest is the file's, and the conversation runs on
    the gateway to its outcome."""
    bench = bench_of(benches)
    agent_that_loads(bench, LOADERS[loader], override=True, when=when)
    session = bench.gateway("live")
    ran = bench.sweep(session, ["order-status"], replicates=2, axes={"tone": ["plain"]})
    bench.close(session)
    loaded = [one["env"] for one in ran.held("loaded")]
    assert len(loaded) == (1 if when == "import" else 2), (loaded, ran.stderr[-600:])
    for env in loaded:
        for name in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", system.KEY_ENV, system.ORDERS_ENV):
            assert env[name] == fmt.PLACEHOLDER, f"{name} is not the placeholder after the load"
        assert env[fmt.GATEWAY_VAR] == session.environ[fmt.GATEWAY_VAR] and env[fmt.MODE_VAR] == "live"
        assert str(env["OPENAI_BASE_URL"]).startswith(session.environ[fmt.GATEWAY_VAR] + "/p/"), env["OPENAI_BASE_URL"]
        assert env[system.MODEL_ENV] == system.MODEL and env["SHOP_REGION"] == "north"
        assert [env[name] for name in THE_RUNS if "TRACING" in name] == [None] * 4, env
        assert {name: env[name] for name in THE_AGENTS} == THE_AGENTS, "the agent's own settings were not loaded"
        assert env["SHOP_TONE"] == ("tone-from-the-file" if when == "import" else "plain"), env["SHOP_TONE"]
    assert set(ran.outcomes.values()) == {"resolved"}, [row.get("error") for row in ran.rows]
    assert bench.provider.got and all(got.json["model"] == system.MODEL for got in bench.provider.got)
    kept = b"\n".join(bench.kept().values())
    for value in (THE_RUNS["OPENAI_API_KEY"], THE_RUNS["ANTHROPIC_API_KEY"], THE_RUNS[system.KEY_ENV], THE_RUNS[system.ORDERS_ENV]):
        assert value.encode() not in kept


def test_a_load_that_replaces_nothing_adds_no_setting_of_the_runs(benches: Any) -> None:
    """A load that keeps what is already there gives the agent its own settings, and does not
    turn on what the run left off."""
    bench = bench_of(benches)
    agent_that_loads(bench, LOADERS["from dotenv"], override=False, when="import")
    session = bench.gateway("live")
    ran = bench.sweep(session, ["order-status"], axes={"tone": ["plain"]})
    bench.close(session)
    [env] = [one["env"] for one in ran.held("loaded")]
    assert [env[name] for name in THE_RUNS if "TRACING" in name] == [None] * 4, env
    assert {name: env[name] for name in THE_AGENTS} == THE_AGENTS
    assert ran.outcomes == {("order-status", 0): "resolved"}, [row.get("error") for row in ran.rows]


# ---------------------------------------------------------------- the hold itself

@pytest.fixture
def guard(monkeypatch: pytest.MonkeyPatch) -> Any:
    """The guard's module with nothing held yet, and python-dotenv put back as it was after."""
    import dotenv.main as loader

    module = s.lab(s.HARNESS + ".guard")
    monkeypatch.setattr(loader.DotEnv, "set_as_environment_variables", loader.DotEnv.set_as_environment_variables)
    monkeypatch.setattr(module, "_held", {})
    monkeypatch.setattr(sys, "meta_path", list(sys.meta_path))
    return module


def with_no_loader_yet(monkeypatch: pytest.MonkeyPatch) -> None:
    """Python as it is before anything has imported python-dotenv."""
    for name in [name for name in sys.modules if name == "dotenv" or name.startswith("dotenv.")]:
        monkeypatch.delitem(sys.modules, name)


def test_a_name_is_the_runs_only_while_the_run_holds_it(guard: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A variable held twice is held until both are done with it: a setting of one conversation
    ends with that conversation, and one of the whole run does not."""
    from dotenv import load_dotenv

    file = tmp_path / "settings"
    file.write_text("MP_REGION=file\nMP_TONE=file\nMP_EMPTY\n", encoding="utf-8")
    for name in ("MP_REGION", "MP_TONE", "MP_EMPTY"):
        monkeypatch.setenv(name, "run")
    guard.hold(["MP_REGION"])
    again = guard.hold(["MP_REGION", "MP_TONE"])
    guard.hold_env_files()

    def after() -> list[str | None]:
        import os

        assert load_dotenv(file, override=True) is True
        return [os.environ.get(name) for name in ("MP_REGION", "MP_TONE", "MP_EMPTY")]

    assert after() == ["run", "run", "run"]
    again()
    again()          # giving back twice gives back once
    assert after() == ["run", "file", "run"]
    assert load_dotenv(tmp_path / "none", override=True) is False


def test_holding_twice_wraps_the_loader_once(guard: Any) -> None:
    import dotenv.main as loader

    guard.hold_env_files()
    first = loader.DotEnv.set_as_environment_variables
    guard.hold_env_files()
    assert loader.DotEnv.set_as_environment_variables is first


def test_an_environment_without_the_loader_is_left_as_it_is(guard: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """No agent can load a file with a package that is not installed: there is nothing to hold,
    and the run goes on."""
    with_no_loader_yet(monkeypatch)
    monkeypatch.setitem(sys.modules, "dotenv", None)
    monkeypatch.setitem(sys.modules, "dotenv.main", None)
    guard.hold_env_files()
    with pytest.raises(ImportError):
        import dotenv.main  # noqa: F401


def test_the_loader_is_held_as_the_agents_import_loads_it_and_not_loaded_before(guard: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The lab imports no python-dotenv of its own: an agent that does not use it never has it in
    its process, and one that does has it held from its first line. A package that loads it a
    second time finds it held too."""
    import importlib
    import os

    with_no_loader_yet(monkeypatch)
    file = tmp_path / "settings"
    file.write_text("MP_REGION=file\nMP_TONE=file\n", encoding="utf-8")
    guard.hold(["MP_REGION"])
    guard.hold_env_files()
    guard.hold_env_files()
    assert [name for name in sys.modules if name.partition(".")[0] == "dotenv"] == []
    assert len([finder for finder in sys.meta_path if type(finder).__name__ == "_WhenLoaded"]) == 1
    for again in (False, True):
        for name in ("MP_REGION", "MP_TONE"):
            monkeypatch.setenv(name, "run")
        loader = importlib.import_module("dotenv")
        if again:
            importlib.reload(sys.modules["dotenv.main"])
        assert loader.load_dotenv(file, override=True) is True
        assert [os.environ[name] for name in ("MP_REGION", "MP_TONE")] == ["run", "file"], again


def test_two_copies_of_the_guard_in_one_process_do_not_ask_each_other_for_ever(guard: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A process that loads the lab a second time has two finders, one from each copy. The
    loader is still found, and the copy that was loaded last holds it."""
    import importlib.util
    import os

    with_no_loader_yet(monkeypatch)
    spec = importlib.util.spec_from_file_location(guard.__name__, guard.__file__)
    assert spec is not None and spec.loader is not None
    second: Any = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(second)
    guard.hold_env_files()
    second.hold(["MP_REGION"])
    second.hold_env_files()
    assert len([finder for finder in sys.meta_path if type(finder).__name__ == "_WhenLoaded"]) == 2
    file = tmp_path / "settings"
    file.write_text("MP_REGION=file\nMP_TONE=file\n", encoding="utf-8")
    for name in ("MP_REGION", "MP_TONE"):
        monkeypatch.setenv(name, "run")
    from dotenv import load_dotenv

    assert load_dotenv(file, override=True) is True
    assert [os.environ[name] for name in ("MP_REGION", "MP_TONE")] == ["run", "file"]


def test_a_module_of_the_agents_own_by_that_name_is_left_as_it_is(guard: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A `dotenv.py` of the agent's own is its code: it is not replaced, and it does not stop a run."""
    with_no_loader_yet(monkeypatch)
    (tmp_path / "dotenv.py").write_text("def load_dotenv():\n    return 'mine'\n", encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))
    guard.hold_env_files()
    import dotenv

    assert dotenv.load_dotenv() == "mine"
    monkeypatch.delitem(sys.modules, "dotenv")
