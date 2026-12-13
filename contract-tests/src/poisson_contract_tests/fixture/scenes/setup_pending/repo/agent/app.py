"""The example agent. Made up."""

from agent import tools

MODEL = "gpt-4.1"
CLIENT = "openai"


def answer(message):
    """Answer one customer message."""
    order = tools.lookup_order(message)
    if message.wants_refund:
        tools.check_policy(order)
        tools.issue_refund(order)
    if message.new_address:
        tools.update_address(order, message.new_address)
    if message.angry:
        tools.escalate(order)
    return reply(order)


def reply(order):
    return {"closed": True, "order": order}
