"""The shared tests of the Poisson lab's API contract.

Written for contract 1.2; before that, for contract 1.1. See README.md, LOADER.md and FIXTURE.md.
1.1.1 is the same contract, with the tests corrected.
1.1.2 is contract 1.1 with FT97 added, FT47, FT74, FT86, FT89 and FT94 changed, and the client's
way in added to the loader interface.
1.1.3 is contract 1.1 final: 222 tests, FT98 to FT100 added, each row the contract's own sentence.
1.1.4 is the same contract: the fixture's map, `declared` and downstream envelopes are the change
library's own documents, as poisson-graph 0.1.0 printed them, and OT61, OT83 and KT6 read its keys.
1.1.5 is the same contract: the fixture's `repo/poisson.toml` is a setup file that library accepts, and
the map, `declared` and envelopes are what it prints for the fixture itself; OT55 reads the file's
tables as the library names them, and LT11's two mends are recorded (LOADER.md).
1.1.6 is the same contract: the local server's record of a system gains two files, the setup step's
`.poisson/lab/basis.json` and `.poisson/lab/accepted.toml`, named where the loader's `written`
is described for LT11 (LOADER.md). No test changed.
1.1.7 is the same contract: the fixture's setup files are `poisson.setup/2` files that the open
harness's loader accepts as well as the change library, and the local loader's stand-in Prove no
longer stops a sweep for cost; see LOADER.md, "1.1.7".

1.2.0 is contract 1.2: 272 tests, 50 added (OT93 to OT124, LT16, FT101 to
FT116, KT16) and 14 amended (OT3, OT20, OT22, OT46, OT69, OT70, OT92, LT11, LT15, FT47, FT98, FT99,
KT1, KT2), none removed or renamed; the changelog is README.md, "Changing a test". It carries
everything 1.1.7 changed.
1.2.1 is the same contract with OT99's first half restated to the runs layer: a plan naming
scenarios a Prove with no filter cannot scope is ready, and its job runs
exactly those scenarios. No test added, removed or renamed; see README.md, "Changing a test".
1.2.2 is the same contract: the fixture's `diff/1` in Prove's own layout and Trace's
documents in Trace's, a stand-in provider behind the lab's gateway for the local loader (OT31, OT110),
and OT75 and FT59 read as their sentences say. No test added, removed or renamed; see README.md,
"Changing a test".
1.2.3 is the same contract: the thirteen tests that compare `slow`, `flaky` or
`reaches_cap` first run a baseline of the scenarios they plan, since a comparison whose baseline did
not run every scenario it covers is not ready (as OT31 and OT110 hold), and the fixture's stored
`check/1` documents in Prove 0.5.0's own layout, with
`passed`. No test added, removed or renamed; see README.md, "Changing a test".
1.2.4 is the same contract with the change library under its new name: the
distribution `poisson-graph` (was poisson-upstream; 0.1.0 on PyPI), its downstream package
`poisson_graph.downstream`, its command `poisson-graph`. The package's words, the fake's `ran`
line and the harness's commands say so, these notes of earlier versions included. The fixture's
documents, and the names of its folders and manifest keys (`upstream/`, `script/upstream.json`,
`tools/upstream/`), are unchanged. No test added, removed, renamed or changed; see README.md,
"Changing a test".
1.2.5 is the same contract: the fixture's `where/1` and `compare/1` are what the real
poisson-trace (0.2.0) prints for the fixture's own rows in a real Prove store, with the setup's
failures named as `--event`, and the planted underscore keys after Trace's own. `where/1` gains
Trace's `declared`. No test added, removed, renamed or changed; see README.md, "Changing a test".
1.2.6 is the same contract with poisson-graph's real `downstream` command line (0.1.0)
where a made-up one stood: LOADER.md's command-line form, the fake's `ran` line and the harness's
reference backend write a node's name with `--kind`, `--file`, `--path REPO:PATH`, `--working-tree`
with `--since`, `--pr` with `--base`, `--head` and `--in`, then `--as-of`, `--here`, `--repo` and
`--core-changed-at`; `fake.downstream_words` is new. No test of the package added, removed, renamed
or changed.
1.2.7 is the same contract with one answer for a plan that names a scenario the setup
does not declare: 400 `bad_request`, `unknown_scenario`, and no plan, for every kind of plan. An
`experiment` plan was made, 201 and not ready, until now. One test changed (OT119); none added,
removed or renamed. In the same version the cloud-feature document's `next` is the Poisson Cloud
page's address, `https://poissonlabs.ai/platform/`, where it was `poisson login` (LT2, LT4, the
fake and the harness's reference backend), and the result record's allow-list (OT67) gains the
optional `runs[].where_not_read` and `comparison.trace_compare_not_read`, each `null` or
`{reason, found}`. Three more tests changed (LT2, LT4, OT67); none added, removed or renamed.
1.2.8 is the same contract with the fixture's `runs/1` and `sweep/1` documents in the
keys Prove prints: a run's entry holds Prove 0.5.0's eleven keys, the plan is Prove's dry-run
document, and the baseline's is Prove's finished sweep with its cells under
`baseline.by_event.<event>.cells`. No test added, removed, renamed or changed.
1.2.9 is the same contract with one more reason a Prove document is not read: a
document of a family the backend reads, at a higher major (`poisson-prove.diff/2` where it reads
`diff/1`), is `not_read.reason` `tool_too_new`, where it was `schema`; any other id it does not
read is `schema` still. The fixture's `schema_2` comparison is `tool_too_new`, and the new 1.2
scene `schema_other` lays `acme.diff/2` over the same comparison's document for `schema`. Three
tests changed (OT37, OT109 and KT9, each now holding both reasons); none added, removed or
renamed. The fake's `unknown_diff_schema` mode takes an id as well as `True`.
1.2.10 is the same contract with OT99's second half restated: O36 and O37 asked for one
scenario of a run that holds several answer for that scenario alone, read through Trace's own
filter (`--scenario`, poisson-trace 0.3.0 and later), where they answered 409 `no_scenario_filter`.
One test changed (OT99); none added, removed or renamed.
1.2.11 is the same contract with two tests restated. LT10 allows the one link the dashboard
carries to another origin, the Poisson Cloud page, by its exact address `https://poissonlabs.ai/platform/`:
a person follows it and the browser never requests it. Any other address on another origin, another path
or scheme on that host included, still fails. OT67 holds the value of `runs[].where_not_read` and
`comparison.trace_compare_not_read` where a record carries them: null beside the document, and beside a
null one of the reasons `no_failures`, `not_captured`, `keyed`, `trace_refused`, `tool_too_new`, `schema`
(and `not_asked` for `trace_compare`). `not_captured` joins the list: a run with failures of the setup
and no captured steps has nothing for Trace to read. The fixture's uncaptured run is such a run, and
says `not_captured`. Two tests changed (LT10, OT67); none added, removed or renamed.

1.2.12 is the same contract with one optional key: a comparison's `not_read` carries
`sentence` when its reason is `tool_too_new`, the one sentence the backend builds from the Prove
installed where it ran and the version it was tested with, and a client prints it as given. With
any other reason `not_read` holds `reason` and `found` alone. Two tests changed (OT37 and KT9);
none added, removed or renamed.

1.2.13 is the same contract with the calls that can spend money held: four tests
added (OT125 to OT128), none changed, removed or renamed. O41 with an API wording model calls no
model unless asked with `ask: true`, answers an `offer` (model, provider, rough cost) and the tool's
lines, keeps an answer once asked and returns it `kept`, and gives the `mcp` client the lines alone
(OT125). A plan of a live run carries `hosts`, its setup file's `[[hosts]]` rows as `{name, url,
for}`; a plan with a tool host says the cap counts model calls only; a plain-http row to a host that
is not this machine is a setup problem (OT126). O24 from `action` holds `month_cap_usd` and answers
`running` for a second sweep of the same system and commit (OT127), and any O24 answers
`setup_changed` when `poisson.toml` changed after the plan was made (OT128). Three 1.2 scenes are
added (`wording_api`, `tool_hosts`, `plain_http_host`) and one loader member, `wording_calls()`.
1.2.14 is the same contract with one optional key on O37: `compare_not_read`, after
`compare`, says why `compare` is null, `{reason, found}`: `not_asked` when no `max_mde_hr` was asked
for, `trace_refused` when Trace was asked to compare the one scenario asked and gave no comparison;
null beside Trace's document. A client words the second as its own line, not as "not asked". One
test changed (OT105); none added, removed or renamed.
1.2.15 is the same contract with no test changed: two harness rows (FT18 and FT23, the
plant `sweep_cap_from_setup_file`) now say the setup's cap is read from `poisson.toml`'s `[cap] usd`
alone, as the plant has read it since 1.1.7; a file that holds its cap only in `[sweep] cap_usd`
has no cap.
1.2.16 is the same contract with no test changed: the catalogue names the parts of the contract
each row checks, and the part that lists each test, in plain words instead of section numbers,
one name per part, listed in `catalogue.PARTS`. Four harness checks compare the new names.
1.2.17 is the same contract with no test changed: the fixture's `where/1` and `compare/1` are
what poisson-trace 0.5.0 prints, with poisson-prove 0.7.1, for the same rows. Each document's
`prove.version` reads 0.7.1, and the comparison's `failure_taxonomy_diff.taxonomy_sha256` is the
one Trace 0.5.0 computes; no other value moved.
1.2.18 is the same contract with no test changed: the fixture's `where/1` and `compare/1` are
what poisson-trace 0.5.1 prints, with poisson-prove 0.7.1, for the same rows. Trace 0.5.1 adds
one key to each, `trace.version` (0.5.1), after `prove`; no other key or value moved.
1.2.19 is the same contract with no test changed: the fixture's `where/1` and `compare/1` are
what poisson-trace 0.5.2 prints, with poisson-prove 0.7.2, for the same rows. Two values moved,
`prove.version` (0.7.2) and `trace.version` (0.5.2); no other key or value moved.
1.2.20 is the same contract with no test changed: the fixture's `where/1` and `compare/1` are
what poisson-trace 0.5.2 prints, with poisson-prove 0.7.3, for the same rows. One value moved,
`prove.version` (0.7.3); no other key or value moved.
1.3.1 is the same contract with no test changed: the fixture's `where/1` and `compare/1` are
what poisson-trace 0.5.3 prints, with poisson-prove 0.7.4, for the same rows. Two values moved,
`prove.version` (0.7.4) and `trace.version` (0.5.3); no other key or value moved.
1.3.2 is the same contract with no test changed: the fixture's `where/1` and `compare/1` are
what poisson-trace 0.6.0 prints, with poisson-prove 0.7.4, for the same rows. One value moved,
`trace.version` (0.6.0); no other key or value moved.
1.3.3 is the same contract with no test changed: the fixture's `where/1` and `compare/1` are
what poisson-trace 0.6.1 prints, with poisson-prove 0.7.4, for the same rows. `trace.version`
moved in each (0.6.1), and in two of the three the command under `next` names the smallest
change it looks for at its end; no other key or value moved.
1.3.4 is the same contract with five tests changed and none added, removed or renamed. A creating
call sent again with its key may answer its first call's status or 200 (OT74, OT94, FT103a, FT130),
and OT8 asks for one answer of each call the backend serves in place of a fixed number. The
stand-in cloud remembers a sign-in's used value for five minutes from its use, and can serve TLS
for a name a test gives. `proxy.py` is new: a stand-in for a company's proxy.
1.3.5 is the same contract with no test changed: a run of the fake backend carries five optional
keys, `tree`, `setup_sha256`, `pinned_date`, `repos` and `repeats`, each `null`.
1.3.6 is the same contract with no test changed: the fixture's `where/1` and `compare/1` are
what poisson-trace 0.6.2 prints, with poisson-prove 0.7.4, for the same rows. `trace.version`
moved in each (0.6.2), and Trace words the first two sentences of `cannot_say` anew; no other
key or value moved.
1.3.7 is the same contract with twelve tests added to group K (KT17 to KT21, KT23 to KT25, KT27 to
KT30: signing in and sending) and three restated (KT2, KT4, KT6): 324 tests. A driver that states the
script `sends` gives a machine of its own (`clients.Machine`), and one that does not is held to none
of the twelve. The stand-in cloud can answer before a record is written out (`cloud.before_the_body`).
It restates five more: a sign-in gives one token, and `mcp_token` is null (FT118, FT119, FT121, FT122,
FT124). The stand-in cloud gives one too, and a second only where it is asked to
(`Cloud(second_token=True)`).
1.3.8 is the same contract with fourteen more calls in the table, and with none of its tests added,
removed or renamed. Nine are of a system's task sets and the runs of them (C39 to C41). Five were
missing: `GET /notices` (C38), `GET /installs` (C35), and `GET /exports`, one part of an export and
`GET /deletions` (C36). Five tests take them in (OT3, OT5, LT17, FT124, FT128). A call also says
whether a session alone makes it and whether it needs the client headers. `task_summary.py` is new:
one worked example of the summary a run is sent as.
1.3.9 is the same contract with one field added to the tests' list of what a result record may hold:
`runs[].agent_version`, which the contract has named since 1.2. OT67 allows it, OT89 asks that
`/results/format` name it, and the stand-in cloud takes a record that holds it.
1.3.10 is the same contract with no test changed: the fixture's `where/1` and `compare/1` are
what poisson-trace 0.7.0 prints, with poisson-prove 0.7.6, for the same rows. Two values moved,
`prove.version` (0.7.6) and `trace.version` (0.7.0); no other key or value moved.
1.3.11 is the same contract with two more calls in the table, and with none of its tests added, removed
or renamed: the `DELETE` of a task set (C39) and of one run (C40). A backend may serve an id's other
calls and not these, so OT3 and FT124 go by the call and not by its id. OT5 asks for no path that is a
call of the table, and FT6b asks for a record's preview only where O43 is served. OT46 and OT105 ask
with a hazard ratio of 1.5 and of 1.7, since a ratio is above 1.
1.3.12 is the same contract with no test changed: the fixture's `where/1` and `compare/1` are
what poisson-trace 0.7.1 prints, with poisson-prove 0.7.7, for the same rows. Two values moved,
`prove.version` (0.7.7) and `trace.version` (0.7.1); no other key or value moved.
1.3.13 is the same contract with no test changed: the fixture's `where/1` and `compare/1` are
what poisson-trace 0.8.0 prints, with poisson-prove 0.7.7, for the same rows. In both `where/1`
documents `trace.version` alone moved. Trace 0.8.0 decides a comparison that found no difference by
the range of the per-step failure rate, so `compare/1` says what decided it and holds new figures;
its verdict is the same.
"""

__version__ = "1.3.13"

#: The contract version these tests hold a backend to, and send in X-Poisson-Contract.
CONTRACT = "1.3"
