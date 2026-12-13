"""M.32 to M.40: "Where it changes", and what is not shown.

In a browser engine, against the stand-in API.
"""

from __future__ import annotations

import copy
import re
import urllib.parse

import pytest

import f13_standin as W
from f13_page import NO_COMMITS, NO_SUCH_PART, NOT_A_VERDICT, WINDOW, not_on_map_sentence, words
from f13_standin import unmatched

pytestmark = pytest.mark.page

PRICING = "service:pricing"
TEXT_FILES = (".html", ".js", ".mjs", ".css", ".json", ".svg", ".txt", ".map")


def counted(world: dict) -> dict[str, dict]:
    return {i: f["commits"] for i, f in world["facts"].items() if f["commits"] and f["commits"]["count"] > 0}


def table_order(world: dict) -> list[str]:
    """Most commits first, ties by `last_at` newest first."""
    have = counted(world)
    newest_first = sorted(have, key=lambda i: have[i]["last_at"], reverse=True)
    return sorted(newest_first, key=lambda i: -have[i]["count"])


def null_parts(world: dict) -> list[str]:
    return [n["id"] for n in W.parts(world) if world["facts"][n["id"]]["commits"] is None]


# ---------------------------------------------------------------- M.32


def test_m_32_the_view_puts_view_changes_in_the_address_and_a_reload_shows_it(standin, mp, new_page):
    mp.open()
    assert "view" not in mp.query and mp.commit_marks() == {} and not mp.has_table()
    mp.view("Where it changes")
    assert mp.query.get("view") == ["changes"]
    marks = mp.commit_marks()
    mp.reload()
    assert mp.commit_marks() == marks and mp.has_table()
    assert new_page().open(view="changes").commit_marks() == marks
    mp.view("Structure")
    assert mp.query.get("view") in (None, ["structure"]) and mp.commit_marks() == {} and not mp.has_table()


def test_m_32_bars_and_pills_are_on_exactly_the_parts_with_a_commit_count_above_zero(standin, mp, new_page):
    mp.open(view="changes")
    want = counted(standin.world)
    assert set(want) == {"agent:cs-agents", "service:pricing", "tool:quote_refund", "tool:faq_lookup_tool", "tool:issue_compensation"}
    marks = mp.commit_marks()
    assert set(marks) == set(want), "a bar or pill on a part with 0 or null, or missing from one with commits"
    top = max(c["count"] for c in want.values())
    for node_id, c in want.items():
        assert set(marks[node_id]) == {"bar", "pill"}, node_id
        assert marks[node_id]["pill"]["text"] == str(c["count"])
        for kind in ("bar", "pill"):
            assert abs(float(marks[node_id][kind]["strength"]) - c["count"] / top) < 0.011, (node_id, kind)
    # It follows the field: another highest count rescales every one.
    standin.world["facts"]["tool:get_trip_details"]["commits"] = W.commits(12, "2026-11-14T09:00:00Z")
    standin.world["facts"]["tool:faq_lookup_tool"]["commits"] = W.commits(0, None)
    marks = new_page().open(view="changes").commit_marks()
    assert "tool:get_trip_details" in marks and "tool:faq_lookup_tool" not in marks
    assert abs(float(marks["agent:cs-agents"]["bar"]["strength"]) - 0.5) < 0.011


def test_m_32_selecting_a_part_in_this_view_opens_the_same_sheet(standin, mp):
    mp.open(view="changes")
    mp.click_part(PRICING)
    assert mp.query.get("view") == ["changes"] and mp.query.get("part") == [PRICING]
    assert len(standin.got("O19")) == 1
    assert "Changes here, measured on this machine" in mp.line("changes-here") and mp.line("reaches").startswith("Reaches")


# ---------------------------------------------------------------- M.33


def test_m_33_the_table_lists_those_parts_most_commits_first_ties_by_last_at(standin, mp):
    # The two parts tied at 3 commits: the one later in the map is the one that changed last.
    facts = standin.world["facts"]
    facts["service:pricing"]["commits"] = W.commits(3, "2026-11-05T09:00:00Z")
    facts["tool:quote_refund"]["commits"] = W.commits(3, "2026-11-12T09:00:00Z")
    mp.open(view="changes")
    rows = mp.table_rows()
    order = ["agent:cs-agents", "tool:quote_refund", "service:pricing", "tool:issue_compensation", "tool:faq_lookup_tool"]
    assert table_order(standin.world) == order
    assert [r["id"] for r in rows] == order
    facts = standin.world["facts"]
    for row in rows:
        c = facts[row["id"]]["commits"]
        text = words(row["text"])
        assert standin._name(row["id"]) in text
        assert str(c["count"]) in re.findall(r"\d+", text)
        stamps = mp.page.eval_on_selector_all(f'[data-changes-table] [data-row="{row["id"]}"] time',
                                              "els => els.map(e => e.getAttribute('datetime'))")
        assert stamps == [c["last_at"]], f"{row['id']} does not say when it last changed"
        chips = [int(p.rsplit("/", 1)[1]) for p in row["links"] if re.fullmatch(rf"/{standin.fx.system}/changes/\d+", p)]
        want = [int(ch["name"].rsplit("-", 1)[1]) for ch in facts[row["id"]]["changes"]]
        assert chips == want, row["id"]
        for ch in facts[row["id"]]["changes"]:
            if ch["verdict"]:
                assert ch["verdict"] in text.lower()
        if not want:
            assert re.search(r"\bnone\b", text.lower()), f"{row['id']} has no change and does not say none"
    # A row's part is a part chip: it links to the part on the map.
    for row in rows:
        target = f"/{standin.fx.system}/map"
        assert target in row["links"], f"{row['id']}'s part is not a chip linking to the map"


def test_m_33_the_table_lists_every_part_with_a_count_with_no_cut(standin, mp):
    for i in range(14):
        W.with_node(standin.world, f"service:extra-{i}", "service", f"extra-{i}")
        standin.world["facts"][f"service:extra-{i}"]["commits"] = W.commits(i + 1, f"2026-11-{i + 1:02d}T09:00:00Z")
    mp.open(view="changes")
    assert [r["id"] for r in mp.table_rows()] == table_order(standin.world) and len(mp.table_rows()) == 19


# ---------------------------------------------------------------- M.34 to M.36


def test_m_34_the_two_lines_are_shown_whenever_the_view_is(standin, mp, new_page):
    mp.open()
    assert not mp.says(NOT_A_VERDICT) and not mp.says(WINDOW)
    mp.view("Where it changes")
    assert mp.says(NOT_A_VERDICT) and mp.says(WINDOW)
    standin.no_commits()
    quiet = new_page().open(view="changes")
    assert quiet.says(NOT_A_VERDICT) and quiet.says(WINDOW)
    standin.not_git()
    bare = new_page().open(view="changes")
    assert bare.says(NOT_A_VERDICT) and bare.says(WINDOW)


def test_m_34_the_not_a_verdict_line_is_under_the_table(standin, mp):
    mp.open(view="changes")
    table = mp.page.locator("[data-changes-table]").bounding_box()
    line = mp.page.get_by_text(NOT_A_VERDICT).first.bounding_box()
    assert line["y"] >= table["y"] + table["height"] - 1


def test_m_35_parts_with_null_commits_are_counted_in_one_line_and_are_in_no_row(standin, mp, new_page):
    mp.open(view="changes")
    nulls = null_parts(standin.world)
    assert sorted(nulls) == ["model:agent-model", "model:customer-model", "service:booking"]
    assert mp.says("3 parts are not in this checkout's repo or declare no file, so their commits are not counted.")
    rows = {r["id"] for r in mp.table_rows()}
    assert not rows & set(nulls)
    assert "tool:get_trip_details" not in rows, "a part with a count of 0 has a row"
    # A null is not folded into zero: the line counts nulls alone.
    standin.world["facts"]["service:booking"]["commits"] = W.commits(0, None)
    assert new_page().open(view="changes").says("2 parts are not in this checkout's repo or declare no file, so their commits are not counted.")


def test_m_35_not_a_git_checkout_the_view_says_so_and_shows_no_table_and_no_bars(standin, mp):
    standin.not_git()
    mp.open(view="changes")
    assert not mp.has_table() and mp.commit_marks() == {}
    assert re.search(r"not a git checkout", mp.text(), re.I)
    assert not mp.says(NO_COMMITS), "not a git checkout is said as no commits"
    assert len(mp.parts()) == len(W.parts(standin.world)), "the map is not shown"


def test_m_35_every_part_null_in_a_git_checkout_is_not_called_not_a_git_checkout(standin, mp):
    # O18's `checkout.git` says which it is: here no part declares a file.
    for entry in standin.world["facts"].values():
        entry["commits"] = None
    mp.open(view="changes")
    assert not re.search(r"not a git checkout", mp.text(), re.I)
    assert mp.says("9 parts are not in this checkout's repo or declare no file, so their commits are not counted.")
    assert not mp.says(NO_COMMITS), "not counted is said as no commits: a null is folded into zero"
    assert not mp.has_table() or mp.table_rows() == []


def test_m_36_with_counts_all_zero_the_view_says_no_commits_touched_a_parts_files(standin, mp):
    standin.no_commits()
    mp.open(view="changes")
    assert mp.says(NO_COMMITS)
    assert mp.commit_marks() == {} and mp.table_rows() == []
    assert not re.search(r"not a git checkout", mp.text(), re.I)
    assert len(mp.parts()) == len(W.parts(standin.world))


def test_m_36_with_one_commit_the_line_is_gone(standin, mp):
    standin.no_commits()
    standin.world["facts"][PRICING]["commits"] = W.commits(1, "2026-11-12T09:00:00Z")
    mp.open(view="changes")
    assert not mp.says(NO_COMMITS) and [r["id"] for r in mp.table_rows()] == [PRICING]


# ---------------------------------------------------------------- M.37


PAID_ON_THE_PAGE = (r"cloud feature", r"poisson login", r"across machines", r"every machine", r"other machines", r"beyond this machine",
                    r"pull requests?", r"\b90 days\b", r"longer than 30 days", r"over 30 days and longer", r"past failures",
                    r"\bhistory\b", r"sign in", r"upgrade")
PAID_IN_A_FILE = (r"node_history", r"/nodes/[^\"'`\s]*/history", r"past failures", r"failures placed", r"part'?s history",
                  r"history (of|for|per) (this|a|each|the) part", r"history beyond this machine", r"\b90 days\b", r"across machines",
                  r"(this|a|each|the) part[^.\n]{0,60}(every|other) machines?", r"(every|other) machines?[^.\n]{0,60}(this|a|each|the) part")


def walk_the_page(standin, mp) -> list[str]:
    """Every state of the map a person reaches by hand, and every word met on the way."""
    said = []
    mp.open()
    said.append(mp.everything())
    for node in W.parts(standin.world):
        mp.click_part(node["id"])
        said.append(mp.everything())
    mp.control("Clear").click()
    mp.click_scenario("refund_request")
    said.append(mp.everything())
    mp.view("Where it changes")
    said.append(mp.everything())
    mp.click_part(PRICING)
    said.append(mp.everything())
    return said


def test_m_37_the_page_has_no_paid_line_and_sends_no_request_to_c6s_path(standin, mp):
    for text in walk_the_page(standin, mp):
        for pattern in PAID_ON_THE_PAGE:
            assert not re.search(pattern, text, re.I), f"the map says {pattern!r}"
    # However it is worded: the map's own region never names Poisson Cloud, and the sheet ends with the command it ran.
    assert "poisson cloud" not in words(mp.page.get_by_role("main").inner_text()).lower()
    assert mp.line_order()[-1] == "ran", "a row follows the command it ran: the paid line's place"
    assert standin.got("C6") == []
    assert not [s for s in standin.requests if re.search(r"/nodes/[^/]+/history", s.path)]
    assert not [s for s in standin.requests if s.call is not None and s.call.id.startswith("C")], "the map made a cloud call"
    assert not [u for u in mp.asked() if "/history" in urllib.parse.urlsplit(u).path]
    assert not [s for s in standin.requests if s.status == 402]


def test_m_37_no_served_file_holds_a_sentence_naming_a_parts_history_beyond_this_machine(standin):
    folder = W.dashboard_folder()
    files = [p for p in folder.rglob("*") if p.is_file() and p.suffix.lower() in TEXT_FILES]
    assert any(p.name == "index.html" for p in files)
    for file in files:
        text = file.read_text(encoding="utf-8", errors="replace")
        for pattern in PAID_IN_A_FILE:
            found = re.search(pattern, text, re.I)
            assert not found, f"{file.relative_to(folder)} holds {found.group(0)!r}"


def test_m_37_the_served_files_are_the_packages_own(standin, mp):
    # Every file the page loaded came from the folder the scan above reads.
    mp.open()
    folder = W.dashboard_folder()
    served = [p for p in standin.files if p.startswith("/_dashboard/")]
    assert served, "the page loads no script or style from /_dashboard/"
    for path in served:
        assert (folder / path.removeprefix("/_dashboard/")).is_file(), f"{path} is not a file of the package"


# ---------------------------------------------------------------- M.38


def test_m_38_the_page_names_no_comparison_outside_the_ten_newest_and_counts_no_older_ones(standin, mp):
    listed = [c["name"] for c in standin.fx.comparisons_newest_first[:10]]
    older = [c for c in standin.fx.comparisons_newest_first[10:]]
    assert len(standin.fx.comparisons) == 12 and [c["name"] for c in older] == ["cs-agents-compare-2", "cs-agents-compare-1"]
    # The fixture's baseline names all 12 (O31), and O32 says there is more on Poisson Cloud: the page uses neither.
    said = walk_the_page(standin, mp)
    hrefs = {link["href"] for link in mp.links()}
    for text in said:
        for c in older:
            n = c["name"].rsplit("-", 1)[1]
            assert not re.search(rf"compare-{n}\b", text), f"the map names {c['name']}"
            assert not re.search(rf"\b{re.escape(c['label'])}\b", text), f"the map names {c['label']!r}"
        assert not re.search(r"\b(2|two|12|twelve) (older|more|earlier|in all)\b|\b(12|twelve) changes\b", text, re.I), "a count of older changes is given"
        assert not re.search(r"\b\d+ (older|earlier)\b|\bolder changes?\b|\bmore changes?\b|\bshow (all|more)\b", text, re.I)
        assert not re.search(r"\b(12|twelve|2|two) (comparisons?|changes?) (have been |were |are )?(measured|not shown|hidden|left out)", text, re.I)
        assert not re.search(r"\b(12|twelve) comparisons?\b", text, re.I), "the number of comparisons there have been is given"
    assert not {h for h in hrefs if re.fullmatch(rf"/{standin.fx.system}/changes/(1|2)", h.split("?")[0])}
    shown = {i for row in standin.world["facts"].values() for i in [c["name"] for c in row["changes"]]}
    assert shown <= set(listed)


# ---------------------------------------------------------------- M.39


def banner(mp) -> str:
    found = mp.page.locator("[data-not-on-map]")
    return words(found.first.inner_text()) if found.count() else ""


def test_m_39_a_changed_file_that_matches_no_part_shows_the_sentence_with_the_count_and_open_setup(standin, mp):
    standin.world["downstream"] = unmatched(2)
    files = ["billing/charge.py", "billing/refund.py"]
    mp.open(files=files)
    sent = [s.json for s in standin.got("O19")]
    assert len(sent) == 1 and sent[0]["ask"] == "files" and sent[0]["files"] == files
    assert not_on_map_sentence(2) in banner(mp)
    link = mp.page.locator("[data-not-on-map]").get_by_role("link", name=re.compile(r"^\s*Open Setup\s*$"))
    assert urllib.parse.urlsplit(link.get_attribute("href")).path == f"/{standin.fx.system}/setup"
    box, drawing = mp.page.locator("[data-not-on-map]").bounding_box(), mp.page.locator("[data-map]").bounding_box()
    assert box["y"] + box["height"] <= drawing["y"] + 1, "the line is not above the map"


def test_m_39_no_part_is_named_for_the_file(standin, mp):
    standin.world["downstream"] = unmatched(2)
    mp.open(files=["billing/charge.py", "billing/refund.py"])
    said = banner(mp).lower()
    # What the line shows, and every title and label on it and inside it.
    said += " " + mp.page.eval_on_selector("[data-not-on-map]", """e => [e, ...e.querySelectorAll('*')].flatMap(x => [...x.attributes]
        .filter(a => a.name !== 'href' && a.name !== 'class' && !a.name.startsWith('data-')).map(a => a.value)).join(' ')""").lower()
    for node in W.parts(standin.world):
        assert node["name"].lower() not in said, f"the line names the part {node['name']}"
    everything = mp.everything().lower()
    assert "nearest" not in everything and "closest" not in everything and "did you mean" not in everything and "similar" not in everything
    assert all(p["selected"] != "true" and p["lit"] is None for p in mp.parts()), "a part was picked for the file"
    assert not mp.sheet_open()


def test_m_39_one_file_is_said_in_the_singular_and_none_is_not_said(standin, mp, new_page):
    standin.world["downstream"] = unmatched(1)
    mp.open(files=["billing/charge.py"])
    assert not_on_map_sentence(1) in banner(mp)
    # The count is the answer's, not the number of files asked about.
    standin.world["downstream"] = unmatched(2)
    three = new_page().open(files=["billing/charge.py", "billing/refund.py", "python-backend/airline/tools.py"])
    assert not_on_map_sentence(2) in banner(three) and "3 changed files" not in three.text()
    standin.world["downstream"] = unmatched(0)
    none = new_page().open(files=["python-backend/airline/tools.py"])
    assert banner(none) == "" and "not on the map" not in none.text().lower()


def test_m_39_with_no_files_in_the_address_no_o19_is_sent_and_the_line_is_not_shown(standin, mp):
    standin.world["downstream"] = unmatched(2)
    mp.open()
    assert standin.got("O19") == [] and banner(mp) == ""


# ---------------------------------------------------------------- M.40


def test_m_40_an_address_naming_a_part_that_is_not_on_the_map_shows_the_map_and_the_one_line(standin, mp):
    mp.open(part="service:not-a-part")
    assert mp.says(NO_SUCH_PART)
    assert standin.got("O19") == [], "O19 was asked about a part the map does not hold"
    assert sorted(p["id"] for p in mp.parts()) == sorted(n["id"] for n in W.parts(standin.world))
    assert all(p["selected"] != "true" and p["lit"] is None for p in mp.parts())
    # No action: nothing to plan from.
    assert not mp.has_control("Plan a run from here") and not mp.has_control("Run a baseline first")
    assert standin.got("O20") == []


def test_m_40_a_parts_name_is_not_its_id(standin, mp):
    # The address carries the part's id. A name that is not an id is not looked up as a nearest match.
    for not_an_id in ("pricin", "pricing", "quote_refund"):
        mp.open(part=not_an_id)
        assert mp.says(NO_SUCH_PART) and standin.got("O19") == [], not_an_id
        assert all(p["selected"] != "true" for p in mp.parts()), not_an_id


def test_m_40_the_line_goes_when_a_part_is_clicked(standin, mp):
    mp.open(part="service:not-a-part")
    mp.click_part(PRICING)
    assert not mp.says(NO_SUCH_PART) and mp.query.get("part") == [PRICING]
    assert len(standin.got("O19")) == 1
    assert copy.deepcopy(standin.got("O19")[0].json)["node"] == "pricing"
