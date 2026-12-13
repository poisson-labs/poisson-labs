"""What `check` needs of others `check` reads the attribute at each call.

    replayer.replay(tape) -> a session with `environ`, `port` and `close()`, which returns
                             `{"misses": [{"ordinal", "namespace"}], "unconsumed": n, "judge_served": bool}`
                             the lab's one-tape replayer

The conversation is run in a child of `check`'s own, through the lab's rollout, and a fault under
Break's `poisson_break.reapply.conditioned`: the seams `conversation` and `fault`
are gone.
"""

from __future__ import annotations

from typing import Any

from poisson_labs.tape import replayer as _replayer

replayer: Any = _replayer
