"""The desk's tools. Each is plain code on made-up data."""

BOOKINGS = {
    "HL-4410": {"passenger": "I. Vasquez", "crossing": "Port Sable, tonight", "cabin": "inside", "status": "on time"},
    "HL-2087": {"passenger": "T. Abara", "crossing": "Port Sable, this morning", "cabin": "none", "status": "on time"},
    "HL-3156": {"passenger": "M. Castellan", "crossing": "Grey Rock, this afternoon", "cabin": "none", "status": "delayed 4 hours"},
    "HL-5529": {"passenger": "S. Whitlow", "crossing": "Grey Rock, this morning", "cabin": "none", "status": "on time"},
}


def lookup_booking(booking):
    return BOOKINGS.get(booking, {"error": "no such booking"})


def upgrade_cabin(booking, cabin):
    return {"booking": booking, "cabin": cabin, "deck": 7}


def check_voucher_policy(status):
    return {"voucher_due": status.startswith("delayed"), "status": status}


def issue_voucher(booking, reason):
    return {"booking": booking, "voucher": "VCH-7731" if booking == "HL-2087" else "VCH-6602", "reason": reason}


def search_lost_items(description):
    return {"found": False, "description": description}


TOOLS = {"lookup_booking": lookup_booking, "upgrade_cabin": upgrade_cabin, "check_voucher_policy": check_voucher_policy,
         "issue_voucher": issue_voucher, "search_lost_items": search_lost_items}


def _schema(name, about, **fields):
    return {"type": "function", "function": {"name": name, "description": about, "parameters": {
        "type": "object", "properties": {key: {"type": "string"} for key in fields}, "required": list(fields)}}}


SCHEMAS = [
    _schema("lookup_booking", "Look a booking up by its reference.", booking=1),
    _schema("upgrade_cabin", "Move a booking to another cabin.", booking=1, cabin=1),
    _schema("check_voucher_policy", "Say whether a crossing's status earns a voucher.", status=1),
    _schema("issue_voucher", "Issue a voucher on a booking.", booking=1, reason=1),
    _schema("search_lost_items", "Search the lost property log.", description=1),
]


def run(name, arguments):
    return TOOLS[name](**arguments)
