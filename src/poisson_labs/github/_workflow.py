"""The workflow file: written from one template, and read back by line, with no YAML parser (the
wheel imports no YAML library).

The six settings are the only values the lab reads from the file, each one line of the form
`      POISSON_<NAME>: "<value>"` in the job's `env`. A setting missing, repeated or not of its form
is not read.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from importlib import resources

from poisson_labs import __version__

PATH = ".github/workflows/poisson.yml"
TEMPLATE = "poisson.yml.template"
DEFAULT_LABELS = ("self-hosted", "poisson")
#: The two actions the file pins, each to a full commit SHA with its version in a comment. Read
#: from the actions' own tags (`git ls-remote`, lightweight tags, so each SHA is the commit):
#: actions/checkout v7.0.1 and actions/upload-artifact v7.0.2. The comment names the major
#: version, as the file's line shape has it.
CHECKOUT = ("3d3c42e5aac5ba805825da76410c181273ba90b1", "7")
UPLOAD_ARTIFACT = ("cf430e030ddbb5b0abf93d22962f4752f3646cd9", "7")

SETTINGS = ("POISSON_SYSTEMS", "POISSON_CAP_USD", "POISSON_MONTH_CAP_USD", "POISSON_BASELINE_ON_PUSH", "POISSON_SCENARIOS",
            "POISSON_RESULT_TEXT")
_LINE = re.compile(r'^      (POISSON_[A-Z_]+): "([^"\n]*)"$', re.M)
#: A money string, as the contract writes one.
MONEY = re.compile(r"^[0-9]+(\.[0-9]{1,6})?$")
#: A label of a GitHub-hosted runner, matched whole.
HOSTED = re.compile(r"^(ubuntu|windows|macos)-[A-Za-z0-9._-]+$")


def money(value: str) -> Decimal | None:
    """A money string as a number, or `None` when it is not one."""
    if not isinstance(value, str) or not MONEY.match(value):
        return None
    try:
        return Decimal(value)
    except InvalidOperation:
        return None


def template() -> str:
    return resources.files(__package__).joinpath(TEMPLATE).read_text(encoding="utf-8")


def render(*, labels: tuple[str, ...], systems: tuple[str, ...], cap: str, month: str, push: bool, branch: str,
           secrets: tuple[str, ...] = ()) -> str:
    """The file for these answers, byte for byte."""
    text = template()
    for key, value in (("VERSION", __version__), ("LABELS", ", ".join(labels)), ("SYSTEMS", ":".join(systems)), ("CAP", cap),
                       ("MONTH", month), ("ON_PUSH", "yes" if push else "no"), ("CHECKOUT_SHA", CHECKOUT[0]),
                       ("CHECKOUT_V", CHECKOUT[1]), ("UPLOAD_SHA", UPLOAD_ARTIFACT[0]), ("UPLOAD_V", UPLOAD_ARTIFACT[1]),
                       ("PUSH", f"  push: {{branches: [{branch}]}}\n" if push else ""),
                       ("SECRETS", "".join(f"          {name}: ${{{{ secrets.{name} }}}}\n" for name in secrets))):
        text = text.replace(f"@{key}@", value)
    return text


@dataclass(frozen=True)
class Settings:
    """The six settings, as read from one copy of the file."""

    systems: tuple[str, ...]
    cap: Decimal
    cap_text: str
    month: Decimal
    month_text: str
    on_push: bool
    scenarios: str
    text: bool


def read(text: str) -> Settings | None:
    """The six settings by their line shape, or `None` when any is missing, repeated or not of
    its form (`settings_not_read`)."""
    found: dict[str, list[str]] = {}
    for name, value in _LINE.findall(text):
        found.setdefault(name, []).append(value)
    if any(len(found.get(name, [])) != 1 for name in SETTINGS):
        return None
    held = {name: found[name][0] for name in SETTINGS}
    systems = tuple(held["POISSON_SYSTEMS"].split(":"))
    if not systems or any(not folder or folder.startswith("/") or ".." in folder.split("/") or "\\" in folder for folder in systems):
        return None
    cap, month = money(held["POISSON_CAP_USD"]), money(held["POISSON_MONTH_CAP_USD"])
    if cap is None or month is None or cap <= 0 or month <= 0:
        return None
    if held["POISSON_BASELINE_ON_PUSH"] not in ("yes", "no") or held["POISSON_RESULT_TEXT"] not in ("yes", "no"):
        return None
    if held["POISSON_SCENARIOS"] not in ("reached", "all"):
        return None
    return Settings(systems=systems, cap=cap, cap_text=held["POISSON_CAP_USD"], month=month, month_text=held["POISSON_MONTH_CAP_USD"],
                    on_push=held["POISSON_BASELINE_ON_PUSH"] == "yes", scenarios=held["POISSON_SCENARIOS"],
                    text=held["POISSON_RESULT_TEXT"] == "yes")


def systems_of(text: str) -> tuple[str, ...] | None:
    """`POISSON_SYSTEMS` alone, when it is one line of its form."""
    values = [value for name, value in _LINE.findall(text) if name == "POISSON_SYSTEMS"]
    if len(values) != 1 or not values[0]:
        return None
    return tuple(values[0].split(":"))
