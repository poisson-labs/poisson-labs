"""What `poisson mcp install` says of the setup file it records: that it was recorded and what
for, and that a run is accepted at `poisson approve`. Recording the file accepts no run.
"""

from __future__ import annotations

from f6_support import Box, declaration

RECORDED = ("    recorded poisson.toml as it stands, for the change map and poisson doctor. "
            "a run is accepted at poisson approve.")
CHANGED = "    poisson.toml has changed since it was recorded. run poisson mcp install --accept."


def _claims(text: str) -> list[str]:
    """The lines that say a person accepted the file, or that install did."""
    return [line for line in text.splitlines() if "you accepted" in line or "took poisson.toml" in line or "as accepted" in line]


def test_the_first_install_says_what_was_recorded_and_where_a_run_is_accepted(box: Box) -> None:
    box.setup()
    box.client("claude-code")
    ran = box.install("--for", "claude-code", fake=False)
    assert ran.code == 0, ran.said
    assert ran.lines.count(RECORDED) == 1 and CHANGED not in ran.lines
    assert _claims(ran.out) == []


def test_a_file_that_changed_since_is_said_to_have_changed_since_it_was_recorded(box: Box) -> None:
    setup = box.setup()
    box.client("claude-code")
    box.install("--for", "claude-code", fake=False)
    setup.write_text(declaration(services=3), encoding="utf-8")
    told = box.install("--for", "claude-code", fake=False)
    assert told.code == 0, told.said
    assert told.lines.count(CHANGED) == 1 and RECORDED not in told.lines
    assert _claims(told.out) == []
    again = box.install("--accept", fake=False)
    assert again.code == 0 and again.lines.count(RECORDED) == 1, again.said


def test_the_help_says_the_same_of_accept(box: Box) -> None:
    said = " ".join(box.install("--help").out.split())
    assert "--accept record poisson.toml as it stands now, for the change map and poisson doctor. a run is accepted at poisson approve." in said
    assert _claims(said) == []
