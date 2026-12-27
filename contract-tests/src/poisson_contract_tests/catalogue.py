"""The 324 contract tests of contract 1.3, by name: 1.1 final's 222, the 50 that 1.2 adds, the four that
1.2.13 adds (OT125 to OT128), and the 48 more of 1.3: 40 new ones, and eight of group F split in two (an
`a` that runs on the calls 1.3 gives a shape, a `b` that waits for the rest).

One row per test: its id, its contract name, the parts of the contract it checks, and
the contract's own sentence of what it holds, word for word but for its references to other
parts, which the third column carries. Each part is named in plain words, one name per part,
listed in `PARTS`; a call or flag the row checks follows its part's name in parentheses. A row
1.2 amends keeps its sentence and adds "(amended at 1.2: …)", the contract's words for what it
now holds; one 1.3 restates says "(restated at 1.3: …)" the same way. `listed` is the part of the contract that lists the test. The plugin refuses to
collect a test whose function is not `test_<id>_<name>` for a row here, and the harness checks
every row has exactly one test.

A starred test needs more than one tenant or token.
"""

from __future__ import annotations

from dataclasses import dataclass


# The parts of the contract a row checks, or that lists it, by name, in the contract's order.
PARTS: tuple[str, ...] = (
    "schema first", "request headers", "two addresses", "the error document", "wire conventions",
    "idempotency keys", "success codes", "record ownership", "the token", "calls that need a token",
    "token scopes", "the MCP server's token", "the local server's token", "the runner client word",
    "paging", "the list document", "page size and cursor", "list order", "lists short on purpose",
    "long work as a job", "the job record", "the id form", "how ids are made", "names people type",
    "a name or an id in a path", "the contract document", "the version header",
    "unknown response fields", "unknown open-list words", "tool document schemas",
    "unknown request fields", "older and newer backends", "the open calls",
    "the downstream call's body", "what runs and comparisons carry", "the cloud calls",
    "screens and tools", "the full backend's own calls", "the 402 answer",
    "cloud feature sentences", "reserved cloud calls", "hosted plans on the local server",
    "showing a cloud feature", "local history", "the MCP server starts nothing",
    "starts refused to the MCP client", "a plan is never a start", "the cap holds",
    "keys stay with the user", "content on the home address", "no other content",
    "content to the cloud", "the two training switches", "training consent records",
    "the local server sends nothing", "sending only when on", "the result record allowlist",
    "storing a sent result", "send consent records", "keyed tool names",
    "the result upload's limits", "downstream receipts", "no cloud connection",
    "the dashboard's own origin", "loopback only", "the result record's fields",
    "Prove's page structure unread", "schema before trust", "three keys read from Prove",
    "the verdict words", "where Prove's documents go", "no number of the backend's own",
    "the smallest change Prove could catch", "what is read from Trace", "underscore keys",
    "per-step counts", "the downstream command", "where a system is registered",
    "who may call the runner", "runner calls on the local server",
    "the general rules for the runner", "project and change set and try",
    "the runner's idempotency key", "runner money strings", "nothing of the customer's system",
    "the runner's money rules", "the runner calls", "the runner outcome's keys",
    "the runner settings read", "what the control plane does", "the change runner's tests",
    "the open part's tests", "the local server's tests", "the full contract's tests",
    "the clients' tests", "the files the local server writes", "the order of checks",
    "leaving out the client headers", "idempotency keys across calls", "key reuse before trigger",
    "list items carry no schema", "scopes of the open calls", "job kinds",
    "the contract document in 1.2", "the open calls' keys in 1.2", "the plan in 1.2",
    "the new open calls", "the consent state", "a check run's result file", "audit rows",
    "the month's total", "the full backend's refusal sentences", "an unknown project",
    "creating calls need a key", "reason words in 1.2", "never spends in 1.2",
    "calls refused to the MCP client", "the GitHub action", "imported records",
    "the maker's name stays local", "step timings", "the hazard ratio worth catching",
    "no scenario filter", "the result file", "1.2's additions", "1.3's additions",
    "signing in", "session-only calls", "showing text from outside",
)


@dataclass(frozen=True)
class Entry:
    id: str
    name: str
    checks: str
    holds: str
    tenants: int = 1
    tokens: int = 1

    @property
    def group(self) -> str:
        return self.id[0]

    @property
    def number(self) -> int:
        return int(self.id[2:].rstrip("ab"))

    @property
    def listed(self) -> str:
        n = self.number
        if self.id.endswith("a") or (self.group == "O" and n >= 129) or (self.group == "F" and n >= 117) or (self.group, n) == ("L", 17) or (self.group == "K" and n >= 17):
            return "1.3's additions"
        if (self.group, n) in (("L", 16), ("K", 16)) or (self.group == "O" and n >= 93) or (self.group == "F" and n >= 101):
            return "1.2's additions"
        if self.group == "O":
            return "the open part's tests"
        if self.group == "L":
            return "the local server's tests"
        if self.group == "K":
            return "the clients' tests"
        if 16 <= n <= 46 or 80 <= n <= 93:
            return "the change runner's tests"
        if 47 <= n <= 75 or n in (94, 95, 97, 98, 99, 100):
            return "the full backend's own calls"
        return "the full contract's tests"

    @property
    def function(self) -> str:
        return f"test_{self.id}_{self.name}"

    @property
    def starred(self) -> bool:
        return self.tenants > 1 or self.tokens > 1


_ROWS = """
OT1|health_contract_and_format_need_no_token|request headers, calls that need a token|O1, O2 and O46 answer with no token; every other open call answers `no_token` (restated at 1.3: every other open call the backend serves; one it does not serve answers 404 first)
OT2|bad_token_refused|the error document, the token|a token that maps to no tenant answers `bad_token` on every call (restated at 1.3: every served call that takes a token, C1, C2 and C27 among them; not a call that takes none, nor one a signed-in member's session alone makes)
OT3|contract_document_lists_every_call|the contract document, 1.2's additions|`GET /contract` gives the version, every call of the call table with `served` and `max_bytes`, the feature words, the tool schema ids, and `limits` with `tenants` and `tokens` (amended at 1.2: also `tools_waiting`, and O47 to O67 and C24 among the calls; `contract` is `1.<n>`) (restated at 1.3: C25 to C41 are listed, and `limits` carries `checkout`)
OT4|every_body_has_schema_first|schema first|every JSON body, success or error, has `schema` as its first key; a call the call table names as answering another type answers that type, and its errors are the JSON error document
OT5|unknown_path_is_not_in_this_version|the error document|a path outside the call table answers 404 `not_in_this_version`
OT6|unknown_field_refused|the error document, unknown request fields|a body or query field the version does not know answers 400 `unknown_field` and changes nothing
OT7|error_document_shape|the error document|every error has the five keys and an `error` word from the closed list (restated at 1.3: the closed list of `error` words gains `too_many_tries`)
OT8|response_names_contract_version|the version header|every response carries `X-Poisson-Contract`; its sweep holds at least one answer for each call the backend serves that it can make (C2 with C1, C26 and C27 with C25), and no fixed number
OT9|every_record_carries_the_six_keys|record ownership|`id`, `name`, `tenant`, `install`, `by`, `created_at` on every record of every call (1.2.3: its comparison is planned after a baseline that ran the scenarios it covers) (restated at 1.3: `install` is an id or, on a record a session made, `null`)
OT10|tenant_is_the_tokens|record ownership|a request that names a tenant is refused; no record of another tenant is ever returned
OT11|whoami_names_tenant_and_scopes|the open calls (O3), token scopes|O3 gives the tenant, `by`, the scopes and the feature words (restated at 1.3: a member's token; a machine's is FT123's and a session's FT132's)
OT12|ids_match_the_pattern|the id form|every `id` is `<kind>_<26 characters>` of the stated alphabet (1.2.3: its comparison is planned after a baseline that ran the scenarios it covers) (restated at 1.3: 26 characters of the stated alphabet, or 32 lowercase hexadecimal digits)
OT13|ids_survive_a_restart|how ids are made|a run's and a comparison's id are the same after the backend restarts over the same files
OT14|name_and_id_fetch_the_same_record|a name or an id in a path|a record fetched by name equals the one fetched by id (restated at 1.3: not asked of C22.1's projects, which cannot be fetched alone until C22.2 is served)
OT15|every_list_pages_to_the_end|the list document, page size and cursor|for every list call: `limit` is honoured, following `next_cursor` reaches every record once, and the last page's is `null`
OT16|list_order_is_newest_first_and_stable|list order|order is `created_at` then `id`, the same on every walk (restated at 1.3: not asked of C22.1, which is in slug order)
OT17|limit_over_200_refused|page size and cursor|answered `bad_request`
OT18|bad_cursor_refused|page size and cursor|a cursor the backend did not give answers `bad_request`
OT19|plan_makes_no_job|a plan is never a start|after O20 and O23 the jobs list is unchanged
OT20|plan_names_how_to_approve|the open calls (O20), 1.2's additions|a plan carries `approve_with.command` as `poisson approve <its name>`, a URL, `expires_at` 24 hours on, the estimate, the cap, and Prove's `sweep` document unchanged (amended at 1.2: the plan's `estimate_usd` equals the `sweep` document's `cost.total_usd`)
OT21|mcp_client_cannot_start|starts refused to the MCP client, the MCP server's token|O24 with `X-Poisson-Client: mcp` and a valid token answers `not_allowed`, with a body that would fail to parse, and no job exists after
OT22|mcp_client_cannot_write_or_stop|starts refused to the MCP client, the MCP server's token, 1.2's additions|O12, O14, O15, O17, O28 and O42 each answer `not_allowed` for the `mcp` client and change nothing (amended at 1.2: the setup "as before" is the setup once O13 has been read; O8 is not among the calls refused) (1.2.3: its comparison is planned after a baseline that ran the scenarios it covers)
OT23|token_without_approve_cannot_start|token scopes, starts refused to the MCP client|a token lacking `approve` answers `not_allowed` on O24 and O28 whatever the client word (1.2.3: its comparison is planned after a baseline that ran the scenarios it covers)|1|2
OT24|expired_plan_refused|a plan is never a start|a plan past `expires_at` answers `refused` with `expired`
OT25|estimate_over_cap_refused|a plan is never a start|a plan whose estimate is over its cap answers `refused` with `over_cap`
OT26|not_ready_plan_refused|a plan is never a start, keys stay with the user|a plan missing a key answers `refused` with `not_ready` and names the variable, never its value
OT27|start_answers_at_once_with_a_job|long work as a job|O24 returns a job within one second and never waits for the run (1.2.3: its comparison is planned after a baseline that ran the scenarios it covers)
OT28|start_twice_is_one_job|idempotency keys|the same `Idempotency-Key` on O24 returns the same job
OT29|job_status_is_one_of_five|the job record|every status seen from start to end is in the closed list, and it ends in `done`, `stopped` or `failed`
OT30|done_job_names_its_record|the job record|a `done` compare job's `result` holds the comparison's kind, id, name, `verdict` and `sentence`, equal to O33's
OT31|cap_stops_the_job_with_no_verdict|the cap holds|a run that reaches its cap ends `stopped`, `stop_reason` `cap`, and its record's `verdict` is `null` (1.2.3: its comparison is planned after a baseline that ran the scenarios it covers)
OT32|stop_keeps_what_finished|the open calls (O28), the job record|O28 ends the job `stopped`, `stop_reason` `person`, and finished episodes stay readable (1.2.3: its comparison is planned after a baseline that ran the scenarios it covers)
OT33|job_log_pages_by_cursor|the open calls (O27)|O27 returns every line once, in order (1.2.3: its comparison is planned after a baseline that ran the scenarios it covers)
OT34|failures_not_the_agents_counted_apart|the job record|rate-limit and network failures are in `failed_not_agent` and in no outcome (1.2.3: its comparison is planned after a baseline that ran the scenarios it covers)
OT35|comparison_carries_prove_diff_unchanged|three keys read from Prove, the open calls (O33)|`prove` in O33 is byte for byte the fixture's `diff` document, and `verdict` and `sentence` equal that document's
OT36|verdict_is_one_of_eight_or_null|the verdict words|on every comparison
OT37|unknown_prove_schema_is_not_read|schema before trust|the `/2` fixture is listed with `verdict` `null` and `not_read.reason` `tool_too_new`, `found` its `/2` id, and `sentence` the backend's pin-back sentence; in the `schema_other` scene, an id of no family a backend reads, `schema`, with no `sentence`
OT38|unknown_verdict_word_is_not_read|schema before trust|a fixture whose word is outside the eight gives `not_read.reason` `verdict_word`
OT39|viewpair_is_never_served|Prove's page structure unread|no body of any call holds a `viewpair` schema id
OT40|sweep_verdict_never_a_comparison_verdict|the verdict words|`plan` and `ok` appear in no `verdict` field
OT41|runs_carry_prove_runs_entry_unchanged|where Prove's documents go, the open calls (O29)|each run in O29 holds Prove's own entry for it
OT42|check_carries_prove_check_unchanged|where Prove's documents go, the open calls (O35)|O35 holds the `check` document byte for byte
OT43|baseline_carries_prove_document_and_commit|the open calls (O31), what runs and comparisons carry|O31 holds the run, its commit and Prove's document unchanged
OT44|backend_adds_no_statistic|no number of the backend's own|a comparison, a baseline and a where answer hold no number outside the tool's document except counts of records, costs and times
OT45|tool_schema_ids_are_the_listed_ones|the contract document, schema before trust|every tool `schema` in any body is in `GET /contract`'s `tools`
OT46|where_carries_trace_document_unchanged|what is read from Trace, 1.2's additions|O36 and O37 hold Trace's `poisson-trace.where/1` and `poisson-trace.compare/1` documents byte for byte, underscore keys included, and their "cannot say" lines. Frozen against these two ids. Its run waits on the Trace release that names them stable (amended at 1.2: not run while either Trace id is in `tools_waiting`)
OT47|no_capture_is_said_not_drawn|the open calls (O36)|a run with no captured steps answers `captured: false` and the setting, never an empty curve
OT48|rows_hold_no_content|no other content, the open calls (O38), O39|no string in O38 or O39 holds a planted prompt or output marker
OT49|content_needs_the_header_every_call|content on the home address|O40 without `X-Poisson-Content: yes` answers `not_allowed`, also right after a call that had it
OT50|content_is_wrapped_and_cut|content on the home address|every content string is `{untrusted: true, text, truncated}` and no longer than `max_bytes`; over 20,000 is refused
OT51|no_key_in_any_response|keys stay with the user|with a marked key planted in the shell, `.env` and the keychain stand-in, no body, header or log line of any call holds the marker (1.2.3: its comparison is planned after a baseline that ran the scenarios it covers)
OT52|no_call_takes_a_key|keys stay with the user|a body holding a field named for a key answers `unknown_field`
OT53|keys_named_never_shown|keys stay with the user, the open calls (O5)|O5 lists names and where found, and no value or key file path
OT54|setup_check_writes_nothing|the open calls (O10)|after O10 no file under the fixture has changed
OT55|setup_text_round_trips|the open calls (O9), the downstream command (F11)|O9's `text` equals the file's bytes, the `[depends.<part>]` tables and their keys included, and O10 accepts them
OT56|accept_writes_only_its_hunk|the open calls (O14), the downstream command (F4)|after O14 the file differs from before by exactly that hunk, and `accepted_at` moved
OT57|setup_behind_does_not_block_a_plan|the open calls (O20), O33|with pending changes, O20 still builds a plan, and the comparison says `setup_behind` with the count
OT58|citation_only_changes_applied_and_listed|the open calls (O13)|a moved line number is applied without asking and appears in O13's applied list
OT59|map_is_unchanged_with_declared_beside_it|the open calls (O18), the downstream command (F8)|O18 holds `poisson.system_map/1` byte for byte and `declared`
OT60|downstream_envelope_unchanged_with_ran|the open calls (O19), the downstream command (F6)|O19's `downstream` is byte for byte the change library's output for the same inputs, and `ran` is a command in DWN1's syntax
OT61|downstream_is_given_repo_accept_time_and_core_change|the downstream command (F1), F3, F4|the envelope's `asked.home` is not `null`, `layer.core_changed_at_known` is true, and `as_of` and the accept time are the fixture's
OT62|downstream_relative_path_read_against_the_systems_folder|the downstream call's body, the downstream command (F5)|a relative path in `files` resolves in the system's folder when the backend runs from another
OT63|downstream_brief_keeps_asked_counts_receipt|the open calls (O19), the downstream command (F10)|with `brief: true`, `asked`, `counts` and `receipt` are present and unchanged
OT64|downstream_refusal_carries_the_tools_word|the downstream command (F13)|a partial clone, a run-layer folder holding other files, and an unknown checkout each answer `refused` with DWN1's word in `reason`
OT65|run_layer_written_after_a_run|the downstream command (F2), F12|after a job ends, `.poisson/upstream/` holds the layer with that run, and holds nothing else of the backend's
OT66|unmatched_files_are_not_dropped|the downstream command (F7)|with a changed file in a repo the setup does not describe, `counts.unmatched_no_node` is above zero in O19's answer, brief or whole
OT67|result_preview_is_allowlist_only|the result record allowlist, the result record's fields|O43 for every record kind holds only fields the result format names, and no planted prompt, output, path or key marker (amended at 1.2.11: where a record says why a Trace field is null, it is one of the contract's reasons, `not_captured` for a run with failures and no captured steps) (restated at 1.3: the allow-list gains `pr`)
OT68|downstream_result_is_the_receipt_alone|downstream receipts, the result record's fields|O43 for a downstream answer holds the `poisson.walk_receipt/1` and no name, path or citation
OT69|reserved_call_is_not_in_this_version|reserved cloud calls, 1.2's additions|every reserved cloud call answers 404 `not_in_this_version` (amended at 1.2: C24 among the reserved calls) (restated at 1.3: C1, C2 and C20's `GET` and `PUT` leave the list on a backend that serves them; `POST /content` stays)
OT70|wording_never_changes_a_number|the open calls (O41), 1.2's additions|O41's sentence, when not `null`, holds no number, bound or verdict word absent from the tool's document, and says which model worded it (amended at 1.2: O41's sentence, when not `null`, holds no number at all, and no bound or verdict word absent from the tool's document, and says which model worded it)
OT71|wording_absent_is_null_not_an_error|the open calls (O41)|with no model, O41 answers 200 with `sentence: null`
OT72|creating_post_carries_an_install|request headers, record ownership|a creating `POST` with no `X-Poisson-Install` from any client word but `dashboard` answers `bad_request` and makes nothing; from `dashboard` the record carries the backend's own install (restated at 1.3: on a full backend also, and on a backend with no checkout alone: a session's call that carries an install is refused, and the project it makes has `install` `null`)
OT73|by_kept_or_refused|record ownership|where the token names no person, O24 with `by` gives a job whose `by.name` is that name; where it names one, a `by` that differs answers `not_allowed`
OT74|idempotency_key_replays_or_refuses|idempotency keys|the same key and body answers the first answer with `Idempotent-Replayed: true` and makes nothing new; the same key with another body answers 409 `refused`, `key_reused`, and makes nothing (restated at 1.3: of the creating `POST`s that take a key; C22.3 is held to it where it is served, and C25 and C26 take none; a replay's status may be the first call's or 200)
OT75|money_is_a_money_string|wire conventions|every `_usd` field of every open call matches `^[0-9]+(\\.[0-9]{1,6})?$`; a number, a sign or a seventh place in a request answers `bad_request`
OT76|success_codes_are_fixed|success codes|every open call answers 200 for a read or a change, 201 for a record made, 202 for a job started or queued (1.2.3: its comparison is planned after a baseline that ran the scenarios it covers)
OT77|plan_says_what_the_comparison_changes|what runs and comparisons carry|O20 with `arm` `{kind: model, model}` gives a plan, and after it a comparison, that carry that `arm` unchanged; with no `arm` it is `working_tree`; an unknown kind answers `bad_request`, `unknown_arm`, and makes no plan
OT78|started_says_who_and_how|what runs and comparisons carry|a job, its runs and its comparison carry the same `started`: `by`, the client word of the O24 call, `trigger`, the plan's name and `at`; a run the backend did not start has `started: null`
OT79|every_run_records_its_commit|what runs and comparisons carry|every run in O29 and O30 carries `commit` with the fixture's `sha`, `branch` and `dirty`, and `null` in a folder that is not a git checkout
OT80|comparison_rows_paired_by_seed|the open calls (O44)|O44 holds one item per scenario and seed; each side's row id and outcome equal O38's for that run; a side that did not run the seed is `null`; it pages to the end (OT15) and holds no planted marker
OT81|spans_hold_times_and_no_text|the open calls (O39)|O39's `spans` carry the fixture's parent, kind, name, start and duration for every captured span, an error as its type name only, no planted prompt or output marker, and are `null` when steps were not captured
OT82|step_counts_are_counts_of_rows|per-step counts|`steps` in O36 and O37 equal, per step and per side, the counts over O38's rows; they do not change when the Trace document's underscore keys are altered; they are `null` when steps were not captured
OT83|map_commit_counts_come_from_git_log|the open calls (O18)|each part's `commits.count` and `last_at` in O18 equal the fixture repo's git log over 30 days for the files the part declares; a part that declares none has `null`
OT84|map_part_changes_are_listed_comparisons|the open calls (O18), local history|every name in a part's `changes` is a comparison O32 lists for that system, with that comparison's verdict
OT85|downstream_body_uses_stage_1_names|the downstream call's body|O19 accepts `ask`, `node`, `change_kind`, `files`, `since`, `base`, `head`, `repo` and `brief`; a key of another `ask` (a `since` on a `files` question) answers `bad_request` and nothing is walked
OT86|send_change_writes_a_consent_record|send consent records|O17 changing `send` writes a `poisson.consent/1` with `switch: send`, the value and `by`, and the next O43 preview carries it in `consent`
OT87|keyed_tool_names_hold_no_clear_name|keyed tool names, keys stay with the user|with `tool_names: keyed`, O43 says `keyed` and holds none of the fixture's tool names in clear; no body of any call holds the key
OT88|session_code_only_for_terminal_clients|the open calls (O45), the local server's token|O45 answers a code for `chat` and `cli` that opens one session within 60 seconds; `mcp`, `action`, `runner` and `dashboard` answer `not_allowed`
OT89|result_format_names_every_field|the open calls (O46), the result record's fields|O46 answers `text/markdown` and `text/html` with no token, and names every field O43 can emit (restated at 1.3: O46 names `pr`)
OT90|baseline_alone_adds_no_figure|the open calls (O31), the smallest change Prove could catch|O31 names the baseline's `commit` and the comparisons measured against it, and holds no number outside Prove's own document for it except counts of records, costs and times
OT91|result_carries_seed_and_starter_kind|the result record's fields|(1.1) in O43's preview every row's `seed` equals O38's `seed` for that row, or is `null` where O38's is; every run's `started_by` is `person`, `scheduler`, `runner`, `action` or `null`: `person` for a run a person approved, the maker word for a run whose `started.by.id` is one, `null` for a run with `started: null`; a `downstream` record holds neither field; O46 names both
OT92|result_never_names_who_started|the result record's fields, the result record allowlist, 1.2's additions|(1.1) after O24 with `by` set to a planted name, O43's preview for the job's run and its comparison holds `started_by: "person"` and holds that name nowhere, nor the starter's id, the client word, the trigger or the plan's name from `started` (amended at 1.2: a fixture run nobody started may say `started_by: "person"` or `null`; only `setup.model.client` may hold the word `client`)
OT93|checks_come_in_order|the order of checks|an unknown path with no header answers 404 `not_in_this_version`; a real path with no client headers answers 400 with no token and with a bad one; a bad token with good headers answers 401; a refused client word answers 403 with a body that would fail to parse
OT94|replayed_key_answers_the_record_as_it_stands|idempotency keys across calls|O24 replayed after its job moved on answers that job as it is now, with `Idempotent-Replayed: true`, and no second job; the same key on another call answers 409 `refused`, `key_reused` (1.2.3: its comparison is planned after a baseline that ran the scenarios it covers) (restated at 1.3: a replay's status may be the first call's or 200)
OT95|format_needs_no_client_headers|leaving out the client headers|both forms of O46 answer with neither client header and no token; O1 and O2 without them still answer 400
OT96|list_items_carry_no_schema|list items carry no schema|no item of any list has a `schema` key, and the same record fetched alone has it first
OT97|systems_carry_their_branch|the open calls' keys in 1.2 (O6), O7|O6 and O7 carry `branch`, the fixture checkout's; `null` in the `not_git` scene; no key of either holds the path marker or the folder
OT98|content_not_captured_is_said|the open calls' keys in 1.2 (O40)|O40 for a row with no captured text answers 200 with `captured: false`, `items: []` and `setting`
OT99|one_scenario_of_several_is_refused_not_guessed|reason words in 1.2, no scenario filter|a plan whose scenarios Prove cannot scope is ready with its figures, never `no_scenario_filter`, and its job runs exactly those scenarios (1.2.1, F11.49); O36 and O37 for one scenario of a run of several answer for that scenario alone, Trace's document naming it and the backend's `steps` counting its rows, never 409 `no_scenario_filter` (1.2.10; Trace's `--scenario`); a run of that scenario alone is read whole
OT100|registering_needs_only_plan|scopes of the open calls, the open calls' keys in 1.2 (O8), O10|O8 from `mcp` registers a folder; a folder with no `poisson.toml` is registered under its slug; O10 checks a text against a slug not yet registered; O11 from `mcp` answers `not_allowed`
OT101|plan_carries_who_planned_it|the plan in 1.2, the maker's name stays local|O20 with `made_by_name` gives a plan that answers it; without it `null`; over 100 characters answers `bad_request`; O43's preview for the plan's run holds the name nowhere
OT102|reads_carry_the_command_they_ran|the open calls' keys in 1.2 (O31), O38, O44|O31, O38 and O44 carry `ran`, one non-empty line or `null`
OT103|action_starts_only_its_own_plans|the GitHub action|O24 from `action` starts a plan made by `action` and answers 403 `not_allowed` for one made by `cli`, with no job
OT104|contract_names_waiting_tools|the contract document in 1.2|`GET /contract` carries `tools_waiting`, a list, each id also in `tools`
OT105|trace_compare_only_when_asked|the hazard ratio worth catching|O37 with `max_mde_hr` carries `compare/1` and the tool was run with that ratio; without it `compare` is `null`; (1.2.14) `compare_not_read` follows `compare`, `{reason: not_asked, found: null}` without the ratio and `null` beside the document
OT106|timings_of_is_passed_to_trace|step timings|each `timings_of` value reaches Trace's command as given; a badly formed one answers `bad_request`, `timings_of`; a twenty-first answers `bad_request`
OT107|map_carries_its_checkout|the open calls' keys in 1.2 (O18)|O18 carries `checkout` with `git`, `shallow` and `here` as the fixture has them
OT108|rows_carry_steps_and_pairing_keys|the open calls' keys in 1.2 (O38), O44|each O38 row carries `config_hash`, `replicate`, `steps` and `ended_at_step`, the last two `null` when steps were not captured; each side of an O44 item carries `config_hash` and `replicate`; O44's items are still one per scenario and seed
OT109|wording_carries_the_fixed_lines_and_one_part|the open calls' keys in 1.2 (O41)|O41 carries `lines` with no model, `null` for a comparison not read (`tool_too_new`, and in the `schema_other` scene `schema`); a `part` other than `verdict` answers `bad_request`, `unknown_part`
OT110|cap_stopped_comparison_says_what_was_planned|the open calls' keys in 1.2 (O32), O33|a comparison stopped at its cap carries `tested.planned` and `tested.cap_usd`, and `conversations` less than `planned` (1.2.3: its comparison is planned after a baseline that ran the scenarios it covers)
OT111|span_ids_follow_traces_rule|the open calls' keys in 1.2 (O39), O40|every span `id` and `parent` in O39 is the stored id when printable and at most 80 characters, else `sha256:` and 16 hexadecimal characters; O40's `span_id` names one of them
OT112|propose_job_serves_its_proposal|job kinds|a `done` propose job's `result.proposal` holds the seven keys, and no key marker
OT113|unaccepted_setup_is_not_ready_and_says_next|the plan in 1.2|a plan on an unaccepted file is not ready, `setup_unaccepted`, with `next` and Prove's figures; on a file with problems, `setup_invalid`; O24 on either starts nothing
OT114|result_file_is_read_and_its_records_stand_apart|imported records, the result file|O42 on a `poisson.result_file/1` ends `done` naming its comparison; the records carry `imported` and `started: null`, are absent from O32, O29 and O18's `changes`, and O40 for a file with no text answers `not_found`, `content_not_in_file`
OT115|mcp_client_refused_the_new_writes|calls refused to the MCP client|O54, O55, O64 and O65 from `mcp` answer `not_allowed` with a body that would fail to parse, and O58 with `keep_customer_text` from `mcp` the same; nothing is made
OT116|new_calls_listed_and_unserved_ones_not_in_this_version|the contract document in 1.2, the new open calls|`GET /contract` lists O47 to O67; each one it says is not served answers 404 `not_in_this_version`
OT117|what_is_absent_is_not_found|the open calls' keys in 1.2, no scenario filter|O31 with no baseline, a comparison beyond the ten by name, O9 with no setup file (`no_setup`), and a scenario not in a run each answer 404
OT118|what_is_not_known_is_null|the open calls' keys in 1.2|a run the lab did not make has `role: null`; a system before a baseline has `changed_parts: null`; a cost Prove does not give is `null`; a system whose folder is gone has `state: null` and `problem: "folder_missing"`
OT119|unknown_scenario_answers_by_kind|the plan in 1.2|a plan naming an unknown scenario answers 400 `unknown_scenario` and makes no plan, a `compare` plan and an `experiment` plan alike (1.2.7: one answer for every kind)
OT120|fixes_listed_and_read|the new open calls (O47), O48|O47 holds the 10 newest; O48's `trace` is the fixture's `fix-check/2` byte for byte, `verdict` and `direction` equal that document's, and a `/1` document gives `not_read`
OT121|experiments_listed_and_read|the new open calls (O49), O50|O49 and O50: `prove` byte for byte, `verdict` one of eight or `null`; an experiment is not in O32
OT122|pins_made_listed_read_and_verified|the new open calls (O51 to O54)|O51 answers 201 with the pin record and writes only under the pins folder; its four refusals carry their words; O52 and O53 answer it; O54 answers 202 with a `pin_check` job whose record carries `check`
OT123|production_reads_and_cases|the new open calls (O55 to O59)|O55 answers 202 with a `production_read` job; O56 and O57 list and read it; O57 with no failures answers `no_failures`; O58 answers 201 and O59 reads it; no body holds the planted customer text unless it was kept
OT124|agent_versions_tags_and_boards|the new open calls (O60 to O67)|O60 to O63, O66 and O67 answer; an agent version's id is the same from two installs; O64 makes, leaves and moves a tag; O65 removes it; an eleventh tag answers `too_many_tags`
OT125|api_wording_only_when_asked_and_kept|the open calls' keys in 1.2 (O41)|(1.2.13) with an API wording model, O41 without `ask` calls no model and answers the tool's `lines`, `sentence` `null` and `offer` `{model, provider, about_usd}`; with `ask: true` the model is called once and its answer kept, and asked again it is returned `kept` with no call; the `mcp` client gets the lines alone, `sentence` and `offer` `null`, and its `ask` calls no model
OT126|plan_names_its_hosts_and_what_the_cap_counts|the plan in 1.2|(1.2.13) a plan of a live run carries `hosts`, each `[[hosts]]` row in the setup file's order as `{name, url, for}`, the address with no query and no credential, `for` `model` or `tool`; a plan with a tool host says "The cap counts model calls; your agent's own tool hosts are not counted."; a row over plain http to a host that is not this machine is a problem, "[[hosts]] {name}: plain http goes only to this machine; use https.", and no plan of it is ready
OT127|action_holds_the_month_cap_and_starts_one_sweep|never spends in 1.2|(1.2.13) O24 from `action` with `month_cap_usd` below the plan's cap, or nothing left, answers 409 `refused`, `over_month_cap`, and no job exists; equal starts; while an `action` job of the same system and commit is queued or running, a second answers 409 `refused`, `running`
OT128|setup_changed_since_the_plan_starts_nothing|the plan in 1.2|(1.2.13) O24 for a plan whose `poisson.toml` changed after it was made answers 409 `refused`, `setup_changed`, "poisson.toml changed after this plan was made, so it is not the plan you approved. Plan again.", and no job exists
OT129|health_is_ok_or_unavailable|the open calls (O1), 1.3's additions|(1.3) O1 answers 200 with `ok: true`; after `backend.unhealthy()`, 503 `unavailable` with the error document; never 200 with `ok: false`
OT130|result_pr_is_six_keys_or_null|the result record's fields, 1.3's additions|(1.3) O43 for a record a pull-request check made carries `pr` with exactly the six keys and no `title`; every other record's `pr` is `null`; nothing else of `started` is in either
OT131|records_backend_says_what_it_serves|the contract document, 1.3's additions|(1.3) where `limits.checkout` is `false`, O1, O2, O3 and O46 are served, and each open call `GET /contract` says is not served answers 404 `not_in_this_version`
OT132|job_names_its_record|the job record, 1.3's additions|(1.3) an ended job's `record` is `null` or `{id, send, system_id}`: `id` the one O43 answers for the record the job made; `send` and `system_id` the setup file's when the job ended, not when it started, and neither moves afterwards; `null` while a job runs, for one that failed or that a person stopped with part of a run kept, for a proposal and an import; a comparison the cap stopped has one
OT133|keys_answer_for_the_system_asked|the open calls (O5), 1.3's additions|(1.3) with two systems that need one key, and the key in one's `.env` alone, O5 with `?system=` calls it found for that system and missing for the other, in the same shape; without the field it is missing; an unknown system is 404 `not_found`
OT134|record_consent_lines_hold_eight_keys|send consent records, the result record's fields, 1.3's additions|(1.3) with a line in the consent file that carries a ninth key, and one with a wrong type, O43's `consent` holds neither, and each line it holds has exactly the eight keys
OT135|preview_answers_for_the_system_asked|the open calls (O43), 1.3's additions|(1.3) two systems hold the same Prove runs: O43 with `?system=` answers each one's own record under the one id, built from its own setup file; a name of the other's, a downstream answer, and a system there is none of are 404 `not_found`; with no `system` the answer is as it was
LT1|every_live_cloud_call_answers_402|the 402 answer|each live cloud call answers 402 with the cloud-feature document (restated at 1.3: its list named: the seven calls of 1.0, C7, C11, C13, C14, C15, C16's `GET` and C18)
LT2|cloud_feature_document_shape|the 402 answer, cloud feature sentences|the five keys, a feature word from `GET /contract`, the fixed sentence, `next` `https://poissonlabs.ai/platform/`
LT3|hosted_plan_answers_402|hosted plans on the local server|O20 with `where` `hosted` or `cheapest` answers 402 and makes no plan
LT4|comparisons_held_to_ten_and_say_so|lists short on purpose|with 12 in the fixture, O32 returns the 10 newest in all, and `more_on_cloud` is a cloud-feature object
LT5|tenant_is_local|record ownership|every record's `tenant` is `local` and `by.id` is `local`
LT6|listens_on_loopback_only|loopback only|the server accepts no connection on any other interface
LT7|foreign_host_header_refused|loopback only|a request whose `Host` is not the loopback address and port is refused
LT8|opens_no_connection_to_poisson|no cloud connection|across a scripted session that makes every call, the server attempts no connection to any Poisson host
LT9|holds_no_cloud_address_or_token|no cloud connection|no file the server writes or reads holds a cloud address or a cloud token
LT10|dashboard_asks_only_its_own_origin|the dashboard's own origin|loading every dashboard page requests nothing from any other origin, fonts included
LT11|writes_only_the_listed_files|the files the local server writes, 1.2's additions|after the scripted session the only files written are the listed kinds (amended at 1.2: the listed kinds are the contract's ten)
LT12|dashboard_cookie_from_a_one_time_code|the local server's token|the code works once, for 60 seconds, and the page never receives the token
LT13|part_history_is_this_machines_ten|local history|with 12 comparisons in the fixture, the names across every part's `changes` in O18 are among the 10 newest, and no open call returns a record made by another install
LT14|registration_read_where_stage_1_wrote_it|where a system is registered|a folder holding `.poisson/lab/registration.json` is registered with that record's `here`, `repos` and `accepted_at`, and O19's envelope shows them; the server writes its registration nowhere else
LT15|runner_and_local_products_calls_not_served|the full backend's own calls, runner calls on the local server, 1.2's additions|every call of C21 and C22, but the two that are also open calls (O45, O46), answers 404 `not_in_this_version` (amended at 1.2: also: every system of O6 and O7 carries `project: null`)
LT16|cookie_call_without_a_client_word_is_the_dashboards|leaving out the client headers|a call with the session cookie and no `X-Poisson-Client` is answered as the dashboard's; without the cookie it answers 400
LT17|calls_made_only_at_a_cloud_address_not_served_at_home|two addresses, 1.3's additions|(1.3) C1, C2, C20, C22.1, C22.3 and C25 to C41 each answer 404 `not_in_this_version` on the local server, never 402
FT1|every_live_cloud_call_is_served|the cloud calls|none answers 402 or `not_in_this_version` (restated at 1.3: its list gains C1, C2, C20's `GET` and `PUT`, C22.1, C22.3, C25, C26 and C27)
FT2|result_stored_unchanged|storing a sent result|C1 answers a digest equal to the digest of the bytes sent (restated at 1.3: the test makes its project and turns `send_records` on first; with no checkout the record is the fixture's kept file)
FT3|result_sent_twice_is_stored_once|the cloud calls (C1), the result upload's limits|the same id twice leaves one record (restated at 1.3: the test makes its project and turns `send_records` on first; with no checkout the record is the fixture's kept file; the same key answers the first receipt, and another key that receipt or a refusal)
FT4|result_with_an_unnamed_field_refused|storing a sent result|a record with a field outside the format is refused and nothing is stored (restated at 1.3: the test makes its project and turns `send_records` on first; with no checkout the record is the fixture's kept file)
FT5|have_reports_what_is_held|the cloud calls (C2)|C2 returns exactly the ids already stored (restated at 1.3: the test makes its project and turns `send_records` on first; with no checkout the record is the fixture's kept file)
FT6a|tenants_never_mix_in_what_is_sent|record ownership, 1.3's additions|(1.3, half of FT6) an id one tenant holds is not in another tenant's `have`, and the same id sent under the other tenant is stored there as its own, 201, never `held_differs`|2|2
FT6b|tenants_never_mix_by_name_and_by_list|record ownership|a record stored under one token is never returned to another tenant's token, by id, name or list (1.3: this half runs where C35 is served)|2|2
FT7|history_answers_from_stored_results|the cloud calls (C3), C4|after storing two comparisons of like changes, C3 and C4 return the earlier one
FT8|downstream_history_takes_the_receipt_alone|downstream receipts|C5 answers for a receipt, and refuses a body with any other key
FT9|timeline_and_pull_requests_page|the cloud calls (C7), C14, paging|C7 and C14 pass OT15 and OT16
FT10|same_name_from_two_installs_is_ambiguous|a name or an id in a path|two installs' `cs-agents-compare-3` fetched by name answer `ambiguous_name` with both ids; each is fetched by id
FT11|hosted_plan_served_with_estimate|the cloud calls (C9)|C9 builds a plan with a time and cost estimate, and a started job records `by`
FT12|mcp_client_cannot_start_hosted_either|starts refused to the MCP client, the cloud calls (C9)|OT21 and OT22 hold on the full backend for hosted plans
FT13|consent_change_names_who|training consent records|C20's `PUT` without `by` is refused, 400, and with another member's `by`, 403; with the acting member's, a consent record exists that names the switch, one of `send_records`, `send_content`, `pooled_statistics` and `training` (restated at 1.3: the four switch words, and a signed-in member's session)
FT14a|send_content_cannot_be_turned_on|the consent state, 1.3's additions|(1.3, half of FT14) `PUT /consent` for `send_content` on answers 409 `refused`, `not_available_yet`, and the state is unchanged
FT14b|content_refused_without_consent|content to the cloud|`POST /content` while `send_content` is off is refused and stores nothing (1.3: frozen for the content step; not run while the call is reserved)
FT15|runner_calls_refuse_other_clients|who may call the runner|every call under `/runner/` answers `not_allowed` for any client word but `runner`
FT16|permit_without_cap_refused_and_recorded|the runner calls (C21.1)|with no change cap, C21.1 answers `refused`, `no_trigger_cap`, a refusal id whose record exists, the fixed sentence and the cap command; no ledger line, no job
FT17|permit_without_price_refused|the runner's money rules|no `price_per_episode_usd` and no reference, or a reference not ended `whole`, answers `no_estimate`
FT18|permit_checks_the_smaller_left|the runner's money rules|with the trigger's left the smaller, an estimate a cent over answers `trigger_cap`; with the tenant's left the smaller, `cap`; `checked_against` names it
FT19|permit_equal_to_left_starts|the runner's money rules|an estimate exactly equal to the smaller left answers `permit`
FT20|permit_remembered_per_try|the runner's idempotency key|the same key answers the first answer, a refusal included, with `Idempotent-Replayed` and no second record; after the cap is set, try 2 answers afresh
FT21|estimate_from_the_reference_arm|the runner's money rules|priced from a reference, `estimate_usd` equals that arm's ledger spend over its permitted episodes times the stage's episodes, exactly, as a string
FT22|lease_needs_a_permit|the runner calls|C21.2 for an arm no permit of the try names answers 409 `no_permit` and holds no slot
FT23|lease_ceiling_and_its_bound|the runner's money rules|over three fixtures, `usd` equals `min(sweep_cap, ledger_total + min(arm_ceiling, trigger_left))` exactly, and `bound_by` is `cap`, `trigger_cap` and `arm_ceiling` in turn
FT24|lease_is_the_tenants_one_slot|the runner's money rules|while a lease is held, a second arm's C21.2 answers `busy` and a spending job of the service stays `queued`; while that job runs, C21.2 answers `busy` with `held_by.kind: "job"`
FT25|busy_is_not_remembered|the runner's idempotency key|after the slot frees, the same key that answered `busy` answers `lease`
FT26|same_lease_while_held|the runner's idempotency key|the same key answers the same lease while held; after C21.4, a new lease
FT27|nothing_left_refused_at_the_lease|the runner calls (C21.2)|with nothing left, C21.2 answers `refused`, `trigger_cap`, with the lease's sentence, not the permit's
FT28|register_needs_a_lease_and_is_once|the runner calls (C21.3)|C21.3 with no lease answers `no_lease`; twice with a lease registers once; another arm's name answers `run_taken`
FT29|registered_run_counts_before_it_exists|the runner's money rules|lines planted for a registered gateway run with no C21.4 count as the change trigger's spend, and the next permit's `trigger_left_usd` is less by them
FT30|lost_arm_still_counts|the runner's money rules|C21.4 with `ended: "lost"` and `run: null` frees the slot and its lines still count
FT31|ended_frees_the_slot_once|the runner's idempotency key, the runner calls (C21.4)|C21.4 frees the slot; asked again it does nothing and answers the same
FT32|lease_lapses_only_past_term_and_quiet|the runner's money rules|past its term with a line 10 minutes old, the lease holds; past its term and 30 minutes quiet, it lapses: slot free, run `lost`, one `lease_lapsed` alert, spend still counted; a later C21.4 answers `lapsed`
FT33|lease_survives_a_restart|the runner's money rules|after the backend restarts, the slot is still held by the lease and C21.2 for another arm answers `busy`
FT34|record_filed_once_per_try|the runner's idempotency key, what the control plane does|C21.5 twice with one key files one attribution, sends at most one alert, and answers one id
FT35|alert_key_is_set_and_try|what the control plane does|a set refused and alerted on try 1, then red on try 2, alerts twice; red twice on one try alerts once
FT36|alert_lines_are_the_reports|what the control plane does|the alert's four lines are the project's line, the gate's word with the report's first sentence as given, the counts as given, and the link; line 2 is no headline
FT37|red_must_match_the_words|the runner calls, the runner outcome's keys|a record whose `red` differs from "gate or any candidate `worse`" answers `red_mismatch` and files nothing
FT38|record_holds_only_orc1s_keys|the runner outcome's keys|an outcome with `set`, `pins` or any key the outcome's key list does not hold answers `unknown_field` and files nothing (amended in 1.1: the list is the contract's own, where 1.0 pointed at another document's; the same eighteen keys. 1.1 final: 400 `unknown_field` is the error word, not a reason of `bad_request`; the sentence is unchanged)
FT39|outside_refusal_alerts_as_inside|what the control plane does, the runner calls|each blocking reason alerts once with its fixed sentence; `nothing_to_test` never alerts; `arm_stopped` alerts as a cap stop
FT40|refusal_reason_and_detail_checked|the runner calls, nothing of the customer's system|an unknown reason answers `unknown_reason`; a `detail` that is neither a word nor a known refusal id answers `bad_request`
FT41|change_audit_one_row_per_set_and_try|what the control plane does|the change audit holds one row per set and try, refusals included, with the attempt's number from the second
FT42|interim_shown_as_interim|what the control plane does|an outcome with `interim: true` is marked interim in the audit row, the report and the alert's first line
FT43|runner_money_is_strings|runner money strings, wire conventions|every `_usd` field the six calls answer is a money string; a number in a request answers `bad_request`
FT44|runner_key_is_the_canonical_key|the runner's idempotency key|on each of the six `POST` calls, an `Idempotency-Key` other than the body's canonical key answers `idempotency_key_mismatch`; a call without one answers `bad_request` (amended in 1.1: the six `POST` calls; C21.7 takes no key, FT92)
FT45|runner_word_reaches_nothing_else|the runner client word|O24, O28, C22.6 and C22.21 with `X-Poisson-Client: runner` answer `not_allowed` and change nothing
FT46|attribution_is_a_saved_kind|what the control plane does|a filed attribution is listed in its project's results with kind `attribution`, and C22.17 serves its report
FT47a|projects_listed_in_slug_order|the full backend's own calls (C22.1), 1.3's additions|(1.3, half of FT47) C22.1 lists projects with 1.3's keys, in slug order
FT47b|projects_listed_with_their_type|the full backend's own calls (C22.1), the open calls (O6), the id form, 1.2's additions|C22.1 lists projects, each with `type`, `onboarding_flow`, `result_kinds`, `schedule`, `triggers`, `hud`; every system `GET /systems` lists names the project it belongs to in `project`, `{id, name}` of a project C22.1 lists, and that project's id (`prj_…`) is never the system's (`sys_…`) (amended at 1.1 final: 1.0 and 1.1 said the two calls list the same records, which no backend could serve beside OT12, FT82 and FT90) (amended at 1.2: also: a system's `project.name` is the system's own `name`, and O6 and C22.1 list the same names) (1.3: this half waits for the minor that gives a project these keys again)
FT48|project_type_checked|the full backend's own calls (C22.3)|C22.3 with a type outside the three answers `bad_request`, `invalid_type`, and writes nothing (restated at 1.3: frozen; not run until C22.3 takes `type`)
FT49|trigger_spend_follows_the_ledger|the full backend's own calls (C22.5)|with a planted ledger, C22.5's `spent_usd` is `TRG1.17`'s sum as a money string, and `remaining_usd` is cap less spent less reported, never below zero
FT50|spending_settings_need_approve|the full backend's own calls (Scopes)|C22.6, C22.9 with `enabled: true`, C22.21 and C22.26 answer `not_allowed` for the `mcp` and `runner` clients and change nothing
FT51|schedule_needs_a_cap_and_a_good_expression|the full backend's own calls (C22.9)|C22.9 on with no cron cap answers `no_trigger_cap` and leaves the schedule; a bad expression answers `invalid_cron_expression`
FT52|a_slot_runs_once|the full backend's own calls (C22.10)|C22.10 twice for one slot answers `slot_taken` the second time
FT53|scheduled_plan_over_cap_refused_and_recorded|the full backend's own calls (C22.10), C22.16|C22.10 over the cron cap answers `refused`, `trigger_cap`, and its refusal row is in C22.16's `cron` audit
FT54|alerts_never_return_the_address|the full backend's own calls (C22.11)|C22.11 to C22.14 never answer the destination's address, only its host and `url_env`
FT55|one_alert_per_comparison|the full backend's own calls|a `worse` comparison alerts once, across a restart of the backend
FT56|reported_check_stored_and_listed|the full backend's own calls (C22.15)|C22.15 stores the check under the sender's `install`, lists it first in C22.16's `ci` audit, and its report is served by C22.17
FT57|reported_change_run_refused|the full backend's own calls (C22.15)|C22.15 with a `change` trigger answers `no_change_runner` and stores nothing
FT58|audits_page_newest_first|the full backend's own calls (C22.16), paging|every audit of C22.16 passes OT15 and OT16
FT59|report_carries_proves_words|the full backend's own calls (C22.17)|C22.17's verdict word and sentence equal the comparison's `diff/1` document's, character for character
FT60|memo_is_html_and_pdf_from_its_own_origin|the full backend's own calls (C22.18), schema first|C22.18 answers `text/html` and `application/pdf`; the page asks no other origin for anything
FT61|comment_copies_the_words|the full backend's own calls (C22.19)|C22.19's Markdown holds Prove's word and sentence as given, or the refusal's sentence and figures
FT62|prices_and_cap_are_strings|the full backend's own calls (C22.20 to C22.23), wire conventions|C22.20 to C22.23 answer and take money strings; a number answers `bad_request`
FT63|ledger_answers_totals_never_lines|the full backend's own calls (C22.24)|C22.24 holds `total_usd`, `ceiling_usd` and a count, and no line
FT64|slot_holder_shown_and_released_by_a_person|the full backend's own calls (C22.25), C22.26|C22.25 names the holder; C22.26 frees a lease, records `by`, completes the run `lost`, alerts once
FT65|onboarding_records_read|the full backend's own calls (C22.27 to C22.30)|C22.27 to C22.30 answer the stored records, and `not_found` for a project that has none yet (restated at 1.3: the project just registered is made with 1.3's body, by a signed-in admin)
FT66|onboard_plan_is_a_plan|the full backend's own calls (C22.31)|O20 with `kind: "onboard"` makes no job; O24 on it needs `approve` and refuses the `mcp` client
FT67|confirm_needs_who|the full backend's own calls (C22.32), record ownership|C22.32 without `by` (on a backend whose token names no person) answers `bad_request` and writes nothing
FT68|env_is_a_job|the full backend's own calls (C22.33)|C22.33 answers 202 with an `env` job, polled by O26
FT69|views_copy_the_tools_words|the full backend's own calls (C22.4), C22.17|C22.4's and C22.17's verdict words and sentences are the tools' as given, and their sums agree (LST12's rules)
FT70|data_boundary_only_reads|the full backend's own calls (C22.36)|after C22.36 no file under the fixture has changed
FT71|format_served_and_names_every_field|the full backend's own calls (C22.37)|C22.37 is served with no token, and every field O43 can emit is named in it
FT72|sign_in_code_once_for_60_seconds|the full backend's own calls (C22.38), C22.39|a code from C22.38 opens a session once, within 60 seconds; C22.39 with a wrong token answers `bad_token`; the page never receives the token
FT73|clone_watch_from_never_before_its_log|the full backend's own calls (C22.8)|C22.8 records `watch_from` at registration and refuses one earlier than the clone's oldest log entry
FT74|change_settings_round_trip|the full backend's own calls (C22.7), record ownership|C22.7's `PUT` then `GET` returns what was set, money as strings, and `PUT` needs `approve`
FT75|prove_page_reads_no_json|the full backend's own calls (C22.40), Prove's page structure unread|C22.40 answers a URL; no body holds a `viewpair` schema id, and Prove was run without `--json`
FT76a|sent_records_keep_the_senders_install|record ownership, 1.3's additions|(1.3, half of FT76) a record made with another install's `X-Poisson-Install` carries that install through C1, read from C35's list
FT76b|reported_checks_keep_the_senders_install|record ownership|a record made with another install's `X-Poisson-Install` carries that install, through C22.15 (1.3: the other half of FT76)
FT77|machine_made_records_name_their_maker|record ownership|a scheduled run's records carry `by.id` `scheduler`, a runner's `runner`, an action-reported check's `action`, each with `name: null`
FT78a|four_switches_kept_apart|the consent state, 1.3's additions|(1.3, half of FT78) turning any one switch on leaves the other three as they were, and `send_records` on for one project leaves another project's off
FT78b|content_still_refused_with_the_other_switches_on|the two training switches|with every other switch on, `send_content` is still off and `POST /content` is still refused (1.3: frozen for the content step; not run while the call is reserved)
FT79|comment_text_served_posting_reserved|the cloud calls (C16)|C16's `GET` answers the comment's Markdown, equal to C22.19's; C16's `POST` answers `not_in_this_version`
FT80|ended_takes_spoiled_and_its_spend_counts|the runner calls (C21.4), the runner's money rules|C21.4 with `ended: "spoiled"` answers 200, frees the slot, and completes the run record as spoiled; lines planted for its gateway run count as the change trigger's spend, and the next permit's `trigger_left_usd` is less by them; an `ended` word outside the four answers `bad_request` and frees nothing, for the arm's own lease and for a lease that does not exist (amended at 1.1 final: the second lease; the body before the lease)
FT81|spoiled_arm_never_prices_an_estimate|the runner's money rules|C21.1 with no `price_per_episode_usd` and a `reference` naming an arm that ended `spoiled` answers `refused`, `no_estimate`, whatever that arm spent; the same reference after an arm that ended `whole` prices it
FT82|key_names_the_project_as_the_body_sends_it|the runner's idempotency key|a call whose body sends the project's name is accepted with the name in the key and answers `idempotency_key_mismatch` with the id there; a call whose body sends the id is accepted with the id in the key and refused with the name there
FT83|a_try_keeps_one_form_of_project|the runner's idempotency key|after a try's first call names the project by name, a later call of that try naming it by id, with the key that body makes, answers 409 `refused`, `project_differs`, and writes nothing; a new try may use either form; both forms reach the same project's cap and ledger
FT84|key_call_words_are_the_six|the runner's idempotency key|each of the six calls is accepted with its word (`permit`, `ceiling`, `register_run`, `ended`, `record`, `refuse`) and answers `idempotency_key_mismatch` with its route's word (`permits`, `leases`, `runs`, `end`, `attributions`, `refusals`) or with another call's word
FT85|second_outcome_of_the_other_kind_refused|the runner calls|after C21.5 files an attribution, C21.6 for the same project, set and try answers 409 `refused`, `outcome_differs`; after C21.6 files a refusal, C21.5 answers the same; in both nothing is filed, the audit row is unchanged and no alert is sent; the same set's next try may end either way; an attribution filed after the control plane refused the candidates' stage is accepted
FT86|record_takes_the_eighteen_keys|the runner outcome's keys|an outcome holding exactly the outcome's eighteen keys is filed, in any order; with any one of them missing it answers `bad_request`, and with a nineteenth 400 `unknown_field`, and files nothing; an arm with `ended: "spoiled"` is accepted and one with a fifth word is not (amended at 1.1 final: a nineteenth key is `unknown_field`, the error word, where 1.1 said `bad_request`; any order)
FT87|not_tested_reasons_are_open_words|the runner outcome's keys|a candidate with `not_tested: "gate_not_moved"` is filed and its audit row shows that word; a word no list holds, matching the pattern, is filed as given; a `not_tested` that is not a word (a sentence, a number, a name with a capital) answers `bad_request` and files nothing
FT88|reference_is_the_registered_runs_record_id|the runner's money rules, the runner calls (C21.1)|priced from a reference, C21.1 answers `permit` when `reference` is the `id` C21.3 answered for an arm that ended `whole`; with that arm's `gateway_run` name, or its Prove run id, in `reference` it answers `refused`, `no_estimate`
FT89|trigger_block_taken_whole|project and change set and try|each of the six calls is accepted with `TRG1.36`'s whole block (`kind`, `by`, `started_at`, `schedule`, `pr`, `change_set`) and never answers `unknown_field` for it; a later call of the same try whose `started_at` differs answers `trigger_differs`
FT90|settings_read_answers_one_snapshot|the runner settings read|C21.7 answers 200 with `poisson.api.runner_settings/1`: `project` as `{id, name}` whether asked by name or by id; `settings` equal, field for field, to C22.7's `GET`, every `_usd` a money string and every `_s` a whole number; `clones` equal to C22.8's entries, each `{id, repo, watch_from}` with a UTC time; a source with no clone under `settings.sources` with its `watch_from`
FT91|settings_version_moves_with_any_field|the runner settings read|`version` is non-empty text and the same on two reads with nothing changed between; it differs after C22.7's `PUT` changes one field, again after C22.8 registers a clone, and again after a source is added; a read between two changes never holds a field of one beside a field of the other
FT92|settings_read_makes_nothing_and_takes_no_key|the runner settings read|C21.7 answers without an `Idempotency-Key`, and the same with one; after it no record, ledger line, audit row or alert exists that did not before, and no file under the fixture has changed
FT93|settings_read_is_the_runners_and_holds_no_more|the runner settings read|C21.7 answers `not_allowed` for every client word but `runner`; `not_found` for a project that does not exist; `bad_request` with no `project`; `unknown_field` for another query field; and its body holds no planted key, prompt, output or path marker, and no clone's local path
FT94|change_settings_hold_every_orchestrator_field|the full backend's own calls (C22.7)|(1.1) C22.7's `GET` answers all twenty-two fields of its table and `sources`, a field never set as `null` and `enabled` as `false`; a `PUT` of the twelve added fields then `GET` returns what was set, durations as whole seconds; a `PUT` of 1.0's ten alone leaves the twelve as they were; a duration that is not a whole number of seconds answers `bad_request` and changes nothing
FT95|source_watch_from_recorded_once|the full backend's own calls (C22.7)|(1.1) a source first named in a `PUT` is answered with a `watch_from` in UTC at that instant; a second `PUT` naming it leaves `watch_from` unchanged; no `PUT` moves it earlier; C22.8's clones are not among `sources`
FT96|result_stored_with_or_without_seed_and_starter|the result record's fields, storing a sent result|(1.1) C1 stores, unchanged and with a matching digest, a record whose runs carry `started_by` and whose rows carry `seed`, and a record that carries neither; a `started_by` outside the four words, or one holding a planted name, is refused and nothing is stored (restated at 1.3: the test makes its project and turns `send_records` on first; with no checkout the record is the fixture's kept file)
FT97|change_trigger_on_needs_a_cap|the full backend's own calls (C22.7)|(1.1 final) with no change cap, C22.7's `PUT` with `enabled: true` answers 409 `refused`, `no_trigger_cap`, with the cap command in `next`, and a `GET` then shows `enabled: false` and every other field as before; with a change cap set, the same `PUT` is accepted
FT98|change_settings_refuse_what_the_runner_cannot_use|the full backend's own calls (C22.7), 1.2's additions|(1.1 final) C22.7's `PUT`, sent one bad value at a time, answers 400 `bad_request` with reason `invalid_<that field>` and the field's name in the sentence, and a `GET` then shows nothing changed, for: each `_s` duration at zero, below zero and not whole; `longest_wait_s` shorter than `quiet_s` (with `quiet_s` set in an earlier `PUT`, and in the same one); `pairs` at 0; `min_runs` below 0; `lease_hours` at 0; an event of a third `kind`; a `q`, `power` or `accepted_change` with a sign, an exponent, two points or a letter; the same `PUT` with each value good is accepted (amended at 1.2: also the edges of a number string: no digit on one side of the point, a comma, an event with no `kind`)
FT99|change_settings_need_who|the full backend's own calls (C22.7), record ownership, 1.2's additions|(1.1 final) C22.7's `PUT` without `by` (on a backend whose token names no person) answers 400 `bad_request` and a `GET` then shows nothing changed; with `by` it is accepted (amended at 1.2: also `by` as `null` and as empty text)
FT100a|project_name_outside_the_pattern_refused|the full backend's own calls (C22.3), names people type, 1.3's additions|(1.3, half of FT100) C22.3 with a `name` outside the pattern answers 400 `bad_request`, `invalid_name`, and the projects list is unchanged; every project's `name` in C22.1 matches the pattern
FT100b|project_name_is_one_text_everywhere|the full backend's own calls (C22.3), names people type|every project's `name` in C22.1 and C22.2, C22.7's `project` and C21.7's `project.name` matches the pattern and is the same text for one project (1.3: this half runs where C22.2, C22.7 and C21.7 are served)
FT101|held_key_with_another_trigger_is_key_reused|key reuse before trigger|a runner call resent with a held key and another trigger block answers 409 `refused`, `key_reused`, and changes nothing; a first call of that try with another block answers `trigger_differs`
FT102|settings_read_for_a_malformed_project_is_not_found|an unknown project|C21.7 with `no such project`, `a&b=c`, `x?y#z`, a name with a capital and `a+b` answers 404 `not_found` each time
FT103a|new_project_needs_a_key|creating calls need a key, 1.3's additions|(1.3, half of FT103) C22.3 without `Idempotency-Key` answers 400 `bad_request` and makes nothing; with a key it makes one project, and the key sent again answers that project, a replay's status the first call's or 200
FT103b|c22_other_creating_posts_need_a_key|creating calls need a key|C22.8, C22.10, C22.15 and C22.23 without `Idempotency-Key` answer 400 `bad_request` and make nothing (1.3: the other half of FT103)
FT104|ended_for_another_arms_lease_is_not_found|the runner calls (C21.4), 1.2's additions|C21.4 with another arm's lease answers 404 `not_found` and frees nothing; with a bad `ended` word and that lease, 400
FT105|record_must_agree_with_its_body|the runner calls (C21.5), the runner outcome's keys|C21.5 whose `outcome.change_set` or `outcome.try` differs from the body's answers 400 `bad_request` and files nothing
FT106|runner_body_unknown_field_refused|the general rules for the runner|each of the six runner `POST`s with a field outside its body answers 400 `unknown_field` and writes nothing
FT107|caps_refuse_manual_and_zero|the full backend's own calls (C22.6), C22.21|C22.6 for `manual` answers `refused`, `no_cap_on_manual`; C22.21 with zero or less answers `bad_request`; neither changes a cap
FT108|result_limits_held|the result upload's limits, the error document|C1 with a body over 32 MB answers 413 `too_large`; with an unknown schema, 400 `bad_request`, `schema`; nothing is stored (restated at 1.3: the test makes its project and turns `send_records` on first; with no checkout the record is the fixture's kept file)
FT109|only_red_and_blocking_alert|what the control plane does|an attribution that is not red sends no alert; nothing alerts while `change` is not in `on_triggers`; a filed attribution puts `attribution` among the project's `result_kinds`
FT110|reported_check_is_a_trigger_and_a_result_file|a check run's result file|C22.15 takes `{schema, trigger, result_file, cost_usd}` with the `pr` shape of a reported check and no viewpair; a `pr` without `number`, `branch` or `commit` answers `missing_ci_metadata`
FT111|rerun_adds_a_row_and_the_newest_is_the_checks|a check run's result file|a second bundle for the same pull request and commit makes a second row, listed first; the same bundle twice is stored once
FT112|reported_cost_counted_once|a check run's result file|a reported check's `cost_usd` is in C22.5's `reported_usd` once, and in no ledger total; C22.15 is never refused for the `ci` cap
FT113|ledger_total_is_the_months|the month's total|C22.24's `total_usd` equals the month's lines and leaves out the fixture's line of the month before
FT114|audit_rows_carry_their_keys_and_a_missed_slot_is_a_row|audit rows|every row of every audit carries `id`, `name` and `created_at`; after the clock passes a slot, the `cron` audit holds a row with `status: "missed"`; C22.19 answers a refused check by its row
FT115|consent_state_names_the_four_switches|the consent state|`GET /consent` answers the four switches, `send_records` by project, each `false` with no record, and the records newest first (restated and renamed at 1.3)
FT116a|invalid_name_sentence_is_fixed|the full backend's refusal sentences, 1.3's additions|(1.3, half of FT116) C22.3's `invalid_name` carries the contract's fixed sentence, the name in its place
FT116b|c22_7_refusal_sentences_are_fixed|the full backend's refusal sentences|C22.7's `invalid_<field>` and `no_trigger_cap` each carry the contract's fixed sentence, the field's own text in its place (1.3: the other half of FT116)
FT117|device_start_answers_a_code_and_no_filled_address|signing in, 1.3's additions|(1.3) C25 with no token answers `poll`, `user_code`, `verification_uri`, `expires_in`, `interval`, and no key that holds the code inside an address; the same answer for a team that exists and one that does not
FT118|poll_is_pending_then_two_tokens|signing in, 1.3's additions|(1.3) before the approval C26 answers `pending`; after it, 201 with one token, `mcp_token` null, `expires_at`, `team` and `by`; the token answers O3 under `cli` and `chat` (restated at 1.3.7: one token)
FT119|second_poll_ends_both_tokens|signing in, 1.3's additions|(1.3) a second C26 with the used value answers `replayed`, and the token then answers 401 (restated at 1.3.7: one token)
FT120|unknown_or_lapsed_poll_is_expired|signing in, 1.3's additions|(1.3) an unknown value, and a value past its life, each answer 409 `expired`; `team_required` is answered once with `teams`, and the next poll says `expired`
FT121|token_bound_to_its_client_word|signing in, 1.3's additions|(1.3) the terminal's token under `mcp`, `action`, `runner` and `dashboard` answers 403 `not_allowed` (restated at 1.3.7: one token)
FT122|logout_ends_the_terminals_token_and_its_pair|signing in, 1.3's additions|(1.3) one C27 with the terminal's token answers `poisson.api.logout/1`, and that token then answers 401; the token of a second sign-in of the same member still answers O3 (restated at 1.3.7: one token)
FT123|whoami_answers_a_send_only_token|signing in, 1.3's additions|(1.3) O3 with a machine token answers its tenant, `by: null` and `scopes: ["send"]`
FT124|no_token_makes_a_session_only_call|session-only calls, 1.3's additions|(1.3) every session-only call the backend serves answers 403 `not_allowed` to a member's and a machine's token, and to a bad token alike, and changes nothing (restated at 1.3.7: one token)|1|2
FT125|result_refused_without_its_project|the cloud calls (C1), 1.3's additions|(1.3) C1 for a `system.id` with no project answers `project_unknown` with the fixed sentence; with the project made and its switch off, `sending_off`; C2 holds neither afterwards
FT126|held_id_with_other_bytes_is_refused|the cloud calls (C1), 1.3's additions|(1.3) the same `id` with other bytes answers 409 `held_differs` with the held `sha256`, and the first bytes sent again still answer 200 with the first receipt, its `sha256` and `received_at` unchanged
FT127|machine_token_sends_for_its_project_alone|the cloud calls (C1), 1.3's additions|(1.3) a machine token's C1 for another project's system, and for an unknown one, both answer 403
FT128|listed_calls_are_served_or_not_in_this_version|session-only calls, 1.3's additions|(1.3) each of C28 to C41 that `GET /contract` says is not served answers 404 `not_in_this_version`, and each it says is served answers anything but that 404 to a call with the two client headers and nothing else; both forms of C41, where served, answer with neither header
FT129|replay_of_a_removed_record_is_record_gone|session-only calls, 1.3's additions|(1.3) a key replayed after its record was removed answers 409 `refused`, `record_gone`, and makes nothing (run where C36 is served)
FT130|replayed_token_post_shows_no_token|session-only calls, 1.3's additions|(1.3) `POST /tokens` replayed answers the record with `token: null`, a replay's status the first call's or 200 (run where C33 is served)
FT131|c1_says_nothing_of_another_project|the cloud calls (C1), 1.3's additions|(1.3) a machine token of one project, sending a record with another project's system id, is answered 403 whether that project exists, is on or is off; sending its own project's record under an id the other project holds, it is stored, 201, and the other project's copy still answers its own receipt; sending a key the other project's send used, with other bytes, it is answered as a first call
FT132|whoami_for_a_session_names_role_and_team|session-only calls, 1.3's additions|(1.3) O3 with a session answers `scopes` empty, `role` and `team`; with the cookie under another client word, 403; with an `Authorization` header beside the cookie, the token's answer
FT133|replay_after_the_switch_is_off_is_refused|the cloud calls (C1), 1.3's additions|(1.3) a record sent and receipted, the project's switch turned off, the same bytes and key sent again: 409 `sending_off`, and nothing new is stored
FT134|viewer_reads_projects_and_changes_nothing|session-only calls, 1.3's additions|(1.3) a viewer's session gets C22.1's list and O3, and 403 on C20's two and C22.3
FT135|device_poll_refuses_the_guest_seat_and_a_password|signing in, 1.3's additions|(1.3) C26 answers `read_only` for the viewer and `password_not_allowed` for a member who signed in by password, with no token in either answer
FT136|deleted_record_same_bytes_gone_other_bytes_stored|the cloud calls (C1), 1.3's additions|(1.3) a record sent, then deleted: the same bytes answer 409 `refused`, `record_gone`, also after the key's 24 hours, and C2 does not hold the id; the same id with other bytes answers 201 with a `received_at` of its own
KT1|mcp_server_lists_only_working_tools_and_none_starts|the MCP server starts nothing, screens and tools, 1.2's additions|it lists no tool outside the product spec's nine, and lists each only once it works (one at stage 1; `history` not while C3 is reserved); its source builds no request to O24 or O28; across a session calling every listed tool the fake backend sees neither (amended at 1.2: no tool outside the product spec's list, which is fourteen with `fix_check`, `pin`, `pins`, `production` and the agent versions tool; each listed only once it works)
KT2|open_calls_go_home_cloud_calls_go_to_cloud|two addresses, 1.2's additions|signed in, every open call reaches the home address and every cloud call the cloud address; signed out, both reach home (amended at 1.2: O2 and O3 are left out: they go to the address asked about) (restated at 1.3: signed out, a call made only at a cloud address is never sent home, and none is sent but the sign-in's own)
KT3|cloud_feature_shown_once_not_retried|showing a cloud feature|on a 402 the client shows the sentence and `next`, and sends that call once
KT4|sends_only_when_signed_in_and_on|sending only when on|with the setting off, or signed out, the fake cloud sees no `POST /results` (restated at 1.3: signed in means holding a token for that address)
KT5|sends_the_preview_bytes|the local server sends nothing|the body the cloud receives equals O43's bytes
KT6|downstream_sends_the_receipt_alone|downstream receipts|for a downstream answer nothing is sent, and the cloud receives no receipt, name, path or citation (restated at 1.3: until then the receipt alone was sent)
KT7|never_sends_content|content to the cloud|no client sends a planted prompt or output marker to the cloud address in any call
KT8|never_sends_a_key|keys stay with the user|no client sends a planted key marker to any address
KT9|unknown_tool_schema_not_read_out|tool document schemas|given a `diff` document it does not read, the client prints no verdict: for Prove's `diff` at a higher major, the backend's pin-back sentence as given; for an id of no family it reads, that the result needs a newer version
KT10|unknown_fields_ignored_unknown_words_said|unknown response fields, unknown open-list words|an extra response field changes nothing; an unknown job kind is shown as unknown
KT11|older_backend_named|older and newer backends|on `not_in_this_version` the client names the contract version it needs
KT12|local_dashboard_never_given_a_cloud_address|no cloud connection|nothing passes a cloud address or cloud token to the local server
KT13|underscore_keys_never_read|underscore keys|given a Trace document whose underscore keys are changed or removed, every client's output is the same
KT14|smallest_change_worded_only_after_a_comparison|the smallest change Prove could catch|a client shows "the smallest change Prove could catch here" from `diff/1`'s `by_event.<event>.cells[]` and only when there is a comparison; with a baseline alone it shows no per-scenario figure; "by chance" appears nowhere
KT15|middle_form_is_the_mcp_servers_own|the downstream call's body|the MCP server sends O19 `brief: true` or no trimming at all; the form without `map` only is cut by the MCP server from the whole answer, and `asked`, `counts` and `receipt` are unchanged in it
KT16|mcp_sends_its_clients_declared_name|the plan in 1.2, the maker's name stays local|a plan the MCP server makes carries the connected client's declared name in `made_by_name`, and no person's name
KT17|token_sent_only_to_its_issuer|two addresses, 1.3's additions|(1.3) with a token issued at one address and the cloud address then set to another, no request to the second carries a token; a 3xx from the cloud address is not followed, and is not said as sent
KT18|cloud_address_never_from_a_project_folder|two addresses, 1.3's additions|(1.3) a setup file, a `.env`, a coding agent's settings file and every other file in the project folder that names another cloud address change where nothing is sent
KT19|plain_http_only_to_this_machine|two addresses, 1.3's additions|(1.3) an `http` cloud address that is not this machine's loopback is refused before any connection
KT20|no_address_with_the_code_in_it|signing in, 1.3's additions|(1.3) at sign-in the client's output holds `user_code` and `verification_uri` and no address containing the code, also when the cloud answers a `verification_uri_complete`
KT21|never_polls_after_the_tokens|signing in, 1.3's additions|(1.3) the cloud sees no C26 after its 201; on `slow_down` the gaps between polls grow by 5 seconds
KT23|token_is_never_shown|the token, 1.3's additions|(1.3) a planted token marker is in no output, no log file, no address and no diagnostic of any client
KT24|refusal_shown_as_given_and_never_as_sent|storing a sent result, the error document, 1.3's additions|(1.3) for `project_unknown`, `sending_off` and `held_differs` the client shows the backend's sentence character for character; a digest that differs from its own is said as a failed send
KT25|nothing_sent_before_the_persons_yes|sending only when on, 1.3's additions|(1.3) after sign-in with the one-time ask unanswered or answered no, the cloud sees no C1 and no C2
KT27|nothing_made_while_off_is_sent_by_itself|sending only when on, 1.3's additions|(1.3) a job that ended while the send setting was off is not sent after the setting is on again, whether it came back by the command or by an edit of the file; the offer and its name still send it
KT28|a_yes_is_one_folders|sending only when on, 1.3's additions|(1.3) a yes is kept for the folder itself: given in one folder it sends nothing from an unrelated folder with the same system name and id, a copy, a second clone, a git worktree, a folder whose `.git` is a one-line file naming the first folder's store, a subfolder holding its own `HEAD` and `commondir`, or a new folder at the same path
KT29|text_from_outside_is_shown_clean|showing text from outside, 1.3's additions|(1.3) with an escape sequence in the system's id, a team's slug, a member's name, a `sentence` and C25's page, no output of the client holds the escape character
KT30|mcp_server_makes_no_cloud_call|the MCP server's token, 1.3's additions|(1.3) signed in, with sending on, a yes given and a finished job waiting, the MCP server answers every tool and the cloud sees no request from it, under any client word, nor with another cloud address, a proxy, another home and a planted keychain program in its environment; it reads no keychain item, and no file on the machine holds C26's `mcp_token`
"""


def _parse() -> tuple[Entry, ...]:
    out = []
    for line in _ROWS.strip().splitlines():
        parts = line.split("|")
        tenants, tokens = (int(parts[4]), int(parts[5])) if len(parts) > 4 else (1, 1)
        out.append(Entry(parts[0], parts[1], parts[2], parts[3], tenants, tokens))
    return tuple(out)


ENTRIES: tuple[Entry, ...] = _parse()
BY_ID: dict[str, Entry] = {e.id: e for e in ENTRIES}
BY_FUNCTION: dict[str, Entry] = {e.function: e for e in ENTRIES}
COUNTS = {"O": 135, "L": 17, "F": 144, "K": 28}  # contract 1.3
assert {g: sum(1 for e in ENTRIES if e.group == g) for g in "OLFK"} == COUNTS, "the catalogue is not what COUNTS says"
