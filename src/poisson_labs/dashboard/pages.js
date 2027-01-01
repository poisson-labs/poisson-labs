/* The lab's local dashboard: the pages (the system map is map.js).
 *
 * The page works out no number: every count, cost, limit and verdict word is a field of a call's
 * answer, a count of the records an answer lists, or a difference of two shown counts.
 */
(function () {
  "use strict";

  const PL = window.PL;
  const { h, chip, badge, toneOf, money, when, plural, copyButton, ranRow, startedBy, plannedBy, head, band, paidLine, empty,
          primaryLink, planButton, changeChip, runChip, scenarioChip, partChip, conversationChip, enc, routes, show, error,
          numberOf, armOf, compareOf, runsOfPlan, demoOwn, CallError } = Object.assign({}, PL, { routes: PL.routes, CallError: PL.CallError });

  const EIGHT = ["safer", "worse", "trade", "no significant change", "too small to tell", "higher", "lower", "mixed"];
  const NOT_HERE_CHANGE = ["The lab keeps the 10 most recent changes measured here. This one is older, or was measured on another machine."];

  function crumbs(s, ...rest) { return [h("a", { href: routes.changes(s) }, s), ...rest]; }

  function notFound(e) { return e instanceof CallError && e.status === 404; }

  function successOf(setup) { return (((setup || {}).parsed || {}).outcomes || {}).success || "resolved"; }

  /** The outcomes that are failures: the setup's own, in its order, then `app_error`, which every
   * run can end with. They are the ones the server asks Trace about. `null` with no setup read. */
  function failuresOf(setup) {
    const outcomes = ((setup || {}).parsed || {}).outcomes;
    if (!outcomes) return null;
    const named = [].concat(outcomes.failure || []).filter((word) => typeof word === "string" && word);
    return [...new Set([...named, "app_error"])];
  }

  function setupIds(setup) { return ((((setup || {}).parsed || {}).scenarios || {}).ids) || []; }

  /** The outcomes of a `diff/1` that have figures, in the order Prove lists them. A key that starts
   * with `_` is one only where Prove lists it. */
  function eventsOf(prove) {
    const held = (prove && prove.by_event) || {};
    const names = Object.keys(held).filter((name) => held[name] && typeof held[name] === "object");
    return [...new Set([...((prove && prove.events) || []).filter((name) => names.includes(name)), ...names.filter((name) => !name.startsWith("_"))])];
  }

  /** The outcome the setup declared as its success: the one whose figures Prove gives the `kind`
   * `success`. Where it gives none that kind, `resolved` when it is held and is not a failure;
   * otherwise `null`. The words layer's `success_of` is the same rule, and a test holds them to
   * the same answer. */
  function successEvent(prove) {
    const events = eventsOf(prove);
    const declared = events.find((name) => prove.by_event[name].kind === "success");
    if (declared) return declared;
    return events.includes("resolved") && prove.by_event.resolved.kind !== "failure" ? "resolved" : null;
  }

  /** The outcome a comparison is about: its declared success, else the first Prove lists that is
   * not `app_error`, else `null`. The words layer's `event_of`. */
  function eventOf(prove) { return successEvent(prove) || eventsOf(prove).find((name) => name !== "app_error") || null; }

  PL.eventOf = eventOf;
  PL.successEvent = successEvent;

  /** Whether Prove gives a cell a word: `unchanged` is its word for one it flagged no change in. */
  function movedCell(cell) { return !!cell && typeof cell.verdict === "string" && !!cell.verdict && cell.verdict !== "unchanged"; }

  /** Whether Prove counts a cell that moved toward the comparison's verdict: `holm_one_sided`, or
   * `holm` in a document from before Prove had it. A cell with neither is counted by its word. The
   * words layer's `counted` is the same rule. */
  function countedCell(cell) {
    return movedCell(cell) && [cell.holm_one_sided, cell.holm].find((held) => typeof held === "boolean") !== false;
  }

  /** Whether the two sides of a cell have no conversation in common that gave an outcome, so there
   * is nothing to compare. The words layer's `apart`. */
  function apartCell(cell) { return !!cell && cell.pairs === 0; }

  /** Every move of a comparison that Prove counts: the scenario, Prove's word, the outcome it is
   * about and its cell. The outcome the comparison is about is read first, then the others in
   * Prove's order. */
  function movesOf(comparison) {
    const prove = comparison && !comparison.not_read ? comparison.prove : null;
    if (!prove || !prove.by_event) return [];
    const main = eventOf(prove);
    return [...new Set([...(main ? [main] : []), ...eventsOf(prove)])].flatMap((event) => (prove.by_event[event].cells || [])
      .filter((cell) => countedCell(cell) && !apartCell(cell) && cell.config && cell.config.scenario)
      .map((cell) => ({ scenario: cell.config.scenario, word: cell.verdict, event, cell, other: event !== successEvent(prove) })));
  }

  /** The whole configuration of a cell, as text two cells of one configuration share. */
  function configOf(cell) {
    return JSON.stringify(Object.entries((cell && cell.config) || {}).sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0)));
  }

  /** Every row of a comparison's document that is of one configuration: its cells and its coverage. */
  function rowsOf(comparison) {
    const prove = (comparison && !comparison.not_read && comparison.prove) || {};
    return [...eventsOf(prove).flatMap((event) => prove.by_event[event].cells || []), ...(prove.coverage || [])]
      .filter((one) => one && one.config && one.config.scenario);
  }

  /** Which configuration of its scenario a cell is of, as ` (locale fr)`: its value on each axis
   * beside the scenario that the sweep varied. Empty where the scenario is the only one. The words
   * layer's `name_of` is the same rule. */
  function whichOf(comparison, cell) {
    if (!cell || !cell.config) return "";
    const rows = rowsOf(comparison);
    const axes = [...new Set(rows.flatMap((one) => Object.keys(one.config)))].sort()
      .filter((axis) => axis !== "scenario" && new Set(rows.map((one) => JSON.stringify(one.config[axis]))).size > 1 && axis in cell.config);
    return axes.length ? ` (${axes.map((axis) => `${axis} ${cell.config[axis]}`).join(", ")})` : "";
  }

  /** The one move a configuration is known by: the one that made it worse, where one did, and else
   * its first. */
  function known(moves) { return moves.find((move) => move.word === "worse") || moves[0] || null; }

  /** The moves of a scenario, one list for each of its configurations that moved. */
  function movesBy(comparison, scenario) {
    const held = new Map();
    for (const move of movesOf(comparison)) {
      if (move.scenario !== scenario) continue;
      const key = configOf(move.cell);
      held.set(key, [...(held.get(key) || []), move]);
    }
    return [...held.values()];
  }

  /** The one move a scenario is known by: of its configurations, the first that got worse, where one
   * did, and else the first that moved. */
  function cellMove(comparison, scenario) { return known(movesBy(comparison, scenario).map(known)); }

  /** The first scenario a comparison counts as worse, in the order its first line names them. The
   * quoted conversation, the button above it and the table's order are of this one. */
  function firstWorse(comparison) {
    const prove = comparison && !comparison.not_read ? comparison.prove : null;
    if (!prove || !prove.by_event) return null;
    const main = eventOf(prove);
    const order = [...new Set([...(main ? [main] : []), ...eventsOf(prove)])].flatMap((event) => (prove.by_event[event].cells || []).map(configOf));
    const worse = movesOf(comparison).filter((move) => move.word === "worse");
    return order.map((key) => worse.find((move) => configOf(move.cell) === key)).find(Boolean) || null;
  }

  /** The first of a scenario's pairs that shows how it got worse: it ended in the outcome before
   * and not after where that is the success, and after and not before where it is a failure. A side
   * that gave no result shows neither. */
  function pairOf(pairs, move) {
    const fell = !move.other;
    const ends = (one) => !!one && gaveOutcome(one);
    return pairs.find((p) => p.scenario === move.scenario && ends(p.before) && ends(p.after) && ofCell(p, move.cell)
      && (p.before.outcome === move.event) === fell && (p.after.outcome === move.event) !== fell) || null;
  }

  /** Whether a pair is of a cell's configuration. One that does not say which it is of is taken as it. */
  function ofCell(pair, cell) {
    const hash = (pair.after || pair.before || {}).config_hash;
    return !hash || !cell.config_hash || hash === cell.config_hash;
  }

  /** Whether a conversation gave an outcome: one that ended in an error gave none. */
  function gaveOutcome(one) { return one.outcome !== null && one.outcome !== undefined; }

  /** How many conversations ended in a cell's outcome, as `[before, of, after, of]`: of the pairs,
   * which are what Prove tested, where it has them, and else of each side's own. `null` where the
   * cell does not hold the counts. The words layer's `figures` is the same rule. */
  function countsOf(cell) {
    const held = ["events_a", "n_a", "events_b", "n_b"].map((k) => cell[k]);
    if (held.some((n) => typeof n !== "number") || !held[1] || !held[3]) return null;
    if (typeof cell.pairs === "number" && !(cell.pairs === held[1] && cell.pairs === held[3])) {
      const shares = [cell.share_a, cell.share_b].map((share) => (share && typeof share.value === "number" ? share.value * cell.pairs : null));
      if (!cell.pairs || shares.includes(null)) return null;
      const whole = shares.map(Math.round);
      if (shares.every((n, i) => Math.abs(n - whole[i]) < 0.01)) return [whole[0], cell.pairs, whole[1], cell.pairs];
    }
    return held;
  }

  /** Prove's own word for one scenario of a comparison, where Prove counts it. */
  function cellWord(comparison, scenario) { return (cellMove(comparison, scenario) || {}).word || null; }

  /** Which configuration of a scenario its word is of, as ` (locale fr)`; empty where it has one. */
  function wordOfWhich(comparison, scenario) { return whichOf(comparison, (cellMove(comparison, scenario) || {}).cell); }

  /** What stands beside a scenario's word: the outcome it is about, where that is not the success
   * the counts beside it are of; and, where a move other than its first made it worse, the first
   * one's word and each outcome it got worse on. Where the scenario has several configurations it
   * says which one the word is of, and then the word of each other one that moved. */
  function onOther(comparison, scenario) {
    const each = movesBy(comparison, scenario);
    const first = known(each.map(known));
    if (!first) return null;
    const [move, ...more] = each.find((moves) => moves.includes(first));
    const which = whichOf(comparison, move.cell);
    const worse = move.word === "worse" ? [] : more.filter((one) => one.word === "worse");
    return [
      // The badge is `worse`: what the scenario's first outcome did is said beside it.
      worse.length ? h("small", { "data-piece": "also-word" }, ` ${move.word}`) : null,
      move.other ? h("small", { "data-piece": "on-outcome" }, " on ", h("code", {}, move.event)) : null,
      worse.map((one) => h("small", { "data-piece": "worse-on" }, ", worse on ", h("code", {}, one.event))),
      which ? h("small", { "data-piece": "which" }, which) : null,
      each.map(known).filter((one) => one !== first).map((one) => h("small", { "data-piece": "which-other" }, `, ${one.word}${whichOf(comparison, one.cell)}`)),
    ];
  }

  function ranScenario(comparison, scenario) {
    const prove = comparison && !comparison.not_read ? comparison.prove : null;
    if (!prove || !prove.by_event) return false;
    return Object.values(prove.by_event).some((e) => ((e && e.cells) || []).some((c) => c.config && c.config.scenario === scenario))
      // One whose conversations all ended in an error has no cell. It ran.
      || (prove.coverage || []).some((one) => one.rows_b > 0 && one.config && one.config.scenario === scenario);
  }

  /** Whether Prove compared a scenario: it has a cell for the outcome the comparison is about, and
   * conversations that gave an outcome on both sides. */
  function comparedIn(comparison, scenario) {
    return mainCells(comparison, scenario).some((cell) => !apartCell(cell));
  }

  function readable(comparison) { return comparison && !comparison.not_read && comparison.prove && comparison.verdict !== null; }

  /** A limit in points: to one decimal, rounded up, as every sentence that states one has it. */
  function points(rate) {
    if (typeof rate !== "number") return null;
    const tenths = rate * 1000;
    const near = Math.round(tenths);
    return `${(Math.abs(tenths - near) < 1e-6 ? near : Math.ceil(tenths)) / 10} points`;
  }

  /** The limit of a run, from a `diff/1` document: the figure the server's sentence states, over the
   * scenarios that showed no change (`max_mde_unchanged`). A document from before Prove had that
   * field holds only the widest of all, `max_mde`, and is read by it. */
  function maxMde(comparison) {
    const prove = comparison && comparison.prove;
    if (!prove || !prove.by_event) return null;
    const event = prove.by_event[eventOf(prove)] || {};
    const held = "max_mde_unchanged" in event ? event.max_mde_unchanged : event.max_mde;
    return typeof held === "number" ? held : null;
  }

  // ------------------------------------------------------------------ the server's lines for a change

  /* The page words no answer of its own. `POST /wording` gives the lines the chat, the terminal, the
   * coding agent's tool and a pull request say of a comparison, first what it found, then what was
   * not run and when, how much and by whom it was measured. These tell them apart. */
  const LIMIT_LINE = /^This run catches a change of [\d.]+ points or more at least 4 times in 5, and can miss a smaller one\.$/;
  const LET_THROUGH_LINE = /^Prove's default asks a design to catch a change of /;
  const AFTER_THE_FINDINGS = /^(?:[\d,]+ scenarios? (?:was|were) not run\.$|Not compared: |Setup was [\d,]+ changes? behind |This is change #|This change was measured )/;
  const AGAIN = ["is back: ", "is not worse here: ", "is not clearly back: ", "is still worse: "];
  const OTHERS_LINE = /^The other [\d,]+ showed no significant change\./;

  function linesOf(wording) { return (Array.isArray(wording && wording.lines) ? wording.lines : []).filter((line) => typeof line === "string" && line.trim()); }

  /** The lines without the limit, where something moved: it then stands with the statistics, under
   * "How sure". Where nothing moved, and where the run was too small to tell, it is the answer's. */
  function withoutLimit(comparison, lines) {
    return ["no significant change", "too small to tell"].includes(comparison.verdict) ? lines
      : lines.filter((line) => !LIMIT_LINE.test(line) && !LET_THROUGH_LINE.test(line));
  }

  /** What a change found, as the server words it: the first line is the answer. */
  function findingsOf(comparison, wording) {
    const lines = linesOf(wording);
    const end = lines.findIndex((line) => AFTER_THE_FINDINGS.test(line));
    return withoutLimit(comparison, end < 0 ? lines : lines.slice(0, end));
  }

  function nameMap(map) {
    const byName = new Map();
    for (const n of ((map || {}).map || {}).nodes || []) {
      if (n.kind === "scenario") continue;
      byName.set(n.name, n);
      for (const other of n.names || []) if (!byName.has(other)) byName.set(other, n);
    }
    return byName;
  }

  function partByName(s, map, name) {
    const node = nameMap(map).get(name);
    return node ? partChip(s, node.id, node.name) : h("code", {}, name);
  }

  // ================================================================== Changes

  PL.page("P1", async (ctx, r) => {
    const s = r.system;
    let system;
    try {
      system = await ctx.get(`/systems/${enc(s)}`);
    } catch (e) {
      if (notFound(e)) return nothingSetUp(ctx, r);
      throw e;
    }
    const [list, setup, brief, plans] = await Promise.all([
      ctx.get(`/systems/${enc(s)}/comparisons`, { limit: 200 }),
      ctx.maybe(`/systems/${enc(s)}/setup`),
      ctx.post(`/systems/${enc(s)}/downstream`, { ask: "working_tree", brief: true }).catch(() => null),
      ctx.maybe(`/systems/${enc(s)}/plans`, { limit: 200 }, { items: [] }),
    ]);
    const madeBy = new Map((((plans || {}).items) || []).map((p) => [p.name, p]));
    const items = list.items || [];
    const baselineName = system.baseline && system.baseline.name;
    const details = await Promise.all(items.map((c) => ctx.maybe(`/comparisons/${enc(c.name)}`)));
    const baseline = baselineName ? await ctx.maybe(`/systems/${enc(s)}/baseline`) : null;
    if (!ctx.alive) return;

    const newest = details.find((c) => readable(c));
    const smallest = !baselineName ? "known after a baseline"
      : !items.length ? "known after the first comparison"
      : newest && maxMde(newest) !== null ? h("span", {}, points(maxMde(newest)), h("small", {}, ` from ${newest.label || "#" + numberOf(newest.name)}`))
      : newest ? "not known"
      : "known after a comparison Prove can read";
    const facts = band([
      ["baseline", "Baseline", baselineName ? runChip(s, baselineName, true) : h("span", { class: "mut" }, "none yet")],
      ["working-tree", "Your working tree", workingTree(brief)],
      ["smallest-change", "Smallest change it could catch", smallest],
      ["setup", "Setup", setupWords(system.setup_behind)],
    ]);

    const ids = setupIds(setup);
    const newBaseline = planButton(ctx, "New baseline", `/systems/${enc(s)}/plans`, { kind: "baseline" });
    if (!baselineName) {
      // What the baseline would be, as its plan would give it: a plan previewed, which the server
      // works out and does not keep. Where it cannot be worked out no figure stands in for it.
      const would = await ctx.post(`/systems/${enc(s)}/plans`, { kind: "baseline", preview: true }).catch(() => null);
      if (!ctx.alive) return;
      const sized = would && would.preview === true && typeof would.episodes === "number";
      const size = sized ? [plural(would.episodes, "conversation"), would.estimate_usd === null || would.estimate_usd === undefined ? ", " : ", about ", money(would.estimate_usd), ". You see the plan first."]
        : ids.length ? `${plural(ids.length, "scenario")} of the set. You see the plan first.` : "You see the plan first.";
      return show(ctx, "P1", "no-baseline", head([], "Changes", [h("span", { class: "sp" }), h("span", { class: "small", "data-piece": "plan-size" }, size),
          planButton(ctx, "Run baseline", `/systems/${enc(s)}/plans`, { kind: "baseline" }, { primary: true })]),
        h("p", { class: "lead", "data-lead": true }, "A change is one edit and its verdict, measured against a baseline on this machine."),
        h("div", { class: "sheet" }, facts),
        empty("No baseline yet.", ["A baseline simulates every scenario of the set on your code as it is now. Every later change is measured against it."]));
    }
    if (!items.length) {
      return show(ctx, "P1", "nothing-measured", head([], "Changes", [h("span", { class: "sp" }), newBaseline, planButton(ctx, "Run simulation", `/systems/${enc(s)}/plans`, { kind: "compare" }, { primary: true })]),
        h("p", { class: "lead", "data-lead": true }, "A change is one edit and its verdict, measured against the baseline on this machine."),
        h("div", { class: "sheet" }, facts),
        h("div", { class: "sheet" }, h("div", { class: "scroll" }, h("table", {},
          h("thead", {}, h("tr", {}, ["Change", "Verdict", "What it reaches", ""].map((t) => h("th", {}, t)))),
          h("tbody", {}, workingTreeRow(brief, system), baseline && baseline.run ? baseRow(s, baseline, 4) : null)))));
    }

    const rows = items.map((item, i) => changeRow(s, item, details[i], ids, madeBy.get(item.name), baselineName));
    // The baseline's row says what is measured against it: every change above, unless one of
    // them was measured against another baseline, or its runs are no longer on this machine.
    const others = details.some((c) => c && !c.not_read && c.runs && (!c.runs.before || c.runs.before.name !== baselineName));
    if (baseline && baseline.run) rows.push(baseRow(s, baseline, 7, others));
    // Beside the newest change, the answer as the server words it now: it says when a file was
    // edited after the change was measured. The page is shown first and the line put in it.
    if (newest) {
      ctx.post("/wording", { record: newest.id, part: "verdict" }).then((wording) => {
        const [first] = findingsOf(newest, wording);
        const cell = rows[items.findIndex((one) => one.name === newest.name)].children[1];
        if (ctx.alive && first) cell.append(h("p", { class: "small answerline", "data-piece": "answer" }, first));
      }).catch(() => null);
    }
    return show(ctx, "P1", "measured", head([], "Changes", [h("span", { class: "sp" }), newBaseline, planButton(ctx, "Run simulation", `/systems/${enc(s)}/plans`, { kind: "compare" }, { primary: true })]),
      h("p", { class: "lead", "data-lead": true }, "A change is one edit and its verdict. These are the last 10 changes measured on this machine, newest first", others ? "." : ", each against the baseline under them."),
      h("div", { class: "sheet" }, facts),
      h("div", { class: "sheet" }, h("div", { class: "scroll" }, h("table", {},
        h("thead", {}, h("tr", {}, ["Change", "Verdict", "Scenarios", "Run", "Started by", "Cost", "Measured"].map((t) => h("th", {}, t)))),
        h("tbody", {}, rows))),
        h("p", { class: "legendrow", "data-piece": "kept" }, `${plural(items.length, "change is", "changes are")} here. The lab keeps the last 10 changes measured on this machine.`)));
  });

  /** The working tree's own row when nothing is measured: not measured, what it reaches. */
  function workingTreeRow(brief, system) {
    const counts = brief && brief.downstream && brief.downstream.counts;
    const sc = (counts && counts.scenarios) || {};
    return h("tr", { "data-row": "working-tree" },
      h("td", {}, h("b", {}, "Your working tree"), demoEdit(system)),
      h("td", {}, badge("not measured", "outline")),
      h("td", {}, counts ? h("span", {}, typeof counts.changed === "number" ? plural(counts.changed, "part changed", "parts changed") : "",
        typeof sc.reached === "number" && typeof sc.total === "number" ? ` · reaches ${sc.reached} of ${sc.total}` : "") : h("span", { class: "mut" }, "not known")),
      h("td", { class: "wrap soft" }, "No simulation has run on this change."));
  }

  /** On a demo system, while the demo's own edit is in the tree and no comparison has measured
   *  it: the row says so, with the edit's label and file as the system's record names them. */
  function demoEdit(system) {
    const edit = system && system.demo && system.demo.edited;
    if (!edit) return null;
    return h("div", { class: "small", "data-piece": "demo-edit" }, badge("edited by the demo", "outline"), " ",
      h("span", {}, String(edit.label || "")), edit.file ? h("small", {}, ` · ${edit.file}`) : null);
  }

  function nothingSetUp(ctx, r) {
    return show(ctx, "P1", "nothing-set-up", head([], "Changes"),
      empty("Nothing set up in this folder.", ["Poisson reads results from this folder, and there are none.",
        "Run poisson in your project's folder: it proposes a setup from your code, and nothing runs until you say so."],
        copyButton("poisson", { primary: true })));
  }

  function workingTree(brief) {
    const counts = brief && brief.downstream && brief.downstream.counts;
    if (!counts) return h("span", { class: "mut" }, "not known");
    const sc = counts.scenarios || {};
    return h("span", {}, plural(counts.changed, "part changed", "parts changed"),
      typeof sc.reached === "number" ? h("small", {}, ` · reaches ${sc.reached} of ${sc.total} scenarios`) : null);
  }

  function setupWords(behind) {
    if (behind === null || behind === undefined) return h("span", { class: "notrec", title: "This version of Poisson cannot yet check poisson.toml against this repo." }, "not known");
    if (behind === 0) return "up to date";
    return badge(`${behind} behind`, "worse");
  }

  /** A model's sentence under the verdict, with who worded it. */
  function wordedPieces(wording) {
    if (!(wording && typeof wording.sentence === "string" && wording.sentence && wording.worded_by)) return null;
    return [
      h("p", { class: "worded", "data-piece": "worded" }, wording.sentence),
      h("p", { class: "worded-by", "data-piece": "worded-by" }, `worded by ${wording.worded_by.model} ${wording.worded_by.where || "on this machine"}; the numbers in it are Prove's`)];
  }

  /** The sentence a model worded, or, when the server offers a paid model and holds no sentence
   * yet, the button that asks it. The page asks a paid model only on a press, once: the answer
   * is kept by the server, so a reload shows it and asks nothing. */
  function wordedOf(ctx, c, wording) {
    const said = wordedPieces(wording);
    if (said) return said;
    const offer = wording && wording.offer;
    if (!offer || typeof offer.model !== "string") return null;
    const label = offer.about_usd === null || offer.about_usd === undefined
      ? `Word this with ${offer.model} · price not known` : `Word this with ${offer.model} · about $${offer.about_usd}`;
    const ask = h("button", { type: "button", class: "btn2", "data-piece": "word-with" }, label);
    const holder = h("div", { class: "word-with" }, ask);
    ask.addEventListener("click", async () => {
      if (ask.disabled) return;
      ask.disabled = true;
      let answer = null;
      try { answer = await ctx.post("/wording", { record: c.id, part: "verdict", ask: true }); } catch (e) { answer = null; }
      if (!ctx.alive) return;
      const now = wordedPieces(answer);
      // With no sentence (the model said nothing that could be shown) the tool's lines stand.
      holder.replaceChildren(...(now || []));
    });
    return holder;
  }

  function strip(comparison, ids) {
    const cells = ids.map((id) => {
      const word = cellWord(comparison, id);
      const ran = ranScenario(comparison, id);
      const tone = !ran ? "outline" : word === "safer" ? "safer" : word === "worse" ? "worse" : word ? "moved" : null;
      return h("i", { "data-tone": tone, title: `${id}: ${!ran ? "not run" : word ? `${word}${wordOfWhich(comparison, id)}` : "no word from Prove"}` });
    });
    return h("span", { class: "strip", "data-piece": "strip", role: "img", "aria-label": "One cell for each scenario of the set" }, cells);
  }

  /** Under a change, when it was not measured against the baseline now: which baseline it was
   * measured against, or that its runs are no longer here. `null` for a change measured against
   * the baseline now, and for one whose record could not be read. */
  function againstNote(detail, baselineName) {
    if (!detail || detail.not_read || !detail.runs || baselineName === undefined) return null;
    const before = detail.runs.before;
    if (before && before.name === baselineName) return null;
    return h("div", { class: "small soft", "data-piece": "against" }, before
      ? ["measured against an earlier baseline, ", h("code", {}, String(before.name))]
      : "measured in runs that are no longer on this machine: its verdict is kept, its conversations are not");
  }

  function changeRow(s, item, detail, ids, madeBy, baselineName) {
    const notRead = detail ? detail.not_read : null;
    const stopped = detail && detail.stopped;
    const verdict = notRead ? badge("not read", "outline") : stopped ? badge("stopped by the cap", "outline")
      : item.verdict ? badge(item.verdict, toneOf(item.verdict)) : badge("no verdict", "outline");
    const run = detail && detail.runs && detail.runs.after ? detail.runs.after.name : armOf(item.name);
    const cost = detail ? ((detail.tested || {}).cost_usd ?? (detail.runs && detail.runs.after ? detail.runs.after.cost_usd : null)) : null;
    const files = (detail && detail.files) || [];
    return h("tr", { "data-row": item.name },
      h("td", {}, h("div", { class: "chips" }, changeChip(s, item.name, true), h("span", {}, item.label || "")),
        files.length ? h("div", { class: "small" }, files.map((f, i) => [i ? ", " : "", h("code", {}, f)])) : null,
        againstNote(detail, baselineName)),
      h("td", {}, verdict, PL.neverRan(detail && detail.tested).length
        ? h("p", { class: "small", "data-piece": "not-compared" }, PL.notComparedLine(PL.neverRan(detail.tested))) : null),
      h("td", {}, detail ? strip(detail, ids) : h("span", { class: "mut" }, "not read")),
      h("td", {}, runChip(s, run, false)),
      h("td", {}, detail ? startedBy(detail.started, madeBy) : h("span", { class: "mut" }, "not read")),
      h("td", {}, money(cost)),
      h("td", {}, when(item.created_at)));
  }

  /** Why a full run has no agent version, in the words the chat has (`words._verdict`), when it is
   * for files a person can see to: ones `poisson.toml` does not name, or ones edited as it ran. */
  function noVersion(run) {
    const why = run.not_versioned, behind = run.not_versioned_files || {}, listed = behind.first || [], n = behind.count;
    if ((why !== "files_not_named" && why !== "version_changed") || !listed.length) return null;
    const shown = listed.slice(0, 3).map((path) => h("code", {}, path)), rest = n - shown.length;
    const first = shown.flatMap((one, at) => (at === 0 ? [one] : [at === shown.length - 1 && !rest ? " and " : ", ", one]));
    if (rest) first.push(` and ${rest} more`);
    const [they, differ] = n === 1 ? ["it is", "it differs"] : ["they are", "they differ"];
    return h("p", { class: "pad small soft", "data-piece": "no-version" }, why === "version_changed"
      ? [...first, " changed while this run went on, so the run has no agent version."]
      : [`This run used ${plural(n, "file")} poisson.toml does not name: `, ...first, `. Until ${they} added to the agent's paths there, the lab cannot tell this agent from one where ${differ}, so the run has no agent version.`]);
  }

  /** Under a run in which conversations were stopped at the limit on their model calls: the
   * limit, and the line that sets it. The words layer's `call_limit`, from a job's own sentence
   * or from the conversations given. */
  function callLimit(job, rows) {
    const held = (rows || []).find((row) => typeof row.call_limit === "number");
    const said = ((job || {}).result || {}).call_limit
      || (held ? `Your agent made more than ${held.call_limit.toLocaleString("en-US")} model call${held.call_limit === 1 ? "" : "s"} in one conversation. That is the limit set by horizon under [sweep] in poisson.toml. Raise it there and run this again.` : null);
    return typeof said === "string" ? h("p", { class: "pad small soft", "data-piece": "call-limit" }, said) : null;
  }

  /** Under a run whose setup has a rule on a tool and in which no tool call was recorded: that the
   * rule could not be read, in the job's own sentence. */
  function ruleUnread(job) {
    const said = ((job || {}).result || {}).rule_unread;
    return typeof said === "string" ? h("p", { class: "pad small soft", "data-piece": "rule-unread" }, said) : null;
  }

  /** Under a first run: how each customer's conversations ended, and that one was stopped at the
   * limit on its turns, a line for each of the job's own. */
  function eachEnded(job) {
    const said = ((job || {}).result || {}).each;
    const lines = Array.isArray(said) ? said.filter((one) => typeof one === "string") : [];
    return lines.length ? h("ul", { class: "pad small soft plain", "data-piece": "each" }, lines.map((one) => h("li", {}, one))) : null;
  }

  /** Under the results of a run made while any answer at all was a success. The words layer's
   * `ANY_ANSWER`. */
  function anyAnswer(run) {
    return run && run.any_answer === true ? h("p", { class: "pad small soft", "data-piece": "any-answer" }, "These results only tell an answer from no answer: poisson.toml has no rule yet for what a good answer is.") : null;
  }

  function baseRow(s, baseline, width, others) {
    const run = baseline.run;
    if (width === 4) {
      return h("tr", { "data-row": run.name, "data-kind": "baseline", class: "sep" },
        h("td", {}, h("b", {}, "Baseline")), h("td", {}, badge("baseline", "outline")),
        h("td", {}, runChip(s, run.name, true)),
        h("td", { class: "wrap" }, startedBy(run.started), " · ", money(run.cost_usd), " · ", when(run.created_at)));
    }
    return h("tr", { "data-row": run.name, "data-kind": "baseline", class: "sep" },
      h("td", {}, h("b", {}, "Baseline")),
      h("td", {}, badge("baseline", "outline")),
      h("td", {}, h("span", { class: "small" }, others ? "the baseline now: a change above measured against another says so" : "every change above is measured against it")),
      h("td", {}, runChip(s, run.name, true)),
      h("td", {}, startedBy(run.started)),
      h("td", {}, money(run.cost_usd)),
      h("td", {}, when(run.created_at)));
  }

  // ================================================================== A change

  PL.page("P2", async (ctx, r) => {
    const name = changeName(r.system, r.change);
    return changePage(ctx, r, name, null);
  });

  function changeName(s, given) {
    if (/^\d+$/.test(given)) return `${s}-compare-${given}`;
    return given;
  }

  async function changePage(ctx, r, name, receipt) {
    const s = r.system;
    let c;
    try {
      c = await ctx.get(`/comparisons/${enc(name)}`);
    } catch (e) {
      if (!notFound(e)) throw e;
      const [list] = await Promise.all([ctx.get(`/systems/${enc(s)}/comparisons`, { limit: 200 })]);
      if (!ctx.alive || list === undefined) return;
      return show(ctx, "P2", "not-here", head(crumbs(s, h("span", {}, "#" + numberOf(name))), `Change #${numberOf(name)}`),
        empty("This change is not on this machine.", NOT_HERE_CHANGE, primaryLink("See the changes that are here", routes.changes(s))));
    }
    // Everything else the page reads, asked for together: none of it waits on another.
    const [list, rows, setup, map, wording, plan, job, system, diff] = await Promise.all([
      ctx.get(`/systems/${enc(s)}/comparisons`, { limit: 200 }),
      ctx.all(`/comparisons/${enc(c.name)}/rows`),
      ctx.maybe(`/systems/${enc(s)}/setup`),
      ctx.maybe(`/systems/${enc(s)}/map`),
      ctx.post("/wording", { record: c.id, part: "verdict" }).catch(() => null),
      ctx.maybe(`/plans/${enc(c.name)}`),
      ctx.maybe(`/jobs/${enc(c.name)}`),
      ctx.maybe(`/systems/${enc(s)}`),
      ctx.maybe(`/comparisons/${enc(c.name)}/diff`),
    ]);
    if (!ctx.alive) return;
    const success = successOf(setup);
    const n = numberOf(c.name);
    const tab = ["scenarios", "code", "run"].includes(r.q.get("tab")) ? r.q.get("tab") : "scenarios";
    const pageState = c.not_read ? "not-read" : c.stopped === "cap" ? "capped" : "read";
    const pairs = rows.items || [];
    const scenarios = [...new Set(pairs.map((p) => p.scenario))];

    // the band
    const before = c.runs && c.runs.before ? c.runs.before.name : null;
    const after = c.runs && c.runs.after ? c.runs.after.name : armOf(c.name);
    const tested = c.tested || {};
    const notRun = Array.isArray(tested.not_run) ? tested.not_run : [];
    const neverRan = PL.neverRan(tested);
    const cost = tested.cost_usd ?? (c.runs && c.runs.after ? c.runs.after.cost_usd : null);
    const commit = c.runs && c.runs.before && c.runs.before.commit;
    const facts = band([
      ["code", "Code", h("span", {}, armShort(c), commit && commit.sha ? h("small", {}, " against ", h("code", {}, String(commit.sha).slice(0, 7))) : null)],
      ["files", "Files", (c.files || []).length ? h("span", { class: "chips" }, c.files.map((f) => h("code", {}, f))) : h("span", { class: "mut" }, "none recorded")],
      ["run", "Run", runChip(s, after, false)],
      ["baseline", "Measured against", before ? runChip(s, before, true) : h("span", { class: "mut" }, "not recorded")],
      ["simulated", "Simulated", h("span", {}, typeof tested.scenarios === "number" ? plural(tested.scenarios, "scenario") : "",
        tested.conversations !== undefined && tested.conversations !== null ? h("small", {}, ` ${plural(tested.conversations, "conversation")}`) : "",
        notRun.length ? h("small", {}, ` · ${notRun.length === 1 ? "1 scenario was" : notRun.length + " scenarios were"} not run`) : null)],
      ["duration", "Time, the whole run", durationOf(job)],
      ["cost", "Cost", money(cost)],
      ["started-by", "Started by", startedBy(c.started, plan, system && system.demo)],
      ["time", "Measured", when(c.created_at)],
    ]);

    // "How sure" is closed until asked for; `?stats=1` in the address opens it as the page loads.
    const stats = r.q.get("stats") === "1";

    // the verdict line
    let verdictSheet;
    if (pageState === "not-read") {
      // A tool newer than the lab reads: the server's own sentence, as given. It names the tool's
      // version and the version to pin back to, which only the server knows. Anything else, and a
      // server that sent no sentence: the newer-version line.
      const given = c.not_read.reason === "tool_too_new" && typeof c.not_read.sentence === "string" ? c.not_read.sentence : "";
      verdictSheet = h("div", { class: "sheet" }, h("div", { class: "verd" }, badge("not read", "outline"),
        h("p", { class: "sentence", "data-piece": "not-read-line" }, given.trim() ? given : "This result needs a newer version of the lab."),
        h("span", { class: "tool" }, "Prove wrote it in a form this lab does not read")));
    } else if (pageState === "capped") {
      verdictSheet = h("div", { class: "sheet" }, h("div", { class: "verd" }, badge("stopped by the cap", "outline"),
        h("p", { class: "sentence" }, "This run stopped when it reached its cost cap, so Prove gave no verdict for it."),
        neverRan.length ? h("p", { "data-piece": "not-compared" }, PL.notComparedLine(neverRan)) : null));
    } else {
      const lines = linesOf(wording);
      verdictSheet = h("div", {},
        h("div", { class: "verd big", "data-piece": "verdict-line" },
          badge(c.verdict, toneOf(c.verdict)),
          h("p", { class: "sentence", "data-piece": "sentence" }, c.sentence || ""),
          h("span", { class: "tool", "data-piece": "tool" }, "Prove's verdict", h("small", {}, " · Prove is the lab’s statistics tool")),
          h("div", { class: "lines", "data-piece": "lines", style: null }, lines.map((line) => h("p", { "data-piece": "line" }, line))),
          // The one limit is the widest of the scenarios it is over: each one's own is in the table.
          lines.some((line) => LIMIT_LINE.test(line)) && c.prove && c.prove.by_event && eventOf(c.prove)
            && ((c.prove.by_event[eventOf(c.prove)] || {}).cells || []).length > 1
            ? h("p", { class: "small soft", "data-piece": "limit-scope" }, "The limit above is for the scenario this run reads least well; each scenario’s own figure is in the table below.") : null),
        wordedOf(ctx, c, wording),
        c.prove && Array.isArray(c.prove.left_out) && c.prove.left_out.length
          ? h("p", { class: "leftout", "data-piece": "left-out" }, "Prove left these out of the comparison: ", c.prove.left_out.join(", ")) : null);
    }

    // Where it lands in the system: the path from the changed file through the parts it touched
    // or reached to the scenarios the change ran. A scenario that was not run is not drawn, and the
    // page says above that it was not. No count
    // of conversations is put beside a part here: the one at hand counts only those that did
    // not resolve and whose last step was that part, which reads as "how many failed" and is not.
    const facts18 = (map && map.nodes) || {};
    const ids = [];
    const changed = new Set();
    for (const [id, fact] of Object.entries(facts18)) {
      const how = (fact.changes || []).find((x) => x.name === c.name);
      if (!how) continue;
      ids.push(id);
      if (how.how === "touched") changed.add(id);
    }
    const ran = new Set(pairs.filter((p) => p.after).map((p) => p.scenario));
    for (const id of scenarios) if (ran.has(id) && !notRun.includes(id)) ids.push(`scenario:${id}`);
    const lands = h("div", { class: "sheet", "data-piece": "where-it-lands" }, h("div", { class: "sh" }, h("span", {}, num(4), "Where it lands in the system")),
      PL.pathDrawing(s, map, { ids, changed, files: c.files || [], order: ["file", "agent", "tool", "service", "scenario"],
        unknown: "Unknown: the map names no part this change touched or reached." }));

    // the scenario that moved: the one the primary action opens
    const worst = pageState === "read" ? firstWorse(c) : null;
    const moved = (worst && worst.scenario) || scenarios.find((id) => cellWord(c, id))
      || (pairs.find((p) => p.after && gaveOutcome(p.after) && p.after.outcome !== success) || {}).scenario || scenarios[0] || null;

    // The conversation "What it did" quotes: of the scenario that got worse, the first pair that
    // went the way it did. Where none got worse, one of the scenario that moved that ended in the
    // success outcome before the change and not after it.
    const featured = worst ? pairOf(pairs, worst)
      : pairs.find((p) => p.scenario === moved && p.before && p.after && p.before.outcome === success && gaveOutcome(p.after) && p.after.outcome !== success) || null;

    // the actions for the state: one primary, the rest quiet
    let primary = null;
    let whereItFails = null;
    if (pageState === "capped") primary = planButton(ctx, "Plan the rest", `/systems/${enc(s)}/plans`, planBody(c, notRun.filter((id) => !neverRan.includes(id))), { primary: true });
    else if (pageState === "read" && c.verdict === "too small to tell") {
      // The chat's next step: where conversations were lost to errors, a larger run loses its own.
      const lost = lostIn(c);
      primary = lost ? primaryLink("See where it fails", `${routes.change(s, c.name)}?tab=scenarios&scenario=${enc(lost)}`)
        : planButton(ctx, "Plan a larger run", `/systems/${enc(s)}/plans`, planBody(c, null), { primary: true });
    }
    else if (pageState === "read" && c.verdict !== "no significant change" && moved) {
      // The conversation to read first: the one "What it did" quotes, on the change's side.
      const funnelAt = `${routes.change(s, c.name)}?tab=scenarios&scenario=${enc(moved)}`;
      if (featured && after) {
        primary = primaryLink("Read a failing conversation", decidedAt(routes.conversation(s, after, moved, featured.seed, featured.after.row)));
        whereItFails = h("a", { class: "btn2", "data-piece": "where-it-fails", href: funnelAt }, "See where it fails");
      } else primary = primaryLink("See where it fails", funnelAt);
    }
    const rerun = plan ? planButton(ctx, "Re-run", `/plans/${enc(plan.name)}/revise`, {}) : planButton(ctx, "Re-run", `/systems/${enc(s)}/plans`, planBody(c, null));
    const onMap = h("a", { class: "btn2", href: `${routes.map(s)}?view=changes` }, "Open on the system map");

    const tablist = h("div", { class: "subtabs", role: "tablist", "aria-label": "What to see of this change" },
      [["scenarios", "Scenarios"], ["code", "Code"], ["run", "Run"]].map(([id, words]) => {
        const b = h("button", { type: "button", role: "tab", "aria-selected": tab === id ? "true" : "false", "data-tabpanel": id }, words);
        b.addEventListener("click", () => {
          PL.setQuery({ tab: id });
          for (const t of tablist.querySelectorAll('[role="tab"]')) t.setAttribute("aria-selected", t === b ? "true" : "false");
          drawPanel(id);
        });
        return b;
      }));
    const panel = h("div", { role: "tabpanel" });
    const panelSheet = h("div", { class: "sheet", "data-piece": "every-conversation" },
      h("div", { class: "sh" }, h("span", {}, num(5), "Every conversation, by scenario"),
        h("small", {}, "a square is one conversation: pale where it resolved, orange where it did not, grey where it ended in an error, hollow where it was not run. Before the edit above, after it below. Click one to read it.")),
      tablist, panel);

    function drawPanel(id) {
      panel.replaceChildren();
      if (id === "code") return codePanel(ctx, s, c, map, panel, changed, ids);
      if (id === "run") return runPanel(ctx, s, c, plan, job, after, before, panel, system && system.demo);
      panel.append(scenarioTable(ctx, r, c, pairs, scenarios, notRun, success, setup, arriving));
      PL.applyStopped();
    }
    let arriving = true;          // the first drawing is the one the page's own address asked for
    drawPanel(tab);
    arriving = false;

    /** Bring a scenario's row of "Every conversation" into view, on the tab that holds it. */
    function toRow(id) {
      const first = tablist.querySelector('[data-tabpanel="scenarios"]');
      if (first.getAttribute("aria-selected") !== "true") first.click();
      const row = [...panel.querySelectorAll("tr[data-row]")].find((tr) => tr.dataset.row === id);
      if (row) row.scrollIntoView({ block: "center" });
    }

    // What it did: Prove's word and the server's lines of what the change found, the one
    // conversation before and after, and "How sure", which holds Prove's sentences, every line of
    // the server's with the limit among them, and the statistics table.
    const demo = system && system.demo ? system.demo : null;
    const findings = pageState === "read" ? findingsOf(c, wording) : [];
    let did;
    if (pageState !== "read") did = h("div", { class: "sheet", "data-piece": "what-it-did" }, h("div", { class: "sh" }, h("span", {}, num(3), "What it did")), verdictSheet);
    else {
      const story = storyOf(ctx, s, c, pairs, setup, toRow, demo, findings);
      const toggle = h("button", { type: "button", class: "open-btn", "data-piece": "how-sure", "aria-expanded": stats ? "true" : "false" }, "How sure");
      const fold = h("div", {});
      const drawFold = (on) => {
        fold.replaceChildren();
        if (!on) return;
        const table = statsTable(c, null, pairs, success);
        table.prepend(verdictSheet);
        fold.append(table);
        PL.applyStopped();
      };
      toggle.addEventListener("click", () => {
        const on = toggle.getAttribute("aria-expanded") !== "true";
        toggle.setAttribute("aria-expanded", on ? "true" : "false");
        PL.setQuery({ stats: on ? "1" : null });
        drawFold(on);
      });
      drawFold(stats);
      did = h("div", { class: "sheet", "data-piece": "what-it-did" }, h("div", { class: "sh" }, h("span", {}, num(3), "What it did")),
        story.block,
        story.rest,
        anyAnswer((c.runs || {}).after),
        callLimit(job),
        ruleUnread(job),
        h("div", { class: "statsrow" }, toggle), fold);
    }

    return show(ctx, "P2", pageState,
      demo ? demoBanner(s, demo) : null,
      head(crumbs(s, h("a", { href: routes.changes(s) }, "Changes")), `Change #${n}`,
        [pageState === "read" ? badge(c.verdict, toneOf(c.verdict), { "data-piece": "title-badge" }) : null,
          c.label ? h("span", { class: "mut" }, c.label) : null, h("span", { class: "sp" }), onMap, pageState !== "not-read" ? rerun : null, whereItFails, primary]),
      findings.length ? h("p", { class: "answer", "data-piece": "answer" }, findings[0]) : null,
      // The verdict beside the title never stands without it, however long the edit under it is.
      pageState === "read" && neverRan.length ? h("p", { "data-piece": "not-compared" }, PL.notComparedLine(neverRan)) : null,
      receipt ? h("p", { class: "receipt", "data-piece": "receipt" }, `This run is done and is measured as change #${n}`,
        job && durationOf(job, true) ? [", in ", durationOf(job, true)] : "", ", for ", money(cost), ". This is the same address the plan had; the change's own page is ",
        h("a", { class: "lnk", href: routes.change(s, c.name) }, routes.change(s, c.name))) : null,
      c.runs && !c.runs.before && !c.runs.after && !pairs.length && pageState !== "not-read"
        ? h("div", { class: "callout", "data-piece": "runs-gone" }, h("b", {}, "This change’s runs are no longer on this machine."),
          h("p", {}, "Its verdict and counts are kept as they were measured. Its conversations were in the folder it ran in, which has been deleted or replaced, so none can be read here.")) : null,
      editSheet(c, diff, commit),
      whatRan(c, tested, notRun.filter((id) => !neverRan.includes(id)), neverRan, plan, !!plan && plan.kind === "compare" && !plan.scenarios && !plan.from_node && notRun.length
        ? whyThese(s, map, ids, readable(c) && c.prove.by_event && eventOf(c.prove) ? c.prove.by_event[eventOf(c.prove)].cells || [] : [], notRun) : null),
      did,
      lands,
      panelSheet,
      h("div", { class: "sheet" }, facts),
      demo ? nextBlock(s, c) : null,
      pageState === "read" ? paidLine("A printable memo for this change.") : null);
  }
  PL.changePage = changePage;

  /** The place of a block in a change's story, before its heading. */
  function num(n) { return h("span", { class: "num", "aria-hidden": "true" }, String(n)); }

  // ------------------------------------------------------------------ a change, as a story

  /** The banner of a demo system on its change page: what the demo is, the model and the day
   * its replies were recorded (from the demo's own record), the Setup page, and the folder. */
  function demoBanner(s, demo) {
    const day = typeof demo.recorded_at === "string" ? demo.recorded_at.slice(0, 10) : null;
    return h("div", { class: "sheet demo", "data-piece": "demo-banner" }, h("div", { class: "sh" }, "The keyless demo"),
      h("p", { class: "pad" }, "A sample airline support agent, on your machine: a fork of OpenAI’s open source Customer Service Agents Demo. ",
        "The model’s replies were recorded", demo.model ? [" from ", h("code", {}, String(demo.model))] : null, day ? ` on ${day}` : "",
        ", once for the agent as it was and once after one edit, and are played back; the agent’s code ran here. ",
        "Actions, errors and turn limits decide how each conversation ended. No model grades."),
      h("p", { class: "pad small demofoot" }, h("span", {}, "How the lab reads the agent: ", h("a", { class: "lnk", href: routes.setup(s) }, "Setup")),
        h("span", {}, "The folder: ", h("code", {}, `./${s}`))));
  }

  /** What to do after the demo: the question a coding agent can answer about this result, a fix
   * to check where the change made a scenario worse, and the two commands for a repo of one's own,
   * with the ask a coding agent takes in plain words. */
  function nextBlock(s, c) {
    const folder = `./${s}`;
    const change = `change ${numberOf(c.name)}`;
    const ask = c.verdict === "worse" ? `Why did ${change} get worse, and which tool call did it?` : `Is any scenario still worse than the baseline in ${change}?`;
    return h("div", { class: "sheet demo", "data-piece": "next" }, h("div", { class: "sh" }, "Next"),
      h("ul", { class: "pad nextlist" },
        h("li", { "data-next": "agent" }, h("b", {}, "Ask your coding agent about this result. "), "Run ", h("code", {}, "poisson mcp install --for claude-code"), " in ", h("code", {}, folder), ", then ask it there: “", h("span", { "data-piece": "ask" }, ask), "” The lab’s tools for an agent read results and make plans; none can start a run. What your agent’s own model costs is yours."),
        c.verdict === "worse" ? h("li", { "data-next": "fix" }, h("b", {}, "Check a fix. "), "In ", h("code", {}, folder), ", undo the edit with ", h("code", {}, "git checkout ."), " and run ", h("code", {}, "poisson"), " there. Then type ", h("code", {}, "/plan compare"),
          " and answer ", h("code", {}, "y"), ". The baseline’s conversations run again at $0, and a new change here says whether the scenario is back. This change keeps its edit.") : null),
      h("p", { class: "pad" }, "This was a demo. On your own agent, from its repo: ", h("code", {}, "poisson look"),
        " reads it and runs nothing, then ", h("code", {}, "poisson init"), " sets it up. In a coding agent, ask it: “set this repo up”"));
  }

  /** The added and removed lines of one file's diff text, each with its sign. */
  function changedLines(text) {
    if (typeof text !== "string") return [];
    return text.split("\n").filter((line) => (line.startsWith("+") && !line.startsWith("+++")) || (line.startsWith("-") && !line.startsWith("---")));
  }

  /** Said of a file whose edit was not kept when the comparison was made. The folder may hold
   * another edit by now, so none is shown in its place. */
  const EDIT_NOT_KEPT = "This edit was not kept with its comparison, so its lines cannot be shown. The folder may hold another edit now.";

  /** What is said of a change with no changed file: what it ran in place of an edit. */
  function noFile(c) {
    const arm = c.arm || {};
    const of = (side) => (c.runs && c.runs[side] && c.runs[side].commit) || {};
    const before = of("before");
    const after = of("after");
    if (arm.kind === "model") return `No file was edited: this change ran the same code with the model as ${arm.model}.`;
    if (after.sha && after.sha === before.sha && after.dirty === false) {
      return before.dirty === false ? `Nothing was edited: this change ran the code as the baseline did, at commit ${String(after.sha).slice(0, 7)}.`
        : `This change ran the code of commit ${String(after.sha).slice(0, 7)} with no edit. The baseline ran it with uncommitted edits.`;
    }
    return "No file is recorded for this change.";
  }

  const SAME_BOTH_SIDES = ", the same before and after this edit";

  /** The setup file among a change's files, where both runs read the same one. Git lists it when it
   * was committed, or edited, after the baseline's commit: it differs from that commit and is no
   * part of what this change changed. */
  function sameSetup(c, files) {
    const of = (side) => ((c.runs && c.runs[side]) || {}).setup_sha256;
    const held = files.filter((f) => /(?:^|\/)poisson\.toml$/.test(String(f.path)));
    return held.length === 1 && typeof of("before") === "string" && of("before") && of("before") === of("after") ? held[0] : null;
  }

  /** "The edit": the change's diff as the server gives it, added and removed lines only, under
   * each file's name. Past 40 lines, 40 are shown and "Show all" shows the rest. A setup file that
   * both runs read the same stands under the edited ones as one closed line. The demo made
   * the edit of the one comparison that ran the demo's edited version, and of no other. */
  function editSheet(c, diff, commit) {
    const every = diff && Array.isArray(diff.files) ? diff.files : (c.files || []).map((path) => ({ path, text: null }));
    const same = sameSetup(c, every);
    const files = every.filter((f) => f !== same);
    const total = files.reduce((n, f) => n + changedLines(f.text).length, 0);
    const body = h("div", {});
    const draw = (most) => {
      body.replaceChildren();
      let left = most;
      for (const f of files) {
        const lines = changedLines(f.text);
        const shown = lines.slice(0, Math.max(0, left));
        left -= shown.length;
        body.append(h("p", { class: "editfile" }, h("code", {}, String(f.path))));
        if (!lines.length) body.append(h("p", { class: "pad soft" }, typeof f.text === "string" ? "No changed line is recorded for this file." : EDIT_NOT_KEPT));
        else if (shown.length) {
          body.append(h("pre", { class: "diff wrapped" }, shown.map((line) =>
            h("span", { class: line[0] === "+" ? "add" : "rm", "data-diff": line[0] === "+" ? "add" : "del" }, `${line[0]} ${line.slice(1)}`))));
        }
      }
      if (!every.length) body.append(h("p", { class: "pad soft", "data-piece": "no-file" }, noFile(c)));
      if (total > most) {
        const more = h("button", { type: "button", class: "btn2", "data-piece": "edit-more" }, "Show all");
        more.addEventListener("click", () => draw(Infinity));
        body.append(h("p", { class: "pad" }, more, h("span", { class: "small" }, ` ${total - most} more lines`)));
      }
    };
    draw(40);
    const unmoved = same ? h("details", { class: "samefile", "data-piece": "same-file" },
      h("summary", {}, h("code", {}, String(same.path)), SAME_BOTH_SIDES),
      changedLines(same.text).length
        ? h("pre", { class: "diff wrapped" }, changedLines(same.text).map((line) => h("span", { class: line[0] === "+" ? "add" : "rm" }, `${line[0]} ${line.slice(1)}`)))
        : h("p", { class: "pad soft" }, typeof same.text === "string" ? "No changed line is recorded for this file." : EDIT_NOT_KEPT)) : null;
    return h("div", { class: "sheet", "data-piece": "edit" },
      h("div", { class: "sh" }, h("span", {}, num(1), "The edit"),
        h("small", {}, c.demo && c.demo.side === "change" ? "made by the demo · " : "", armShort(c),
          commit && commit.sha ? [" against ", String(commit.sha).slice(0, 7)] : null)),
      body, unmoved);
  }

  /** "What ran": the conversations and the scenarios of the comparison, and what was not run. A
   * scenario left out because recorded runs did not show it reaching the change says so, with how
   * many conversations those were and when. */
  function whatRan(c, tested, notRun, neverRan, plan, why) {
    const prove = c && !c.not_read ? c.prove : null;
    const event = prove && prove.by_event ? eventOf(prove) : null;
    const cells = event ? prove.by_event[event].cells || [] : [];
    // A scenario that ran and gave no result has no cell, so what ran is read from the rows of each
    // side, and from the cells where the document has none.
    const rows = (Array.isArray(prove && prove.coverage) ? prove.coverage : []).filter((x) => x && x.rows_a > 0 && x.rows_b > 0);
    const sizes = rows.length >= cells.length ? rows.map((x) => [x.rows_a, x.rows_b]) : cells.map((cell) => [cell.n_a, cell.n_b]);
    const each = sizes.length && sizes.every((x) => typeof x[0] === "number" && x[0] === sizes[0][0] && x[1] === sizes[0][0]) ? sizes[0][0] : null;
    const known = tested.conversations !== undefined && tested.conversations !== null;
    // The smaller comparison: it named no scenario, and left these out as not seen.
    const unseen = new Set(((plan && plan.leaves_out) || []).filter((x) => x && x.outcome === "not_seen").map((x) => x.scenario));
    const byReach = !!plan && plan.kind === "compare" && !plan.scenarios && notRun.every((id) => unseen.has(id));
    const dated = byReach && plan.not_seen ? plan.not_seen : null;
    return h("div", { class: "sheet", "data-piece": "what-ran" }, h("div", { class: "sh" }, h("span", {}, num(2), "What ran")),
      h("p", { class: "pad" }, known ? `The same ${tested.conversations} conversations before and after` : "The same conversations before and after",
        sizes.length ? `: ${plural(sizes.length, "scenario")}` : "", each !== null ? `, ${each} each` : "", ".",
        notRun.length ? [" ", notRun.map((id, i) => [i ? ", " : "", h("code", {}, id)]), notRun.length === 1 ? " was not run" : " were not run",
          dated ? ", as asked. " : byReach ? ". " : ".", byReach ? PL.whyLeftOut(notRun.length, dated, "this change") : null] : null,
        neverRan.length ? [" ", PL.notComparedLine(neverRan)] : null),
      why || null);
  }

  /** "Why these scenarios?": the evidence the smaller comparison chose its scenarios on, one click
   * from the count. The parts the change touched or reached, as the map names them, and for
   * each scenario how many of its recorded conversations used one of them. The counts are the
   * map's own groups of conversations, added up. `null` where the map holds no such record. */
  function whyThese(s, map, ids, cells, notRun) {
    const parts = ids.filter((id) => !id.startsWith("scenario:"));
    const held = new Map((((map || {}).map || {}).scenarios || []).map((x) => [x.scenario, x]));
    const nodes = new Map((((map || {}).map || {}).nodes || []).map((x) => [x.id, x]));
    const asked = [...cells.map((cell) => (cell.config || {}).scenario), ...notRun].filter((id) => typeof id === "string");
    if (!parts.length || !asked.length || !asked.every((id) => held.has(id) && typeof held.get(id).runs === "number")) return null;
    const used = (id) => (held.get(id).reaches || []).filter((x) => typeof x.runs === "number" && (x.nodes || []).some((n) => parts.includes(n)))
      .reduce((n, x) => n + x.runs, 0);
    const toggle = h("button", { type: "button", class: "open-btn", "data-piece": "why-these", "aria-expanded": "false" }, "Why these scenarios?");
    const body = h("div", { "data-piece": "why-these-body", hidden: true },
      h("p", { class: "pad" }, "The lab ran the scenarios whose recorded conversations used a part the edit touches, or whose reach is not known. Those parts, on the system map: ",
        h("span", { class: "chips" }, parts.map((id) => (nodes.has(id) ? partChip(s, id, nodes.get(id).name) : h("code", {}, id)))), "."),
      h("div", { class: "scroll" }, h("table", {},
        h("thead", {}, h("tr", {}, ["Scenario", "Recorded conversations that used one of those parts", ""].map((t) => h("th", {}, t)))),
        h("tbody", {}, asked.map((id) => h("tr", { "data-why": id },
          h("td", {}, scenarioChip(s, id)),
          h("td", {}, `${used(id)} of ${held.get(id).runs}`),
          h("td", {}, notRun.includes(id) ? "not run" : "ran")))))),
      h("p", { class: "pad soft" }, "The counts are of every conversation recorded here so far. They say what those conversations did. A scenario left out this way was not measured after the edit."));
    toggle.addEventListener("click", () => {
      const on = toggle.getAttribute("aria-expanded") !== "true";
      toggle.setAttribute("aria-expanded", on ? "true" : "false");
      body.hidden = !on;
    });
    return [h("div", { class: "statsrow" }, toggle), body];
  }

  function textOfItem(item) {
    const held = item ? item.content : null;
    const text = held && typeof held === "object" ? held.text : held;
    return typeof text === "string" ? text : null;
  }

  function isJson(text) {
    if (!text.startsWith("{") && !text.startsWith("[")) return false;
    try { JSON.parse(text); return true; } catch (e) { return false; }
  }

  /** An output's text when it is the agent's reply in words. A tool call and a check's own JSON
   * document, in a code fence or not, are no reply in words. */
  function wordsOf(item) {
    let text = textOfItem(item);
    if (text === null) return null;
    text = text.trim().replace(/^(assistant|agent)\s*:\s*/i, "").trim();
    const fence = /^```[\w+-]*(?![\w+-])([\s\S]*?)```$/.exec(text);
    return !text || /^[A-Za-z_][\w.]*\([\s\S]*\)$/.test(text) || isJson(fence ? fence[1].trim() : text) ? null : text;
  }

  /** Whether an item is what the agent's own code answered: an output of no span. */
  function ownWords(item) { return !!item && item.role === "output" && item.span_id === null; }

  /** The items that say what the customer was told: what the agent's own code answered, and a call's
   * second output, which is what was sent of its text. */
  function toldIn(content) {
    const calls = new Set();
    return new Set(((content && content.items) || []).filter((item) => {
      if (!item || item.role !== "output" || item.span_id === undefined) return false;
      const told = ownWords(item) || calls.has(item.span_id);
      calls.add(item.span_id);
      return told;
    }));
  }

  /** A conversation's items by their step, `none` for those of no step. What was told in the same
   * words as its call's own output is left out: a transcript says it once. */
  function itemsByStep(content) {
    const told = toldIn(content);
    const byStep = new Map();
    for (const item of (content && content.items) || []) {
      const step = item.step === null || item.step === undefined ? "none" : item.step;
      if (!byStep.has(step)) byStep.set(step, []);
      const held = byStep.get(step);
      if (!(told.has(item) && held.some((one) => one.role === "output" && one.span_id === item.span_id && sayTheSame(one, item)))) held.push(item);
    }
    return byStep;
  }

  function sayTheSame(output, told) {
    return (textOfItem(output) || "").trim().replace(/^(assistant|agent)\s*:\s*/i, "").trim() === (textOfItem(told) || "").trim();
  }

  /** Beside a reply no model wrote. */
  function ownCode() { return h("span", { class: "mut", "data-piece": "own-code" }, " (written by the agent's own code)"); }

  /** Where neither a model's reply nor an answer of the agent's own code is on record: a run of an
   * earlier version kept none. */
  const NOT_KEPT = "The agent's own code may have answered; this run did not keep it.";

  function cutShort(item) { return !!(item && item.content && typeof item.content === "object" && item.content.truncated); }

  /** The name the lab's harness gives a simulated customer's turn among a conversation's spans. */
  const CUSTOMER_TURN = "simulated_user.turn";
  /** The most of each kept text the quoted pair is read with (the most the server gives), and
   * the most of a tool's own output shown under its call; the rest is in its title. */
  const CONTENT_MOST = 20000;
  const RESULT_MOST = 400;

  /** The customer turn each step of a conversation is in, counted from 0. A turn is everything
   * the agent does between two messages of the customer: the first runs from the opening
   * message, and each turn of the simulated customer among the conversation's spans starts the
   * next. A step is placed by its own span: the steps are the agent's spans that hold no other
   * of its spans, in order. Where that is not as many as the steps, a step is placed by the span
   * its text is kept under, and one that holds no text is in the turn of the step before it. */
  function turnsOf(doc, content) {
    const spans = ((doc && doc.spans) || []).filter((one) => one && typeof one === "object");
    const place = new Map(spans.map((one, n) => [one.id, n]));
    const customers = spans.map((one, n) => (one.name === CUSTOMER_TURN && (one.parent === null || one.parent === undefined) ? n : -1)).filter((n) => n >= 0);
    const own = stepSpans(spans, customers.map((n) => spans[n].id));
    if (own.length === ((doc && doc.steps) || []).length) return own.map((n) => customers.filter((c) => c < n).length);
    const at = new Map();
    for (const item of (content && content.items) || []) {
      if (item && Number.isInteger(item.step) && place.has(item.span_id) && !at.has(item.step)) at.set(item.step, place.get(item.span_id));
    }
    const turns = [];
    let turn = 0;
    for (let n = 0; n < ((doc && doc.steps) || []).length; n += 1) {
      if (at.has(n)) turn = Math.max(turn, customers.filter((c) => c < at.get(n)).length);
      turns.push(turn);
    }
    return turns;
  }

  /** Where the spans that are steps stand among a conversation's: the ones that are not the
   * customer's (the given ones, and every span below one) and hold no other such span. */
  function stepSpans(spans, customers) {
    const up = (one) => (one.parent === undefined ? null : one.parent);
    const below = new Map();
    for (const one of spans) { if (!below.has(up(one))) below.set(up(one), []); below.get(up(one)).push(one.id); }
    const theirs = new Set(customers);
    const reach = [...theirs];
    while (reach.length) for (const child of below.get(reach.pop()) || []) if (!theirs.has(child)) { theirs.add(child); reach.push(child); }
    const parents = new Set(spans.filter((one) => !theirs.has(one.id)).map(up));
    return spans.map((one, n) => (!theirs.has(one.id) && !parents.has(one.id) ? n : -1)).filter((n) => n >= 0);
  }

  /** What the agent's own code answered in each turn in which it took no step, by its turn. The
   * server gives one such output for each of these turns, in order: they are the turns that no
   * step is in. */
  function ofNoStep(content, turns) {
    const out = new Map();
    let turn = 0;
    for (const item of (content && content.items) || []) {
      if (!ownWords(item) || Number.isInteger(item.step)) continue;
      while (turns.includes(turn)) turn += 1;
      out.set(turn, item);
      turn += 1;
    }
    return out;
  }

  /** The last customer turn that was answered, by a step or with none. */
  function lastTurn(content, turns) { return Math.max(0, ...turns, ...ofNoStep(content, turns).keys()); }

  /** The replies of `ofNoStep`, each before the step it stands above: `[[turn, item], ...]` by that
   * step's number, one more than the last where no step comes after. A conversation of one message
   * has none: its text stands above its steps. */
  function betweenSteps(content, turns) {
    const out = new Map();
    if (!lastTurn(content, turns)) return out;
    for (const [turn, item] of ofNoStep(content, turns)) {
      const after = turns.findIndex((held) => held > turn);
      const at = after < 0 ? turns.length : after;
      out.set(at, [...(out.get(at) || []), [turn, item]]);
    }
    return out;
  }

  function answeredFrom(turn) { return `Customer message ${turn + 1} is answered from here`; }

  /** What a tool gave back for the call at `step`: the last `tool:` message the next step's
   * model call was sent. `null` when that step holds no prompt, or its text was cut. */
  function resultOf(content, step) {
    for (const item of (content && content.items) || []) {
      if (!item || item.step !== step + 1 || item.role !== "prompt") continue;
      const text = textOfItem(item);
      if (text === null || cutShort(item)) return null;
      const found = ("\n" + text).lastIndexOf("\ntool:");
      if (found < 0) return null;
      return text.slice(found + "tool:".length).trim() || null;
    }
    return null;
  }

  /** The calls a model's message ends in, as the server writes a message that makes some: each
   * `name(arguments)` on a line of its own, after the message's words where it has any. Gives
   * their names, the last call as it is written, whether the message holds words before them, and
   * whether each one's arguments are the JSON object a call is sent with. `null` for a message
   * that does not end so. */
  function callsAtTheEnd(text) {
    const lines = text.split("\n");
    const named = (line) => /^([\w.-]+)\(/.exec(line);
    const sent = (held) => { try { const one = JSON.parse(held); return !!one && typeof one === "object" && !Array.isArray(one); } catch (e) { return false; } };
    const readFrom = (from, whole) => {
      const names = [];
      let last = "";
      for (let at = from; at < lines.length;) {
        const [, name] = named(lines[at]) || [];
        if (!name) return null;
        let to = at;
        for (last = lines[at]; !(last.endsWith(")") && (!whole || last === `${name}()` || sent(last.slice(name.length + 1, -1)))); last += `\n${lines[to]}`) {
          to += 1;
          if (!whole || to >= lines.length) return null;
        }
        names.push(name);
        at = to + 1;
      }
      return names.length ? { names, last, words: from > 0, whole } : null;
    };
    for (const whole of [true, false]) {
      for (let from = 0; from < lines.length; from += 1) {
        const found = named(lines[from]) ? readFrom(from, whole) : null;
        if (found) return found;
      }
    }
    return null;
  }

  /** Whether a model's message that ends as one with calls does made them: `false` for a reply in
   * words that only reads so, `null` where nothing on record says. The model's next call says it,
   * since it is sent what each tool gave back, and a customer's message after a reply. Where no
   * later call holds the message, what the customer was told says it: the message itself, or
   * something else. */
  function madeItsCalls(doc, content, item, body, calls) {
    const items = ((content && content.items) || []).filter((one) => one && textOfItem(one) !== null);
    const kindAt = (n) => (((doc && doc.steps) || [])[n] || {}).kind;
    let next = true;
    for (const one of items.filter((held) => held.role === "prompt" && Number.isInteger(held.step) && held.step > item.step && kindAt(held.step) === "llm")
      .sort((x, y) => x.step - y.step)) {
      const text = textOfItem(one);
      if (next && /^(tool|function):/.test(text)) return true;
      next = false;
      const at = text.lastIndexOf(`${calls.last}\n`);
      if (at >= 0) return !/^(user|system|developer):/.test(text.slice(at + calls.last.length + 1));
      if (text.endsWith(calls.last) && !cutShort(one)) return true;
    }
    if (!calls.whole) return null;
    const turns = turnsOf(doc, content);
    const told = [...toldIn(content)].filter((one) => Number.isInteger(one.step) && turns[one.step] === turns[item.step]);
    if (told.length) return !told.some((one) => one.span_id === item.span_id && sayTheSame(item, one));
    // The simulated customer is sent the agent's replies as its own user's messages.
    const read = items.filter((one) => one.role === "prompt" && !Number.isInteger(one.step)).map((one) => `\n${textOfItem(one)}\n`);
    if (read.some((text) => text.includes(`\nuser: ${body}\n`))) return false;
    if (!calls.words) return true;
    return doc.error_type || doc.outcome === "app_error" ? true : null;
  }

  /** The names of the tools the agent's model asked for at each step, in order, each as often as it
   * was asked, read from the conversation's own text: an agent that runs its own tools leaves no
   * step for one. The simulated customer's calls are no steps, so none of theirs is read. A step's
   * is `null` where its text was cut or does not say; the whole is `null` with no text or no steps. */
  function askedAtEachStep(doc, content) {
    if (!content || !doc || !Array.isArray(doc.steps)) return null;
    const told = toldIn(content);
    const role = /^\s*(?:assistant|agent)\s*:\s*/i;
    return doc.steps.map((step, n) => {
      if (step.kind !== "llm") return [];
      const names = [];
      for (const item of content.items || []) {
        if (!item || item.step !== n || item.role !== "output" || told.has(item) || textOfItem(item) === null) continue;
        if (cutShort(item)) return null;
        for (const message of textOfItem(item).split(/\n(?=(?:assistant|agent): )/)) {
          const body = message.replace(role, "").trim();
          const calls = callsAtTheEnd(body);
          if (!calls) continue;
          const made = madeItsCalls(doc, content, item, body, calls);
          if (made) names.push(...calls.names);
          else if (made === null && calls.whole) return null;
        }
      }
      return names;
    });
  }

  /** What a conversation says of its tools, in the page's lines and in the copied text: those that
   * left a step, else those its model asked for. `asked` says which of the two; `names` is `null`
   * where neither is on record. */
  function toolsOf(doc, content) {
    const called = ((doc && doc.tools_called) || []).map(String);
    if (called.length) return { asked: false, names: called };
    const each = askedAtEachStep(doc, content);
    const names = (each || []).flatMap((one) => one || []);
    return { asked: names.length > 0, names: names.length || (each && each.every((one) => one !== null)) ? names : null };
  }

  /** The first step at which the two sides of a change part, or `null`: where the names of their
   * steps differ or one side has no step (the server's own answer), where one side's step ended in
   * an error and the other's did not, or where the two models asked for different tools.
   * The last is known only where both texts were read, and is read only where no tool left a step:
   * one that did is named by its own step, where the server's answer has the two sides part. */
  function partingStep(doc, pairDoc, content, pairContent) {
    const first = doc.pair && Number.isInteger(doc.pair.first_difference) ? doc.pair.first_difference : null;
    if (!pairDoc) return first;
    const failed = (held) => {
      const spans = (held.spans || []).filter((one) => one && typeof one === "object");
      const own = stepSpans(spans, spans.filter((one) => one.name === CUSTOMER_TURN && (one.parent === null || one.parent === undefined)).map((one) => one.id));
      return own.length === (held.steps || []).length ? own.map((n) => spans[n].status === "error") : [];
    };
    const ownSteps = [doc, pairDoc].some((held) => (held.tools_called || []).length);
    const sides = [[doc, content], [pairDoc, pairContent]].map(([held, text]) => ({ failed: failed(held), asked: (!ownSteps && askedAtEachStep(held, text)) || [] }));
    const both = Math.min((doc.steps || []).length, (pairDoc.steps || []).length);
    for (let n = 0; n < both && n !== first; n += 1) {
      const [mine, theirs] = sides;
      if (n < mine.failed.length && n < theirs.failed.length && mine.failed[n] !== theirs.failed[n]) return n;
      const [ours, other] = [mine.asked[n], theirs.asked[n]].map((names) => (names ? JSON.stringify([...names].sort()) : null));
      if (ours !== null && other !== null && ours !== other) return n;
    }
    return first;
  }

  /** One side of a pair in one customer turn: the customer's message, the agent's reply in
   * words (its last of that turn) with the step it was written at, and each tool it called in
   * that turn before the reply, with what the tool gave back. `own` is whether the agent's own
   * code wrote the reply and no model: the server gives it as an output of no span, after the
   * turn's last step. `silent` is whether the customer was told nothing. */
  function sideOf(doc, content, turns, turn) {
    const mine = new Set(turns.map((held, n) => (held === turn ? n : -1)).filter((n) => n >= 0));
    let customer = null;
    let reply = null;
    let silent = false;
    const said = toldIn(content);
    const bare = ofNoStep(content, turns);
    for (const item of (content && content.items) || []) {
      if (!item || !(mine.has(item.step) || item === bare.get(turn))) continue;
      if (item.role === "prompt" && customer === null && !cutShort(item)) {
        const asked = [...(textOfItem(item) || "").matchAll(/(?:^|\n)user:[ \t]*([\s\S]*?)(?=\n(?:assistant|system|tool|user|developer):|$)/g)];
        if (asked.length && asked[asked.length - 1][1].trim()) customer = asked[asked.length - 1][1].trim();
      } else if (item.role === "output") {
        const told = said.has(item);
        const words = told ? (textOfItem(item) || "").trim() : wordsOf(item);
        if (words) reply = { step: item.step, text: words, own: ownWords(item), told };
        else if (told) { reply = null; silent = true; }
      }
    }
    const steps = (doc && doc.steps) || [];
    const called = new Set(((doc && doc.tools_called) || []).map(String));
    const tools = [...mine].sort((x, y) => x - y)
      .filter((n) => steps[n] && steps[n].kind === "tool" && called.has(String(steps[n].name)) && (reply === null || reply.told || n < reply.step))
      .map((n) => ({ name: String(steps[n].name), step: n, result: resultOf(content, n) }));
    return { customer, reply: reply ? reply.text : null, step: reply ? reply.step : null, own: !!reply && reply.own, silent, tools,
             turns: turns.length || bare.size ? lastTurn(content, turns) + 1 : 0 };
  }

  /** What a pair of conversations is quoted by: both sides in the same customer turn. Each side
   * is its row's document and its kept text. The turn is the first in which the two sides' steps
   * differ by name; where they never differ, the last turn both have. The outcome is not part
   * of this: it is the whole conversation's. The terminal's step 6 works the same rule
   * (`demo_story.same_turn`), and a test holds the two to the same answer on every pair. */
  function sameTurn(before, after) {
    const sides = { before, after };
    const turns = { before: turnsOf(before.doc, before.content), after: turnsOf(after.doc, after.content) };
    const names = (side, turn) => ((sides[side].doc && sides[side].doc.steps) || []).filter((_, n) => turns[side][n] === turn).map((one) => String(one.name));
    const both = Math.min(lastTurn(before.content, turns.before), lastTurn(after.content, turns.after));
    let turn = both;
    for (let k = 0; k <= both; k += 1) {
      if (JSON.stringify(names("before", k)) !== JSON.stringify(names("after", k))) { turn = k; break; }
    }
    return { turn, before: sideOf(before.doc, before.content, turns.before, turn), after: sideOf(after.doc, after.content, turns.after, turn) };
  }
  PL.sameTurn = sameTurn;

  /** The setup file's rule that decided a conversation: the first that gives its outcome to this
   * scenario. A rule on a tool the conversation did not call is not the one. */
  function decidingRule(setup, scenario, outcome, tools) {
    const rules = (((setup || {}).parsed || {}).outcomes || {}).rules || [];
    return rules.find((one) => one.outcome === outcome && typeof one.line === "number"
      && (!Array.isArray(one.scenarios) || one.scenarios.includes(scenario))
      && !(one.when === "tool_called" && tools.length && !tools.includes(String(one.value)))) || null;
  }

  /** The one rule that gives a scenario this outcome, when it is a rule on a call of a tool and
   * there is no other: its tool and its line. Else `null`. */
  function callRule(setup, scenario, outcome) {
    const rules = ((((setup || {}).parsed || {}).outcomes || {}).rules || []).filter((one) => one.outcome === outcome
      && !(Array.isArray(one.scenarios) && one.scenarios.length && !one.scenarios.includes(scenario)));
    const [rule] = rules;
    return rules.length === 1 && rule.when === "tool_called" && rule.value !== null && rule.value !== undefined && typeof rule.line === "number"
      ? { tool: String(rule.value), line: rule.line } : null;
  }

  /** The address of a conversation, opened at the step that decided it (`landingOf`). */
  function decidedAt(href) { return `${href}?at=decided`; }

  /** The step of the tool call that decided a conversation's outcome, or `null` where none is
   * known to have. The first rule of the setup file that matches decides, and a conversation
   * that ended in an error is asked only the `exception` rules, `app_error` where none matches.
   * The row does not give the exception, so such a rule for the conversation's own outcome,
   * wherever it stands, may be the one that decided; so may an earlier rule this page cannot
   * check, as one on what a result held. Then no call is named. */
  function decidingCall(setup, doc) {
    const rules = (((setup || {}).parsed || {}).outcomes || {}).rules || [];
    const called = new Set((doc.tools_called || []).map(String));
    if (doc.error_type || doc.outcome === "app_error") return null;
    const asked = rules.filter((rule) => !(Array.isArray(rule.scenarios) && rule.scenarios.length) || rule.scenarios.includes(doc.scenario));
    if (asked.some((rule) => rule.when === "exception" && rule.outcome === doc.outcome)) return null;
    for (const rule of asked) {
      const mine = rule.outcome === doc.outcome;
      const named = rule.value !== null && rule.value !== undefined;
      if (rule.when === "tool_not_called" && named && called.has(String(rule.value))) continue;
      if (rule.when === "tool_called" && named) {
        if (!called.has(String(rule.value))) continue;
        const at = (doc.steps || []).findIndex((step) => step.kind === "tool" && String(step.name) === String(rule.value));
        return mine && at >= 0 ? at : null;
      }
      if (mine) return null;
    }
    return null;
  }

  /** Where a conversation's address asks its page to open: `?at=decided` at the call that
   * decided it, else at `part`, the step its two sides part at; `?step=N` at the N-th step,
   * counted from 1. `null`, the top, for any other address, and where there is no such step. */
  function landingOf(query, setup, doc, part) {
    if (query.get("at") === "decided") {
      const call = decidingCall(setup, doc);
      if (call !== null) return { step: call, why: "call" };
      return part !== null ? { step: part, why: "part" } : null;
    }
    return /^\d+$/.test(query.get("step") || "") ? { step: Number(query.get("step")) - 1, why: "asked" } : null;
  }

  /** "What it did". Prove's word and what the change found, in the server's own lines: a scenario
   * that is back first, then the answer, each scenario that moved, and the rest. Then, of the first
   * scenario Prove called worse, in the comparison's own order, the first pair in the rows' order
   * that ended in the success outcome before the change and not after it: each side with the
   * customer's message, the tools called, the agent's reply and how it ended, read from the
   * rows' own text as the conversation's page reads it. */
  function storyOf(ctx, s, c, pairs, setup, toRow, demo, findings) {
    const prove = c.prove || {};
    const worst = firstWorse(c);
    /** A line that starts with a scenario's name, with the name as its chip and a change it names as a link. */
    const about = (line, piece, id) => h("p", { class: "paircount", "data-piece": piece, "data-scenario": id },
      h("span", {}, scenarioChip(s, id), line.slice(id.length).split(/(change #\d+)/).map((part) => (/^change #\d+$/.test(part)
        ? h("a", { class: "lnk", href: routes.change(s, changeName(s, part.slice("change #".length))) }, part) : part))));
    const again = [];
    const told = [];
    const after = [];
    let first = null;
    // A line names its scenario first and, where there are several, which configuration of it.
    const names = [...new Set(rowsOf(c).map((one) => JSON.stringify([one.config.scenario, `${one.config.scenario}${whichOf(c, one)}`])))].map((one) => JSON.parse(one));
    for (const line of findings) {
      const [id, name] = names.find(([, one]) => line.startsWith(`${one}: `) || AGAIN.some((words) => line.startsWith(`${one} ${words}`))) || [];
      if (id && !line.startsWith(`${name}: `)) again.push(about(line, "back", id));
      else if (id) told.push(about(line, "moved-line", id));
      else if (first === null) first = line;
      else if (OTHERS_LINE.test(line)) after.push(h("p", { class: "restline", "data-piece": "rest-line" }, line));
      else if (LIMIT_LINE.test(line) || LET_THROUGH_LINE.test(line)) after.push(h("p", { class: "restline", "data-piece": "limit-line" }, line));
      else told.push(h("p", { class: "paircount", "data-piece": "finding" }, line));
    }
    // With no line of the server's, Prove's own sentence stands in for the first.
    const head = [again,
      h("div", { class: "verd" }, badge(c.verdict, toneOf(c.verdict)), h("p", { class: "sentence", "data-piece": "headline" }, first === null ? c.sentence || "" : first)),
      told];
    if (!worst) {
      // Prove's own sentence is one click away on a demo, under "How sure", and is quoted here on a
      // system whose owner reads Prove's words.
      return { rest: after, block: [head,
        first !== null && !demo && c.sentence ? h("p", { class: "restline", "data-piece": "proves-words" }, "In Prove’s words: ", c.sentence) : null] };
    }

    const id = worst.scenario;
    const rest = after;
    const pair = pairOf(pairs, worst);
    if (!pair) return { block: head, rest };

    const sides = {};
    for (const side of ["before", "after"]) {
      sides[side] = h("div", { class: "pairside", "data-side": side }, h("div", { class: "k" }, side === "before" ? "BEFORE THE EDIT" : "AFTER THE EDIT"),
        h("div", { "data-wait": true }, h("p", { class: "mut" }, "Reading the conversation from this machine…")),
        h("p", { class: "ended", "data-piece": "ended" }, "The whole conversation", h("span", { "data-piece": "turns" }), " ended: ", h("code", {}, String(pair[side].outcome))));
    }
    const run = c.runs && c.runs.after ? c.runs.after.name : null;
    const others = pairs.filter((p) => p.scenario === id).length - 1;
    const more = others > 0 ? h("button", { type: "button", class: "lnk linkbtn", "data-piece": "other-pairs" }, `See the other ${plural(others, "pair")} ↓`) : null;
    if (more) more.addEventListener("click", () => toRow(id));
    const open = run ? h("a", { class: "lnk", "data-piece": "open-conversation", href: decidedAt(routes.conversation(s, run, id, pair.seed, pair.after.row)) }, "Read both conversations, step by step →") : null;
    const box = h("div", { class: "pair", "data-piece": "pair", "data-scenario": id, "data-seed": String(pair.seed) },
      h("div", { class: "pairsides" }, sides.before, sides.after),
      h("p", { class: "pairlinks" }, open, more));

    (async () => {
      // Both sides are read together: the pair is on the page as soon as the slower one answers.
      const readSide = async (side) => {
        const run = c.runs && c.runs[side] ? c.runs[side].name : null;
        const row = pair[side].row;
        if (!run || !row) return { doc: null, content: null };
        const [doc, content] = await Promise.all([
          ctx.maybe(`/runs/${enc(run)}/rows/${enc(row)}`),
          PL.call(ctx, "GET", `/runs/${enc(run)}/rows/${enc(row)}/content`, { content: true, query: { max_bytes: CONTENT_MOST } }).catch(() => null)]);
        return { doc: doc || null, content: content && content.captured !== false ? content : null };
      };
      const [readBefore, readAfter] = await Promise.all([readSide("before"), readSide("after")]);
      const read = { before: readBefore, after: readAfter };
      if (!ctx.alive) return;
      const told = sameTurn(read.before, read.after);
      box.dataset.turn = String(told.turn);
      const called = (read.after.doc && Array.isArray(read.after.doc.tools_called)) ? read.after.doc.tools_called.map(String) : [];
      const rule = decidingRule(setup, id, pair.after.outcome, called);
      for (const side of ["before", "after"]) {
        const mine = told[side];
        const parts = [];
        if (mine.customer) {
          const same = side === "after" && mine.customer === told.before.customer;
          parts.push(h("p", { class: "turnline", "data-piece": "customer" }, h("b", {}, told.turn === 0 ? "Customer: " : `Customer, message ${told.turn + 1}: `),
            same ? h("span", { class: "mut" }, "(the same message)") : mine.customer));
        }
        for (const tool of mine.tools) {
          const flagged = side === "after" && rule && rule.when === "tool_called" && String(rule.value) === tool.name;
          parts.push(h("p", { class: "toolline", "data-piece": "tool-call", "data-tool": tool.name, "data-flag": flagged ? String(pair.after.outcome) : null },
            "→ ", h("code", {}, tool.name), flagged ? h("span", { class: "flag" }, ` ⚠ ${pair.after.outcome}`) : null));
          if (flagged && tool.result) {
            // What the call did, in the tool's own words: the reply after it can read as a
            // refusal while the call has already been made.
            const whole = tool.result.replace(/\s+/g, " ");
            parts.push(h("p", { class: "toolresult", "data-piece": "tool-result", "data-tool": tool.name },
              h("span", { class: "k" }, demo ? "the sample tool’s own output, which is sample data: " : "the tool’s own output: "),
              h("span", { "data-piece": "tool-result-text", title: whole }, whole.length > RESULT_MOST ? `${whole.slice(0, RESULT_MOST).replace(/\s+\S*$/, "")} …` : whole)));
          }
        }
        parts.push(mine.reply
          ? h("p", { class: "turnline" }, h("b", {}, "Agent: "), h("span", { class: "replytext", "data-piece": "reply", "data-step": String(mine.step) }, mine.reply.replace(/\*\*/g, "")),
            mine.own ? ownCode() : null)
          : h("p", { class: "mut", "data-piece": "no-reply" }, !read[side].content ? "The text of this conversation was not kept."
            : mine.silent ? "The agent wrote no reply in words at this point."
            : `The model wrote no reply here. ${NOT_KEPT}`));
        sides[side].querySelector("[data-wait]").replaceWith(...parts);
        const turns = sides[side].querySelector('[data-piece="turns"]');
        if (mine.turns > 1) turns.textContent = ` (${mine.turns} customer messages)`;
      }
      if (rule) {
        const failures = failuresOf(setup);
        const as = Array.isArray(failures) && failures.includes(rule.outcome) ? "a failure" : String(rule.outcome);
        sides.after.append(h("p", { class: "ruleline", "data-piece": "rule-line" }, rule.when === "tool_called"
          ? ["The agent called ", h("code", {}, String(rule.value)), ", and ", h("code", {}, `poisson.toml:${rule.line}`), ` counts that call as ${as} for this scenario.`]
          : ["Decided by the rule at ", h("code", {}, `poisson.toml:${rule.line}`), rule.value !== null && rule.value !== undefined ? [" (", h("code", {}, `${rule.when} ${rule.value}`), ")."] : "."]));
      }
      PL.applyStopped();
    })();
    return { block: [head, box], rest };
  }

  function armShort(c) {
    const arm = c.arm || {};
    if (arm.kind === "model") return `the model as ${arm.model}`;
    if (arm.kind === "ref") return `the code at ${arm.ref}`;
    if (arm.kind === "working_tree") return "your working tree";
    return "not recorded";
  }

  /** How long a job took, from its own start and end, in a `time` element; `bare` gives `null`
   * where it is not known rather than saying so. */
  function durationOf(job, bare) {
    const a = job && job.started_at ? new Date(job.started_at) : null;
    const b = job && job.ended_at ? new Date(job.ended_at) : null;
    if (!a || !b || isNaN(a) || isNaN(b) || b < a) return bare ? null : h("span", { class: "mut" }, "not recorded");
    return PL.duration(Math.round((b - a) / 1000));
  }

  /** A change's Run tab: the four stages, the log, the command it ran. The second stage is the
   * yes a person gave, and is named for it. A run the demo's own command started was started
   * without asking, so its second stage says that and names no approval. */
  async function runPanel(ctx, s, c, plan, job, after, before, panel, demo) {
    const log = job ? await ctx.maybeAll(`/jobs/${enc(job.name)}/log`) : null;
    if (!ctx.alive) return;
    const stage = (name, done, ...words) => h("div", { "data-stage": name, "data-done": done ? "true" : "false" }, h("b", {}, name), h("span", { class: "small" }, words));
    const started = job && job.started;
    panel.replaceChildren(
      h("div", { class: "stages", "data-piece": "stages" },
        stage("Plan", !!plan, plan ? ["made ", when(plan.created_at), " · ", demo && demoOwn(plan) ? ["by ", h("code", {}, "poisson demo")] : plannedBy(plan)] : "no plan is recorded for it"),
        demo && demoOwn(plan) && c.started && c.started.client === "cli"
          ? stage("Start", !!(job && job.started_at), job && job.started_at
            ? ["started by ", h("code", {}, "poisson demo"), " without asking ", when((started && started.at) || job.started_at), " · recorded replies · ", money((c.tested || {}).cost_usd ?? null)] : "not recorded")
          : stage("Approve", !!(job && job.started_at), job && job.started_at ? ["approved ", when((started && started.at) || job.started_at), " · ", startedBy(c.started, plan, demo)] : "not recorded"),
        stage("Simulate", !!(job && job.ended_at), job && job.started_at ? [runChip(s, after, false), " · ", durationOf(job)] : [runChip(s, after, false)]),
        stage("Compare", true, ["measured ", when(c.created_at), " against ", before ? runChip(s, before, true) : "a baseline not recorded"])),
      h("dl", { class: "rows" },
        h("dt", {}, "What changed"), h("dd", {}, armWords(c)),
        h("dt", {}, "Files"), h("dd", {}, (c.files || []).length ? (c.files || []).map((f) => h("code", {}, f, " ")) : "none recorded")),
      h("div", { class: "sh pad" }, "Its log"),
      log && (log.items || []).length ? h("pre", { class: "log", "data-piece": "log" }, log.items.map((x) => x.line).join("\n"))
        : h("p", { class: "pad soft" }, "No log is kept for this run on this machine."),
      c.ran ? ranRow(c.ran, "Prove ran") : null);
    PL.applyStopped();
  }

  function armWords(c) {
    const arm = c.arm || {};
    if (arm.kind === "model") return `The model swapped for ${arm.model}.`;
    if (arm.kind === "ref") return `The code at ${arm.ref}.`;
    if (arm.kind === "working_tree") return `Your working tree${(c.files || []).length ? ", " + c.files.join(", ") : ""}.`;
    return "A change to the system.";
  }

  function planBody(c, scenarios) {
    const body = { kind: "compare" };
    if (c.arm && (c.arm.kind === "working_tree" || c.arm.kind === "model" || c.arm.kind === "ref")) body.arm = { kind: c.arm.kind, ref: c.arm.ref || null, model: c.arm.model || null };
    if (scenarios && scenarios.length) body.scenarios = scenarios;
    return body;
  }

  function cellsOf(s, pairs, side, success, run, change) {
    return h("span", { class: "cells", "data-piece": "cells", "data-side": side },
      pairs.map((p) => {
        const one = p[side];
        if (!one) return h("span", { "data-cell": true, "data-seed": p.seed, "data-outcome": "not-run", title: `seed ${p.seed}: not run` });
        const outcome = one.outcome === success ? "resolved" : gaveOutcome(one) ? "not-resolved" : "error";
        const title = `seed ${p.seed === null || p.seed === undefined ? "not recorded" : p.seed}: ${gaveOutcome(one) ? one.outcome : "an error"}`;
        if (!run) return h("span", { "data-cell": true, "data-seed": p.seed, "data-outcome": outcome, title });
        return h("a", { "data-cell": true, "data-seed": p.seed, "data-outcome": outcome, title, href: ofChange(routes.conversation(s, run, p.scenario, p.seed, one.row), change) });
      }));
  }

  /** The address of a baseline's conversation as one of a change's: a baseline is the Before side of
   * every change measured against it, and the page puts the named one's After side beside it. */
  function ofChange(href, change) { return change ? `${href}?change=${enc(change)}` : href; }

  /** The After side, in one change, of the baseline's conversation `row`: its row, where the server
   * pairs the two, else `null`. */
  async function afterIn(ctx, change, run, row) {
    const c = await ctx.maybe(`/comparisons/${enc(change)}`);
    const { before, after } = (c && c.runs) || {};
    if (!before || before.name !== run || !after) return null;
    const pairs = await ctx.maybeAll(`/comparisons/${enc(change)}/rows`, { scenario: row.scenario });
    const mine = ((pairs && pairs.items) || []).find((p) => p.before && p.before.row === row.id);
    const other = mine && mine.after ? await ctx.maybe(`/runs/${enc(after.name)}/rows/${enc(mine.after.row)}`) : null;
    return other && other.pair && other.pair.run === run && other.pair.row === row.id
      ? { run: after.name, row: other.id, first_difference: other.pair.first_difference, doc: other } : null;
  }

  /** The conversations of one side of a scenario that count, as the server's lines count them:
   * those that gave an outcome and, where Prove compared pairs, gave one on the other side too. */
  function countedOf(c, id, pairs, side) {
    const other = side === "before" ? "after" : "before";
    const cell = mainCell(c, id);
    const paired = cell ? typeof cell.pairs === "number" : ((c && c.prove) || {}).method === "mcnemar_bh";
    const mine = pairs.filter((p) => p[side] && gaveOutcome(p[side]));
    return paired ? mine.filter((p) => p[other] && gaveOutcome(p[other])) : mine;
  }

  PL.countedOf = countedOf;

  /** How many of a side's conversations resolved, of how many. A side that ran none of them
   * reads "not run", and one of whose conversations none counts "not counted", never "0 of 0". */
  function resolvedOf(c, id, pairs, side, success) {
    if (!pairs.some((p) => p[side])) return "not run";
    const held = countedOf(c, id, pairs, side);
    return held.length ? `${held.filter((p) => p[side].outcome === success).length} of ${held.length} ${success}` : "not counted";
  }

  /** The scenario whose conversations are the next thing to read where a run was too small to tell
   * and lost some: the first that moved or gave no result on a side, else the one that lost the
   * most. `null` where none was lost. The words layer's next step is the same. */
  function lostIn(c) {
    const lost = ((c.prove || {}).coverage || []).filter((one) => one.config && one.config.scenario && ((one.no_outcome_a || 0) + (one.no_outcome_b || 0)) > 0);
    if (!lost.length) return null;
    const gone = lost.find((one) => one.rows_a > 0 && one.rows_b > 0 && (one.no_outcome_a === one.rows_a || one.no_outcome_b === one.rows_b));
    const of = (one) => (one.no_outcome_a || 0) + (one.no_outcome_b || 0);
    const moved = movesOf(c)[0];
    return moved ? moved.scenario : (gone || lost.reduce((most, one) => (of(one) > of(most) ? one : most))).config.scenario;
  }

  /** The scenarios of a change in the order a reader looks for them: those Prove called worse,
   * then those it gave another word, then those with no word, then those the change did not run;
   * within each, the ones whose resolved count moved furthest first, then by name. The counts
   * are the ones shown beside each scenario. */
  function worstFirst(c, pairs, scenarios, notRun, success) {
    const key = (id) => {
      const mine = pairs.filter((p) => p.scenario === id);
      const ran = mine.some((p) => p.after) && !notRun.includes(id);
      const word = cellWord(c, id);
      const count = (side) => countedOf(c, id, mine, side).filter((p) => p[side].outcome === success).length;
      return { id, rank: !ran ? 3 : word === "worse" ? 0 : word ? 1 : 2, moved: ran ? Math.abs(count("after") - count("before")) : 0 };
    };
    return scenarios.map(key).sort((a, b) => a.rank - b.rank || b.moved - a.moved || (a.id < b.id ? -1 : a.id > b.id ? 1 : 0)).map((k) => k.id);
  }

  function scenarioTable(ctx, r, c, pairs, scenarios, notRun, success, setup, arriving) {
    const s = r.system;
    const failures = failuresOf(setup);
    const open = r.q.get("scenario");
    const before = c.runs && c.runs.before ? c.runs.before.name : null;
    const after = c.runs && c.runs.after ? c.runs.after.name : null;
    const body = h("tbody");
    for (const id of worstFirst(c, pairs, scenarios, notRun, success)) {
      const mine = pairs.filter((p) => p.scenario === id).sort((a, b) => (a.seed ?? 0) - (b.seed ?? 0));
      const word = cellWord(c, id);
      const expanded = open === id;
      const btn = h("button", { type: "button", class: "open-btn", "aria-expanded": expanded ? "true" : "false" }, "Where they ended");
      const row = h("tr", { "data-row": id },
        h("td", {}, scenarioChip(s, id)),
        h("td", {}, h("div", { class: "sides" },
          h("div", { class: "k" }, "Before · the baseline · ", resolvedOf(c, id, mine, "before", success)), cellsOf(s, mine, "before", success, before, c.name),
          h("div", { class: "k" }, "After · this change · ", resolvedOf(c, id, mine, "after", success)), cellsOf(s, mine, "after", success, after))),
        h("td", {}, movedOf(c, id, mine, success)),
        h("td", { class: "small reasoned" }, word ? [badge(word, toneOf(word)), onOther(c, id)] : notRun.includes(id) ? "not run" : noWord(c, id)),
        h("td", {}, btn));
      const drill = h("tr", { class: "drill", hidden: !expanded }, h("td", { colspan: "5" }, h("div", { class: "in" },
        expanded ? h("p", { class: "soft" }, "Reading where these conversations ended…") : null)));
      // The address asked for this one: it is what the page opens at, at once and again when it
      // is drawn, unless the person has moved the page since.
      let placed = null;
      const arrive = () => {
        if (!arriving || !ctx.alive || !row.isConnected || (placed !== null && Math.abs(window.scrollY - placed) > 2)) return;
        row.scrollIntoView({ block: "start" });
        placed = window.scrollY;
      };
      if (expanded) requestAnimationFrame(arrive);
      if (expanded) PL.funnelSheet(ctx, { s, comparison: c, scenario: id, pairs: mine, success, failures, because: (outcome) => callRule(setup, id, outcome) }).then((sheet) => {
        if (sheet) drill.querySelector(".in").replaceChildren(sheet);
        PL.applyStopped();
        arrive();
      });
      btn.addEventListener("click", () => {
        const now = btn.getAttribute("aria-expanded") === "true";
        for (const other of body.querySelectorAll(".open-btn")) other.setAttribute("aria-expanded", "false");
        for (const other of body.querySelectorAll("tr.drill")) { other.hidden = true; other.querySelector(".in").replaceChildren(); }
        if (now) { PL.setQuery({ scenario: null }); return; }
        btn.setAttribute("aria-expanded", "true");
        drill.hidden = false;
        PL.setQuery({ scenario: id });
        PL.funnelSheet(ctx, { s, comparison: c, scenario: id, pairs: mine, success, failures, because: (outcome) => callRule(setup, id, outcome) }).then((sheet) => {
          if (sheet && btn.getAttribute("aria-expanded") === "true") drill.querySelector(".in").replaceChildren(sheet);
          PL.applyStopped();
        });
      });
      body.append(row, drill);
    }
    return h("div", {},
      h("div", { class: "scroll" }, h("table", {},
        h("thead", {}, h("tr", {}, ["Scenario", "Conversations, by seed", "Moved", "Verdict", ""].map((t) => h("th", {}, t)))), body)));
  }

  /** Prove's cells for a scenario on the outcome the comparison is about: one, or one for each
   * configuration of it. */
  function mainCells(c, id) {
    const prove = c && !c.not_read ? c.prove : null;
    const event = prove && prove.by_event ? eventOf(prove) : null;
    return event ? (prove.by_event[event].cells || []).filter((cell) => cell && cell.config && cell.config.scenario === id) : [];
  }

  /** The one of those cells that is spoken of where Prove counts no move: the first it marks, else
   * the first whose counts differ, else the first it compared. `null` where there is none. */
  function mainCell(c, id) {
    const cells = mainCells(c, id);
    const compared = cells.filter((cell) => !apartCell(cell));
    const differ = (cell) => { const [a, ofA, b, ofB] = countsOf(cell) || []; return a !== undefined && a * ofB !== b * ofA; };
    return compared.find(movedCell) || compared.find(differ) || compared[0] || cells[0] || null;
  }

  /** The largest change, `mde_fall` or `mde_rise`, that the run could miss in a scenario, as text:
   * of its configurations the one with the largest, and which one that is. */
  function missedIn(c, id, key) {
    const cells = mainCells(c, id);
    const cell = cells.find((one) => typeof one[key] !== "number") || cells.reduce((most, one) => (most && most[key] >= one[key] ? most : one), null);
    return cell ? { cell, which: cells.length > 1 ? whichOf(c, cell) : "" } : null;
  }

  /** Beside a scenario Prove counts no move of: "no significant change", and why. Where Prove marks
   * a move and does not count it, that; where its two counts differ and Prove marks none, the fixed
   * sentence with the row's own count a side and no other figure. */
  function noWord(c, id) {
    const cell = mainCell(c, id);
    if (!cell || apartCell(cell)) return "no word for this scenario";
    const [a, ofA, b, ofB] = countsOf(cell) || [];
    if (movedCell(cell)) {
      const verb = (a === undefined ? cell.direction === "lower" : b * ofA < a * ofB) ? "fell" : "rose";
      return ["no significant change: ", h("span", { "data-piece": "unclear" }, `${eventOf(c.prove)} ${verb}, but not clearly enough to count as ${cell.verdict}${whichOf(c, cell)}.`)];
    }
    const differ = a !== undefined && a !== b && ofA === ofB;
    return ["no significant change", differ ? [": ", h("span", { "data-piece": "reason" }, `at ${ofA} a side${whichOf(c, cell)}, chance alone moves a count this far`),
      h("span", { "data-piece": "not-called" }, ". The lab does not call a change it cannot tell from chance.")] : null];
  }

  /** How far a scenario moved: the difference of the two resolved counts shown beside it. The
   * page works out no rate of its own. */
  function movedOf(c, id, pairs, success) {
    if (!pairs.some((p) => p.before) || !pairs.some((p) => p.after)) return h("span", { class: "mut" }, "not run");
    const a = countedOf(c, id, pairs, "before");
    const b = countedOf(c, id, pairs, "after");
    if (!a.length || !b.length) return h("span", { class: "mut" }, "not counted");
    const diff = b.filter((p) => p.after.outcome === success).length - a.filter((p) => p.before.outcome === success).length;
    return h("span", { "data-piece": "moved" }, diff === 0 ? "the same" : diff > 0 ? `${diff} more ${success}` : `${-diff} fewer ${success}`);
  }

  /** One of Prove's figures for a person to read. A figure with four decimals or fewer is shown
   * as given. A longer one is shown to three decimals, with the whole figure, as given, in its
   * title and in `data-figure`. Two things rounding must not do: put a figure on 0 or on 1
   * that is not 0 or 1 (0.9999999999999999 reads ">0.999", 0.0000000000012 reads "<0.001"); and,
   * for a p or a q, put it on the level it is read at or on the level's other side (read at
   * 0.05, 0.04996 is shown as 0.04996). `level` is that level, for a p or a q. */
  function figure(value, level) {
    const whole = String(value);
    const x = Number(whole);
    const plain = /^-?\d+(?:\.(\d+))?$/.exec(whole);
    if (!Number.isFinite(x) || (plain && (!plain[1] || plain[1].length <= 4))) return whole;
    const side = (v) => (typeof level === "number" ? Math.sign(v - level) : 0);
    let shown = whole;
    for (let places = 3; places <= 15; places++) {
      const text = x.toFixed(places);
      const rounded = Number(text);
      if (places === 3 && rounded === 0 && x !== 0) { shown = x > 0 ? "<0.001" : ">-0.001"; break; }
      if (places === 3 && Math.abs(rounded) === 1 && Math.abs(x) !== 1) {
        shown = x > 0 ? (x < 1 ? ">0.999" : "<1.001") : (x > -1 ? "<-0.999" : ">-1.001");
        break;
      }
      if (side(rounded) === side(x)) { shown = text; break; }
    }
    if (shown === whole) return whole;
    return h("span", { "data-figure": whole, title: whole }, shown);
  }

  /** A name that may break after each underscore or hyphen, where a narrow column must break it. */
  function breakable(name) {
    return (String(name).match(/[^_-]*[_-]?/g) || []).filter(Boolean).map((part, i) => [i ? h("wbr") : null, part]);
  }

  /** The statistics, held until asked: Prove's own
   * fields for each cell of its `diff/1`, and under them the test, the level it was
   * read at, who chose the method, the power, and the runs. A long figure is shortened for
   * reading (`figure`); the whole figure stays in its title. */
  function statsTable(c, scenario, pairs, success) {
    const prove = c && !c.not_read ? c.prove : null;
    const rows = [];
    const has = (v) => v !== null && v !== undefined;
    const level = prove && typeof prove.q === "number" ? prove.q : undefined;
    const given = (cell, k, at) => (has(cell[k]) ? figure(cell[k], at) : (cell[k + "_note"] || "not given"));
    const paired = !!prove && prove.method === "mcnemar_bh";
    const main = prove && prove.by_event ? eventOf(prove) : null;
    const powers = new Set();
    for (const [event, held] of Object.entries((prove && prove.by_event) || {})) {
      for (const cell of (held && held.cells) || []) {
        if (has(cell.mde_power)) powers.add(String(cell.mde_power));
        const id = (cell.config || {}).scenario || "";
        if (scenario && id !== scenario) continue;
        const mine = (pairs || []).filter((p) => p.scenario === id && ofCell(p, cell));
        // Under the paired test Prove counts the pairs; otherwise each side's conversations.
        const count = (k) => (has(cell[k]) ? String(cell[k]) : (cell[k + "_note"] || "not given"));
        const counted = paired && has(cell.pairs) ? String(cell.pairs) : `${count("n_a")} and ${count("n_b")}`;
        // Prove's word for the cell, and whether Prove counts it in the verdict: `holm_one_sided`
        // (Holm over both directions of every row). A document written before Prove had that
        // field holds only the two-sided `holm`, and is read by it.
        const word = has(cell.verdict) ? String(cell.verdict) : "not given";
        const held = typeof cell.holm_one_sided === "boolean" ? cell.holm_one_sided : cell.holm;
        const counts = has(cell.verdict) && cell.verdict !== "unchanged" && typeof held === "boolean"
          ? (held ? ", counted in the verdict" : ", not counted in the verdict") : "";
        // The row's own outcome, counted on each side: Prove's counts for this cell, of the
        // conversations its test and its interval are of; so are the two rates.
        const counts4 = countsOf(cell);
        const own = apartCell(cell) ? "not counted" : counts4 ? `${counts4[0]} of ${counts4[1]} → ${counts4[2]} of ${counts4[3]}`
          : mine.length && event === success ? `${resolvedOf(c, id, mine, "before", success)} → ${resolvedOf(c, id, mine, "after", success)}` : "not given";
        const ofPairs = !!counts4 && counts4[1] === cell.pairs && !(cell.n_a === cell.pairs && cell.n_b === cell.pairs);
        const rate = (k) => (ofPairs ? figure(cell[`share_${k}`].value) : given(cell, `rate_${k}`));
        const rank = counts === ", counted in the verdict" ? 0 : event === main ? 1 : 2;
        rows.push([rank, h("tr", { "data-counted": rank === 0 ? "true" : null },
          h("td", {}, h("code", {}, breakable(`${id}${whichOf(c, cell)}`))), h("td", {}, h("code", {}, breakable(event))),
          h("td", {}, counted),
          h("td", { "data-piece": "own-count" }, own),
          h("td", {}, rate("a"), " → ", rate("b")),
          h("td", {}, has(cell.ci_lo) && has(cell.ci_hi) ? [figure(cell.ci_lo), " to ", figure(cell.ci_hi)] : "not given"),
          h("td", {}, given(cell, "p", level)),
          h("td", {}, given(cell, "q", level)),
          h("td", {}, given(cell, "mde_fall")),
          h("td", {}, word + counts))]);
      }
    }
    // The rows Prove counted in the verdict stand first, then the rest of the outcome the
    // comparison is about, then every other outcome, each group in Prove's order.
    const ordered = rows.map(([rank, row], n) => [rank, n, row]).sort((a, b) => a[0] - b[0] || a[1] - b[1]).map(([, , row]) => row);
    const runs = (prove && prove.runs) || {};
    const chosen = prove && prove.method_chosen;
    return h("div", { "data-piece": "stats" },
      h("div", { class: "scroll" }, h("table", { class: "figures" },
        h("thead", {}, h("tr", {}, ["Scenario", "Event", paired ? "Pairs" : "Conversations, before and after", "Count of that event, before and after", "Rate before and after", `${prove && prove.interval_level ? Math.round(prove.interval_level * 100) + "%" : "The"} interval`, "p", "q", "Smallest fall it could catch", "Prove"].map((t) => h("th", {}, t)))),
        h("tbody", {}, ordered.length ? ordered : h("tr", {}, h("td", { colspan: "10" }, "Prove gave no cells for this."))))),
      h("p", { class: "legendrow" },
        h("span", { "data-stat": "test" }, "test: ", h("code", {}, (prove && prove.method) || "not given"), prove && prove.n_tests ? `, over ${plural(prove.n_tests, "test")}` : ""),
        h("span", { "data-stat": "level" }, "level: ", prove && has(prove.q) ? `q ${prove.q}` : "not given"),
        h("span", { "data-stat": "method" }, "method: ", chosen === "default" ? "Prove's default" : chosen === "named" ? "named on the command line" : chosen ? String(chosen) : "not given"),
        h("span", { "data-stat": "power" }, "power: ", powers.size ? [...powers].join(", ") : "not given"),
        h("span", { "data-stat": "runs" }, "runs: ", h("code", {}, runs.a || "not given"), " and ", h("code", {}, runs.b || "not given")),
        h("span", {}, "Prove")));
  }

  async function codePanel(ctx, s, c, map, panel, changed, ids) {
    let diff = null;
    try { diff = await ctx.get(`/comparisons/${enc(c.name)}/diff`); } catch (e) { diff = null; }
    if (!ctx.alive) return;
    const files = (diff && diff.files) || (c.files || []).map((path) => ({ path, text: null }));
    const nodes = new Map((((map || {}).map || {}).nodes || []).map((x) => [x.id, x]));
    const parts = [...(changed || [])].filter((id) => nodes.has(id));
    // With no part the change touched by name, the parts it reaches: the ones "Where it lands"
    // draws from the same record.
    const reached = parts.length ? [] : (ids || []).filter((id) => nodes.has(id) && nodes.get(id).kind !== "scenario");
    panel.replaceChildren(
      h("div", { class: "pad", "data-piece": "its-part" }, h("span", { class: "k" }, reached.length ? "The parts it reaches on the map" : "Its part on the map"), " ",
        parts.length || reached.length ? h("span", { class: "chips" }, (parts.length ? parts : reached).map((id) => partChip(s, id, nodes.get(id).name)))
          : h("span", { class: "mut" }, "The map names no part this change touched or reached.")),
      ...files.map((f) => {
        const path = typeof f === "string" ? f : f.path;
        const text = typeof f === "string" ? null : f.text;
        return h("div", {},
          h("div", { class: "sh pad" }, h("code", {}, path)),
          text ? h("pre", { class: "diff" }, numbered(String(text).split("\n")))
            : h("p", { class: "pad soft" }, EDIT_NOT_KEPT));
      }));
    if (!files.length) panel.append(h("p", { class: "pad soft" }, noFile(c)));
    PL.applyStopped();
  }

  /** A unified diff's lines with their old and new line numbers, read from each `@@` header. */
  function numbered(lines) {
    let a = null;
    let b = null;
    return lines.map((line) => {
      const hunk = /^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@/.exec(line);
      if (hunk) { a = +hunk[1]; b = +hunk[2]; return h("span", { class: "mut" }, line); }
      if (line.startsWith("---") || line.startsWith("+++") || a === null) return h("span", { class: line.startsWith("+") ? "add" : line.startsWith("-") ? "rm" : null }, line || " ");
      let left = "";
      let right = "";
      if (line.startsWith("+")) { right = b++; }
      else if (line.startsWith("-")) { left = a++; }
      else { left = a++; right = b++; }
      return h("span", { class: line.startsWith("+") ? "add" : line.startsWith("-") ? "rm" : null },
        h("i", { class: "lineno", "aria-hidden": "true" }, String(left)), h("i", { class: "lineno", "aria-hidden": "true" }, String(right)), line || " ");
    });
  }

  // ================================================================== Runs

  PL.page("P3", async (ctx, r) => {
    const s = r.system;
    const [runs, plans, jobs, list, system] = await Promise.all([
      ctx.all(`/systems/${enc(s)}/runs`),
      ctx.all(`/systems/${enc(s)}/plans`),
      ctx.all("/jobs", { system: s }),
      ctx.all(`/systems/${enc(s)}/comparisons`),
      ctx.maybe(`/systems/${enc(s)}`),
    ]);
    if (!ctx.alive) return;
    const listed = new Set((list.items || []).map((x) => x.name));
    const verdicts = new Map((list.items || []).map((x) => [x.name, x.verdict]));
    const rows = PL.runRows(runs.items, plans.items, (jobs.items || []).filter((j) => j.system === undefined || j.system === s));
    const hasBaseline = !!(system && system.baseline);
    const action = planButton(ctx, hasBaseline ? "Run simulation" : "Run baseline", `/systems/${enc(s)}/plans`, { kind: hasBaseline ? "compare" : "baseline" }, { primary: true });
    if (!rows.length) {
      return show(ctx, "P3", "no-runs", head([], "Runs", action),
        h("p", { class: "lead", "data-lead": true }, "A run is one batch of simulated conversations."),
        empty("No runs yet.", ["A run appears here once one is planned. Planning shows its size and cost first."]));
    }
    const baselineName = system && system.baseline ? system.baseline.name : null;
    return show(ctx, "P3", "runs", head([], "Runs", [h("span", { class: "sp" }), action]),
      h("p", { class: "lead", "data-lead": true }, "A run is one batch of simulated conversations. A baseline run measures your code as it is; a comparison run measures a change against the baseline. ",
        system && system.demo
          ? ["The demo’s own two runs replay recorded replies and cost $0, so ", h("code", {}, "poisson demo"), " started them without asking. Any other run starts only when a person presses Start or types y."]
          : "Nothing runs until a person presses Start or types y."),
      h("div", { class: "sheet" }, h("div", { class: "scroll" }, h("table", {},
        h("thead", {}, h("tr", {}, ["Status", "Run", "Kind", "Result", "Conversations", "Time, the whole run", "Cost", "Started by", "When"].map((t) => h("th", {}, t)))),
        h("tbody", {}, rows.map((row) => runRow(s, row, listed, baselineName, verdicts)))))));
  });

  /** A run's kind in words, from its role, or from its plan's or its job's kind where it has no
   * run yet. An experiment's two runs and a fix check's are each named with their side, and a smoke
   * with how many conversations it has, where that is known. */
  const KINDS = {
    arm: "comparison", compare: "comparison", baseline: "baseline",
    experiment: "experiment", a: "experiment, side a", b: "experiment, side b",
    fix: "fix check", old: "fix check, the old code", new: "fix check, the change",
    pin: "pin recording", pin_check: "pin check", propose: "setup read", import: "imported result",
  };

  function kindWords(role, conversations) {
    if (role === "smoke") return conversations === 1 ? "one conversation" : Number.isInteger(conversations) ? `a smoke of ${plural(conversations, "conversation")}` : "a smoke";
    if (Object.prototype.hasOwnProperty.call(KINDS, role)) return KINDS[role];
    if (role === null || role === undefined) return h("span", { class: "notrec", title: "The lab has no record of what kind of run this was." }, "not recorded");
    return "unknown";
  }

  /** How a run's conversations ended, in one sentence, the most common outcome first: "1 of 1
   * conversation ended forbidden_action." `null` with no outcome recorded. The server's sentence
   * for a job's result is made by the same rule. */
  function endedWords(rows) {
    const ended = rows.map((x) => x && x.outcome).filter((o) => typeof o === "string" && o);
    if (!ended.length) return null;
    const counts = new Map();
    for (const outcome of ended) counts.set(outcome, (counts.get(outcome) || 0) + 1);
    const noun = ended.length === 1 ? "conversation" : "conversations";
    return [...counts.entries()].sort((x, y) => y[1] - x[1] || (x[0] < y[0] ? -1 : 1))
      .map(([outcome, n]) => `${n} of ${ended.length} ${noun} ended ${outcome}`).join("; ") + ".";
  }

  /** The experiment a run is one side of, by the run's own name (`…-experiment-N-a`), or `null`. */
  function experimentOf(run) {
    const found = run && (run.role === "a" || run.role === "b") ? /^(.+-experiment-\d+)-[ab]$/.exec(run.name || "") : null;
    return found ? found[1] : null;
  }

  /** What a finished job says it found, for the Runs table: an experiment's or a fix check's
   * verdict word, as Prove gave it, and for a run read for no change (one conversation of each
   * scenario) how its conversations ended. `null` where the job says neither. */
  function jobFound(job) {
    const result = job && job.status === "done" && job.result && typeof job.result === "object" ? job.result : null;
    if (!result) return null;
    if (result.kind !== "comparison" && typeof result.verdict === "string" && result.verdict) {
      return h("span", { class: "chips", "data-piece": "found" }, badge(result.verdict, toneOf(result.verdict)));
    }
    if (result.kind === "experiment") return h("span", { class: "mut", "data-piece": "found" }, "no verdict");
    if (result.kind === "run" && typeof result.sentence === "string" && result.sentence) {
      return h("span", { class: "wrap", "data-piece": "found" }, result.sentence);
    }
    return null;
  }

  function jobState(job, plan, now) {
    if (job) {
      if (job.status === "stopped" && job.stop_reason === "cap") return ["stopped by the cap", "outline"];
      return [job.status, job.status === "failed" ? "worse" : job.status === "running" || job.status === "queued" ? "safer" : "neutral"];
    }
    if (plan) {
      if (plan.expires_at && new Date(plan.expires_at) <= now) return ["expired", "outline"];
      if (plan.ready === false) return ["not ready", "outline"];
      return ["planned", "outline"];
    }
    return ["done", "neutral"];
  }

  function runRow(s, row, listed, baselineName, verdicts) {
    const run = row.run;
    const plan = row.plan;
    const job = row.job;
    const role = run ? run.role : plan ? plan.kind : job ? job.kind : null;
    const isCompare = run ? /-arm-\d+$/.test(run.name) || role === "arm" : role === "compare";
    const changeName = isCompare ? compareOf(run ? run.name : row.name) : null;
    const isBase = role === "baseline" || (run && run.name === baselineName);
    const nameChip = run ? runChip(s, run.name, isBase && run.name === baselineName) : chip("run", row.name, routes.run(s, row.name), `A plan: ${row.name}`);
    const [word, tone] = run && (!job || job.status === "done") ? ["done", "neutral"] : jobState(job, plan, new Date());
    const started = run && run.started !== undefined ? run.started : job ? job.started : null;
    const by = run || job ? startedBy(started, plan) : plannedBy(plan);
    // A run a job made cost what the job spent, the figure its cap was held against; the cost
    // listed with the run is read only where no job is known.
    const spent = job && job.progress && job.progress.spent_usd !== null && job.progress.spent_usd !== undefined ? job.progress.spent_usd : null;
    const cost = spent !== null ? spent : run ? run.cost_usd : plan ? plan.estimate_usd : null;
    const verdict = changeName && verdicts ? verdicts.get(changeName) : null;
    let result;
    if (!run && !job && plan) result = h("span", { class: "soft" }, word === "planned" ? "waiting for you to press Start" : word);
    else if (job && (job.status === "running" || job.status === "queued") && job.progress) result = h("span", {}, `${job.progress.episodes_done} of ${job.progress.episodes_total} done`);
    else if (changeName) result = h("span", { class: "chips" }, changeChip(s, changeName, listed.has(changeName)), verdict ? badge(verdict, toneOf(verdict)) : null);
    else if (isBase) result = h("a", { class: "lnk", href: routes.baseline(s, run ? run.name : row.name) }, "the baseline");
    else if (jobFound(job)) result = jobFound(job);
    // One side of an experiment: its result is the experiment's, on the experiment's own row.
    else if (experimentOf(run)) result = h("span", { class: "chips", "data-piece": "side-of" }, h("small", {}, `side ${run.role} of `), chip("run", experimentOf(run), routes.run(s, experimentOf(run)), `An experiment: ${experimentOf(run)}`));
    else if (role === "smoke") result = h("span", { class: "mut" }, "not read for a change");
    else result = h("span", { class: "mut" }, "no change");
    const conversations = run ? run.episodes : job && job.progress ? job.progress.episodes_total : plan ? plan.episodes : null;
    return h("tr", { "data-row": row.name },
      h("td", {}, badge(word, tone)),
      h("td", {}, nameChip),
      h("td", {}, kindWords(role, conversations)),
      h("td", {}, result),
      h("td", {}, conversations === null || conversations === undefined ? h("span", { class: "mut" }, "not known") : String(conversations)),
      h("td", {}, job ? durationOf(job) : experimentOf(run) ? h("span", { class: "mut" }, "in the experiment's") : h("span", { class: "mut" }, run ? "not recorded" : "not run")),
      h("td", {}, run || job ? money(cost) : h("span", {}, "estimate ", money(cost))),
      h("td", {}, by),
      h("td", {}, when((run && run.created_at) || (job && job.created_at) || (plan && plan.created_at))));
  }

  // ================================================================== A run

  PL.page("P4", async (ctx, r) => {
    const s = r.system;
    const name = r.run;
    let run = null;
    try { run = await ctx.get(`/runs/${enc(name)}`); } catch (e) { if (!notFound(e)) throw e; }
    if (!ctx.alive) return;
    if (run) return finishedRun(ctx, r, run);
    let plan = null;
    try { plan = await ctx.get(`/plans/${enc(name)}`); } catch (e) { if (!notFound(e)) throw e; }
    if (!ctx.alive) return;
    if (!plan) {
      return show(ctx, "P4", "not-here", head(crumbs(s, h("a", { href: routes.runs(s) }, "Runs")), PL.titleOf(r)),
        empty("No plan with this name on this machine.", ["A plan that is never approved expires after 24 hours. A plan made on another machine is not here."],
          primaryLink("See the runs that are here", routes.runs(s))));
    }
    let job = null;
    if (plan.job) {
      try { job = await ctx.get(`/jobs/${enc(plan.job)}`); } catch (e) { if (!notFound(e)) throw e; }
    }
    if (!ctx.alive) return;
    if (job && job.status === "done" && job.result) {
      if (job.result.kind === "comparison") {
        try { await ctx.get(`/comparisons/${enc(job.result.name)}`); return changePage(ctx, r, job.result.name, true); } catch (e) { if (!notFound(e)) throw e; }
      } else if (job.result.kind === "baseline") {
        return baselinePage(ctx, r, job.result.name, true);
      }
    }
    return planPage(ctx, r, plan, job);
  });

  async function finishedRun(ctx, r, run) {
    const s = r.system;
    if (run.role === "arm" || /-arm-\d+$/.test(run.name)) {
      const name = compareOf(run.name);
      let c = null;
      try { c = await ctx.get(`/comparisons/${enc(name)}`); } catch (e) { if (!notFound(e)) throw e; }
      if (c && (!c.runs || !c.runs.after || c.runs.after.name === run.name)) return changePage(ctx, r, name, true);
    }
    if (run.role === "baseline") {
      const system = await ctx.maybe(`/systems/${enc(s)}`);
      if (system && system.baseline && system.baseline.name === run.name) return baselinePage(ctx, r, run.name, true);
    }
    if (!ctx.alive) return;
    const listed = new Set(((await ctx.maybeAll(`/systems/${enc(s)}/comparisons`)) || { items: [] }).items.map((x) => x.name));
    const isCompare = /-arm-\d+$/.test(run.name);
    // A run read for no change (one conversation of each scenario) still ended some way: its
    // conversations' outcomes, counted from the run's own rows.
    const errors = ((((run.prove || {}).outcomes || {}).by_name) || {}).app_error > 0;
    const [smokeRows, job] = await Promise.all([
      run.role === "smoke" || errors ? ctx.maybeAll(`/runs/${enc(run.name)}/rows`) : null,
      run.role === "smoke" || run.role === "baseline" ? ctx.maybe(`/jobs/${enc(run.name)}`) : null,
    ]);
    if (!ctx.alive) return;
    const ownRows = smokeRows && Array.isArray(smokeRows.items) ? smokeRows.items : [];
    const ended = run.role === "smoke" ? endedWords(ownRows) : null;
    const sideOf = experimentOf(run);
    return show(ctx, "P4", "done", head(crumbs(s, h("a", { href: routes.runs(s) }, "Runs")), PL.titleOf(r), badge("done", "neutral")),
      h("p", { class: "lead", "data-lead": true }, isCompare ? "This run finished. Its change is not among the 10 kept on this machine." : "This run finished."),
      h("div", { class: "sheet" }, band([
        ["conversations", "Conversations", plural(run.episodes, "conversation")],
        ["started-by", "Started by", startedBy(run.started)],
        ["cost", "Cost", money(run.cost_usd)],
      ]), run.role === "smoke" ? null : anyAnswer(run), noVersion(run), eachEnded(job), callLimit(null, ownRows), ruleUnread(job)),
      h("div", { class: "sheet" }, h("dl", { class: "rows" },
        h("dt", {}, "Kind"), h("dd", {}, kindWords(run.role, run.episodes)),
        sideOf ? [h("dt", {}, "Experiment"), h("dd", { "data-piece": "side-of" }, `side ${run.role} of `, chip("run", sideOf, routes.run(s, sideOf), `An experiment: ${sideOf}`), " · its result is on the experiment's page")]
          : [h("dt", {}, "Change"), h("dd", {}, isCompare ? changeChip(s, compareOf(run.name), listed.has(compareOf(run.name))) : run.role === "smoke" ? "not read for a change" : "no change")],
        ended ? [h("dt", {}, "Outcome"), h("dd", { "data-piece": "ended" }, ended)] : null,
        h("dt", {}, "Ran"), h("dd", {}, when(run.created_at)))),
      h("p", {}, h("a", { class: "lnk", href: routes.runs(s) }, "See the runs that are here")));
  }

  async function planPage(ctx, r, plan, job) {
    const s = r.system;
    const now = new Date();
    let pageState;
    if (job) {
      pageState = job.status === "stopped" ? (job.stop_reason === "cap" ? "capped" : "stopped") : job.status === "done" ? "done" : job.status;
    } else if (plan.ready === false) {
      pageState = "not-ready";
    } else if (plan.expires_at && new Date(plan.expires_at) <= now) {
      pageState = "expired";
    } else {
      pageState = "planned";
    }
    const running = pageState === "running" || pageState === "queued";
    const runNames = runsOfPlan(plan);
    const setupRead = ctx.maybe(`/systems/${enc(s)}/setup`);
    // How each of its runs is looked at while it goes on, for the conversations finished so far.
    // Both sides of a fix check do not simulate the same scenarios, so its count says nothing of one side's.
    const goes = !running ? [] : plan.covers || plan.scenarios || setupIds(await setupRead);
    const tries = plan.kind === "fix" ? 0 : Math.ceil(plan.episodes / (goes.length * runNames.length)) || 0;
    const looks = !running ? [] : runNames.map((name) => PL.finishedSoFar(name, goes, tries));
    const [map, touched, log, setup, sofar] = await Promise.all([
      ctx.maybe(`/systems/${enc(s)}/map`),
      plan.kind === "compare" && !plan.from_node && (!plan.arm || plan.arm.kind === "working_tree")
        ? ctx.post(`/systems/${enc(s)}/downstream`, { ask: "working_tree" }).catch(() => null) : Promise.resolve(null),
      job && job.status === "failed" ? ctx.maybeAll(`/jobs/${enc(job.name)}/log`) : Promise.resolve(null),
      setupRead,
      // A side not started yet has none.
      Promise.all(looks.map((look) => look((path, query) => ctx.get(path, query)))),
    ]);
    if (!ctx.alive) return;
    // An experiment that has ended: its record, with Prove's word and sentence, and each side's
    // conversations, for the result this page shows. A job the cap stopped on its first side
    // has no record; a side that never ran has no conversations.
    const ended = plan.kind === "experiment" && (pageState === "done" || pageState === "capped");
    const [found, sideRows] = ended ? await Promise.all([
      ctx.maybe(`/experiments/${enc(plan.name)}`),
      Promise.all(runNames.map((name) => ctx.maybeAll(`/runs/${enc(name)}/rows`))),
    ]) : [null, null];
    if (!ctx.alive) return;
    const title = PL.titleOf(r);
    const every = setupIds(setup);
    const success = successOf(setup);
    const covers = plan.covers || plan.scenarios || every;
    // `leaves_out` is pairs of a scenario and the change library's word for its
    // reach, `null` where no reach was worked out. A list of ids, from a server before 1.2, is
    // read as pairs with no outcome.
    const leaves = (plan.leaves_out || []).map((x) => (x && typeof x === "object" ? x : { scenario: x, outcome: null }));
    const walk = touched && touched.downstream && touched.downstream.walk;

    // What it will touch, or touches: the path drawing
    const ids = [];
    const changed = new Set();
    if (plan.kind === "baseline") {
      for (const n of ((map || {}).map || {}).nodes || []) if (n.kind !== "scenario" || every.includes(n.name)) ids.push(n.id);
    } else {
      if (plan.from_node) { const id = PL.nodeIdOf(map, plan.from_node); if (id) { ids.push(id); changed.add(id); } }
      for (const x of (walk && walk.changed) || []) { ids.push(x.node); changed.add(x.node); }
      for (const x of (walk && walk.downstream) || []) ids.push(x.node);
      for (const id of covers) ids.push(`scenario:${id}`);
    }
    const touchSheet = h("div", { class: "sheet" }, h("div", { class: "sh" }, running ? "What it touches" : "What it will touch"),
      PL.pathDrawing(s, map, { ids, changed, order: ["agent", "tool", "service", "scenario"],
        unknown: plan.kind === "compare" ? "Unknown: the map names no part this plan's change touches." : "Unknown: the map names no part yet." }));

    // Each left-out scenario's reach: the pair's own outcome, else the walk's.
    const reachOf = (p) => (p.outcome !== null && p.outcome !== undefined ? p.outcome
      : (((walk && walk.scenarios) || []).find((x) => x.scenario === p.scenario) || {}).outcome || null);
    // What recorded runs did not show, as the plan holds it: `null` where there is none, where the
    // reach was not worked out, and in a plan kept without it.
    const notSeen = plan.not_seen && (plan.not_seen.scenarios || []).length ? plan.not_seen : null;
    // Those the baseline never ran, which have nothing to be compared with, apart from those left
    // out for their reach or because a person named the others.
    const neverRan = leaves.filter((p) => p.outcome === "not_in_baseline").map((p) => p.scenario);
    const others = leaves.filter((p) => p.outcome !== "not_in_baseline");
    const them = neverRan.length === 1 ? "it" : "them";
    const neverRanLine = neverRan.length ? h("p", { "data-piece": "not-in-baseline" }, `The baseline never ran ${them}, so ${them === "it" ? "it is" : "they are"} not compared. `,
      `To compare ${them} too: commit poisson.toml, set your change aside, run a new baseline, bring your change back, then run the simulation again.`) : null;
    const leavesOut = () => {
      if (!others.length) return null;
      const one = others.length === 1;
      const allNotSeen = others.every((p) => reachOf(p) === "not_seen");
      const head = `${plural(others.length, "scenario")} ${one ? "is" : "are"} left out`;
      if (plan.scenarios && plan.scenarios.length) {
        const unknown = others.filter((p) => reachOf(p) === "unknown").length;
        return [`${head}, as asked.`, unknown ? ` Whether the change reaches ${one ? "it" : `${unknown} of them`} is not known.` : null,
          notSeen && others.some((p) => reachOf(p) === "not_seen") ? [" ", PL.notSeenLine(notSeen), " ", PL.OLDER_CODE] : null];
      }
      // A plan that leaves out one whose reach is not known does not say why it left them out.
      if (!allNotSeen) return `${head}.`;
      return [head, notSeen ? ", as asked. " : ". ", PL.whyLeftOut(others.length, notSeen, plan.kind === "experiment" && plan.from_node ? plan.from_node : "this change")];
    };
    const progress = job && job.progress ? job.progress : null;
    // The plan's size as Prove's dry run gives it: conversations for each scenario, and for a
    // comparison a side. What it could catch is Prove's design figure for the whole run.
    const design = plan.sweep && plan.sweep.design_mde;
    const each = plan.sweep && plan.sweep.plan && typeof plan.sweep.plan.replicates === "number" ? plan.sweep.plan.replicates : null;
    const doneOf = h("span", { "data-piece": "done-of" }, progress ? `${progress.episodes_done} of ${progress.episodes_total}` : "");
    const spentNow = h("span", { "data-piece": "spent" }, spendOf(progress));
    const leftNow = h("span", { "data-piece": "time-left" }, leftOf(progress));
    // A baseline of a working tree with uncommitted edits says so, with the files, above Start;
    // so does a comparison whose baseline already ran those edits.
    const editLines = (Array.isArray(plan.says) ? plan.says : []).filter((line) => typeof line === "string"
      && (line.startsWith("It runs your working tree, which has uncommitted changes in ") || line.startsWith("The baseline ran this same code: ")));
    // The size of a baseline nobody chose one for is Prove's, and the plan says what it is for.
    const sized = (Array.isArray(plan.says) ? plan.says : []).map((line) => /, (the number Prove asks for to see a change of [\d.]+ points)$/.exec(String(line))).find(Boolean);
    const keyLines = (Array.isArray(plan.says) ? plan.says : []).filter((line) => typeof line === "string"
      && (/: agreed \d{4}-\d{2}-\d{2}\.$/.test(line) || / is read from \.env, line \d+\.$/.test(line)));
    // A coding agent asked for a cap above the setup file's, and the plan is held to the file's.
    const capLine = (Array.isArray(plan.says) ? plan.says : []).find((line) => typeof line === "string" && line.startsWith("The cap asked for, "));
    // The setup file gives the price of the system's model: the plan's own line, with its date.
    const priceLine = (Array.isArray(plan.says) ? plan.says : []).find((line) => typeof line === "string" && line.startsWith("The price of the system's model is poisson.toml's, "));
    const facts = band([
      ["conversations", "Conversations", progress && job.status !== "done" ? doneOf
        : plan.episodes === null || plan.episodes === undefined ? h("span", { class: "mut" }, "not known")
        : h("span", {}, plural(plan.episodes, "conversation"), plan.kind === "compare" ? " per side" : "",
          covers.length ? h("small", {}, each !== null ? ` · ${each} for each of ${plural(covers.length, "scenario")}` : ` over ${plural(covers.length, "scenario")}`) : null,
          sized ? h("small", {}, `, ${sized[1]}`) : null,
          plan.kind === "compare" && plan.same_conversations === true ? h("small", {}, " · the baseline's same conversations") : null)],
      ["estimate", "Estimate", h("span", {}, money(plan.estimate_usd),
        // A plan with no cap is not ready, `no_cap`: its own sentence, and no figure for the cap.
        plan.cap_usd === null || plan.cap_usd === undefined
          ? h("small", {}, " · ", plan.not_ready && plan.not_ready.reason === "no_cap" && plan.not_ready.sentence ? plan.not_ready.sentence : "no cap is set")
          : [h("small", {}, " · cap "), money(plan.cap_usd)])],
      capLine ? ["cap", "Cap", h("span", { class: "wrap" }, capLine)] : null,
      priceLine ? ["price", "Price", h("span", { class: "wrap" }, priceLine)] : null,
      // Where the estimate came from, for a plan of two sides: every side's basis, in the plan's order.
      Array.isArray(plan.estimate_sources) && plan.estimate_sources.length ? ["priced-from", "Priced from",
        h("ul", { class: "wrap plain", "data-piece": "basis" }, plan.estimate_sources.map((basis, i) => {
          const side = Object.keys(plan.sides || {})[i] || `side ${i + 1}`;
          return h("li", {}, `${side}: `, typeof basis === "string" && basis ? basis : h("span", { class: "mut" }, "not known"));
        }))] : null,
      job && progress ? ["cost", "Spent", h("span", {}, running ? spentNow : money(progress.spent_usd), h("small", {}, " of a "), money(progress.cap_usd ?? plan.cap_usd), h("small", {}, " cap"))] : null,
      running && progress ? ["left", "Time left", leftNow] : null,
      ["catch", "What it can catch", design && typeof design.mde === "number" ? h("span", { class: "wrap" }, `a change of about ${points(design.mde)}`)
        : h("span", { class: "mut" }, "not known before it runs")],
      // Where a key goes beyond a provider's own address, once a person agreed, and the file a
      // key is read from: the plan's own lines, as the server wrote them.
      keyLines.length ? ["keys", "Keys", h("ul", { class: "wrap plain", "data-piece": "keys" }, keyLines.map((line) => h("li", {}, line)))] : null,
      editLines.length ? ["edits", "Uncommitted edits", h("ul", { class: "wrap plain", "data-piece": "edits" }, editLines.map((line) => h("li", {}, line)))] : null,
      ["where", "Where it runs", plan.where === "own_cloud" ? "your own cloud" : plan.where === "this_machine" || !plan.where ? "this machine" : String(plan.where)],
      ["planned-by", "Planned by", plannedBy(plan)],
      job ? ["started-by", "Started by", startedBy(job.started, plan)] : null,
    ]);

    let primary = null;
    let action = null;
    const words = [];
    let badgeWord = null;
    // The lead says what the plan is and its size. A plan of two sides (a fix check, an
    // experiment, a recording of a change) runs its conversations on both; any other plan of
    // more than one conversation says how many, and only a plan of one says "One conversation."
    const twoSides = plan.kind === "fix" || plan.kind === "experiment" || /_recording$/.test(plan.kind || "");
    const size = typeof plan.episodes === "number" ? plural(plan.episodes, "conversation") : null;
    const kindWord = plan.kind === "compare" ? "Comparison run." : plan.kind === "baseline" ? "Baseline run."
      : twoSides ? `${size ? size[0].toUpperCase() + size.slice(1) : "Conversations"} on two sides.`
      : size && plan.episodes !== 1 ? `${size[0].toUpperCase() + size.slice(1)}.` : "One conversation.";
    const compares = plan.kind === "compare"
      ? [" Compare ", plan.arm && plan.arm.kind === "model" ? `the model ${plan.arm.model}` : plan.arm && plan.arm.kind === "ref" ? `the code at ${plan.arm.ref}` : "your working tree",
         plan.does && plan.does.against ? [" against ", runChip(s, plan.does.against, true)] : "", plan.from_node ? [", from ", h("code", {}, plan.from_node)] : "", "."]
      : plan.kind === "baseline" ? " Simulate every scenario of the set on your code as it is now." : "";
    if (pageState === "planned" || pageState === "not-ready") {
      const start = h("button", { type: "button", class: "btn", "data-primary": true, disabled: pageState === "not-ready", title: pageState === "not-ready" ? ((plan.not_ready || {}).sentence || "This plan is not ready.") : null }, "Start");
      start.addEventListener("click", async () => {
        if (start.disabled) return;
        start.disabled = true;
        try {
          // The start's `by`: the dashboard holds no person's name, so it is `by` with no name, as the
          // lab's client sends it behind a team container's gate.
          await ctx.post(`/plans/${enc(plan.name)}/start`, { by: null }, { lean: true });
          PL.render();
        } catch (e) {
          start.disabled = false;
          if (e instanceof CallError && e.status) start.after(h("p", { class: "callout", role: "status" }, e.sentence || "The run could not start."));
        }
      });
      primary = start;
      badgeWord = badge(pageState === "planned" ? "planned" : "not ready", "outline");
      action = changeThePlan(ctx, s, plan, every);
      if (pageState === "planned") words.push(h("p", { class: "lead", "data-lead": true }, kindWord, compares, " Nothing has run and nothing has been spent."));
      else {
        const missing = (plan.keys || []).filter((k) => k.found === false);
        words.push(h("p", { class: "lead", "data-lead": true }, kindWord, compares, " Nothing has run and nothing has been spent."),
          h("div", { class: "callout" }, h("b", {}, "Not ready"), h("span", {}, (plan.not_ready || {}).sentence || "This plan is not ready."),
            nextStep((plan.not_ready || {}).next),
            missing.length ? h("span", {}, missing.map((k) => [h("code", {}, k.name), PL.team && PL.team.on() ? PL.team.KEY_NOT_SET : " is not set where poisson up was started. "])) : null));
      }
    } else if (pageState === "expired") {
      badgeWord = badge("expired", "outline");
      words.push(h("p", { class: "lead", "data-lead": true }, "This plan expired: it is a day old and the repo may have changed. A plan that is never started expires after 24 hours. Nothing ran."));
      action = planButton(ctx, "Plan it again", `/plans/${enc(plan.name)}/revise`, {}, { primary: true });
    } else if (running) {
      badgeWord = badge(pageState, "safer");
      const stop = h("button", { type: "button", class: "btn2" }, "Stop");
      stop.addEventListener("click", async () => {
        if (stop.disabled) return;
        const yes = await PL.ask("Stop this run? What has finished is kept, and nothing more is spent.", "Stop the run", "Keep it going");
        if (!yes) return;
        try { await ctx.post(`/jobs/${enc(job.name)}/stop`, undefined, { lean: true }); } catch (e) { /* the page reads the job again below */ }
        PL.render();
      });
      action = stop;
      // The conversations finished so far, one row a scenario and a column for each of the plan's
      // runs, named as its job holds them, drawn again each time the job is asked for. A run that
      // could not be read keeps what was drawn of it last.
      const filling = h("tbody", { "data-piece": "filling" });
      const held = runNames.map(() => []);
      const fill = (done) => {
        done.forEach((items, i) => { if (items) held[i] = items; });
        filling.replaceChildren(...covers.map((id) => {
          const mine = held.map((items) => items.filter((x) => x.scenario === id));
          const count = mine.reduce((n, x) => n + x.length, 0);
          return h("tr", { "data-row": id }, h("td", {}, scenarioChip(s, id)),
            ...runNames.map((name, i) => h("td", { "data-run": name },
              mine[i].length ? PL.runCells(s, mine[i], success, null, "after") : h("span", { class: "mut" }, "none finished yet"))),
            h("td", { class: "small" }, count ? `${count} finished` : ""));
        }));
      };
      fill(sofar);
      const runsHead = runNames.length > 1
        ? h("thead", {}, h("tr", {}, h("th", {}, "Scenario"), ...runNames.map((name) => h("th", {}, h("code", {}, name))), h("th", {})))
        : null;
      const count = h("span", {}, `${progress ? progress.episodes_done : 0} of ${progress ? progress.episodes_total : plan.episodes} conversations`);
      const bar = progressBar(progress);
      const spent = h("span", {}, spendOf(progress));
      words.push(h("p", { class: "lead", "data-lead": true }, kindWord, compares, " It is running on this machine; the cap stops it."),
        h("div", { class: "sheet" }, h("div", { class: "pad", "data-piece": "progress" },
          h("div", { class: "acts" }, count,
            h("span", { class: "prog", role: "img", "aria-label": "How much of the run is done" }, bar),
            h("span", {}, spent, " of ", money((progress && progress.cap_usd) ?? plan.cap_usd))),
          pageState === "queued" ? h("p", { class: "soft" }, job.queued_behind ? `Queued behind ${job.queued_behind}.` : "Queued: it starts when the run before it ends.") : null),
          h("div", { class: "scroll" }, h("table", {}, runsHead, filling))));
      poll(ctx, job, looks, (p, done) => {
        if (p) {
          count.textContent = `${p.episodes_done} of ${p.episodes_total} conversations`;
          if (p.episodes_total) bar.style.width = `${Math.min(100, (100 * p.episodes_done) / p.episodes_total)}%`;
          doneOf.textContent = `${p.episodes_done} of ${p.episodes_total}`;
          for (const [el, value] of [[spent, spendOf(p)], [spentNow, spendOf(p)], [leftNow, leftOf(p)]]) el.replaceChildren(value);
        }
        if (done) fill(done);
        PL.applyStopped();
      });
    } else if (pageState === "capped") {
      badgeWord = badge("stopped by the cap", "outline");
      words.push(h("p", { class: "lead", "data-lead": true }, "This run stopped when it reached its cap. What finished is kept."));
    } else if (pageState === "stopped") {
      badgeWord = badge("stopped", "neutral");
      words.push(h("p", { class: "lead", "data-lead": true }, "This run was stopped by a person. What finished is kept."));
    } else if (pageState === "failed") {
      badgeWord = badge("failed", "worse");
      const lines = ((log && log.items) || []).map((x) => x.line);
      words.push(h("p", { class: "lead", "data-lead": true }, "This run failed. The last 20 lines of its log are below; poisson doctor says what is wrong."),
        h("div", { class: "sheet" }, h("div", { class: "sh" }, "Its log, the last lines"), h("pre", { class: "log" }, lines.slice(-20).join("\n"))));
      action = copyButton("poisson doctor", {});
    } else {
      badgeWord = badge(pageState, "neutral");
    }

    // Run all N instead (`all=1` shows the "Run all" plan beside this one)
    const showAll = r.q.get("all") === "1";
    // One the baseline never ran needs a new baseline first, so running all is no step from here.
    const canAll = plan.kind === "compare" && leaves.length > 0 && !neverRan.length && (pageState === "planned" || pageState === "not-ready");
    const allLink = canAll && !showAll ? h("a", { class: "lnk", href: `${routes.run(s, plan.name)}?all=1` }, `Run all ${every.length || covers.length + leaves.length} instead`) : null;
    const allSheet = canAll && showAll ? h("div", { class: "sheet", "data-piece": "run-all" },
      h("div", { class: "sh" }, `Run all ${every.length || covers.length + leaves.length}`),
      h("p", { class: "pad soft" }, "The same comparison over every scenario of the set, so none is left out. Planning it writes a plan beside this one and starts nothing."),
      h("div", { class: "pad acts" }, planButton(ctx, `Plan all ${every.length || covers.length + leaves.length}`, `/systems/${enc(s)}/plans`,
        Object.assign({ kind: "compare", all: true }, plan.arm ? { arm: plan.arm } : {}, plan.where ? { where: plan.where } : {})),
        h("a", { class: "lnk", href: routes.run(s, plan.name) }, "Keep this plan"))) : null;

    // The full comparison says what recorded runs did not show and it covers all the same, and
    // offers the smaller one (`reached=1` shows it beside this one). With every scenario not seen
    // the smaller one has nothing to run, so it is not offered.
    const full = plan.kind === "compare" && !(plan.scenarios || []).length && !others.length && !!notSeen;
    const canSmaller = full && notSeen.scenarios.length < covers.length && (pageState === "planned" || pageState === "not-ready");
    const oneSeen = full && notSeen.scenarios.length === 1;
    const notSeenLine = full ? h("p", { "data-piece": "not-seen" }, PL.notSeenLine(notSeen), oneSeen ? " It is in this plan." : " They are in this plan.",
      canSmaller ? [` To leave ${oneSeen ? "it" : "them"} out: `, h("a", { class: "lnk", href: `${routes.run(s, plan.name)}?reached=1` }, "plan the smaller comparison")] : null) : null;
    const smallerSheet = canSmaller && r.q.get("reached") === "1" ? h("div", { class: "sheet", "data-piece": "run-reached" },
      h("div", { class: "sh" }, "The smaller comparison"),
      h("p", { class: "pad soft" }, "The same comparison over the scenarios this change reaches or whose reach is not known. Planning it writes a plan beside this one and starts nothing."),
      h("div", { class: "pad acts" }, planButton(ctx, "Plan the smaller comparison", `/systems/${enc(s)}/plans`,
        Object.assign({ kind: "compare", all: false }, plan.arm ? { arm: plan.arm } : {}, plan.where ? { where: plan.where } : {})),
        h("a", { class: "lnk", href: routes.run(s, plan.name) }, "Keep this plan"))) : null;

    const calls = plan.calls ? [plan.calls.client, plan.calls.model].filter(Boolean).join(" · ") : null;
    // A finished fix check's word is on its own answer; a rule that could not be read is said here.
    const unreadRule = ended ? null : ruleUnread(job);
    const resultSheet = ended && found ? experimentResult(s, found, job, runNames, (sideRows || []).map((rows) => (rows && Array.isArray(rows.items) ? rows.items : [])), success) : null;
    return show(ctx, "P4", pageState,
      head(crumbs(s, h("a", { href: routes.runs(s) }, "Runs")), title, [badgeWord, h("span", { class: "sp" }), action, primary]),
      words,
      resultSheet,
      h("div", { class: "sheet" }, facts, unreadRule),
      touchSheet,
      allSheet,
      smallerSheet,
      h("div", { class: "sheet" }, h("dl", { class: "rows" },
        h("dt", {}, "What it compares"), h("dd", {}, plan.kind === "compare" ? [armShort({ arm: plan.arm || { kind: "working_tree" } }), plan.does && plan.does.against ? [" against ", runChip(s, plan.does.against, true)] : ""] : plan.kind === "baseline" ? "nothing: a baseline is what later changes are compared with" : "one conversation"),
        h("dt", {}, "What it covers"), h("dd", {}, covers.length ? h("span", { class: "chips" }, covers.map((id) => scenarioChip(s, id))) : "every scenario of the set", notSeenLine),
        leaves.length ? [h("dt", {}, "What it leaves out"), h("dd", { "data-piece": "leaves-out" },
          neverRanLine, h("span", {}, leavesOut()), " ",
          h("span", { class: "chips" }, leaves.map((p) => [scenarioChip(s, p.scenario), REACH_WORDS[reachOf(p)] ? h("small", {}, REACH_WORDS[reachOf(p)]) : null])),
          allLink ? [" ", allLink] : null)] : null,
        h("dt", {}, "What it calls"), h("dd", {}, calls ? h("code", {}, calls) : h("span", { class: "mut" }, "not known"),
          // A plan that replays a recording names the model the recording was made from: it calls
          // none, so its estimate is $0 and its cap is not spent.
          (Array.isArray(plan.says) ? plan.says : []).some((line) => /replays recorded replies/.test(String(line)))
            ? h("small", { "data-piece": "replayed" }, " · its recorded replies are played back: no model is called, so the estimate is $0 and the cap is not spent") : null),
        h("dt", {}, "Expires"), h("dd", {}, when(plan.expires_at))),
        plan.ran ? ranRow(plan.ran, "The command behind it") : null,
        plan.approve_with && plan.approve_with.command ? h("div", { class: "cmd" }, h("span", { class: "label" }, "Or in a terminal"), h("code", {}, plan.approve_with.command), copyButton(plan.approve_with.command, { quiet: true })) : null));
  }

  /** A finished experiment's result: Prove's word and sentence for the two sides, then, for each
   * scenario, how many of each side's conversations ended on the setup's success, with the side's
   * conversations drawn beside the count and Prove's word for the scenario. The counts are of the
   * conversations Prove compared; the words are Prove's own. */
  function experimentResult(s, record, job, runNames, sides, success) {
    const word = typeof record.verdict === "string" && record.verdict ? record.verdict : null;
    const prove = !record.not_read && record.prove && record.prove.by_event ? record.prove : null;
    // The word that is counted, on whichever outcome, with that outcome beside it. A mark that is
    // not counted is said as one; with none, Prove's own word is `unchanged`.
    const wordOf = (id) => {
      const counted = cellWord(record, id);
      if (counted) return [badge(counted, toneOf(counted)), onOther(record, id)];
      const cell = prove ? mainCell(record, id) : null;
      if (!cell || apartCell(cell) || typeof cell.verdict !== "string" || !cell.verdict) return h("span", { class: "mut" }, "none");
      return movedCell(cell) ? noWord(record, id) : badge(cell.verdict, toneOf(cell.verdict));
    };
    const ids = [...new Set([...(Array.isArray(record.scenarios) ? record.scenarios : []), ...sides.flatMap((rows) => rows.map((x) => x.scenario))])]
      .filter((id) => typeof id === "string");
    const arms = record.arms || {};
    // The two sides' conversations of a scenario, side a's as before and side b's as after, each
    // with the one of the same seed on the other side.
    const pairsOf = (id) => {
      const held = new Map();
      sides.forEach((rows, i) => (rows || []).filter((x) => x.scenario === id).forEach((x) => {
        const key = x.seed ?? `try ${x.replicate}`;
        held.set(key, { before: null, after: null, ...held.get(key), [i ? "after" : "before"]: x });
      }));
      return [...held.values()];
    };
    const side = (i, id) => {
      const mine = sides[i] ? sides[i].filter((x) => x.scenario === id) : [];
      if (!mine.length) return h("span", { class: "mut" }, "not run");
      return h("span", { class: "wrap" }, h("span", { "data-piece": "count" }, resolvedOf(record, id, pairsOf(id), i ? "after" : "before", success)), " ",
        PL.runCells(s, mine, success, runNames[i], "after"));
    };
    const noVerdict = record.stopped === "cap" ? "It stopped at its cap before both sides finished, so it has no verdict."
      : record.not_read ? "Prove's document for it is newer than this version of the lab reads, so no verdict is read from it."
      : "Prove gave no verdict for it.";
    return h("div", { class: "sheet", "data-piece": "experiment-result" },
      h("div", { class: "verd big", "data-piece": "verdict-line" },
        word ? badge(word, toneOf(word)) : badge("no verdict", "outline"),
        h("p", { class: "sentence", "data-piece": "sentence" }, word ? (record.sentence || "") : noVerdict),
        word ? h("span", { class: "tool", "data-piece": "tool" }, "Prove's verdict, from side a to side b") : null),
      record.stopped ? null : anyAnswer(record), callLimit(job), ruleUnread(job),
      ids.length ? h("div", { class: "scroll" }, h("table", { "data-piece": "sides" },
        h("thead", {}, h("tr", {}, h("th", {}, "Scenario"),
          ...["a", "b"].map((name, i) => h("th", {}, `Side ${name}`, h("small", {}, ` · ${armShort({ arm: arms[name] })}`),
            runNames[i] ? [" ", runChip(s, runNames[i], false)] : null)),
          h("th", {}, "Prove's word"))),
        h("tbody", {}, ids.map((id) => h("tr", { "data-row": id }, h("td", {}, scenarioChip(s, id)),
          h("td", { "data-side": "a" }, side(0, id)), h("td", { "data-side": "b" }, side(1, id)),
          h("td", { "data-piece": "word" }, wordOf(id))))))) : null);
  }

  // A not-ready plan's next step, as the terminal and the chat print it. One that is not a line to
  // type (the smoke that measures a plan) is a button of the page.
  function nextStep(next) {
    if (typeof next !== "string" || !next) return null;
    return h("span", {}, next.startsWith("/") ? "Next, in the chat: " : "Next: ", h("code", {}, next));
  }

  /** Change the plan: its scenarios and its cap, planned again (`/plans/{plan}/revise`). It starts nothing. */
  function changeThePlan(ctx, s, plan, every) {
    const b = h("button", { type: "button", class: "btn2", "aria-expanded": "false" }, "Change the plan");
    b.addEventListener("click", () => {
      const open = document.querySelector('[data-piece="change-plan"]');
      if (open) { open.remove(); b.setAttribute("aria-expanded", "false"); return; }
      b.setAttribute("aria-expanded", "true");
      const chosen = new Set(plan.covers || plan.scenarios || every);
      const boxes = every.map((id) => {
        const box = h("input", { type: "checkbox", value: id, checked: chosen.has(id) });
        return h("label", { class: "chip" }, box, " ", id);
      });
      const cap = h("input", { type: "text", inputmode: "decimal", value: plan.cap_usd || "", "aria-label": "The cap, in dollars", size: "8" });
      const sheet = h("div", { class: "sheet", "data-piece": "change-plan" },
        h("div", { class: "sh" }, "Change the plan"),
        h("div", { class: "pad" }, h("div", { class: "k" }, "Scenarios"), h("div", { class: "chips" }, boxes)),
        h("div", { class: "pad" }, h("div", { class: "k" }, "The cap"), "$", cap),
        h("div", { class: "pad acts" }, h("span", { class: "soft" }, "Planning it again writes a new plan and starts nothing.")));
      const go = planButton(ctx, "Plan it with these", `/plans/${enc(plan.name)}/revise`, () => {
        const picked = boxes.map((l) => l.querySelector("input")).filter((x) => x.checked).map((x) => x.value);
        const body = { scenarios: picked.length === every.length ? null : picked };
        // Every box ticked asks for every scenario, on the smaller comparison's plan too.
        if (picked.length === every.length && plan.kind === "compare") body.all = true;
        if (cap.value && cap.value !== plan.cap_usd) body.cap_usd = cap.value;
        return body;
      });
      sheet.lastChild.prepend(go);
      const main = document.querySelector("main");
      const anchor = main.querySelector(".sheet");
      main.insertBefore(sheet, anchor);
      PL.applyStopped();
    });
    return b;
  }

  function progressBar(progress) {
    const i = h("i");
    if (progress && progress.episodes_total) i.style.width = `${Math.min(100, (100 * progress.episodes_done) / progress.episodes_total)}%`;
    return i;
  }

  /** While a job runs, ask for the job (`/jobs/{job}`) every 2 seconds and no faster; when its state changes, read the
   * page again. Otherwise each of its runs is looked at for the conversations finished so far
   * (`looks`, a `PL.finishedSoFar` for each), and `draw` is given the job's progress and those
   * conversations, one list a run (`null` for a run that could not be read). */
  function poll(ctx, job, looks, draw) {
    PL.after(async function again() {
      if (!ctx.alive || PL.state.stopped || PL.state.expired) return;
      let now;
      try { now = await PL.call(null, "GET", `/jobs/${enc(job.name)}`); } catch (e) { return; }
      if (!ctx.alive) return;
      if (now.status !== job.status) { PL.render(); return; }
      const rows = await Promise.all(looks.map((look) => look((path, query) => PL.call(null, "GET", path, { query }))));
      if (!ctx.alive) return;
      draw(now.progress || null, rows);
      PL.after(again, 2000);
    }, 2000);
  }

  /** A running job's spend, as the job gives it. Before it has a figure nothing is counted yet,
   * which is not a run that could not be priced. */
  function spendOf(progress) {
    const spent = progress ? progress.spent_usd : null;
    return spent === null || spent === undefined || spent === "" ? h("span", { class: "soft" }, "no spend counted yet") : money(spent);
  }

  function leftOf(progress) {
    return progress && typeof progress.eta_s === "number" ? PL.duration(progress.eta_s) : h("span", { class: "mut" }, "not known yet");
  }

  //: The change library's word for how a change reaches a scenario a plan leaves out, as words.
  const REACH_WORDS = { not_seen: "not seen in recorded runs", unknown: "not known", not_in_baseline: "the baseline never ran it" };

  // ================================================================== The baseline run

  PL.page("P5", async (ctx, r) => baselinePage(ctx, r, r.run, false));

  async function baselinePage(ctx, r, name, receipt) {
    const s = r.system;
    let base;
    try { base = await ctx.get(`/systems/${enc(s)}/baseline`); } catch (e) { if (!notFound(e)) throw e; base = null; }
    if (!ctx.alive) return;
    if (!base || !base.run || base.run.name !== name) {
      return show(ctx, "P5", "not-here", head(crumbs(s, h("a", { href: routes.runs(s) }, "Runs")), PL.titleOf(r)),
        empty("This is not the baseline on this machine.", ["The baseline is the run every change is measured against. An older baseline is not kept here."],
          primaryLink("See the runs that are here", routes.runs(s))));
    }
    const [list, rows, setup, map, job] = await Promise.all([
      ctx.all(`/systems/${enc(s)}/comparisons`),
      ctx.all(`/runs/${enc(name)}/rows`),
      ctx.maybe(`/systems/${enc(s)}/setup`),
      ctx.maybe(`/systems/${enc(s)}/map`),
      ctx.maybe(`/jobs/${enc(name)}`),
    ]);
    const listed = new Set((list.items || []).map((x) => x.name));
    const newestName = (list.items || [])[0] && list.items[0].name;
    const newest = newestName ? await ctx.maybe(`/comparisons/${enc(newestName)}`) : null;
    if (!ctx.alive) return;
    const success = successOf(setup);
    const after = !!(list.items || []).length;
    const run = base.run;
    const prove = base.prove || {};
    // Prove's finished sweep holds the run's own cells under `baseline.by_event.<event>.cells` (0.6.0 on).
    const held = Object.values((prove.baseline || {}).by_event || {});
    const ran = [...new Set(held.flatMap((e) => ((e && e.cells) || []).map((c) => (c.config || {}).scenario)).filter(Boolean))];
    const byScenario = new Map();
    for (const row of rows.items || []) {
      if (!byScenario.has(row.scenario)) byScenario.set(row.scenario, []);
      byScenario.get(row.scenario).push(row);
    }
    // In the order the conversations are listed, then any scenario Prove holds a cell for and no conversation is listed of.
    const scenarios = [...byScenario.keys(), ...ran.filter((id) => !byScenario.has(id))];
    const all = rows.items || [];
    const resolved = all.filter((x) => x.outcome === success).length;
    const fig = (id, k) => {
      const held = after && newest && readable(newest) ? missedIn(newest, id, k) : null;
      if (!held) return h("span", { class: "mut" }, "not in that comparison");
      return `${typeof held.cell[k] === "number" ? points(held.cell[k]) : held.cell[k + "_note"] || "none detectable"}${held.which}`;
    };
    const tbody = h("tbody", {}, scenarios.map((id) => {
      const mine = byScenario.get(id) || [];
      return h("tr", { "data-row": id },
        h("td", {}, scenarioChip(s, id)),
        h("td", {}, mine.length ? PL.runCells(s, mine, success, run.name, "before") : h("span", { class: "mut" }, "none listed")),
        h("td", {}, mine.length ? `${mine.filter((x) => x.outcome === success).length} of ${mine.length} ${success}` : h("span", { class: "mut" }, "not run")),
        after ? h("td", { class: "wrap" }, fig(id, "mde_fall")) : null,
        after ? h("td", { class: "wrap" }, fig(id, "mde_rise")) : null);
    }));
    const commit = run.commit || {};
    const whole = (((map || {}).map || {}).nodes || []).filter((n) => n.kind !== "scenario" || scenarios.includes(n.name)).map((n) => n.id);
    return show(ctx, "P5", after ? "after-comparison" : "before-comparison",
      head(crumbs(s, h("a", { href: routes.runs(s) }, "Runs")), PL.titleOf(r), [badge("baseline", "outline"), h("span", { class: "sp" }),
        planButton(ctx, "Plan a tighter baseline", `/systems/${enc(s)}/plans`, { kind: "baseline" }), primaryLink("Back to changes", routes.changes(s))]),
      receipt ? h("p", { class: "receipt", "data-piece": "receipt" }, "This run is done and is the baseline, for ", money(run.cost_usd), ". This is the same address the plan had; its own page is ",
        h("a", { class: "lnk", href: routes.baseline(s, run.name) }, routes.baseline(s, run.name))) : null,
      h("p", { class: "lead", "data-lead": true }, all.length ? `${resolved} of ${plural(all.length, "conversation")} ${success}. ` : "", "This is what every change is measured against."),
      h("div", { class: "sheet" }, band([
        ["commit", "Commit", commit.sha ? h("span", {}, h("code", {}, String(commit.sha).slice(0, 7)), commit.branch ? h("small", {}, " on ", h("code", {}, commit.branch)) : null, commit.dirty ? h("small", {}, " with changes not committed") : null) : h("span", { class: "mut" }, "not recorded")],
        ["simulated", "Simulated", `${plural(run.episodes, "conversation")}, ${plural(scenarios.length, "scenario")}`],
        ["time", "Ran", when(run.created_at)],
        ["cost", "Cost", money(run.cost_usd)],
        ["catch", "What it can catch", after && newest ? h("span", {}, "per scenario below, from ", changeChip(s, newest.name, listed.has(newest.name))) : h("span", { class: "mut" }, "known after the first comparison")],
        ["started-by", "Started by", startedBy(run.started)],
      ]), anyAnswer(run), noVersion(run), callLimit(null, all), ruleUnread(job), prove.sentence ? h("p", { class: "pad small soft", "data-piece": "proves-line" }, "Prove’s own line for this run: ", prove.sentence) : null,
      typeof base.ran === "string" && base.ran ? ranRow(base.ran, "Prove ran") : null),
      h("div", { class: "sheet" }, h("div", { class: "sh" }, "What it simulated"),
        PL.pathDrawing(s, map, { ids: whole, order: ["scenario", "agent", "tool", "service"], unknown: "Unknown: the map names no part yet." })),
      h("div", { class: "sheet" }, h("div", { class: "sh" }, "Each scenario",
        after && newest ? h("small", {}, "the figures are from ", changeChip(s, newest.name, listed.has(newest.name))) : null),
        h("div", { class: "scroll" }, h("table", {},
          h("thead", {}, h("tr", {}, ["Scenario", "Conversations, by seed", "Resolved",
            after ? "The smallest fall Prove could catch here" : null, after ? "The smallest rise Prove could catch here" : null].filter(Boolean).map((t) => h("th", {}, t)))),
          tbody)),
        after ? h("p", { class: "legendrow" }, "Each is the smallest change Prove could catch here, from that comparison's own figures.") : null),
      h("div", { class: "sheet" }, h("div", { class: "sh" }, "Changes measured against it"),
        h("div", { class: "pad chips" }, (base.comparisons || []).length ? base.comparisons.map((n) => changeChip(s, n, listed.has(n))) : h("span", { class: "mut" }, "None yet."))));
  }
  PL.baselinePage = baselinePage;

  // ================================================================== Scenarios

  PL.page("P6", async (ctx, r) => {
    const s = r.system;
    const [setup, list, base, map] = await Promise.all([
      ctx.get(`/systems/${enc(s)}/setup`),
      ctx.get(`/systems/${enc(s)}/comparisons`, { limit: 200 }),
      ctx.maybe(`/systems/${enc(s)}/baseline`),
      ctx.maybe(`/systems/${enc(s)}/map`),
    ]);
    const items = list.items || [];
    const [details, pairsOf, rows] = await Promise.all([
      Promise.all(items.map((c) => ctx.maybe(`/comparisons/${enc(c.name)}`))),
      Promise.all(items.map((c) => ctx.maybeAll(`/comparisons/${enc(c.name)}/rows`))),
      base && base.run ? ctx.maybeAll(`/runs/${enc(base.run.name)}/rows`) : Promise.resolve(null),
    ]);
    if (!ctx.alive) return;
    const success = successOf(setup);
    const latestAt = details.findIndex((c) => readable(c));
    const latest = latestAt >= 0 ? details[latestAt] : null;
    const latestPairs = latestAt >= 0 && pairsOf[latestAt] ? pairsOf[latestAt].items || [] : [];
    const ids = setupIds(setup);
    const captured = base && base.run && base.run.captured ? base.run.captured.steps : null;
    const nodes = new Map((((map || {}).map || {}).nodes || []).map((n) => [n.id, n]));
    const reachOf = new Map((((map || {}).map || {}).scenarios || []).map((x) => [x.scenario, [...new Set((x.reaches || []).flatMap((y) => y.nodes || []))]]));
    const cite = ((setup.parsed || {}).scenarios || {}).cite;
    const readsEnding = (((setup.parsed || {}).outcomes || {}).rules || []).some((rule) => rule.when === "ended");
    return show(ctx, "P6", "scenarios", head([], "Scenarios", [h("span", { class: "sp" }), h("a", { class: "btn2", href: routes.setup(s) }, "Edit in poisson.toml")]),
      h("p", { class: "lead", "data-lead": true }, "A scenario is one kind of customer request. Each run simulates it several times with a simulated customer. A conversation counts as ", success, " by the rules in ", h("code", {}, "poisson.toml"), ", which read what the agent did", readsEnding ? " and how the customer ended the conversation" : null, "; they do not judge whether its answer was right."),
      h("div", { class: "sheet" }, h("div", { class: "scroll" }, h("table", {},
        h("thead", {}, h("tr", {}, ["Scenario", "The baseline", "The latest change", "Resolved", "Across changes", "Parts its recorded conversations used", "Steps"].map((t) => h("th", {}, t)))),
        h("tbody", {}, ids.map((id) => {
          const mine = ((rows && rows.items) || []).filter((x) => x.scenario === id);
          const latestMine = latestPairs.filter((p) => p.scenario === id);
          const ranLatest = latest && ranScenario(latest, id);
          const word = latest ? cellWord(latest, id) : null;
          // The baseline's own count, or the one the latest change is compared by, where it was
          // measured against this baseline.
          const gave = mine.filter(gaveOutcome);
          const against = ranLatest && base && base.run && latest.runs && latest.runs.before && latest.runs.before.name === base.run.name
            ? countedOf(latest, id, latestMine, "before").map((p) => p.before) : [];
          const counted = against.length ? against : gave;
          const bars = [{ label: "the baseline", resolved: gave.filter((x) => x.outcome === success).length, of: gave.length, moved: null }];
          for (let i = items.length - 1; i >= 0; i -= 1) {
            const p = countedOf(details[i], id, ((pairsOf[i] && pairsOf[i].items) || []).filter((x) => x.scenario === id), "after");
            const w = cellWord(details[i], id);
            bars.push({ label: `#${numberOf(items[i].name)}`, resolved: p.filter((x) => x.after.outcome === success).length, of: p.length, moved: w ? `${w}${wordOfWhich(details[i], id)} in this change` : null });
          }
          const through = (reachOf.get(id) || []).filter((nid) => nodes.has(nid));
          return h("tr", { "data-row": id },
            h("td", {}, scenarioChip(s, id)),
            h("td", {}, mine.length ? PL.runCells(s, mine, success, base.run.name, "before") : h("span", { class: "mut" }, "not run")),
            h("td", {}, !latest ? h("span", { class: "mut" }, "no change measured") : !ranLatest ? h("span", { class: "mut" }, "not run")
              : h("span", { class: "chips" }, cellsOf(s, latestMine, "after", success, latest.runs && latest.runs.after ? latest.runs.after.name : null), word ? h("span", {}, badge(word, toneOf(word)), onOther(latest, id)) : h("span", { class: "small" }, comparedIn(latest, id) ? "no significant change" : "no word for this scenario"))),
            h("td", {}, counted.length ? `${counted.filter((x) => x.outcome === success).length} of ${counted.length}` : mine.length ? "not counted" : "",
              ranLatest && latestMine.length ? ` → ${resolvedOf(latest, id, latestMine, "after", success)}` : ""),
            h("td", {}, PL.acrossBars(bars)),
            h("td", { class: "wrap" }, captured === false ? h("span", { class: "mut", title: "Its runs captured no steps. [capture] instrument in poisson.toml turns capture on." }, "unknown")
              : through.length ? h("span", { class: "chips" }, through.map((nid) => partChip(s, nid, nodes.get(nid).name))) : h("span", { class: "mut" }, "unknown")),
            h("td", {}, captured === true ? "captured" : captured === false ? h("span", { class: "mut" }, "not captured") : h("span", { class: "mut" }, "not known")));
        })))),
        h("p", { class: "legendrow" }, "The scenarios are set in ", cite ? h("code", {}, cite) : "poisson.toml", ". Across changes: one bar for the baseline and each change, oldest first, orange where that change moved it.")));
  });

  // ================================================================== A scenario

  PL.page("P7", async (ctx, r) => {
    const s = r.system;
    const id = r.scenario;
    const [setup, list] = await Promise.all([ctx.get(`/systems/${enc(s)}/setup`), ctx.get(`/systems/${enc(s)}/comparisons`, { limit: 200 })]);
    if (!ctx.alive) return;
    if (!setupIds(setup).includes(id)) {
      return show(ctx, "P7", "not-here", head(crumbs(s, h("a", { href: routes.scenarios(s) }, "Scenarios")), id),
        empty("This scenario is not in the scenario set.", ["The scenario set is the [[scenarios]] tables in poisson.toml" + (((setup.parsed || {}).scenarios || {}).cite ? `, at ${setup.parsed.scenarios.cite}` : "") + ". A scenario taken out of it, or named on another machine, has no page here."],
          primaryLink("Open Scenarios", routes.scenarios(s))));
    }
    const items = list.items || [];
    const [details, pairsOf, map, base] = await Promise.all([
      Promise.all(items.map((c) => ctx.maybe(`/comparisons/${enc(c.name)}`))),
      Promise.all(items.map((c) => ctx.maybeAll(`/comparisons/${enc(c.name)}/rows`, { scenario: id }))),
      ctx.maybe(`/systems/${enc(s)}/map`),
      ctx.maybe(`/systems/${enc(s)}/baseline`),
    ]);
    if (!ctx.alive) return;
    const baseRows = base && base.run ? await ctx.maybeAll(`/runs/${enc(base.run.name)}/rows`, { scenario: id }) : null;
    const asked = r.q.get("change");
    const chosen = (asked ? items.find((c) => numberOf(c.name) === asked || c.name === asked) : items[0]) || null;
    const chosenAt = chosen ? items.indexOf(chosen) : -1;
    const chosenDetail = chosenAt >= 0 ? details[chosenAt] : null;
    const success = successOf(setup);
    const pairsFor = (i) => (((pairsOf[i] && pairsOf[i].items) || []).filter((p) => p.scenario === id).sort((a, b) => (a.seed ?? 0) - (b.seed ?? 0)));
    const pairs = chosenAt >= 0 ? pairsFor(chosenAt) : [];
    const after = chosenDetail && chosenDetail.runs && chosenDetail.runs.after ? chosenDetail.runs.after.name : null;
    const afterRows = after ? await ctx.maybeAll(`/runs/${enc(after)}/rows`, { scenario: id }) : null;
    if (!ctx.alive) return;

    // the badge: the newest change that moved this scenario, by its cell's own word
    const mover = details.find((c) => cellWord(c, id));
    const word = mover ? cellWord(mover, id) : null;
    const newestRead = details.find((c) => readable(c));
    // With no mover, the newest change that was read is the one the badge speaks for.
    const cited = mover || (newestRead && comparedIn(newestRead, id) ? newestRead : null);
    const citedWord = mover ? word : "no significant change";
    const scenarioBadge = cited ? badge(`${citedWord}${mover ? wordOfWhich(mover, id) : ""} in #${numberOf(cited.name)}`, toneOf(citedWord))
      : newestRead && !ranScenario(newestRead, id) ? badge(`not run in #${numberOf(newestRead.name)}`, "outline") : badge("not compared yet", "outline");
    // The badge names a change's verdict word, so that change's own fixed lines are shown with
    // it, as the server words them. The page words none of its own. Beside "no significant
    // change" the limit is part of the answer, whatever else that change moved.
    const moverWording = cited ? await ctx.post("/wording", { record: cited.id, part: "verdict" }).catch(() => null) : null;
    if (!ctx.alive) return;
    const moverLines = mover ? withoutLimit(mover, linesOf(moverWording)) : cited ? linesOf(moverWording) : [];
    const moverSheet = cited && moverLines.length ? h("div", { class: "sheet" }, h("div", { class: "verd", "data-piece": "verdict-line" },
      badge(`${citedWord} in #${numberOf(cited.name)}`, toneOf(citedWord)),
      h("div", { class: "lines", "data-piece": "lines" }, moverLines.map((line) => h("p", { "data-piece": "line" }, line))),
      h("span", { class: "tool", "data-piece": "tool" }, "Prove's verdict for ", changeChip(s, cited.name, true)))) : null;

    const failingPairs = pairs.filter((p) => p.after && gaveOutcome(p.after) && p.after.outcome !== success);
    const counted = chosenDetail ? countedOf(chosenDetail, id, pairs, "after") : [];
    const failing = failingPairs[0];
    const primary = failing && after ? primaryLink("Open a failing conversation", routes.conversation(s, after, id, p7seed(failing), failing.after.row)) : null;
    const ownCaptured = chosenDetail && chosenDetail.runs && chosenDetail.runs.after && chosenDetail.runs.after.captured ? chosenDetail.runs.after.captured.steps : null;
    // The path is read from the scenario's runs. With no change asked for, a run newer than the
    // latest change's and the baseline's that simulated this scenario and captured no steps makes
    // the path unknown: what earlier runs captured says nothing of how it goes now.
    let lone = null;
    if (!asked) {
      const listed = await ctx.maybe(`/systems/${enc(s)}/runs`, { limit: 200 }, { items: [] });
      const newestFirst = [...((listed && listed.items) || [])].sort((a, b) => (String(a.created_at || "") < String(b.created_at || "") ? 1 : -1));
      for (const run of newestFirst.slice(0, 6)) {
        if (run.name === after || (base && base.run && run.name === base.run.name)) break;
        const held = await ctx.maybe(`/runs/${enc(run.name)}/rows`, { scenario: id, limit: 1 });
        if (held && (held.items || []).length) { lone = run.captured && run.captured.steps === false ? run : null; break; }
      }
      if (!ctx.alive) return;
    }
    const captured = lone ? false : ownCaptured;
    const uncaptured = captured === false ? (lone ? lone.name : after) : null;
    const whereOf = uncaptured ? await ctx.maybe(`/runs/${enc(uncaptured)}/where`) : null;
    if (!ctx.alive) return;
    const setting = (whereOf && typeof whereOf.setting === "string" && whereOf.setting) || "[capture] instrument";
    const cite = ((setup.parsed || {}).scenarios || {}).cite;
    const file = cite ? String(cite).replace(/:\d+$/, "") : null;

    // the band
    const missed = chosenDetail ? missedIn(chosenDetail, id, "mde_fall") : null;
    const cell = missed && missed.cell;
    const facts = band([
      ["resolved", "Resolved now", pairs.length ? h("span", {}, resolvedOf(chosenDetail, id, pairs, "after", success), h("small", {}, " · the baseline ", resolvedOf(chosenDetail, id, pairs, "before", success))) : h("span", { class: "mut" }, "not run in this change")],
      ["latest", "The change", chosen ? changeChip(s, chosen.name, true) : h("span", { class: "mut" }, "no change measured")],
      ["fall", "The smallest fall it could catch", cell && typeof cell.mde_fall === "number" ? `${points(cell.mde_fall)}${missed.which}` : cell && cell.mde_fall_note ? `${cell.mde_fall_note}${missed.which}` : h("span", { class: "mut" }, "known after a comparison")],
      ["not-resolved", "Did not resolve", counted.length ? `${counted.filter((p) => p.after.outcome !== success).length} of ${counted.length}`
        : h("span", { class: "mut" }, pairs.some((p) => p.after) ? "not counted" : "not run")],
      ["steps", "Steps", captured === true ? "captured" : captured === false ? h("span", { class: "mut" }, "not captured") : h("span", { class: "mut" }, "not known")],
    ]);

    // 1. the path it takes
    const reachRow = ((((map || {}).map || {}).scenarios) || []).find((x) => x.scenario === id);
    const reach = [...new Set((reachRow ? reachRow.reaches : []).flatMap((x) => x.nodes || []))];
    const ended = new Map();
    const unplaced = new Map();
    for (const p of failingPairs) {
      const nid = p.after.ended_at ? PL.nodeIdOf(map, p.after.ended_at) : null;
      if (nid) ended.set(nid, (ended.get(nid) || 0) + 1);
      else if (p.after.ended_at) unplaced.set(p.after.ended_at, (unplaced.get(p.after.ended_at) || 0) + 1);
    }
    // The map gives the scenario's conversations in groups, one for each set of parts a
    // conversation went through. A part is in every group whose set holds it, so the
    // conversations that reached it are the sum over those groups.
    const reached = new Map();
    for (const x of (reachRow ? reachRow.reaches : [])) {
      if (typeof x.runs !== "number") continue;
      for (const nid of new Set(x.nodes || [])) reached.set(nid, (reached.get(nid) || 0) + x.runs);
    }
    // Of how many: every conversation of this scenario the map holds, which is each run's.
    const ofAll = reachRow && typeof reachRow.runs === "number" ? reachRow.runs : null;
    const runsOf = new Map([...reached].map(([nid, n]) => [nid, ofAll === null ? `${plural(n, "conversation")} reached it` : `${n} of ${plural(ofAll, "recorded conversation")} reached it`]));
    const pathSheet = h("div", { class: "sheet" }, h("div", { class: "sh" }, "The path it takes", ofAll === null ? null : h("small", {}, "counted across every run recorded here")),
      captured === false
        ? h("div", { class: "path", "data-piece": "path", "data-state": "unknown" }, h("p", { class: "soft" },
          lone ? ["Unknown: the newest run of this scenario, ", runChip(s, lone.name, false), ", captured no steps. "] : "Unknown: steps were not captured for this run. ",
          h("code", {}, setting), " in poisson.toml turns capture on."))
        : PL.pathDrawing(s, map, { ids: [`scenario:${id}`, ...reach], ended, unplaced, runs: runsOf, order: ["scenario", "agent", "tool", "service"],
          unknown: "Unknown: no recorded run gives its path yet." }));

    // 2. across changes: the baseline and each change, each with its cells on the same seeds
    const stats = r.q.get("stats") === "1";
    const statsUrl = new URL(location.href);
    if (stats) statsUrl.searchParams.delete("stats"); else statsUrl.searchParams.set("stats", "1");
    const baseMine = (baseRows && baseRows.items) || [];
    const baseGave = baseMine.filter(gaveOutcome);
    const acrossRows = [h("tr", { "data-row": base && base.run ? base.run.name : "baseline", "data-kind": "baseline", class: "sep" },
      h("td", {}, base && base.run ? runChip(s, base.run.name, true) : h("b", {}, "The baseline")),
      h("td", {}, baseMine.length ? PL.runCells(s, baseMine, success, base.run.name, "before") : h("span", { class: "mut" }, "not run")),
      h("td", {}, baseGave.length ? `${baseGave.filter((x) => x.outcome === success).length} of ${baseGave.length}` : baseMine.length ? "not counted" : ""),
      h("td", {}, ""), h("td", {}, badge("baseline", "outline")), h("td", {}, base && base.run ? when(base.run.created_at) : ""), h("td", {}, ""))];
    items.forEach((c, i) => {
      const d = details[i];
      const w = cellWord(d, id);
      const mine = pairsFor(i);
      const run = d && d.runs && d.runs.after ? d.runs.after.name : null;
      acrossRows.push(h("tr", { "data-row": c.name, "aria-current": chosen && c.name === chosen.name ? "true" : null },
        h("td", {}, changeChip(s, c.name, true), " ", h("span", { class: "mut" }, c.label || "")),
        h("td", {}, mine.length ? cellsOf(s, mine, "after", success, run) : h("span", { class: "mut" }, "not run")),
        h("td", {}, mine.length ? resolvedOf(d, id, mine, "after", success) : ""),
        h("td", {}, mine.length ? movedOf(d, id, mine, success) : ""),
        h("td", {}, d && d.not_read ? h("span", { class: "mut" }, "not read") : w ? [badge(`moved it: ${w}`, toneOf(w)), onOther(d, id)] : !ranScenario(d, id) ? h("span", { class: "mut" }, "not run") : comparedIn(d, id) ? "no significant change" : "no word for this scenario"),
        h("td", {}, when(c.created_at)),
        h("td", {}, chosen && c.name === chosen.name ? (mine.some((p) => p.after) ? h("span", { class: "mut" }, "its funnel is below") : null) : h("a", { class: "lnk", href: `${routes.scenario(s, id)}?change=${numberOf(c.name)}` }, "Read its funnel"))));
    });
    const acrossSheet = h("div", { class: "sheet" }, h("div", { class: "sh" }, "Across changes"),
      h("div", { class: "scroll" }, h("table", {},
        h("thead", {}, h("tr", {}, ["", "Conversations, by seed", "Resolved", "Moved", "Verdict", "When", ""].map((t) => h("th", {}, t)))),
        h("tbody", {}, acrossRows))),
      chosenDetail ? [h("div", { class: "statsrow" }, h("a", { class: "lnk", href: statsUrl.pathname + statsUrl.search, "data-piece": "stats-toggle" }, stats ? "Hide how sure" : "How sure")),
        stats ? statsTable(chosenDetail, id, pairs, success) : null] : null);

    // 3. where its conversations ended: the funnel
    const funnel = chosenDetail ? await PL.funnelSheet(ctx, { s, comparison: chosenDetail, scenario: id, pairs, success, failures: failuresOf(setup) }) : null;
    if (!ctx.alive) return;

    // 4. the conversations that did not resolve
    const rowOf = new Map((((afterRows && afterRows.items) || [])).map((x) => [x.id, x]));
    // With none, and some that ended in an error, not every conversation resolved: nothing is said.
    const errored = pairs.some((p) => p.after && !gaveOutcome(p.after));
    const notResolved = chosenDetail && (failingPairs.length || !errored) ? h("div", { class: "sheet" }, h("div", { class: "sh" }, "The conversations that did not resolve", chosen ? h("small", {}, "in ", chosen.label || chosen.name) : null),
      failingPairs.length ? h("div", { class: "scroll" }, h("table", {},
        h("thead", {}, h("tr", {}, ["Conversation", "Ended at", "What happened", "Tool calls", "Cost"].map((t) => h("th", {}, t)))),
        h("tbody", {}, failingPairs.map((p) => {
          const full = rowOf.get(p.after.row) || {};
          return h("tr", { "data-row": p.after.row },
            h("td", {}, after ? conversationChip(s, after, id, p.seed, p.after.row, p.after.replicate) : `seed ${p.seed}`),
            h("td", {}, p.after.ended_at ? h("code", {}, p.after.ended_at) : h("span", { class: "mut" }, "no step recorded")),
            h("td", {}, p.after.outcome || h("span", { class: "mut" }, "not recorded")),
            h("td", {}, Array.isArray(full.tools_called) ? String(full.tools_called.length) : h("span", { class: "mut" }, "not listed")),
            h("td", {}, full.id ? money(full.cost_usd) : h("span", { class: "mut" }, "not listed")));
        })))) : h("p", { class: "pad soft" }, pairs.some((p) => p.after) ? "Every conversation of this scenario resolved in this change." : "This change ran no conversation of this scenario.")) : null;

    return show(ctx, "P7", "shown",
      head(crumbs(s, h("a", { href: routes.scenarios(s) }, "Scenarios")), id, [scenarioBadge, h("span", { class: "sp" }),
        h("a", { class: "btn2", href: `${routes.map(s)}?scenario=${enc(id)}` }, "Open on the system map"),
        file ? copyButton(file, { label: "Copy the file's path", quiet: false }) : null, primary]),
      h("p", { class: "lead", "data-lead": true }, "A scenario is one kind of customer request, simulated several times in a run."),
      moverSheet,
      h("div", { class: "sheet" }, facts),
      pathSheet,
      acrossSheet,
      funnel ? h("div", { class: "sheet" }, h("div", { class: "sh" }, "Where its conversations ended", chosen ? h("small", {}, "in ", chosen.label || chosen.name) : null), h("div", { class: "pad" }, funnel)) : null,
      notResolved);
  });

  function p7seed(p) { return p.seed; }

  // ================================================================== A conversation

  PL.page("P8", async (ctx, r) => {
    const s = r.system;
    const runName = r.run;
    const at = `/runs/${enc(runName)}/rows`;
    const [first, run, setup, map] = await Promise.all([
      ctx.get(at, { limit: 200 }),
      ctx.maybe(`/runs/${enc(runName)}`),
      ctx.maybe(`/systems/${enc(s)}/setup`),
      ctx.maybe(`/systems/${enc(s)}/map`),
    ]);
    if (!ctx.alive) return;
    // The conversation is asked for by its own call. One of a long run is found among its own
    // scenario's, and the run's others are read once this one is on the page.
    const long = typeof first.next_cursor === "string";
    const m = /^(.*):(\d+)$/.exec(r.row);
    const here = (items) => items.find((x) => x.id === r.row) || (m ? items.find((x) => x.scenario === m[1] && String(x.seed) === m[2]) : null);
    let row = here(first.items || []);
    if (!row && long) row = m ? here((await ctx.all(at, { scenario: m[1] })).items || []) : await ctx.maybe(`${at}/${enc(r.row)}`);
    if (!ctx.alive) return;
    if (!row) {
      return show(ctx, "P8", "not-here", head(crumbs(s, h("a", { href: routes.run(s, runName) }, runName)), PL.titleOf(r)),
        empty("This run has no conversation with that seed on this machine.", ["A conversation is named by its scenario and its seed. Its run lists the ones it has."],
          [primaryLink("Open its run", routes.run(s, runName)), h("a", { class: "lnk", href: routes.runs(s) }, "See the runs that are here")]));
    }
    const doc = await ctx.get(`${at}/${enc(row.id)}`);
    // The server pairs a baseline's conversation with the newest change's. Opened from a change,
    // it has that one's beside it, or none.
    const change = run && run.role !== "baseline" ? null : r.q.get("change");
    if (change) doc.pair = await afterIn(ctx, change, runName, doc);
    let comparison = null;
    if (/-arm-\d+$/.test(runName)) comparison = await ctx.maybe(`/comparisons/${enc(compareOf(runName))}`);
    if (comparison && comparison.runs && comparison.runs.after && comparison.runs.after.name !== runName) comparison = null;
    const pairDoc = change ? doc.pair && doc.pair.doc : doc.pair && doc.pair.run && doc.pair.row ? await ctx.maybe(`/runs/${enc(doc.pair.run)}/rows/${enc(doc.pair.row)}`) : null;
    // Which side of a change this conversation is. Before is the baseline's and After the
    // change's, whichever of the two is opened; a conversation with no other side has neither.
    const side = !pairDoc ? null : change || (run && run.role === "baseline") ? "before" : "after";
    // The change the two belong to, asked Trace about for both: the opened run's own when it is
    // the change's, the other side's when the opened one is the baseline's.
    let pairComparison = comparison;
    if (side === "before" && /-arm-\d+$/.test(doc.pair.run)) {
      pairComparison = await ctx.maybe(`/comparisons/${enc(compareOf(doc.pair.run))}`);
      if (pairComparison && !(pairComparison.runs && pairComparison.runs.before && pairComparison.runs.before.name === runName)) pairComparison = null;
    }
    const list = await ctx.maybeAll(`/systems/${enc(s)}/comparisons`);
    if (!ctx.alive) return;
    const success = successOf(setup);
    const listed = new Set(((list && list.items) || []).map((x) => x.name));
    const seedKnown = doc.seed !== null && doc.seed !== undefined;
    const title = seedKnown ? `${doc.scenario} seed ${doc.seed}` : `${doc.scenario} try ${doc.replicate}`;
    // Its place among the run's conversations that did not resolve, and the next of them.
    const place = h("span", { class: "small", "data-piece": "place" });
    const primary = h("span", {});
    const drawPlace = (items) => {
      const failing = items.filter((x) => x.outcome !== success);
      const mine = items.findIndex((x) => x.id === row.id);
      const next = items.slice(mine + 1).concat(items.slice(0, Math.max(mine, 0))).find((x) => x.outcome !== success);
      const nth = failing.findIndex((x) => x.id === row.id);
      if (nth >= 0) place.replaceChildren(`${nth + 1} of ${failing.length} that did not resolve`); else place.remove();
      if (next) primary.replaceWith(primaryLink("Next failing conversation", ofChange(routes.conversation(s, runName, next.scenario, next.seed, next.id), change))); else primary.remove();
    };
    const tab = r.q.get("tab") === "timeline" ? "timeline" : "transcript";
    const captured = !run || !run.captured || run.captured.text !== false;
    const isBase = run && run.role === "baseline";
    const resolved = doc.outcome === success;
    const steps = doc.steps || [];
    // The step it ended at is the last one bearing that name: an agent's model calls all bear the
    // agent's name, so the first such step is not where the conversation ended.
    const stepAt = doc.ended_at ? steps.map((x) => x.name).lastIndexOf(doc.ended_at) : -1;

    const view = { ctx, s, runName, doc, pairDoc, comparison, pairComparison, side, captured, messages: null, textRead: null, timings: null, title, success,
                   opensAt: r.q.get("at") === "decided" || r.q.has("step"), landing: null, part: null };
    // Where the two sides part, and so where the page opens, is read again once their text is.
    view.place = (content, pairContent) => {
      view.part = partingStep(doc, pairDoc, content, pairContent);
      view.landing = landingOf(r.q, setup, doc, view.part);
    };
    view.place(null, null);
    const otherWords = side === "before" ? "After" : "Before";
    const sideLine = side ? h("p", { class: "lead", "data-piece": "side-line", "data-side": side },
      side === "before" ? "This is the Before side: the baseline’s conversation, on the code as it was. " : "This is the After side: the change’s conversation. ",
      `${otherWords} is the same request and the same try on ${side === "before" ? "the change" : "the baseline"}: `,
      h("a", { class: "lnk", "data-piece": "other-side", href: ofChange(routes.conversation(s, doc.pair.run, pairDoc.scenario, pairDoc.seed, pairDoc.id), comparison && comparison.name) }, `open the ${otherWords} side`), ".") : null;
    const tablist = h("div", { class: "subtabs", role: "tablist", "aria-label": "How to read this conversation" });
    const panel = h("div", { role: "tabpanel" });
    const tabsOf = [["transcript", "Transcript"], ["timeline", "Timeline"]].map(([id, words]) => {
      const b = h("button", { type: "button", role: "tab", "aria-selected": id === tab ? "true" : "false" }, words);
      b.addEventListener("click", () => {
        for (const t of tabsOf) t.setAttribute("aria-selected", t === b ? "true" : "false");
        PL.setQuery({ tab: id });
        drawTab(id);
      });
      return b;
    });
    tablist.append(...tabsOf);

    function drawTab(id) {
      panel.replaceChildren();
      if (id === "timeline") PL.drawTimeline(view, panel);
      else drawTranscript(view, panel);
    }

    // the path it took: the scenario, the agent, the tools it called, ending where it ended
    const ids = [`scenario:${doc.scenario}`];
    for (const n of ((map || {}).map || {}).nodes || []) if (n.kind === "agent") ids.push(n.id);
    for (const t of doc.tools_called || []) { const id = PL.nodeIdOf(map, t); if (id) ids.push(id); }
    const endId = doc.ended_at ? PL.nodeIdOf(map, doc.ended_at) : null;
    const ended = new Map(endId && !resolved ? [[endId, 1]] : []);

    // the tool's own line about where it ended: the step and its name, from the row's answer as given
    const toolLine = resolved ? null : h("div", { class: "verd", "data-piece": "ended-line" },
      h("p", { class: "sentence" }, doc.ended_at ? `Ended at step ${stepAt >= 0 ? stepAt + 1 : "not known"}: ${doc.ended_at}` : "No step is recorded for where it ended",
        doc.error_type ? `, with ${doc.error_type}` : "", `. The outcome was ${doc.outcome || "not recorded"}.`),
      h("span", { class: "tool" }, "Trace's steps and Prove's outcome"));

    const copyAsText = h("button", { type: "button", class: "btn2", "data-copy": "conversation" }, "Copy as text");
    copyAsText.addEventListener("click", () => {
      const lines = [title, toolLine ? toolLine.querySelector(".sentence").textContent : `${doc.outcome}`];
      const byStep = itemsByStep(view.content);
      const between = view.content ? betweenSteps(view.content, turnsOf(doc, view.content)) : new Map();
      const own = (i) => { for (const [at, item] of between.get(i) || []) lines.push(`${answeredFrom(at)}:`, `  ${item.role}: ${textOf(item) || ""}`); };
      steps.forEach((step, i) => {
        own(i);
        lines.push(`Step ${i + 1}: ${step.name} (${step.kind})`);
        for (const item of byStep.get(i) || []) { const t = textOf(item); lines.push(`  ${item.role}: ${t === null ? "" : t}`); }
      });
      own(steps.length);
      if (!steps.length && !between.size) for (const item of ofNoStep(view.content, []).values()) lines.push("written by the agent's own code:", `  ${item.role}: ${textOf(item) || ""}`);
      const tools = toolsOf(doc, view.toolsText || view.content);
      lines.push(`${tools.asked ? "The model asked for" : "Tools called"}: ${tools.names === null ? "none recorded" : tools.names.join(", ") || "none"}`, `Outcome: ${doc.outcome || "not recorded"}`);
      if (!view.content) lines.push("Text was not captured or not read, so this copies steps, tool names and the outcome.");
      PL.copyText(lines.join("\n"));
      const said = h("p", { class: "toast", role: "status" }, view.content ? "Copied this conversation as text." : "Copied its steps, tool names and outcome: its text was not read.");
      const old = document.querySelector("main .toast");
      if (old) old.remove();
      document.querySelector("main .ph").after(said);
    });

    const shown = show(ctx, "P8", "shown",
      head(crumbs(s, h("a", { href: routes.run(s, runName) }, runName)), title,
        [badge(resolved ? success : "not resolved", resolved ? "neutral" : "worse"), h("span", { class: "sp" }),
          place, copyAsText, primary]),
      sideLine,
      toolLine ? h("div", { class: "sheet" }, toolLine, callLimit(null, [doc])) : null,
      h("div", { class: "sheet" }, band([
        ["ended-at", "The step it ended at", doc.ended_at ? h("span", {}, h("code", {}, doc.ended_at), stepAt >= 0 ? h("small", {}, ` step ${stepAt + 1}`) : null) : h("span", { class: "mut" }, "no step recorded")],
        ["steps", "Steps", side ? h("span", { "data-piece": "steps-sides" }, `Before ${(side === "before" ? steps : pairDoc.steps || []).length} · After ${(side === "after" ? steps : pairDoc.steps || []).length}`)
          : h("span", {}, String(steps.length))],
        ["cost", "Cost", (doc.cost_usd === null || doc.cost_usd === undefined) && run && Number(run.cost_usd) === 0 && run.cost_usd !== null && run.cost_usd !== ""
          ? h("span", {}, money(doc.cost_usd), h("small", { "data-piece": "run-cost" }, " · its run cost ", money(run.cost_usd))) : money(doc.cost_usd)],
        ["change", "Change", comparison ? changeChip(s, comparison.name, listed.has(comparison.name)) : isBase ? h("span", {}, "the baseline") : h("span", { class: "mut" }, "no change")],
        ["run", "Run", runChip(s, runName, isBase)],
        ["scenario", "Scenario", scenarioChip(s, doc.scenario)],
        ["seed", "Seed", seedKnown ? String(doc.seed) : h("span", { class: "notrec" }, "seed not recorded")],
        ["started-by", "Started by", run ? startedBy(run.started) : h("span", { class: "mut" }, "not read")],
      ])),
      h("div", { class: "sheet" }, h("div", { class: "sh" }, "The path it took"),
        PL.pathDrawing(s, map, { ids, ended, order: ["scenario", "agent", "tool", "service"], unknown: "Unknown: the map names no part on its path." })),
      h("div", { class: "sheet" }, tablist, panel));
    if (!shown) return shown;
    if (long) ctx.maybeAll(at).then((rows) => { if (ctx.alive) { drawPlace(rows ? rows.items : []); PL.applyStopped(); } });
    else drawPlace(first.items || []);
    drawTab(tab);
    return shown;
  });

  /** The Transcript: each step of the two sides of a change beside each other, Before (the
   * baseline's) on the left and After (the change's) on the right whichever of the two was
   * opened, with where they part marked. A conversation with no other side has one column of
   * text. The text is read through each row's `content` call, with the content header on those
   * calls alone, only once this tab is opened. */
  function drawTranscript(view, panel) {
    const { ctx, doc } = view;
    const box = h("div", { "data-piece": "transcript", "data-state": "no-text" });
    panel.append(box);
    if (!view.captured) return fillTranscript(view, box, null, null);
    box.append(h("p", { class: "pad mut" }, "Reading the text from this machine…"));
    if (!view.textRead) {
      const mine = PL.call(ctx, "GET", `/runs/${enc(view.runName)}/rows/${enc(doc.id)}/content`, { content: true }).then(
        (content) => {
          // Text that was not captured is a 200 with `captured: false`, no
          // items, and the setup key that turns capture on.
          if (content && content.captured === false) { view.setting = content.setting || null; return null; }
          view.messages = errorMessages(content); view.content = content; return content;
        },
        () => null);
      const theirs = view.side && doc.pair
        ? PL.call(ctx, "GET", `/runs/${enc(doc.pair.run)}/rows/${enc(doc.pair.row)}/content`, { content: true }).then(
          (content) => (content && content.captured === false ? null : content), () => null)
        : Promise.resolve(null);
      view.textRead = Promise.all([mine, theirs, wholeText(view, Promise.all([mine, theirs]))]);
    }
    view.textRead.then(([content, pairContent]) => { if (ctx.alive && box.isConnected) fillTranscript(view, box, content, pairContent); });
  }

  /** The two sides' text read whole, for a transcript opened at one of its steps: what a tool
   * gave back is the last of a long prompt, which the transcript's own reading cuts. So is a call
   * the last of a long message, so it is read whole too where that reading cut one of a model's. */
  async function wholeText(view, read) {
    const { ctx, doc } = view;
    if (!view.opensAt && !(await read).some((content) => content && (content.items || []).some((item) => item && item.role === "output" && cutShort(item)))) return;
    const whole = (run, row) => PL.call(ctx, "GET", `/runs/${enc(run)}/rows/${enc(row)}/content`, { content: true, query: { max_bytes: CONTENT_MOST } })
      .then((content) => (content && content.captured === false ? null : content), () => null);
    const [mine, theirs, system] = await Promise.all([whole(view.runName, doc.id), view.side && doc.pair ? whole(doc.pair.run, doc.pair.row) : null,
      ctx.maybe(`/systems/${enc(view.s)}`)]);
    view.whole = { mine, theirs, demo: !!(system && system.demo) };
  }

  /** The names an argument that gives a call's reason goes by. */
  const REASON = /^(reason|why|rationale|justification|explanation)$/i;

  /** Why an agent called the tool at `step`, in its own words, and what it called it with: the
   * text of the model call before it. The words are what it wrote beside the call; the reason is
   * the one it gave the tool, where the tool asks for one. `null` when that text was not read. */
  function reasonOf(doc, content, step) {
    const steps = doc.steps || [];
    let from = step - 1;
    while (from >= 0 && steps[from].kind === "tool") from -= 1;
    const told = toldIn(content);
    const said = ((content && content.items) || []).filter((item) => item && item.step === from && item.role === "output" && !told.has(item)).map(textOfItem).filter((text) => text !== null);
    if (!said.length) return null;
    const name = String(steps[step].name);
    const lines = said.join("\n").replace(/^\s*(assistant|agent)\s*:\s*/i, "").split("\n");
    const call = lines.find((line) => line.trim().startsWith(`${name}(`));
    const words = lines.filter((line) => !/^\s*[A-Za-z_][\w.]*\(.*\)\s*$/.test(line)).join("\n").trim();
    let given = null;
    if (call) { try { given = JSON.parse(call.trim().slice(name.length + 1, -1)); } catch (e) { given = null; } }
    const pairs = given && typeof given === "object" && !Array.isArray(given) ? Object.entries(given) : [];
    const plain = (value) => (typeof value === "string" ? value : JSON.stringify(value));
    return { words: isJson(words) ? "" : words, reason: pairs.filter(([key, value]) => REASON.test(key) && typeof value === "string" && value.trim()).map(([, value]) => value).join(" "),
      others: pairs.filter(([key]) => !REASON.test(key)).map(([key, value]) => `${key}: ${plain(value)}`) };
  }

  /** Under the call a transcript is opened at: why the agent made it, and what came back. */
  function aboutTheCall(view) {
    const { doc, landing, whole } = view;
    if (!whole || !whole.mine || landing.why !== "call") return null;
    const line = (piece, label, text) => h("p", { class: "aboutcall", "data-piece": piece }, h("span", { class: "strong" }, label), text);
    const why = reasonOf(doc, whole.mine, landing.step);
    const back = resultOf(whole.mine, landing.step);
    return [
      why && why.words ? line("call-why", "Why it made this call, in its own words: ", why.words) : null,
      why && why.reason ? line("call-reason", "The reason it gave the tool, in its own words: ", why.reason) : null,
      why && !why.words && !why.reason ? line("call-why", "Why it made this call: ", "it wrote nothing beside it.") : null,
      why && why.others.length ? line("call-with", "It called the tool with: ", why.others.join(" · ")) : null,
      back ? line("call-result", whole.demo ? "What the tool gave back (the sample tool’s own output, which is sample data): " : "What the tool gave back: ", back) : null];
  }

  /** Beside the call a transcript is opened at: what the other side did with the same message of
   * the customer. Two conversations that took different steps are at different messages by the
   * same step number, so the other side's own step of that number is folded under it. `null`
   * where the two sides' text does not say which message they are at. */
  function sameMessage(view) {
    const { doc, pairDoc, side, landing, whole } = view;
    if (!side || !pairDoc || !whole || !whole.mine || !whole.theirs) return null;
    const mine = turnsOf(doc, whole.mine);
    const theirs = turnsOf(pairDoc, whole.theirs);
    const bare = betweenSteps(whole.mine, mine).get(mine.length);
    const turn = landing.step < mine.length ? mine[landing.step] : bare ? bare[0][0] : mine[mine.length - 1] || 0;
    const other = theirs[landing.step];
    if (landing.why !== "call" && (other === undefined || other === turn)) return null;
    const label = side === "after" ? "Before" : "After";
    const at = `customer message ${turn + 1}`;
    const answered = theirs.length || ofNoStep(whole.theirs, theirs).size;
    if (!answered || turn > lastTurn(whole.theirs, theirs)) {
      return { turn: other, block: h("p", { class: "aboutcall", "data-piece": "same-message" }, `${label} had ended by ${at}: its outcome was `, h("code", {}, pairDoc.outcome || "not recorded"), ".") };
    }
    const told = sideOf(pairDoc, whole.theirs, theirs, turn);
    if (told.customer === null && told.reply === null) return null;
    return { turn: other, block: h("div", { class: "samemessage", "data-piece": "same-message", "data-turn": turn },
      h("p", { class: "k" }, `${label}, at the same point: ${at}`),
      told.customer !== null ? h("p", { class: "turnline", "data-piece": "same-customer" }, h("span", { class: "strong" }, "Customer: "), told.customer) : null,
      told.tools.map((tool) => h("p", { class: "toolline" }, "→ ", h("code", {}, tool.name))),
      told.reply !== null ? h("p", { class: "turnline", "data-piece": "same-reply" }, h("span", { class: "strong" }, "Agent: "), h("span", { class: "replytext" }, told.reply.replace(/\*\*/g, "")), told.own ? ownCode() : null)
        : h("p", { class: "mut" }, told.silent ? "The agent wrote no reply in words to it." : `The model wrote no reply to it. ${NOT_KEPT}`)) };
  }

  function errorMessages(content) {
    const out = new Map();
    for (const item of (content && content.items) || []) {
      if (item.role !== "error" || !item.span_id) continue;
      const text = textOf(item);
      if (text !== null) out.set(item.span_id, text);
    }
    return out;
  }

  function textOf(item) {
    const c = item.content !== undefined ? item.content : item;
    if (c === null || c === undefined) return null;
    if (typeof c === "string") return c;
    return typeof c.text === "string" ? c.text : null;
  }

  function fillTranscript(view, box, content, pairContent) {
    const { doc, pairDoc, side } = view;
    box.replaceChildren();
    const steps = doc.steps || [];
    const other = (pairDoc && pairDoc.steps) || [];
    const [mineRead, theirsRead] = view.whole ? [view.whole.mine || content, view.whole.theirs || pairContent] : [content, pairContent];
    view.toolsText = mineRead;
    view.place(mineRead, theirsRead);
    const first = view.part;
    const byStep = itemsByStep(content);
    const theirByStep = itemsByStep(pairContent);
    const turn = (item) => {
      const text = textOf(item);
      const c = item.content !== undefined ? item.content : item;
      return h("div", { class: "turn" }, h("span", { class: "who" }, ownWords(item) ? "written by the agent's own code" : item.role),
        h("div", { class: "content", "data-piece": "content" }, text === null ? "" : text),
        c && c.truncated ? h("div", { class: "cut", "data-piece": "truncated" }, typeof c.truncated === "string" ? `cut: ${c.truncated}` : "cut: the local server sends at most a set size of each text, and this one was longer") : null);
    };
    box.dataset.state = content ? "text" : "no-text";
    if (side) box.dataset.side = side;
    if (content) box.append(h("p", { class: "pad soft" }, "this text is read from your own disk and does not leave this machine"));
    else box.append(h("p", { class: "pad soft" }, "Text was not captured for this run, so only its steps, tools and outcome are shown. ",
      `${view.setting || "[capture] content"} = true in poisson.toml turns text on.`));
    // Where each side's answer to the customer's next message starts. The two sides reach it at
    // steps of their own, so a row holds the same step number and not always the same message. A
    // message that the agent's own code answered in no step stands between the steps around it.
    const between = (held, text) => (text ? betweenSteps(text, turnsOf(held, text)) : new Map());
    const mineBetween = between(doc, content);
    const theirBetween = between(pairDoc, pairContent);
    const mark = (at) => h("p", { class: "turnmark", "data-piece": "next-message" }, answeredFrom(at));
    const bareCell = (held) => held.map(([at, item]) => [at > 0 ? mark(at) : null, turn(item)]);
    const starts = (held, text, bare) => {
      const turns = (side || bare.size) && text ? turnsOf(held, text) : [];
      return (i) => [bareCell(bare.get(i) || []),
        i < turns.length && turns[i] !== (i > 0 ? turns[i - 1] : 0) ? mark(turns[i]) : null];
    };
    const mineStarts = starts(doc, content, mineBetween);
    const theirStarts = starts(pairDoc, pairContent, theirBetween);
    const beside = view.landing ? sameMessage(view) : null;
    // One cell of a side: the opened conversation's with its text; the other side's with its
    // text where it was read, else its step alone.
    const mineCell = (i) => {
      const step = steps[i];
      return h("div", { "data-step": i, "data-part": i === first ? "true" : null, "data-marked": view.landing && i === view.landing.step ? "true" : null },
        i === first ? h("p", { class: "partmark", "data-piece": "they-part" }, side ? "They part here: from this step the two conversations go different ways."
          : "They part here: from this step the baseline's conversation goes another way.") : null,
        mineStarts(i),
        step ? [h("div", {}, h("code", {}, step.name), " ", h("span", { class: "mut" }, step.kind)), view.landing && i === view.landing.step ? aboutTheCall(view) : null,
          (byStep.get(i) || []).map(turn)] : h("span", { class: "mut" }, "no step"));
    };
    const theirCell = (i) => {
      const theirs = other[i];
      if (beside && i === view.landing.step) {
        return h("div", { "data-pair-step": i, "data-part": i === first ? "true" : null }, beside.block,
          bareCell((theirBetween.get(i) || []).filter(([at]) => String(at) !== beside.block.dataset.turn)),
          theirs ? h("details", { "data-piece": "own-step" }, h("summary", {}, `Its own step ${i + 1}, `, h("code", {}, theirs.name),
            Number.isInteger(beside.turn) ? `, at customer message ${beside.turn + 1}` : ""), (theirByStep.get(i) || []).map(turn)) : null);
      }
      return h("div", { "data-pair-step": i, "data-part": i === first ? "true" : null }, theirStarts(i),
        theirs ? [h("div", {}, h("code", {}, theirs.name), " ", h("span", { class: "mut" }, theirs.kind)), (theirByStep.get(i) || []).map(turn)]
          : h("span", { class: "mut" }, pairDoc ? "no step" : "no baseline conversation is paired with this one"));
    };
    const opened = h("small", { class: "openedmark", "data-piece": "opened" }, " · the one you opened");
    const heads = !side ? ["This conversation", "The baseline's"]
      : [["Before · the baseline", side === "before" ? opened : null], ["After · the change", side === "after" ? opened : null]];
    const grid = h("div", { class: "three" },
      h("div", { class: "hd" }, "Step"), h("div", { class: "hd", "data-column": side ? "before" : "this" }, heads[0]), h("div", { class: "hd", "data-column": side ? "after" : "pair" }, heads[1]));
    const placed = new Set([...mineBetween.values()].flat().map(([, item]) => item));
    const above = (byStep.get("none") || []).filter((item) => !placed.has(item));
    if (above.length) grid.append(h("div", { class: "whole" }, above.map(turn)));
    const most = Math.max(steps.length, other.length);
    const n = Math.max(most, ...[...mineBetween.keys(), ...theirBetween.keys()].map((at) => at + 1));
    for (let i = 0; i < n; i += 1) {
      const cells = side === "before" ? [mineCell(i), theirCell(i)] : side === "after" ? [theirCell(i), mineCell(i)] : [mineCell(i), theirCell(i)];
      grid.append(h("div", { class: "st" }, i < most ? `Step ${i + 1}` : ""), ...cells);
    }
    const named = (tools) => (tools.names === null ? "none recorded" : tools.names.length ? tools.names.map((t, i) => [i ? ", " : "", h("code", {}, t)]) : "none");
    const [mineTools, theirTools] = [toolsOf(doc, mineRead), toolsOf(pairDoc, theirsRead)];
    const sideWords = (label, held) => {
      const tools = held === doc ? mineTools : theirTools;
      return [h("span", { class: "k" }, `${label}: `), tools.asked ? "the model asked for " : "tools called ", named(tools), " · outcome ", h("code", {}, held.outcome || "not recorded")];
    };
    box.append(grid, side
      ? h("p", { class: "pad soft", "data-piece": "sides-ended" }, sideWords("Before", side === "before" ? doc : pairDoc), h("br"), sideWords("After", side === "after" ? doc : pairDoc))
      : h("p", { class: "pad soft" }, mineTools.asked ? "The model asked for: " : "Tools called: ", named(mineTools), " · outcome ", h("code", {}, doc.outcome || "not recorded")));
    const at = grid.querySelector('[data-marked="true"]');
    if (at) {
      grid.before(landedLine(view.landing, steps[view.landing.step]));
      at.scrollIntoView({ block: "start" });
    }
    PL.applyStopped();
  }

  /** The line that stays above a transcript opened at one of its steps: which step, why it is
   * the one, and the way back to the top of the page. */
  function landedLine(landing, step) {
    const top = h("button", { type: "button", class: "lnk linkbtn", "data-piece": "to-top" }, "Back to the top ↑");
    top.addEventListener("click", () => window.scrollTo(0, 0));
    return h("div", { class: "landed", "data-piece": "landed", "data-step": landing.step, "data-why": landing.why },
      h("span", {}, `Opened at step ${landing.step + 1}`,
        landing.why === "call" ? [", the call that decided the outcome: ", h("code", {}, step.name)] : landing.why === "part" ? ", where the two sides part" : ""), top);
  }

  // ================================================================== Setup

  PL.page("P10", async (ctx, r) => {
    const s = r.system;
    let setup;
    try {
      setup = await ctx.get(`/systems/${enc(s)}/setup`);
    } catch (e) {
      if (notFound(e)) {
        return show(ctx, "P10", "no-file", head([], "Setup"),
          empty("No poisson.toml in this folder.", ["poisson.toml is the setup file: how Poisson calls your system, its scenarios, what counts as an outcome, and the cap. poisson setup proposes one from your code."],
            copyButton("poisson setup", {})));
      }
      if (e instanceof CallError && e.status >= 500) return error(ctx, "P10", "Setup", { state: "unreadable", heading: "poisson.toml could not be read.", sentence: "Each call the page tried is below. poisson doctor says what is wrong." });
      throw e;
    }
    const changes = await ctx.maybe(`/systems/${enc(s)}/setup/changes`, { limit: 200 }, { items: [] });
    if (!ctx.alive) return;
    if (changes && Array.isArray(changes.applied) && changes.applied.length) {
      // Reading the changes moved a cited line in the file: the file shown is the one read after it.
      try { setup = await ctx.get(`/systems/${enc(s)}/setup`); } catch (e) { /* the file as first read is shown */ }
      if (!ctx.alive) return;
    }
    const pending = (changes && changes.items) || [];
    const problems = setup.problems || [];
    const behind = setup.behind;
    const pageState = problems.length ? "invalid" : behind === null || behind === undefined ? "not-known" : behind > 0 || pending.length ? "behind" : "up-to-date";
    const parts = [];
    if (pageState === "invalid") {
      // Does not validate: the line, the key, one sentence, and nothing else until it does.
      return show(ctx, "P10", pageState, head([], "Setup", [badge("does not validate", "worse"), h("span", { class: "sp" }), copyButton("poisson setup", {})]),
        h("div", { class: "callout" }, h("b", {}, "poisson.toml does not validate"),
          h("ul", {}, problems.map((p) => h("li", {}, `line ${p.line} · `, h("code", {}, p.key), ` · ${p.sentence}`)))));
    }
    let badgeWord = null;
    if (pageState === "behind") {
      badgeWord = badge(`${behind || pending.length} behind`, "worse");
      parts.push(h("p", { class: "lead", "data-lead": true }, "poisson.toml tells Poisson how to call your system and what to measure. Poisson checks it against the repo when the chat opens, before any plan, and in the pull request run. These are the changes it proposes; being behind never blocks a run."));
      pending.forEach((change, i) => parts.push(setupChange(ctx, s, change, i === 0, setup)));
    } else if (pageState === "up-to-date") {
      badgeWord = badge("up to date", "neutral");
      parts.push(h("p", { class: "lead", "data-lead": true }, "poisson.toml is up to date with this repo. ", setup.checked_at ? h("span", { class: "soft" }, "Checked ", when(setup.checked_at), ".") : null));
    } else if (pageState === "not-known") {
      badgeWord = badge("not known", "outline");
      parts.push(h("p", { class: "lead", "data-lead": true }, "Whether poisson.toml is behind this repo is not known. Poisson cannot yet check poisson.toml against this repo in this version."));
    }
    parts.unshift(h("div", { class: "sheet" }, band([
      // The time a person accepted a file is said only of the file as it stands: the digest the
      // lab holds as accepted is this file's. A file edited since is not the accepted one.
      ["accepted", "Accepted", !setup.accepted_at ? h("span", { class: "mut" }, "not recorded")
        : setup.accepted_sha256 === setup.sha256 ? when(setup.accepted_at)
          : h("span", { class: "mut", "data-piece": "not-accepted" }, "not accepted as it stands")],
      ["checked", "Last checked against this repo", setup.checked_at ? when(setup.checked_at) : h("span", { class: "mut" }, "not checked")],
      // Up to date is said by the badge and the line above the band; the band says it only otherwise.
      behind === 0 ? null : ["behind", "Behind this repo", behind === null || behind === undefined ? h("span", { class: "notrec" }, "not known") : `${behind} behind`],
    ].filter(Boolean))));
    const system = await ctx.maybe(`/systems/${enc(s)}`);
    if (!ctx.alive) return;
    parts.push(decisions(setup));
    if (system && system.demo) {
      parts.push(h("p", { class: "pad small soft", "data-piece": "demo-setup-note" }, "On this demo: its two runs replay recordings, so they spend $0 whatever the cap, and play each request as many times as the recording holds. ",
        h("code", {}, "replicates"), " under ", h("code", {}, "[sweep]"), " in the file is the setting for a run that calls a model."));
    }
    if (typeof setup.text === "string") {
      const file = h("details", { class: "sheet", "data-piece": "file" }, h("summary", { class: "sh" }, "Open the file: poisson.toml as it is"),
        h("pre", { class: "diff" }, numberedFile(setup.text)));
      parts.push(file);
    }
    parts.push(paidLine("One setup the team shares."));
    return show(ctx, "P10", pageState, head([], "Setup", [badgeWord, h("span", { class: "sp" }), copyButton("poisson setup", {})]), parts);
  });

  function numberedFile(text) {
    return String(text).split("\n").map((line, i) => h("span", {}, h("i", { class: "lineno", "aria-hidden": "true" }, String(i + 1)), line || " "));
  }

  /** Where a decision is written: the `file:line` its line cites; with none, its own line of
   * the setup file; with neither, that none is given. */
  function cite(value, line) {
    if (value) return h("code", {}, value);
    if (typeof line === "number") return h("code", {}, `poisson.toml:${line}`);
    return h("span", { class: "mut" }, "no file and line given");
  }

  /** An outcome word, or a list of them as the setup file gives `failure`, each in its own code. */
  function outcomeWords(value) {
    const words = Array.isArray(value) ? value : value ? [value] : [];
    if (!words.length) return h("code", {}, "");
    return words.map((word, i) => [i ? ", " : "", h("code", {}, String(word))]);
  }

  /** A rule in words: for which requests, and what it reads of the conversation. */
  function ruleWords(rule) {
    const who = Array.isArray(rule.scenarios) && rule.scenarios.length ? [rule.scenarios.map((id, i) => [i ? ", " : "", h("code", {}, String(id))]), ": "] : "any request: ";
    const value = rule.value === null || rule.value === undefined ? null : h("code", {}, String(rule.value));
    if (rule.when === "tool_called" && value) return [who, "the agent called ", value];
    if (rule.when === "result_contains" && value) return [who, "its last reply holds ", value];
    if (rule.when === "ended" && value) return [who, "the customer ended it, ", value];
    return [who, h("code", {}, String(rule.when)), value ? [" ", value] : null];
  }

  function decisions(setup) {
    const p = setup.parsed || {};
    const entry = p.entry || {};
    const scen = p.scenarios || {};
    const out = p.outcomes || {};
    const cap = p.cap || {};
    const at = p.lines || {};
    const model = p.model && (p.model.requested || p.model.client) ? p.model : null;
    // An entry that is a conversation holds its function as the turn target, with the place in
    // the code the file cites for the agent.
    const called = entry.target || entry.turn_target;
    return h("div", { class: "sheet" }, h("div", { class: "sh" }, "The decisions in poisson.toml"),
      h("dl", { class: "rows", "data-piece": "decisions" },
        h("dt", {}, "How the system is called"), h("dd", {}, called ? h("code", {}, String(called)) : "not given", " · ", cite(entry.cite, at.entry),
          !entry.cite && entry.place ? [" · ", h("code", {}, String(entry.place))] : null),
        model ? [h("dt", {}, "The model it calls"), h("dd", {}, model.requested ? h("code", {}, String(model.requested)) : "not given", " · ", cite(null, at.model),
          model.client ? [" · client ", h("code", {}, String(model.client))] : null)] : null,
        h("dt", {}, "Its scenarios"), h("dd", {}, plural((scen.ids || []).length, "scenario"), ": ", (scen.ids || []).map((id, i) => [i ? ", " : "", h("code", {}, id)]), " · ", cite(scen.cite, at.scenarios)),
        h("dt", {}, "What counts as an outcome"), h("dd", {},
          h("div", {}, "success ", outcomeWords(out.success), " · failure ", outcomeWords(out.failure), " · otherwise ", outcomeWords(out.default), " · ", cite(out.cite, at.outcomes)),
          (out.rules || []).length ? h("div", { class: "small soft", "data-piece": "rules-order" }, "The first rule that matches decides, in this order:") : null,
          (out.rules || []).map((rule) => h("div", { "data-piece": "rule" }, ruleWords(rule), " gives ", h("code", {}, rule.outcome), " · ", cite(rule.cite, rule.line)))),
        h("dt", {}, "The cap"), h("dd", {}, cap.cap_usd ? [`$${cap.cap_usd} a run`, h("small", { "data-piece": "cap-note" }, " · the most a run that calls a model may spend")] : "not given", " · ", cite(cap.cite, at.cap))));
  }

  function setupChange(ctx, s, change, first, setup) {
    const accept = h("button", { type: "button", class: first ? "btn" : "btn2", "data-primary": first ? true : null }, "Accept");
    const skip = h("button", { type: "button", class: "btn2" }, "Skip");
    accept.addEventListener("click", async () => {
      if (accept.disabled) return;
      accept.disabled = true; skip.disabled = true;
      // The accept names the file this change was shown against, so a file that has changed
      // since is refused and nothing is written.
      const shown = setup && typeof setup.sha256 === "string" ? { setup_sha256: setup.sha256 } : undefined;
      try {
        await ctx.post(`/systems/${enc(s)}/setup/changes/${enc(change.id)}/accept`, shown, { lean: true });
      } catch (e) {
        if (e instanceof CallError && e.status === 409 && (e.reason === "setup_unaccepted" || e.reason === "setup_changed")) {
          // Nothing was written. The server's sentence says why, and names the command that
          // accepts the whole file when no person has accepted it as it stands.
          const next = e.doc && typeof e.doc.next === "string" ? e.doc.next : null;
          accept.closest(".sheet").appendChild(h("p", { class: "callout", role: "status", "data-piece": "accept-refused" },
            e.sentence || "This change was not accepted.", next ? [" ", copyButton(next, {})] : null));
          skip.disabled = false;
          return;
        }
      }
      PL.render();
    });
    skip.addEventListener("click", async () => {
      if (skip.disabled) return;
      const yes = await PL.ask("Skip this proposed change? poisson.toml stays as it is, and the check may propose it again.", "Skip the change", "Keep it");
      if (!yes) return;
      accept.disabled = true; skip.disabled = true;
      try { await ctx.post(`/systems/${enc(s)}/setup/changes/${enc(change.id)}/skip`, undefined, { lean: true }); } catch (e) { /* read again below */ }
      PL.render();
    });
    const hunk = typeof change.hunk === "string" ? change.hunk.split("\n")
      : change.hunk ? [].concat(String(change.hunk.old || "").split("\n").map((l) => "-" + l), String(change.hunk.new || "").split("\n").map((l) => "+" + l)) : [];
    // The evidence: findings, each `{what, value, cited}` with `cited` a list of `file:line`; the
    // first is the sentence of what moved. A finding given as `{file, line}` is read too.
    const evidence = (change.evidence || []).filter((e) => e && typeof e === "object");
    const placesOf = (e) => (Array.isArray(e.cited) ? e.cited.filter((c) => typeof c === "string")
      : e.file !== undefined && e.file !== null ? [`${e.file}${e.line === undefined || e.line === null ? "" : ":" + e.line}`] : []);
    const lead = evidence[0];
    const said = lead && typeof lead.value === "string" ? lead.value : null;
    const places = lead && Array.isArray(lead.cited) ? placesOf(lead) : [...new Set(evidence.flatMap(placesOf))];
    return h("div", { class: "sheet", "data-setup-change": change.id },
      h("div", { class: "sh" }, change.alters === "graph" ? "This change changes the map" : "This change changes what your results mean",
        places.length ? h("small", {}, "found at ", places.map((place, i) => [i ? ", " : "", h("code", {}, place)])) : null),
      said ? h("p", { class: "pad soft", "data-piece": "evidence" }, said) : null,
      h("pre", { class: "diff" }, hunk.map((line) => h("span", { class: line.startsWith("+") && !line.startsWith("+++") ? "add" : line.startsWith("-") && !line.startsWith("---") ? "rm" : null }, line || " "))),
      h("div", { class: "pad acts" }, accept, skip));
  }

  // ================================================================== Systems on this machine

  PL.page("P11", async (ctx, r) => {
    const list = await ctx.all("/systems");
    if (!ctx.alive) return;
    const items = list.items || [];
    if (!items.length) {
      return show(ctx, "P11", "nothing-set-up", head([], "Systems on this machine"),
        empty("Nothing set up on this machine.", ["A system appears here once poisson has been run in its folder. Run poisson in your project's folder to set one up."],
          copyButton("poisson", {})));
    }
    const look = items.filter((x) => x.problem || (x.latest && x.latest.verdict === "worse") || (typeof x.setup_behind === "number" && x.setup_behind > 0));
    const first = look[0];
    const why = (x) => x.problem ? problemWords(x.problem) : x.latest && x.latest.verdict === "worse" ? ["got worse in ", h("code", {}, x.latest.name), " ", when(x.latest.created_at)] : `poisson.toml is ${x.setup_behind} behind`;
    return show(ctx, "P11", "systems", head([], "Systems on this machine", [h("span", { class: "sp" }),
        first && !first.problem ? primaryLink(`Open ${first.name}`, routes.changes(first.name)) : null]),
      h("p", { class: "lead", "data-lead": true, "data-piece": "needs-a-look" }, look.length
        ? [`${look.length} of ${items.length} ${look.length === 1 ? "needs" : "need"} a look: `, h("b", {}, first.name), " ", why(first), "."]
        : "Nothing on this machine needs a look."),
      h("div", { class: "sheet" }, h("div", { class: "scroll" }, h("table", {},
        h("thead", {}, h("tr", {}, ["System", "State", "Baseline", "Latest change", "When"].map((t) => h("th", {}, t)))),
        h("tbody", {}, items.map((x) => h("tr", { "data-row": x.name },
          h("td", {}, x.problem ? h("b", {}, x.name) : h("a", { class: "lnk", href: routes.changes(x.name) }, x.name)),
          h("td", {}, x.problem ? h("span", {}, problemWords(x.problem)) : x.state ? x.state.replace(/_/g, " ") : h("span", { class: "mut" }, "not known")),
          h("td", {}, x.baseline ? h("code", {}, x.baseline.name) : h("span", { class: "mut" }, "none yet")),
          h("td", {}, x.latest ? [h("code", {}, x.latest.name), " ", x.latest.verdict ? badge(x.latest.verdict, PL.toneOf(x.latest.verdict)) : null] : h("span", { class: "mut" }, "none yet")),
          h("td", {}, when((x.latest && x.latest.created_at) || x.created_at)))))))));
  });

  function problemWords(problem) {
    if (problem === "folder_missing") return "its folder is missing, so it could not be read";
    if (problem === "no_setup") return "its folder has no poisson.toml, so it could not be read";
    return `it could not be read (${problem})`;
  }

  // ================================================================== Poisson Cloud

  //: What Poisson Cloud adds, each beside what the open lab does without it, and the page of the
  //: lab it is tied to.
  const CLOUD_ROWS = [
    ["Changes", "A timeline of every change from every machine and pull request, over 30 days.", "changes", "This machine's last 10 changes."],
    ["A change", "A printable memo for this change.", "changes", "The verdict and its evidence, on this machine."],
    ["Setup", "One setup the team shares.", "setup", "You review each proposed change yourself."],
    ["Pull requests", "The hosted report; the comment's text; every pull request's verdict in one list.", null, "A commit status, a summary and a result file."],
    ["The chat", "A line saying what happened elsewhere.", null, "The last 10 changes, through verdict and /cloud."],
    ["On a schedule", "Provider drift detection, with alerts.", null, "Nothing."],
  ];

  //: Where signing in to Poisson Cloud starts (the contract's cloud-feature `next`).
  const CLOUD_PAGE = "https://poissonlabs.ai/platform/";

  PL.page("P12", async (ctx, r) => {
    const list = await ctx.maybeAll("/systems", undefined, { items: [] });
    if (!ctx.alive) return;
    const items = (list && list.items) || [];
    const asked = r.q.get("system");
    const s = asked && items.some((x) => x.name === asked) ? asked : null;
    const pageState = items.length ? "signed-out" : "nothing-set-up";
    return show(ctx, "P12", pageState, head([], "Poisson Cloud", [badge("not signed in", "outline"), h("span", { class: "sp" })]),
      h("p", { class: "lead", "data-lead": true }, "The open lab shows you the tools and teaches them, on your machine. Poisson Cloud keeps your results and shares them with your team. Signing in happens on the Poisson Cloud page; this page makes no call to Poisson."),
      h("div", { class: "sheet" }, h("div", { class: "scroll" }, h("table", {},
        h("thead", {}, h("tr", {}, ["Where", "With Poisson Cloud", "The open lab, without it"].map((t) => h("th", {}, t)))),
        h("tbody", {}, CLOUD_ROWS.map(([page, words, where, here]) => h("tr", { "data-row": where || page.toLowerCase().replace(/ /g, "-") },
          h("td", {}, s && pageState !== "nothing-set-up" && where ? h("a", { class: "lnk", href: where === "setup" ? routes.setup(s) : routes.changes(s) }, page) : page),
          h("td", { class: "wrap" }, words),
          h("td", { class: "wrap soft" }, here)))))),
        h("p", { class: "pad", "data-piece": "what-leaves" }, "Signing in sends nothing from this machine. In this version your results, prompts, outputs and keys stay on your disk.")),
      h("div", { class: "acts" }, h("a", { class: "btn", "data-primary": true, "data-elsewhere": true, href: CLOUD_PAGE, rel: "noopener" }, "Open the Poisson Cloud page"),
        h("a", { class: "btn2", href: "mailto:work@poissonlabs.ai?subject=Poisson%20Cloud%20access" }, "Ask for access")));
  });

  // ================================================================== no page at this address

  PL.page("none", async (ctx, r) => {
    const list = await ctx.maybeAll("/systems", undefined, { items: [] });
    if (!ctx.alive) return;
    const items = (list && list.items) || [];
    const s = r.system && items.some((x) => x.name === r.system) ? r.system : items.length ? items[0].name : null;
    return show(ctx, "none", "not-found", head([], "No page at this address"),
      empty("There is no page at this address.", ["The address may be mistyped, or name a page of a later version of the lab."],
        s ? h("a", { class: "btn", href: routes.changes(s) }, "Changes") : h("a", { class: "btn", href: routes.systems() }, "Systems")));
  });
})();
