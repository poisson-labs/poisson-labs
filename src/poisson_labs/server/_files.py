"""The files the server keeps, and how each is written.

Six kinds serve contract 1.1: the token and the address; the install id; plans; jobs (a
propose job's `proposal.json` among a job's files); a system's registration, with its skipped
changes, its consent lines, its setup's basis and accepted text (`basis.json`,
`accepted.toml`), the pointer that finds its folder again, and the `[[hosts]]` rows a person
agreed may be sent a key; and the run layer, which the
downstream layer writes. Contract 1.2 adds four, each kept by the module that serves it: what
the import call keeps of a result file (`_imports`), pins (`_pins`), production reads and cases
(`_production`) and tags (`_versions`). Of a system's registration, the pointer and the agreed
rows are kept in the home (`systems/`, `hosts/`) and the rest beside the setup file: a checkout
is written by whoever wrote the repository, and must not be able to bring its own agreement.
Beside the contract's ten the server keeps two files of its own in the lab's home, both the
wording call's (`_calls`): `wording/<hash>.json`, what a model a person asked said of a
verdict, kept so it is paid for once, the file its owner's alone to read; and `server.log`,
one line for each wording that failed, with every key's value removed. No others.
Every file arrives through a temporary file and one rename in the same folder, so a write that
stops half way leaves the old file whole.
"""

from __future__ import annotations

import os
import re
import secrets
import shutil
import stat
import subprocess
import time
from pathlib import Path
from typing import Any

from . import _wire as wire

HOME_VARIABLE = "POISSON_LAB_HOME"
TOKEN_NAME = "service.token"
ADDRESS_NAME = "service.address"
INSTALL_NAME = "install"
POINTER_SCHEMA = "poisson.lab.system_pointer/1"
PLAN_FILE_SCHEMA = "poisson.lab.plan/1"
JOB_FILE_SCHEMA = "poisson.lab.job/1"
SETUP_NAME = "poisson.toml"
LAB_FOLDER = (".poisson", "lab")
IGNORE_NAME = ".gitignore"
IGNORE_FORMS = (b"*", b"*\n")


#: A team container's settings. Neither is set on a laptop, and with neither set the server is
#: as it would be without them.
PUBLIC_ADDRESS_VARIABLE = "POISSON_LAB_PUBLIC_ADDRESS"
KEYS_DIR_VARIABLE = "POISSON_LAB_KEYS_DIR"
_PUBLIC_ADDRESS = re.compile(r"https?://(?:[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?|\[[0-9A-Fa-f:.]+\])(?::[1-9][0-9]{0,4})?")
_KEY_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def public_address(environ: Any = None) -> str | None:
    """The address people open this server at, when it stands behind something else (a team
    container's gate): `POISSON_LAB_PUBLIC_ADDRESS`, as `http[s]://host[:port]` and nothing
    after it. `None` when it is not set. A value of any other form is not an address, and
    `ValueError` says so: `poisson up` refuses to start on it."""
    given = (os.environ if environ is None else environ).get(PUBLIC_ADDRESS_VARIABLE)
    if not given:
        return None
    if _PUBLIC_ADDRESS.fullmatch(given) is None:
        raise ValueError(PUBLIC_ADDRESS_VARIABLE)
    return given


def key_file(name: str, environ: Any = None) -> Path | None:
    """The file that holds a key, by the key's own name, in the folder `POISSON_LAB_KEYS_DIR`
    names: a plain file that is not empty. Found by its size alone; nothing of it is read."""
    given = (os.environ if environ is None else environ).get(KEYS_DIR_VARIABLE)
    if not given or _KEY_NAME.fullmatch(name) is None:
        return None
    file = Path(given) / name
    try:
        return file if file.is_file() and file.stat().st_size > 0 else None
    except OSError:
        return None


def read_key(name: str, environ: Any = None) -> str | None:
    """A key's value from its file, without the line end a text editor leaves. Called only where
    the value is handed to the Prove child that runs the system, and to keep it out of a log."""
    file = key_file(name, environ)
    if file is None:
        return None
    try:
        value = file.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError):
        return None
    return value or None


_VARIABLE_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def read_keychain(name: str) -> str | None:
    """A key's value from the macOS keychain, by its variable's name, or `None` when the
    keychain holds no item of that name or there is no keychain here. Called only where a
    job's environment is built, for a key found nowhere else: the value goes to that job's
    gateway and is kept nowhere."""
    command = shutil.which("security")
    if command is None or not _VARIABLE_NAME.match(name or ""):
        return None
    try:
        done = subprocess.run([command, "find-generic-password", "-s", name, "-w"], stdin=subprocess.DEVNULL,  # noqa: S603
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=5, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode != 0:
        return None
    value = done.stdout.decode("utf-8", "replace").strip()
    return value or None


def home_folder(environ: Any = None) -> Path:
    """The server's home: `POISSON_LAB_HOME`, else `~/.poisson/lab`."""
    given = (os.environ if environ is None else environ).get(HOME_VARIABLE)
    return Path(given) if given else Path(os.path.expanduser("~")) / ".poisson" / "lab"


def write_atomic(path: str | os.PathLike[str], data: bytes, *, mode: int | None = None) -> None:
    """Write a file whole: a temporary file in the same folder, then one rename. A write that
    fails, or that puts down a part, leaves the old file as it was and no temporary file behind."""
    target = os.fspath(path)
    folder, name = os.path.split(target)
    temporary = os.path.join(folder, f".{name}.{os.getpid()}.{secrets.token_hex(4)}.tmp")
    try:
        handle = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600 if mode is None else mode)
        with os.fdopen(handle, "wb") as out:
            out.write(data)
        if mode is None:
            try:
                os.chmod(temporary, stat.S_IMODE(os.stat(target).st_mode))
            except FileNotFoundError:
                os.chmod(temporary, 0o644)
        os.replace(temporary, target)
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def write_new(path: str | os.PathLike[str], data: bytes) -> None:
    """Write a file where there is none, in one step: `FileExistsError` where one is by then."""
    with open(path, "xb") as out:
        out.write(data)


def write_json(path: str | os.PathLike[str], document: Any, *, mode: int | None = None) -> None:
    write_atomic(path, wire.pretty(document).encode("utf-8"), mode=mode)


def read_json(path: str | os.PathLike[str]) -> Any:
    """A file of the server's own, with every number kept as it was written: a plan holds one of
    Prove's documents, and that is carried as printed across a restart too."""
    with open(path, "rb") as handle:
        return wire.loads_exact(handle.read().decode("utf-8"))


def read_text(path: str | os.PathLike[str]) -> str | None:
    try:
        with open(path, "rb") as handle:
            return handle.read().decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return None


# --- the home folder ------------------------------------------------------------------------------


def make_home(home: Path) -> None:
    """The home folder, made 0700 when it is not there. One that is there is left as it is."""
    if not home.is_dir():
        home.mkdir(parents=True, mode=0o700)
        os.chmod(home, 0o700)


def ensure_token(home: Path) -> str:
    """The server's one token: 32 random bytes in hex, mode 0600, written when absent.
    It is never printed."""
    file = home / TOKEN_NAME
    held = read_text(file)
    if held is not None and held.strip():
        return held.strip()
    token = secrets.token_hex(32)
    write_atomic(file, (token + "\n").encode("ascii"), mode=0o600)
    return token


def read_token(home: Path) -> str | None:
    held = read_text(home / TOKEN_NAME)
    return held.strip() if held is not None and held.strip() else None


def ensure_install(home: Path) -> str:
    """The install's id, made once at random and kept."""
    file = home / INSTALL_NAME
    held = read_text(file)
    if held is not None and wire.ID.match(held.strip()) and held.strip().startswith("ins_"):
        return held.strip()
    install = wire.new_install()
    write_atomic(file, (install + "\n").encode("ascii"), mode=0o600)
    return install


#: The home's lock: a file every process that serves the home holds locked for as long as it
#: serves. It is the operating system's lock on an open file, so it is given up the moment its
#: process ends, however it ends, and the file left behind holds nobody back.
LOCK_NAME = "check.lock"
#: `take_home`'s answer when another process holds the home.
HELD_ELSEWHERE: Any = object()


def take_home(home: Path) -> Any:
    """Take the home's lock for a process about to serve the home, without waiting. The open
    file to keep for as long as it serves, `HELD_ELSEWHERE` when another process serves the
    home, or `None` where there is no file lock to take (the platform has none, or the home
    cannot be written). There nothing keeps a second server off the home but its address."""
    try:
        import fcntl
    except ImportError:
        return None
    try:
        home.mkdir(mode=0o700, parents=True, exist_ok=True)
        handle = open(home / LOCK_NAME, "a+b")  # noqa: SIM115 - held open for as long as this process serves
    except OSError:
        return None
    try:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        handle.close()
        return HELD_ELSEWHERE
    except OSError:
        handle.close()
        return None
    return handle


def release_home(held: Any) -> None:
    """Give the home's lock up. Closing the file is what does it."""
    if held is not None and held is not HELD_ELSEWHERE:
        try:
            held.close()
        except OSError:
            pass


def write_address(home: Path, port: int) -> None:
    """Say where this home's server answers, stamped with this machine's own time: a client
    compares it with when the server that answers there started, and a shared disk's clock may
    not be this machine's."""
    write_atomic(home / ADDRESS_NAME, f"http://127.0.0.1:{port}/api/v1\n".encode("ascii"), mode=0o600)
    now = time.time()
    os.utime(home / ADDRESS_NAME, (now, now))


#: How long a process about to serve a home asks for its lock. A command that looks whether the
#: home is served holds the lock for an instant, and is not a server.
TAKE_SECONDS = 0.5


def take_home_to_serve(home: Path) -> Any:
    """`take_home`, asked again for a moment while another process holds it."""
    deadline = time.monotonic() + TAKE_SECONDS
    while (held := take_home(home)) is HELD_ELSEWHERE and time.monotonic() < deadline:
        time.sleep(0.02)
    return held


def remove_address(home: Path) -> None:
    try:
        os.unlink(home / ADDRESS_NAME)
    except FileNotFoundError:
        pass


# --- pointers -------------------------------------------------------------------------------------


def pointers(home: Path) -> dict[str, Path]:
    """Every registered system's slug with its folder, read from the pointer files. A pointer
    holds a folder's path and nothing else, and is never returned by a call."""
    found: dict[str, Path] = {}
    folder = home / "systems"
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        return found
    for name in names:
        if not name.endswith(".json") or name.startswith("."):
            continue
        slug = name[: -len(".json")]
        try:
            held = read_json(folder / name)
        except (OSError, ValueError):
            continue
        where = held.get("folder") if isinstance(held, dict) and held.get("schema") == POINTER_SCHEMA else None
        if isinstance(where, str) and os.path.isabs(where):
            found[slug] = Path(where)
    return found


def write_pointer(home: Path, slug: str, folder: Path, moment: float) -> None:
    """The pointer for a system, stamped with the server's own time: outside a git checkout
    that time is when the system was registered."""
    systems = home / "systems"
    systems.mkdir(mode=0o700, exist_ok=True)
    file = systems / f"{slug}.json"
    write_json(file, {"schema": POINTER_SCHEMA, "folder": str(folder)}, mode=0o600)
    os.utime(file, (moment, moment))


def pointer_moment(home: Path, slug: str) -> float | None:
    """When a system's pointer was last written, in the server's own time."""
    try:
        return os.stat(home / "systems" / f"{slug}.json").st_mtime
    except OSError:
        return None


# --- the lab's own folder beside a setup file -----------------------------------------------------


def lab_folder(system_folder: Path) -> Path:
    return system_folder.joinpath(*LAB_FOLDER)


def take_lab_folder(system_folder: Path) -> Path:
    """`.poisson/lab/`, ready to be written in, by the downstream layer's rule: it is taken only
    when absent, empty or already holding the `*` ignore file, and the ignore file is written
    before any file of the lab's own. A folder that holds anything else is not the lab's, and
    nothing is written."""
    folder = lab_folder(system_folder)
    ignore = folder / IGNORE_NAME
    try:
        held = os.listdir(folder)
    except FileNotFoundError:
        held = None
    except OSError as error:
        raise wire.Refuse("refused", "lab_folder_not_own") from error
    if held is None:
        folder.mkdir(parents=True)
    elif IGNORE_NAME in held:
        try:
            with open(ignore, "rb") as handle:
                if handle.read() not in IGNORE_FORMS:
                    raise wire.Refuse("refused", "lab_folder_not_own")
        except OSError as error:
            raise wire.Refuse("refused", "lab_folder_not_own") from error
        return folder
    elif held:
        raise wire.Refuse("refused", "lab_folder_not_own")
    write_atomic(ignore, b"*\n")
    return folder


def lab_folder_is_own(system_folder: Path) -> bool:
    """Whether `take_lab_folder` would take it, asked without writing anything."""
    folder = lab_folder(system_folder)
    try:
        held = os.listdir(folder)
    except FileNotFoundError:
        return True
    except OSError:
        return False
    if IGNORE_NAME in held:
        try:
            with open(folder / IGNORE_NAME, "rb") as handle:
                return handle.read() in IGNORE_FORMS
        except OSError:
            return False
    return not held


# --- the macOS keychain -------------------------------------------------------------------------------
#
# A key kept in the keychain is a generic password whose service is the key variable's own name
# (`OPENAI_API_KEY`) and whose account is `KEYCHAIN_ACCOUNT`. Every look-up names the service only,
# so a key a person keeps under the variable's name is found the same way. The keychain is reached
# through macOS's `security` command; with none on PATH there is no keychain here.

KEYCHAIN_ACCOUNT = "poisson-labs"
_KEY_VARIABLE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def keychain_here() -> bool:
    """Whether this machine has a keychain the lab can keep a key in."""
    return shutil.which("security") is not None


def in_keychain(name: str) -> bool:
    """Whether the keychain holds an item whose service is this variable's name. The item's value
    is never asked for."""
    command = shutil.which("security")
    if command is None or not _KEY_VARIABLE.match(name or ""):
        return False
    try:
        done = subprocess.run([command, "find-generic-password", "-s", name], stdin=subprocess.DEVNULL,  # noqa: S603
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5, check=False)
    except (OSError, subprocess.SubprocessError):
        return False
    return done.returncode == 0


def store_in_keychain(name: str, value: str) -> bool:
    """Keep a key in the keychain under its variable's name, replacing an item of that name and
    account. The value is handed to `security` on its standard input, hex-encoded, so it is on no
    process's command line, and nothing `security` prints is read or kept. Gives back whether the
    keychain holds the item afterwards."""
    command = shutil.which("security")
    if command is None or not _KEY_VARIABLE.match(name or "") or not value:
        return False
    line = f"add-generic-password -U -a {KEYCHAIN_ACCOUNT} -s {name} -X {value.encode('utf-8').hex()}\n"
    try:
        done = subprocess.run([command, "-i"], input=line.encode("ascii"), stdout=subprocess.DEVNULL,  # noqa: S603
                              stderr=subprocess.DEVNULL, timeout=10, check=False)
    except (OSError, subprocess.SubprocessError):
        return False
    return done.returncode == 0 and in_keychain(name)
