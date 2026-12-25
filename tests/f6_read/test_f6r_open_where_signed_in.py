"""The page address a coding agent is given opens in the browser a person is signed in on.

A browser keeps the dashboard's session by the name in the address. The lab opens its pages under
`localhost`, so a page under `127.0.0.1`, the same server, asks the person to sign in again. The
address file names the server by its number: the clients' page addresses take the port from it and
never the number, whichever of the server's names it holds."""

from __future__ import annotations

import pytest

from poisson_labs import client


@pytest.mark.parametrize("host", ["127.0.0.1", "localhost", "[::1]"])
def test_pages_are_named_as_the_lab_opens_them(tmp_path, monkeypatch, host: str) -> None:  # noqa: ANN001
    home = tmp_path / "home"
    home.mkdir()
    (home / client.ADDRESS_NAME).write_text(f"http://{host}:7999/api/v1\n", encoding="utf-8")
    monkeypatch.setattr(client, "home_folder", lambda: home)
    for word in ("mcp", "chat"):
        api = client.at_home(word)
        assert api is not None and api.origin == "http://localhost:7999" and api.port == 7999
        assert api.address.startswith(f"http://{host}:7999"), "the server is asked at another address than its file's"
