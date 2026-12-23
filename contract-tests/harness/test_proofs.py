"""The planted checks, the new side: every changed test fails the wrong behaviour planted for
it, passes the right behaviour the old test refused, waits where it should, and passes the
throwaway backend as it should be.

The old side (that the test as it stood passed the wrong behaviour) needs a checkout of the
package before the fix, which the harness's own tests do not have: `python harness/prove.py
--old <that checkout>/contract-tests` runs both.

These run the shared tests in subprocesses, eight at a time, once for the whole module.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import pytest

import proofs

ROWS = proofs.PROOFS + proofs.good()


def _id(p: proofs.Proof) -> str:
    """The row's name. Two backends can hold the same plant for the same test, so one that is not the usual backend is named."""
    where = "" if p.loader == proofs.Proof.loader else f"-{p.loader}"
    return f"{p.finding}-{p.test}-{p.plant or p.plugin or p.kind}{where}".replace(",", "+")


@pytest.fixture(scope="module")
def answers() -> dict:
    with ThreadPoolExecutor(8) as pool:
        return dict(zip(map(_id, ROWS), pool.map(lambda p: proofs.run(p, proofs.NEW), ROWS)))


def test_every_proof_names_a_plant_once():
    ids = [_id(p) for p in ROWS]
    assert len(ids) == len(set(ids)), sorted(i for i in ids if ids.count(i) > 1)
    assert all(p.what for p in ROWS)


@pytest.mark.parametrize("proof", ROWS, ids=_id)
def test_the_new_test_answers_the_plant_as_stated(proof, answers):
    word, report = answers[_id(proof)]
    assert word == proof.new, f"{proof.test} with {proof.plant or 'no plant'} {word}, not {proof.new}:\n{report[-2500:]}"
