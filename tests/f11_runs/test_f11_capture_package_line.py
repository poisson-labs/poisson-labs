"""The line of a run stopped for capturing no step names the package to install.

A setup's `[capture] instrument` names an instrumentor. The package that provides it is not one
of the lab's requirements, so a first run on an agent framework can reach its first conversation
with no instrumentor installed. The run is stopped there, and its last line says which package
is missing and gives the exact install command for it, read from the setup's own `[capture]
packages` when it names them and from the framework table otherwise. The command is in the form
of the installer that made the environment: `pip install`, or `uv pip install` where uv did.
"""

from __future__ import annotations

import re
from importlib import metadata
from typing import Any

import pytest

import f11_support as s

FIRST = "The first conversation captured no step of the agent, so the run was stopped before another was paid for."
PINS = {
    "openai_agents": ["openinference-instrumentation-openai-agents==2.5.0"],
    "langchain": ["openinference-instrumentation-langchain==0.1.76"],
    "crewai": ["openinference-instrumentation-crewai==1.1.18", "openinference-instrumentation-openai==0.1.61"],
    "openai": ["openinference-instrumentation-openai==0.1.61"],
    "anthropic": ["openinference-instrumentation-anthropic==2.1.7"],
    "litellm": ["openinference-instrumentation-litellm==0.1.46"],
}


class _Point:
    def __init__(self, name: str) -> None:
        self.name = name


def installed(monkeypatch: pytest.MonkeyPatch, *names: str) -> None:
    """The instrumentors this environment holds, by entry-point name."""

    def entry_points(**selected: Any) -> list[_Point]:
        assert selected == {"group": "opentelemetry_instrumentor"}, selected
        return [_Point(name) for name in names]

    monkeypatch.setattr(metadata, "entry_points", entry_points)


def line(instrument: list[str], packages: list[str] | None = None) -> str:
    from poisson_labs.server import _jobs as jobs

    capture: dict[str, Any] = {"instrument": instrument}
    if packages is not None:
        capture["packages"] = packages
    return str(jobs.no_agent_step_line({"capture": capture}, "0.01"))


@pytest.mark.unit
@pytest.mark.parametrize("framework", sorted(PINS))
def test_a_missing_instrumentor_is_named_with_its_exact_pip_install(monkeypatch: pytest.MonkeyPatch, framework: str) -> None:
    from poisson_labs.harness.frameworks import FRAMEWORKS

    installed(monkeypatch)
    row = FRAMEWORKS[framework]
    said = line(list(row.instrument))
    command = s.install_command(*PINS[framework])
    assert said.startswith(FIRST), said
    assert f"Install it with: {command}." in said, said
    assert "is not installed where the agent runs" in said, said
    assert "[capture] instrument in poisson.toml" in said and "Spent so far: $0.01." in said, said
    assert "\n" not in said


@pytest.mark.unit
def test_only_the_missing_instrumentors_package_is_named(monkeypatch: pytest.MonkeyPatch) -> None:
    """CrewAI is seen by two instrumentors. With one installed, the other's package is the
    one to install."""
    installed(monkeypatch, "openai")
    said = line(["crewai", "openai"])
    assert f'Install it with: {s.install_command("openinference-instrumentation-crewai==1.1.18")}.' in said, said
    assert "openinference-instrumentation-openai==" not in said, said


@pytest.mark.unit
def test_the_setups_own_packages_are_the_ones_named(monkeypatch: pytest.MonkeyPatch) -> None:
    installed(monkeypatch)
    said = line(["openai_agents"], ["openinference-instrumentation-openai-agents==2.4.0"])
    assert f'Install it with: {s.install_command("openinference-instrumentation-openai-agents==2.4.0")}.' in said, said
    assert "2.5.0" not in said, said


@pytest.mark.unit
def test_an_instrumentor_the_table_does_not_know_gets_no_made_up_command(monkeypatch: pytest.MonkeyPatch) -> None:
    installed(monkeypatch)
    said = line(["my_own_instrumentor"])
    assert "pip install" not in said, said
    assert "my_own_instrumentor" in said and "is not installed where the agent runs" in said, said


@pytest.mark.unit
def test_with_every_instrumentor_installed_the_line_names_no_install(monkeypatch: pytest.MonkeyPatch) -> None:
    installed(monkeypatch, "openai_agents")
    said = line(["openai_agents"], ["openinference-instrumentation-openai-agents==2.5.0"])
    assert said.startswith(FIRST) and "pip install" not in said, said
    assert "[capture] instrument in poisson.toml" in said and "Spent so far: $0.01." in said, said


@pytest.mark.unit
@pytest.mark.parametrize("have", [(), ("openai_agents",)])
def test_the_line_names_nothing_that_is_not_on_this_machine(monkeypatch: pytest.MonkeyPatch, have: tuple[str, ...]) -> None:
    """No hosted product, no sign-in command and no document's schema id."""
    installed(monkeypatch, *have)
    said = line(["openai_agents"])
    assert "Poisson Cloud" not in said and "poisson login" not in said, said
    assert re.search(r"poisson[.-][a-z_.-]+/\d", said) is None, said


@pytest.mark.unit
def test_the_recordings_line_names_the_install_too(monkeypatch: pytest.MonkeyPatch) -> None:
    from poisson_labs.demo_recording import _job as recording

    installed(monkeypatch)
    said = recording.no_agent_step_line({"capture": {"instrument": ["openai_agents"]}}, "0.01")
    assert said.startswith("The first conversation captured no step of the agent, so the recording was stopped"), said
    assert f'Install it with: {s.install_command("openinference-instrumentation-openai-agents==2.5.0")}.' in said, said
