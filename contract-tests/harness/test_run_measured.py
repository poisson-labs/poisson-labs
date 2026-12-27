"""The stand-ins' runs carry what a run measured: five optional keys of O29 and O30, `null` where it is not known."""
from __future__ import annotations

import hashlib

from poisson_contract_tests import fixture as fixture_module
from poisson_contract_tests.fake import MEASURED, FakeBackend
from poisson_contract_tests.plugin import TEST_INSTALL
from poisson_contract_tests.tests.support import run_to_end
from poisson_contract_tests.wire import Api

import proof_backend


def test_a_run_made_here_says_what_it_measured_and_an_older_one_says_null(tmp_path):
    """A run the reference backend makes carries the clean tree, its setup file's digest, its date and its repeats,
    the same in O29 and O30; every run of the fixture carries the five keys as `null`."""
    fx = fixture_module.Fixture(fixture_module.build("base", tmp_path / "fixture"))
    work = tmp_path / "work"
    work.mkdir()
    backend = proof_backend.local.start(fx.folder, work, {fx.environ_names["key"]: fx.markers["key"]})
    try:
        api = Api(backend.address, backend.token, TEST_INSTALL)
        _, job = run_to_end(api, fx, "baseline")
        assert job["status"] == "done", job
        listed = {run["name"]: run for run in api.items(f"/systems/{fx.system}/runs")}
        for run in fx.runs:
            assert {key: listed[run["name"]][key] for key in MEASURED} == dict.fromkeys(MEASURED)
        made = listed[job["result"]["name"]]
        alone = api.get(f"/runs/{made['name']}").must_be(200).json
        assert {key: alone[key] for key in MEASURED} == {key: made[key] for key in MEASURED}
        assert made["tree"] == hashlib.sha256(b"").hexdigest()
        assert made["setup_sha256"] == hashlib.sha256(backend.setup_file().read_bytes()).hexdigest()
        assert made["pinned_date"] == made["created_at"][:10]
        assert made["repos"] is None
        assert sum(made["repeats"].values()) == made["episodes"] and set(made["repeats"]) <= set(fx.scenarios)
    finally:
        backend.close()


def test_the_fakes_runs_carry_the_five_keys_as_null(tmp_path):
    fx = fixture_module.Fixture(fixture_module.build("base", tmp_path / "fixture"))
    fake = FakeBackend(fx)
    for run in fx.runs:
        assert {key: fake._run(run)[key] for key in MEASURED} == dict.fromkeys(MEASURED)
