"""What `verdict`'s description says of `did_not_resolve_on_same_seeds`, so an agent cannot read the
list as the seeds that did not resolve, or its length as a count of conversations that did not
resolve; and the description stays within what a client keeps of one loaded at session start."""

from __future__ import annotations

import f6r_support as s

#: What an MCP client keeps of a tool's description loaded at session start.
DESCRIPTION_LIMIT = 4_096


def test_verdicts_description_says_what_the_seeds_list_holds() -> None:
    from poisson_labs import mcp_read

    said = mcp_read.DESCRIPTIONS["verdict"]
    assert said == s.DESCRIPTIONS["verdict"]
    assert ("`did_not_resolve_on_same_seeds` lists the seeds that resolved before the change and did not resolve "
            "after it, on the same seed") in said
    assert "its length is not how many conversations did not resolve" in said


def test_verdicts_description_is_within_the_limit() -> None:
    from poisson_labs import mcp_read

    assert len(mcp_read.DESCRIPTIONS["verdict"]) <= DESCRIPTION_LIMIT
