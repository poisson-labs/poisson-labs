"""What is inside the image (TC.17, TC.18, TC.19's files, TC.21, TC.22, TC.23, TC.24).

The image lane (image_lane.py): the image files from `POISSON_TEAM_IMAGES`, loaded by their
sha256, on a Linux Docker Engine. Until the image exists each test fails with one line naming
what it waits for. pins.toml and tested-with.txt are read in the form the README gives.
"""

from __future__ import annotations

import json
import re
import tomllib
from typing import Any

import f14_support as s
import image_lane as il
import pytest

pytestmark = pytest.mark.image_lane

TOOLS = ("poisson-prove", "poisson-trace", "poisson-tasks", "poisson-break", "poisson-graph")
EXACT = re.compile(r"^[0-9]+(\.[0-9]+)*((a|b|rc)[0-9]+)?(\.post[0-9]+)?(\.dev[0-9]+)?(\+[A-Za-z0-9.]+)?$")
LOOK = r"""
import hashlib, importlib.metadata as md, json, os, re, shutil, subprocess, sys, sysconfig
found = {}
found["paths"] = {p: os.path.exists(p) for p in sys.argv[1:]}
found["which"] = {n: shutil.which(n) for n in ("uv", "git", "poisson", "poisson-team", "poisson-prove", "openssl", "docker",
    "ollama", "node", "nodejs", "npm", "gcc", "cc", "c++", "clang", "make", "sshd", "ssh", "chromium", "chromium-browser",
    "google-chrome", "firefox", "geckodriver", "chromedriver")}
found["git"] = subprocess.run(["git", "--version"], capture_output=True, text=True).stdout.strip()
found["user"] = os.getuid()
marks, big = [], []
pat = re.compile(rb"\bsk-(?:proj-|ant-api\d\d-)[A-Za-z0-9_-]{20,}|\bghp_[A-Za-z0-9]{36}\b|\bAKIA[0-9A-Z]{16}\b|-----BEGIN (?:EC |RSA |OPENSSH )?PRIVATE KEY-----\r?\n[A-Za-z0-9+/=]{40,}")
for root in ("/opt", "/root", "/home", "/etc", "/srv", "/usr/local"):
    for d, dirs, files in os.walk(root):
        if d.startswith(("/etc/ssl", "/usr/local/lib/python3.12/test", "/usr/local/lib/python3.12/site-packages/certifi")) or "/test" in d or "/tests" in d:
            continue
        for n in files:
            p = os.path.join(d, n)
            try:
                st = os.lstat(p)
                if not os.path.isfile(p) or os.path.islink(p): continue
                if st.st_size > 200 * 1024 * 1024: big.append(p)
                if n.endswith((".gguf", ".safetensors", ".onnx")): big.append(p)
                if not n.endswith(".pyc") and st.st_size < 5 * 1024 * 1024 and pat.search(open(p, "rb").read()): marks.append(p)
            except OSError:
                pass
found["marks"], found["big"] = marks, big
envs = {}
for env in ["/opt/poisson/lab"] + sorted("/opt/poisson/tools/" + t for t in (os.listdir("/opt/poisson/tools") if os.path.isdir("/opt/poisson/tools") else [])):
    py = env + "/bin/python"
    if not os.path.exists(py): continue
    code = '''
import hashlib, importlib.metadata as md, json, os, base64
out = {}
for d in md.distributions():
    files = {}
    for f in d.files or []:
        p = d.locate_file(f)
        if os.path.isfile(p) and not str(f).endswith(".pyc") and "__pycache__" not in str(f):
            files[str(f)] = hashlib.sha256(open(p, "rb").read()).hexdigest()
    out[d.metadata["Name"].lower().replace("_", "-")] = {"version": d.version, "files": files}
print(json.dumps(out))
'''
    got = subprocess.run([py, "-c", code], capture_output=True, text=True)
    pip = subprocess.run([py, "-m", "pip", "check"], capture_output=True, text=True)
    if pip.returncode != 0 and "No module named pip" in pip.stderr:
        pip = subprocess.run(["uv", "pip", "check", "--python", py], capture_output=True, text=True)
    envs[env] = {"dists": json.loads(got.stdout or "{}"), "check": pip.returncode, "check_out": pip.stdout + pip.stderr}
found["envs"] = envs
print(json.dumps(found))
"""
FILES = ("/opt/poisson/lab/bin/python", "/opt/poisson/pins.toml", "/opt/poisson/tested-with.txt", "/opt/poisson/sbom.spdx.json",
         "/opt/poisson/bin/poisson-prove", "/opt/poisson/wheels")


def look(lane: il.Lane, tag: str | None = None, cpu: str | None = None) -> dict[str, Any]:
    image = lane.load(tag, cpu)
    args = ["run", "--rm", "--label", il.LABEL, "--network", "none"]
    if cpu:
        args += ["--platform", f"linux/{cpu}"]
    done = il.docker(*args, "--entrypoint", "python", image, "-c", LOOK, *FILES, timeout=1800)
    assert done.returncode == 0, done.stderr.decode(errors="replace")[-2000:]
    return json.loads(il.out(done))


def pins(lane: il.Lane, tag: str | None = None) -> dict[str, Any]:
    done = il.docker("run", "--rm", "--network", "none", "--entrypoint", "cat", lane.load(tag), "/opt/poisson/pins.toml")
    assert done.returncode == 0, "the image holds no /opt/poisson/pins.toml"
    return tomllib.loads(il.out(done))


def test_tc17_the_image_holds_the_lab_the_five_tools_git_uv_and_no_model_browser_node_compiler_or_key() -> None:
    lane = il.lane()
    found = look(lane)
    for path in FILES:
        assert found["paths"][path], f"the image holds no {path}"
    for name in ("uv", "git", "poisson", "poisson-team", "poisson-prove"):
        assert found["which"][name], f"{name} is not on PATH in the image"
    m = re.search(r"git version (\d+)\.(\d+)", found["git"])
    assert m and (int(m.group(1)), int(m.group(2))) >= (2, 44), f"git at 2.44 or later: {found['git']}"
    for name in ("ollama", "node", "nodejs", "npm", "gcc", "cc", "c++", "clang", "make", "sshd", "chromium", "chromium-browser",
                 "google-chrome", "firefox", "geckodriver", "chromedriver"):
        assert not found["which"][name], f"the image holds {name}: {found['which'][name]}"
    assert found["marks"] == [], f"a key or token in the image: {found['marks']}"
    assert found["big"] == [], f"a model file in the image: {found['big']}"
    held = {name for env in found["envs"].values() for name in env["dists"]}
    for tool in TOOLS:
        assert tool in held, f"{tool} is not installed in any environment"
    assert "poisson-labs" in found["envs"]["/opt/poisson/lab"]["dists"]


def test_tc18_pins_toml_names_one_exact_version_its_environment_and_every_files_sha256_and_metadata_equals_it() -> None:
    lane = il.lane()
    held = pins(lane)
    assert held.get("schema") == "poisson.team.pins/1"
    found = look(lane)
    by_env: dict[str, dict[str, Any]] = {}
    for pin in held["pin"]:
        assert EXACT.match(pin["version"]), f"{pin['name']}: not one exact version: {pin['version']!r} (planted mistake 21)"
        assert pin["env"] in found["envs"], f"{pin['name']}: no environment {pin['env']}"
        assert pin["mark"] in ("final", "pre-release", "from-commit")
        assert isinstance(pin.get("files"), dict) and pin["files"], f"{pin['name']}: no file hashes"
        by_env.setdefault(pin["env"], {})[pin["name"].lower().replace("_", "-")] = pin
    tools = [p["name"] for p in held["pin"] if p.get("tool")]
    assert sorted(tools) == sorted(TOOLS), tools
    for env, seen in found["envs"].items():
        installed = seen["dists"]
        wanted = by_env.get(env, {})
        assert sorted(installed) == sorted(wanted), f"{env}: installed {sorted(set(installed) ^ set(wanted))} differ from pins.toml"
        for name, pin in wanted.items():
            assert installed[name]["version"] == pin["version"], f"{env} {name}"
            assert installed[name]["files"] == pin["files"], f"{env} {name}: an installed file's sha256 is not pins.toml's"
        assert seen["check"] == 0, f"pip check in {env}: {seen['check_out']}"


def test_tc19_tested_with_is_in_f1s_form_and_agrees_with_pins_toml() -> None:
    lane = il.lane()
    held = pins(lane)
    done = il.docker("run", "--rm", "--network", "none", "--entrypoint", "cat", lane.load(), "/opt/poisson/tested-with.txt")
    rows = [ln for ln in il.out(done).splitlines() if ln.strip()]
    cells = [[c.strip() for c in r.split("|")] for r in rows]
    assert all(len(c) == 2 for c in cells), f"two cells split by |: {rows}"
    table = dict(cells)
    assert re.fullmatch(r"3\.12\.\d+", table.pop("Python", "")), "one Python row"
    for pin in held["pin"]:
        want = pin["version"] + ({"pre-release": " (pre-release)", "from-commit": " (from-commit)"}.get(pin["mark"], ""))
        assert table.get(pin["name"]) == want, f"{pin['name']}: {table.get(pin['name'])!r} != {want!r}"
    assert len(table) == len({p["name"] for p in held["pin"]})
    doctor = il.docker("run", "--rm", "--network", "none", "--entrypoint", "poisson", lane.load(), "doctor")
    shown = il.out(doctor)
    versions = {p["name"]: p["version"] for p in held["pin"]}
    printed = {m.group(1): m.group(2) for m in re.finditer(r"(?m)^(poisson-[a-z]+|poisson labs)\s+(\S+)", shown)}
    printed = {("poisson-labs" if k == "poisson labs" else k): v for k, v in printed.items()}
    assert printed, f"poisson doctor inside printed no version: {shown}"
    for name, version in printed.items():
        if "+" in (versions.get(name) or ""):
            # A stand-in's version carries a local label (`+standin`), which the doctor reads as no
            # version (F2.24): its line says so, in place of a version.
            assert re.search(rf"(?m)^{re.escape(name)}\s+a version that could not be read$", shown), \
                f"poisson doctor prints {name} {version}; pins.toml says {versions.get(name)}, a version the doctor does not read"
        else:
            assert versions.get(name) == version, f"poisson doctor prints {name} {version}; pins.toml says {versions.get(name)}"


def test_tc19_tc23_the_bill_of_materials_names_every_pin() -> None:
    lane = il.lane()
    done = il.docker("run", "--rm", "--network", "none", "--entrypoint", "cat", lane.load(), "/opt/poisson/sbom.spdx.json")
    sbom = json.loads(il.out(done))
    assert sbom.get("spdxVersion", "").startswith("SPDX-")
    named = {(p.get("name", "").lower(), p.get("versionInfo")) for p in sbom.get("packages", [])}
    for pin in pins(lane)["pin"]:
        assert (pin["name"].lower(), pin["version"]) in named, f"the bill of materials does not name {pin['name']} {pin['version']}"
    names = {n for n, _ in named}
    assert "git" in names and any("ca-certificates" in n for n in names), "Debian packages are recorded in it"


def test_tc23_the_image_is_built_for_amd64_and_arm64_and_each_passes_the_check() -> None:
    lane = il.lane()
    for tag in (lane.tag1, lane.tag2):
        assert set(lane.files[tag]) == {"amd64", "arm64"}, f"{tag}: one file per CPU type: {sorted(lane.files[tag])}"
    for cpu in ("amd64", "arm64"):
        for key in [k for k in lane._loaded if k.startswith(lane.tag1 + "/")]:
            lane._loaded.pop(key)            # one tag holds one CPU's image at a time: load it again
        image = lane.load(lane.tag1, cpu)
        arch = il.out(il.docker("image", "inspect", "--format", "{{.Architecture}}", image)).strip()
        assert arch == cpu, f"{cpu}'s file holds a {arch} image"
        found = look(lane, lane.tag1, cpu)
        assert all(found["paths"].values()), found["paths"]
        il.docker("rmi", image)
        lane._loaded.pop(f"{lane.tag1}/{cpu}", None)
    lane.load()


def own(files: dict[str, str]) -> dict[str, str]:
    """A distribution's own files: what its wheel holds, without what the installer writes for one
    environment: a console script names that environment's Python, and of the dist-info only what
    the wheel carries (METADATA, WHEEL, entry_points.txt) is the distribution's; the rest names the
    installer (pip's INSTALLER, RECORD, REQUESTED, direct_url.json; uv's uv_cache.json)."""
    kept = ("METADATA", "WHEEL", "entry_points.txt")
    return {k: v for k, v in files.items() if not k.startswith("../") and (".dist-info/" not in k or k.rsplit("/", 1)[-1] in kept)}


def test_tc21_every_system_environment_holds_the_labs_prove_with_the_same_hashes_and_the_shim_picks_it() -> None:
    lane = il.lane()
    lane.clean()
    lane.sandbox()
    il.deployed(lane, hosts=lane.fake_host())
    lab_prove = next(p for p in pins(lane)["pin"] if p["name"] == "poisson-prove" and p["env"] == "/opt/poisson/lab")
    index = json.loads(lane.read(f"{il.TEAM_FOLDER}/data/envs/index.json"))
    assert index["schema"] == s.ENVS_SCHEMA and [r["folder"] for r in index["systems"]] == [il.CHECKOUT]
    code = r"""
import hashlib, importlib.metadata as md, json, os, sys
d = md.distribution("poisson-prove")
files = {str(f): hashlib.sha256(open(d.locate_file(f), "rb").read()).hexdigest() for f in d.files or []
         if os.path.isfile(d.locate_file(f)) and not str(f).endswith(".pyc") and "__pycache__" not in str(f)}
print(json.dumps({"version": d.version, "files": files}))
"""
    for row in index["systems"]:
        got = il.lab_exec(row["env"] + "/bin/python", "-c", code)
        doc = json.loads(il.out(got))
        assert doc["version"] == lab_prove["version"], "a system environment's Prove differs from the lab's (planted mistake 15)"
        assert own(doc["files"]) == own(lab_prove["files"]), "a system environment's Prove files differ from the lab's"
    # Which environment's Prove ran: PYTHONVERBOSE makes Python name each module's file as it is
    # imported, whatever the command's own options are.
    def ran_from(folder: str) -> str:
        done = il.docker("exec", "-w", folder, "-e", "PYTHONVERBOSE=1", "poisson-team-lab", "poisson-prove", "runs")
        found = re.findall(r"(/\S+?)/lib/python3\.\d+/site-packages/poisson_prove/", done.stderr.decode(errors="replace"))
        assert found, f"no poisson_prove import seen from {folder}"
        return found[0]

    which = il.out(il.docker("exec", "poisson-team-lab", "sh", "-c", "command -v poisson-prove")).strip()
    assert which == "/opt/poisson/bin/poisson-prove", f"F0 finds the shim by name (F0.32): {which}"
    assert ran_from(il.CHECKOUT) == index["systems"][0]["env"], "in the system's folder, its own environment's Prove"
    assert ran_from(il.CHECKOUT + "/agent") == index["systems"][0]["env"], "and in any folder under it"
    assert ran_from("/tmp") == "/opt/poisson/lab", "elsewhere, the lab environment's"
    installed = il.lab_exec("/opt/poisson/lab/bin/python", "-c",
                            "import poisson_labs, pathlib; p = pathlib.Path(poisson_labs.__file__).parent / 'server'; "
                            "import hashlib, json; print(json.dumps({f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(p.glob('*.py'))}))")
    import hashlib
    mine = {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted((s.SRC / "poisson_labs" / "server").glob("*.py"))}
    assert json.loads(il.out(installed)) == mine, "F0 in the image is this commit's own, unpatched"


def test_tc22_a_system_environment_reaches_only_the_index_on_the_list_and_a_checkout_with_no_requirements_is_not_registered() -> None:
    lane = il.lane()
    lane.clean()
    lane.sandbox()
    bare = "/home/ops/bare-agent"
    lane.host("""
        import os, shutil, subprocess, sys
        src, dst = "/host" + sys.argv[1], "/host" + sys.argv[2]
        shutil.copytree(src, dst, symlinks=True)
        for n in ("uv.lock", "requirements.txt", "pyproject.toml"):
            p = os.path.join(dst, n)
            if os.path.exists(p): os.remove(p)
        text = open(dst + "/poisson.toml").read().replace('name = "cs-agents"', 'name = "bare-agent"', 1)
        open(dst + "/poisson.toml", "w").write(text)
        for d, dirs, files in os.walk(dst):
            for n in dirs + files: os.lchown(os.path.join(d, n), 1000, 1000)
        os.lchown(dst, 1000, 1000)
    """, il.CHECKOUT, bare)
    il.docker("run", "--rm", "--user", il.OWNER, "--mount", f"type=bind,src={bare},dst={bare}", "--entrypoint", "sh", lane.load(), "-c",
              f"cd {bare} && git add -A && git -c user.name=x -c user.email=x@example.invalid commit -qm bare", check=True)
    term, code = il.deployed(lane, checkouts=[il.CHECKOUT, bare], hosts=lane.fake_host() + ", pypi.org, files.pythonhosted.org")
    line = next((ln for ln in term.transcript.splitlines() if re.match(r"^\s*bare-agent\b", ln)), "")
    for name in ("uv.lock", "requirements.txt", "pyproject.toml"):
        assert name in line, f"the line for a checkout with no requirements names the three files: {line!r}"
    edge_log = il.out(il.docker("logs", "poisson-team-edge")) + il.docker("logs", "poisson-team-edge").stderr.decode()
    reached = {m.group(1).lower() for m in re.finditer(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ (\S+) allowed", edge_log)}
    listed = set(il.out(il.docker("run", "--rm", "--entrypoint", "cat", "--mount", f"type=bind,src={il.TEAM_FOLDER},dst=/t,readonly",
                                  lane.load(), "/t/egress.txt")).split())
    assert reached <= listed, f"building an environment reached hosts not on the list: {reached - listed}"


def test_tc24_the_lab_runs_as_the_checkouts_owner_with_no_capability_and_reads_its_checkout_cleanly() -> None:
    lane = il.lane()
    lane.clean()
    lane.sandbox()
    il.deployed(lane, hosts=lane.fake_host())
    ids = il.out(il.docker("exec", "poisson-team-lab", "sh", "-c", "id -u; id -g")).split()
    assert ids == ["1000", "1000"], f"the lab runs as the checkouts' owner: {ids}"
    status = il.out(il.docker("exec", "poisson-team-lab", "sh", "-c", "grep -E '^(CapEff|CapPrm|NoNewPrivs)' /proc/1/status"))
    assert re.search(r"CapEff:\s+0+\b", status) and re.search(r"CapPrm:\s+0+\b", status), status
    assert re.search(r"NoNewPrivs:\s+1", status), status
    inspect = il.containers()
    for name in ("poisson-team-lab", "poisson-team-edge"):
        hc = inspect[name]["HostConfig"]
        assert hc["ReadonlyRootfs"] is True and hc["CapDrop"] == ["ALL"] and not hc.get("Privileged")
        assert inspect[name]["Config"]["User"] == il.OWNER
    mounts = {m["Destination"]: m for m in inspect["poisson-team-lab"]["Mounts"]}
    assert mounts[il.CHECKOUT]["Source"] == il.CHECKOUT and mounts[il.CHECKOUT]["RW"] is True
    assert set(mounts) - {"/data", il.CHECKOUT, "/tmp"} == set(), sorted(mounts)
    git = il.docker("exec", "-w", il.CHECKOUT, "poisson-team-lab", "git", "status", "--porcelain")
    assert git.returncode == 0 and b"dubious ownership" not in git.stderr, git.stderr


def test_tc24_a_checkout_owned_by_root_or_checkouts_with_different_owners_are_refused_at_deploy() -> None:
    """Planted mistake 22 (the image run as root when the checkout is owned by root) is refused
    at deploy (TC.6)."""
    lane = il.lane()
    lane.clean()
    lane.sandbox()
    other = "/home/ops/other-agent"
    lane.host("""
        import os, shutil, sys
        shutil.copytree("/host" + sys.argv[1], "/host" + sys.argv[2], symlinks=True)
        p = "/host" + sys.argv[2] + "/poisson.toml"
        text = open(p).read().replace('name = "cs-agents"', 'name = "other-agent"', 1)
        open(p, "w").write(text)
        for d, dirs, files in os.walk("/host" + sys.argv[2]):
            for n in dirs + files: os.lchown(os.path.join(d, n), 0, 0)
        os.lchown("/host" + sys.argv[2], 0, 0)
    """, il.CHECKOUT, other)
    term = s.Term(il.deploy_line(lane, "deploy"), env=dict(__import__("os").environ))
    refused = 0
    try:
        given = []
        while True:
            line = term.expect(re.compile(r"(?m)[^\n]*(?:: |\[y/N\] ?)$"), 300).group(0)
            if s.YES_NO in line:
                term.line("n")
                break
            words = s.PROMPT.match(line).group("words")
            which = "again" if re.match(r"(?i)^\s*again\s*$", words) else s.which_question(words)
            if which == "checkout":
                if not given:
                    given.append(other)
                    mark = term._seen
                    term.line(other)
                    found = term.expect(re.compile(r"(?m)[^\n]*: $"), 300)
                    nxt = found.group(0)
                    assert s.which_question(s.PROMPT.match(nxt).group("words")) == "checkout"
                    said = [ln for ln in term.transcript[mark:found.start()].split("\n")[1:] if ln.strip()]
                    assert len(said) == 1, f"a checkout owned by root is refused with one line (planted mistake 22): {said}"
                    refused += 1
                    term.line(il.CHECKOUT)
                    continue
                term.line("")
                continue
            term.line({"name": s.TEAM_NAME, "address": lane.reach, "port": str(lane.port), "passphrase": s.PASSPHRASE,
                       "again": s.PASSPHRASE, "cap": "5.00", "hosts": lane.fake_host()}.get(which, ""))
        term.wait(300)
    finally:
        term.close()
    assert refused == 1, term.transcript[-3000:]
    shown = term.transcript[term.transcript.find("+++ "):]
    assert other not in shown and 'user: "0:0"' not in shown, "the root-owned checkout was taken into the files (planted mistake 22)"
