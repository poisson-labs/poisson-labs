"""`GET /comparisons/<name>/check` keeps `fail_on` as Prove prints it.

Prove's `check/1` holds `fail_on` as one word: `worse`, `any`, `higher` or `lower`. The call
serves that word beside the document when the repo's `poisson.toml` sets no `fail_on` of its
own, and the repo's list for the checks that ran under it.
"""

from __future__ import annotations

import pytest

from f0_support import Lab, q

WORDS = ("worse", "any", "higher", "lower")


def checks(lab: Lab) -> dict[str, dict]:
    listed = [c["name"] for c in lab.api.items(f"/systems/{lab.s}/comparisons")]
    served = {name: lab.api.get(f"/comparisons/{q(name)}/check").must_be(200).json for name in listed}
    return {name: doc for name, doc in served.items() if doc["check"] is not None}


def test_fail_on_is_the_word_of_proves_check(lab: Lab) -> None:
    held = checks(lab)
    assert held, "the fixture holds no comparison with a check document"
    for name, doc in held.items():
        word = doc["check"]["fail_on"]
        assert isinstance(word, str) and word in WORDS, f"{name}: the stand-in's check is not Prove's: fail_on {word!r}"
        assert doc["fail_on"] == word, f"{name}: Prove says fail_on {word!r} and the call serves {doc['fail_on']!r}"
    assert {doc["fail_on"] for doc in held.values()} >= {"worse", "higher"}, "the fixture's checks hold more than one word"


@pytest.mark.parametrize("word", ["worse", "higher", "any"])
def test_a_repos_own_fail_on_is_served_for_the_checks_that_ran_under_it(lab: Lab, word: str) -> None:
    """A check that ran under another word, as one made before the list was written, keeps its own."""
    setup = lab.folder / "poisson.toml"
    setup.write_text(setup.read_text(encoding="utf-8") + f'\n[check]\nfail_on = ["{word}"]\n', encoding="utf-8")
    held = checks(lab)
    ran = {name: doc["check"]["fail_on"] for name, doc in held.items()}
    assert {name: doc["fail_on"] for name, doc in held.items()} == {name: [word] if under == word else under for name, under in ran.items()}
    assert {"worse", "higher"} <= set(ran.values()) and "any" not in ran.values()


def test_with_no_check_document_there_is_no_fail_on(lab: Lab) -> None:
    listed = [c["name"] for c in lab.api.items(f"/systems/{lab.s}/comparisons")]
    served = [lab.api.get(f"/comparisons/{q(name)}/check").must_be(200).json for name in listed]
    for doc in served:
        if doc["check"] is None:
            assert doc["fail_on"] is None
