/* Behind a team container's gate.
 *
 * A page is behind the gate when an answer carries the header X-Poisson-Team. Then, and only
 * then, four things read otherwise; a laptop's page never sees the header and is unchanged:
 *   1. Started by: a dashboard start reads "Team · Start", a chat or cli start
 *      "Team · y in a terminal". Every other row of the table is the laptop's.
 *   2. The footer gains "Sign out".
 *   3. The stopped bar reads "The team's server is not answering." and offers no command; an
 *      answer of 401 from the gate (the session ended, by a new passphrase or its seven days)
 *      opens the sign-in page.
 *   4. The top bar's mark reads "team · <address>".
 * The page reads nothing more and shows no figure a laptop does not.
 */
(function () {
  "use strict";
  const PL = window.PL;
  const SIGN_IN = "/_team/login";
  const SIGN_OUT = "/_team/logout";

  const team = (PL.team = { name: null });

  /** Note the gate's header on any answer. True when the page is behind a gate. */
  team.heard = function (reply) {
    const name = reply && reply.headers ? reply.headers.get("X-Poisson-Team") : null;
    if (name) team.name = name;
    return !!team.name;
  };

  team.on = function () {
    return !!team.name;
  };

  /** "Started by" for a start made through the gate, or null for every other row. */
  team.startedBy = function (client) {
    if (client === "dashboard") return "Team · Start";
    if (client === "chat" || client === "cli") return "Team · y in a terminal";
    return null;
  };

  team.mark = function () {
    return `team · ${location.host}`;
  };

  team.NOT_ANSWERING = "The team's server is not answering.";

  /** The gate's sign-in page, keeping the address this page was opened at. */
  team.signIn = function () {
    location.assign(SIGN_IN + "?next=" + encodeURIComponent(location.pathname + location.search));
  };

  /** Sign out ends this browser's session alone. */
  team.signOut = async function () {
    try {
      await fetch(SIGN_OUT, { method: "POST", credentials: "same-origin", cache: "no-store" });
    } catch (e) {
      /* the sign-in page is opened either way */
    }
    location.assign(SIGN_IN);
  };

  /** The footer's Sign out link. */
  team.signOutLink = function () {
    const a = PL.h("a", { href: SIGN_IN, "data-piece": "sign-out" }, "Sign out");
    a.addEventListener("click", (event) => {
      event.preventDefault();
      team.signOut();
    });
    return a;
  };
})();
