/*
 * Kirana Insights - rendering, dropdowns, data loading and fallbacks.
 * Text always goes into the DOM with textContent. Nothing here uses innerHTML.
 *
 * Data chain: valid fetched data -> last known good (memory) -> embedded copy -> empty state.
 * "Fetched" means Supabase (live.js) when config.js names a project, else data/dataset-A.json.
 * Fetching and polling only run over http(s), never on file://.
 */
(function () {
  "use strict";

  var K = window.KiranaLib;
  var screenEl = document.getElementById("screen");

  if (!K || !screenEl) {
    if (screenEl) {
      var msg = document.createElement("div");
      msg.className = "placeholder";
      msg.textContent = "Kirana Insights could not start. Please reload the page.";
      clearChildren(screenEl); screenEl.appendChild(msg);
    }
    return;
  }

  var SVGNS = "http://www.w3.org/2000/svg";
  var DATASET_ID = "A"; // the one dataset the app shows
  var POLL_MS = 30000;
  var FETCH_TIMEOUT_MS = 8000;
  var TONE_WORDS = { attention: "Needs attention", positive: "Good news", neutral: "For your info" };
  var IS_HTTP = location.protocol === "http:" || location.protocol === "https:";
  var FAMILY_TAGS = { revenue: "Sales", timing: "Timing", customers: "Customers", ticket: "Ticket size", bank: "Payments", peers: "Peers", calendar: "Calendar" };

  var state = {
    datasetId: null,
    storeId: null,
    storeByDataset: {},
    expanded: new Set(),   // open Samjhiye cards survive a data refresh
    data: {},              // id -> { dataset, fp }  last known good copy
    uid: 0,
    polling: false,
    again: false
  };
  var statusEl = document.getElementById("live-status");
  var liveClient = null;   // set by startLive() only when js/config.js names a Supabase project
  var liveSignal = { channel: "unknown", loadOk: null, everLoaded: false };

  // ---------- DOM helpers ----------

  // Works on old WebViews that lack replaceChildren.
  function clearChildren(node) {
    while (node.firstChild) node.removeChild(node.firstChild);
  }

  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined && text !== null) n.textContent = String(text);
    return n;
  }

  function add(parent) {
    for (var i = 1; i < arguments.length; i++) if (arguments[i]) parent.appendChild(arguments[i]);
    return parent;
  }

  function svgEl(tag, attrs, parent) {
    var n = document.createElementNS(SVGNS, tag);
    for (var k in attrs) if (Object.prototype.hasOwnProperty.call(attrs, k)) n.setAttribute(k, String(attrs[k]));
    if (parent) parent.appendChild(n);
    return n;
  }

  function icon(parts, size, cls) {
    var s = svgEl("svg", { viewBox: "0 0 24 24", width: size, height: size, fill: "none", stroke: "currentColor", "stroke-width": 2, "stroke-linecap": "round", "stroke-linejoin": "round", "aria-hidden": "true", focusable: "false" });
    if (cls) s.setAttribute("class", cls);
    parts.forEach(function (p) { svgEl(p[0], p[1], s); });
    return s;
  }

  var ICON_CHEVRON = [["path", { d: "M6 9l6 6 6-6" }]];
  var ICON_INFO = [["circle", { cx: 12, cy: 12, r: 10 }], ["path", { d: "M12 16v-4" }], ["path", { d: "M12 8h.01" }]];
  var ICON_CHECK = [["path", { d: "M22 11.1V12a10 10 0 1 1-5.9-9.1" }], ["path", { d: "M22 4 12 14 9 11" }]];
  var ICON_PHONE = [["path", { d: "M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.79 19.79 0 0 1-3.07-8.67A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72 12.84 12.84 0 0 0 .7 2.81 2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45 12.84 12.84 0 0 0 2.81.7A2 2 0 0 1 22 16.92z" }]];

  // Polite screen-reader message in the page's status region.
  function announce(text) {
    var live = document.getElementById("live");
    if (live) live.textContent = text;
  }

  function report(e) {
    try { console.error(e); } catch (ignore) { /* no console */ }
  }

  function placeholder(title, text) {
    var box = el("div", "placeholder");
    add(box, el("strong", null, title), document.createTextNode(text || "This section isn't available right now."));
    return box;
  }

  // Runs one section. If it throws or returns nothing, only that section shows a quiet placeholder.
  function guard(label, fn) {
    try {
      var node = fn();
      if (node) return node;
    } catch (e) {
      report(e);
    }
    return placeholder(label);
  }

  // ---------- data ----------

  function fingerprint(raw) {
    try { return JSON.stringify(raw); } catch (e) { return null; }
  }

  function loadEmbedded() {
    var all = window.KIRANA_DATASETS;
    if (!all || typeof all !== "object") return;
    Object.keys(all).forEach(function (id) {
      if (state.data[id]) return; // keep a copy that was already loaded or refreshed
      var res = K.validateDataset(all[id], id);
      if (res.ok) state.data[id] = { dataset: res.dataset, fp: fingerprint(all[id]) };
    });
  }

  // fetch with a time limit so one hung request can never stop polling for good
  function fetchText(url) {
    var ctl = typeof AbortController === "function" ? new AbortController() : null;
    var timer;
    var limit = new Promise(function (resolve, reject) {
      timer = setTimeout(function () { if (ctl) ctl.abort(); reject(new Error("timeout")); }, FETCH_TIMEOUT_MS);
    });
    var req = fetch(url, { cache: "no-store", signal: ctl ? ctl.signal : undefined }).then(function (res) {
      if (res.status === 404) return null; // file not there: not a failure
      if (!res.ok) throw new Error("HTTP " + res.status);
      return res.text();
    });
    return Promise.race([req, limit]).then(function (v) { clearTimeout(timer); return v; }, function (e) { clearTimeout(timer); throw e; });
  }

  // Validates a dataset object from either source and swaps it in when it differs from the copy on screen.
  function applyRaw(id, raw, text) {
    var res = K.validateDataset(raw, id);
    if (!res.ok) throw new Error("invalid dataset " + id);
    var fp = fingerprint(raw);
    var cur = state.data[id];
    if (cur && cur.fp === fp) { if (text) cur.raw = text; return; }
    state.data[id] = { dataset: res.dataset, fp: fp, raw: text || null };
    if (state.datasetId) { refreshAfterSwap(id); return; }
    // first data ever (no embedded copy): open the shop named in the link, else the default
    var h = readHash();
    if (h && h.d === DATASET_ID && h.s) state.storeByDataset[DATASET_ID] = h.s;
    selectDataset(id);
  }

  function loadFromFile(id) {
    return fetchText("data/dataset-" + encodeURIComponent(id) + ".json").then(function (text) {
      if (text === null) return;
      var cur = state.data[id];
      if (cur && cur.raw === text) return; // unchanged file: skip parsing, validating and re-rendering
      applyRaw(id, JSON.parse(text), text);
    });
  }

  function withTimeout(promise) {
    var timer;
    var limit = new Promise(function (resolve, reject) {
      timer = setTimeout(function () { reject(new Error("timeout")); }, FETCH_TIMEOUT_MS);
    });
    return Promise.race([promise, limit]).then(function (v) { clearTimeout(timer); return v; },
      function (e) { clearTimeout(timer); throw e; });
  }

  function loadFromLive(id) {
    return withTimeout(window.KiranaLive.load(liveClient))
      .then(function (raw) { applyRaw(id, raw, null); })
      .then(function () { setLoadResult(true); }, function (e) { setLoadResult(false); throw e; });
  }

  function fetchDataset(id) {
    return (liveClient ? loadFromLive(id) : loadFromFile(id)).catch(function () {
      // keep the last good copy; a bad or failed fetch is ignored silently
    });
  }

  // Only the dataset on screen is refreshed, and never while the tab is hidden.
  // A request that arrives while one is running (a live event) is remembered and run right after.
  function fetchAll() {
    if (!IS_HTTP || typeof fetch !== "function" || document.hidden) return Promise.resolve();
    if (state.polling) { state.again = true; return Promise.resolve(); }
    state.polling = true;
    function done() {
      state.polling = false;
      if (state.again) { state.again = false; fetchAll(); }
    }
    return fetchDataset(state.datasetId || DATASET_ID).then(done, done);
  }

  // ---------- live data (Supabase) ----------

  var WORDS = { live: "Live", connecting: "Connecting…", reconnecting: "Reconnecting…", offline: "Offline copy" };

  function showStatus() {
    if (!statusEl) return;
    if (!liveClient) { statusEl.hidden = true; return; }
    var s = window.KiranaLive.displayStatus({ channel: liveSignal.channel, loadOk: liveSignal.loadOk, haveData: liveSignal.everLoaded });
    statusEl.hidden = false;
    statusEl.textContent = WORDS[s] || WORDS.connecting;
    statusEl.setAttribute("data-state", s);
  }

  function setLoadResult(ok) {
    liveSignal.loadOk = ok;
    if (ok) liveSignal.everLoaded = true;
    showStatus();
  }

  function startLive() {
    if (!window.KiranaLive) return;
    try { liveClient = window.KiranaLive.connect(window); } catch (e) { report(e); liveClient = null; }
    if (!liveClient) return;
    showStatus();
    try {
      window.KiranaLive.subscribe(liveClient, {
        onChange: fetchAll,
        onStatus: function (s) { liveSignal.channel = s; showStatus(); }
      });
    } catch (e) {
      report(e);
      liveSignal.channel = "lost";
      showStatus();
    }
  }

  function refreshAfterSwap(id) {
    if (id !== state.datasetId) return;
    var ds = state.data[id].dataset;
    if (!ds.byId.has(state.storeId)) {
      var s = K.pickDefaultStore(ds, null);
      state.storeId = s ? s.id : null;
      state.storeByDataset[id] = state.storeId;
    }
    renderScreen({ animate: false, keepScroll: true });
  }

  // ---------- selection ----------

  function writeHash() {
    if (!state.datasetId) return;
    var h = "#d=" + encodeURIComponent(state.datasetId) + (state.storeId ? "&s=" + encodeURIComponent(state.storeId) : "");
    try { history.replaceState(null, "", h); } catch (e) { /* ignore */ }
  }

  function readHash() {
    try {
      var m = /^#d=([^&]{1,12})(?:&s=([^&]{1,64}))?$/.exec(location.hash);
      if (!m) return null;
      return { d: decodeURIComponent(m[1]), s: m[2] ? decodeURIComponent(m[2]) : null };
    } catch (e) {
      return null;
    }
  }

  function selectDataset(id) {
    var entry = state.data[id];
    if (!entry) return;
    state.datasetId = id;
    var store = K.pickDefaultStore(entry.dataset, state.storeByDataset[id]);
    state.storeId = store ? store.id : null;
    state.storeByDataset[id] = state.storeId;
    writeHash();
    renderScreen({ animate: true, resetScroll: true });
  }

  function selectStore(storeId) {
    var entry = state.data[state.datasetId];
    if (!entry || !entry.dataset.byId.has(storeId)) return;
    state.storeId = storeId;
    state.storeByDataset[state.datasetId] = storeId;
    writeHash();
    renderScreen({ animate: true, resetScroll: true });
    var shown = entry.dataset.byId.get(storeId);
    if (shown) announce("Showing " + shown.name + (shown.area ? ", " + shown.area : ""));
  }

  // Lets a pasted link such as index.html#d=A&s=A-0101 jump straight to a shop.
  window.addEventListener("hashchange", function () {
    var h = readHash();
    if (h && h.d === DATASET_ID && h.s && h.s !== state.storeId) selectStore(h.s);
  });

  // ---------- sections ----------

  function pickerSection(ds, store) {
    var pk = K.buildPicker(ds);
    var wrap = el("section", "picker");
    wrap.setAttribute("aria-label", "Choose a shop");
    var stores = pk.featured.map(function (f) { return f.store; }).concat(pk.others);
    var labels = K.pickerLabels(stores);
    var sw = el("div", "select-wrap on-bg");
    var lab = el("label", "sr-only", "Choose a shop");
    var sel = el("select");
    sel.id = "store-select";
    lab.setAttribute("for", "store-select");
    stores.forEach(function (st, i) {
      var o = el("option", null, labels[i]);
      o.value = st.id;
      sel.appendChild(o);
    });
    sel.value = store.id;
    sel.addEventListener("change", function () { if (sel.value) selectStore(sel.value); });
    add(sw, lab, sel);
    wrap.appendChild(sw);
    if (pk.hidden > 0) {
      add(wrap, el("p", "picker-note", "Showing " + K.formatInt(pk.total - pk.hidden) + " of " + K.formatInt(pk.total) + " shops"));
    }
    return wrap;
  }

  function storeHeadSection(store) {
    var sec = el("section", "store-head");
    add(sec, el("h2", "store-name", store.name));
    if (store.area) add(sec, el("p", "store-area", store.area));
    return sec;
  }

  function changeChip(k) {
    var chip = el("span", "chg");
    if (k.changePct === null) {
      chip.classList.add("chg-flat");
      chip.textContent = K.DASH + " vs previous week";
      return chip;
    }
    var v = k.changePct;
    var dir = Math.abs(v) < 0.05 ? "flat" : v > 0 ? "up" : "down";
    chip.classList.add("chg-" + dir);
    var arrow = el("span", null, dir === "up" ? "\u25B2" : dir === "down" ? "\u25BC" : "\u25CF");
    arrow.setAttribute("aria-hidden", "true");
    add(chip, arrow, document.createTextNode(Math.abs(v).toFixed(1) + "%"));
    var word = dir === "up" ? "Up " : dir === "down" ? "Down " : "No change, ";
    chip.setAttribute("aria-label", word + Math.abs(v).toFixed(1) + " percent compared with the previous week");
    return chip;
  }

  // "₹28,524" -> a smaller, lighter rupee sign followed by the digits (text content is unchanged)
  function rupeeValue(cls, text) {
    var p = el("p", cls);
    var i = text.indexOf("\u20B9");
    if (i < 0) { p.textContent = text; return p; }
    add(p, document.createTextNode(text.slice(0, i)), el("span", "rupee", "\u20B9"), document.createTextNode(text.slice(i + 1)));
    return p;
  }

  function kpiSection(store) {
    var k = store.kpis;
    var sec = el("section", "kpi");
    sec.setAttribute("aria-label", "This week at a glance");
    add(sec, el("p", "kpi-label", "UPI sales \u00B7 last 7 days"), rupeeValue("kpi-value", K.formatINR(k.sales7d)));
    var row = el("div", "kpi-change-row");
    row.appendChild(changeChip(k));
    if (k.salesPrev7d !== null) row.appendChild(el("span", "kpi-prev", "vs " + K.formatINR(k.salesPrev7d) + " the week before"));
    sec.appendChild(row);
    var line = K.summaryLine(k, store.hourly);
    if (line) sec.appendChild(el("p", "kpi-sentence", line.replace(/(\d) (am|pm)/g, "$1\u00A0$2").replace(/(\d)\u2013(\d)/g, "$1\u2060\u2013\u2060$2"))); // keep "6–8 pm" together

    var grid = el("div", "kpi-row");
    var cells = [
      ["Payments", K.formatInt(k.txn7d)],
      ["Average payment", K.formatINR(k.avgTicket)],
      ["Customers", K.formatInt(k.uniqueCustomers)],
      ["Repeat rate", k.repeatRate === null ? K.DASH : K.formatPct(k.repeatRate, k.repeatRate % 1 === 0 ? 0 : 1)]
    ];
    cells.forEach(function (c) {
      add(grid, add(el("div", "kpi-stat"), el("p", "kpi-stat-value", c[1]), el("p", "kpi-stat-label", c[0])));
    });
    sec.appendChild(grid);
    return sec;
  }

  // A bordered row that opens and closes in place; its open state survives a redraw (state.expanded).
  function expandable(label, iconParts, content, key) {
    var open = state.expanded.has(key);
    var n = ++state.uid;
    var box = el("div", "samjhiye" + (open ? " open" : ""));
    var btn = el("button", "samjhiye-btn");
    btn.type = "button";
    btn.id = "sj-btn-" + n;
    btn.setAttribute("data-key", key);
    btn.setAttribute("aria-expanded", open ? "true" : "false");
    btn.setAttribute("aria-controls", "sj-panel-" + n);
    add(btn, icon(iconParts, 20, "ico"), el("span", "grow", label), icon(ICON_CHEVRON, 20, "chev"));

    var panel = el("div", "samjhiye-panel");
    panel.id = "sj-panel-" + n;
    panel.setAttribute("role", "region");
    panel.setAttribute("aria-labelledby", btn.id);
    add(panel, add(el("div", "samjhiye-inner"), content));

    btn.addEventListener("click", function () {
      var now = !box.classList.contains("open");
      box.classList.toggle("open", now);
      btn.setAttribute("aria-expanded", now ? "true" : "false");
      if (now) state.expanded.add(key); else state.expanded["delete"](key);
    });
    return add(box, btn, panel);
  }

  function samjhiyeBlock(text, key) {
    var p = el("p", "samjhiye-text", text);
    p.setAttribute("lang", "hi-Latn");
    return expandable("Know more", ICON_INFO, p, key);
  }

  // ---------- graphs inside the insight cards (drawn from the card's own numbers and the shop's live tables) ----------

  function compareBars(c) {
    var box = el("div", "cmp");
    add(box, el("h3", "card-title", "Average payment"), el("p", "card-sub", "Last 28 days, you against shops like yours"));
    var max = Math.max(c.ticket, c.peer) || 1;
    [["You", c.ticket, "cmp-you"], ["Shops like yours", c.peer, "cmp-peer"]].forEach(function (r) {
      var bar = el("span", "cmp-bar " + r[2]);
      bar.style.width = Math.max(r[1] > 0 ? 3 : 0, (r[1] / max) * 100).toFixed(1) + "%";
      add(box, add(el("div", "cmp-row"), el("span", "cmp-label", r[0]), add(el("span", "cmp-track"), bar), el("span", "cmp-val", K.formatINR(r[1]))));
    });
    box.setAttribute("role", "img");
    box.setAttribute("aria-label", "Average payment: you " + K.formatINR(c.ticket) + ", shops like yours " + K.formatINR(c.peer));
    return box;
  }

  function regularsList(rows, key) {
    var list = el("ul", "regulars");
    rows.forEach(function (r) {
      add(list, add(el("li", "regulars-row"),
        el("span", "regulars-id", "Customer " + r.payerId),
        el("span", "regulars-meta", "Used to spend about " + K.formatINR(r.monthly) + " a month \u00B7 last paid " + r.daysSilent + " days ago")));
    });
    var label = "See the " + rows.length + " regular" + (rows.length === 1 ? "" : "s") + " to call";
    return expandable(label, ICON_PHONE, list, key);
  }

  function newReturningPie(c) {
    var box = el("div", "pie-wrap");
    add(box, el("h3", "card-title", "Payments received this week"), el("p", "card-sub", "Last 7 days, from new customers and returning ones"));
    var total = c.newInr + c.returningInr;
    var parts = [["New customers", c.newInr, "pie-new", "sw-new"], ["Returning customers", c.returningInr, "pie-ret", "sw-ret"]];
    var S = 120, R = 56, C = S / 2, angle = -Math.PI / 2;
    var summary = parts.map(function (p) { return p[0] + " " + K.formatINR(p[1]); }).join(", ");
    var svg = svgEl("svg", { "class": "pie", viewBox: "0 0 " + S + " " + S, role: "img", "aria-label": "Pie chart of payments received in the last 7 days: " + summary });
    parts.forEach(function (p) {
      var frac = p[1] / total;
      if (!(frac > 0)) return;
      if (frac >= 0.9999) { svgEl("circle", { "class": "slice " + p[2], cx: C, cy: C, r: R }, svg); return; }
      var next = angle + frac * 2 * Math.PI;
      var x1 = C + R * Math.cos(angle), y1 = C + R * Math.sin(angle), x2 = C + R * Math.cos(next), y2 = C + R * Math.sin(next);
      svgEl("path", { "class": "slice " + p[2], d: "M" + C + " " + C + " L" + x1.toFixed(2) + " " + y1.toFixed(2) + " A" + R + " " + R + " 0 " + (frac > 0.5 ? 1 : 0) + " 1 " + x2.toFixed(2) + " " + y2.toFixed(2) + " Z" }, svg);
      angle = next;
    });
    var legend = el("ul", "legend legend-col");
    parts.forEach(function (p) {
      legend.appendChild(legendItem(p[3], p[0] + " \u00B7 " + K.formatINR(p[1]) + " (" + Math.round((p[1] / total) * 100) + "%)"));
    });
    return add(box, add(el("div", "pie-row"), svg, legend));
  }

  // The graph that belongs to a card, or null. A missing or malformed number just means no graph.
  function insightVisual(ins, store, key) {
    var c = ins.chart || {}, node = null;
    try {
      if (ins.triggerId === "T5" && store.hourly) node = hourlyCard(store, true);
      else if (ins.triggerId === "T21" && store.outlook) node = outlookCard(store, true);
      else if (ins.triggerId === "T12" && typeof c.ticket === "number" && typeof c.peer === "number") node = compareBars(c);
      else if (ins.triggerId === "T9" && c.lapsedPayers) node = regularsList(c.lapsedPayers, key + "|calls");
      else if (ins.triggerId === "T10" && typeof c.newInr === "number") node = newReturningPie(c);
    } catch (e) {
      report(e);
      node = null;
    }
    // The regulars list is already a bordered row of its own, so it gets no second box around it.
    return node ? add(el("div", ins.triggerId === "T9" ? "visual visual-bare" : "visual"), node) : null;
  }

  function hasInsight(store, triggerId) {
    return store.insights.some(function (i) { return i.triggerId === triggerId; });
  }

  function insightCard(ins, rank, key, store) {
    var card = el("article", "card insight tone-" + ins.tone);
    var body = el("div", "insight-body");
    var top = el("div", "tone-row");
    var dot = el("span", "tone-dot");
    dot.setAttribute("aria-hidden", "true");
    add(top, add(el("span", "tone-label"), dot, el("span", "tone-word", TONE_WORDS[ins.tone] || TONE_WORDS.neutral)));
    if (FAMILY_TAGS[ins.family]) top.appendChild(el("span", "insight-tag", FAMILY_TAGS[ins.family]));
    add(body, top, el("h4", "insight-action", ins.actionTitle));
    if (ins.impactLabel) body.appendChild(el("span", "impact", ins.impactLabel));
    if (ins.why) body.appendChild(el("p", "insight-why", ins.why));

    var fact = ins.sawTitle || ins.sawEvidence;
    if (fact) body.appendChild(el("p", "insight-fact", fact));
    var visual = insightVisual(ins, store, key);
    if (visual) body.appendChild(visual);
    if (ins.samjhiye) body.appendChild(samjhiyeBlock(ins.samjhiye, key));
    card.appendChild(body);
    return card;
  }

  function insightsSection(store) {
    var sec = el("section", "stack-sm");
    sec.appendChild(el("h3", "section-title", "Your top insights this week"));
    if (!store.insights.length) {
      var empty = el("div", "card empty");
      add(empty, icon(ICON_CHECK, 40, "ico"), el("p", "empty-title", "No new insights this week"),
        el("p", "empty-text", "We'll show new ideas here as soon as your sales give us something to act on."));
      sec.appendChild(empty);
      return sec;
    }
    store.insights.forEach(function (ins, i) {
      var key = state.datasetId + "|" + store.id + "|" + ins.id;
      sec.appendChild(guard("Insight " + (i + 1), function () { return insightCard(ins, i + 1, key, store); }));
    });
    return sec;
  }

  // ---------- charts ----------

  function chartCard(title, sub, plain) {
    var card = plain ? el("div") : el("section", "card");
    add(card, el("h3", "card-title", title), el("p", "card-sub", sub));
    return card;
  }

  function legendItem(swClass, text) {
    return add(el("li"), el("span", "sw " + swClass), document.createTextNode(text));
  }

  function hourlyCard(store, plain) {
    var card = chartCard("Sales by hour", "Share of your UPI sales in each hour, last 4 weeks", plain);
    var h = store.hourly;
    if (!h) return add(card, placeholder("Chart not available", "Hourly sales will show here once the data is ready."));

    var W = 320, H = 170, top = 24, bottom = 24, padX = 4;
    var slot = (W - padX * 2) / 24, barW = 9, plotH = H - top - bottom;
    var max = Math.max.apply(null, h.shares) || 1;
    var base = H - bottom;
    var caption = h.rush.length
      ? "Your busiest hours are " + K.rushWindows(h.rush) + ", bringing about " + Math.round(h.rush.reduce(function (a, x) { return a + h.shares[x]; }, 0)) + "% of your UPI sales over the last 4 weeks."
      : "No clear rush hour in the last 4 weeks.";

    var svg = svgEl("svg", { "class": "chart", viewBox: "0 0 " + W + " " + H, role: "img", "aria-label": "Bar chart of UPI sales by hour. " + caption });
    svgEl("line", { "class": "axis", x1: padX, x2: W - padX, y1: base + 0.5, y2: base + 0.5 }, svg);
    h.shares.forEach(function (v, hr) {
      var bh = Math.max(v > 0 ? 2 : 0, (v / max) * plotH);
      var cls = "bar" + (h.rush.indexOf(hr) !== -1 ? " bar-rush" : "");
      svgEl("rect", { "class": cls, x: padX + hr * slot + (slot - barW) / 2, y: base - bh, width: barW, height: bh, rx: 3 }, svg);
    });
    // One label per rush run, centred over its bars.
    var runs = [], sorted = h.rush.slice().sort(function (a, b) { return a - b; });
    sorted.forEach(function (hr) {
      var last = runs[runs.length - 1];
      if (last && last[last.length - 1] === hr - 1) last.push(hr); else runs.push([hr]);
    });
    runs.forEach(function (run) {
      var total = run.reduce(function (a, hr) { return a + h.shares[hr]; }, 0);
      var tallest = Math.max.apply(null, run.map(function (hr) { return h.shares[hr]; }));
      var cx = padX + (run[0] + run[run.length - 1] + 1) * slot / 2;
      var t = svgEl("text", { "class": "val", x: cx, y: base - (tallest / max) * plotH - 6, "text-anchor": "middle" }, svg);
      t.textContent = Math.round(total) + "%";
    });
    [[0, "12 AM", "start"], [6, "6 AM", "middle"], [12, "12 PM", "middle"], [18, "6 PM", "middle"]].forEach(function (a) {
      var x = a[0] === 0 ? padX : padX + a[0] * slot + slot / 2;
      var t = svgEl("text", { x: x, y: H - 6, "text-anchor": a[2] }, svg);
      t.textContent = a[1];
    });
    card.appendChild(svg);
    var legend = el("ul", "legend");
    add(legend, legendItem("sw-rush", "Rush hours"), legendItem("sw-rest", "Other hours"));
    add(card, legend, el("p", "caption", caption));
    return card;
  }

  // The two charts share one card, separated by a hairline.
  function chartsGroupCard(store) {
    var card = el("section", "card card-group");
    // The hourly chart moves into the rush-hour card when the shop has one.
    if (!(store.hourly && hasInsight(store, "T5"))) {
      add(card, guard("Sales by hour", function () { return hourlyCard(store, true); }), el("div", "card-divider"));
    }
    add(card, guard("Last 28 days", function () { return trendCard(store, true); }));
    return card;
  }

  function niceStep(raw) {
    if (!(raw > 0)) return 1;
    var p = Math.pow(10, Math.floor(Math.log(raw) / Math.LN10));
    var f = raw / p;
    return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 2.5 ? 2.5 : f <= 5 ? 5 : 10) * p;
  }

  function runsOf(values) {
    var runs = [], cur = [];
    values.forEach(function (v, i) {
      if (v === null) { if (cur.length) runs.push(cur); cur = []; } else cur.push(i);
    });
    if (cur.length) runs.push(cur);
    return runs;
  }

  // One sentence for screen readers: last 7 days against the 7 before them.
  function trendSummary(daily) {
    var a = 0, b = 0, na = 0, nb = 0;
    daily.forEach(function (d, i) {
      if (d.sales === null) return;
      if (i >= 21) { a += d.sales; na++; } else if (i >= 14) { b += d.sales; nb++; }
    });
    if (na < 5 || nb < 5 || b <= 0) return "";
    var pct = Math.round(((a / na) / (b / nb) - 1) * 100);
    return "The last week is " + (pct === 0 ? "about the same as" : Math.abs(pct) + "% " + (pct > 0 ? "above" : "below")) + " the week before.";
  }

  function trendCard(store, plain) {
    var card = chartCard("Last 28 days", "Daily UPI sales against your usual level", plain);
    var daily = store.daily;
    if (!daily) return add(card, placeholder("Chart not available", "The 28-day trend will show here once the data is ready."));

    var W = 320, H = 196, ml = 46, mr = 8, mt = 12, mb = 28;
    var vals = [];
    daily.forEach(function (d) { if (d.sales !== null) vals.push(d.sales); if (d.baseline !== null) vals.push(d.baseline); });
    var min = Math.min.apply(null, vals), max = Math.max.apply(null, vals);
    if (max === min) { max = max * 1.1 + 1; min = Math.max(0, min * 0.9); }
    var range = max - min;
    var step = niceStep((max + range * 0.08 - Math.max(0, min - range * 0.25)) / 3);
    var lo = Math.floor(Math.max(0, min - range * 0.25) / step) * step;
    var hi = Math.ceil((max + range * 0.08) / step) * step;
    var plotW = W - ml - mr, plotH = H - mt - mb;
    var X = function (i) { return ml + (i * plotW) / 27; };
    var Y = function (v) { return mt + plotH - ((v - lo) / (hi - lo)) * plotH; };

    var svg = svgEl("svg", { "class": "chart", viewBox: "0 0 " + W + " " + H, role: "img", "aria-label": "Line chart of daily UPI sales for the last 28 days, with your usual level as a dashed line. " + trendSummary(daily) });
    var defs = svgEl("defs", {}, svg);
    var grad = svgEl("linearGradient", { id: "trendFill", x1: 0, y1: 0, x2: 0, y2: 1 }, defs);
    svgEl("stop", { offset: "0%", "stop-color": "#172B75", "stop-opacity": 0.2 }, grad);
    svgEl("stop", { offset: "100%", "stop-color": "#172B75", "stop-opacity": 0 }, grad);

    for (var t = lo, guardN = 0; t <= hi + step / 1000 && guardN < 8; t += step, guardN++) {
      svgEl("line", { "class": "grid", x1: ml, x2: W - mr, y1: Y(t), y2: Y(t) }, svg);
      var lbl = svgEl("text", { x: ml - 8, y: Y(t) + 4, "text-anchor": "end" }, svg);
      lbl.textContent = K.formatINRCompact(t);
    }

    var path = function (idx, pick) {
      return idx.map(function (i, n) { return (n ? "L" : "M") + X(i).toFixed(1) + " " + Y(pick(i)).toFixed(1); }).join(" ");
    };
    var salesVals = daily.map(function (d) { return d.sales; });
    var baseVals = daily.map(function (d) { return d.baseline; });
    var baseY = Y(lo);

    runsOf(salesVals).forEach(function (run) {
      if (run.length < 2) return;
      svgEl("path", { "class": "area", d: path(run, function (i) { return salesVals[i]; }) + " L" + X(run[run.length - 1]).toFixed(1) + " " + baseY.toFixed(1) + " L" + X(run[0]).toFixed(1) + " " + baseY.toFixed(1) + " Z" }, svg);
    });
    runsOf(baseVals).forEach(function (run) {
      if (run.length < 2) return;
      svgEl("path", { "class": "baseline", d: path(run, function (i) { return baseVals[i]; }) }, svg);
    });
    var lastIdx = -1;
    runsOf(salesVals).forEach(function (run) {
      if (run.length >= 2) svgEl("path", { "class": "line", d: path(run, function (i) { return salesVals[i]; }) }, svg);
      else svgEl("circle", { "class": "dot", cx: X(run[0]), cy: Y(salesVals[run[0]]), r: 3 }, svg);
      lastIdx = run[run.length - 1];
    });
    if (lastIdx >= 0) svgEl("circle", { "class": "dot", cx: X(lastIdx), cy: Y(salesVals[lastIdx]), r: 4.5 }, svg);

    [[0, "start"], [14, "middle"], [27, "end"]].forEach(function (a) {
      var d = daily[a[0]].date;
      if (!d) return;
      var tx = svgEl("text", { x: X(a[0]), y: H - 8, "text-anchor": a[1] }, svg);
      tx.textContent = K.formatDayMonth(d);
    });
    card.appendChild(svg);
    var legend = el("ul", "legend");
    add(legend, legendItem("sw-line", "UPI sales"), legendItem("sw-dash", "Usual level"));
    card.appendChild(legend);
    return card;
  }

  function peerCard(store) {
    var p = store.peer;
    if (!p) return add(chartCard("You vs shops like yours", "Shops of your size nearby"), placeholder("Not available", "Peer comparison will show here once the data is ready."));
    var card = el("section", "card");
    card.appendChild(el("h3", "card-title", "You vs shops like yours"));
    var head = el("div", "peer-head");
    var big = el("p", "peer-pct", p.percentile);
    big.appendChild(el("small", null, "%"));
    head.appendChild(big);
    if (p.tierLabel) head.appendChild(el("span", "chip cyan", p.tierLabel));
    card.appendChild(head);
    var sentence = K.peerSentence(p);
    if (sentence) card.appendChild(el("p", "peer-sentence", sentence));
    var track = el("div", "track");
    track.style.setProperty("--p", String(p.percentile / 100));
    track.appendChild(el("span", "marker"));
    track.setAttribute("role", "img");
    track.setAttribute("aria-label", "You are at the " + K.ordinal(p.percentile) + " percentile");
    card.appendChild(track);
    add(card, add(el("div", "track-ends"), el("span", null, "Earn less"), el("span", null, "Earn more")));
    return card;
  }

  function outlookCard(store, plain) {
    var o = store.outlook;
    var card = chartCard("UPI money coming in, next 7 days", "Plan your stock orders around this range. Cash sales are not included.", plain);
    if (!o) return add(card, placeholder("Not available", "The outlook will show here once the data is ready."));
    var frac = o.high > o.low ? (o.mid - o.low) / (o.high - o.low) : 0.5;
    var range = el("div", "range");
    range.appendChild(el("span", "range-fill"));
    var mid = el("span", "range-mid");
    mid.style.setProperty("--m", (6 + 88 * frac).toFixed(1) + "%");
    range.appendChild(mid);
    range.setAttribute("role", "img");
    range.setAttribute("aria-label", "Expected between " + K.formatINR(o.low) + " and " + K.formatINR(o.high) + ", most likely " + K.formatINR(o.mid));
    card.appendChild(range);
    var cols = el("div", "range-cols");
    [["Low", o.low, ""], ["Most likely", o.mid, " mid"], ["High", o.high, ""]].forEach(function (c) {
      add(cols, add(el("div", "range-col" + c[2]), el("p", "range-k", c[0]), el("p", "range-v", K.formatINR(c[1]))));
    });
    card.appendChild(cols);
    if (o.label) card.appendChild(el("p", "caption", o.label));
    return card;
  }

  // ---------- screen ----------

  function emptyScreen() {
    var box = el("div", "card empty");
    add(box, icon(ICON_CHECK, 40, "ico"), el("p", "empty-title", "No shop data to show right now"),
      el("p", "empty-text", "Please try again in a moment."));
    return box;
  }

  function renderScreen(opts) {
    var o = opts || {};
    var previousTop = screenEl.scrollTop;
    // keep keyboard focus on the same control across a re-render
    var active = document.activeElement;
    var focusId = active && active.id === "store-select" ? "store-select" : null;
    var focusKey = active && active.getAttribute && active.getAttribute("data-key");
    var stack = el("div", "stack");
    try {
      var entry = state.data[state.datasetId];
      var ds = entry && entry.dataset;
      var store = ds && ds.byId.get(state.storeId);
      if (!ds || !store) {
        stack.appendChild(emptyScreen());
      } else {
        var sections = [
          ["Shops", function () { return pickerSection(ds, store); }],
          ["Shop details", function () { return storeHeadSection(store); }],
          ["This week", function () { return kpiSection(store); }],
          ["Insights", function () { return insightsSection(store); }],
          ["Charts", function () { return chartsGroupCard(store); }],
          ["How you compare", function () { return peerCard(store); }],
          ["Next 7 days", function () { return outlookCard(store); }]
        ].filter(function (s) {
          // The next-7-days range moves into the festival card when the shop has one.
          return !(s[0] === "Next 7 days" && store.outlook && hasInsight(store, "T21"));
        });
        sections.forEach(function (s, i) {
          var node = guard(s[0], s[1]);
          if (o.animate) { node.classList.add("rise"); node.style.setProperty("--i", String(i)); }
          stack.appendChild(node);
        });
      }
    } catch (e) {
      report(e);
      stack = el("div", "stack");
      stack.appendChild(placeholder("Something went wrong", "Please pick another shop or reload the page."));
    }
    clearChildren(screenEl);
    screenEl.appendChild(stack);
    screenEl.scrollTop = o.resetScroll ? 0 : previousTop;
    var again = focusId ? document.getElementById(focusId)
      : focusKey ? Array.prototype.filter.call(screenEl.querySelectorAll("[data-key]"), function (b) { return b.getAttribute("data-key") === focusKey; })[0]
      : null;
    if (again && typeof again.focus === "function") { try { again.focus({ preventScroll: true }); } catch (e) { again.focus(); } }
  }

  // ---------- start ----------

  function start() {
    loadEmbedded();
    var hash = readHash();
    if (state.data[DATASET_ID]) {
      if (hash && hash.d === DATASET_ID && hash.s) state.storeByDataset[DATASET_ID] = hash.s;
      selectDataset(DATASET_ID);
    } else {
      renderScreen({ animate: false });
    }
    if (IS_HTTP) {
      startLive();
      fetchAll();
      setInterval(fetchAll, POLL_MS);
      document.addEventListener("visibilitychange", function () { if (!document.hidden) fetchAll(); });
    }
  }

  function init() { start(); }

  try {
    init();
  } catch (e) {
    report(e);
    clearChildren(screenEl);
    screenEl.appendChild(placeholder("Something went wrong", "Please reload the page."));
  }
})();
