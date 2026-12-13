"""A stand-in for the macOS keychain: a `security` command put first on a test's PATH, which
keeps its items in one file of the test's own folder and writes nowhere else.

It answers the three forms the lab uses: `find-generic-password -s NAME` (found or not),
`find-generic-password -s NAME -w` (the item's value), and `-i`, which reads commands from
standard input, one a line, as the real command does (`add-generic-password -U -a ACCOUNT
-s NAME -X HEX`). Every command line it is started with is noted, so a test can see what was on
it; what comes in on standard input is not noted.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

SCRIPT = '''#!{python} -I
import json, os, shlex, sys

FOLDER = {folder!r}
STORE = os.path.join(FOLDER, "keychain.json")


def load():
    try:
        with open(STORE, encoding="utf-8") as handle:
            return json.load(handle)
    except OSError:
        return {{}}


def option(args, flag):
    return args[args.index(flag) + 1] if flag in args and args.index(flag) + 1 < len(args) else None


def run(args):
    if args[:1] == ["find-generic-password"]:
        item = load().get(option(args, "-s"))
        if item is None:
            sys.stderr.write("security: SecKeychainSearchCopyNext: The specified item could not be found in the keychain.\\n")
            return 44
        if "-w" in args:
            sys.stdout.write(bytes.fromhex(item["hex"]).decode("utf-8") + "\\n")
        return 0
    if args[:1] == ["add-generic-password"]:
        if os.path.exists(os.path.join(FOLDER, "refuse")):
            return 45
        items = load()
        service, account, data = option(args, "-s"), option(args, "-a"), option(args, "-X")
        if not service or account is None or data is None:
            return 2
        if service in items and "-U" not in args:
            return 45
        items[service] = {{"account": account, "hex": data}}
        with open(STORE + ".tmp", "w", encoding="utf-8") as handle:
            json.dump(items, handle)
        os.replace(STORE + ".tmp", STORE)
        return 0
    return 2


with open(os.path.join(FOLDER, "argv.jsonl"), "a", encoding="utf-8") as noted:
    noted.write(json.dumps(sys.argv[1:]) + "\\n")
if sys.argv[1:] == ["-i"]:
    code = 0
    for line in sys.stdin:
        if line.strip():
            code = run(shlex.split(line)) or code
    sys.exit(50 if code else 0)
sys.exit(run(sys.argv[1:]))
'''


class Keychain:
    """The stand-in's items and the command lines it was started with."""

    def __init__(self, bin_folder: Path, folder: Path) -> None:
        self.folder = folder
        folder.mkdir(parents=True, exist_ok=True)
        command = bin_folder / "security"
        command.write_text(SCRIPT.format(python=sys.executable, folder=str(folder)), encoding="utf-8")
        command.chmod(0o755)

    @property
    def store(self) -> Path:
        return self.folder / "keychain.json"

    def items(self) -> dict[str, dict[str, str]]:
        """Each item by its service: its account and its value, as the keychain holds them."""
        try:
            held = json.loads(self.store.read_text(encoding="utf-8"))
        except OSError:
            return {}
        return {service: {"account": item["account"], "value": bytes.fromhex(item["hex"]).decode("utf-8")} for service, item in held.items()}

    def plant(self, service: str, value: str, account: str = "someone") -> None:
        held = json.loads(self.store.read_text(encoding="utf-8")) if self.store.exists() else {}
        held[service] = {"account": account, "hex": value.encode("utf-8").hex()}
        self.store.write_text(json.dumps(held), encoding="utf-8")

    def refuse(self) -> None:
        """From now on, every write is refused."""
        (self.folder / "refuse").write_text("", encoding="utf-8")

    def command_lines(self) -> list[list[str]]:
        file = self.folder / "argv.jsonl"
        if not file.exists():
            return []
        return [json.loads(line) for line in file.read_text(encoding="utf-8").splitlines() if line.strip()]


def install(bin_folder: Path, folder: Path) -> Keychain:
    return Keychain(bin_folder, folder)
