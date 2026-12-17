"""The lab's gateway, its tapes and its recorder.

    gateway(*, mode, folder, side, …)      one side's gateway on loopback: record, live or replay
    seal(*, folder, side, rows, run, …)    seal a closed side's tapes from its Prove rows
    faithful(*, folder, tapes, rows)       count the replayed conversations whose trace changed shape
    replay(tape), replayer                 a replay session over one tape
    recorder                               what the local server's jobs reach all of it by
    unrecordable(folder)                   why a system's model calls would not pass the gateway, or None

and the open format's own rules: the request key, the fingerprint, a tape's file, the price
arithmetic. Importing this package loads the standard library only, opens no connection and
reads no file.
"""

from __future__ import annotations

from ._format import (
    EXCHANGE_KEYS,
    GATEWAY_VARIABLE,
    HEADER_KEYS,
    MANIFEST_KEYS,
    MODE_VARIABLE,
    MODES,
    NAMESPACES,
    PLACEHOLDER,
    SETUP_VARIABLE,
    TapeError,
    canonical,
    fingerprint,
    read_tape,
    request_key,
    tape_name,
    tapes_in,
    write_tape,
)
from ._gateway import REFUSALS, Session, gateway, head_commit, replay
from ._local import local_address, local_models
from ._prices import basis, cost, line_cost, measure, money, price_row, prices_version, published_row, usage_tokens
from ._seal import faithful, seal
from ._seam import Recorder, recorder, unrecordable

#: The object whose `replay` is the one-tape replayer, for a pinned test's seam.
replayer = recorder

__all__ = [
    "EXCHANGE_KEYS", "GATEWAY_VARIABLE", "HEADER_KEYS", "MANIFEST_KEYS", "MODES", "MODE_VARIABLE", "NAMESPACES",
    "PLACEHOLDER", "REFUSALS", "SETUP_VARIABLE", "Recorder", "Session", "TapeError", "basis", "canonical", "cost",
    "faithful", "fingerprint", "gateway", "head_commit", "line_cost", "local_address", "local_models", "measure",
    "money", "price_row", "prices_version", "published_row", "read_tape", "recorder", "replay", "replayer",
    "request_key", "seal", "tape_name", "tapes_in", "unrecordable", "usage_tokens", "write_tape",
]
