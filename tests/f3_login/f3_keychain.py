"""A stand-in for the macOS keychain: a `security` command in a folder of the test's own, which
keeps its items in one file of the test's own folder and writes nowhere else.

An item is known by its service **and** its account, as in the real keychain: two items may share
a service, and looking one up or deleting it with the wrong account finds nothing. It answers
`find-generic-password` (found or not, or with `-w` the value), `delete-generic-password` and `-i`,
which reads commands from standard input, one a line, as the real command does
(`add-generic-password -U -a ACCOUNT -s NAME -X HEX`). A form it does not know exits 2.

Every command line it is started with is noted, so a test can see what was on it. A command read
from standard input is noted apart, by its words alone and never its value.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

SCRIPT = '''#!{python} -I
import json, os, shlex, sys

FOLDER = {folder!r}
STORE = os.path.join(FOLDER, "keychain.json")
KNOWN = ("find-generic-password", "add-generic-password", "delete-generic-password")
NOT_FOUND = "security: SecKeychainSearchCopyNext: The specified item could not be found in the keychain.\\n"


def note(name, value):
    with open(os.path.join(FOLDER, name), "a", encoding="utf-8") as noted:
        noted.write(json.dumps(value) + "\\n")


def load():
    try:
        with open(STORE, encoding="utf-8") as handle:
            return json.load(handle)
    except OSError:
        return []


def save(items):
    with open(STORE + ".tmp", "w", encoding="utf-8") as handle:
        json.dump(items, handle)
    os.replace(STORE + ".tmp", STORE)


def option(args, flag):
    return args[args.index(flag) + 1] if flag in args and args.index(flag) + 1 < len(args) else None


def run(args):
    if args[:1] == [] or args[0] not in KNOWN:
        return 2
    service, account = option(args, "-s"), option(args, "-a")
    if os.path.exists(os.path.join(FOLDER, "refuse")):
        return 45
    items = load()
    # An option left out matches any item, as the real command does.
    found = [i for i in items if service in (None, i["service"]) and account in (None, i["account"])]
    if args[0] == "add-generic-password":
        data = option(args, "-X")
        if not service or not account or data is None:
            return 2
        if found and "-U" not in args:
            return 45
        save([i for i in items if i not in found] + [{{"service": service, "account": account, "hex": data}}])
        return 0
    if not found:
        sys.stderr.write(NOT_FOUND)
        return 44
    if args[0] == "delete-generic-password":
        save([i for i in items if i is not found[0]])
    elif "-w" in args:
        sys.stdout.write(bytes.fromhex(found[0]["hex"]).decode("utf-8") + "\\n")
    return 0


note("argv.jsonl", sys.argv[1:])
if sys.argv[1:] == ["-i"]:
    code = 0
    for line in sys.stdin:
        if line.strip():
            args = shlex.split(line)
            hidden = args.index("-X") + 1 if "-X" in args else None
            note("typed.jsonl", ["..." if n == hidden else word for n, word in enumerate(args)])
            code = run(args) or code
    sys.exit(50 if code else 0)
sys.exit(run(sys.argv[1:]))
'''


class Keychain:
    """The stand-in's items and what it was asked."""

    def __init__(self, bin_folder: Path, folder: Path) -> None:
        self.folder, self.command = folder, bin_folder / "security"
        folder.mkdir(parents=True, exist_ok=True)
        self.command.write_text(SCRIPT.format(python=sys.executable, folder=str(folder)), encoding="utf-8")
        self.command.chmod(0o755)

    @property
    def store(self) -> Path:
        return self.folder / "keychain.json"

    def _held(self) -> list[dict[str, str]]:
        return json.loads(self.store.read_text(encoding="utf-8")) if self.store.exists() else []

    def items(self) -> dict[tuple[str, str], str]:
        """Each item's value by its service and account."""
        return {(i["service"], i["account"]): bytes.fromhex(i["hex"]).decode("utf-8") for i in self._held()}

    def plant(self, service: str, account: str, value: str) -> None:
        kept = [i for i in self._held() if (i["service"], i["account"]) != (service, account)]
        self.store.write_text(json.dumps([*kept, {"service": service, "account": account, "hex": value.encode("utf-8").hex()}]),
                              encoding="utf-8")

    def refuse(self) -> None:
        """From now on it refuses everything, as a locked keychain does."""
        (self.folder / "refuse").write_text("", encoding="utf-8")

    def _lines(self, name: str) -> list[list[str]]:
        file = self.folder / name
        return [json.loads(line) for line in file.read_text(encoding="utf-8").splitlines()] if file.exists() else []

    def command_lines(self) -> list[list[str]]:
        """The words of every command line it was started with."""
        return self._lines("argv.jsonl")

    def typed(self) -> list[list[str]]:
        """The words of every command it read from standard input, with a value shown as `...`."""
        return self._lines("typed.jsonl")


def install(bin_folder: Path, folder: Path) -> Keychain:
    return Keychain(bin_folder, folder)
