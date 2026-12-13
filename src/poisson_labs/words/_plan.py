"""The plan's fixed sentences, held here so that the MCP server's tools, the chat and
`poisson approve` say them in the same characters.

Only strings: nothing here reads a file, the clock or the network.
"""

from __future__ import annotations

PLANNED = "A plan was made. Nothing has run and nothing has been spent."
NOT_READY = "A plan was made and it is not ready."
NO_PLAN = "No plan was made."
SAME_AS_BASELINE = ", on the same scenarios and seeds as the baseline."
NOT_PRICED = "Not priced: Prove gave no estimate for this run. Capped at {cap}."
ESTIMATED = "Estimated at {estimate}, capped at {cap}."
#: A measured plan says when its conversations were measured.
MEASURED = "Estimated at {estimate} from conversations measured on {date}, capped at {cap}."
MEASURED_NO_CAP = "Estimated at {estimate} from conversations measured on {date}. No cap is set: setup asks you for one."
#: The row a measured plan's block gains, and the next step of a plan that is not measured.
MEASURED_ROW = "costliest of {n} conversations, on {date}; prices of {as_of}"
SMOKE_NEXT = "one conversation of each scenario not measured, then plan again"
#: A plan whose estimate is above its cap. `{cost}` carries its own `$`.
OVER_CAP = "The estimate {cost} is above the cap ${cap}. Nothing was started."
#: A plan with no cap: the cap clause gives way to one sentence, and no figure stands in for the cap.
NO_CAP = "No cap is set: setup asks you for one."
NOT_PRICED_NO_CAP = "Not priced: Prove gave no estimate for this run. " + NO_CAP
ESTIMATED_NO_CAP = "Estimated at {estimate}. " + NO_CAP
RECORDED = "It replays recorded replies: no key is used and no model is called."
CAN_CATCH = "It could catch a change of about {points} points."
NOT_KNOWN = "The smallest change it could catch is not known before it runs."
LEFT_OUT = "{n} scenarios are left out, and {u} of those {are} unknown, not clear."
LEFT_OUT_DEFAULT = "{n} scenarios are left out: the change does not reach them in recorded runs."
BEHIND = "poisson.toml is {n} changes behind this repo. The run goes ahead on the file as it is."
#: The same three where the count is one: the noun, its verb and its pronoun follow the count.
ONE_LEFT_OUT = "1 scenario is left out, and {u} of those {are} unknown, not clear."
ONE_LEFT_OUT_DEFAULT = "1 scenario is left out: the change does not reach it in recorded runs."
ONE_BEHIND = "poisson.toml is 1 change behind this repo. The run goes ahead on the file as it is."
APPROVAL = "A person starts it: run the command in `approve_with`, or press Start on its page. This tool cannot."

WAITING = "This plan has not been started. A person starts it with the command in approve_with."
NOT_SAME = "These two runs did not use the same conversations."
REGISTERED = "This folder is now registered with Poisson on this machine. Nothing was accepted and nothing has run."

#: What a plan's question says where nothing typed can answer it.
SCRIPT_MODE = "a run starts only on a y typed at a terminal."
