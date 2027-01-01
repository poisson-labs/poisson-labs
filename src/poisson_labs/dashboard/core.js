/* The lab's local dashboard: what every page shares.
 *
 * Calls go to /api/v1 on the page's own origin, with the session cookie the browser holds, the
 * dashboard's client word and the contract's version. The page holds no token and keeps nothing
 * in the browser. Every string a call gives is set as text, never as markup.
 */
(function () {
  "use strict";

  const PL = (window.PL = {});
  const API = "/api/v1";
  const CONTRACT = "1.1";
  const STOPPED_TITLE = "The local server is stopped. Run poisson up.";
  const NOT_RECORDED_TITLE = "This run was not started through the lab, so the lab has no record of who started it.";
  const CREATING = /^\/(systems\/[^/]+\/plans|plans\/[^/]+\/(revise|start))$/;

  PL.STOPPED_TITLE = STOPPED_TITLE;
  PL.NOT_RECORDED_TITLE = NOT_RECORDED_TITLE;

  // ------------------------------------------------------------------ making elements

  /** An element. `attrs` are attributes (a `null` or `false` value is left out); children are
   * elements or strings, and a string is always a text node. */
  function h(tag, attrs, ...children) {
    const el = document.createElement(tag);
    for (const [name, value] of Object.entries(attrs || {})) {
      if (value === null || value === undefined || value === false) continue;
      if (name === "text") el.textContent = String(value);
      else el.setAttribute(name, value === true ? "" : String(value));
    }
    add(el, children);
    return el;
  }

  function add(el, children) {
    for (const child of children.flat(Infinity)) {
      if (child === null || child === undefined || child === false) continue;
      el.append(child instanceof Node ? child : document.createTextNode(String(child)));
    }
    return el;
  }

  const SVG = "http://www.w3.org/2000/svg";

  function svg(tag, attrs, ...children) {
    const el = document.createElementNS(SVG, tag);
    for (const [name, value] of Object.entries(attrs || {})) {
      if (value === null || value === undefined) continue;
      el.setAttribute(name, String(value));
    }
    for (const child of children.flat(Infinity)) if (child) el.append(child);
    return el;
  }

  //: One icon a kind of thing, drawn the same everywhere.
  const ICONS = {
    change: [["path", { d: "M2 6h8M7 3l3 3-3 3" }]],
    run: [["circle", { cx: "6", cy: "6", r: "4.2" }], ["path", { d: "M5 4.2l2.4 1.8L5 7.8z" }]],
    scenario: [["rect", { x: "1.8", y: "2.2", width: "8.4", height: "7.6", rx: "1.4" }], ["path", { d: "M3.8 4.8h4.4M3.8 7.2h2.8" }]],
    part: [["rect", { x: "1.8", y: "1.8", width: "3.6", height: "3.6", rx: "0.8" }], ["rect", { x: "6.6", y: "6.6", width: "3.6", height: "3.6", rx: "0.8" }], ["path", { d: "M5.4 3.6h2.4v3" }]],
    conversation: [["path", { d: "M2 3h8v5H5.5L3 10V8H2z" }]],
  };

  function icon(kind) {
    return svg("svg", { "data-icon": kind, viewBox: "0 0 12 12", width: "12", height: "12", "aria-hidden": "true", focusable: "false" },
      ...ICONS[kind].map(([tag, attrs]) => svg(tag, attrs)));
  }

  const KIND_WORDS = { change: "A change", run: "A run", scenario: "A scenario", part: "A part of the system", conversation: "A conversation" };

  /** A chip: the thing's kind (its icon and the words of its title) and its name; a link to the
   * thing's page when it has one, else muted and not a link. */
  function chip(kind, name, href, title) {
    const words = title || `${KIND_WORDS[kind]}: ${name}`;
    if (href) return h("a", { class: "chip", "data-chip": kind, href, title: words }, icon(kind), String(name));
    return h("span", { class: "chip", "data-chip": kind, "data-muted": true, title: words }, icon(kind), String(name));
  }

  function badge(word, tone, more) {
    return h("span", Object.assign({ class: "badge", "data-piece": "badge", "data-tone": tone || "neutral" }, more || {}), word);
  }

  //: The tone of a verdict word of Prove's: worse is orange, safer cobalt, and the word always
  //: carries the meaning.
  function toneOf(verdict) {
    return ({ worse: "worse", safer: "safer", trade: "trade", higher: "direction", lower: "direction", mixed: "direction",
              "too small to tell": "outline", "no significant change": "neutral" })[verdict] || "neutral";
  }

  function notRecorded() {
    return h("span", { class: "notrec", title: NOT_RECORDED_TITLE }, "not recorded");
  }

  function money(value) {
    if (value === null || value === undefined || value === "") return h("span", { class: "notrec" }, "not priced");
    return "$" + String(value);
  }

  function pad2(n) { return String(n).padStart(2, "0"); }

  /** A time as the call gives it, in a `time` element, read in UTC. */
  function when(iso, more) {
    if (!iso) return h("span", { class: "mut" }, "not recorded");
    const d = new Date(iso);
    const shown = isNaN(d) ? String(iso) : `${d.getUTCFullYear()}-${pad2(d.getUTCMonth() + 1)}-${pad2(d.getUTCDate())} ${pad2(d.getUTCHours())}:${pad2(d.getUTCMinutes())} UTC`;
    return h("time", Object.assign({ datetime: iso }, more || {}), shown);
  }

  function clock(d) {
    return h("time", { datetime: d.toISOString() }, `${pad2(d.getUTCHours())}:${pad2(d.getUTCMinutes())}:${pad2(d.getUTCSeconds())} UTC`);
  }

  function plural(n, one, many) { return `${n} ${n === 1 ? one : (many || one + "s")}`; }

  /** A length of time in seconds, in a `time` element with its ISO duration. */
  function duration(secs) {
    const s = Math.max(0, Math.round(secs));
    const words = s < 60 ? `${s} s` : s < 3600 ? `${Math.floor(s / 60)} min ${s % 60} s` : `${Math.floor(s / 3600)} h ${Math.floor((s % 3600) / 60)} min`;
    return h("time", { datetime: `PT${s}S` }, words);
  }
  PL.duration = duration;

  // ------------------------------------------------------------------ what recorded runs did not show

  /** The scenarios recorded runs did not show reaching a change: their ids, how many conversations
   * those runs were, and the UTC days of the first and the last. Read from an answer's own
   * document, as the server reads a plan's `not_seen` from it. `null` when there is none. */
  PL.notSeenOf = (doc) => {
    const rows = (((doc || {}).walk || {}).scenarios || []).filter((x) => x.outcome === "not_seen");
    if (!rows.length) return null;
    const ids = new Set(rows.map((x) => x.scenario));
    const days = (times) => times.filter((at) => at && !isNaN(new Date(at))).map((at) => new Date(at).toISOString().slice(0, 10)).sort();
    const first = days(((doc.map || {}).scenarios || []).filter((x) => ids.has(x.scenario)).map((x) => x.since));
    const last = days(rows.map((x) => x.last_at));
    const end = last[last.length - 1] || null;
    return { scenarios: [...ids], conversations: rows.reduce((n, x) => n + x.runs, 0), first_day: first[0] || end, last_day: end };
  };

  /** "in 66 conversations recorded 2026-12-10 to 2026-12-25": how many, and when. */
  PL.seenIn = (seen) => {
    const day = (iso) => h("time", { datetime: iso }, iso);
    return [`in ${plural(seen.conversations, "conversation")} recorded `, day(seen.first_day), seen.first_day === seen.last_day ? null : [" to ", day(seen.last_day)]];
  };

  /** "5 scenarios were not seen to reach this change, in … recorded …." */
  PL.notSeenLine = (seen) => {
    const n = seen.scenarios.length;
    return [`${plural(n, "scenario")} ${n === 1 ? "was" : "were"} not seen to reach this change, `, PL.seenIn(seen), "."];
  };

  /** Why `n` scenarios were left out, after the line that says they were. `seen` is `null` for a
   * plan kept without how many conversations and when. */
  PL.whyLeftOut = (n, seen, what) => [`${n === 1 ? "It was" : "They were"} not seen to reach ${what}`, seen ? [", ", PL.seenIn(seen)] : " in recorded runs",
    ". ", PL.OLDER_CODE];
  PL.OLDER_CODE = "Those runs may be of older code.";

  /** The scenarios a comparison left out because its baseline never ran them, as the answer says
   * it (`words._plan.was_not_compared`), with every name as code. `null` where there is none. */
  PL.neverRan = (tested) => (Array.isArray((tested || {}).not_in_baseline) ? tested.not_in_baseline : []);
  PL.notComparedLine = (names) => {
    if (!names.length) return null;
    const shown = names.slice(0, 3).map((name) => h("code", {}, name)), rest = names.length - shown.length, one = names.length === 1;
    return [shown.map((name, i) => [i === 0 ? "" : i === shown.length - 1 && !rest ? " and " : ", ", name]), rest ? ` and ${rest} more` : "",
      ` ${one ? "was" : "were"} not compared: the baseline never ran ${one ? "it" : "them"}.`];
  };

  // ------------------------------------------------------------------ copying

  function copyText(text) {
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        const done = navigator.clipboard.writeText(text);
        if (done && done.catch) done.catch(() => undefined);
        return;
      }
    } catch (e) { /* the copy event below */ }
    const put = (event) => { event.clipboardData.setData("text/plain", text); event.preventDefault(); };
    document.addEventListener("copy", put, { once: true });
    try { document.execCommand("copy"); } catch (e) { /* nothing more to try */ }
    document.removeEventListener("copy", put);
  }

  /** A Copy button. Its words are "Copy" and, unless `bare`, what it copies. */
  function copyButton(text, opts) {
    const o = opts || {};
    const label = o.label || (o.bare ? "Copy" : `Copy ${text}`);
    const b = h("button", { type: "button", class: o.primary ? "btn" : (o.quiet ? "btn3" : "btn2"), "data-copy": text,
                            "data-primary": o.primary ? true : null, "aria-label": o.bare ? `Copy ${text}` : null }, label);
    b.addEventListener("click", () => copyText(text));
    return b;
  }

  /** A command row: the command in a `code`, and its Copy. */
  function ranRow(ran, label) {
    return h("div", { class: "cmd", "data-piece": "ran" }, label ? h("span", { class: "label" }, label) : null, h("code", {}, ran), copyButton(ran, { bare: true, quiet: true }));
  }

  // ------------------------------------------------------------------ "started by"

  const AGENT = "Coding agent";

  /** A plan's maker: its `made_by` word, and the name its program declared (`made_by_name`).
   * Given a plan, or the word alone. */
  function makerOf(plan) {
    if (plan && typeof plan === "object") return { word: plan.made_by, name: typeof plan.made_by_name === "string" && plan.made_by_name ? plan.made_by_name : null };
    return { word: plan, name: null };
  }

  /** Whether a plan is one `poisson demo` makes and starts without a question on a demo system:
   * the command's own baseline or comparison, with no key to use and nothing to pay. Any other
   * run on a demo system starts as on any system, when a person says yes. */
  function demoOwn(plan) {
    if (!plan || typeof plan !== "object" || plan.made_by !== "cli" || !["baseline", "compare"].includes(plan.kind)) return false;
    const free = plan.estimate_usd !== null && plan.estimate_usd !== undefined && plan.estimate_usd !== "" && Number(plan.estimate_usd) === 0;
    return free && !(Array.isArray(plan.keys) && plan.keys.length);
  }

  const TYPED_Y = " · y in the terminal";
  const BY_THE_DEMO = " · poisson demo";

  /** Started by, worded from `started`. `plan` is the run's plan, or its
   * `made_by` word. `demo` is the system's demo record where the page has it: with the plan, it
   * says at once whether the run is one the demo's command started without asking. Where the
   * page has not both, the words are put right once the page is shown (`demoStarts`). */
  function startedBy(started, plan, demo) {
    const madeBy = makerOf(plan).word;
    if (started === null || started === undefined) return notRecorded();
    const by = started.by || {};
    const id = by.id;
    const client = started.client;
    const trigger = started.trigger;
    const knownTrigger = trigger === undefined || trigger === null || ["manual", "ci", "cron", "change"].includes(trigger);
    if (id === "action") return "GitHub action · pull request";
    if (id === "scheduler") return "Scheduler";
    if (id === "runner") return "Change runner";
    if (!knownTrigger) return "unknown";
    if (behindGate() && madeBy !== "mcp") {
      const team = PL.team.startedBy(client);       // no person's name behind a team container's gate
      if (team) return team;
    }
    const who = by.name || "You";
    if (madeBy === "mcp") return `${makerOf(plan).name || by.name || AGENT} · plan, you approved`;
    if (client === "dashboard") return `${who} · Start`;
    if (client === "chat" || client === "cli") {
      const own = client === "cli" && !!demo && demoOwn(plan);
      return h("span", { "data-started": client, "data-plan": typeof started.plan === "string" ? started.plan : null }, who + (own ? BY_THE_DEMO : TYPED_Y));
    }
    return "unknown";
  }

  /** Who planned a plan that has not started. `plan` is the plan, or its `made_by` word. */
  function plannedBy(plan) {
    const madeBy = makerOf(plan).word;
    if (madeBy === "mcp") return `${makerOf(plan).name || AGENT} · plan`;
    if (madeBy === "dashboard") return "You · plan";
    if (madeBy === "chat" || madeBy === "cli") return "You · plan in the terminal";
    if (madeBy === null || madeBy === undefined) return h("span", { class: "notrec", title: "The lab has no record of who made this plan." }, "not recorded");
    return "unknown";
  }

  /** Whether this page is behind a team container's gate (team.js). */
  function behindGate() {
    return !!(PL.team && PL.team.on());
  }

  /** Every answer is read for the gate's header (team.js). */
  function noteGate(reply) {
    if (PL.team && reply) PL.team.heard(reply);
  }

  // ------------------------------------------------------------------ calls

  class CallError extends Error {
    constructor(status, doc, url) {
      super(`${status} ${url}`);
      this.status = status;
      this.doc = doc || null;
      this.url = url;
      this.reason = doc && doc.reason;
      this.sentence = doc && doc.sentence;
    }
  }
  PL.CallError = CallError;

  function key() {
    const bytes = new Uint8Array(16);
    crypto.getRandomValues(bytes);
    return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
  }

  function queryText(query) {
    if (!query) return "";
    const pairs = [];
    for (const [name, value] of Object.entries(query)) {
      if (value === null || value === undefined) continue;
      for (const one of Array.isArray(value) ? value : [value]) pairs.push([name, String(one)]);
    }
    return pairs.length ? "?" + new URLSearchParams(pairs).toString() : "";
  }

  const state = (PL.state = { stopped: false, expired: false, lastHeard: null, unloading: false, render: 0, ctx: null });

  /** One call. Each is listed in the render's `tried`, so an error can name it. */
  async function call(ctx, method, path, opts) {
    const o = opts || {};
    const url = API + path + queryText(o.query);
    const headers = { "X-Poisson-Client": "dashboard", "X-Poisson-Contract": CONTRACT, Accept: "application/json" };
    if (o.content) headers["X-Poisson-Content"] = "yes";
    if (o.body !== undefined) headers["Content-Type"] = "application/json";
    if (method === "POST" && CREATING.test(path)) headers["Idempotency-Key"] = key();
    const tried = { method, url, status: null, sentence: null };
    if (ctx) ctx.tried.push(tried);
    let reply;
    try {
      reply = await fetch(url, { method, headers, body: o.body === undefined ? undefined : JSON.stringify(o.body), credentials: "same-origin", cache: "no-store" });
    } catch (e) {
      tried.sentence = "no answer";
      lost();
      throw new CallError(0, null, url);
    }
    tried.status = reply.status;
    noteGate(reply);
    if (o.lean && reply.ok) {
      // An action whose answer the page does not read (Start, Stop, Accept, Skip): it reads the
      // page again at once rather than wait for an answer body it would not use.
      heard();
      return null;
    }
    let text = "";
    try { text = await reply.text(); } catch (e) { text = ""; }
    let doc = null;
    try { doc = text ? JSON.parse(text) : null; } catch (e) { doc = null; }
    if (!reply.ok) {
      tried.sentence = (doc && doc.sentence) || null;
      if (reply.status === 401) expired();
      throw new CallError(reply.status, doc, url);
    }
    heard();
    return doc;
  }
  PL.call = call;

  /** Every item of one of the server's lists, in its order: a page of the list at a time, by its
   * cursor. The answer is the first page's own document, holding every item. `read(path, query)`
   * makes one call. */
  async function wholeList(read, path, query) {
    const asked = Object.assign({}, query || {}, { limit: 200 });
    const first = await read(path, asked);
    if (!first || !Array.isArray(first.items)) return first;
    const items = first.items.slice();
    let page = first;
    while (typeof page.next_cursor === "string" && page.items.length) {
      page = await read(path, Object.assign({}, asked, { cursor: page.next_cursor }));
      if (!page || !Array.isArray(page.items)) break;
      items.push(...page.items);
    }
    return Object.assign({}, first, { items });
  }
  PL.wholeList = wholeList;

  /** The conversations a run going on has finished so far, a look at a time. Gives a function that
   * makes one look with `read(path, query)` and answers every conversation finished, `null` when
   * the run could not be read. A look asks for what an earlier one could not have seen: a run of
   * one page is asked for whole, and a longer one a scenario at a time, from the end of what can
   * no longer change, and not at all for a scenario all of whose `tries` are finished. */
  function finishedSoFar(run, scenarios, tries) {
    const path = `/runs/${encodeURIComponent(run)}/rows`;
    const seen = scenarios.map((id) => ({ id, kept: [], rest: [], from: null }));
    let long = false;
    async function on(one, read) {
      const rest = [];
      let cursor = one.from;
      for (;;) {
        const page = await read(path, Object.assign({ scenario: one.id, limit: 200 }, cursor ? { cursor } : {}));
        const items = (page && page.items) || [];
        cursor = page && typeof page.next_cursor === "string" && items.length ? page.next_cursor : null;
        // A full page of the first tries, with none missing between them, stays as it is.
        if (cursor && !rest.length && items.every((x, i) => x.replicate === one.kept.length + i)) {
          one.rest = [];
          one.kept.push(...items);
          one.from = cursor;
        } else rest.push(...items);
        if (!cursor) break;
      }
      one.rest = rest;
    }
    return async function look(read) {
      try {
        if (!long) {
          const first = await read(path, { limit: 200 });
          if (!first || !Array.isArray(first.items)) return null;
          if (typeof first.next_cursor !== "string") return first.items;
          long = true;
        }
        await Promise.all(seen.filter((one) => !(tries > 0 && one.kept.length + one.rest.length >= tries)).map((one) => on(one, read)));
        return seen.flatMap((one) => [...one.kept, ...one.rest]);
      } catch (e) { return null; }
    };
  }
  PL.finishedSoFar = finishedSoFar;

  // ------------------------------------------------------------------ one render's context

  class Ctx {
    constructor(route) {
      this.n = ++state.render;
      this.route = route;
      this.tried = [];
      this.memo = new Map();
      this.timers = [];
    }
    get alive() { return this.n === state.render; }
    get(path, query) {
      const k = path + queryText(query);
      if (!this.memo.has(k)) {
        const p = call(this, "GET", path, { query });
        p.catch(() => undefined);
        this.memo.set(k, p);
      }
      return this.memo.get(k);
    }
    /** The same, answering `fallback` in place of a failure. */
    maybe(path, query, fallback) {
      return this.get(path, query).catch(() => (fallback === undefined ? null : fallback));
    }
    /** A whole list, however many pages the server gives it in. */
    all(path, query) { return wholeList((p, q) => this.get(p, q), path, query); }
    /** The same, answering `fallback` in place of a failure. */
    maybeAll(path, query, fallback) {
      return this.all(path, query).catch(() => (fallback === undefined ? null : fallback));
    }
    post(path, body, opts) { return call(this, "POST", path, Object.assign({ body }, opts || {})); }
    later(fn, ms) {
      const t = setTimeout(() => { if (this.alive) fn(); }, ms);
      this.timers.push(t);
      return t;
    }
  }
  PL.Ctx = Ctx;

  // ------------------------------------------------------------------ routes

  function route(loc) {
    const parts = loc.pathname.split("/").filter(Boolean).map((p) => { try { return decodeURIComponent(p); } catch (e) { return p; } });
    const q = new URLSearchParams(loc.search);
    const r = { parts, q, system: null, page: "none" };
    if (parts.length === 0) return Object.assign(r, { page: "root" });
    if (parts[0] === "systems") return Object.assign(r, { page: parts.length === 1 ? "P11" : "none" });
    if (parts[0] === "cloud") return Object.assign(r, { page: parts.length === 1 ? "P12" : "none" });
    if (parts[0] === "_dashboard" || parts[0] === "api") return r;
    r.system = parts[0];
    const [, a, b, c, d] = parts;
    const n = parts.length;
    if (n === 1) return Object.assign(r, { page: "system" });
    if (a === "changes" && n === 2) return Object.assign(r, { page: "P1" });
    if (a === "changes" && n === 3) return Object.assign(r, { page: "P2", change: b });
    if (a === "runs" && n === 2) return Object.assign(r, { page: "P3" });
    if (a === "runs" && n === 3) return Object.assign(r, { page: "P4", run: b });
    if (a === "runs" && n === 5 && c === "conversations") return Object.assign(r, { page: "P8", run: b, row: d });
    if (a === "baselines" && n === 3) return Object.assign(r, { page: "P5", run: b });
    if (a === "scenarios" && n === 2) return Object.assign(r, { page: "P6" });
    if (a === "scenarios" && n === 3) return Object.assign(r, { page: "P7", scenario: b });
    if (a === "map" && n === 2) return Object.assign(r, { page: "P9" });
    if (a === "setup" && n === 2) return Object.assign(r, { page: "P10" });
    return r;
  }
  PL.routeOf = route;

  function enc(s) { return encodeURIComponent(s); }

  const routes = (PL.routes = {
    changes: (s) => `/${enc(s)}/changes`,
    change: (s, name) => `/${enc(s)}/changes/${enc(numberOf(name))}`,
    runs: (s) => `/${enc(s)}/runs`,
    run: (s, name) => `/${enc(s)}/runs/${enc(name)}`,
    baseline: (s, name) => `/${enc(s)}/baselines/${enc(name)}`,
    scenarios: (s) => `/${enc(s)}/scenarios`,
    scenario: (s, id, change) => `/${enc(s)}/scenarios/${enc(id)}` + (change ? `?change=${enc(change)}` : ""),
    conversation: (s, run, scenario, seed, rowId) => `/${enc(s)}/runs/${enc(run)}/conversations/` + (seed === null || seed === undefined ? enc(rowId) : `${enc(scenario)}:${seed}`),
    map: (s) => `/${enc(s)}/map`,
    part: (s, id) => `/${enc(s)}/map?part=${enc(id)}`,
    setup: (s) => `/${enc(s)}/setup`,
    systems: () => "/systems",
    cloud: () => "/cloud",
  });

  /** A change's number on the dashboard: its comparison's `n`, the end of its name. */
  function numberOf(name) {
    const m = /-(\d+)$/.exec(String(name));
    return m ? m[1] : String(name);
  }
  PL.numberOf = numberOf;

  /** The arm run of a compare plan or comparison shares its number. */
  function armOf(name) { return String(name).replace(/-compare-(\d+)$/, "-arm-$1"); }
  function compareOf(name) { return String(name).replace(/-arm-(\d+)$/, "-compare-$1"); }
  /** The runs a plan makes, by the names its job holds them under: a fix check's old side and
   * new side, an experiment's side a and side b, in the order they run; a comparison's `…-arm-N`;
   * any other plan's one run shares its name. */
  function runsOfPlan(plan) {
    if (plan.kind === "fix") return [`${plan.name}-old`, `${plan.name}-new`];
    if (plan.kind === "experiment") return [`${plan.name}-a`, `${plan.name}-b`];
    return [plan.kind === "compare" ? armOf(plan.name) : plan.name];
  }
  PL.armOf = armOf;
  PL.compareOf = compareOf;
  PL.runsOfPlan = runsOfPlan;

  function changeChip(s, name, listed) {
    const shown = "#" + numberOf(name);
    if (listed) return chip("change", shown, routes.change(s, name), `A change measured on this machine: ${name}`);
    return chip("change", shown, null, `A change that is not among the 10 kept on this machine: ${name}`);
  }

  function runChip(s, name, baseline) {
    return chip("run", name, baseline ? routes.baseline(s, name) : routes.run(s, name), baseline ? `The baseline run: ${name}` : `A run: ${name}`);
  }

  function scenarioChip(s, id) { return chip("scenario", id, routes.scenario(s, id), `A scenario: ${id}`); }

  function partChip(s, id, name) { return chip("part", name, routes.part(s, id), `A part of the system: ${name}`); }

  function conversationChip(s, run, scenario, seed, rowId, replicate) {
    const name = seed === null || seed === undefined ? `try ${replicate}` : `seed ${seed}`;
    return chip("conversation", name, routes.conversation(s, run, scenario, seed, rowId), `A conversation of ${scenario}: ${name}`);
  }

  // ------------------------------------------------------------------ navigating

  /** A link that needs no local server: Poisson Cloud's email link, and its page on another origin. */
  function isMail(a) {
    return (a.getAttribute("href") || "").toLowerCase().startsWith("mailto:") || a.hasAttribute("data-elsewhere");
  }

  const main = () => document.querySelector("main");

  function go(href, replace) {
    const url = new URL(href, location.href);
    if (url.origin !== location.origin) { location.href = url.href; return; }
    if (replace) history.replaceState(null, "", url.pathname + url.search);
    else history.pushState(null, "", url.pathname + url.search);
    render();
  }
  PL.go = go;

  /** Change the address's query without reading anything again. */
  function setQuery(changes, push) {
    const url = new URL(location.href);
    for (const [name, value] of Object.entries(changes)) {
      url.searchParams.delete(name);
      if (value === null || value === undefined || value === false) continue;
      for (const one of Array.isArray(value) ? value : [value]) url.searchParams.append(name, String(one));
    }
    const target = url.pathname + url.search;
    if (push) history.pushState(null, "", target);
    else history.replaceState(null, "", target);
  }
  PL.setQuery = setQuery;

  document.addEventListener("click", (event) => {
    if (state.stopped || state.expired) {
      const link = event.target.closest && event.target.closest("a[href]");
      const copy = event.target.closest && event.target.closest("button[data-copy]");
      if ((link && isMail(link)) || copy) return;
      event.preventDefault();
      event.stopPropagation();
      return;
    }
    if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    const link = event.target.closest && event.target.closest("a[href]");
    if (!link || link.target) return;
    const href = link.getAttribute("href");
    if (!href || href.startsWith("#") || /^[a-z]+:/i.test(href) && !href.startsWith(location.origin)) return;
    const url = new URL(href, location.href);
    if (url.origin !== location.origin || url.pathname.startsWith("/_dashboard/") || url.pathname.startsWith(API)) return;
    event.preventDefault();
    go(url.pathname + url.search);
  }, true);

  window.addEventListener("popstate", () => render());
  window.addEventListener("pagehide", () => { state.unloading = true; });
  window.addEventListener("beforeunload", () => { state.unloading = true; });

  // ------------------------------------------------------------------ the page's frame

  const PAGES = {};
  PL.page = (id, fn) => { PAGES[id] = fn; };

  const TITLES = { P1: "Changes", P3: "Runs", P6: "Scenarios", P9: "System map", P10: "Setup", P11: "Systems on this machine", P12: "Poisson Cloud", none: "No page at this address" };

  function titleOf(r) {
    if (r.page === "P2") return `Change #${numberOf(r.change)}`;
    if (r.page === "P4") return String(r.run).replace(new RegExp("^" + escapeRe(r.system) + "-"), "");
    if (r.page === "P5") return String(r.run).replace(new RegExp("^" + escapeRe(r.system) + "-"), "");
    if (r.page === "P7") return r.scenario;
    if (r.page === "P8") return conversationTitle(r.row);
    return TITLES[r.page] || "Poisson Labs";
  }

  function conversationTitle(row) {
    const m = /^(.*):(\d+)$/.exec(String(row));
    return m ? `${m[1]} seed ${m[2]}` : String(row);
  }

  function escapeRe(s) { return String(s).replace(/[.*+?^${}()|[\]\\]/g, "\\$&"); }

  /** The head of a page: the breadcrumb, the title (`h1`), badges and the one primary action. */
  function head(crumbs, title, more) {
    const bits = [];
    if (crumbs && crumbs.length) {
      bits.push(h("nav", { class: "crumbs", "data-piece": "breadcrumb", "aria-label": "Where this page is" },
        crumbs.map((c, i) => [i ? h("span", { "aria-hidden": "true" }, "/") : null, c])));
    }
    bits.push(h("div", { class: "ph" }, h("h1", { "data-piece": "title" }, title), more || []));
    return bits;
  }

  /** Put a page into `main`, with its id and state. */
  function show(ctx, page, pageState, ...children) {
    if (!ctx.alive) return null;
    const m = main();
    m.replaceChildren();
    m.dataset.page = page;
    m.dataset.state = pageState;
    add(m, children);
    applyStopped();
    demoLine(ctx, m, page);
    demoStarts(ctx, m, page);
    return m;
  }
  PL.show = show;

  /** On a demo system, the two runs `poisson demo` starts are started without a question: no
   * `y` is typed for them. A page that words a start from the terminal without that run's plan
   * at hand says so here, from the system's record and its plans, once it is shown. */
  function demoStarts(ctx, m, page) {
    const s = ctx.route && ctx.route.system;
    if (!s || !m.querySelector('[data-started="cli"][data-plan]')) return;
    Promise.all([ctx.maybe(`/systems/${enc(s)}`), ctx.maybeAll(`/systems/${enc(s)}/plans`)]).then(([system, plans]) => {
      if (!ctx.alive || m.dataset.page !== page || !system || !system.demo || !plans) return;
      const own = new Set((plans.items || []).filter(demoOwn).map((plan) => plan.name));
      for (const said of m.querySelectorAll('[data-started="cli"][data-plan]')) {
        if (own.has(said.dataset.plan) && said.textContent.endsWith(TYPED_Y)) said.textContent = said.textContent.slice(0, -TYPED_Y.length) + BY_THE_DEMO;
      }
    });
  }

  /** On a demo system, every page says so in one line above its title: that this is the keyless
   * demo, the model and the day its replies were recorded, and where what the edit did is. The
   * change's own page holds the whole banner, and is given no line. */
  function demoLine(ctx, m, page) {
    const s = ctx.route && ctx.route.system;
    if (!s || page === "P11" || page === "P12" || m.querySelector('[data-piece="demo-banner"]')) return;
    ctx.maybe(`/systems/${enc(s)}`).then((system) => {
      const demo = system && system.demo;
      if (!ctx.alive || !demo || m.dataset.page !== page || m.querySelector('[data-piece="demo-banner"]')) return;
      const day = typeof demo.recorded_at === "string" ? demo.recorded_at.slice(0, 10) : null;
      const latest = system.latest && system.latest.name;
      m.prepend(h("p", { class: "demoline", "data-piece": "demo-banner", "data-size": "line" },
        h("b", {}, "The keyless demo"),
        h("span", {}, "a sample agent on recorded replies", demo.model ? [" from ", h("code", {}, String(demo.model))] : null, day ? `, ${day}` : "",
          ". No model is called."),
        latest ? h("a", { class: "lnk", href: routes.change(s, latest) }, "What the edit did →") : null));
      applyStopped();
    });
  }

  function loading(r) {
    const m = main();
    m.replaceChildren();
    m.dataset.page = r.page === "system" || r.page === "root" ? (r.page === "system" ? "P1" : "P11") : r.page;
    m.dataset.state = "loading";
    const crumbs = r.system && r.page !== "system" ? [h("span", {}, r.system)] : [];
    add(m, [head(crumbs, titleOf(r)), h("p", { class: "reading", "data-piece": "reading" }, "Reading ", h("code", {}, location.pathname), "…"),
      h("div", { class: "sheet", "aria-hidden": "true" },
        [0, 1, 2].map(() => h("div", { class: "skr" }, [0, 1, 2, 3].map(() => h("span", { class: "sk" })))))]);
  }

  /** The error state: what could not be read, each call tried, and `poisson doctor`. */
  function error(ctx, page, title, opts) {
    const o = opts || {};
    const failed = ctx.tried.filter((t) => t.status === null || t.status >= 400);
    const list = (failed.length ? failed : ctx.tried).map((t) =>
      h("li", {}, `${t.method} ${t.url}` + (t.status ? ` answered ${t.status}` : " had no answer") + (t.sentence ? `: ${t.sentence}` : "")));
    return show(ctx, page, o.state || "error",
      head(o.crumbs, title, badge("could not read", "worse")),
      h("div", { class: "sheet" }, h("div", { class: "empty", "data-piece": "empty" },
        h("h2", {}, o.heading || "This page could not read what it needs from the local server."),
        h("p", {}, o.sentence || "Each call it tried is below. poisson doctor says what is wrong."),
        h("ul", { class: "tried", "data-piece": "tried" }, list),
        h("div", { class: "acts" }, copyButton("poisson doctor", { primary: true })))));
  }
  PL.error = error;

  // ------------------------------------------------------------------ the top bar, the tabs, the footer

  function topbar(r, systems) {
    const bar = document.querySelector('[data-piece="topbar"]');
    const s = r.system;
    const known = systems && systems.some((x) => x.name === s);
    const name = s && known ? s : (systems && systems.length === 1 ? systems[0].name : "Systems");
    bar.replaceChildren(
      h("span", { class: "mark", title: "Poisson Labs" }, "\u03bb"),
      h("span", { class: "slash", "aria-hidden": "true" }, "/"),
      h("a", { class: "sysname", href: routes.systems(), "data-piece": "system-name", title: "Systems on this machine" }, name),
      h("span", { class: "sp" }),
      liveWords());
  }

  function liveWords() {
    if (state.stopped || state.expired) return h("span", { class: "local", "data-piece": "local", "data-live": "false" }, h("span", { class: "dot", "aria-hidden": "true" }), "not live");
    return h("span", { class: "local", "data-piece": "local" }, h("span", { class: "dot", "aria-hidden": "true" }), behindGate() ? PL.team.mark() : `local · ${location.host}`);
  }

  function refreshLive() {
    const old = document.querySelector('[data-piece="local"]');
    if (old) old.replaceWith(liveWords());
  }

  const TABS = [["changes", "Changes", routes.changes], ["runs", "Runs", routes.runs], ["scenarios", "Scenarios", routes.scenarios],
                ["map", "System map", routes.map], ["setup", "Setup", routes.setup]];
  const TAB_OF = { P1: "changes", P2: "changes", P3: "runs", P4: "runs", P5: "runs", P6: "scenarios", P7: "scenarios", P8: "runs", P9: "map", P10: "setup" };

  function tabs(r, counts) {
    const nav = document.querySelector('[data-piece="tabs"]');
    if (!r.system || !counts || r.page === "P11" || r.page === "P12" || r.page === "none") { nav.replaceChildren(); return; }
    const c = counts || {};
    nav.replaceChildren(...TABS.map(([id, words, to]) => {
      const a = h("a", { href: to(r.system), "data-tab": id, "aria-current": TAB_OF[r.page] === id ? "page" : null }, words);
      const count = c[id];
      // Setup's count is of changes waiting to be read: none waiting shows no count.
      if (count !== undefined && count !== null && !(id === "setup" && count === 0)) a.append(h("span", { class: "count", "data-tab-count": true, "data-tone": id === "setup" && count > 0 ? "worse" : null }, String(count)));
      if (id === "runs" && c.running) a.append(h("span", { class: "livedot", "data-running-dot": true, title: "A run is going" }));
      return a;
    }));
    applyStopped();
  }

  function footer(doctor) {
    const f = document.querySelector('footer[data-piece="footer"] .w');
    const bits = [h("span", {}, "this page reads local files and makes no calls to Poisson"), h("span", {}, location.host)];
    if (doctor) {
      const backend = doctor.backend || {};
      bits.push(h("span", {}, `${backend.name || "poisson-labs"} ${backend.version || "(version not known)"}`));
      const tools = Array.isArray(doctor.tools) ? doctor.tools
        : Object.entries(doctor.tools && typeof doctor.tools === "object" ? doctor.tools : {}).map(([name, t]) => Object.assign({ name }, t || {}));
      for (const tool of tools) bits.push(h("span", {}, `${tool.name} ${(tool && tool.version) || "(version not known)"}`));
      if (doctor.wording && doctor.wording.model) bits.push(h("span", {}, `wording: ${doctor.wording.model}`));
    }
    bits.push(h("a", { href: routes.cloud() }, "Poisson Cloud"));
    if (behindGate()) bits.push(PL.team.signOutLink());
    f.replaceChildren(...bits);
    applyStopped();
  }

  /** The rows of the Runs page, shared with the Runs tab's count: every run, and every plan or job
   * that has no run yet. A compare plan's run is its `…-arm-N`; any other plan's shares its name. */
  function runRows(runs, plans, jobs) {
    const rows = [];
    const byName = new Map();
    for (const run of runs || []) { const row = { name: run.name, run }; rows.push(row); byName.set(run.name, row); }
    const jobOf = new Map((jobs || []).map((j) => [j.name, j]));
    for (const plan of plans || []) {
      const runName = plan.kind === "compare" ? armOf(plan.name) : plan.name;
      const job = plan.job ? jobOf.get(plan.job) || null : jobOf.get(plan.name) || null;
      const row = byName.get(runName);
      if (row) { row.plan = plan; row.job = job; continue; }
      const added = { name: plan.name, plan, job };
      rows.push(added);
      byName.set(plan.name, added);
    }
    for (const job of jobs || []) {
      if (byName.has(job.name) || byName.has(job.kind === "compare" ? armOf(job.name) : job.name)) {
        const row = byName.get(job.name) || byName.get(armOf(job.name));
        if (row && !row.job) row.job = job;
        continue;
      }
      const added = { name: job.name, job };
      rows.push(added);
      byName.set(job.name, added);
    }
    // Newest first, whatever it is: a plan just made or a job just started sits above every
    // finished run. Rows of one instant keep the order they were listed in.
    const at = (row) => String((row.run && row.run.created_at) || (row.job && row.job.created_at) || (row.plan && row.plan.created_at) || "");
    return rows.map((row, i) => [row, i]).sort((x, y) => (at(x[0]) < at(y[0]) ? 1 : at(x[0]) > at(y[0]) ? -1 : x[1] - y[1])).map(([row]) => row);
  }
  PL.runRows = runRows;

  /** The shared frame of one render: the top bar, the tabs and the footer. A page's own calls
   * are its own; these only fill the frame, and a failure here leaves the frame plainer. */
  function frame(ctx) {
    const r = ctx.route;
    const systems = ctx.maybeAll("/systems");
    systems.then((list) => { if (ctx.alive) topbar(r, list && list.items); });
    ctx.maybe("/doctor").then((doc) => { if (ctx.alive) footer(doc); });
    if (!r.system || r.page === "P11" || r.page === "P12" || r.page === "none") { tabs(r, null); return; }
    tabs(r, {});
    const s = r.system;
    const jobs = ctx.maybeAll("/jobs", { system: s });
    const counts = {};
    const draw = () => { if (ctx.alive) tabs(r, Object.assign({}, counts)); };
    jobs.then((list) => {
      counts.running = !!(list && list.items.some((j) => (j.system === undefined || j.system === s) && (j.status === "running" || j.status === "queued")));
      draw();
    });
    ctx.maybe(`/systems/${enc(s)}`);
    ctx.maybeAll(`/systems/${enc(s)}/comparisons`).then((list) => { if (list) { counts.changes = list.items.length; draw(); } });
    ctx.maybe(`/systems/${enc(s)}/setup`).then((setup) => {
      if (setup) {
        counts.scenarios = ((setup.parsed || {}).scenarios || {}).ids ? setup.parsed.scenarios.ids.length : undefined;
        counts.setup = setup.behind === null || setup.behind === undefined ? undefined : setup.behind;
        draw();
      }
    });
    Promise.all([ctx.maybeAll(`/systems/${enc(s)}/runs`), ctx.maybeAll(`/systems/${enc(s)}/plans`), jobs])
      .then(([runs, plans, js]) => {
        if (runs && plans) { counts.runs = runRows(runs.items, plans.items, js ? js.items.filter((j) => j.system === undefined || j.system === s) : []).length; draw(); }
      });
  }

  // ------------------------------------------------------------------ the contract, once a load

  let contract = null;

  function checkContract(ctx) {
    if (!contract) {
      contract = call(ctx, "GET", "/contract");
      contract.catch(() => { contract = null; });
    }
    return contract;
  }

  // ------------------------------------------------------------------ rendering a route

  /** A system's id, where an address holds one in place of the system's name. */
  const SYSTEM_ID = /^sys_[A-Za-z0-9]+$/;

  async function render() {
    clearTimers();
    clearBackLive();
    const r = route(location);
    const ctx = new Ctx(r);
    state.ctx = ctx;
    loading(r);
    applyStopped();
    try {
      if (r.system && SYSTEM_ID.test(r.system)) {
        // An address that names the system by its id, as the verdict tool's does: every page
        // reads by the system's name, so the address is taken to the name's own before
        // anything is read. A name is a slug and never has the id's form.
        const list = await ctx.maybeAll("/systems");
        if (!ctx.alive) return;
        const held = list && list.items.find((x) => x.id === r.system);
        if (held && held.name && held.name !== r.system) {
          go("/" + [held.name, ...r.parts.slice(1)].map(enc).join("/") + location.search, true);
          return;
        }
      }
      if (r.page === "root" || r.page === "system") {
        const list = await ctx.all("/systems");
        if (!ctx.alive) return;
        const names = list.items.map((x) => x.name);
        if (r.page === "root") go(names.length === 1 ? routes.changes(names[0]) : routes.systems(), true);
        else go(names.includes(r.system) ? routes.changes(r.system) : routes.systems(), true);
        return;
      }
      let doc;
      try {
        doc = await checkContract(ctx);
      } catch (e) {
        if (ctx.alive && !(e instanceof CallError && e.status === 0)) error(ctx, loadingPage(r), titleOf(r));
        return;
      }
      if (!ctx.alive) return;
      const major = String((doc && doc.contract) || "").split(".")[0];
      if (major !== "1") {
        error(ctx, loadingPage(r), titleOf(r), {
          heading: `The local server speaks contract ${doc && doc.contract}: this dashboard and this server are different versions.`,
          sentence: "poisson doctor says which version each one is.",
        });
        return;
      }
      frame(ctx);
      const fn = PAGES[r.page] || PAGES.none;
      await fn(ctx, r);
    } catch (e) {
      if (!ctx.alive) return;
      if (e instanceof CallError && (e.status === 0 || e.status === 401)) return;   // the stopped bar says it
      error(ctx, loadingPage(r), titleOf(r));
    }
  }
  PL.render = render;

  PL.showLoading = () => loading(route(location));

  function loadingPage(r) { return r.page === "system" ? "P1" : r.page === "root" ? "P11" : r.page; }

  // ------------------------------------------------------------------ timers a page sets

  const pageTimers = new Set();

  /** A timer that belongs to the page shown; navigating away ends it. */
  function every(fn, ms) {
    const t = setTimeout(function tick() {
      pageTimers.delete(t);
      fn();
    }, ms);
    pageTimers.add(t);
    return t;
  }
  PL.after = every;

  function clearTimers() {
    for (const t of pageTimers) clearTimeout(t);
    pageTimers.clear();
  }

  // ------------------------------------------------------------------ the dialog that asks once

  /** Ask once, in the page. Resolves true for the confirming button. */
  function ask(words, yes, no) {
    return new Promise((resolve) => {
      const done = (answer) => { box.remove(); resolve(answer); };
      const confirm = h("button", { type: "button", class: "btn", "data-confirm": true }, yes);
      const cancel = h("button", { type: "button", class: "btn2", "data-cancel": true }, no);
      confirm.addEventListener("click", () => done(true));
      cancel.addEventListener("click", () => done(false));
      const box = h("div", { class: "ask" }, h("div", { role: "alertdialog", "aria-modal": "true", "aria-label": words },
        h("p", {}, words), h("div", { class: "acts" }, confirm, cancel)));
      document.body.append(box);
      confirm.focus();
    });
  }
  PL.ask = ask;

  // ------------------------------------------------------------------ liveness and the stopped state

  let checking = false;
  let failures = 0;

  function heard() {
    state.lastHeard = new Date();
  }

  async function checkHealth() {
    if (checking || state.unloading) return;
    checking = true;
    try {
      let reply;
      try {
        reply = await fetch(API + "/health", { headers: { "X-Poisson-Client": "dashboard", "X-Poisson-Contract": CONTRACT }, cache: "no-store", credentials: "same-origin" });
      } catch (e) {
        if (!state.unloading) stop();
        return;
      }
      noteGate(reply);
      if (reply.status === 401 && behindGate()) {
        PL.team.signIn();                           // the team container's gate session ended
        return;
      }
      if (!reply.ok) {
        failures += 1;
        if (failures >= 2) stop();
        return;
      }
      failures = 0;
      heard();
      if (state.stopped || state.expired) await recover();
    } finally {
      checking = false;
    }
  }
  PL.checkHealth = checkHealth;

  function lost() {
    if (state.unloading) return;
    checkHealth();
  }

  function startLiveness() {
    setInterval(() => { checkHealth(); }, 5000);
  }
  PL.startLiveness = startLiveness;

  function stop() {
    if (state.stopped) return;
    state.stopped = true;
    clearTimers();
    showBar();
  }

  function expired() {
    if (behindGate()) {
      PL.team.signIn();
      return;
    }
    if (state.expired) return;
    state.expired = true;
    clearTimers();
    showBar();
  }

  function showBar() {
    document.body.classList.add("off");
    const bars = document.getElementById("bars");
    clearBackLive();
    const team = behindGate();
    const words = team
      ? [h("b", {}, "Not live"), h("span", {}, PL.team.NOT_ANSWERING)]
      : state.expired && !state.stopped
      ? [h("b", {}, "Not live"), h("span", {}, "The link has expired, so the local server does not know this browser. Run"), h("code", {}, "poisson up"), h("span", {}, "for a new link.")]
      : [h("b", {}, "Not live"), h("span", {}, "The local server stopped at ", state.lastHeard ? clock(state.lastHeard) : "a time not recorded",
           ". This is what the page read then. Run ", h("code", {}, "poisson up"), " to bring it back.")];
    bars.replaceChildren(h("div", { class: "offbar", role: "status", "data-piece": "stopped-bar" },
      h("div", { class: "w" }, words, h("span", { class: "soft" }, "Checking again every 5 seconds"), h("span", { class: "sp" }), team ? null : copyButton("poisson up", {}))));
    refreshLive();
    applyStopped();
  }

  const disabledHere = new WeakSet();
  const titlesHere = new WeakMap();

  /** While stopped: every button that is not a Copy is disabled, every link but the email link
   * carries the title saying why, and a click on anything does nothing. */
  function applyStopped() {
    if (!(state.stopped || state.expired)) return;
    for (const b of document.querySelectorAll("button:not([data-copy])")) {
      if (b.closest('[role="alertdialog"]')) continue;
      if (!b.disabled) { b.disabled = true; disabledHere.add(b); }
    }
    for (const a of document.querySelectorAll("a")) {
      if (isMail(a)) continue;
      if (!titlesHere.has(a)) titlesHere.set(a, a.getAttribute("title"));
      a.setAttribute("title", behindGate() ? PL.team.NOT_ANSWERING : STOPPED_TITLE);
    }
  }
  PL.applyStopped = applyStopped;

  function releaseStopped() {
    document.body.classList.remove("off");
    for (const b of document.querySelectorAll("button")) if (disabledHere.has(b)) { b.disabled = false; disabledHere.delete(b); }
    for (const a of document.querySelectorAll("a")) {
      if (!titlesHere.has(a)) continue;
      const was = titlesHere.get(a);
      if (was === null) a.removeAttribute("title"); else a.setAttribute("title", was);
      titlesHere.delete(a);
    }
  }

  async function recover() {
    // A call that needs the session says whether this browser still has one.
    let reply;
    try {
      reply = await fetch(API + "/systems?limit=1", { headers: { "X-Poisson-Client": "dashboard", "X-Poisson-Contract": CONTRACT }, cache: "no-store", credentials: "same-origin" });
    } catch (e) {
      return;
    }
    noteGate(reply);
    if (reply.status === 401 && behindGate()) {
      PL.team.signIn();
      return;
    }
    if (reply.status === 401) {
      const was = state.stopped;
      state.stopped = false;
      state.expired = true;
      if (was || !document.querySelector('[data-piece="stopped-bar"]')) showBar();
      return;
    }
    const wasOff = state.stopped || state.expired;
    state.stopped = false;
    state.expired = false;
    document.getElementById("bars").replaceChildren();
    releaseStopped();
    refreshLive();
    if (!wasOff) return;
    await render();
    const bars = document.getElementById("bars");
    if (!state.stopped && !state.expired && !bars.querySelector('[data-piece="back-live"]')) {
      bars.append(h("div", { class: "backlive", "data-piece": "back-live", role: "status" },
        h("div", { class: "w" }, "Back live. The local server answered and this page was read again just now.")));
    }
  }

  function clearBackLive() {
    const line = document.querySelector('[data-piece="back-live"]');
    if (line) line.remove();
  }

  // ------------------------------------------------------------------ shared pieces of pages

  /** The band of facts: each `[key, label, value]`. */
  function band(facts) {
    return h("div", { class: "band", "data-piece": "band" }, facts.filter(Boolean).map(([k, label, value]) =>
      h("div", { "data-fact": k }, h("div", { class: "k" }, label), h("div", { class: "v", "data-piece": "value" }, value))));
  }

  function paidLine(words) {
    return h("div", { class: "paid", "data-piece": "paid-line" }, h("span", { class: "tag" }, "Poisson Cloud"),
      h("span", {}, words), h("span", { class: "sp" }), h("a", { class: "lnk", href: routes.cloud() }, "What it is"));
  }

  /** An empty or nothing-behind-it state: its heading, its lines, its one action. */
  function empty(heading, lines, action) {
    return h("div", { class: "sheet" }, h("div", { class: "empty", "data-piece": "empty" },
      h("h2", {}, heading), (lines || []).map((line) => h("p", {}, line)), action ? h("div", { class: "acts" }, action) : null));
  }

  function primaryLink(words, href) { return h("a", { class: "btn", href, "data-primary": true }, words); }

  /** A button that makes a plan (a new one, or a revised one) and opens it on its run page. It starts nothing. */
  function planButton(ctx, words, path, body, opts) {
    const o = opts || {};
    const b = h("button", { type: "button", class: o.primary ? "btn" : "btn2", "data-primary": o.primary ? true : null }, words);
    b.addEventListener("click", async () => {
      if (b.disabled) return;
      b.disabled = true;
      try {
        const plan = await call(ctx, "POST", path, { body: typeof body === "function" ? body() : body });
        const where = plan && plan.approve_with && plan.approve_with.url;
        go(where || routes.run(ctx.route.system, plan.name));
      } catch (e) {
        b.disabled = false;
        if (e instanceof CallError && e.status) {
          const said = h("p", { class: "callout", role: "status" }, (e.sentence || "The plan could not be made.") + " ");
          b.after(said);
        }
      }
    });
    return b;
  }

  // ------------------------------------------------------------------ the path drawing

  //: The columns a part sits in, by its kind on the map.
  const PATH_COLUMN = { scenario: "scenario", agent: "agent", prompt: "agent", model: "agent", tool: "tool" };
  const PATH_LABEL = { file: "Changed file", scenario: "Scenarios", agent: "Agents", tool: "Tools", service: "Services" };

  /** A row of parts joined by arrows: one column per kind, each part the chip for a part, larger.
   * `o.ids` are the map's node ids to draw; `o.order` the columns left to right; `o.files` the
   * changed files of a first column; `o.changed` the ids changed here (a cobalt outline);
   * `o.ended` a Map of id to how many conversations ended there (on the orange tint);
   * `o.runs` a Map of id to words under the part; `o.unplaced` a Map of a step's name that is no
   * part of the map to how many conversations ended there, shown in the Agents column as plain
   * text. Unknown is said, never drawn empty. */
  function pathDrawing(s, map, o) {
    const nodes = new Map((((map || {}).map || {}).nodes || []).map((n) => [n.id, n]));
    const cols = new Map((o.order || ["agent", "tool", "service", "scenario"]).map((k) => [k, []]));
    if (o.files && o.files.length && cols.has("file")) cols.set("file", o.files.map((f) => h("div", { class: "pnode", "data-changed": "true" }, h("span", { class: "pchip", "data-path-file": true }, h("code", {}, f)))));
    for (const id of new Set(o.ids || [])) {
      const n = nodes.get(id);
      if (!n) continue;
      const col = PATH_COLUMN[n.kind] || "service";
      if (!cols.has(col)) continue;
      const ended = o.ended ? o.ended.get(id) : null;
      const changed = o.changed ? o.changed.has(id) : false;
      const href = n.kind === "scenario" ? routes.scenario(s, n.name) : routes.part(s, n.id);
      const kind = n.kind === "scenario" ? "scenario" : "part";
      cols.get(col).push(h("div", { class: "pnode", "data-path-part": n.id, "data-changed": changed ? "true" : null, "data-ended": ended ? "true" : null },
        h("a", { class: "pchip", href, "data-chip": kind, title: `${kind === "scenario" ? "A scenario" : "A part of the system"}: ${n.name}` }, icon(kind), n.name),
        changed ? h("small", { class: "changed" }, "changed") : null,
        ended ? h("small", { class: "ended" }, `${ended} ended here`) : null,
        o.runs && o.runs.get(id) ? h("small", {}, o.runs.get(id)) : null));
    }
    // A step conversations ended at that names no part of the map (an agent's model call is
    // named by its agent, which the map may not hold) is still shown, with no link.
    for (const [name, ended] of o.unplaced || []) {
      if (!ended || !cols.has("agent")) continue;
      cols.get("agent").push(h("div", { class: "pnode", "data-path-step": name, "data-ended": "true" },
        h("span", { class: "pchip", title: `A step the system map does not hold: ${name}` }, name),
        h("small", { class: "ended" }, `${ended} ended here`)));
    }
    const filled = [...cols.entries()].filter(([, items]) => items.length);
    if (!filled.length) return h("div", { class: "path", "data-piece": "path", "data-state": "unknown" }, h("p", { class: "soft" }, o.unknown || "Unknown: no recorded run gives this path yet."));
    const out = [];
    filled.forEach(([k, items], i) => {
      if (i) out.push(h("span", { class: "arrow", "aria-hidden": "true" }, "→"));
      out.push(h("div", { class: "pcol", "data-path-column": k }, h("div", { class: "k" }, (o.labels && o.labels[k]) || PATH_LABEL[k]), items));
    });
    return h("div", { class: "path", "data-piece": "path" }, out);
  }

  /** The map's node id for a name a run or a step gives (a part's name, one of its names, or a
   * tool's name). */
  function nodeIdOf(map, name) {
    for (const n of ((map || {}).map || {}).nodes || []) {
      if (n.kind === "scenario") continue;
      if (n.name === name || (n.names || []).includes(name)) return n.id;
    }
    return null;
  }

  /** One scenario's conversations as cells, in seed order: resolved, not resolved, or ended in an
   * error; one that did not resolve is a link to that conversation when `run` is given. */
  function runCells(s, rows, success, run, side) {
    const sorted = [...rows].sort((a, b) => (a.seed ?? a.replicate ?? 0) - (b.seed ?? b.replicate ?? 0));
    return h("span", { class: "cells", "data-piece": "cells", "data-side": side || "after" }, sorted.map((row) => {
      const gave = row.outcome !== null && row.outcome !== undefined;
      const outcome = row.outcome === success ? "resolved" : gave ? "not-resolved" : "error";
      const name = row.seed === null || row.seed === undefined ? `try ${row.replicate}` : `seed ${row.seed}`;
      const title = `${name}: ${gave ? row.outcome : "an error"}`;
      if (!run || outcome === "resolved") return h("span", { "data-cell": true, "data-seed": row.seed, "data-outcome": outcome, title });
      return h("a", { "data-cell": true, "data-seed": row.seed, "data-outcome": outcome, title, href: routes.conversation(s, run, row.scenario, row.seed, row.id) });
    }));
  }

  /** Across changes: one small bar for the baseline and each change, as resolved of all, orange
   * where that change moved the scenario. Each `{label, resolved, of, moved}`. */
  function acrossBars(items) {
    return h("span", { class: "across", "data-piece": "across", role: "img", "aria-label": items.map((x) => `${x.label}: ${x.of ? `${x.resolved} of ${x.of}` : "not run"}${x.moved ? `, ${x.moved}` : ""}`).join("; ") },
      items.map((x) => {
        const bar = h("i", { "data-moved": x.moved ? "true" : null, title: `${x.label}: ${x.of ? `${x.resolved} of ${x.of} resolved` : "not run"}${x.moved ? ` · ${x.moved}` : ""}` });
        if (x.of) bar.style.height = `${Math.max(2, Math.round((16 * x.resolved) / x.of))}px`;
        else bar.dataset.notRun = "true";
        return bar;
      }));
  }

  Object.assign(PL, { pathDrawing, nodeIdOf, runCells, acrossBars });

  Object.assign(PL, { h, add, svg, icon, chip, badge, toneOf, notRecorded, money, when, clock, plural, copyText, copyButton, ranRow,
                      startedBy, plannedBy, demoOwn, head, band, paidLine, empty, primaryLink, planButton, changeChip, runChip, scenarioChip,
                      partChip, conversationChip, enc, titleOf, conversationTitle, escapeRe });
})();
