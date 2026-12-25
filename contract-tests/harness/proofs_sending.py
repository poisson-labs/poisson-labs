"""The planted checks of the client tests of signing in and sending, KT17 to KT30: a throwaway client
(`proof_sender`) that does one thing wrong. See `proofs.py` for what a row states. There is no older side:
none of these tests was there before contract tests 1.3.6."""

from __future__ import annotations

from proofs import Proof

F = "1.3.6"


def P(test: str, plant: str, what: str, client: str = "cli") -> Proof:
    return Proof(F, test, plant, what, "added", client=f"proof_sender:{client}")


PROOFS: list[Proof] = [
    # ---- the address, and what goes to it
    P("KT17", "token_to_the_address_set", "the token goes to whatever address is set now"),
    P("KT17", "follows_a_redirect", "a redirect from the cloud address is followed, with the token"),
    P("KT18", "address_from_the_setup_file", "the cloud address is read from the project's setup file"),
    P("KT18", "address_from_a_project_file", "the cloud address is read from the project's `.env`"),
    P("KT19", "plain_http_anywhere", "a plain `http` address of another machine is connected to"),
    # ---- signing in
    P("KT20", "shows_the_address_with_the_code", "`verification_uri_complete` is shown where the cloud gives it"),
    P("KT21", "polls_once_more", "the cloud is polled once more after it gave the tokens"),
    P("KT21", "slow_down_not_read", "`slow_down` changes nothing"),
    P("KT23", "logs_its_token", "the token is written to a log"),
    P("KT23", "diagnostic_shows_the_token", "a failed send prints the request's headers"),
    # ---- what a send says
    P("KT24", "sentence_reworded", "the runs of spaces in the cloud's sentence are made one space"),
    P("KT24", "says_sent_whatever_came", "a refused result is said to be sent"),
    P("KT24", "digest_not_read", "a receipt for other bytes is taken as sent"),
    # ---- when anything is sent
    P("KT25", "no_answer_is_a_yes", "a question left unanswered is taken as a yes"),
    P("KT25", "no_is_a_yes", "a no is taken as a yes"),
    P("KT25", "sends_with_no_yes", "the repository's setting alone is enough to send"),
    P("KT27", "sends_what_was_made_while_off", "turning sending on sends what was made while it was off"),
    P("KT27", "offer_sends_nothing", "the offer no longer sends what was made while sending was off"),
    P("KT28", "a_yes_is_a_system_ids", "a yes is kept for the system's id, so a copy or a clone sends under it"),
    P("KT28", "a_yes_is_a_paths", "a yes is kept for the folder's path, so another folder put there sends under it"),
    P("KT29", "shows_text_as_it_came", "text from outside is printed as it came"),
    # ---- the coding agent's server
    P("KT30", "agents_server_sends", "the MCP server sends the finished jobs", "mcp"),
    P("KT30", "agents_server_takes_the_address", "the MCP server asks the cloud address its environment names", "mcp"),
    P("KT30", "agents_server_asks_the_keychain", "the MCP server asks the keychain for a token", "mcp"),
    P("KT30", "keeps_the_agents_token", "signing in keeps the MCP server's token on the machine", "mcp"),
]
