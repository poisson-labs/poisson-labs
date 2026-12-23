"""The fixture demo as a wheel, and the checks every demo wheel must pass.

`build(folder)` zips `fixture/demo/poisson_labs_demo/` into a wheel named for the version the lab
requires, and lays that wheel out in a folder of its own as an install would, so that
`poisson_labs_demo` and its distribution `poisson-labs-demo` are found when the folder is on the
import path. Nothing here imports `poisson_labs`.

The checks (`check_*`) take a demo's folder as installed, and where they need it the wheel file.
The tests run each on the fixture wheel, and once more on the real wheel when one is installed:
those wait on the recorded demo run and the wheel on PyPI (README.md).
"""

from __future__ import annotations

import ast
import base64
import gzip
import hashlib
import json
import re
import subprocess
import tomllib
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

import f11_format as fmt

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
FIXTURE = HERE / "fixture" / "demo"
#: The stand-in capture package: the instrumentor named `openai`, which the fixture demo's setup names. The real
#: demo wheel requires its own capture package, so an install of it brings one; the fixture wheel is laid out
#: with this one beside it.
CAPTURE_SITE = HERE.parent / "contract" / "standins" / "site"
CAPTURE = ("standin_openai_capture.py", "standin_openai_capture-0.0.0.dist-info")
PACKAGE = "poisson_labs_demo"
DISTRIBUTION = "poisson-labs-demo"
MANIFEST_SCHEMA = "poisson.demo/1"
#: The manifest's keys, every one present.
MANIFEST_KEYS = ("schema", "system", "source", "scenarios", "replicates", "sides", "change", "smoke", "recorded", "design",
                 "cost_when_recorded_usd")
SIDES = ("base", "change")
#: PyPI's limit on one file without a raised limit (pypi.org/help, "File size limit").
PYPI_FILE_LIMIT = 100 * 1024 * 1024
#: The demo wheel's own budget, in bytes: well under PyPI's limit.
WHEEL_BUDGET = 12_000_000
#: Prove's eight verdict words (its `docs/commands/diff.md`, "Reading the first line"; the words
#: layer's `PROVE_VERDICTS`), and `better`.
VERDICT_WORDS = ("worse", "safer", "better", "trade", "no significant change", "too small to tell", "higher", "lower", "mixed")
#: Shapes of a provider's key (the providers' published prefixes).
KEY_SHAPES = (re.compile(rb"sk-(?:ant-|proj-)?[A-Za-z0-9_-]{16,}"), re.compile(rb"AIza[0-9A-Za-z_-]{30,}"),
              re.compile(rb"gsk_[A-Za-z0-9]{20,}"), re.compile(rb"xai-[A-Za-z0-9]{20,}"))
#: A path from some machine: a home folder, a temporary folder, a drive.
MACHINE_PATHS = (re.compile(rb"/(?:Users|home)/[^/\s\"']+/"), re.compile(rb"/private/(?:var|tmp)/"), re.compile(rb"/var/folders/"),
                 re.compile(rb"[A-Za-z]:\\\\Users\\\\"), re.compile(rb"/tmp/[^\s\"']+"))
HEADER_NAMES = (b"authorization", b"x-api-key", b"api-key", b"cookie", b"set-cookie", b"proxy-authorization", b"x-goog-api-key")
QUERY_CREDENTIALS = re.compile(rb"[?&](?:api[_-]?key|key|token|access_token|sig|signature)=", re.I)


def required_version(repo: Path = REPO) -> str:
    """The one exact version of the demo wheel the lab's own project file requires (KD.1)."""
    project = tomllib.loads((repo / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    found = [d for d in project["dependencies"] if re.split(r"[\s=<>!~\[;]", d.strip(), maxsplit=1)[0].replace("_", "-").lower() == DISTRIBUTION]
    assert len(found) == 1, f"the lab requires the demo wheel once: {found}"
    pinned = re.fullmatch(rf"\s*{DISTRIBUTION}\s*==\s*([0-9][0-9A-Za-z.]*)\s*", found[0].replace("_", "-"))
    assert pinned is not None, f"the demo wheel is required at one exact version, not {found[0]!r}"
    return pinned.group(1)


@dataclass(frozen=True)
class Built:
    wheel: Path          # the wheel file
    site: Path           # a folder to put on the import path: the wheel, laid out
    root: Path           # <site>/poisson_labs_demo
    version: str

    @property
    def manifest(self) -> dict[str, Any]:
        return json.loads((self.root / "demo.json").read_text(encoding="utf-8"))


def _record_line(name: str, data: bytes) -> str:
    digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode()
    return f"{name},sha256={digest},{len(data)}"


def build(folder: Path, *, source: Path = FIXTURE, version: str | None = None) -> Built:
    """The wheel of the demo in `source`, and the wheel laid out under `folder/site`."""
    if version is None:
        try:
            version = required_version()
        except Exception:  # noqa: BLE001 - with no demo version required, any stands in
            version = "0.0.0"
    folder.mkdir(parents=True, exist_ok=True)
    wheel = folder / f"{PACKAGE}-{version}-py3-none-any.whl"
    info = f"{PACKAGE}-{version}.dist-info"
    files: dict[str, bytes] = {}
    modes: dict[str, int] = {}
    for path in sorted((source / PACKAGE).rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts and path.name != ".DS_Store":
            name = f"{PACKAGE}/{path.relative_to(source / PACKAGE).as_posix()}"
            files[name] = path.read_bytes()
            modes[name] = path.stat().st_mode & 0o777
    files[f"{info}/METADATA"] = (f"Metadata-Version: 2.4\nName: {DISTRIBUTION}\nVersion: {version}\n"
                                 "Summary: The keyless demo's data. A fixture made for the lab's tests.\nLicense-Expression: MIT\n"
                                 "Requires-Python: >=3.11\n").encode()
    files[f"{info}/WHEEL"] = b"Wheel-Version: 1.0\nGenerator: kd_wheel\nRoot-Is-Purelib: true\nTag: py3-none-any\n"
    record = "\n".join([*(_record_line(name, data) for name, data in files.items()), f"{info}/RECORD,,"]) + "\n"
    files[f"{info}/RECORD"] = record.encode()
    with zipfile.ZipFile(wheel, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in files.items():
            info = zipfile.ZipInfo(name, date_time=(2026, 11, 26, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = (0o100000 | modes.get(name, 0o644)) << 16        # a file's mode travels in the wheel, as pip keeps it
            archive.writestr(info, data)
    site = folder / "site"
    with zipfile.ZipFile(wheel) as archive:
        for info in archive.infolist():
            out = Path(archive.extract(info, site))
            mode = (info.external_attr >> 16) & 0o777
            if mode:
                out.chmod(mode)
    _lay_capture(site)
    return Built(wheel, site, site / PACKAGE, version)


def _lay_capture(site: Path) -> None:
    """The stand-in capture package beside the laid-out wheel, as an install of a wheel brings
    what the wheel requires. It is no part of the wheel file."""
    import shutil

    for name in CAPTURE:
        held, out = CAPTURE_SITE / name, site / name
        if held.is_dir():
            shutil.copytree(held, out, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))
        else:
            shutil.copyfile(held, out)


def index() -> Path:
    """The folder of wheels the lab's requirements come from (`POISSON_LABS_INDEX`, as the
    distribution tests name it). A test that installs or builds fails and says so without one;
    it never skips."""
    import os

    value = os.environ.get("POISSON_LABS_INDEX", "").strip()
    assert value, ("POISSON_LABS_INDEX names no folder of wheels: this test builds or installs the lab from a local index with no "
                   "other source (tests/f1_distribution/README.md names what the folder holds)")
    assert Path(value).is_dir(), f"POISSON_LABS_INDEX is not a folder: {value}"
    return Path(value)


def lab_root() -> Path:
    """The tree the lab under test was found in: the folder that holds its `pyproject.toml`."""
    import importlib

    return Path(importlib.import_module("poisson_labs").__file__).resolve().parents[2]


def offline(*folders: Path) -> list[str]:
    return ["--no-index", *[a for folder in folders for a in ("--find-links", str(folder))]]


def pip_env(home: Path) -> dict[str, str]:
    import os

    drop = ("KEY", "TOKEN", "SECRET", "PROXY", "POISSON_", "PYTHONPATH", "PIP_", "UV_", "VIRTUAL_ENV")
    env = {k: v for k, v in os.environ.items() if not any(d in k.upper() for d in drop)}
    env.update({"PIP_DISABLE_PIP_VERSION_CHECK": "1", "PIP_NO_INPUT": "1", "PIP_CONFIG_FILE": os.devnull, "HOME": str(home),
                "PYTHONDONTWRITEBYTECODE": "1"})
    return env


def copy_source(folder: Path) -> Path:
    """The lab's own source, copied without `.git`: the project file, the README, the licence,
    the notice and the package. The build never writes in the tree it was found in."""
    import shutil

    root, source = lab_root(), folder / "source"
    source.mkdir(parents=True)
    for name in ("pyproject.toml", "README.md", "LICENSE", "NOTICE"):
        shutil.copy2(root / name, source / name)
    shutil.copytree(root / "src", source / "src", ignore=shutil.ignore_patterns("__pycache__"))
    return source


def build_lab(folder: Path) -> Path:
    """The lab's own wheel, built from a copy of its tree with the build backend from the local
    index and from nowhere else."""
    import sys
    import venv

    source = copy_source(folder)
    venv.EnvBuilder(with_pip=True, clear=True).create(folder / "builder")
    python = folder / "builder" / "bin" / "python"
    out = folder / "dist"
    out.mkdir()
    done = subprocess.run([str(python), "-m", "pip", "wheel", "--no-deps", *offline(index()), "-w", str(out), str(source)],
                          capture_output=True, text=True, env=pip_env(folder / "home"), cwd=str(folder))
    assert done.returncode == 0, done.stderr[-2000:]
    (wheel,) = sorted(out.glob("poisson_labs-*.whl"))
    assert sys.version_info >= (3, 11)
    return wheel


def installed_real() -> Built | None:
    """The demo wheel as it is installed in this environment, when it is not this folder's
    fixture: the real one. `None` until it exists."""
    from importlib import metadata, util

    try:
        spec = util.find_spec(PACKAGE)
        version = metadata.version(DISTRIBUTION)
    except (ImportError, ValueError, metadata.PackageNotFoundError):
        return None
    if spec is None or not spec.submodule_search_locations:
        return None
    root = Path(list(spec.submodule_search_locations)[0])
    if (root / "NOTICE").is_file() and "fixture for the lab's tests" in (root / "NOTICE").read_text(encoding="utf-8"):
        return None
    return Built(root, root.parent, root, version)


_REAL: list[Built] = []


def real(folder: Path | None = None) -> Built | None:
    """The real demo wheel, where these tests can reach one: the one installed in this
    environment, or else the `poisson_labs_demo` wheel in the folder of wheels
    (`POISSON_LABS_INDEX`), laid out under `folder` as an install lays it. `None` where there is
    neither. A wheel laid out once is the one every later call gives."""
    import os

    found = installed_real()
    if found is not None:
        return found
    if _REAL and _REAL[0].root.is_dir():
        return _REAL[0]
    held = os.environ.get("POISSON_LABS_INDEX", "").strip()
    wheels = sorted(Path(held).glob(f"{PACKAGE}-*.whl")) if held and Path(held).is_dir() else []
    if not wheels or folder is None:
        return None
    wheel = wheels[-1]
    site = folder / "real-demo-site"
    with zipfile.ZipFile(wheel) as archive:
        for info in archive.infolist():
            out = Path(archive.extract(info, site))
            mode = (info.external_attr >> 16) & 0o777
            if mode:
                out.chmod(mode)
    _REAL[:] = [Built(wheel, site, site / PACKAGE, wheel.name.split("-")[1])]
    return _REAL[0]


def real_is_installed() -> bool:
    return installed_real() is not None


NO_REAL_DEMO = ("the real demo wheel is neither installed in this environment nor in the folder of wheels POISSON_LABS_INDEX names: "
                "the lab requires poisson-labs-demo")


# ---------------------------------------------------------------- reading a demo

def manifest_of(root: Path) -> dict[str, Any]:
    return json.loads((root / "demo.json").read_text(encoding="utf-8"))


def tapes(root: Path, side: str) -> list[Path]:
    return fmt.tapes_in(root / "tapes" / side)


def every_file(root: Path) -> list[Path]:
    return sorted(p for p in root.rglob("*") if p.is_file() and "__pycache__" not in p.parts)


def every_byte(root: Path) -> Iterable[tuple[str, bytes]]:
    """Each file of the demo with every byte it holds: a tape's lines decompressed, and both
    bodies of every exchange decoded beside them."""
    for path in every_file(root):
        yield path.relative_to(root).as_posix(), (fmt.tape_bytes(path) if path.name.endswith(".jsonl.gz") else path.read_bytes())


def patch_of(root: Path) -> Path:
    found = sorted((root / "change").glob("*.patch"))
    assert len(found) == 1, f"change/ holds the planted change as one patch file: {[p.name for p in found]}"
    return found[0]


# ---------------------------------------------------------------- the checks (KD.2 to KD.9)

def check_kd_2(root: Path) -> None:
    """KD.2: no code that runs at import, no executable step: the one module reads a path and a
    JSON file."""
    modules = [p for p in root.iterdir() if p.is_file() and p.suffix in (".py", ".pyc", ".so", ".pyd", ".pth")]
    assert [p.name for p in modules] == ["__init__.py"], f"the wheel's one module: {[p.name for p in modules]}"
    tree = ast.parse(modules[0].read_text(encoding="utf-8"))
    allowed_imports = {"json", "pathlib", "importlib.resources", "importlib", "__future__", "typing"}
    for node in tree.body:
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
            continue                                   # the docstring
        if isinstance(node, ast.Import):
            assert {a.name for a in node.names} <= allowed_imports, ast.dump(node)
        elif isinstance(node, ast.ImportFrom):
            assert node.module in allowed_imports, ast.dump(node)
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            calls = [n for n in ast.walk(node) if isinstance(n, ast.Call)]
            names = {ast.unparse(c.func) for c in calls}
            assert names <= {"Path", "Path(__file__).resolve", "files", "importlib.resources.files", "resources.files"}, \
                f"the module runs {sorted(names)} at import"
        elif isinstance(node, ast.FunctionDef):
            continue                                   # read when asked for, not at import
        else:
            raise AssertionError(f"the module holds a statement that runs at import: {ast.unparse(node)[:80]}")
    banned = {"subprocess", "os.system", "exec", "eval", "compile", "socket", "urllib", "http", "requests", "httpx", "__import__", "open"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            assert ast.unparse(node.func) not in banned, f"the module calls {ast.unparse(node.func)}"
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            named = {a.name.split(".")[0] for a in node.names} | ({(node.module or "").split(".")[0]} if isinstance(node, ast.ImportFrom) else set())
            assert not named & {"subprocess", "socket", "urllib", "http", "requests", "httpx", "os", "sys", "ctypes"}, f"the module imports {named}"
    # no executable step beside it: nothing with an executable bit, no script outside the demo's
    # own repo, no entry point
    for path in every_file(root):
        rel = path.relative_to(root)
        assert not path.stat().st_mode & 0o111, f"{rel} is executable"
        if rel.parts[0] != "repo":
            assert path.read_bytes()[:2] != b"#!", f"{rel} is a script"
            assert path.suffix not in (".sh", ".bash", ".zsh", ".command", ".bat", ".cmd", ".ps1", ".exe"), f"{rel} is a script"
    info = next(iter(root.parent.glob(f"{PACKAGE}-*.dist-info")), None)
    if info is not None:
        assert not (info / "entry_points.txt").exists(), "the wheel declares an entry point"


def check_kd_3(root: Path) -> None:
    """KD.3: `poisson.demo/1` with the manifest's keys; no verdict word, no count of outcomes, no
    rate and no limit.

    The verdict words, the outcome words and the result keys are looked for outside `design`.
    The design is what was stated before the recording: it
    names the direction the change was expected to move an outcome (`outcome.expected`, the word
    `worse`), the setting Prove's gate ran under (`max_mde`) and Prove's own paired design figure
    (`sized_to_catch`, whose keys are Prove's: `mde`, `base_rate`), each figure a decimal string.
    None of that is how the recording came out. Inside `design` every number is still a count."""
    doc = manifest_of(root)
    assert doc["schema"] == MANIFEST_SCHEMA
    assert set(doc) == set(MANIFEST_KEYS), f"missing {set(MANIFEST_KEYS) - set(doc)}, more {set(doc) - set(MANIFEST_KEYS)}"
    assert isinstance(doc["system"], str) and doc["system"]
    assert set(doc["source"]) == {"repo", "commit"} and re.fullmatch(r"[0-9a-f]{40}", doc["source"]["commit"])
    assert isinstance(doc["scenarios"], list) and doc["scenarios"] and all(isinstance(s, str) for s in doc["scenarios"])
    assert isinstance(doc["replicates"], int) and not isinstance(doc["replicates"], bool) and doc["replicates"] >= 1
    assert set(doc["sides"]) == set(SIDES)
    for side in SIDES:
        held = doc["sides"][side]
        assert held["count"] == len(held["tapes"]) and all(set(t) >= {"file", "sha256"} for t in held["tapes"]), side
        assert held["tree"]["commit"] == doc["source"]["commit"], side
    assert doc["sides"]["change"]["tree"].get("patch_sha256") == doc["change"]["patch_sha256"]
    assert set(doc["change"]) == {"label", "file", "patch_sha256"}
    assert set(doc["smoke"]) == {"scenario", "replicate"} and doc["smoke"]["scenario"] in doc["scenarios"]
    assert set(doc["recorded"]) == {"at", "by", "prove_version", "models"} and isinstance(doc["recorded"]["models"], dict)
    assert isinstance(doc["design"], dict) and doc["design"]
    assert all(fmt.is_money(v) for v in doc["cost_when_recorded_usd"].values()), doc["cost_when_recorded_usd"]
    # nothing about how it came out
    outside = {k: v for k, v in doc.items() if k != "design"}
    text = json.dumps(outside).lower()
    for word in VERDICT_WORDS:
        assert not re.search(rf"(?<![a-z]){re.escape(word)}(?![a-z])", text), f"the manifest holds the verdict word {word!r}"
    banned_keys = re.compile(r"verdict|resolved_count|n_resolved|outcome_counts|counts|rate|mde|limit|detect|p_value|q_value|n_worse|n_safer")
    for key in _keys(outside):
        assert not banned_keys.search(key.lower()) or key in ("replicates",), f"the manifest holds a result under {key!r}"
    tape_outcomes = {o for side in SIDES for p in tapes(root, side) for o in [fmt.read_tape(p)[0].get("outcome")] if o}
    for value in _leaves({k: v for k, v in doc.items() if k != "design"}):
        assert value not in tape_outcomes, f"the manifest holds an outcome word, {value!r}, outside its design"
    for value in _numbers(doc["design"]) + _numbers(doc.get("smoke")):
        assert isinstance(value, int), f"a figure in the design that is no count of conversations: {value!r}"


def _keys(value: Any) -> list[str]:
    if isinstance(value, dict):
        return [k for key, held in value.items() for k in [str(key), *_keys(held)]]
    if isinstance(value, list):
        return [k for held in value for k in _keys(held)]
    return []


def _leaves(value: Any) -> list[Any]:
    if isinstance(value, dict):
        return [x for held in value.values() for x in _leaves(held)]
    if isinstance(value, list):
        return [x for held in value for x in _leaves(held)]
    return [value]


def _numbers(value: Any) -> list[Any]:
    return [x for x in _leaves(value) if isinstance(x, (int, float)) and not isinstance(x, bool)]


def check_kd_4(root: Path) -> None:
    """KD.4: every tape the manifest names exists and matches its SHA-256; no tape exists that
    it does not name."""
    doc = manifest_of(root)
    for side in SIDES:
        named = {t["file"]: t["sha256"] for t in doc["sides"][side]["tapes"]}
        assert len(named) == len(doc["sides"][side]["tapes"]), f"{side}: a tape is named twice"
        there = {p.name: fmt.sha256(p) for p in tapes(root, side)}
        assert set(named) <= set(there), f"{side}: named and missing: {sorted(set(named) - set(there))}"
        assert set(there) <= set(named), f"{side}: on disk and not named: {sorted(set(there) - set(named))}"
        assert named == there, f"{side}: a tape does not match its SHA-256"
    others = [p for p in (root / "tapes").rglob("*.jsonl.gz") if p.parent.name not in SIDES]
    assert not others, f"tapes outside the two sides: {others}"


def check_kd_5(root: Path) -> None:
    """KD.5: both sides hold a tape for every scenario, one for each replicate but those a side's
    recording left out, never more than `replicates` and never the same conversation twice; the
    two sides' tapes of a scenario are on one set of `replicates` seeds; the smoke conversation's
    tape is one of `base`'s."""
    doc = manifest_of(root)
    by_side: dict[str, dict[str, list[tuple[str, int]]]] = {}
    for side in SIDES:
        cells: dict[str, list[tuple[str, int]]] = {}
        for path in tapes(root, side):
            header, _ = fmt.read_tape(path)
            assert path.name == fmt.tape_name(header["config_hash"], header["seed"]), f"{side}/{path.name} is not named for its header"
            cells.setdefault(header["scenario"], []).append((header["config_hash"], int(header["seed"])))
        by_side[side] = cells
        assert set(cells) == set(doc["scenarios"]), f"{side}: scenarios with no tape: {sorted(set(doc['scenarios']) - set(cells))}"
        for scenario in doc["scenarios"]:
            assert 1 <= len(cells[scenario]) <= doc["replicates"], f"{side}/{scenario}: {len(cells[scenario])} tapes for {doc['replicates']} replicates"
            assert len(set(cells[scenario])) == len(cells[scenario]), f"{side}/{scenario}: a conversation is taped twice"
    for scenario in doc["scenarios"]:
        both = set(by_side["base"][scenario]) | set(by_side["change"][scenario])
        assert len(both) <= doc["replicates"], f"{scenario}: the change's side is not on the baseline's seeds"
    smoke = doc["smoke"]
    assert isinstance(smoke["replicate"], int) and 0 <= smoke["replicate"] < doc["replicates"]
    assert by_side["base"].get(smoke["scenario"]), "the smoke conversation has no tape on the baseline's side"


def check_kd_6(root: Path) -> None:
    """KD.6: no request header, no query credential, no text shaped like a provider's key on any
    tape; no `.env`, no key file and no machine's path anywhere in the wheel."""
    for side in SIDES:
        for path in tapes(root, side):
            header, exchanges = fmt.read_tape(path)
            assert set(header) <= {*fmt.HEADER_KEYS, "opening"}, f"{path.name}: the header holds {sorted(set(header) - set(fmt.HEADER_KEYS))}"
            for e in exchanges:
                assert set(e) == set(fmt.EXCHANGE_KEYS), f"{path.name}: an exchange holds {sorted(set(e) ^ set(fmt.EXCHANGE_KEYS))}"
                assert not QUERY_CREDENTIALS.search(str(e["path"]).encode()), f"{path.name}: a credential in a query: {e['path']}"
            lines = gzip.decompress(path.read_bytes()).lower()
            for name in HEADER_NAMES:
                assert b'"' + name + b'"' not in lines and name + b":" not in lines, f"{path.name} holds the header {name.decode()}"
    for name, data in every_byte(root):
        base = name.rsplit("/", 1)[-1].lower()
        assert base != ".env" and not base.startswith(".env.") and not base.endswith((".pem", ".key", ".p12", ".pfx")) \
            and base not in ("id_rsa", "id_ed25519", "credentials", "credentials.json", ".netrc", ".npmrc", ".pypirc"), f"the wheel holds {name}"
        for shape in KEY_SHAPES:
            assert not shape.search(data), f"{name} holds text shaped like a provider's key"
        assert fmt.PLACEHOLDER.encode() not in data and fmt.OLD_PLACEHOLDER.encode() not in data, f"{name} holds the placeholder"
        for shape in MACHINE_PATHS:
            found = shape.search(data)
            assert not found, f"{name} holds a path from a machine: {found.group(0)[:60]!r}"


def _recorded_json(exchange: dict, which: str) -> dict:
    """A recorded body as JSON, or nothing when it is not a JSON object."""
    try:
        held = json.loads(fmt.unb64(exchange[which] or ""))
    except (ValueError, TypeError):
        return {}
    return held if isinstance(held, dict) else {}


def _asks_for_a_verdict(exchange: dict) -> bool:
    """Whether a request of the agents is a guardrail's: it asks for an answer in a JSON schema."""
    wanted = _recorded_json(exchange, "request_body").get("response_format")
    return isinstance(wanted, dict) and wanted.get("type") == "json_schema"


def _asks_for_a_tool(exchange: dict) -> bool:
    """Whether the agents' model answered by asking for a tool or a handoff, so its turn went on."""
    choices = _recorded_json(exchange, "response_body").get("choices")
    if not (isinstance(choices, list) and choices and all(isinstance(choice, dict) for choice in choices)):
        return False
    return all(isinstance(choice.get("message"), dict) and choice["message"].get("tool_calls") for choice in choices)


def ended_inside_the_first_turn(exchanges: list[dict]) -> bool:
    """Whether a tape with no exchange of the simulated customer is of a conversation that ended
    inside the agents' first turn, read from the tape itself.

    The customer's first line is the scenario's own, and the customer's model speaks only once the
    agents have answered it. A conversation whose agents never finish that first turn is taped
    with the agents' exchanges alone. The tape shows it: every exchange is the agents', and every
    answer of the agents on it (a guardrail's aside) asks for a tool. One answer that asks for
    none finished a turn, and the customer's model was due next."""
    answers = [e for e in exchanges if e["namespace"] == "agent" and not _asks_for_a_verdict(e)]
    return bool(answers) and all(e["namespace"] == "agent" for e in exchanges) and all(_asks_for_a_tool(e) for e in answers)


def check_kd_7(root: Path) -> None:
    """No exchange in the `judge` namespace on any tape; at least one in `user` on each,
    but a tape whose conversation ended inside the agents' first turn, which holds the agents'
    exchanges alone. A tape that lost its customer later is refused."""
    for side in SIDES:
        for path in tapes(root, side):
            _, exchanges = fmt.read_tape(path)
            spaces = [e["namespace"] for e in exchanges]
            assert set(spaces) <= set(fmt.NAMESPACES), f"{side}/{path.name}: a namespace that is not the format's: {set(spaces)}"
            assert "judge" not in spaces, f"{side}/{path.name} holds an exchange in the judge namespace"
            assert "user" in spaces or ended_inside_the_first_turn(exchanges), \
                f"{side}/{path.name} holds no exchange of the simulated customer, and its conversation went past the agents' first turn"


def check_kd_8_patch(root: Path, tmp: Path) -> None:
    """KD.8, the half every wheel can show: applying `change/`'s patch to `repo/` succeeds and
    changes exactly `change.file`."""
    import shutil

    doc = manifest_of(root)
    patch = patch_of(root)
    assert fmt.sha256(patch) == doc["change"]["patch_sha256"]
    copy = tmp / "applied"
    shutil.copytree(root / "repo", copy)
    before = {p.relative_to(copy).as_posix(): p.read_bytes() for p in every_file(copy)}
    done = subprocess.run(["git", "apply", str(patch)], cwd=str(copy), capture_output=True, text=True,
                          env={"PATH": __import__("os").environ["PATH"], "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"})
    assert done.returncode == 0, f"the patch does not apply: {done.stderr}"
    after = {p.relative_to(copy).as_posix(): p.read_bytes() for p in every_file(copy)}
    changed = sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))
    assert changed == [doc["change"]["file"]], f"the patch changes {changed}, not exactly {doc['change']['file']!r}"
    assert (root / "repo" / "poisson.toml").is_file() and "[cap]" in (root / "repo" / "poisson.toml").read_text(encoding="utf-8")
    assert (root / "LICENSE").is_file() and (root / "NOTICE").is_file()


def check_kd_9(wheel: Path) -> int:
    """The wheel is within its budget of 12,000,000 bytes, which is under the size PyPI
    accepts without a raised limit. Gives the size."""
    size = wheel.stat().st_size
    assert WHEEL_BUDGET < PYPI_FILE_LIMIT
    assert size <= WHEEL_BUDGET, f"the demo wheel is {size} bytes; its budget is {WHEEL_BUDGET}"
    return size
