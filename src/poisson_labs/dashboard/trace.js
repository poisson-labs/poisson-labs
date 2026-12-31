/* The two drawings that read Trace: the funnel and the waterfall.
 *
 * The funnel reads the `steps` key inside Trace's own document, which the two `where` answers (a
 * comparison's and a run's) carry whole: `compare.steps.b` (this change) and `.a` (the baseline)
 * on one axis. The contract's own `steps` field beside the document is not drawn, and no key that
 * starts with an underscore is read.
 *
 * The waterfall reads `timings` inside Trace's document, asked once with `timings_of`. Names come
 * from the row's answer (`/runs/{run}/rows/{row}`), joined on the span's id; times come from Trace
 * alone; an error's message is shown only once the Transcript has read the text through the row's
 * `content` call and that call ties it to that span.
 */
(function () {
  "use strict";

  const PL = window.PL;
  const { h, enc, ranRow } = PL;

  const NO_STEP_COUNTS = "The installed Trace does not print step counts. poisson doctor shows its version.";
  const COMPARE_NOT_ASKED = "Trace was not asked whether the two sides end at different steps; that needs the hazard ratio worth catching.";
  /** The one term of Trace's that sentence uses, said once beside it. */
  const HAZARD_RATIO = "A hazard ratio is how many times more often conversations end at a step on one side than on the other. A person names the size worth catching; none was named for this run.";
  /** Trace's words for how a conversation ended at a step, as a person reads them. */
  const END_WORDS = { died: "did not resolve", ended: "finished here another way" };
  const COMPARE_REFUSED = "Trace could not compare where this scenario's conversations end on the two sides.";

  // ------------------------------------------------------------------ the funnel

  /** The side of a where document that is this change's, and the baseline's. */
  function sides(doc) {
    if (doc && doc.before !== undefined && doc.after !== undefined) return { change: doc.after, baseline: doc.before, compare: doc.compare };
    return { change: doc, baseline: null, compare: null };
  }

  function placementExcluded(run) {
    const placement = run && run.placement;
    if (!placement) return 0;
    const ex = placement.excluded;
    if (typeof ex === "number") return ex;
    if (ex && typeof ex === "object") return Object.values(ex).reduce((sum, n) => sum + (typeof n === "number" ? n : 0), 0);
    return 0;
  }

  /** A row's name: its most common label, ties in Trace's own order, with "and N others". */
  function labelOf(entry) {
    const labels = (entry.labels || []).filter((l) => l && typeof l.count === "number" && l.count > 0);
    if (!labels.length) return { name: `step ${entry.step}`, title: null };
    const sorted = labels.map((l, i) => [l, i]).sort((a, b) => b[0].count - a[0].count || a[1] - b[1]).map(([l]) => l);
    const others = sorted.length - 1;
    return {
      name: others ? `${sorted[0].label} and ${others} ${others === 1 ? "other" : "others"}` : sorted[0].label,
      title: others ? sorted.map((l) => `${l.label} ${l.count}`).join(", ") : null,
    };
  }

  function stepsOf(trace, side) {
    if (!trace || typeof trace !== "object" || !Object.prototype.hasOwnProperty.call(trace, "steps")) return undefined;
    const steps = trace.steps;
    if (steps && !Array.isArray(steps) && typeof steps === "object") return steps[side];
    return steps;
  }

  /** Why a side that captured steps carries no document of Trace's. The server asks Trace about a
   * side only when a conversation of it ended in one of the setup's failures, so the outcomes of
   * its conversations say which it was: not asked, or asked and refused. `null` when the setup's
   * failures are not known. `who` is the side in words, `start` the same at a sentence's start. */
  function noDocument(outcomes, failures, who, start) {
    if (!outcomes.length) return { state: "not-asked", text: `${start} ran no conversation of this scenario, so Trace was not asked where they end.` };
    if (!failures) return null;
    if (outcomes.some((word) => failures.includes(word))) {
      return { state: "trace-refused", text: `Trace was asked where this scenario's conversations in ${who} end, and gave no answer for them.` };
    }
    const named = failures.length > 1 ? `${failures.slice(0, -1).join(", ")} or ${failures[failures.length - 1]}` : failures[0];
    return { state: "not-asked", text: `No conversation of this scenario in ${who} ended in a failure (${named}), so Trace was not asked where they end.` };
  }

  /** The funnel sheet of one scenario of one change: drawn, not captured, no step counts, none
   * failing, or Trace not asked or refusing. */
  async function funnelSheet(ctx, opts) {
    const { s, comparison, scenario, pairs, success, failures, because } = opts;
    const sheet = (st, ...children) => h("div", { "data-piece": "funnel-sheet", "data-state": st }, children);
    const ran = (pairs || []).filter((p) => p.after);
    if (ran.length && ran.every((p) => p.after.outcome === success)) {
      return sheet("none-failing", h("p", { class: "soft" }, `None of its conversations in this change ended other than ${success}, so Trace was not asked where they end and there is no funnel to draw.`));
    }
    let doc;
    try {
      doc = await ctx.get(`/comparisons/${enc(comparison.name)}/where`, { scenario });
    } catch (e) {
      if (!(e instanceof PL.CallError) || e.status !== 404) {
        return sheet("not-captured", h("p", { class: "soft" }, "Unknown: ", (e && e.sentence) || "Trace's steps could not be read for this scenario."));
      }
      doc = null;
    }
    if (!ctx.alive) return null;
    if (!doc) {
      // Nothing for this one scenario: the whole change says whether steps were captured at all.
      const whole = await ctx.maybe(`/comparisons/${enc(comparison.name)}/where`);
      if (!ctx.alive) return null;
      const w = whole ? sides(whole) : null;
      const off = w && [w.change, w.baseline].find((x) => x && x.captured === false);
      if (off) {
        return sheet("not-captured", h("p", { class: "soft" }, "Unknown: steps were not captured for this run. ",
          off.setting ? ["Capture is turned on by ", h("code", {}, off.setting), " in poisson.toml."] : null));
      }
      return sheet("not-captured", h("p", { class: "soft" }, "Unknown: Trace holds no steps for this scenario in this change."));
    }
    const { change, baseline, compare } = sides(doc);
    if ((change && change.captured === false) || (baseline && baseline.captured === false)) {
      const setting = (change && change.setting) || (baseline && baseline.setting);
      return sheet("not-captured", h("p", { class: "soft" }, "Unknown: steps were not captured for this run. ",
        setting ? ["Capture is turned on by ", h("code", {}, setting), " in poisson.toml."] : null), doc.ran ? ranRow(doc.ran, "Trace ran") : null);
    }
    const compared = compare !== null && typeof compare === "object";
    const outcomesOf = (side) => (pairs || []).filter((p) => p[side]).map((p) => p[side].outcome);
    if (!compared && change && !change.where) {
      const why = noDocument(outcomesOf("after"), failures, "this change", "This change");
      return sheet(why ? why.state : "not-captured",
        h("p", { class: "soft" }, why ? why.text : "Unknown: Trace holds no steps for this scenario in this change."),
        doc.ran ? ranRow(doc.ran, "Trace ran") : null);
    }
    const noBaseline = !compared && baseline && !baseline.where ? noDocument(outcomesOf("before"), failures, "the baseline", "The baseline") : null;
    const notCompared = compared || !baseline ? null
      : doc.compare_not_read && doc.compare_not_read.reason === "trace_refused" ? COMPARE_REFUSED : COMPARE_NOT_ASKED;
    const trace = compared ? compare : change && change.where;
    const baseTrace = compared ? compare : baseline && baseline.where;
    const mine = stepsOf(trace, "b");
    const theirs = stepsOf(baseTrace, "a");
    if (mine === undefined) {
      return sheet("no-step-counts", h("p", { class: "soft" }, NO_STEP_COUNTS), doc.ran ? ranRow(doc.ran, "Trace ran") : null);
    }
    if (!Array.isArray(mine) || !mine.length) {
      return sheet("not-captured", h("p", { class: "soft" }, "Unknown: Trace has no steps for this run, so no conversation was placed on its step clock."),
        doc.ran ? ranRow(doc.ran, "Trace ran") : null);
    }
    const baseAt = new Map((Array.isArray(theirs) ? theirs : []).map((e) => [e.step, e.reached]));
    const top = Math.max(1, ...mine.map((e) => (typeof e.reached === "number" ? e.reached : 0)), ...[...baseAt.values()].filter((n) => typeof n === "number"));
    const body = h("tbody", {}, mine.map((entry) => funnelRow(entry, baseAt.get(entry.step), top)));
    const cannot = (trace && Array.isArray(trace.cannot_say) ? trace.cannot_say : (change && change.where && change.where.cannot_say) || []);
    const run = compare && compare.runs ? compare.runs.b : change && change.where ? change.where.run : null;
    const excluded = placementExcluded(run);
    return sheet("drawn",
      leadOf(PL.countedOf(comparison, scenario, pairs || [], "after").map((p) => p.after.outcome), success, mine, because),
      // above the funnel, whose every row says that the baseline is not given
      noBaseline ? h("p", { class: "soft", "data-piece": "trace-baseline" }, noBaseline.text) : null,
      h("div", { class: "scroll" }, h("table", { class: "funnel", "data-piece": "funnel" },
        h("thead", {}, h("tr", {}, ["Step", "", "Reached", "Ended here", "The baseline", ""].map((t) => h("th", {}, t)))), body)),
      h("div", { class: "under" },
        excluded > 0 ? h("p", { "data-piece": "excluded" }, `${excluded === 1 ? "1 conversation is" : excluded + " conversations are"} not on Trace's step clock and ${excluded === 1 ? "is" : "are"} not counted here.`) : null,
        notCompared ? h("p", { "data-piece": "trace-compare" }, notCompared) : null,
        notCompared === COMPARE_NOT_ASKED ? h("p", { class: "small", "data-piece": "trace-term" }, HAZARD_RATIO) : null,
        // Trace's sentences say what it cannot say without saying that they do: one line of the
        // page's own stands above them.
        cannot.length ? h("p", { class: "k", "data-piece": "cannot-say-heading" }, "What Trace cannot say") : null,
        cannot.map((line) => h("p", { "data-piece": "cannot-say" }, line))),
      doc.ran ? ranRow(doc.ran, "Trace ran") : null);
  }

  /** The funnel's first lines: how this change's conversations of the scenario ended and, where
   * one rule on a tool's call gives them that outcome, that call. A conversation goes on after
   * such a call, so the steps below are where each stopped, and not where it went wrong. */
  function leadOf(outcomes, success, steps, because) {
    const missed = outcomes.filter((word) => word !== success);
    if (!missed.length) return null;
    const counts = [...new Set(missed)].map((word) => [word, missed.filter((one) => one === word).length]).sort((a, b) => b[1] - a[1]);
    const rule = because ? because(counts[0][0]) : null;
    const last = steps.filter((entry) => typeof entry.ended_here === "number" && entry.ended_here > 0).map((entry) => entry.step);
    const from = Math.min(...last);
    const to = Math.max(...last);
    return h("div", { "data-piece": "funnel-lead" },
      h("p", {}, h("b", {}, `After this change, ${missed.length} of ${outcomes.length} conversations did not end ${success}: `),
        counts.map(([word, n], i) => [i ? ", " : "", `${n} ended `, h("code", {}, String(word))]), ".",
        rule ? [" What gives a conversation ", h("code", {}, String(counts[0][0])), " here is a call of ", h("code", {}, rule.tool), ` (poisson.toml:${rule.line}).`] : null),
      last.length ? h("p", {}, from === to ? `They stopped at step ${from}. ` : `They stopped at different steps, from ${from} to ${to}. `,
        rule ? "A conversation goes on after that call, so a row below says where conversations stopped, not where they went wrong."
          : "Each row below is a step: how many conversations reached it, and how many stopped there.") : null);
  }

  function funnelRow(entry, baseReached, top) {
    const { name, title } = labelOf(entry);
    const reached = typeof entry.reached === "number" ? entry.reached : null;
    const ended = typeof entry.ended_here === "number" ? entry.ended_here : null;
    const bar = h("span", { class: "fbar", "data-piece": "bar", role: "img",
      "aria-label": `${reached === null ? "not given" : reached} reached, ${ended === null ? "not given" : ended} ended here` });
    const kept = h("i");
    const lost = h("i", { class: "e" });
    if (reached !== null) {
      kept.style.width = `${(100 * Math.max(0, reached - (ended || 0))) / top}%`;
      lost.style.width = `${(100 * (ended || 0)) / top}%`;
    }
    bar.append(kept, lost);
    if (typeof baseReached === "number") { const tick = h("u"); tick.style.left = `${(100 * baseReached) / top}%`; bar.append(tick); }
    const open = h("button", { type: "button", class: "open-btn", "aria-expanded": "false", "aria-label": `How the conversations at step ${entry.step} ended` }, "How they ended");
    const cell = h("td", {}, open);
    open.addEventListener("click", () => {
      const now = open.getAttribute("aria-expanded") === "true";
      open.setAttribute("aria-expanded", now ? "false" : "true");
      const old = cell.querySelector('[data-piece="ends"]');
      if (old) old.remove();
      if (!now) {
        const ends = Object.entries(entry.ends || {}).filter(([, n]) => typeof n === "number" && n > 0);
        cell.append(h("div", { class: "ends", "data-piece": "ends" }, ends.length ? ends.map(([word, n], i) => [i ? ", " : "", h("span", { "data-end": word }, `${n} ${word}`, END_WORDS[word] ? h("small", {}, ` (${END_WORDS[word]})`) : null)]) : "none ended at this step"));
      }
    });
    return h("tr", { "data-step": entry.step },
      h("td", { class: "mono" }, String(entry.step)),
      h("td", {}, h("span", { "data-piece": "step-name", title }, name)),
      h("td", {}, h("span", { "data-piece": "reached" }, reached === null ? "not given" : `${reached} reached`)),
      h("td", {}, h("span", { "data-piece": "ended" }, ended === null ? "not given" : `${ended} ended here`)),
      h("td", {}, h("span", { "data-piece": "baseline-reached" }, typeof baseReached === "number" ? `the baseline: ${baseReached}` : "the baseline: not given")),
      h("td", { class: "wrap" }, bar, cell));
  }

  PL.funnelSheet = funnelSheet;

  // ------------------------------------------------------------------ the waterfall

  function readableTime(ns) {
    const ms = ns / 1e6;
    if (ms < 1000) return `${+ms.toFixed(3)} ms`;
    return `${+(ms / 1000).toFixed(4)} s`;
  }

  function timingSides(doc) {
    if (!doc) return null;
    if (doc.where !== undefined && doc.before === undefined) {
      const t = doc.where && doc.where.timings;
      return t ? { b: t, a: null } : null;
    }
    const compare = doc.compare;
    if (compare && typeof compare === "object" && compare.timings && typeof compare.timings === "object") {
      return { b: compare.timings.b || null, a: compare.timings.a || null };
    }
    const b = doc.after && doc.after.where && doc.after.where.timings;
    const a = doc.before && doc.before.where && doc.before.where.timings;
    if (!b && !a) return null;
    return { b: b || null, a: a || null };
  }

  function itemFor(side, hash, replicate) {
    if (!side) return { item: null, why: null };
    const item = (side.items || []).find((x) => x.config_hash === hash && x.replicate_index === replicate);
    if (item) return { item, why: null };
    const gone = (side.not_listed || []).find((x) => x.config_hash === hash && x.replicate_index === replicate);
    return { item: null, why: gone ? gone.why || "Trace did not list it." : null };
  }

  function drawTimeline(view, panel) {
    const { ctx, doc, runName } = view;
    const comparison = view.pairComparison || view.comparison;
    const box = h("div", { "data-piece": "timeline", "data-state": "not-available" }, h("p", { class: "pad mut" }, "Reading Trace's timings…"));
    panel.append(box);
    const key = `${doc.config_hash}:${doc.replicate}`;
    if (!view.timings) {
      view.timings = (comparison
        ? PL.call(ctx, "GET", `/comparisons/${enc(comparison.name)}/where`, { query: { timings_of: key } })
        : PL.call(ctx, "GET", `/runs/${enc(runName)}/where`, { query: { timings_of: key } })).catch((e) => ({ failed: e }));
    }
    view.timings.then((answer) => {
      if (!ctx.alive || !box.isConnected) return;
      fillTimeline(view, box, answer);
      PL.applyStopped();
    });
  }

  function fillTimeline(view, box, answer) {
    const { doc, pairDoc } = view;
    box.replaceChildren();
    const unavailable = (why) => {
      box.dataset.state = "not-available";
      box.append(h("p", { class: "pad soft" }, "Timings are not available for this conversation. ", why ? ["Trace says: ", why] : "Trace gave no timings for this run."));
      if (answer && answer.ran) box.append(ranRow(answer.ran, "Trace ran"));
    };
    if (!answer || answer.failed) return unavailable(answer && answer.failed && answer.failed.sentence);
    const t = timingSides(answer);
    if (!t || !t.b) return unavailable(null);
    // Trace's `b` is the change's side and `a` the baseline's. The opened conversation is the
    // baseline's when it is the Before side of a change, and is drawn as Before then.
    const before = view.side === "before";
    const paired = !!(view.pairComparison || view.comparison);
    const mine = itemFor(before && t.a ? t.a : t.b, doc.config_hash, doc.replicate);
    if (!mine.item) return unavailable(mine.why);
    const theirs = itemFor(before ? (t.a ? t.b : null) : t.a, doc.config_hash, doc.replicate);
    box.dataset.state = "drawn";

    const names = new Map((doc.spans || []).map((x) => [x.id, x]));
    const theirNames = new Map(((pairDoc && pairDoc.spans) || []).map((x) => [x.id, x]));
    const flat = mine.item.parents === null || mine.item.parents === undefined || (theirs.item && (theirs.item.parents === null || theirs.item.parents === undefined));
    const entriesOf = (item) => {
      const seen = new Map();
      for (const e of [...((flat ? [] : item.parents) || []), ...(item.steps || [])]) if (e && !seen.has(e.span_id)) seen.set(e.span_id, e);
      return [...seen.values()];
    };
    const both = [entriesOf(mine.item), theirs.item ? entriesOf(theirs.item) : []];
    let total = 0;
    for (const list of both) for (const e of list) {
      const end = (e.offset_ns || 0) + (typeof e.duration_ns === "number" ? e.duration_ns : 0);
      if (end > total) total = end;
    }
    if (!total) total = 1;

    // Before is drawn first and After second, whichever of the two was opened. A conversation
    // of a run that is no side of a change is drawn alone.
    const wf = h("div", { class: "wf", "data-piece": "waterfall" });
    wf.append(axis(total));
    const half = (which, drawn) => {
      const title = !paired ? "This conversation" : which === "before" ? "Before · the baseline" : "After · the change";
      const isMine = paired ? (which === "before") === before : true;
      wf.append(h("h3", { "data-half": which }, title, paired && isMine ? h("small", { class: "openedmark", "data-piece": "opened" }, " · the one you opened") : null));
      if (drawn) wf.append(drawn);
    };
    const mineDrawn = side(before ? "before" : "after", both[0], names, view.messages, total, flat);
    const theirDrawn = theirs.item ? side(before ? "after" : "before", both[1], theirNames, null, total, flat)
      : h("p", { class: "soft", "data-piece": "other-not-run" }, before ? "The change did not run this conversation. " : "The baseline did not run this conversation. ", theirs.why ? ["Trace says: ", theirs.why] : null);
    if (!paired) half("after", mineDrawn);
    else if (before) { half("before", mineDrawn); half("after", theirDrawn); }
    else { half("before", theirDrawn); half("after", mineDrawn); }
    box.append(h("div", { class: "scroll" }, wf));
    if (flat) box.append(h("p", { class: "pad soft", "data-piece": "tree-unknown" }, "The tree of these spans is not known: Trace could not follow the links between them, so they are drawn flat."));
    box.append(h("p", { class: "pad soft" }, "Each bar starts and lasts as Trace timed it. Agents are cobalt, tool calls the cell colour, model calls paler, and an error orange with its type."));
    if (answer.ran) box.append(ranRow(answer.ran, "Trace ran"));
  }

  /** The time axis both sides share: a tick every 2 seconds, or every 5, 10, 30 or 60 when a
   * conversation is long enough that 2 would crowd it. */
  function axis(total) {
    const seconds = total / 1e9;
    const step = [2, 5, 10, 30, 60, 300].find((x) => seconds / x <= 12) || 600;
    const ticks = [];
    for (let at = 0; at <= seconds + 1e-9; at += step) {
      const tick = h("span", {}, `${at} s`);
      tick.style.left = `${(100 * at) / seconds}%`;
      ticks.push(tick);
    }
    return h("div", { class: "wr", "data-piece": "axis", "aria-hidden": "true" }, h("span", {}), h("div", { class: "axis" }, ticks));
  }

  function side(which, entries, names, messages, total, flat) {
    const ids = new Set(entries.map((e) => e.span_id));
    const kids = new Map();
    const roots = [];
    for (const e of entries) {
      const parent = flat ? null : e.parent_id;
      if (parent === null || parent === undefined || !ids.has(parent)) roots.push(e);
      else { if (!kids.has(parent)) kids.set(parent, []); kids.get(parent).push(e); }
    }
    const byStart = (a, b) => (a.offset_ns || 0) - (b.offset_ns || 0);
    const ordered = [];
    const walk = (e, depth) => { ordered.push([e, depth]); for (const k of (kids.get(e.span_id) || []).sort(byStart)) walk(k, depth + 1); };
    for (const r of roots.sort(byStart)) walk(r, 0);
    // A span with no end runs to the end of the conversation: its root's end.
    const ends = new Map();
    const endOf = (e) => (typeof e.duration_ns === "number" ? (e.offset_ns || 0) + e.duration_ns : null);
    let conversationEnd = 0;
    for (const e of entries) { const end = endOf(e); if (end !== null && end > conversationEnd) conversationEnd = end; }
    for (const e of entries) ends.set(e.span_id, endOf(e) === null ? conversationEnd : endOf(e));

    return h("div", { "data-side": which }, ordered.map(([e, depth]) => {
      const known = names.get(e.span_id);
      const name = known ? known.name : e.kind;
      const errorType = known && known.error_type ? known.error_type : null;
      const message = errorType && messages && messages.has(e.span_id) ? messages.get(e.span_id) : null;
      const open = typeof e.duration_ns !== "number";
      const left = (100 * (e.offset_ns || 0)) / total;
      const width = (100 * (ends.get(e.span_id) - (e.offset_ns || 0))) / total;
      const bar = h("span", { "data-piece": "bar", "data-open": open ? true : null, role: "img",
        title: open ? `${name}: no end recorded` : `${name}: ${readableTime(e.duration_ns)}` });
      bar.style.left = `${left}%`;
      bar.style.width = `${Math.max(0, width)}%`;
      const after = h("span", { class: "after" },
        h("span", { "data-piece": "duration" }, open ? "no end recorded" : readableTime(e.duration_ns)),
        errorType ? h("span", { "data-piece": "error-type" }, errorType) : null,
        message !== null ? h("span", { "data-piece": "error-message" }, message) : null);
      after.style.left = `calc(${left + Math.max(0, width)}% + 6px)`;
      const label = h("span", { class: "wn", "data-piece": "span-name", title: `${name} (${e.kind})` }, name);
      label.style.marginLeft = `${depth * 16}px`;
      return h("div", { class: errorType ? "wr err" : "wr", "data-span": e.span_id, "data-depth": depth, "data-kind": e.kind },
        label, h("div", { class: "trk" }, bar, after));
    }));
  }

  PL.drawTimeline = drawTimeline;
})();
