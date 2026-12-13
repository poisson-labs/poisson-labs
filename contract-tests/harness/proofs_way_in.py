"""The planted checks of the client's way in (LOADER.md, "The client's way in").

Each row names a wrong behaviour of the throwaway backend's own way in (`proof_full:client_way_in`,
told by `PCT_PLANT`) and the loader check that fails it. With no plant every check passes.
"""

from __future__ import annotations

HANDS = "test_the_way_in_hands_over_what_the_clients_tests_use"
SERVED = "test_the_folder_loaded_is_the_one_served"
CAPS = "test_other_caps_are_other_folders"
KEPT = "test_nothing_is_kept_between_loads_and_the_folder_is_never_written"
PLANT = "test_plant_writes_one_ledger_line_for_the_gateway_run"
TIMED = "test_plant_is_timed_seconds_ago_and_advance_moves_the_clock"
RESTART = "test_restart_serves_the_same_data_at_the_same_address"
CLOSE = "test_close_stops_the_service_and_leaves_the_scratch_folder"
CHECKS = (HANDS, SERVED, CAPS, KEPT, PLANT, TIMED, RESTART, CLOSE)

#: (the plant, the check that fails it, the planted behaviour in words)
PROOFS = [
    ("way_in_no_plant", HANDS, "the object has the contract's five and `close`, and no `plant`"),
    ("way_in_ignores_the_settings", SERVED, "`change/settings.json` is not loaded: C21.7 answers settings never set"),
    ("way_in_ignores_the_clones", SERVED, "`change/clones.json` is not loaded: C21.7 answers no clone"),
    ("way_in_ignores_the_project_name", SERVED, "the project is registered as `cs-agents` whatever `repo/poisson.toml` names"),
    ("way_in_ignores_caps", CAPS, "`caps.toml` is not loaded: every folder has the same caps"),
    ("way_in_ignores_the_ledger", CAPS, "`ledger.jsonl` is not loaded: the tenant's left is its cap, whole"),
    ("way_in_keeps_between_loads", KEPT, "a line planted in one load is in the next load's ledger"),
    ("way_in_plant_into_the_folder", KEPT, "`plant` also writes its line into the fixture folder's `ledger.jsonl`"),
    ("way_in_plant_writes_nothing", PLANT, "`plant` writes no line"),
    ("way_in_plant_writes_twice", PLANT, "`plant` writes its line twice"),
    ("way_in_plant_at_the_clock", TIMED, "`plant` times its line at the clock, whatever `seconds_ago`"),
    ("way_in_clock_is_today", TIMED, "the clock starts at the machine's own time, not the client's instant"),
    ("way_in_restart_moves", RESTART, "`restart()` serves again at another port"),
    ("way_in_close_keeps_serving", CLOSE, "`close()` leaves the service listening"),
]
