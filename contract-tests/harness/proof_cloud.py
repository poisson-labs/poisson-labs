"""The stand-in cloud as a backend of the contract tests: `poisson_contract_tests.cloud.Cloud` behind a loader.

    pytest --pyargs poisson_contract_tests.tests --contract-loader=proof_cloud:records

It holds result records and no checkout (`limits.checkout` false), so the group O tests of the calls it does not
serve are skipped and the group F tests of 1.3's calls run. Its bearer token is a member's own, from a sign-in made
as the tests make one.

`WrongCloud` is that cloud told, by name, to do one thing wrong (`PCT_PLANT`); `harness/proofs_cloud.py` lists the
plants and what each proves. With no plant it is the stand-in cloud, answer for answer.
"""

from __future__ import annotations

import dataclasses
import json
import os
import secrets
import shutil
from pathlib import Path
from typing import Any, Mapping

from poisson_contract_tests import CONTRACT, calls
from poisson_contract_tests import cloud as cloud_module
from poisson_contract_tests.cloud import Answer, Caller, Cloud, Project, Refuse, Request, SignIn, Tenant, Token, error
from poisson_contract_tests.fixture import parse_utc


def planted(name: str) -> bool:
    return name in os.environ.get("PCT_PLANT", "").split(",")


#: C36's call that deletes a system, as `Call.key` names it.
DELETE_A_SYSTEM = ("C36", "DELETE", "/systems/{system}")
#: The two calls that delete a set or a run, by the word their plants start with.
DELETES = {("C39", "DELETE"): "set", ("C40", "DELETE"): "run"}


def delete_planted(call: calls.Call, what: str) -> bool:
    return (call.id, call.method) in DELETES and planted(f"{DELETES[call.id, call.method]}_delete_{what}")


def _wrong(usual: Any) -> Any:
    """The stand-in cloud's own handler, with what a plant changes below the answer: a header, or when the body is read."""

    class Handler(usual):
        disable_nagle_algorithm = True          # an early answer's second part is sent before the close, and not lost with it

        def send_header(self, name: str, value: str) -> None:
            if name == "X-Poisson-Contract" and (planted("no_contract_header_on_the_format") and "/results/format" in self.path
                                                 or planted("no_contract_header_on_a_refusal") and self.refusing):
                return
            super().send_header(name, value)

        def send_response(self, code: int, message: str | None = None) -> None:
            self.refusing = code >= 400
            super().send_response(code, message)

        def do_POST(self) -> None:
            over = int(self.headers.get("Content-Length") or 0) > cloud_module.MAX_BYTES
            if over and planted("oversize_body_unanswered"):
                self.close_connection = True
            elif over and planted("oversize_body_answered_unread"):
                self.close_connection = True
                body = error(413, "too_large", sentence="A result record is at most 32 MB.").raw()
                self.send_response(413)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("X-Poisson-Contract", CONTRACT)
                self.end_headers()
                self.wfile.write(body)
            else:
                super().do_POST()

    return Handler


class WrongCloud(Cloud):
    """The stand-in cloud with one thing wrong."""

    # ---- the service

    def answer(self, call: calls.Call | None, request: Request) -> Answer:
        if call is not None and call.id == "C30" and planted("listed_call_answers_402"):
            return error(402, "not_allowed", sentence="Members are a Poisson Cloud feature.")
        if call is not None and call.id == "O8" and planted("open_call_not_found_with_no_checkout"):
            return error(404, "not_found", sentence="No system of that name.")
        if call is not None and call.id == "C41" and self.is_served(call) and not planted("task_format_needs_the_client_headers"):
            return self._C41(request, None)
        answer = super().answer(call, request)
        return self.replay(answer) if answer.headers.get("Idempotent-Replayed") == "true" else answer

    def replay(self, answer: Answer) -> Answer:
        """A replay's answer, with what a plant makes wrong of it."""
        if planted("replay_makes_a_second"):
            first = self.projects[-1]
            self.make_project(first.tenant, first.name + "-again", first.system + "-again", first.by)
        if planted("replay_answers_a_second"):
            answer.body["id"] = f"{answer.body['id'].split('_')[0]}_{secrets.token_hex(16)}"
        if planted("replay_answers_409"):
            answer = dataclasses.replace(error(409, "refused", "already_made", "That call was already made."), headers=answer.headers)
        status = 200 if planted("replay_answers_200") else 203 if planted("replay_answers_another_status") else answer.status
        return Answer(status, answer.body, {} if planted("replay_unmarked") else answer.headers)

    def is_served(self, call: calls.Call) -> bool:
        if call.id in ("C39", "C40", "C41") and planted("serves_task_runs"):
            return not ((call.id, call.method) in DELETES and planted("deletes_not_served_yet"))
        if call.key == DELETE_A_SYSTEM and planted("serves_deleting_a_system"):
            return True
        return (super().is_served(call) and not (planted("serves_results_alone") and call.id not in ("O1", "O2", "O3", "O46", "C1", "C2"))
                and not (planted("signs_out_and_not_in") and call.id in ("C25", "C26")) and not (planted("serves_c2_and_not_c1") and call.id == "C1"))

    def _listen(self) -> None:
        super()._listen()
        assert self._server is not None
        self._server.RequestHandlerClass = _wrong(self._server.RequestHandlerClass)

    def _O1(self, request: Request, caller: None) -> Answer:
        if not self._healthy and planted("health_says_not_ok"):
            return Answer(200, {"schema": "poisson.api.health/1", "ok": False, "started_at": cloud_module._utc(self._start)})
        if not self._healthy and planted("health_names_the_host"):
            return error(503, "unavailable", "db-1.internal:5432", "The database at db-1.internal does not answer.")
        return super()._O1(request, caller)

    def _O2(self, request: Request, caller: None) -> Answer:
        answer = super()._O2(request, caller)
        if planted("contract_says_c30_served"):
            for listed in answer.body["calls"]:
                listed["served"] = listed["served"] or listed["id"] == "C30"
        if planted("two_runs_beside_unlisted"):
            answer.body["calls"] = [listed for listed in answer.body["calls"] if not listed["path"].endswith("/beside/{other}")]
        unlisted = {c.key for c in calls.ALL if delete_planted(c, "unlisted")}
        answer.body["calls"] = [c for c in answer.body["calls"] if (c["id"], c["method"], c["path"]) not in unlisted]
        return answer

    def _O3(self, request: Request, caller: Caller) -> Answer:
        answer = super()._O3(request, caller)
        if caller.token is None and planted("session_has_scopes"):
            answer.body["scopes"] = ["read", "send"]
        if caller.token is None and planted("session_role_left_out"):
            del answer.body["role"]
        if caller.member is None and planted("machine_named_by"):
            answer.body["by"] = {"id": "machine", "name": None}
        return answer

    # ---- who is asking

    def token_caller(self, call: calls.Call, request: Request) -> Caller:
        token = self.issued.get(request.token or "")
        if token is not None and planted("token_under_any_word"):
            return Caller(token.tenant, token.member, token)
        if token is not None and token.kind == "cli" and request.client == "mcp" and planted("terminal_token_works_as_mcp"):
            return Caller(token.tenant, token.member, token)
        if token is not None and call.id == "O3" and "read" not in token.scopes and planted("whoami_needs_read"):
            raise Refuse(error(403, "not_allowed", sentence="That token may not read."))
        return super().token_caller(call, request)

    def session_caller(self, call: calls.Call, request: Request) -> Caller:
        given = request.token
        if given is not None and call.id != "O3":
            token = self.issued.get(given)
            if token is None and planted("bad_token_named_on_a_session_call"):
                raise Refuse(error(401, "bad_token", sentence="That token is not one of this backend's."))
            if token is not None and token.member is not None and call.method == "GET" and planted("token_reads_the_switches"):
                return Caller(token.tenant, token.member, token)
            if planted("cookie_beside_a_token_is_read"):
                request = dataclasses.replace(request, headers={k: v for k, v in request.headers.items() if k != "authorization"})
        if planted("cookie_under_any_word"):
            request = dataclasses.replace(request, headers={**request.headers, "x-poisson-client": "dashboard"})
        if call.method != "GET" and planted("by_not_checked"):
            by = self.body(request).get("by")
            cookie = request.headers.get("cookie", "").split("=", 1)[-1]
            if cookie in self.sessions and by != self.sessions[cookie].id:
                member = self.sessions[cookie]
                return Caller(member.tenant, member)
        if planted("viewer_changes_a_switch") and call.id == "C20" or planted("viewer_reads_the_switches") and call.id == "C20" and call.method == "GET":
            cookie = request.headers.get("cookie", "").split("=", 1)[-1]
            member = self.sessions.get(cookie)
            if member is not None and member.role == "viewer":
                return Caller(member.tenant, member)
        return super().session_caller(call, request)

    # ---- task sets and runs: served with `serves_task_runs` alone, and holding none

    def who(self, call: calls.Call, request: Request) -> Caller | None:
        if call.id == "C41":
            return None
        if call.id == "C40" and request.token is not None and planted("task_runs_take_a_token"):
            return self.token_caller(call, request)
        if request.token is not None and delete_planted(call, "takes_a_token"):
            return self.token_caller(call, request)
        return self.session_caller(call, request) if call.id in ("C39", "C40") or call.key == DELETE_A_SYSTEM else super().who(call, request)

    def _C39(self, request: Request, caller: Caller) -> Answer:
        return error(404, "not_found", sentence="No system of that name.")

    _C40 = _C36 = _C39

    def _C41(self, request: Request, caller: None) -> Answer:
        if request.path.endswith(".html"):
            return Answer(200, b"<!doctype html><html><body><h1>A run's summary</h1></body></html>", type="text/html")
        return Answer(200, b"# A run's summary\n", type="text/markdown")

    # ---- lists

    def page(self, request: Request, items: list, default: int = 50) -> tuple[list, int, str | None]:
        query = dict(request.query)
        if query.get("limit") == "201" and planted("c22_list_takes_201"):
            query["limit"] = "200"
        if planted("c22_list_takes_any_cursor") and query.get("cursor") == "not-a-cursor-this-backend-gave":
            del query["cursor"]
        return super().page(dataclasses.replace(request, query=query), items, default)

    # ---- signing in and out

    def _C25(self, request: Request, caller: None) -> Answer:
        answer = super()._C25(request, caller)
        if answer.status == 200 and planted("device_address_holds_the_code"):
            answer.body["verification_uri_complete"] = f"{answer.body['verification_uri']}?user_code={answer.body['user_code']}"
        team = (json.loads(request.raw) if request.raw else {}).get("team")
        if team is not None and planted("device_says_no_such_team") and team not in {t.team for t in self.tenants.values()}:
            return error(404, "not_found", sentence="There is no such team.")
        return answer

    def _C26(self, request: Request, caller: None) -> Answer:
        body = self.body(request)
        signin = self.signins.get(body.get("poll") if isinstance(body.get("poll"), str) else "")
        if signin is not None and signin.state == "pending" and signin.until <= self.now() and planted("lapsed_poll_still_waits"):
            return Answer(200, {"schema": "poisson.api.device_token/1", "status": "pending"})
        answer = super()._C26(request, caller)
        if signin is not None and signin.state == "ended" and answer.status == 409 and answer.body["reason"] == "team_required" \
                and planted("team_required_every_time"):
            signin.state = "approved"
        if answer.status == 201 and planted("one_token_for_both"):
            answer.body["mcp_token"] = answer.body["cli_token"]
        if answer.status == 201 and planted("second_token_not_named"):
            del answer.body["mcp_token"]
        if answer.status == 201 and planted("token_never_expires"):
            self.issued[answer.body["cli_token"]].expires += cloud_module.TOKEN_LIFE
        return answer

    def replayed(self, signin: SignIn) -> Answer:
        if planted("replay_ends_nothing"):
            return error(409, "refused", "replayed")
        answer = super().replayed(signin)
        if planted("replay_answers_the_token"):
            answer.body["cli_token"] = next(token.text for token in self.issued.values() if token.pair == signin.poll)
        return answer

    def issue(self, member: cloud_module.Member, team: str | None = None, pair: str | None = None) -> tuple[Token, Token | None]:
        self.second_token = planted("second_token_given")
        return super().issue(member, team, pair)

    def not_connected(self, signin: SignIn) -> tuple[str | None, dict]:
        reason, more = super().not_connected(signin)
        if (reason == "read_only" and planted("viewer_connected")) or (reason == "password_not_allowed" and planted("password_connected")):
            return None, {}
        return reason, more

    def ended_with(self, token: Token) -> list[Token]:
        if planted("logout_ends_nothing"):
            return []
        if planted("logout_ends_the_members_every_token"):
            return [t for t in self.issued.values() if t.member is token.member]
        return super().ended_with(token)

    # ---- projects

    def of(self, tenant: Tenant) -> list[Project]:
        found = super().of(tenant)
        return found[::-1] if planted("projects_not_in_slug_order") else found

    def project_record(self, project: Project) -> dict:
        record = super().project_record(project)
        if planted("project_has_an_install"):
            record["install"] = "ins_0a1b2c3d4e5f6g7h8j9kmnpqrs"
        if planted("project_system_is_the_customers_id"):
            record["system"] = {"id": project.system, "customer_id": project.system}
        if planted("c22_record_lacks_by"):
            del record["by"]
        if planted("c22_bad_id"):
            record["id"] = "project-1"
        return record

    def key_of(self, request: Request) -> str:
        if planted("project_key_optional") and "idempotency-key" not in request.headers:
            return "none-was-sent"
        return super().key_of(request)

    def _C22_3(self, request: Request, caller: Caller) -> Answer:
        given = self.body(request)
        name = given.get("name")
        good = isinstance(name, str) and bool(cloud_module.PROJECT_NAME.match(name))
        refused = error(400, "bad_request", "invalid_name", "Project not created: that name is not valid.")
        if planted("every_name_refused"):
            return refused
        if isinstance(name, str) and not good:
            made = {**given, "name": "-".join(name.lower().replace("_", " ").replace("-", " ").split())}
            loose = planted("name_pattern_loose") and cloud_module.re.match(r"^[a-z0-9_-]+$", name)
            if planted("typed_name_kept") or planted("invalid_name_registered") or loose:
                assert caller.member is not None
                project = self.make_project(caller.tenant, name, given["system"], caller.member)
                if not planted("invalid_name_registered"):
                    return Answer(201, {"schema": "poisson.api.project/1", **self.project_record(project)})
            if planted("typed_name_slugged"):
                request = dataclasses.replace(request, raw=json.dumps(made).encode())
            if planted("invalid_name_as_unknown_field"):
                return error(400, "unknown_field", sentence="This version does not know that name.")
            if planted("invalid_name_unreasoned"):
                return error(400, "bad_request", sentence="That name is not valid.")
            if planted("invalid_name_said_otherwise"):
                return refused
        return super()._C22_3(request, caller)

    # ---- result records

    def _C1(self, request: Request, caller: Caller) -> Answer:
        if len(request.raw) > cloud_module.MAX_BYTES and planted("c1_no_size_limit"):
            return Answer(201, {"schema": "poisson.api.result_receipt/1", "id": "res_00000000000000000000000000", "sha256": "0" * 64,
                                "received_at": self.stamp()})
        return super()._C1(request, caller)

    def taken_for(self, caller: Caller, record: Mapping[str, Any]) -> Project:
        system = record.get("system") if isinstance(record.get("system"), dict) else {}
        project = self.project_of(caller.tenant, system.get("id"))
        machine = caller.token is not None and caller.token.project is not None
        if machine and project is None and planted("c1_machine_told_what_exists"):
            raise Refuse(error(409, "refused", "project_unknown"))
        if machine and project is not None and planted("c1_machine_sends_anywhere"):
            return project
        if project is not None and planted("c1_takes_with_sending_off"):
            return project
        if project is None and not machine and planted("c1_makes_the_project"):
            assert caller.member is not None
            made = self.make_project(caller.tenant, "made-by-a-send", system.get("id"), caller.member)
            self.record_consent(caller.tenant, caller.member, "send_records", made, True)
            return made
        if project is not None and planted("c1_receipt_before_the_switch") and record["id"] in project.held:
            return project
        return super().taken_for(caller, record)

    def keep(self, project: Project, record_id: str, digest: str, request: Request) -> Answer:
        held = project.held.get(record_id)
        gone = digest in project.gone.get(record_id, ())
        if gone and planted("deleted_record_stored_again"):
            project.gone[record_id].discard(digest)
        if gone and planted("deleted_record_gone_for_a_day") and self.now() - self._start > cloud_module.KEY_LIFE:
            project.gone[record_id].discard(digest)
        if held is None and project.gone.get(record_id) and planted("deleted_id_never_taken"):
            return error(409, "refused", "record_gone")
        if held is not None and held.sha256 != digest and planted("c1_replaces_the_copy_held"):
            del project.held[record_id]
        if held is not None and planted("c1_receipt_dated_now"):
            held.received_at = self.stamp()
        answer = super().keep(project, record_id, digest, request)
        if answer.status == 200 and planted("c1_second_send_is_201"):
            return Answer(201, answer.body)
        if answer.status == 201 and planted("c1_stores_it_written_again"):
            again = json.dumps(json.loads(request.raw), sort_keys=True).encode()
            answer.body["sha256"] = cloud_module.hashlib.sha256(again).hexdigest()
        if answer.status == 409 and planted("held_differs_names_the_copy_sent") and "sha256" in answer.body:
            answer.body["sha256"] = digest
        return answer

    def seen_by(self, caller: Caller) -> set[str]:
        if planted("c2_names_every_tenants"):
            return {i for p in self.projects for i in p.held}
        if planted("c2_machine_sees_the_team"):
            return super().seen_by(Caller(caller.tenant, caller.member))
        return super().seen_by(caller)

    def _C2(self, request: Request, caller: Caller) -> Answer:
        if planted("c2_has_whatever_is_asked"):
            return Answer(200, {"schema": "poisson.api.results_have/1", "have": self.body(request)["ids"]})
        return super()._C2(request, caller)

    def readable(self, raw: bytes) -> dict:
        if planted("c1_drops_an_unnamed_field") or planted("c1_needs_a_seed"):
            record = json.loads(raw)
            record.pop("hostname", None)
            if planted("c1_needs_a_seed") and any("seed" not in row for run in record.get("runs") or [] for row in run.get("rows") or []):
                raise Refuse(error(400, "bad_request", "record", "That record has a conversation with no seed."))
            raw = json.dumps(record).encode()
        if planted("c1_no_schema_check"):
            try:
                record = json.loads(raw)
            except ValueError:
                record = None
            if isinstance(record, dict) and record.get("schema") != cloud_module.RESULT_SCHEMA:
                raw = json.dumps({**record, "schema": cloud_module.RESULT_SCHEMA}).encode()
        return super().readable(raw)

    # ---- the four switches

    def consent_state(self, request: Request, tenant: Tenant) -> dict:
        state = super().consent_state(request, tenant)
        if planted("consent_oldest_first"):
            state["records"] = state["records"][::-1]
        if planted("consent_page_key_is_cursor"):
            state["cursor"] = state.pop("next_cursor")
        if planted("unavailable_switch_has_words"):
            for entry in state["switches"]:
                if not entry["available"]:
                    entry["text_on"] = {"id": "send_content.on.1", "text": "Content is sent."}
        return state

    def record_consent(self, tenant: Tenant, by: Any, switch: str, project: Project | None, value: bool) -> dict:
        record = super().record_consent(tenant, by, switch, project, value)
        if planted("consent_record_lacks_the_words"):
            record["text"] = {"id": record["text"]["id"], "sha256": None, "text": None}
        if switch == "training" and value and planted("training_turns_on_statistics"):
            super().record_consent(tenant, by, "pooled_statistics", None, True)
        if switch == "send_records" and planted("send_records_is_every_projects"):
            for other in self.of(tenant):
                if other is not project:
                    super().record_consent(tenant, by, switch, other, value)
        return record

    def not_turned_on(self, tenant: Tenant, switch: str, body: Mapping[str, Any]) -> Answer | None:
        if switch == "send_content" and planted("send_content_turned_on"):
            return None
        return super().not_turned_on(tenant, switch, body)


class TokensCloud(WrongCloud):
    """The stand-in cloud, serving one call more: C33's `POST`, by which an admin makes a machine's token (FT130)."""

    def is_served(self, call: calls.Call) -> bool:
        return super().is_served(call) or (call.id, call.method) == ("C33", "POST")

    def who(self, call: calls.Call, request: Request) -> Caller | None:
        return self.session_caller(call, request) if call.id == "C33" else super().who(call, request)

    def _C33(self, request: Request, caller: Caller) -> Answer:
        key, body = (caller.tenant.id, self.key_of(request)), self.body(request)
        self.only(body, ("project", "days", "by"))
        if key in self._keys:
            replayed = {**self._keys[key][1], **({} if planted("replay_shows_the_token") else {"token": None})}
            return Answer(201, replayed, {"Idempotent-Replayed": "true"})
        (project,) = [p for p in self.of(caller.tenant) if p.id == body["project"]]
        made = {"schema": "poisson.api.token/1", "id": f"tok_{secrets.token_hex(16)}", "token": self.machine_token(project)}
        self._keys[key] = (request.raw, made, self.now() + cloud_module.KEY_LIFE)
        return Answer(201, dict(made))


class ReadsCloud(WrongCloud):
    """The stand-in cloud, reading back what it holds: C35's list and a record as held, a comparison of a held
    record (O33), and with `serves_the_preview` that record under O43 (FT6b)."""

    READS = (("C35", "GET", "/results"), ("C35", "GET", "/results/{record}/held"), ("O33", "GET", "/comparisons/{comparison}"))

    def is_served(self, call: calls.Call) -> bool:
        return super().is_served(call) or call.key in self.READS or call.id == "O43" and planted("serves_the_preview")

    def who(self, call: calls.Call, request: Request) -> Caller | None:
        return self.session_caller(call, request) if call.id == "C35" else super().who(call, request)

    def held_as(self, request: Request, caller: Caller, everyones: bool) -> cloud_module.Held:
        """The caller's held record that the path's second part names: by its own id, its comparison's name or its id."""
        asked = request.path.split("/")[2]
        for project in self.projects if everyones else self.of(caller.tenant):
            for held in project.held.values():
                if asked in (held.id, self.comparison_of(held)["id"], self.comparison_of(held)["name"]):
                    return held
        raise Refuse(error(404, "not_found", sentence="There is no record of that name."))

    @staticmethod
    def comparison_of(held: cloud_module.Held) -> dict:
        return {"schema": "poisson.api.comparison/1", "id": held.id.replace("res_", "cmp_"), "name": json.loads(held.raw)["name"]}

    def _C35(self, request: Request, caller: Caller) -> Answer:
        if request.path != "/results":
            return Answer(200, self.held_as(request, caller, planted("held_shows_every_tenants")).raw, type="application/octet-stream")
        items = [{"id": h.id, "tenant": caller.tenant.id, "sha256": h.sha256, "received_at": h.received_at}
                 for p in self.of(caller.tenant) for h in p.held.values()]
        return Answer(200, {"schema": "poisson.api.list/1", "tenant": caller.tenant.id, "kind": "result", "items": items,
                            "limit": 50, "next_cursor": None, "more_on_cloud": None})

    def _O33(self, request: Request, caller: Caller) -> Answer:
        return Answer(200, self.comparison_of(self.held_as(request, caller, planted("comparison_shows_every_tenants"))))

    def _O43(self, request: Request, caller: Caller) -> Answer:
        return Answer(200, self.held_as(request, caller, planted("preview_shows_every_tenants")).raw)


class CloudBackend:
    kind = "full"
    cloud_class = WrongCloud

    def __init__(self, fixture: Path, work: Path, limits: Mapping[str, Any]):
        self.root = Path(work) / "data"
        shutil.copytree(fixture, self.root, symlinks=True)
        manifest = json.loads((self.root / "fixture.json").read_text(encoding="utf-8"))
        self.system, self.limits = manifest["system"]["name"], dict(limits)
        self.cloud = self.cloud_class(now=parse_utc(manifest["clock"]["now"]))
        self.address = self.cloud.address
        self.token, _ = self.cloud.sign_in("member")
        self._others = {"other_tenant": self.cloud.sign_in("other_admin")[0]}

    def advance(self, seconds: int) -> None:
        self.cloud.advance(seconds)

    def restart(self) -> None:
        self.cloud.restart()

    def close(self) -> None:
        self.cloud.close()

    # ---- what a loader gives since 1.3

    def unhealthy(self) -> None:
        self.cloud.unhealthy()

    def session(self, role: str) -> tuple[str, str]:
        return self.cloud.session(role)

    def project(self, system_id: str, name: str, send: bool, tenant: str = "own") -> dict:
        made = self.cloud.project(system_id, name, send, tenant=tenant)
        return {"id": made.id, "name": made.name}

    def approve(self, user_code: str, member: str = "member") -> None:
        self.cloud.approve(user_code, member)

    def delete_record(self, record_id: str) -> None:
        self.cloud.delete_record(record_id)

    @property
    def tokens(self) -> dict[str, str]:
        """`other_tenant` from the start; `machine` and `send_only`, one token, once the fixture's system has a project."""
        own = self.cloud.tenants["own"]
        mine = [p for p in self.cloud.projects if p.system == self.system and p.tenant is own]
        if mine and "machine" not in self._others:
            self._others["machine"] = self._others["send_only"] = self.cloud.machine_token(mine[0])
        return dict(self._others)


class CloudLoader:
    name, kind = "stand-in-cloud", "full"
    limits: Mapping[str, Any] = {"tenants": None, "tokens": None, "checkout": False}
    backend_class = CloudBackend

    def start(self, fixture: Path, work: Path, environ: Mapping[str, str]) -> CloudBackend:
        return self.backend_class(fixture, work, self.limits)


class TokensBackend(CloudBackend):
    cloud_class = TokensCloud


class TokensLoader(CloudLoader):
    backend_class = TokensBackend


class ReadsBackend(CloudBackend):
    cloud_class = ReadsCloud


class ReadsLoader(CloudLoader):
    backend_class = ReadsBackend


records = CloudLoader()
tokens = TokensLoader()
reads = ReadsLoader()
