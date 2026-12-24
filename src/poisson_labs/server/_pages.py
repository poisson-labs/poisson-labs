"""What a browser is answered outside `/api/v1`.

Three fixed pages for a browser with no session, which hold no data. A browser with a session gets
the dashboard's own document, `src/poisson_labs/dashboard/index.html`, on every route, and its
scripts, styles and fonts under `/_dashboard/` (`_http.py`); `DOCUMENT` here is said only if that
file is missing from the package.

Every page asks nothing of any other origin, and none holds the token.
"""

from __future__ import annotations

_STYLE = ("body{font:16px/1.5 system-ui,sans-serif;max-width:34rem;margin:18vh auto;padding:0 1.5rem;color:#111;background:#fff}"
          "code{font:0.95em ui-monospace,monospace;background:#f2f2f2;padding:0.1em 0.35em;border-radius:3px}"
          "h1{font-size:1.1rem;margin:0 0 1rem}p{margin:0 0 0.75rem}")


def _page(title: str, body: str) -> bytes:
    return (f"<!doctype html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n"
            f"<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n<title>{title}</title>\n"
            f"<style>{_STYLE}</style>\n</head>\n<body>\n{body}\n</body>\n</html>\n").encode("utf-8")


#: A dashboard page asked with no session and no code.
OPENS_FROM_TERMINAL = _page(
    "Poisson Labs",
    "<h1>Poisson Labs</h1>\n<p>This page opens from your terminal. Run <code>poisson up</code> "
    "and it opens here.</p>\n<p><code>poisson up</code> prints a link that works for one minute. Open it in this browser, "
    "and it brings you to the page you asked for.</p>")

#: A dashboard page asked with a code that was used, is more than a minute old, or was never given.
USED_OR_OLD = _page(
    "Poisson Labs",
    "<h1>Poisson Labs</h1>\n<p>This link has been used or is more than a minute old.</p>\n"
    "<p>Run <code>poisson up</code> for a new one.</p>")

#: A dashboard page, or a one-time link, that a browser asked for ahead of time. Browsers drop it
#: and ask again when the person opens the page; it is read only in one that shows it as it came.
ASKED_AHEAD = _page(
    "Poisson Labs",
    "<h1>Poisson Labs</h1>\n<p>Your browser asked for this page before you opened it. Reload the page to open it.</p>")

#: What a browser with a session gets on every route if the dashboard's own document is missing.
DOCUMENT = _page(
    "Poisson Labs",
    "<h1>Poisson Labs</h1>\n<p>The local server is running, and this browser has a session with it.</p>\n"
    "<p>The pages of the dashboard are not in this version of the lab.</p>")
