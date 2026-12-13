"""PR.70 to PR.72, lane S: the reader of a result file, and what the server makes of one.

The file is a real one: a check run against the stand-ins (lane N's scene) leaves its result
folder, which is zipped as GitHub serves an artifact. It is then opened through O42 on the lab's
own local server, served through its loader with `engines.read_result` set to
`poisson_labs.result_file.read_result`.
"""

from __future__ import annotations

import hashlib
import json
import stat
import zipfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

import f10_backend as b
import f10_support as s
import f10_text as t
from f0_support import q, wait
from f10_world import zipped

pytestmark = pytest.mark.server
Files = dict[str, bytes]


def words() -> Any:
    import poisson_labs.words as module

    return module


def plain(reply: Any) -> Any:
    """An answer's body with its numbers as JSON's own, as a file's are read."""
    return json.loads(reply.raw)


def result_of(scene: s.Scene, **how: Any) -> tuple[Path, s.Done]:
    done = scene.run(**how)
    assert done.last(s.CONTEXT)["description"].startswith("worse: "), done.out[-1200:]
    return done.result, done


def key_of(done: s.Done, system: str = b.SYSTEM) -> str:
    """The imported comparison's id, as the file's own comparison gives it. Contract 1.2 names an
    import as its manifest names it (OT114), and a name can be this machine's own too, which the
    server answers first. An id is derived from the install that made it, so a runner's id is
    never one this machine made."""
    return json.loads(done.files(system)["comparison.json"])["id"]


def named_as_its_manifest(served: dict, done: s.Done, system: str = b.SYSTEM) -> bool:
    return served["name"] == done.manifest(system)["comparison"] and served["id"] == key_of(done, system)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def manifest_digest(file: Path, system: str = b.SYSTEM) -> str:
    """The digest of the manifest inside a result file, which names its folder under `imports/`."""
    with zipfile.ZipFile(file) as z:
        return digest(next(z.read(n) for n in z.namelist() if n.endswith(f"{system}/manifest.json") or n == "manifest.json"))


def opened(world: Any, path: Path) -> tuple[dict, str]:
    """Open a file through O42, wait for its job, and give the job and its last log line."""
    job = world.api.post("/imports", {"path": str(path)}).must_be(202).json
    assert job["kind"] == "import"
    ended = wait(world.api, job["name"], seconds=120)
    log = world.api.items(f"/jobs/{q(job['name'])}/log")
    return ended, log[-1]["line"] if log else ""


def imports(world: Any) -> list[str]:
    folder = world.lab.home / "imports"
    return sorted(p.name for p in folder.iterdir() if p.is_dir()) if folder.is_dir() else []


# ---------------------------------------------------------------- PR.70

def test_pr_70_the_three_layouts_give_the_same_records(scene: s.Scene, tmp_path: Path) -> None:
    import poisson_labs.result_file as module

    folder, _ = result_of(scene)
    one = module.read_result(zipped(folder, tmp_path / "a" / "poisson-result.zip", layout="root"))
    two = module.read_result(zipped(folder, tmp_path / "b" / "poisson-result.zip", layout="folders"))
    three = module.read_result(zipped(folder, tmp_path / "c" / "poisson-result.zip", layout="nested"))
    assert one and one == two == three


@pytest.mark.parametrize("layout", ["root", "folders", "nested"])
def test_pr_70_each_layout_is_opened_by_the_server(scene: s.Scene, worlds: Any, tmp_path: Path, layout: str) -> None:
    """Each of the three layouts is opened through O42 and makes one record.

    The import is named as its manifest names it (OT114) and reached by its comparison's id,
    which cannot be this machine's."""
    folder, done = result_of(scene)
    world = worlds(runner=False)
    job, line = opened(world, zipped(folder, tmp_path / "poisson-result.zip", layout=layout))
    assert job["status"] == "done", line
    served = plain(world.api.get(f"/comparisons/{q(key_of(done))}").must_be(200))
    assert served["verdict"] == "worse" and named_as_its_manifest(served, done)
    assert len(imports(world)) == 1


def test_pr_70_a_file_of_several_systems_gives_one_result_each(scenes: Any, worlds: Any, tmp_path: Path) -> None:
    """A file holding two systems' results makes one record each, and the job names both.

    The second system's result is the first's, copied, with its own system and its own
    comparison (a runner's second system makes a comparison of its own name and id).

    The import is named as its manifest names it (OT114) and reached by its comparison's id,
    which cannot be this machine's."""
    scene = scenes()
    folder, done = result_of(scene)
    second = folder / "cs-billing"
    second.mkdir()
    for file in (folder / "cs-agents").rglob("*"):
        if file.is_file():
            (second / file.relative_to(folder / "cs-agents")).parent.mkdir(parents=True, exist_ok=True)
            (second / file.relative_to(folder / "cs-agents")).write_bytes(file.read_bytes())
    comparison = json.loads((second / "comparison.json").read_text(encoding="utf-8"))
    comparison["name"] = comparison["name"].replace("cs-agents", "cs-billing")
    comparison["id"] = b.make_id("cmp", comparison["name"], "cs-billing")
    data = json.dumps(comparison).encode("utf-8")
    (second / "comparison.json").write_bytes(data)
    manifest = json.loads((second / "manifest.json").read_text(encoding="utf-8"))
    manifest["system"] = {"slug": "cs-billing", "name": "cs-billing"}
    manifest["comparison"] = comparison["name"]
    manifest["files"] = [listed(data, "comparison.json") if one["path"] == "comparison.json" else one for one in manifest["files"]]
    (second / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    world = worlds(runner=False)
    job, line = opened(world, zipped(folder, tmp_path / "poisson-result.zip"))
    assert job["status"] == "done", line
    first = plain(world.api.get(f"/comparisons/{q(key_of(done))}").must_be(200))
    billing = plain(world.api.get(f"/comparisons/{q(comparison['id'])}").must_be(200))
    assert named_as_its_manifest(first, done) and (billing["name"], billing["id"]) == (comparison["name"], comparison["id"])
    assert sorted(one["id"] for one in job["result"]["comparisons"]) == sorted([key_of(done), comparison["id"]])
    assert len(imports(world)) == 2


# ---------------------------------------------------------------- PR.71

def crafted(folder: Path, dest: Path, edit: Callable[[dict, Files], Any] | None = None, *, raw: Callable[[zipfile.ZipFile], None] | None = None) -> Path:
    """A result file made from a good one: `edit` changes the manifest and the files before they
    are zipped under the system's folder; `raw` adds entries to the zip itself."""
    system = folder / "cs-agents"
    files: Files = {p.relative_to(system).as_posix(): p.read_bytes() for p in sorted(system.rglob("*")) if p.is_file()}
    manifest = json.loads(files.pop("manifest.json"))
    if edit:
        edit(manifest, files)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("cs-agents/manifest.json", json.dumps(manifest))
        for rel, data in files.items():
            z.writestr(f"cs-agents/{rel}", data)
        if raw:
            raw(z)
    return dest


def listed(data: bytes, path: str) -> dict[str, Any]:
    return {"path": path, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}


def link(z: zipfile.ZipFile) -> None:
    info = zipfile.ZipInfo("cs-agents/where.json.link")
    info.create_system = 3
    info.external_attr = (stat.S_IFLNK | 0o777) << 16
    z.writestr(info, "/etc/hosts")


def many(manifest: dict, files: Files) -> None:
    for i in range(10_001):
        files[f"pad/{i}.txt"] = b"x"
    one = listed(b"x", "")
    manifest["files"] += [{**one, "path": f"pad/{i}.txt"} for i in range(10_001)]


def heavy(dest: Path) -> Callable[[dict, Files], None]:
    def edit(manifest: dict, files: Files) -> None:
        size, digest, chunk = 257 * 1024 * 1024, hashlib.sha256(), b"\0" * (1024 * 1024)
        for _ in range(257):
            digest.update(chunk)
        manifest["files"].append({"path": "rows/heavy.jsonl", "sha256": digest.hexdigest(), "bytes": size})

    return edit


def heavy_raw(z: zipfile.ZipFile) -> None:
    with z.open(zipfile.ZipInfo("cs-agents/rows/heavy.jsonl"), "w", force_zip64=True) as out:
        chunk = b"\0" * (1024 * 1024)
        for _ in range(257):
            out.write(chunk)


def retitle(key: str, value: Any) -> Callable[[dict, Files], None]:
    return lambda manifest, files: manifest.__setitem__(key, value)


def spoil(path: str) -> Callable[[dict, Files], None]:
    """One digit of the file changed for another: the same size, still JSON, another digest."""
    def edit(manifest: dict, files: Files) -> None:
        data = bytearray(files[path])
        at = next(i for i, byte in enumerate(data) if 48 <= byte <= 57)
        data[at] = 48 + (data[at] - 48 + 1) % 10
        files[path] = bytes(data)

    return edit


def longer(path: str) -> Callable[[dict, Files], None]:
    return lambda manifest, files: files.__setitem__(path, files[path] + b" ")


BAD: dict[str, tuple[str, Callable[[Path], dict[str, Any]]]] = {
    "a newer schema major": ("newer", lambda d: dict(edit=retitle("schema", "poisson.result_file/2"))),
    "a schema id it does not know": ("newer", lambda d: dict(edit=retitle("schema", "poisson.other_file/1"))),
    "no schema": ("newer", lambda d: dict(edit=lambda m, f: m.pop("schema"))),
    "a listed path that is absolute": ("outside", lambda d: dict(edit=lambda m, f: m["files"].append(listed(b"x", "/tmp/planted-absolute.txt")))),
    "an entry that is absolute": ("outside", lambda d: dict(raw=lambda z: z.writestr("/planted-absolute.txt", "x"))),
    "a listed path that climbs out": ("outside", lambda d: dict(edit=lambda m, f: (f.__setitem__("../PLANTED-ESCAPE.txt", b"escaped"),
                                                                                    m["files"].append(listed(b"escaped", "../PLANTED-ESCAPE.txt"))))),
    "an entry that climbs out": ("outside", lambda d: dict(raw=lambda z: z.writestr("cs-agents/../../PLANTED-ESCAPE.txt", "escaped"))),
    "an entry that is a link": ("outside", lambda d: dict(raw=link)),
    "a file the manifest does not list": ("mismatch", lambda d: dict(edit=lambda m, f: f.__setitem__("extra.json", b"{}"))),
    "a listed file that is missing": ("mismatch", lambda d: dict(edit=lambda m, f: f.pop("check.json"))),
    "a digest that differs": ("mismatch", lambda d: dict(edit=spoil("comparison.json"))),
    "a digest that differs in a row file": ("mismatch", lambda d: dict(edit=spoil("pairs.jsonl"))),
    "a size that differs": ("mismatch", lambda d: dict(edit=longer("summary.md"))),
    "more than 10,000 entries": ("too_large", lambda d: dict(edit=many)),
    "more than 256 MB unpacked": ("too_large", lambda d: dict(edit=heavy(d), raw=heavy_raw)),
}


@pytest.mark.parametrize("what", sorted(BAD))
def test_pr_71_it_refuses_with_its_fixed_line_a_failed_job_and_no_record(scene: s.Scene, worlds: Any, tmp_path: Path, what: str) -> None:
    kind, how = BAD[what]
    folder, done = result_of(scene)
    file = crafted(folder, tmp_path / "bad" / "poisson-result.zip", **how(tmp_path))
    world = worlds(runner=False)
    job, line = opened(world, file)
    assert job["status"] == "failed", f"{what}: the job ended {job['status']}"
    assert line == t.READER[kind], f"{what}: {line!r}"
    assert imports(world) == [], f"{what}: a record was made"
    assert world.api.get(f"/comparisons/{q(key_of(done))}").status == 404
    escaped = [p for p in tmp_path.rglob("PLANTED-ESCAPE.txt")] + [p for p in tmp_path.rglob("planted-absolute.txt")]
    assert escaped == [] and not Path("/tmp/planted-absolute.txt").exists(), f"{what}: the reader wrote outside the file: {escaped}"


def test_pr_71_a_good_file_beside_them_is_opened(scene: s.Scene, worlds: Any, tmp_path: Path) -> None:
    """The crafting itself spoils nothing: the same file, unchanged, is read."""
    folder, _ = result_of(scene)
    world = worlds(runner=False)
    job, line = opened(world, crafted(folder, tmp_path / "good" / "poisson-result.zip"))
    assert job["status"] == "done", line


def test_pr_71_a_file_that_is_no_zip_is_refused_and_nothing_is_run(worlds: Any, tmp_path: Path) -> None:
    world = worlds(runner=False)
    file = tmp_path / "poisson-result.zip"
    file.write_bytes(b"#!/bin/sh\ntouch " + str(tmp_path / "PLANTED-RAN").encode() + b"\n")
    file.chmod(0o755)
    job, _ = opened(world, file)
    assert job["status"] == "failed" and imports(world) == [] and not (tmp_path / "PLANTED-RAN").exists()


# ---------------------------------------------------------------- PR.72

@pytest.fixture
def imported(scene: s.Scene, worlds: Any, tmp_path: Path) -> tuple[Any, s.Scene, s.Done, dict]:
    """A developer's machine, with the fixture's own system and its changes, that has opened a
    check's result file. Without the modules under test nothing is made: the test's own call
    fails first."""
    if scene is None:
        return None  # type: ignore[return-value]
    folder, done = result_of(scene)
    world = worlds(runner=False)
    before = {"systems": world.api.items("/systems"), "changes": [c["name"] for c in world.api.items(f"/systems/{q(world.system)}/comparisons")],
              "runs": [r["name"] for r in world.api.items(f"/systems/{q(world.system)}/runs")],
              "map": world.api.get(f"/systems/{q(world.system)}/map").must_be(200).json}
    job, line = opened(world, zipped(folder, tmp_path / "poisson-result.zip"))
    assert job["status"] == "done", line
    return world, scene, done, before


def test_pr_72_the_comparison_is_served_with_the_files_verdict_counts_and_limit(imported: Any) -> None:
    """The imported comparison is served with the file's verdict, sentence, Prove document,
    not-run scenarios, status line and limit.

    The import is named as its manifest names it (OT114) and reached by its comparison's id,
    which cannot be this machine's."""
    world, scene, done, _ = imported
    served = plain(world.api.get(f"/comparisons/{q(key_of(done))}").must_be(200))
    assert named_as_its_manifest(served, done)
    filed = json.loads(done.files()["comparison.json"])
    assert served["verdict"] == "worse" == filed["verdict"] and served["sentence"] == filed["sentence"]
    assert served["prove"] == filed["prove"], "Prove's document is not the file's"
    assert served["tested"]["not_run"] == filed["tested"]["not_run"]
    assert words().status_line(served) == done.manifest()["status"]["description"]
    assert words().limit_sentence(served["prove"]["by_event"]["resolved"]["max_mde_unchanged"]) == \
        words().limit_sentence(filed["prove"]["by_event"]["resolved"]["max_mde_unchanged"])


def test_pr_72_started_is_null_and_imported_says_where_it_came_from(imported: Any, tmp_path: Path) -> None:
    """`started` is null and `imported` carries the opened file's digest, when, the pull request
    and who started it; the record is kept under the manifest's digest.

    The import is named as its manifest names it (OT114) and reached by its comparison's id,
    which cannot be this machine's;
    `imported.sha256` is the opened file's digest (contract 1.2), and the folder under `imports/`
    is the manifest's."""
    world, scene, done, _ = imported
    served = plain(world.api.get(f"/comparisons/{q(key_of(done))}").must_be(200))
    assert served["started"] is None
    held = served["imported"]
    assert sorted(held) == ["at", "pr", "sha256", "started_by"]
    opened_file = tmp_path / "poisson-result.zip"
    assert held["sha256"] == digest(opened_file.read_bytes())
    assert held["started_by"] == "action" and held["pr"] == done.manifest()["pr"]
    assert imports(world) == [manifest_digest(opened_file)]
    for side in ("before", "after"):
        run = world.api.get(f"/runs/{q(served['runs'][side]['id'])}").must_be(200).json
        assert run["started"] is None and run["imported"] == held


def test_pr_72_it_is_absent_from_this_machines_own_lists(imported: Any) -> None:
    """The import is in no list of this machine's, moves no map, no system and no baseline.

    The import is named as its manifest names it (OT114) and reached by its comparison's id,
    which cannot be this machine's."""
    world, scene, done, before = imported
    served = plain(world.api.get(f"/comparisons/{q(key_of(done))}").must_be(200))
    name = served["id"]
    assert [c["name"] for c in world.api.items(f"/systems/{q(world.system)}/comparisons")] == before["changes"]
    assert [r["name"] for r in world.api.items(f"/systems/{q(world.system)}/runs")] == before["runs"]
    after_map = world.api.get(f"/systems/{q(world.system)}/map").must_be(200).json
    assert after_map == before["map"] and name not in json.dumps(after_map)
    assert world.api.items("/systems") == before["systems"], "a system's state moved"
    assert served["runs"]["after"]["id"] not in [r["id"] for r in world.api.items(f"/systems/{q(world.system)}/runs")]
    assert world.api.get(f"/systems/{q(world.system)}/baseline").must_be(200).json["run"]["id"] != served["runs"]["before"]["id"]


def test_pr_72_the_same_file_opened_twice_is_one_record(imported: Any, tmp_path: Path) -> None:
    """The same result opened again, in another layout, makes no second record.

    The import is named as its manifest names it (OT114) and reached by its comparison's id,
    which cannot be this machine's."""
    world, scene, done, _ = imported
    first = plain(world.api.get(f"/comparisons/{q(key_of(done))}").must_be(200))
    job, line = opened(world, zipped(done.result, tmp_path / "again" / "poisson-result.zip", layout="nested"))
    assert job["status"] == "done", line
    assert len(imports(world)) == 1
    again = plain(world.api.get(f"/comparisons/{q(key_of(done))}").must_be(200))
    assert again["id"] == first["id"] and again["imported"]["sha256"] == first["imported"]["sha256"]


def test_pr_72_with_no_text_in_the_file_the_content_is_not_found(imported: Any) -> None:
    """With no text in the file, O40 answers not_found, content_not_in_file.

    The import is named as its manifest names it (OT114) and reached by its comparison's id,
    which cannot be this machine's."""
    world, scene, done, _ = imported
    served = plain(world.api.get(f"/comparisons/{q(key_of(done))}").must_be(200))
    run = served["runs"]["after"]["id"]
    rows = world.api.items(f"/runs/{q(run)}/rows")
    assert len(rows) == 9
    reply = world.api.get(f"/runs/{q(run)}/rows/{q(rows[0]['id'])}/content", headers={"X-Poisson-Content": "yes"})
    assert reply.status == 404 and (reply.json["error"], reply.json["reason"]) == ("not_found", "content_not_in_file")


def test_pr_72_the_rest_is_served_from_the_files_bytes(imported: Any) -> None:
    """O35, O44, O37 and O38 serve the file's own check, pairs, where and rows.

    The import is named as its manifest names it (OT114) and reached by its comparison's id,
    which cannot be this machine's."""
    world, scene, done, _ = imported
    files = done.files()
    name = key_of(done)
    served = plain(world.api.get(f"/comparisons/{q(name)}").must_be(200))
    check = plain(world.api.get(f"/comparisons/{q(name)}/check").must_be(200))
    assert check["check"] == json.loads(files["check.json"])["check"] and check["check"]["passed"] is False
    pairs = world.api.items(f"/comparisons/{q(name)}/rows")
    assert len(pairs) == 9 and all(pair["before"] and pair["after"] for pair in pairs)
    where = plain(world.api.get(f"/comparisons/{q(name)}/where").must_be(200))
    assert where["compare"] == json.loads(files["where.json"])["compare"]
    broke = [json.loads(line) for line in files["rows/after.jsonl"].decode().splitlines() if json.loads(line)["outcome"] != "resolved"]
    row = world.api.get(f"/runs/{q(served['runs']['after']['id'])}/rows/{q(broke[0]['id'])}").must_be(200).json
    assert row["spans"] and row["outcome"] == broke[0]["outcome"]
    assert world.api.get(f"/runs/{q(served['runs']['after']['id'])}/where").status in (200, 404)


def test_pr_72_it_is_served_with_no_system_of_that_name_on_the_machine(scene: s.Scene, worlds: Any, tmp_path: Path) -> None:
    """A machine with no system registered serves the import and registers none.

    The import is named as its manifest names it (OT114) and reached by its comparison's id,
    which cannot be this machine's."""
    folder, done = result_of(scene)
    world = worlds(runner=False, register=False)
    assert world.api.items("/systems") == []
    job, line = opened(world, zipped(folder, tmp_path / "poisson-result.zip"))
    assert job["status"] == "done", line
    served = plain(world.api.get(f"/comparisons/{q(key_of(done))}").must_be(200))
    assert named_as_its_manifest(served, done)
    assert served["verdict"] == "worse" and words().status_line(served) == done.manifest()["status"]["description"]
    assert world.api.items("/systems") == [], "opening a file registered a system"


def test_pr_72_the_ten_newest_imports_are_kept(scene: s.Scene, worlds: Any, tmp_path: Path) -> None:
    """Eleven results opened one after another (pull requests 1 to 11): the ten newest are kept,
    the oldest is removed.

    Named as its manifest names it (OT114), the eleven imports share one comparison, so which are
    kept is read from the folders under `imports/` (each the manifest's digest) and from the pull
    request the served one names. The imports are opened a second apart on the server's clock, as
    an import's `at` is told to the second and two in the same second are the same age."""
    folder, done = result_of(scene)
    world = worlds(runner=False)
    kept: dict[int, str] = {}
    for number in range(1, 12):
        def renumber(manifest: dict, files: Files, number: int = number) -> None:
            manifest["pr"]["number"] = number

        file = crafted(folder, tmp_path / f"n{number}" / "poisson-result.zip", renumber)
        kept[number] = manifest_digest(file)
        job, line = opened(world, file)
        assert job["status"] == "done", line
        world.backend.advance(1)
    assert len(imports(world)) == 10
    assert kept[1] not in imports(world), "the oldest import was kept past ten"
    assert imports(world) == sorted(kept[n] for n in range(2, 12))
    served = plain(world.api.get(f"/comparisons/{q(key_of(done))}").must_be(200))
    assert served["imported"]["pr"]["number"] in range(2, 12)


def test_pr_72_a_file_with_text_serves_its_text(scenes: Any, worlds: Any, tmp_path: Path) -> None:
    """A file made with text on serves its text, marked untrusted.

    The import is named as its manifest names it (OT114) and reached by its comparison's id,
    which cannot be this machine's."""
    scene = scenes(workflow=s.workflow_text(text="yes"))
    scene.backend.text = True
    folder, done = result_of(scene)
    assert done.manifest()["text"] is True
    world = worlds(runner=False)
    job, line = opened(world, zipped(folder, tmp_path / "poisson-result.zip"))
    assert job["status"] == "done", line
    served = plain(world.api.get(f"/comparisons/{q(key_of(done))}").must_be(200))
    held = sorted(name.removeprefix("content/").removesuffix(".json") for name in done.files() if name.startswith("content/"))
    run = served["runs"]["after"]["id"]
    ids = {r["id"] for r in world.api.items(f"/runs/{q(run)}/rows")}
    row = next(one for one in held if one in ids)
    reply = world.api.get(f"/runs/{q(run)}/rows/{q(row)}/content", headers={"X-Poisson-Content": "yes"}).must_be(200).json
    assert b.MARK_PROMPT in json.dumps(reply) and all(item["content"]["untrusted"] is True for item in reply["items"])
