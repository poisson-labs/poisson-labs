# What the contract leaves unsaid

Every place where a test had to send or read something the contract does not state, and every
place where a test's sentence can be read more than one way. Each row says what the test does
and where it is in the code, so a change of reading changes one constant or one test. Each test
is written to the reading given; nothing here was dropped, weakened or deferred.

Contract 1.2 takes every reading of sections A to C as its own. The sections are: A, what the
harness and the fixture need beyond the contract; B, the names a test had to choose; C, how a
test reads a sentence that can be read more than one way; D, what contract 1.2's own tests read
that its text leaves unsaid; E, the same for contract 1.3.

The row ids (A1 to E11) number this file's rows. The C rows' ids are not the contract's cloud
calls of the same form, which the cells also name (C1, C3, C22.15 and the like).

## A. The harness: what the `backend` object and the fixture need beyond the contract

| # | Unsaid | What the package does |
|---|---|---|
| A1 | The contract gives `backend` five things. Named tests need to see a file, a connection, an alert or a command line, which no HTTP answer shows | `backend` also gives `root`, `tokens`, `outbound()`, `files_touched()`, `written`, `pages`, `tool_commands()` (LOADER.md, "Beyond the five"). A backend that lacks one fails the tests that read it |
| A2 | When the backend's clock starts. The ledger's month, the 30-day commit window and a line's age need it | `fixture.json` states `clock.now`; a loader starts the clock there |
| A3 | What a `limits` value of `null` means for a starred test | no stated limit: the test runs |
| A4 | Where the starred tests get a second token | `backend.tokens`: `without_approve`, `other_tenant`, `person` |
| A5 | How an alert is seen | the fixture names a variable for the alert's address; the test listens on a loopback address put there |
| A6 | What the fixture's files are. No test can need a real tool to run: a real Prove never prints `/2` or a ninth word | the fixture's tool files stand for what the tools print; a loader files them or stands in for the tool |
| A7 | How a test puts the fixture in another state ("over three fixtures", a plan missing a key, no cron cap) | named scenes, laid over the base (FIXTURE.md) |
| A8 | How a run spends at $0 in a way a test can count on (a job to stop, a cap reached, a rate limit) | `script/upstream.json` scripts the loader's stand-in per scenario |
| A9 | Group K has no interface in the contract: how a test drives a client | a client driver (CLIENTS.md): `word`, `scripts`, `session(world, script)`, `tools()`, `source()`, eight named scripts; the fake backend ships in this package. A driver states the scripts its surface must have, and a stated script it cannot run fails the test (`clients.shown`) |
| A10 | "Byte for byte" for a tool's document carried inside a JSON answer | the same keys in the same order, every value equal, every number written with the same characters (`wire.same_document`) |
| A11 | What a "tool document" is, for OT39, OT40, OT44, OT45 | an object whose `schema` starts `poisson-prove.`, `poisson-trace.`, `poisson.system_map/`, `poisson.downstream/` or `poisson.walk_receipt/`. So O33 does not carry the `/2` document itself, only `not_read.found` |
| A12 | How OT61, OT62 and LT14 see what the backend passed the downstream command, when its output is a canned file | the loader's stand-in for the change library records the command line it was asked with, in `tool_commands()` (LOADER.md). The tests look in it for a value as an argument or inside one; the change library's own command syntax is not in the contract (C7) |
| A13 | How "OT46's run waits" is expressed, when the harness forbids a skip by hand | a gate like `needs`, in the plugin: the marker `needs_tools`, read against `GET /contract`'s `tools`. OT46 is not run until `tools` names both Trace ids. The contract also puts both ids in `tools` and OT3 holds them there, so a backend that passes OT3 has the gate open. **Stated in 1.2:** a backend names the ids it serves from a pre-release in `GET /contract`'s `tools_waiting`, and OT46 is not run while either Trace id is there. The marker is now `waits_on_tools`, read against `tools_waiting`; a document of 1.1 with no `tools_waiting` names none |
| A14 | How LT8 sees that the loader's `outbound()` records anything | one more loader member, `reach(host, port)`: the server process tries one connection to a loopback port the test listens on, and the test looks for it in `outbound()` |
| A15 | How a test meets "a check the cap refused" (FT61), which no call of the contract makes | a scene, `ci_refused`, plants one refused check in `audits/ci.jsonl`, and a full backend's loader files it in the `ci` audit as found (FIXTURE.md). C23's reading, "only rows already in the audit", now has a row |
| A16 | What a "nothing was written" test looks at (OT54, OT56, FT67, FT70, FT92) | every file under `backend.root` that is one of the fixture's or lies in one of the fixture's folders, so a file newly made there is seen; and it fails where the root does not hold the fixture's files at all (`support.fixture_files`) |
| A17 | When a backend's clock starts when it is loaded through the client's way in. The client's folder states no instant, and its tests time a trigger block at `2026-11-20T15:00:00Z` | `2026-11-20T15:04:05Z`, the instant the client's own stand-in starts at (`loader.CLIENT_CLOCK`). The loader check holds it through a lease's `expires_at`. **For the contract to state** |
| A18 | What the client's folder leaves a loader to decide: `alerts.toml` names the trigger kinds and no destination; a ledger line is `{ts, run, model, cost_usd}`, with no project and no trigger; `lease_hours` is in `caps.toml` and in `change/settings.json` | the loader checks hold nothing of an alert; `plant` is held only through C21.1's `trigger_left_usd` and `tenant_left_usd`, and through a lease's lapse; `client_folder.build` writes the same `lease_hours` in both files |
| A19 | The form of the change library's record in `tool_commands()`. The library is a function to one backend and a command to another | either form, read alike (LOADER.md, "The downstream command's record"): a command line of options, or the local loader's `poisson-graph downstream ask=<class> ask.<field>=<value> <input>=<value>`, where a tuple is written as Python writes a list. `support.passed_path` reads a full path as a quoted item inside an argument, and `support.passed_as_sent` reads the relative path as sent the same three ways. The lab's own loader, `tests/contract/local_server.py`, writes the second form and needs no change for it |
| A20 | Where Prove's store sits. Prove writes to it on every run, and LT11 and OT65 read every file under `root` | outside `root` (LOADER.md, step 3). A store inside the system's folder fails both tests with Prove's own writes |

## B. Names a test sends or reads that the contract does not give

| # | Tests | Unsaid | Frozen as | Where |
|---|---|---|---|---|
| B1 | OT19 and the sweeps | O23's body, written `{…}` | `{"cap_usd": "4.00"}` | `support.REVISE_BODY` |
| B2 | OT70, OT71 | the words O41's `part` may be | `"verdict"`. **Replaced at 1.2:** `verdict` is the only word; another answers `unknown_part` (OT109) | `support.WORDING_PART` |
| B3 | OT22 and the sweeps | the result file O42 reads has no format | the fixture's empty `result.zip`; only "an `import` job starts" is held. **Replaced at 1.2:** the file is `poisson.result_file/1`; OT114 reads the 1.2 fixture's two (`fixture_1_2/files/results/`), and the sweeps still send the empty `result.zip`, which only starts a job | `support.RESULT_FILE` |
| B4 | OT30 | the `kind` word of a comparison in a job's `result` | `comparison` | `test_group_o_1.COMPARISON_KIND` |
| B5 | OT12, OT22, sweeps | the key a setup change and a row are fetched by | a change's `name`; a row's `id` | `support.Session` |
| B6 | OT47 | the key of "the setting that turns capture on" in O36 | `setting` | `test_group_o_2.CAPTURE_SETTING_KEY` |
| B7 | OT58 | the key of O13's applied list | `applied` | `test_group_o_2.APPLIED_KEY` |
| B8 | OT67, OT68, OT91 | how a downstream answer is named to O43, its name being `null` | the `id` of O19's answer | `test_group_o_2.DOWNSTREAM_RECORD_KEY` |
| B9 | OT88, LT10, LT12, LT15, FT72 | O45's answer: the key of the code and of the link; how a code opens a session; its success code | `code`, `url`; a GET of the link (or a page with `?code=`) that sets a cookie; 201, in every group (before 1.1.1, group L held 200) | `support.CODE_STATUS`; `test_group_o_2.CODE_LINK_KEY`; `test_group_l.CODE_KEY`, `CODE_QUERY` |
| B10 | LT8, LT9 | what a Poisson host is: no domain is named | any host name holding `poisson`. Since 1.1.1, in `outbound()` a host is the name the server asked for; an address that is not loopback fails LT8 | `test_group_l.POISSON_HOST_WORD` |
| B11 | FT7 | C3's `change` | `{label, files}` | `test_group_f_cloud.history_change` |
| B12 | FT11 | the key of C9's time estimate | `estimate_s` | `test_group_f_cloud.HOSTED_TIME_KEY` |
| B13 | FT13, FT14, FT78 | the body of `PUT /consent` | `{switch, value, by}` | `test_group_f_cloud.consent_body` |
| B14 | FT14, FT78 | the body of `POST /content` | `{run, row, content: [{untrusted, text, truncated}]}` | `test_group_f_cloud.content_body` |
| B15 | FT9, FT55 to FT58, FT61, FT76, FT77, FT79 | the keys of C22.15's bundle, and of a trigger's `pr` | was `trigger`, `diff`, `files`, `cost_usd`; `pr` as `{number, repo}`. **Replaced at 1.2:** `{schema, trigger, result_file, cost_usd}`, `pr` the one shape (`number`, `branch`, `commit`, `base_branch`, `base_commit`, `title`, `url`, `merge_base`); the zip rides as standard base64 text (D27) | `test_group_f_product.CI_RUN`, `PR`; `test_group_f_cloud.ci_run`; `result_files` |
| B16 | FT51 to FT53, FT77 | the cron expression's form | five fields, `0 3 * * *` and `* * * * *` | `test_group_f_product.CRON`; `test_group_f_cloud.EVERY_MINUTE` |
| B17 | FT48, FT65 | C22.3's `repo`, `deps`, `build` values | a folder path, `[]`, `false` | `test_group_f_product.NEW_PROJECT` |
| B18 | the alert tests, FT54 | C22.12's body, written `{…, by}` | `kind`, `url_env`, `on_triggers`, `report_base_url`, `by` | `ALERTS_BODY` in both F modules |
| B19 | FT62 | the keys of C22.23's `row` | `name`, `provider`, `input_usd`, `output_usd` | `test_group_f_product.PRICE_ROW` |
| B20 | FT73, FT90, FT91, FT95 | C22.8's POST body, and how the backend learns a clone's oldest log entry | `id`, `repo`, `watch_from`, `log_oldest_at` | `test_group_f_product.CLONE`; `test_group_f_runner.CLONE_BODY` |
| B21 | FT16 | the words of "the cap command" in `next` | a string holding `cap` | `test_group_f_runner.CAP_COMMAND_WORD` |
| B22 | FT32 | where a runner's run record is read after a lapse | O30 by the `run_…` id | `test_group_f_runner.RUN_RECORD` |
| B23 | FT46 | where "its project's results" are listed | the change audit, C22.16 | `test_group_f_runner.RESULTS` |
| B24 | FT41 | the audit row's key for the attempt's number | `attempt` | `test_group_f_runner.AUDIT_ATTEMPT` |
| B25 | KT9 | the words a client shows for "needs a newer version" | the text holds `newer version` | `test_group_k.NEWER_VERSION_WORDS` |
| B26 | KT10 | how "shown as unknown" reads | the text holds `unknown` | `test_group_k.UNKNOWN_WORD` |
| B27 | KT1 | what "its source builds no request to O24 or O28" is read from | no source file holds `/start` or `/stop` as a path part | `test_group_k.STARTS_OR_STOPS` |
| B28 | LT9 | what makes an address of a Poisson host a cloud address, and not the link to a Poisson page the contract says the dashboard carries | an http(s) address of a Poisson host whose path starts `/api/`, as every backend's does. The cloud token and cloud host the test offered are looked for in every file as well. **For the contract to state** | `test_group_l.CLOUD_ADDRESS` |
| B29 | OT56 | the key and the form of a pending change's hunk in O13 ("each a hunk, its evidence, and `alters`") | `hunk`, text in unified diff form: a line added starts `+`, a line removed `-`. **For the contract to state** | `test_group_o_2.HUNK_KEY` |
| B30 | KT11 | the words a client shows for "says the backend is older" | the text holds `older` | `test_group_k.OLDER_WORD` |
| B31 | FT47, LT15 | the key by which a system names the project it belongs to, and the form of its value | **Stated in contract 1.1 final:** `project`, `{id, name}` of a project C22.1 lists, on O6 and O7, always present, `null` on the local server. FT47 holds exactly those two keys; the id alone or the name alone fails | `test_group_f_product.SYSTEM_PROJECT`, `systems_name_their_projects` |
| B32 | FT97 | the words of "the cap command" in the `next` of C22.7's `no_trigger_cap` refusal | a string holding `cap`, as B21 | `test_group_f_product.CAP_COMMAND_WORD` |

Found by content, with no name invented: O3's scopes and feature words; C22.5's entry
for a kind; C22.25's holder; C22.7's fields (at the top or under `settings`); an audit
row for a set (any item holding the set's id); the run record's ending word; the
alert's four lines.

## C. Sentences that can be read more than one way

| # | Test | The reading frozen |
|---|---|---|
| C1 | OT2 | "every call" is every open call that needs a token; O1, O2 and O46 never read one |
| C2 | OT16 | "then by `id`" gives no direction: ids within one `created_at` are all ascending or all descending |
| C3 | OT44, OT90 | "no number except counts of records, costs and times": outside a tool's document every JSON number is a whole, non-negative number, and every `_usd` is a money string |
| C4 | OT9, OT12 | "every record" is systems, plans, jobs, runs and comparisons, and row ids for OT12 |
| C5 | OT31 | "its record" is the comparison fetched by the job's name, with `stopped: "cap"` |
| C6 | OT50 | `max_bytes` over 20,000 is held as an error document; the contract gives no word |
| C7 | OT60 | "`ran` is a command in DWN1's syntax" is held as one non-empty line; DWN1, the change library's own definition of its downstream command, is not in the contract |
| C8 | OT72 | `runner` is left out of "any client word but `dashboard`": the contract answers it `not_allowed` first |
| C9 | OT73 | the "token names a person" half runs where the loader gives such a token or O3's `by.name` is not `null` |
| C10 | OT87 | "none of the fixture's tool names in clear" is held over the whole preview. Under `tool_names: keyed`, `runs[].where` is sent as `null`, and OT87 holds that for every run. The fixture's steps are no longer named as tools are, so the test does not rest on that accident. **Stated in contract 1.1 final** |
| C11 | OT92 | the plan's name is also the comparison's own `name`, so it is refused only outside a `name` field |
| C12 | OT79 | the "not a git checkout" case is a run the backend starts in the `not_git` scene |
| C13 | LT15 | "every call of C21 and C22" includes C22.31: O20 with `kind: "onboard"` answers `not_in_this_version` on the local server |
| C14 | LT9, FT14 | "holds no cloud token" and "stores nothing" have nothing to look at: held as no Poisson-host address and no token the test offered; refused twice alike with `GET /consent` unchanged |
| C15 | LT10, FT60 | "asks no other origin": every `src`, `href` of a stylesheet or script, `url()`, `@import` and absolute address in served HTML, CSS and JS. A plain link (`<a href>`) and an XML namespace are not a request |
| C16 | LT13 | every record's `install` equals the fixture's, also for a request sent with another `X-Poisson-Install` |
| C17 | LT7 | "refused" is any status of 400 or more, or a closed connection |
| C18 | FT4, FT13, FT96, FT73 | the refusal's word is not given: FT4 `unknown_field`; FT13 `bad_request`; FT96 status 400; FT73 400 or 409 |
| C19 | FT10 | the clash is made with two plans from two sender installs that get the same name. A full backend numbers plan names for each sender install, so two installs' first plans share a name. **Stated in contract 1.1 final** |
| C20 | FT76 | the sender's install on a result sent to C1 is read from C7's timeline item |
| C21 | FT77 | the scheduled run is made by a schedule of every minute and `advance(120)` |
| C22 | FT55 | the `worse` comparison is one reported through C22.15 |
| C23 | FT61 | the "check the cap refused" half holds only refusal rows already in the `ci` audit; the contract names no way to make one. Since 1.1.1, the `ci_refused` scene plants one (A15), and the row's comment is asked for by the row's `name`, or its `id` where it has no name |
| C24 | FT64 | "completes the run `lost`" and "records `by`" are read from the release's answer or the change audit row |
| C25 | FT65 | "a project that has none yet" is one just registered by C22.3 |
| C26 | FT69 | the view rules the sentence names (LST12's) are not in the contract: the view's `spent_usd` figures equal C22.5's |
| C27 | FT94 | `sources` never set: the key is required, `null` or `[]` either. `lease_hours` is not held to `null` (the contract gives it a default of 12) |
| C28 | FT52, FT53 | C22.10 answers 201 for a plan made |
| C29 | FT67 | on a backend whose token names a person the test holds nothing, as the contract's own parenthesis says |
| C30 | FT39 | "`arm_stopped` alerts as a cap stop": it alerts once with its fixed sentence; how a cap-stop alert differs is not said |
| C31 | FT24 | `queued_behind` is a non-empty string; C21.2 answers a lease's id and no name |
| C32 | FT42, FT36 | "marked interim in the report": the report holds `interim`. Line 4, "the link": an http(s) address |
| C33 | FT18, FT23 | each holds over more than one scene, so each starts its further backends inside the one test |
| C34 | KT1 | "lists each only once it works": no tool outside the nine, `history` not while C3 is unserved, and no listed tool meets `not_in_this_version` |
| C35 | KT11 | "names the contract version it needs": the text holds the version the client sent in `X-Poisson-Contract` |
| C36 | KT6 | "no name, path or citation": the system's, a part's or a tool's name, a cited file, a folder path, the path marker, or the envelope's `citations` or `asked`. Since 1.1.1, not the key `walk`: the receipt has a key of that name of its own (the walk's id), so no client could pass |
| C37 | KT14 | the fixed phrase is held, present after a comparison and absent with a baseline alone; the figure's own format is not |
| C38 | group K | a test whose client is not among the drivers given (KT1 and KT15 with no MCP driver) holds nothing for that run; nor does a script a driver does not state (A9) |
| C39 | KT4 to KT6 | the fake cloud serves C1, C2 and C5 though 1.1 reserves them: the tests cannot be exercised otherwise |
| C40 | FT18, FT19, FT23, FT49 | "the ledger's whole total" (in `tenant_left` and an arm's ceiling) is the calendar month's, in UTC: every line timed within it, whatever its project, trigger or run (`Fixture.ledger_total`). The fixture holds one line of the month before. **Stated in contract 1.1 final.** **Stated at 1.2:** C22.24's `total_usd` is the calendar month's; FT113 holds it |
| C41 | OT80 | O44's "ordered by scenario and then seed" is by the scenario's name, alphabetically, then by seed. **Stated in contract 1.1 final** |
| C42 | OT3, OT7, OT9, OT11, OT27, LT2, LT4 | only `schema`'s place is fixed. The order of an object's other keys is not checked: the five error keys, the six record keys, `by`'s two, the cloud-feature document's five, `limits`' two. **Stated in contract 1.1 final.** This is of answers. Of requests, no key's place is fixed, `schema`'s among them (C67) |
| C43 | FT52, FT53, FT58, FT77 | a schedule slot that `advance` moved the clock past is recorded as missed, and is not run. So C22.10 for that slot still answers a plan (FT52). **Stated in contract 1.1 final.** Still unsaid: FT77 moves the clock to a few seconds before the next slot and waits for a job the schedule started, for 125 seconds: the contract names no beat for the scheduler, and a schedule of every minute cannot be kept by a beat longer than a minute |
| C44 | FT64, FT67 | `by` is required on C22.32, the confirm (FT67 as written), and optional on C22.26, the release (FT64 no longer asks for a 400 without it). **Stated in contract 1.1 final** |
| C45 | OT69, LT3 | while C9 is reserved, O20 with `where` `hosted` or `cheapest` answers 404 `not_in_this_version` on a full backend (OT69, by the loader's `kind`), and 402 on the local server (LT3). **Stated in contract 1.1 final** |
| C46 | OT3 | `max_bytes` is `null` for every call but C1 and C22.15 (the contract's "else `null`"); for those two it is a whole number above zero on a backend that serves the call, and either that or `null` on one that does not. `contract` is `1.<n>` with n at least 1 |
| C47 | OT7, OT74 | what a call answers that lacks a header the contract says every call carries: with no `X-Poisson-Client`, or no `X-Poisson-Contract`, 400 `bad_request` (OT7); an open creating `POST` with no `Idempotency-Key`, 400 `bad_request` and nothing made (OT74). **Stated in contract 1.1 final**, `GET /health` and `GET /contract` among the calls. Which calls are asked is the package's choice: OT7 asks O6, and O1, O2 and O46, which need no token, each with no client word, with no contract version and with neither; OT74 asks every open `POST` that makes a record (C48's six). Since 1.2 held: a C22 creating `POST` with no key (FT103), and a path outside the contract's calls with no header (OT93) |
| C48 | OT72 | "a `POST` that creates a record" is O8, O11, O20, O23, O24 and O42: each makes a system, a plan or a job. O24 and O42 are not sent from the `mcp` client, which the contract refuses first; O8 and O11 neither, their scope not being said |
| C49 | OT33 | "oldest first" has no field to read: held as the lines read while the job ran being the first lines of the finished log, and as any time every line carries never running back. A log with neither fails, as it shows no order |
| C50 | OT34 | "counted apart": `failed_not_agent` is exactly a third of `episodes_total`, as the script fails every third conversation and tries none again (FIXTURE.md), and at least two |
| C51 | OT15, FT58 | what makes an item the same item on another walk: its `id`; a comparison's row pair by scenario and seed; else the item whole. A page before the last may be short of `limit`; the contract asks only that `limit` be honoured |
| C52 | OT61 | the contract's "when a core part last changed" names no part: held as the instant of some commit of the repo's git log being in the command, written as the contract's UTC string, with `+00:00`, or as whole seconds. **Stated at 1.2:** "core part" is the change library's word, and the backend passes a commit's instant and never decides which parts are core |
| C53 | FT78, FT14 | C20's `GET` names no key for a switch's own value: a switch stands as its newest `poisson.api.consent/1` record says. **Stated at 1.2** (FT115). "Refused twice alike": the same status and the same error document |
| C54 | FT36 | "line 2 is never a comparison's headline": line 2 holds the gate's word, the report's first sentence, and no other letter or digit |
| C55 | FT59 | "C22.17's verdict word and sentence" are the report's own: a `verdict` and the sentence outside any tool's document the report carries |
| C56 | OT89, FT71 | "names every field": as a word of its own, not as letters inside another word |
| C57 | KT14 | "no per-scenario figure" with a baseline alone: no line shown holds a scenario's name beside a number |
| C58 | LT6, LT11 | LT6 fails on a machine with no address but loopback: nothing there can show the server refuses another interface. LT11 fails a `written` pattern wide enough to take a file no local server writes, and a file changed outside `root`. **Since 1.1.3 (recorded under 1.1.5; LOADER.md, "LT11's two mends"):** one of the `registration` kind's patterns must end `.poisson/lab/registration.json`, not every one, since a server may keep more files as its record of a system; and a `root` that is the work folder itself holds everything under it. `files_touched()` leaves out a loader's own stand-ins' folder |
| C59 | FT98, FT94 | "400 `bad_request` naming the field": where the field is named | **Stated in contract 1.1 final:** the reason is `invalid_<field>` and the field's name is in the sentence. FT98 holds both for every case; FT94's whole-second refusal carries the same reason. A wait shorter than the quiet period names `longest_wait_s` |
| C60 | FT98 | "`longest_wait_s` shorter than `quiet_s`", when a `PUT` carries one of the two: a `PUT` keeps what it leaves out | **Stated in contract 1.1 final** (the contract: "judged on the settings as the `PUT` would leave them"; FT98's sentence names "`quiet_s` set in an earlier `PUT`, and in the same one"). Beyond the sentence, by the same rule: `quiet_s` alone moved past the `longest_wait_s` that stands is refused too, and its reason is `invalid_longest_wait_s`, the field the contract names for the shorter wait, though the `PUT` did not carry it. Equal is taken. With either unset nothing is held |
| C61 | FT98 | "plain decimal text": which texts are not | a sign (`-0.05`, `+0.05`), an exponent (`5e-2`), two points, a letter (`five`), as FT98's sentence names, and a comma (`0,05`), which the contract's "digits with at most one point" refuses. Also beyond the sentence, by the contract's "below 1": `pairs` and `lease_hours` at -1. **Stated at 1.2:** `.5` and `5.` are refused (FT98 holds them since 1.2.0), and the contract states no bound on `q`, `power` or `accepted_change` |
| C62 | FT98 | "an event of a third `kind`" | another word (`warning`, `latency`), alone and beside a good event; the reason is `invalid_events`. **Stated at 1.2:** an event with no `kind` answers `invalid_events`; FT98 holds it |
| C63 | FT99 | "a `PUT` without `by`" | **Stated in contract 1.1 final:** 400 `bad_request`, nothing changed. The key is absent; held on a backend whose token names no person, as FT67 is (C29). The contract gives no reason word, and none is held. **Stated at 1.2:** `by` as `null` or as empty text is no `by`; FT99 holds both |
| C64 | FT97 | what a `PUT` may do while there is no change cap | `enabled: true` is refused alone and beside other fields, and none of those fields is written; a `PUT` that sends `enabled: false`, or leaves it out while it is false, is taken |
| C65 | FT100 | what C22.3 does with a name that is not its own slug (`CS Returns`): register it under its slug, or refuse it | **Stated in contract 1.1 final:** it refuses, 400 `bad_request`, `invalid_name`, and makes nothing; the backend never makes a slug. FT100 holds it for the six ways its sentence names and for a name as a person types it. Not held: that a backend keeps a typed name as `title`, which is outside the contract |
| C66 | FT47 | which listed project a system belongs to. 1.1 final says each system's `project` is `{id, name}` of a project C22.1 lists (O6), and no longer that the two calls list the same records | the project of the system's own name; and the two lists hold the same names. **Stated at 1.2:** each project has one system sharing its slug; FT47's sentence says it |
| C67 | FT86, FT89 | "request key order is not checked anywhere": what is sent to see it | **Stated in contract 1.1 final** (FT86's "in any order"). Sent: C21.5's `outcome` with its keys sorted and reverse-sorted at every depth, `schema` not first; a try whose trigger block is written in another order, and a later call of that try with the block in the first order, which is the same block and not `trigger_differs` (FT89 holds that beyond its sentence). A result record sent to C1 is not reordered: its bytes are stored and answered as they came |
| C68 | OT92 | "accept `started_by: null` for a run nobody started" | the run the job made must say `person`; a fixture run whose `started` is `null` may say `person` or `null`, and nothing else. OT91 holds the stricter rule, `null`, for the same run. Not held here: which of the two the baseline says |
| C69 | OT92 | "skip `setup` when it looks for `client`" | only the path `setup.model.client` of the record is let through, the one the contract names; a `client` key anywhere else in the preview, inside `setup` or out of it, still fails |
| C70 | OT20, OT25 | "`estimate_usd` is the sweep document's `cost.total_usd`" | OT20 holds the equality as decimals for the `compare` plan; OT25 holds only that the `over_cap` plan has an estimate and that it is over the cap. The fixture has one sweep document, so every plan estimates $0.48 whatever its scenarios; its `cost.cap_usd` is the `compare` plan's cap and is not held equal to another plan's. Not held: `null` where Prove gives no cost (the fixture always gives one) |
| C71 | LT15 | which test holds that a system's `project` is `null` on the local server. The contract states it and names no group O or L test for it | LT15, whose sentence does not say it: the local server serves no call of C22, so it has no projects, and every system of O6 and the system of O7 carries `project` and it is `null`. **Named at 1.2:** LT15's sentence now says it |
| C72 | OT22 | "change nothing", when the first O13 may apply a citation-only change, which writes the setup (a fix found running the local server, in 1.1.2) | the setup "as before" is the setup once O13 has been read: OT22 reads O13 before O9. The catalogue's row held this reading until 1.1.3, where every row is the contract's sentence; OT20's and OT92's readings are C70, C68 and C69 |
| C73 | FT100 | what "every project's `name`" is asked of, and whether a slug is taken | C22.2, C22.7 and C21.7 are each asked by name and by id, and answer the one text C22.1 lists; the systems list is unchanged too after a refused name (the contract: "makes nothing"); afterwards C22.3 given the slug `cs-returns` answers 201 with that `name`, so a backend that refuses every name fails. Not held: a length limit, which the contract does not state |
| C74 | FT80, FT38 | what else of C21.4's and C21.5's order of checks is held | FT80: for a lease that does not exist, a bad `ended` word answers 400 and a good one 404 (FT31's case). Since 1.2 held by FT104: a bad word with another arm's lease (400) and a good one (404); a body that is wrong in another way (a number as `run`) before the lease. FT38: the three unlisted keys are `set`, `pins` and `headline`, each 400 `unknown_field` with no reason held |
| C75 | OT55 | "`[depends]` keys included": which keys the text is looked at for, now that the file is the change library's form | a `[depends.<part>]` table for each part the manifest names, each part's paths, the agent's table named as the system is, a `kind` and a `cited` key, and one `[[scenarios]]` table for each scenario. The equality of the text with the file's bytes is held as before, and holds more than these do; they say the file a backend is handed is the library's kind of file. Not held: any key the library does not read (`[entry]`, `[model]`, `[capture]`, `[outcomes]`, `[[rules]]`, `[sweep]`, `[cloud]`), which are the lab's and are in the file unchanged |
| C76 | OT56, OT58 | what a pending change looks like on a setup file in the library's form | neither test reads a table's name or a key: OT56 holds the lines the accepted hunk adds and removes, OT58 the cited `file:line` that moved. The line that moves in the `setup_pending` scene (`agent/tools.py:21` to `:26`) is the citation in the comment of a `[[rules]]` line, as it was; the `cited` lists of the `[depends]` tables cite other lines, so the moved citation is in the file once and one hunk moves it. Not held: whether a citation-only change may be one outside a `cited` list (for the setup format to say) |

## D. What contract 1.2's tests read that its text leaves unsaid (1.2.0)

Each row is written to the reading nearest the contract's words. All 48 rows of 1.2.0 stand as
written, for the contract to state at its next minor version. Where a row and the contract differ,
the contract holds.

| # | Test | Unsaid | Frozen as |
|---|---|---|---|
| D1 | OT70 | "holds no number at all": what counts as a number | no digit, and none of the number words the lab's words layer bans (`poisson_labs.words._text.NUMBER_WORDS`: `zero` to `twenty`, the tens to `ninety`, `hundred`, `thousand`, `dozen`, `half`, `twice`, `double`, `first` to `tenth`), as whole words in any case (`test_group_o_2.DIGIT`, `NUMBER_WORDS`). The faithful scene's sentence is the 1.2 scene `wording_plain`: a list the stand-in says as given, "The verdict is higher." (the local loader takes a list in one line). A number and a verdict word are planted apart on that sentence (`wording_plain_adds_number`, `wording_plain_adds_word`); the copy of the tool's sentence, which holds numbers, comes back `null` |
| D2 | OT93 | which calls each step of the order is asked of | an unknown path (`/no-such-call`) for the path; O6 for the two headers; O24 and O12 from `mcp` with a body that is not JSON for the client word. `X-Poisson-Install` is not one of "the two client headers" |
| D3 | OT94 | "the record as it stands now" | the replay's `status`, `ended_at`, `stop_reason`, `result` and `progress` equal O26's at that moment, and the status has moved on from the first answer's; "another call" is O20 sent with O24's key |
| D4 | OT96 | which list items have a record "fetched alone" | O6 by O7, O21 by O22, O25 by O26, O29 by O30, O32 by O33 (the first three items of each), and a row of O38 by O39. O13's changes and O27's lines have no call of their own |
| D5 | OT97 | "the fixture checkout's" branch; "the folder" | the branch of `repo/history.json`, `main`; the folder is the system folder's full path as text, looked for in every string of O6's item and O7 |
| D6 | OT99 | how a test makes Prove unable to scope scenarios; how "never one more" is seen | the 1.2 scene `one_scenario`, whose flag `scenario_filter: false` makes a loader's stand-in Prove refuse a `name=value` word on its command line (LOADER.md, 1.2); since 1.2.1 the plan is ready and its job runs, and the scenarios of the job's run are read from O38's rows of the comparison's `runs.after` |
| D7 | OT100 | "registered under its slug"; what O10 answers for a slug no system has | the folder's name in lower case, every run of other characters one dash (`bare-agent`); O10 answers 200 with its `problems` list, whatever it holds |
| D8 | OT101 | where "O43's preview for the plan's run" is looked at | the previews of the comparison the plan's job made and of each of its runs |
| D9 | OT105, OT46 | how "the tool was run with that ratio" is seen; the ratio | a command in `tool_commands()` since the call holds `1.7` as an argument or as the value of one; OT46 asks O37 with a `max_mde_hr` of `1.5` |
| D10 | OT106 | a well-formed `timings_of` value; the reason of a twenty-first | `<O38's config_hash>:<O38's replicate>`; the twenty-first answers 400 `bad_request`, its reason not held |
| D11 | OT107 | `checkout` "as the fixture has them" | on the base fixture `git: true`, `shallow: false`, `here` the registration's `here`; in `not_git` only `git: false` is held |
| D12 | OT108 | `steps` and `ended_at_step` from the fixture | `steps` is the count of the capture row's steps; `ended_at_step` the place, from 1, of the step its `ended_at` names, `null` where that name is not among them |
| D13 | OT109 | what "`lines` with no model" holds | a non-empty list of non-empty strings; their words are the lab's words layer's and not held |
| D14 | OT110 | `planned` and `cap_usd` | `planned` a whole number; `cap_usd` equal, as a decimal, to the plan's cap |
| D15 | OT111 | Trace's rule, to the character | `poisson_trace.steps.written_id`: `sha256:` and the first 16 hexadecimal characters of the digest of the id's UTF-8 bytes. A served span is matched to its stored one by kind, name and start. The 1.2 scene `span_ids_long` stores the root span's id at 100 characters, so its children's `parent` names it, and one id holding a tab |
| D16 | OT112 | "the seven keys" | exactly `schema` (`poisson.lab.proposal/1`), `system` (the system's name), `text`, `blocks`, `recordable`, `keys`, `read`; the key marker is looked for in the job (O26) and the jobs list |
| D17 | OT113 | how a test makes a file "unaccepted" and one "with problems"; Prove's figures | a line added to the setup file after it was accepted (`setup_unaccepted`), and an unclosed table (`setup_invalid`), each laid by a 1.2 scene's `appends`; `next` is exactly `poisson approve <plan>`; the figures are the sweep document whole, `estimate_usd` and `episodes` not `null` |
| D18 | OT114 | what `imported` holds | exactly `sha256` (the file's digest), `at`, `pr` (the manifest's) and `started_by`, on the comparison and its two runs, each with `started: null`; O40 is asked with `X-Poisson-Content: yes` |
| D19 | OT117 | "a comparison beyond the ten" | held on the local server only (the loader's `kind` is `local`), as the contract says of O32 |
| D20 | OT118 | "a run the lab did not make"; "a folder gone" | a run whose Prove id is the 1.2 scene `foreign_run`'s, an entry added to Prove's `runs` with no `cost_usd`; a copy of the fixture's `second/` outside the root, registered by O8 and then deleted |
| D21 | OT119 | the experiment plan's body | the lab's experiment plan: `arms` `{b: {kind: model, model: gpt-4.1-mini}}`, `max_mde` `0.1`; the reason is `not_ready.reason` |
| D22 | OT72 | O51's, O55's and O58's bodies | the 1.2 fixture's: a pin of `cs-agents-fix-11`'s recording, a read of `traces.jsonl` by the `otel` reader, a case of the first failure of a read the test makes. Each joins only where `GET /contract` says it is served |
| D23 | LT16 | "answered as the dashboard's" | O6 answers 200, and O45, which answers `chat` and `cli` a code, answers 403 `not_allowed` as it does the dashboard; the call carries the cookie and no token. A call of a session that changes something is not used: the local server asks such a call to name `dashboard` itself and come from its pages, which the contract neither states nor forbids |
| D24 | KT16 | how the test knows the connected client's declared name | `clients.World.client_name`, the name the driver's MCP client declares when it connects (CLIENTS.md, 1.2); the fake's O3 names a person (`fx.markers["person"]`), never to be sent |
| D25 | OT44 | which objects are "Prove's `runs` entry" | an object equal, key for key and number for number, to one of the fixture's `prove/runs.json` entries |
| D26 | OT22 | "O8 is not among the calls refused" | O8 from `mcp` for the system's own folder answers 200 with the same system, and changes nothing |
| D27 | FT9, FT55 to FT58, FT61, FT76, FT77, FT79, FT110 to FT112 | how C22.15's JSON body carries a zip | `result_file` is the zip's bytes as standard base64 text. The manifest `pr` the lab's GitHub check writes differs from the contract's; the tests follow the contract |
| D28 | FT111 | "the same bundle sent twice" | two sends of the identical body, each with its own `Idempotency-Key`; the second answers the first record's id and makes no row |
| D29 | FT110 | "no viewpair"; a file in one folder | a `viewpair` key beside the bundle answers 400 `unknown_field`; a result file in one top-level folder is read as one at the root |
| D30 | FT116 | `{value}` and `{rule}` in the sentences | the value as sent (text as is, a number as JSON writes it); the rule word for word only for `quiet_s` at 0, the contract's own example, elsewhere non-empty and ending with a full stop; "such as cs-agents" literal |
| D31 | FT108 | "32 MB" | 32 MiB; the test sends 32 MiB and one byte, over either reading |
| D32 | FT102 | "a name with a capital" | `Cs-agents`, the fixture's slug with its first letter capital |
| D33 | FT101 | "a first call of that try with another block" | C21.2, whose key no call of the try holds yet |
| D34 | FT109 | the refusal that does not block; where `result_kinds` is read | `nothing_to_test`; C22.2 |
| D35 | FT112 | "in no ledger total" | C22.24's `total_usd` and `lines` do not move |
| D36 | FT114 | "after the clock passes a slot" | a daily 03:00 schedule and `advance(86400)`; the missed row carries a UTC `slot` |
| D37 | FT115 | "newest first" | held with the clock moved 5 seconds between the `PUT`s; records of one instant have no stated order |
| D38 | FT103 | "makes nothing" | the projects, the clones, the plans, the `ci` and `cron` audits and the prices are as before |
| D39 | OT122 | O51's body for a fix's recording; the refusals' status | `{from: <the fix's name>, scenario, seed, to}`; each of the four is 409 `refused` with its word in `reason` |
| D40 | OT122 | where a `pin_check` job's `check` is | a key of the job's own record as O26 answers it once ended, not under `result` |
| D41 | OT122 | "writes only under the pins folder" | every file new under the root has `pins/<pin name>/` in its path, none is under `repo/`, and the record's `folder` holds `pins/<pin name>` |
| D42 | OT123 | the read job's `result`; O58's `conversation` | `{kind: production_read, id, name}`, `name` the read; the read's own number `n`, as O57's failures give it |
| D43 | OT123 | where "no body holds the planted customer text" is looked | every answer and every job log page of the test; the case a person kept is not looked at |
| D44 | OT115 | "nothing is made" | O52's, O56's and O63's lists and the jobs list as before, and no file under the root's `pins/`, `production/` or `tags/` made or changed |
| D45 | OT124 | "the same id from two installs"; the digest | a second backend over the same fixture with another `install`; O62's `digest` equal to the fixture's, by the agent version's digest rule (keys sorted, `,` and `:` as separators) |
| D46 | OT124 | O64's body and answers | `{agent_version: <reference>, move, by}`; made 201, left 200 with the same tag `id`, moved 200 with `moved_at` set and the same `id`; a move without `move` answers 409 `tag_taken` |
| D47 | OT116 | the names in an unserved call's path | `cs-agents-fix-11`, `cs-agents-experiment-3`, `cs-agents-pin-1`, `cs-agents-read-1`, `cs-agents-case-1`, `here`, `v1`, `cs-agents-board-1` |
| D48 | OT120 to OT124 | how the 1.2 families' records reach a backend | the 1.2 fixture's `fixes.json`, `experiments.json`, `pins` block, `production.json` and `versions.json`, filed by the loader as found, as comparisons are (LOADER.md, 1.2) |
| D49 | OT75 | which `_usd` fields are "the backend's own" in a run made while the test ran | since 1.2.2 a run's `prove`, Prove's `runs` entry carried whole, is a tool's document whoever made the run: a dict under a `prove` key holding Prove's `run_id`. Until 1.2.2 only the fixture's own entries were left out, so a run a job made during the test had Prove's `cost_usd`, a number, read as the backend's money (it was not yet listed on the laptop when O29 was read; behind the team container's loader it was) |
| D50 | FT59 | where "no other verdict word under `verdict`" is looked | since 1.2.2, outside any tool's own document, as the test's sentence says, the same walk its first two checks take. Until 1.2.2 the last check walked into Prove's `diff/1`, which in Prove's own layout carries a `verdict` in every cell (`unchanged`, `safer`, …), so any backend carrying Prove's real document failed it |
| D51 | OT125 | how a model call is seen; `kept` on the first answer | the loader's `wording_calls()`, counted (LOADER.md, 1.2.13); `kept` is `false` on every answer that did not come from what was kept (since 1.2.13) |
| D52 | OT126 | which `[[hosts]]` row is `for` `model`; where the cap line is said | the row named for the provider of the setup's `[model] client` (`openai` in the fixture), every other row `tool`; the line anywhere in the plan's answer, as a string or inside one (since 1.2.13) |
| D53 | OT127 | "the same system and commit" | a second plan of the fixture's system on the same checkout, made by `action` while the first one's job runs (since 1.2.13) |
| D54 | OT128 | how the setup file changes after the plan | one comment line added at the end of `repo/poisson.toml` under the backend's root (since 1.2.13) |

## E. What contract 1.3's tests read that its text leaves unsaid (1.3.0)

| # | Where | What is unsaid | The reading |
|---|---|---|---|
| E1 | FT2 to FT5, FT96, FT125 to FT136 | what C1 answers for an `Idempotency-Key` that is missing, malformed, or not the body's digest | not held. Every send of a test carries the body's SHA-256 as its key, but where the test is about the key: FT3 and FT131 send the same bytes, or other bytes, under another key, and hold only what the contract says of them |
| E2 | FT136 | a deleted record's same bytes under a new key | that they are not stored and are answered an error; which error is held for the first key alone |
| E3 | OT129 | which part of a backend is made to fail, and how | the loader's `unhealthy()` (LOADER.md); the test holds the answer |
| E4 | OT130 | where "nothing else of `started`" is looked | `started` and `merge_base` anywhere in the record; `trigger`, `client` and `title` at its top and in each run, since a tool's own document inside it may use those words for something else |
| E5 | OT131, and the skips | which open tests a backend with no checkout runs | those of O1, O2, O3 and O46 and of the wire (`plugin.WITH_NO_CHECKOUT`); OT72 and OT74 hold their rule there on whatever creating call is served |
| E6 | OT132 | how a job is made to fail with part of a run kept | the loader's `fail_after(1)`; the job ends `failed` with one conversation done |
| E7 | OT132, OT135 | the ways a record can be asked for | by the made comparison's or run's name, by its id, and by the record's own `res_` id, each with the job's system. With no `system`, the `res_` id is not asked: the contract does not say O43 takes it there |
| E8 | FT47a, FT103a, FT125 | the projects a backend starts with | any: each test holds what it adds beside the ones there |
| E9 | FT117 | "answers the same whether the team exists" | the whole answer but `poll` and `user_code`; how long either took is not looked at |
| E10 | FT121, FT124 | the refusal of a token under another client word, or on a session-only call | the error word, `not_allowed`; no reason word is held |
| E11 | FT127, FT131 | "the same answer" | the whole error document equal, its sentence with it |
| E12 | `calls.py`, C35 and C36 | the kind of the lists `GET /installs`, `GET /exports` and `GET /deletions` answer | each is marked a list; no test reads its kind or its items |
