"""The three engines that are other modules'.

Each is `None` until its own module lands, and the server reads the attribute at each call, so a
module that lands later only has to set it.

    propose(folder) -> blocks with evidence                       setup
    pending(folder, accepted_sha256) -> changes                   setup
    read_result(path) -> records                                  the GitHub check

`pending` returns a list of mappings, each `{key, hunk: {old, new}, evidence, alters,
citation_only}`: `key` is the engine's own key for the change, the same on every ask; accepting a
change replaces `old`, found once in `poisson.toml`, with `new`.

While an engine is `None`: `GET /systems/{system}/setup/changes` answers no pending change and
`behind` is not known (`null`, never 0); the setup proposal call and the import call each start a
job that ends `failed` with one fixed line.

`read_result` reads a `poisson.result_file/1` and returns a list,
one item for each result the file holds: `{"files": {path: bytes}}`, every file of that result by
its path inside it, `manifest.json` among them, as the bytes the file holds. It refuses a file by
raising; an exception that carries `line` gives the job's one fixed line. An empty list is a
file with no result. The server keeps what it gives under `<home>/imports/<manifest sha256>/`
and serves it from there (`_imports`).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from poisson_labs.tape import _seam as _tape

propose: Callable[[Any], Any] | None = None
pending: Callable[[Any, str | None], Any] | None = None
read_result: Callable[[Any], Any] | None = None

# --- contract 1.2: what the calls 1.2 adds reach in modules that land later ----------------------
#
# The same rule: `None` until its own module lands, and read at each call. A call whose whole answer
# is such an engine is served once the engine is there (`_new`).

# --- fixes, experiments, pinned tests, production reads and cases ---------------------------------
#
#     recorder                                         the runs layer's, reached by fix and pin jobs
#         The open recorder: `can_record(folder)` and
#         `record(*, tapes, scenarios, environ, cap_usd=None, script=None)`. The server itself reads
#         only its `name` and `version`, for a pin's `pin.json`; `None` writes `recorder: null` there.
#     pin_source(pin) -> text                         pinned tests (`poisson_labs.pinned.source`)
#         The text of a pin's test file, for a `pin.json` document. While it is `None`,
#         `POST /systems/{system}/pins` makes no pin and is not served (`_pins.served`).
#     pin_check(*, pin, copy, folder, work) -> {here, before}
#                                                     pinned tests (`poisson_labs.pinned.check`)
#         Runs a pin on the developer's code and on the code before: `pin` is `pin.json`, `copy` the
#         pin's folder in the repo, `folder` the system's folder, `work` the `pin_check` job's own
#         folder. It answers `{"here": {"holds", "message"}, "before": {"commit", "holds", "message"}
#         or None}`. While it is `None`, a `pin_check` job whose copy is there ends `failed` with one
#         fixed line; a copy that is not there, or differs, is said by the server and needs no engine.
#     case_masker(conversation, *, keep_customer_text, environ) -> {turns, tool_calls, masked}
#         What a production case keeps of Trace's `poisson-trace.conversation/1` document: the
#         customer's turns and each tool call's `{name, arguments, result, occurrence}`, masked by
#         code unless a person asked to keep the text, and `masked`, the counts by kind. While it is
#         `None`, `POST /production/{read}/cases` makes no case and is not served
#         (`_production.served`).

recorder: Any | None = _tape.recorder                # the runs layer's (`poisson_labs.tape`)


def _pin_source(pin: Any) -> str:
    from poisson_labs.pinned import source     # at the call: the package is read only when a pin is made

    return source(pin)


def _pin_check(**asked: Any) -> Any:
    from ._pinjob import pin_check as check     # at the call: `_pinjob` reads this module

    return check(**asked)


def _case_masker(conversation: Any, **asked: Any) -> Any:
    from ._mask import mask_case

    return mask_case(conversation, **asked)


pin_source: Callable[[Any], str] | None = _pin_source          # the pinned test module's, landed
pin_check: Callable[..., Any] | None = _pin_check              # the pinned test module's, landed
case_masker: Callable[..., Any] | None = _case_masker          # the pinned test module's, landed

# --- agent versions, tags and boards --------------------------------------------------------------

def _identity(folder: Any) -> Any:
    from pathlib import Path

    from . import _measured as measured         # at the call: it reads the setup and git's modules

    return measured.identity(Path(folder))


#: `identity(folder) -> document or reason`: the identity of a system's folder as it stands, worked
#: out by the rule a run's own is (`runs/_identity.py`): the `poisson.lab.agent_version_identity/1`
#: document, or one of its reason words (`not_a_checkout`, `repo_unknown`, `setup_unreadable`,
#: `files_not_read`) for a folder that cannot be given one. It writes nothing. While it is `None`,
#: `GET /systems/{system}/agent-version` is not served, and a reference of `here` (in
#: `GET /systems/{system}/agent-versions/{ref}` and the tag call) answers 503 `unavailable`.
identity: Callable[[Any], Any] | None = _identity              # the runs layer's, landed
