/* The system map page, on the hooks the map's tests read.
 *
 * The drawing is the change library's own map as `/systems/{system}/map` carries it: every node
 * of `map.nodes` and every edge of `map.edges` once, and each scenario with an edge to each part
 * its recorded runs reached. The layout is this script's own and the same map gives the same
 * drawing every time. What a click lights is the change library's walk
 * (`/systems/{system}/downstream`), never the page's own reading of edges.
 */
(function () {
  "use strict";

  const PL = window.PL;
  const { h, svg, enc, routes, show, head, badge, toneOf, copyButton, planButton, partChip, scenarioChip, changeChip, when, plural, CallError } =
    Object.assign({}, PL, { routes: PL.routes, CallError: PL.CallError });

  const NO_SUCH_PART = "No part of that name is on the map.";
  const NONE_HERE = "None of the changes measured on this machine touched or reached this part.";
  const KEEPS_TEN = "The lab keeps the last 10 changes measured here.";
  const NOT_A_VERDICT = "A commit count says where the code moves, not whether it got worse. Only a measured change says that.";
  const WINDOW = "commits in the last 30 days, from this repo's own git log";
  const NO_COMMITS = "No commits touched a part's files in the last 30 days.";

  const COLUMN_OF = { scenario: "scenarios", agent: "agents", prompt: "agents", model: "agents", tool: "tools", service: "services" };
  const COLUMNS = ["scenarios", "agents", "tools", "services", "other"];
  const HEADS = { scenarios: "Scenarios", agents: "Agents", tools: "Tools", services: "Services", other: "Other" };
  const PLURALS = { memory: "memories", index: "indexes" };
  const W = 196;
  const GAP = 72;
  const HH = 48;
  const VGAP = 14;
  const TOP = 34;
  const LEFT = 18;

  function kindPlural(kind, n) { return n === 1 ? kind : PLURALS[kind] || kind + "s"; }
  function columnOf(kind) { return COLUMN_OF[kind] || "other"; }

  function styleOf(edge) {
    if (edge.stale) return "dotted";
    if (!(edge.origins || []).some((o) => o && o.origin === "declared")) return "dashed";
    return "solid";
  }

  PL.page("P9", async (ctx, r) => {
    const s = r.system;
    let doc;
    try {
      doc = await ctx.get(`/systems/${enc(s)}/map`);
    } catch (e) {
      if (e instanceof CallError && e.status === 404 && ["folder_missing", "no_setup"].includes(e.reason)) {
        return show(ctx, "P9", "no-setup", head([], "System map"),
          PL.empty("No poisson.toml in this folder", ["The map is drawn from poisson.toml and the runs recorded here. Run poisson in this folder and it proposes one from your code."],
            copyButton("poisson", {})));
      }
      throw e;
    }
    const system = await ctx.maybe(`/systems/${enc(s)}`);
    if (!ctx.alive) return;
    const files = r.q.getAll("files");
    let unmatched = 0;
    if (files.length) {
      try {
        const answer = await ctx.post(`/systems/${enc(s)}/downstream`, { ask: "files", files });
        const counts = answer && answer.downstream && answer.downstream.counts;
        unmatched = counts && typeof counts.unmatched_no_node === "number" ? counts.unmatched_no_node : 0;
      } catch (e) {
        unmatched = 0;
      }
    }
    if (!ctx.alive) return;
    return drawPage(ctx, r, doc, system, unmatched);
  });

  function drawPage(ctx, r, doc, system, unmatched) {
    const s = r.system;
    const map = doc.map || {};
    const nodes = map.nodes || [];
    const parts = nodes.filter((n) => n.kind !== "scenario");
    const scenarioNodes = nodes.filter((n) => n.kind === "scenario");
    const facts = doc.nodes || {};
    const byId = new Map(nodes.map((n) => [n.id, n]));
    const rows = new Map((map.scenarios || []).map((x) => [x.scenario, x]));
    const hasBaseline = !!(system && system.baseline);
    const view = { ctx, r, s, doc, map, nodes, parts, facts, byId, rows, hasBaseline, mode: r.q.get("view") === "changes" ? "changes" : "structure",
                   selected: null, kind: null, answer: null, asked: new Map(), elements: new Map(), edges: [] };

    // the lead: the parts by kind, from the map
    const tally = new Map();
    for (const n of nodes) tally.set(n.kind, (tally.get(n.kind) || 0) + 1);
    const order = ["scenario", "agent", "tool", "service", ...[...tally.keys()].filter((k) => !["scenario", "agent", "tool", "service"].includes(k))];
    const said = order.map((k) => `${tally.get(k) || 0} ${kindPlural(k, tally.get(k) || 0)}`);
    const lead = h("p", { class: "lead", "data-lead": true }, `This map has ${said.slice(0, -1).join(", ")} and ${said[said.length - 1]}, as the change library reads poisson.toml and the runs recorded here.`);

    const asked = r.q.get("part");
    const notOnMap = asked !== null && !parts.some((p) => p.id === asked);
    const declaredNothing = Object.keys(doc.declared || {}).length === 0 && !parts.some((p) => (p.origins || []).includes("declared"));

    const seg = h("div", { class: "seg", role: "tablist", "aria-label": "What the map shows" });
    for (const [id, words] of [["structure", "Structure"], ["changes", "Where it changes"]]) {
      const b = h("button", { type: "button", role: "tab", "aria-selected": view.mode === id ? "true" : "false" }, words);
      b.addEventListener("click", () => {
        view.mode = id;
        for (const t of seg.querySelectorAll('[role="tab"]')) t.setAttribute("aria-selected", t === b ? "true" : "false");
        PL.setQuery({ view: id === "changes" ? "changes" : null });
        drawMap(view);
        drawChanges(view);
        PL.applyStopped();
      });
      seg.append(b);
    }

    view.drawing = h("div", { class: "map", "data-map": true });
    view.sheetBox = h("div", {});
    view.changesBox = h("div", {});
    const legend = h("div", { class: "legend", "data-legend": true });
    const kinds = new Set((map.edges || []).map(styleOf));
    legend.append(h("span", {}, "A line: declared in poisson.toml."));
    if (kinds.has("dashed")) legend.append(h("span", {}, "Dashed: only seen in runs."));
    if (kinds.has("dotted")) legend.append(h("span", {}, "Dotted: stale."));
    legend.append(h("span", {}, "A line from a scenario: a part its recorded conversations used."));
    legend.append(h("span", {}, "An orange “ended here” count: conversations of the latest change that did not resolve and whose last step was that part. It is not how many failed."));
    legend.append(h("span", {}, "A service is a part poisson.toml declares with files of its own; in an agent system that is often one specialist agent."));

    const shown = show(ctx, "P9", "map",
      head([], "System map", [h("span", { class: "sp" }), seg]),
      lead,
      unmatched > 0 ? h("div", { class: "callout notonmap", "data-not-on-map": true },
        h("span", {}, unmatched === 1
          ? "1 changed file is not on the map. It matches no part in poisson.toml. What it reaches is not known, which is not the same as nothing."
          : `${unmatched} changed files are not on the map. They match no part in poisson.toml. What they reach is not known, which is not the same as nothing.`),
        h("a", { class: "lnk", href: routes.setup(s) }, "Open Setup")) : null,
      h("div", { class: "sheet" }, PL.band([
        ["baseline", "Baseline", hasBaseline ? PL.runChip(s, system.baseline.name, true) : h("span", { class: "mut" }, "none yet")],
        ["checkout", "Read from", !doc.checkout ? h("span", { class: "mut" }, "not known") : doc.checkout.git === false ? "a folder that is not a git checkout"
          : doc.checkout.here ? h("span", {}, "the git checkout of ", h("code", {}, doc.checkout.here), doc.checkout.shallow ? " (a shallow clone)" : "")
            : h("span", {}, "this folder’s git checkout", doc.checkout.shallow ? " (a shallow clone)" : "")],
      ])),
      notOnMap ? h("p", { class: "callout q", "data-no-such-part": true }, NO_SUCH_PART) : null,
      declaredNothing ? h("p", { class: "callout q" }, h("span", {}, h("code", {}, "poisson setup"), " proposes the rest from your code."), copyButton("poisson setup", {})) : null,
      h("div", { class: "sheet" }, h("div", { class: "mapbox" }, view.drawing), legend),
      view.sheetBox,
      view.changesBox);
    if (!shown) return null;
    drawMap(view);
    drawChanges(view);
    const scenario = r.q.get("scenario");
    if (!notOnMap && asked !== null) selectPart(view, asked, false);
    else if (scenario !== null && rows !== null && scenarioNodes.some((n) => n.name === scenario)) selectScenario(view, scenario, false);
    PL.applyStopped();
    return shown;
  }

  // ------------------------------------------------------------------ the drawing

  function layout(view) {
    const { parts, nodes } = view;
    const cols = { scenarios: [], agents: [], tools: [], services: [], other: [] };
    const owner = new Map();
    for (const e of view.map.edges || []) {
      const from = view.byId.get(e.dependent);
      const to = view.byId.get(e.dependency);
      if (from && to && from.kind === "agent" && (to.kind === "prompt" || to.kind === "model") && !owner.has(to.id)) owner.set(to.id, from.id);
    }
    for (const n of nodes) if (n.kind === "scenario") cols.scenarios.push(n);
    for (const n of parts) {
      const col = columnOf(n.kind);
      if (col === "agents") {
        if (n.kind === "agent") {
          cols.agents.push(n);
          for (const m of parts) if (owner.get(m.id) === n.id) cols.agents.push(m);
        } else if (!owner.has(n.id)) cols.agents.push(n);
      } else cols[col].push(n);
    }
    const used = COLUMNS.filter((c) => c !== "other" || cols.other.length);
    const place = new Map();
    used.forEach((c, i) => {
      cols[c].forEach((n, j) => place.set(n.id, { x: LEFT + i * (W + GAP), y: TOP + j * (HH + VGAP), col: c, under: owner.get(n.id) || null }));
    });
    const tallest = Math.max(1, ...used.map((c) => cols[c].length));
    return { cols, used, place, width: LEFT * 2 + used.length * W + (used.length - 1) * GAP, height: TOP + tallest * (HH + VGAP) + 6, owner };
  }

  function drawMap(view) {
    const { drawing, facts, rows, s } = view;
    const L = layout(view);
    view.layout = L;
    drawing.replaceChildren();
    drawing.style.width = `${L.width}px`;
    drawing.style.height = `${L.height}px`;
    const lines = svg("svg", { class: "edges", width: L.width, height: L.height, viewBox: `0 0 ${L.width} ${L.height}`, "aria-hidden": "false" });
    drawing.append(lines);
    L.used.forEach((c, i) => {
      const label = c === "other" ? `Other: ${[...new Set(L.cols.other.map((n) => kindPlural(n.kind, 2)))].join(", ")}` : HEADS[c];
      const head = h("span", { class: "colhead" }, label);
      head.style.left = `${LEFT + i * (W + GAP)}px`;
      head.style.top = "10px";
      drawing.append(head);
    });

    // the counts of "Where it changes"
    const counts = view.parts.map((p) => ((facts[p.id] || {}).commits || {}).count).filter((n) => typeof n === "number");
    const most = Math.max(0, ...counts);
    const git = !view.doc.checkout || view.doc.checkout.git !== false;

    view.elements = new Map();
    for (const n of view.nodes) {
      const at = L.place.get(n.id);
      if (!at) continue;
      const fact = facts[n.id] || {};
      let el;
      if (n.kind === "scenario") {
        const row = rows.get(n.name);
        el = h("button", { type: "button", class: "node", "data-scenario": n.name, "data-kind": "scenario", "data-column": "scenarios",
                           "aria-label": `${n.name}, a scenario` + (!row || !row.runs ? ", not yet run" : "") },
          h("span", { class: "nm" }, n.name),
          !row || !row.runs ? [" ", h("span", { class: "sub" }, "not yet run")] : null);
        el.addEventListener("click", () => selectScenario(view, n.name, true));
      } else {
        const sub = at.col === "other" ? n.kind : (n.names || []).length ? n.names.join(", ") : null;
        const count = typeof fact.ended_here === "number" && fact.ended_here > 0 ? fact.ended_here : null;
        const commits = fact.commits && typeof fact.commits.count === "number" ? fact.commits.count : null;
        const strength = commits && most ? String(Math.round((1000 * commits) / most) / 1000) : null;
        el = h("button", { type: "button", class: "node", "data-part": n.id, "data-kind": n.kind, "data-column": at.col, "data-under": at.under,
                           "aria-label": `${n.name}, ${n.kind === "scenario" ? "a scenario" : "a " + n.kind}` + (fact.changed_since_baseline === true ? ", changed since the baseline" : "") + (count ? `, ${count} conversations of the latest change ended here` : "") },
          h("span", { class: "nm" }, n.name),
          sub ? [" ", h("span", { class: "sub" }, sub)] : null,
          fact.changed_since_baseline === true ? [" ", h("span", { class: "changed" }, "changed")] : null,
          count ? [" ", h("span", { "data-ended-here": true, title: `${count} conversations of the latest change ended here` }, String(count)), h("small", { "data-piece": "ended-here-words" }, " ended here")] : null,
          view.mode === "changes" && git && commits > 0 ? [" ",
            h("span", { "data-commit-bar": true, "data-strength": strength, title: `${commits} commits in the last 30 days` }), " ",
            h("span", { "data-commit-pill": true, "data-strength": strength, title: `${commits} commits in the last 30 days` }, String(commits))] : null);
        if (view.mode === "changes" && git && commits > 0) {
          const bar = el.querySelector("[data-commit-bar]");
          bar.style.opacity = String(0.3 + 0.7 * Number(strength));
        }
        el.addEventListener("click", () => selectPart(view, n.id, true));
      }
      el.style.left = `${at.x}px`;
      el.style.top = `${at.y}px`;
      el.style.width = `${W}px`;
      el.style.height = `${HH}px`;
      drawing.append(el);
      view.elements.set(n.id, el);
    }

    // the edges: the map's own, then each scenario's to each part it reached
    const pairs = [];
    const seen = new Set();
    for (const e of view.map.edges || []) {
      const k = `${e.dependent}\u0000${e.dependency}`;
      if (seen.has(k) || !L.place.has(e.dependent) || !L.place.has(e.dependency)) continue;
      seen.add(k);
      pairs.push({ from: e.dependent, to: e.dependency, style: styleOf(e) });
    }
    for (const n of view.nodes) {
      if (n.kind !== "scenario") continue;
      const row = rows.get(n.name);
      const reached = new Set((row ? row.reaches || [] : []).flatMap((x) => x.nodes || []));
      for (const id of reached) {
        const k = `${n.id}\u0000${id}`;
        if (seen.has(k) || !L.place.has(id)) continue;
        seen.add(k);
        pairs.push({ from: n.id, to: id, style: "solid" });
      }
    }
    view.edges = pairs.map((p) => {
      const a = L.place.get(p.from);
      const b = L.place.get(p.to);
      let d;
      if (a.x === b.x) {
        const x = a.x + 8;
        d = `M ${x} ${a.y + HH} C ${x - 24} ${a.y + HH + 10}, ${x - 24} ${b.y - 10}, ${x} ${b.y}`;
      } else {
        const right = b.x > a.x;
        const x1 = right ? a.x + W : a.x;
        const x2 = right ? b.x : b.x + W;
        const y1 = a.y + HH / 2;
        const y2 = b.y + HH / 2;
        const bend = (x2 - x1) / 2;
        d = `M ${x1} ${y1} C ${x1 + bend} ${y1}, ${x2 - bend} ${y2}, ${x2} ${y2}`;
      }
      const name = `${nameOf(view, p.from)} to ${nameOf(view, p.to)}`;
      const path = svg("path", { d, "data-edge": "", "data-from": p.from, "data-to": p.to, "data-style": p.style, "aria-label": name }, svg("title", {}));
      path.querySelector("title").textContent = name;
      lines.append(path);
      return { from: p.from, to: p.to, el: path };
    });
    paint(view);
  }

  function nameOf(view, id) {
    const n = view.byId.get(id);
    return n ? n.name : id;
  }

  /** What is lit while a part is selected and its answer drawn; every other thing is dimmed. */
  function paint(view) {
    for (const [id, el] of view.elements) {
      el.removeAttribute("data-lit");
      el.removeAttribute("data-selected");
    }
    for (const e of view.edges) e.el.removeAttribute("data-lit");
    if (view.kind === "scenario" && view.selected) {
      const el = view.elements.get(`scenario:${view.selected}`) || [...view.elements.values()].find((x) => x.dataset.scenario === view.selected);
      if (el) el.setAttribute("data-selected", "true");
      return;
    }
    if (view.kind !== "part" || !view.selected) return;
    const chosen = view.elements.get(view.selected);
    if (chosen) chosen.setAttribute("data-selected", "true");
    const answer = view.answer;
    if (!answer || answer.refused || !answer.downstream || !answer.downstream.walk) return;
    const walk = answer.downstream.walk;
    const lit = new Set([view.selected, ...(walk.downstream || []).map((x) => x.node)]);
    for (const sc of walk.scenarios || []) if (sc.outcome === "reached") {
      const node = view.nodes.find((n) => n.kind === "scenario" && n.name === sc.scenario);
      lit.add(node ? node.id : `scenario:${sc.scenario}`);
    }
    for (const [id, el] of view.elements) el.setAttribute("data-lit", lit.has(id) ? "true" : "false");
    for (const e of view.edges) e.el.setAttribute("data-lit", lit.has(e.from) && lit.has(e.to) ? "true" : "false");
  }

  // ------------------------------------------------------------------ selecting

  function clear(view) {
    view.selected = null;
    view.kind = null;
    view.answer = null;
    PL.setQuery({ part: null, scenario: null });
    view.sheetBox.replaceChildren();
    paint(view);
  }

  function clearButton(view) {
    const b = h("button", { type: "button", class: "btn2" }, "Clear");
    b.addEventListener("click", () => clear(view));
    return b;
  }

  async function selectPart(view, id, clicked) {
    if (PL.state.stopped || PL.state.expired) return;
    const node = view.byId.get(id);
    if (!node || node.kind === "scenario") return;
    const line = document.querySelector("[data-no-such-part]");
    if (line) line.remove();
    view.selected = id;
    view.kind = "part";
    view.answer = null;
    if (clicked) PL.setQuery({ part: id, scenario: null });
    paint(view);
    view.sheetBox.replaceChildren(h("div", { class: "sheet mapsheet", "data-sheet": true }, h("div", { class: "sh" }, node.name), h("p", { class: "pad mut" }, "Asking the change library what this part reaches…")));
    let answer = view.asked.get(id);
    if (!answer) {
      answer = PL.call(view.ctx, "POST", `/systems/${enc(view.s)}/downstream`, { body: { ask: "node", node: node.name } })
        .catch((e) => ({ refused: e }));
      view.asked.set(id, answer);
    }
    const got = await answer;
    if (!view.ctx.alive || view.selected !== id) return;
    view.answer = got;
    paint(view);
    view.sheetBox.replaceChildren(partSheet(view, node, got));
    PL.applyStopped();
  }

  function selectScenario(view, name, clicked) {
    if (PL.state.stopped || PL.state.expired) return;
    view.selected = name;
    view.kind = "scenario";
    view.answer = null;
    if (clicked) PL.setQuery({ scenario: name, part: null });
    paint(view);
    const row = view.rows.get(name);
    const reached = [...new Set((row ? row.reaches || [] : []).flatMap((x) => x.nodes || []))];
    view.sheetBox.replaceChildren(h("div", { class: "sheet mapsheet", "data-sheet": true },
      h("div", { class: "sh" }, h("span", {}, name, h("small", {}, " · a scenario")),
        h("span", { class: "acts" }, view.hasBaseline
          ? planButton(view.ctx, "Plan a run for this scenario", `/systems/${enc(view.s)}/plans`, { kind: "compare", scenarios: [name] }, { primary: true })
          : planButton(view.ctx, "Run a baseline first", `/systems/${enc(view.s)}/plans`, { kind: "baseline" }, { primary: true }),
          h("a", { class: "btn2", href: routes.scenario(view.s, name) }, "Open the scenario"), clearButton(view))),
      h("div", { class: "pad" }, !row || !row.runs
        ? h("p", {}, "This scenario is not yet run: no run of it is recorded here.")
        : h("p", {}, `Its ${row.runs} recorded conversations, across every run here, used these parts: `,
          reached.length ? h("span", { class: "chips" }, reached.map((id) => (view.byId.get(id) ? partChip(view.s, id, view.byId.get(id).name) : h("code", {}, id)))) : "no part is named in them."))));
    PL.applyStopped();
  }

  function line(name, ...children) { return h("div", { "data-line": name }, children); }

  function partSheet(view, node, got) {
    const { s, doc, facts } = view;
    const fact = facts[node.id] || {};
    const declared = (doc.declared || {})[node.id] || [];
    const refused = got && got.refused;
    const env = !refused && got && got.downstream ? got.downstream : null;
    const lines = [];
    lines.push(line("what", h("b", {}, node.name), `, a ${node.kind}. `,
      declared.length ? ["Declared at ", declared.map((d, i) => [i ? ", " : "", h("code", {}, d)]), "."]
        : (node.origins || []).includes("declared") ? ["Named in ", h("code", {}, "poisson.toml"), ", with no file and line of its own."]
          : "It is not declared in poisson.toml; recorded runs show it."));
    if (refused) {
      lines.push(h("p", { class: "callout q pad" }, (refused.sentence) || "The change library could not answer for this part."));
    } else if (env) {
      const counts = env.counts || {};
      const sc = counts.scenarios || {};
      const reaches = counts.reaches || {};
      const kinds = Object.entries(reaches).filter(([, n]) => typeof n === "number" && n > 0).map(([k, n]) => `${n} ${kindPlural(k, n)}`);
      const scen = typeof sc.reached === "number" && typeof sc.total === "number" ? `${sc.reached} of ${plural(sc.total, "scenario")}` : null;
      const phrase = kinds.length ? (kinds.length > 1 ? `${kinds.slice(0, -1).join(", ")}, ${kinds[kinds.length - 1]}` : kinds[0]) + (scen ? ` and ${scen}` : "") : scen || "the parts below";
      const noRuns = !env.layer || env.layer.state === "none" || env.layer.runs === 0;
      const walk = env.walk || {};
      const reachedParts = (walk.downstream || []).map((x) => x.node).filter((id) => id !== node.id);
      const reachedScenarios = (walk.scenarios || []).filter((x) => x.outcome === "reached");
      // How many of a scenario's recorded conversations used this part, of how many: the map
      // gives them in groups, one for each set of parts a conversation used, and a part's count is
      // the sum over the groups that hold it. `null` where the map holds no such record.
      const usedBy = (name) => {
        const row = view.rows.get(name);
        if (!row || typeof row.runs !== "number" || !Array.isArray(row.reaches)) return null;
        const used = row.reaches.filter((g) => typeof g.runs === "number" && (g.nodes || []).includes(node.id)).reduce((n, g) => n + g.runs, 0);
        return { used, of: row.runs };
      };
      lines.push(line("reaches", h("p", {}, `Reaches ${phrase}`),
        reachedParts.length ? h("p", { class: "chips" }, reachedParts.map((id) => (view.byId.get(id) ? partChip(s, id, view.byId.get(id).name) : h("code", {}, id)))) : null,
        reachedScenarios.length ? h("p", { class: "chips" }, reachedScenarios.map((x) => [scenarioChip(s, x.scenario),
          noRuns || !x.runs ? null : h("small", { class: "mut" }, usedBy(x.scenario) && usedBy(x.scenario).used > 0 ? ` ${usedBy(x.scenario).used} of ${usedBy(x.scenario).of} recorded conversations used it ` : ` · ${plural(x.runs, "recorded conversation")} of that scenario `)])) : null,
        noRuns ? h("p", { class: "soft" }, "How often is unknown: no run is recorded yet.") : null));
      const unseen = PL.notSeenOf(env);
      if (typeof sc.not_seen === "number") lines.push(line("not-seen", `Not seen in recorded runs: ${sc.not_seen}`,
        unseen ? h("p", { class: "soft" }, PL.notSeenLine(unseen), " That is what those runs showed, and they may be of older code.") : null));
      if (typeof sc.unknown === "number") lines.push(line("unknown", `Unknown: ${sc.unknown}`));
      if (typeof counts.not_on_map === "number") lines.push(line("not-on-map", `Not on the map: ${counts.not_on_map}`));
    }
    const changes = fact.changes || [];
    lines.push(line("changes-here", h("p", {}, h("b", {}, "Changes here, measured on this machine")),
      changes.length ? changes.map((c) => h("div", { "data-change": c.name }, changeChip(s, c.name, true),
        c.verdict ? badge(c.verdict, toneOf(c.verdict)) : null, h("span", { class: "mut" }, c.how)))
        : h("p", {}, NONE_HERE)));
    lines.push(line("keeps-ten", KEEPS_TEN));
    lines.push(line("changed-since", changedWords(view, node, fact)));
    lines.push(line("how", "How it was worked out: the change library walked the map from this part, with the runs recorded on this machine."));
    if (!refused && got && got.ran) lines.push(line("ran", h("span", { class: "mut" }, "The command it ran "), h("code", {}, got.ran), " ", copyButton(got.ran, { bare: true, quiet: true })));

    const plan = refused ? null : view.hasBaseline
      ? planButton(view.ctx, "Plan a run from here", `/systems/${enc(s)}/plans`, { kind: "compare", from_node: node.name }, { primary: true })
      : planButton(view.ctx, "Run a baseline first", `/systems/${enc(s)}/plans`, { kind: "baseline" }, { primary: true });
    return h("div", { class: "sheet mapsheet", "data-sheet": true },
      h("div", { class: "sh" }, h("span", { class: "chips" }, partChip(s, node.id, node.name)), h("span", { class: "acts" }, plan, clearButton(view))),
      lines);
  }

  function changedWords(view, node, fact) {
    const value = fact.changed_since_baseline;
    if (value === true) return "Changed since the baseline.";
    if (value === false) return "Not changed since the baseline.";
    let why;
    if (!view.hasBaseline) why = "there is no baseline yet";
    else if (view.doc.checkout && view.doc.checkout.git === false) why = "this folder is not a git checkout";
    else if (!view.doc.checkout || node.repo !== view.doc.checkout.here) why = "it is not in this checkout's repo";
    else why = "the change library gives no answer for it";
    return `Whether it changed since the baseline is not known: ${why}.`;
  }

  // ------------------------------------------------------------------ "Where it changes"

  function drawChanges(view) {
    const box = view.changesBox;
    box.replaceChildren();
    if (view.mode !== "changes") return;
    const { s, facts } = view;
    const git = !view.doc.checkout || view.doc.checkout.git !== false;
    const parts = view.parts;
    const head = h("div", { class: "sh" }, "Where it changes", h("small", {}, WINDOW));
    const sheet = h("div", { class: "sheet" }, head);
    box.append(sheet);
    if (!git) {
      sheet.append(h("p", { class: "pad" }, "This folder is not a git checkout, so no commits are counted and the map shows no bars."),
        h("p", { class: "pad soft" }, NOT_A_VERDICT));
      return;
    }
    const counted = parts.filter((p) => facts[p.id] && facts[p.id].commits && facts[p.id].commits.count > 0);
    const zero = parts.filter((p) => facts[p.id] && facts[p.id].commits && facts[p.id].commits.count === 0);
    const nulls = parts.filter((p) => !facts[p.id] || facts[p.id].commits === null || facts[p.id].commits === undefined);
    const newestFirst = [...counted].sort((a, b) => String(facts[b.id].commits.last_at || "").localeCompare(String(facts[a.id].commits.last_at || "")));
    const rows = newestFirst.sort((a, b) => facts[b.id].commits.count - facts[a.id].commits.count);
    const most = Math.max(1, ...rows.map((p) => facts[p.id].commits.count));
    if (rows.length) {
      sheet.append(h("div", { class: "scroll" }, h("table", { "data-changes-table": true },
        h("thead", {}, h("tr", {}, ["Part", "Commits", "Last changed", "Changes measured here"].map((t) => h("th", {}, t)))),
        h("tbody", {}, rows.map((p) => {
          const c = facts[p.id].commits;
          const bar = h("span", { class: "cbar", "aria-hidden": "true" });
          bar.style.width = `${Math.max(4, (60 * c.count) / most)}px`;
          const changes = facts[p.id].changes || [];
          return h("tr", { "data-row": p.id },
            h("td", {}, partChip(s, p.id, p.name)),
            h("td", {}, bar, h("span", {}, String(c.count))),
            h("td", {}, c.last_at ? when(c.last_at) : h("span", { class: "mut" }, "not known")),
            h("td", { class: "wrap" }, changes.length ? changes.map((x) => h("span", { class: "chips" }, changeChip(s, x.name, true), x.verdict ? h("span", {}, x.verdict) : null, " "))
              : h("span", { class: "mut" }, "none")));
        })))));
    } else if (zero.length) {
      sheet.append(h("p", { class: "pad" }, NO_COMMITS));
    }
    if (nulls.length) {
      sheet.append(h("p", { class: "pad soft" }, nulls.length === 1
        ? "1 part is not in this checkout's repo or declares no file, so its commits are not counted."
        : `${nulls.length} parts are not in this checkout's repo or declare no file, so their commits are not counted.`));
    }
    sheet.append(h("p", { class: "pad soft" }, NOT_A_VERDICT));
  }
})();
