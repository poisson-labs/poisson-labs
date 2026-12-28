"""The open harness's dependencies, beside the other files of F1's tests.

What these tests hold:

- the plain install requires `poisson-graph` and `mcp`, and also
  `opentelemetry-api`, `opentelemetry-sdk`, `httpx`, `requests` and `openai`, each with a floor
  and no cap. `mcp` keeps its one cap, `<3`;
- `deepeval` and `ragas` are extras, `poisson-labs[deepeval]` and `poisson-labs[ragas]`;
- `import poisson_labs` loads only the standard library and reads no file, environment
  variable or network (F1.10, held unchanged by `test_f1_built.py`);
- the model access's extras, `anthropic` and `openai`, are the other two, so the extras are
  exactly four.

Each floor is the minor of the release these tests were written against, the way `mcp`'s is
set, except `requests`': it is that release itself, 2.34.2, the lowest `requests` the `ragas`
extra installs beside (its `instructor` requires `requests>=2.34.2`).

Lane I needs these requirements in the folder of wheels: see this folder's README.
"""

from __future__ import annotations

import pytest
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

import f1_support as s
from f1_support import Lab

#: The plain install's six new requirements: the floor, and the release it is the minor of.
ADDED = {
    "opentelemetry-api": (">=1.45", "1.45.2"),
    "opentelemetry-sdk": (">=1.45", "1.45.2"),
    "httpx": (">=0.29", "0.29.0"),
    "requests": (">=2.34.2", "2.34.2"),
    "openai": (">=3.60", "3.60.0"),
    "openinference-instrumentation-openai": (">=0.1.61", "0.1.61"),
}
#: The floors that are the release itself, not its minor, and why.
AT_THE_RELEASE = {
    "requests": "the ragas extra's instructor requires requests>=2.34.2",
    "openinference-instrumentation-openai": "the framework table names 0.1.61 (harness/frameworks.py)",
}
#: The demo's wheel: required at one exact version, so the lab and its recorded demo are one pair.
DEMO = ("poisson-labs-demo", "0.1.1")
#: The four other tools one install brings (test_f1_one_install_built.py holds each one's line).
TOOLS = ("poisson-prove", "poisson-trace", "poisson-tasks", "poisson-break")
#: The plain install's requirements, all thirteen.
PLAIN = frozenset({s.UPSTREAM, s.SDK, *ADDED, DEMO[0], *TOOLS})
#: The open harness's two extras, each bringing exactly its own package.
NEW_EXTRAS = {"deepeval": (">=4.3", "4.3.6"), "ragas": (">=0.4", "0.4.4")}
#: Every extra, and the one package each brings.
EXTRAS = {"anthropic": "anthropic", "openai": "openai", "deepeval": "deepeval", "ragas": "ragas"}


def _below(floor: str) -> str:
    """The last version under a floor `>=X.Y` or `>=X.Y.Z`."""
    major, minor, *patch = floor.removeprefix(">=").split(".")
    if patch and int(patch[0]):
        return f"{major}.{minor}.{int(patch[0]) - 1}"
    return f"{major}.{int(minor) - 1}.99" if int(minor) else f"{int(major) - 1}.99.99"


def _plain(requires: list[Requirement]) -> list[Requirement]:
    return [one for one in requires if not s.for_an_extra(one)]


def _plain_line(lab: Lab, name: str) -> Requirement:
    """The plain install's one line for a name. `openai` has a second, its extra's."""
    lines = [one for one in _plain(lab.wheel.requires) if canonicalize_name(one.name) == name]
    assert len(lines) == 1, f"the plain install does not require {name} exactly once: {[str(one) for one in lines]}"
    return lines[0]


def _for_extra(requires: list[Requirement], extra: str) -> list[Requirement]:
    """The lines an extra brings beyond the plain install."""
    return [one for one in requires if s.for_an_extra(one) and one.marker is not None and one.marker.evaluate({"extra": extra})]


def _sdist_requires(lab: Lab) -> list[Requirement]:
    return [Requirement(line) for line in lab.sdist.metadata.get_all("Requires-Dist") or []]


# --- the plain install ----------------------------------------------------------------------------


def test_f1_g1_the_plain_install_requires_exactly_the_eight(lab: Lab) -> None:
    lines = _plain(lab.wheel.requires)
    assert sorted(canonicalize_name(one.name) for one in lines) == sorted(PLAIN), [str(one) for one in lines]
    assert lab.wheel.requirement_names == PLAIN and len(PLAIN) == 13


def test_f1_g1_the_demo_is_required_at_one_exact_version(lab: Lab) -> None:
    required = _plain_line(lab, DEMO[0])
    assert [(one.operator, one.version) for one in required.specifier] == [("==", DEMO[1])], str(required)
    assert required.marker is None and not required.extras and required.url is None, str(required)


def test_f1_g1_the_sdist_requires_the_same(lab: Lab) -> None:
    assert sorted(str(one) for one in _sdist_requires(lab)) == sorted(str(one) for one in lab.wheel.requires)


@pytest.mark.parametrize("name", sorted(ADDED))
def test_f1_g1_each_new_requirement_has_its_floor_and_no_cap(lab: Lab, name: str) -> None:
    floor, frozen_on = ADDED[name]
    required = _plain_line(lab, name)
    assert [one.operator for one in required.specifier] == [">="], str(required)
    assert s.same_bound(required, floor), str(required)
    assert not s.has_upper_bound(required), str(required)
    assert required.specifier.contains(frozen_on) and required.specifier.contains(floor.removeprefix(">=") + ".0")
    assert not required.specifier.contains(_below(floor)), _below(floor)
    major = int(frozen_on.split(".")[0])
    assert required.specifier.contains(f"{major + 5}.0.0"), "a later major is admitted: there is no cap"


@pytest.mark.parametrize("name", sorted(ADDED))
def test_f1_g1_each_new_requirement_has_no_condition_no_extra_and_no_address(lab: Lab, name: str) -> None:
    required = _plain_line(lab, name)
    assert required.marker is None and not required.extras and required.url is None, str(required)


def test_f1_g1_each_floor_is_the_minor_of_the_release_it_was_frozen_on() -> None:
    for name, (floor, frozen_on) in {**ADDED, **NEW_EXTRAS}.items():
        if name in AT_THE_RELEASE:
            assert floor == ">=" + frozen_on, name
        else:
            assert floor == ">=" + ".".join(frozen_on.split(".")[:2]), name


def test_f1_g1_mcp_is_still_capped_below_3(lab: Lab) -> None:
    required = s.wheel_requirement(lab.wheel, s.SDK)
    assert s.same_bound(required, s.SDK_BOUND), str(required)
    assert s.has_upper_bound(required)
    for version, taken in (("2.2.9", False), ("2.3.0", True), ("2.99.0", True), ("3.0.0", False)):
        assert required.specifier.contains(version) is taken, version


def test_f1_g1_mcp_is_the_only_requirement_with_a_cap(lab: Lab) -> None:
    capped = sorted(canonicalize_name(one.name) for one in lab.wheel.requires
                    if s.has_upper_bound(one) and canonicalize_name(one.name) not in s.PINNED)
    assert capped == [s.SDK]


# --- the extras -----------------------------------------------------------------------------------


def test_f1_g1_the_wheel_and_the_sdist_define_exactly_the_four_extras(lab: Lab) -> None:
    for held in (lab.wheel.metadata, lab.sdist.metadata):
        assert sorted(held.get_all("Provides-Extra") or []) == sorted(EXTRAS)


@pytest.mark.parametrize("extra", sorted(NEW_EXTRAS))
def test_f1_g1_each_new_extra_brings_exactly_its_package(lab: Lab, extra: str) -> None:
    lines = _for_extra(lab.wheel.requires, extra)
    assert len(lines) == 1, [str(one) for one in lines]
    (required,) = lines
    assert canonicalize_name(required.name) == extra
    assert not required.extras and required.url is None, str(required)
    assert str(required.marker).replace("'", '"') == f'extra == "{extra}"', str(required.marker)


@pytest.mark.parametrize("extra", sorted(NEW_EXTRAS))
def test_f1_g1_each_new_extra_has_its_floor_and_no_cap(lab: Lab, extra: str) -> None:
    floor, frozen_on = NEW_EXTRAS[extra]
    (required,) = _for_extra(lab.wheel.requires, extra)
    assert [one.operator for one in required.specifier] == [">="], str(required)
    assert s.same_bound(required, floor), str(required)
    assert not s.has_upper_bound(required), str(required)
    assert required.specifier.contains(frozen_on) and not required.specifier.contains(_below(floor))


@pytest.mark.parametrize("extra", sorted(NEW_EXTRAS))
def test_f1_g1_no_line_but_its_own_names_a_new_extras_package(lab: Lab, extra: str) -> None:
    """A plain install never brings `deepeval` or `ragas`, and no other extra does either."""
    naming = [one for one in lab.wheel.requires if canonicalize_name(one.name) == extra]
    assert naming == _for_extra(lab.wheel.requires, extra), [str(one) for one in naming]


def test_f1_g1_no_other_requirement_or_extra(lab: Lab) -> None:
    """Every Requires-Dist line is one of the plain install's thirteen or one extra's one
    package: seventeen lines in all."""
    seen: list[tuple[str, str]] = []
    for required in lab.wheel.requires:
        name = canonicalize_name(required.name)
        if not s.for_an_extra(required):
            seen.append(("", name))
            continue
        extras = [extra for extra in EXTRAS if required.marker is not None and required.marker.evaluate({"extra": extra})]
        assert len(extras) == 1, str(required)
        seen.append((extras[0], name))
    assert sorted(seen) == sorted([("", name) for name in PLAIN] + list(EXTRAS.items()))
    assert len(lab.wheel.metadata.get_all("Requires-Dist") or []) == 17


# --- lane I: what a plain install brings ----------------------------------------------------------


def test_f1_g1_a_plain_install_brings_the_eight_and_neither_new_extras_package(lab: Lab) -> None:
    held = lab.pip_env().versions()
    assert [name for name in sorted(PLAIN) if name not in held] == []
    assert "deepeval" not in held and "ragas" not in held
    for name in sorted(ADDED):
        assert _plain_line(lab, name).specifier.contains(held[name], prereleases=True), name


# --- the checks can fail --------------------------------------------------------------------------


def test_f1_g1_the_readings_see_a_wrong_line() -> None:
    capped = Requirement("httpx>=0.29,<1")
    assert s.has_upper_bound(capped) and not s.same_bound(capped, ">=0.29")
    assert not s.same_bound(Requirement("requests>=2.34"), ">=2.34.2")
    assert not s.same_bound(Requirement("openai"), ">=3.60")
    assert s.has_upper_bound(Requirement("opentelemetry-sdk==1.45.2"))
    wrong = [Requirement('deepeval>=4.3; extra == "ragas"'), Requirement('ragas>=0.4; extra == "ragas"')]
    assert len(_for_extra(wrong, "ragas")) == 2 and _for_extra(wrong, "deepeval") == []
    plain_too = [Requirement("deepeval>=4.3"), Requirement('deepeval>=4.3; extra == "deepeval"')]
    assert [one for one in plain_too if canonicalize_name(one.name) == "deepeval"] != _for_extra(plain_too, "deepeval")
    assert _below(">=0.29") == "0.28.99" and _below(">=1.45") == "1.44.99" and _below(">=4.0") == "3.99.99"
