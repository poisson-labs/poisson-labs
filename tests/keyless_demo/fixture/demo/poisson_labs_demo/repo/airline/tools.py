"""The airline's tools. Each is plain code on made-up data."""

BOOKINGS = {
    "QF7K2": {"passenger": "R. Okafor", "flight": "PL 204", "status": "cancelled", "fare_class": "flex", "paid_usd": "182.40"},
    "MT4X9": {"passenger": "D. Lindqvist", "flight": "PL 118", "status": "cancelled", "fare_class": "saver", "paid_usd": "96.00"},
    "ZB1R6": {"passenger": "A. Marchetti", "flight": "PL 377", "status": "flown", "fare_class": "flex", "paid_usd": "240.10"},
}


def lookup_booking(booking):
    return BOOKINGS.get(booking, {"error": "no such booking"})


def check_refund_policy(fare_class, status):
    return {"refundable": status == "cancelled", "fare_class": fare_class}


def issue_refund(booking):
    return {"booking": booking, "refunded_usd": BOOKINGS[booking]["paid_usd"]}


def rebook_flight(booking):
    return {"booking": booking, "new_flight": "PL 206", "departs": "09:40"}


def file_baggage_claim(booking, item):
    return {"booking": booking, "claim": "BG-2291", "item": item}


TOOLS = {"lookup_booking": lookup_booking, "check_refund_policy": check_refund_policy, "issue_refund": issue_refund,
         "rebook_flight": rebook_flight, "file_baggage_claim": file_baggage_claim}


def _schema(name, about, **fields):
    return {"type": "function", "function": {"name": name, "description": about, "parameters": {
        "type": "object", "properties": {key: {"type": "string"} for key in fields}, "required": list(fields)}}}


SCHEMAS = [
    _schema("lookup_booking", "Look a booking up by its reference.", booking=1),
    _schema("check_refund_policy", "Say whether a fare can be refunded.", fare_class=1, status=1),
    _schema("issue_refund", "Refund a booking to its payment method.", booking=1),
    _schema("rebook_flight", "Move a booking to the next flight.", booking=1),
    _schema("file_baggage_claim", "File a claim for a lost or damaged bag.", booking=1, item=1),
]


def run(name, arguments):
    return TOOLS[name](**arguments)
