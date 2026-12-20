/*
 * Kirana Insights - live data from Supabase. UMD: window.KiranaLive in the browser,
 * module.exports under Node (used by tests/js).
 *
 * Reads the 7 public result tables with the anon key and rebuilds the dataset object that
 * app.js already knows (same shape as data/dataset-A.json). Nothing here can write: the anon
 * role has no write policy. The `payments` table is not readable with this key.
 */
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.KiranaLive = factory();
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  var TABLES = ["stores", "store_kpis", "store_hourly", "store_daily", "store_peer", "store_outlook", "insights"];
  var HOURS = 24;
  var DEBOUNCE_MS = 300;
  var URL_PATTERN = /^https:\/\/[a-z0-9-]+\.supabase\.co\/?$/;

  function without(row, keys) {
    var out = {};
    Object.keys(row).forEach(function (k) { if (keys.indexOf(k) < 0) out[k] = row[k]; });
    return out;
  }

  function groupByStore(list) {
    var map = {};
    (list || []).forEach(function (row) {
      if (!row || typeof row.store_id !== "string") return;
      (map[row.store_id] = map[row.store_id] || []).push(row);
    });
    return map;
  }

  function byKey(key) {
    return function (a, b) { return a[key] < b[key] ? -1 : a[key] > b[key] ? 1 : 0; };
  }

  function chartsFor(hourly, daily) {
    var share = [];
    for (var h = 0; h < HOURS; h++) share.push(null);
    var rush = [];
    hourly.forEach(function (r) {
      if (typeof r.hour !== "number" || r.hour < 0 || r.hour >= HOURS) return;
      share[r.hour] = r.share_pct;
      if (r.is_rush) rush.push(r.hour);
    });
    rush.sort(function (a, b) { return a - b; });
    var days = daily.slice().sort(byKey("day")).map(function (d) {
      return { date: d.day, sales_inr: d.sales_inr, baseline_inr: d.baseline_inr };
    });
    return { daily_28d: days, hourly_share_pct: share, rush_hours: rush };
  }

  function storeFrom(row, tables) {
    var id = row.store_id;
    var shop = { store_id: id, name: row.name };
    if (row.area != null) shop.area = row.area;
    if (row.size_band != null) shop.size_band = row.size_band;
    var kpis = (tables.kpis[id] || [])[0];
    if (kpis) shop.kpis = without(kpis, ["store_id"]);
    shop.charts = chartsFor(tables.hourly[id] || [], tables.daily[id] || []);
    var peer = (tables.peer[id] || [])[0];
    if (peer) shop.peer = without(peer, ["store_id"]);
    var outlook = (tables.outlook[id] || [])[0];
    if (outlook) shop.outlook = without(outlook, ["store_id"]);
    shop.insights = (tables.insights[id] || []).slice().sort(byKey("rank")).map(function (c) {
      return without(c, ["store_id", "rank"]);
    });
    return shop;
  }

  // The picker shows the demo stories in this order (the pipeline's FEATURED order). Unknown labels go last.
  var STORY_ORDER = ["Rush hours", "Festival prep", "Low average payment"];
  function storyRank(label) {
    var i = STORY_ORDER.indexOf(label);
    return i < 0 ? STORY_ORDER.length : i;
  }

  function newest(rows, key) {
    var best = null;
    rows.forEach(function (r) { if (typeof r[key] === "string" && (best === null || r[key] > best)) best = r[key]; });
    return best;
  }

  // Table rows -> the object app.js feeds to KiranaLib.validateDataset. Pure.
  function assemble(rows) {
    var tables = {
      kpis: groupByStore(rows.store_kpis), hourly: groupByStore(rows.store_hourly),
      daily: groupByStore(rows.store_daily), peer: groupByStore(rows.store_peer),
      outlook: groupByStore(rows.store_outlook), insights: groupByStore(rows.insights)
    };
    var storeRows = (rows.stores || []).filter(function (r) { return r && typeof r.store_id === "string"; })
      .sort(byKey("store_id"));
    var featured = storeRows.filter(function (r) { return r.featured_label; })
      .map(function (r) { return { label: r.featured_label, store_id: r.store_id }; })
      .sort(function (a, b) { return storyRank(a.label) - storyRank(b.label); });
    var datasetId = (storeRows[0] && storeRows[0].dataset_id) || "A";
    return {
      schema_version: 1,
      meta: {
        dataset_id: datasetId, dataset_name: "Dataset " + datasetId, currency: "INR", synthetic: true,
        as_of: newest(storeRows, "as_of"), data_through: newest(storeRows, "data_through"),
        featured: featured, store_count: storeRows.length
      },
      stores: storeRows.map(function (r) { return storeFrom(r, tables); })
    };
  }

  var PAGE = 1000;   // PostgREST returns at most this many rows per request
  var ORDER = {
    stores: ["store_id"], store_kpis: ["store_id"], store_hourly: ["store_id", "hour"],
    store_daily: ["store_id", "day"], store_peer: ["store_id"], store_outlook: ["store_id"], insights: ["insight_id"]
  };

  // One table, page by page in a stable order, so a table larger than the API cap is never cut short.
  function readTable(client, table) {
    var all = [];
    function page(from) {
      var query = client.from(table).select("*");
      ORDER[table].forEach(function (col) { query = query.order(col); });
      return query.range(from, from + PAGE - 1).then(function (res) {
        if (!res || res.error || !Array.isArray(res.data)) {
          throw new Error(table + ": " + (res && res.error && res.error.message || "no data"));
        }
        all = all.concat(res.data);
        return res.data.length < PAGE ? all : page(from + PAGE);
      });
    }
    return page(0);
  }

  // Reads all 7 tables. If any one fails the whole load fails, so a half-read dataset is never shown.
  function load(client) {
    return Promise.all(TABLES.map(function (table) { return readTable(client, table); })).then(function (lists) {
      var rows = {};
      TABLES.forEach(function (table, i) { rows[table] = lists[i]; });
      return assemble(rows);
    });
  }

  function defaultTimers() {
    return {
      setTimeout: function (fn, ms) { return setTimeout(fn, ms); },
      clearTimeout: function (id) { clearTimeout(id); }
    };
  }

  // Any change in any result table asks for one reload, after a quiet period. Delete events cannot be
  // filtered server-side, so nothing is filtered: the reload itself is cheap (about 200 rows).
  function subscribe(client, opts) {
    var timers = opts.timers || defaultTimers();
    var wait = typeof opts.debounceMs === "number" ? opts.debounceMs : DEBOUNCE_MS;
    var pending = null;
    var stopped = false;
    function changed() {
      if (stopped) return;
      if (pending !== null) timers.clearTimeout(pending);
      pending = timers.setTimeout(function () { pending = null; if (!stopped) opts.onChange(); }, wait);
    }
    var channel = client.channel("kirana-live");
    TABLES.forEach(function (table) {
      channel = channel.on("postgres_changes", { event: "*", schema: "public", table: table }, changed);
    });
    var wasLost = false;
    channel.subscribe(function (status) {
      var up = status === "SUBSCRIBED";
      opts.onStatus(up ? "subscribed" : "lost");
      if (up && wasLost) changed();   // events missed during the outage: read again once the socket is back
      wasLost = !up;
    });
    return {
      stop: function () {
        stopped = true;
        if (pending !== null) timers.clearTimeout(pending);
        client.removeChannel(channel);
      }
    };
  }

  // What the small pill in the header says. `channel` is subscribed | lost | unknown.
  function displayStatus(s) {
    if (s.loadOk === false) return s.haveData ? "reconnecting" : "offline";
    if (s.channel === "subscribed" && s.loadOk === true) return "live";
    if (s.channel === "lost") return s.haveData ? "reconnecting" : "offline";
    return "connecting";
  }

  // The browser may only hold a public key: the legacy anon JWT, or a new-style publishable key.
  function publicKey(key) {
    if (/^sb_publishable_[A-Za-z0-9_-]{8,}$/.test(key)) return true;
    var parts = key.split(".");
    if (parts.length !== 3) return false;
    try {
      var b64 = parts[1].replace(/-/g, "+").replace(/_/g, "/");
      var claims = JSON.parse(typeof atob === "function" ? atob(b64) : Buffer.from(b64, "base64").toString());
      return !!claims && claims.role === "anon";
    } catch (e) {
      return false;
    }
  }

  function configured(cfg) {
    return !!cfg && typeof cfg.SUPABASE_URL === "string" && URL_PATTERN.test(cfg.SUPABASE_URL) &&
      typeof cfg.SUPABASE_ANON_KEY === "string" && publicKey(cfg.SUPABASE_ANON_KEY);
  }

  // Builds a supabase-js client from window.KIRANA_CONFIG, or returns null when live data is not set up.
  function connect(win) {
    var cfg = win.KIRANA_CONFIG;
    if (!configured(cfg) || !win.supabase || typeof win.supabase.createClient !== "function") return null;
    return win.supabase.createClient(cfg.SUPABASE_URL, cfg.SUPABASE_ANON_KEY, {
      auth: { persistSession: false, autoRefreshToken: false, detectSessionInUrl: false },
      realtime: { params: { eventsPerSecond: 5 } }
    });
  }

  return {
    TABLES: TABLES, assemble: assemble, load: load, subscribe: subscribe,
    displayStatus: displayStatus, configured: configured, connect: connect
  };
});
