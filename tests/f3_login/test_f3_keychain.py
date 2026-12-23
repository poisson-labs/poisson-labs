"""The stand-in keychain keeps an item by its service and account together, as the real one does."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import f3_keychain  # noqa: E402

SERVICE, ACCOUNT, VALUE = "a-service", "an-account", "a-made-up-value"


@pytest.fixture()
def keychain(tmp_path):
    (tmp_path / "bin").mkdir()
    return f3_keychain.install(tmp_path / "bin", tmp_path / "keychain")


def ask(keychain, *args, typed=None):
    return subprocess.run([str(keychain.command), *args], input=typed, capture_output=True, text=True, timeout=30)


def add(service, account, value):
    return f"add-generic-password -U -a {account} -s {service} -X {value.encode().hex()}\n"


def find(keychain, service, account, *more):
    return ask(keychain, "find-generic-password", "-s", service, "-a", account, *more)


def test_an_item_is_found_and_deleted_by_service_and_account_together(keychain):
    assert ask(keychain, "-i", typed=add(SERVICE, ACCOUNT, VALUE) + add(SERVICE, "another", "a-second")).returncode == 0
    assert keychain.items() == {(SERVICE, ACCOUNT): VALUE, (SERVICE, "another"): "a-second"}
    assert find(keychain, SERVICE, ACCOUNT, "-w").stdout == VALUE + "\n"
    assert find(keychain, SERVICE, "another", "-w").stdout == "a-second\n"
    for service, account in ((SERVICE, "nobody"), ("other-service", ACCOUNT)):
        assert find(keychain, service, account, "-w").returncode == 44
        assert ask(keychain, "delete-generic-password", "-s", service, "-a", account).returncode == 44
    assert len(keychain.items()) == 2
    assert ask(keychain, "delete-generic-password", "-s", SERVICE, "-a", ACCOUNT).returncode == 0
    assert keychain.items() == {(SERVICE, "another"): "a-second"}


def test_adding_again_replaces_that_item_alone(keychain):
    keychain.plant(SERVICE, ACCOUNT, "the-first")
    keychain.plant(SERVICE, "another", "untouched")
    assert ask(keychain, "-i", typed=add(SERVICE, ACCOUNT, VALUE).replace("-U ", "")).returncode == 50
    assert keychain.items()[SERVICE, ACCOUNT] == "the-first"
    assert ask(keychain, "-i", typed=add(SERVICE, ACCOUNT, VALUE)).returncode == 0
    assert keychain.items() == {(SERVICE, ACCOUNT): VALUE, (SERVICE, "another"): "untouched"}


def test_a_value_on_a_command_line_shows_and_one_typed_does_not(keychain):
    ask(keychain, "-i", typed=add(SERVICE, ACCOUNT, VALUE))
    assert keychain.command_lines() == [["-i"]]
    assert keychain.typed() == [["add-generic-password", "-U", "-a", ACCOUNT, "-s", SERVICE, "-X", "..."]]
    ask(keychain, *add(SERVICE, ACCOUNT, VALUE).split())
    assert VALUE.encode().hex() in keychain.command_lines()[-1]


def test_a_keychain_that_refuses_changes_nothing(keychain):
    keychain.plant(SERVICE, ACCOUNT, VALUE)
    keychain.refuse()
    assert ask(keychain, "-i", typed=add(SERVICE, ACCOUNT, "other")).returncode == 50
    assert find(keychain, SERVICE, ACCOUNT, "-w").returncode == 45
    assert ask(keychain, "delete-generic-password", "-s", SERVICE, "-a", ACCOUNT).returncode == 45
    assert keychain.items() == {(SERVICE, ACCOUNT): VALUE}
