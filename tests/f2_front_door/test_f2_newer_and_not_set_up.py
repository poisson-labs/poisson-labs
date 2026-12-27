"""`poisson doctor` beside a Tasks that is newer than this release was tested with and whose
tokenizer is not fetched yet: a plain install brings the newest Tasks, and no install fetches the
tokenizer, so a new person has both. The line says both, as it says the first of any other tool.
"""

from __future__ import annotations

import f2_one_install as s5
from f2_one_install import FLOORS, VERSIONS, not_on_3_14
from f2_support import Box
from test_f2_one_install_doctor import TASKS, facts, tool_line

NEWER = f"newer than this poisson-labs was tested with ({FLOORS[TASKS]})"
NOT_FETCHED = s5.tool_value(s5.NOT_SET_UP, TASKS, found=VERSIONS[TASKS]).split(" · ", 1)[1]


@not_on_3_14
def test_a_newer_tasks_with_no_tokenizer_says_both(box: Box) -> None:
    box.world(tokenizer=False, tested={TASKS: FLOORS[TASKS]})
    ran = box.doctor()
    assert tool_line(ran.out, TASKS) == f"{VERSIONS[TASKS]} · {NEWER} · {NOT_FETCHED}"
    assert ran.code == 0, ran.said
    # What a program reads is as it was: the step that is left, with the two versions beside it.
    assert facts(box)["tools"][TASKS] == s5.tool_entry(VERSIONS[TASKS], FLOORS[TASKS], FLOORS[TASKS], s5.NOT_SET_UP, next=s5.TASKS_SET_UP)


@not_on_3_14
def test_each_of_the_two_alone_says_only_itself(box: Box) -> None:
    box.world(tested={TASKS: FLOORS[TASKS]})
    assert tool_line(box.doctor().out, TASKS) == f"{VERSIONS[TASKS]} · {NEWER}"
    box.world(tokenizer=False)
    assert tool_line(box.doctor().out, TASKS) == f"{VERSIONS[TASKS]} · {NOT_FETCHED}"
