"""The example agent's tools. Made up."""


def lookup_order(message):
    return {"id": message.order_id}


def check_policy(order):
    return True


def update_address(order, address):
    order["address"] = address
    return order


def escalate(order):
    order["escalated"] = True
    return order


def issue_refund(order):
    order["refunded"] = True
    return order
