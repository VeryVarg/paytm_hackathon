/*
 * Kirana Insights - pure logic (no DOM). UMD: window.KiranaLib in the browser,
 * module.exports under Node (used by eval/ui-fuzz.mjs).
 *
 * Everything that comes from a dataset file is untrusted. validateDataset()
 * never throws: it returns { ok, dataset, errors }. Each field is checked on
 * its own and degrades to null; an invalid insight card is skipped.
 */
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.KiranaLib = factory();
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  var DASH = "\u2013";
  var RUPEE = "\u20B9";
  var ELLIPSIS = "\u2026";

  // Text limits come from DATA_CONTRACT.md.
  var LIMITS = {
    datasetName: 40,
    featuredLabel: 24,
    storeName: 40,
    area: 48,
    tierLabel: 24,
    outlookLabel: 80,
    impactLabel: 40,
    actionTitle: 90,
    why: 160,
    sawTitle: 110,
    sawEvidence: 320,
    samjhiye: 500,
    idText: 64
  };
  var MAX_INR = 1e9; // absurdly large money values are clamped here
  var MAX_COUNT = 1e9;
  var MAX_PICKER = 500;
  var MAX_INSIGHTS = 3;
  var MAX_INSIGHT_SCAN = 12; // never walk more than this many raw cards per store
  var MAX_ERRORS = 50;

  var SIZE_BANDS = ["small", "medium", "large"];
  var TONES = ["positive", "neutral", "attention"];
  var FAMILIES = ["revenue", "timing", "customers", "ticket", "bank", "peers", "calendar"];
  var MOVEMENTS = ["up", "down", "same"];

  var DEVANAGARI_TEST = /[\u0900-\u097F]/;
  var DEVANAGARI_ALL = /[\u0900-\u097F]/g;
  // C0/C1 controls, zero-width and bidi marks, line/paragraph separators, BOM.
  var CONTROL_ALL = /[\u0000-\u0008\u000B-\u001F\u007F-\u009F\u200B-\u200F\u202A-\u202E\u2028\u2029\u2066-\u2069\uFEFF]/g;

  // ---------- small helpers ----------

  function isObject(v) {
    return v !== null && typeof v === "object" && !Array.isArray(v);
  }

  function isFiniteNumber(v) {
    return typeof v === "number" && isFinite(v);
  }

  function get(obj, key) {
    if (!isObject(obj)) return undefined;
    try {
      return Object.prototype.hasOwnProperty.call(obj, key) ? obj[key] : undefined;
    } catch (e) {
      return undefined;
    }
  }

  function oneOf(v, list) {
    return typeof v === "string" && list.indexOf(v) !== -1 ? v : null;
  }

  // ---------- text ----------

  function truncate(s, max) {
    if (typeof s !== "string") return "";
    if (!(max > 0) || s.length <= max) return s;
    var cut = s.slice(0, max - 1);
    var last = cut.charCodeAt(cut.length - 1);
    if (last >= 0xd800 && last <= 0xdbff) cut = cut.slice(0, -1); // do not split a surrogate pair
    return cut.replace(/\s+$/, "") + ELLIPSIS;
  }

  function hasDevanagari(s) {
    return typeof s === "string" && DEVANAGARI_TEST.test(s);
  }

  // English fields: strip Devanagari and control characters, collapse
  // whitespace, truncate. Returns null when nothing usable is left.
  function cleanText(v, max) {
    if (typeof v !== "string") return null;
    var s = v.length > max * 8 ? v.slice(0, max * 8) : v; // bound the work on huge strings
    s = s.replace(/[\r\n\t\u2028\u2029]+/g, " ").replace(DEVANAGARI_ALL, "").replace(CONTROL_ALL, "");
    s = s.replace(/\s{2,}/g, " ").trim();
    if (!s) return null;
    return truncate(s, max);
  }

  // Samjhiye (Hinglish, Roman script): any Devanagari means the card is hidden.
  function cleanSamjhiye(v) {
    if (typeof v !== "string") return null;
    if (hasDevanagari(v)) return null;
    return cleanText(v, LIMITS.samjhiye);
  }

  // ---------- numbers ----------

  function money(v) {
    if (!isFiniteNumber(v) || v < 0) return null;
    return Math.min(v, MAX_INR);
  }

  function count(v) {
    if (!isFiniteNumber(v) || v < 0) return null;
    return Math.min(Math.round(v), MAX_COUNT);
  }

  function percent(v) {
    if (!isFiniteNumber(v)) return null;
    return Math.min(100, Math.max(0, v));
  }

  function signedPercent(v) {
    if (!isFiniteNumber(v)) return null;
    return Math.min(999, Math.max(-999, v));
  }

  function isoDate(v) {
    if (typeof v !== "string") return null;
    var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(v);
    if (!m) return null;
    var y = +m[1], mo = +m[2], d = +m[3];
    var dt = new Date(Date.UTC(y, mo - 1, d));
    if (dt.getUTCFullYear() !== y || dt.getUTCMonth() !== mo - 1 || dt.getUTCDate() !== d) return null;
    return v;
  }

  // ---------- formatting ----------

  function groupIndian(digits) {
    var n = digits.length;
    if (n <= 3) return digits;
    var head = digits.slice(0, n - 3);
    var tail = digits.slice(n - 3);
    return head.replace(/\B(?=(\d{2})+(?!\d))/g, ",") + "," + tail;
  }

  function formatInt(v) {
    if (!isFiniteNumber(v)) return DASH;
    var r = Math.min(Math.round(Math.abs(v)), 1e15);
    return (v < 0 && r !== 0 ? "-" : "") + groupIndian(String(r));
  }

  function formatINR(v) {
    if (!isFiniteNumber(v)) return DASH;
    var r = Math.min(Math.round(Math.abs(v)), 1e15);
    return (v < 0 && r !== 0 ? "-" : "") + RUPEE + groupIndian(String(r));
  }

  function trimFixed(x, digits) {
    return x.toFixed(digits).replace(/\.0+$/, "");
  }

  // Short axis labels: 950 -> 950, 48200 -> 48.2K, 125000 -> 1.3L, 12500000 -> 1.3Cr
  function formatINRCompact(v) {
    if (!isFiniteNumber(v)) return DASH;
    var a = Math.abs(v);
    var sign = v < 0 ? "-" : "";
    if (a < 1000) return sign + RUPEE + Math.round(a);
    if (a < 1e5) return sign + RUPEE + trimFixed(a / 1e3, 1) + "K";
    if (a < 1e7) return sign + RUPEE + trimFixed(a / 1e5, 1) + "L";
    return sign + RUPEE + trimFixed(Math.min(a, 1e15) / 1e7, 1) + "Cr";
  }

  function formatPct(v, digits) {
    if (!isFiniteNumber(v)) return DASH;
    return v.toFixed(digits == null ? 0 : digits) + "%";
  }

  var MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

  function formatDayMonth(iso) {
    var ok = isoDate(iso);
    if (!ok) return DASH;
    return +ok.slice(8, 10) + " " + MONTHS[+ok.slice(5, 7) - 1];
  }

  function formatLongDate(iso) {
    var ok = isoDate(iso);
    if (!ok) return DASH;
    return formatDayMonth(ok) + " " + ok.slice(0, 4);
  }

  function hourLabel(h) {
    if (!isFiniteNumber(h)) return DASH;
    var hh = ((Math.round(h) % 24) + 24) % 24;
    var suffix = hh < 12 ? "AM" : "PM";
    var twelve = hh % 12 === 0 ? 12 : hh % 12;
    return twelve + " " + suffix;
  }

  // 12-hour clock pieces for the card style: 18 -> [6, "pm"]
  function clock12(h) {
    var hh = ((Math.round(h) % 24) + 24) % 24;
    return [hh % 12 === 0 ? 12 : hh % 12, hh < 12 ? "am" : "pm"];
  }

  // [18, 19] -> "6\u20138 pm"; [23] -> "11 pm\u201312 am"; [9, 18] -> "9\u201310 am and 6\u20137 pm"
  // Same style as the cards written by the pipeline.
  function rushWindows(hours) {
    if (!Array.isArray(hours) || hours.length === 0) return "";
    var sorted = hours.filter(isFiniteNumber).sort(function (a, b) { return a - b; });
    if (!sorted.length) return "";
    var runs = [];
    var start = sorted[0], prev = sorted[0];
    for (var i = 1; i < sorted.length; i++) {
      if (sorted[i] === prev + 1) { prev = sorted[i]; continue; }
      runs.push([start, prev]);
      start = prev = sorted[i];
    }
    runs.push([start, prev]);
    return runs.map(function (r) {
      var a = clock12(r[0]), b = clock12(r[1] + 1);
      return a[1] === b[1] ? a[0] + "\u2013" + b[0] + " " + b[1] : a[0] + " " + a[1] + "\u2013" + b[0] + " " + b[1];
    }).join(" and ");
  }

  // 1 -> "1st", 12 -> "12th", 23 -> "23rd"; not a number -> ""
  function ordinal(n) {
    if (!isFiniteNumber(n)) return "";
    var r = Math.round(n), last2 = Math.abs(r) % 100, last = last2 % 10;
    var suffix = last2 >= 11 && last2 <= 13 ? "th" : last === 1 ? "st" : last === 2 ? "nd" : last === 3 ? "rd" : "th";
    return r + suffix;
  }

  // One plain sentence under the sales number, built only from numbers that exist; null when nothing can be said.
  function summaryLine(kpis, hourly) {
    var change = null, rush = null;
    if (kpis && isFiniteNumber(kpis.changePct)) {
      var v = kpis.changePct;
      change = Math.abs(v) < 0.05 ? "Sales are flat on last week"
        : "Sales are " + (v > 0 ? "up " : "down ") + Math.abs(v).toFixed(1) + "% on last week";
    }
    if (hourly && Array.isArray(hourly.rush) && hourly.rush.length && Array.isArray(hourly.shares)) {
      var share = Math.round(hourly.rush.reduce(function (a, h) { return a + (isFiniteNumber(hourly.shares[h]) ? hourly.shares[h] : 0); }, 0));
      var win = rushWindows(hourly.rush);
      if (share > 0 && win) rush = { win: win, share: share };
    }
    if (change && rush) return change + "; over the last 4 weeks your " + rush.win + " rush brought about " + rush.share + "% of your sales.";
    if (change) return change + ".";
    if (rush) return "Over the last 4 weeks your " + rush.win + " rush brought about " + rush.share + "% of your UPI sales.";
    return null;
  }

  // Dropdown text per shop: the name; add the area when two names match; add the id when that still matches.
  function pickerLabels(stores) {
    var list = Array.isArray(stores) ? stores : [];
    var names = list.map(function (s) { return truncate(cleanText(s && s.name, 56) || "", 56); });
    var count = function (arr, x) { return arr.filter(function (y) { return y === x; }).length; };
    var withArea = list.map(function (s, i) {
      var area = truncate(cleanText(s && s.area, 56) || "", 56);
      return count(names, names[i]) > 1 && area ? names[i] + " \u00B7 " + area : names[i];
    });
    return list.map(function (s, i) {
      var text = withArea[i];
      var id = s && typeof s.id === "string" ? s.id : "";
      if (!text) return id;
      return count(withArea, text) > 1 && id ? text + " \u00B7 " + id : text;
    });
  }

  function sizeBandLabel(b) {
    if (b === "small") return "Small shop";
    if (b === "medium") return "Medium shop";
    if (b === "large") return "Large shop";
    return null;
  }

  function peerSentence(peer) {
    if (!peer || !isFiniteNumber(peer.percentile)) return null;
    var p = Math.round(peer.percentile);
    var n = isFiniteNumber(peer.groupSize) ? formatInt(peer.groupSize) : null;
    var shops = n ? n + " shops like yours nearby" : "shops like yours nearby";
    if (p >= 50) return "You earn more than " + p + "% of " + shops + ".";
    return (100 - p) + "% of " + shops + " earn more than you.";
  }

  function movementWords(m) {
    if (m === "up") return "Moving up among shops like yours";
    if (m === "down") return "Slipping among shops like yours";
    if (m === "same") return "Holding steady among shops like yours";
    return null;
  }

  // ---------- normalisation ----------

  var MAX_LAPSED_ROWS = 10;
  var MAX_LAPSED_SCAN = 100;
  var PAYER_ID_TEST = /^[0-9]{1,20}$/;

  // The few numbers the app draws inside a card (average-payment bars, regulars list, new-vs-returning pie).
  // All optional: anything missing or malformed becomes null and that card simply shows no graph.
  function normalizeChart(keyNumbers) {
    var out = { ticket: null, peer: null, lapsedPayers: null, newInr: null, returningInr: null };
    if (!isObject(keyNumbers)) return out;
    var ticket = money(get(keyNumbers, "ticket")), peer = money(get(keyNumbers, "peer"));
    if (ticket !== null && peer !== null) { out.ticket = ticket; out.peer = peer; }
    var rows = get(keyNumbers, "lapsed_payers");
    if (Array.isArray(rows)) {
      var list = [];
      for (var i = 0; i < rows.length && i < MAX_LAPSED_SCAN && list.length < MAX_LAPSED_ROWS; i++) {
        var id = get(rows[i], "payer_id");
        var monthly = money(get(rows[i], "monthly_inr")), days = count(get(rows[i], "days_silent"));
        // The id is exact text: real ones have 19 digits, too many for a JavaScript number.
        var idOk = typeof id === "string" && PAYER_ID_TEST.test(id);
        if (idOk && monthly !== null && days !== null) list.push({ payerId: id, monthly: monthly, daysSilent: days });
      }
      if (list.length) out.lapsedPayers = list;
    }
    var fresh = money(get(keyNumbers, "new_inr")), again = money(get(keyNumbers, "returning_inr"));
    if (fresh !== null && again !== null && fresh + again > 0) { out.newInr = fresh; out.returningInr = again; }
    return out;
  }

  function normalizeInsight(raw, index) {
    if (!isObject(raw)) return null;
    var actionTitle = cleanText(get(raw, "action_title"), LIMITS.actionTitle);
    var sawTitle = cleanText(get(raw, "saw_title"), LIMITS.sawTitle);
    var sawEvidence = cleanText(get(raw, "saw_evidence"), LIMITS.sawEvidence);
    // A card needs a headline and something we saw; the "why" line is optional.
    if (!actionTitle || (!sawTitle && !sawEvidence)) return null;
    var trig = get(raw, "trigger_id");
    var id = cleanText(get(raw, "insight_id"), LIMITS.idText);
    return {
      id: id || "idx-" + index,
      triggerId: typeof trig === "string" && /^T\d{1,2}$/.test(trig) ? trig : null,
      family: oneOf(get(raw, "family"), FAMILIES) || "other",
      tone: oneOf(get(raw, "tone"), TONES) || "neutral",
      impactInr: money(get(raw, "impact_inr_month")),
      impactLabel: cleanText(get(raw, "impact_label"), LIMITS.impactLabel),
      actionTitle: actionTitle,
      why: cleanText(get(raw, "why_action_works"), LIMITS.why),
      sawTitle: sawTitle,
      sawEvidence: sawEvidence,
      chart: normalizeChart(get(raw, "key_numbers")),
      samjhiye: cleanSamjhiye(get(raw, "samjhiye"))
    };
  }

  function normalizeKpis(raw) {
    return {
      sales7d: money(get(raw, "sales_7d_inr")),
      salesPrev7d: money(get(raw, "sales_prev_7d_inr")),
      changePct: signedPercent(get(raw, "change_pct")),
      txn7d: count(get(raw, "txn_7d")),
      avgTicket: money(get(raw, "avg_ticket_inr")),
      uniqueCustomers: count(get(raw, "unique_customers_7d")),
      repeatRate: percent(get(raw, "repeat_rate_pct"))
    };
  }

  function normalizeHourly(rawCharts) {
    var shares = get(rawCharts, "hourly_share_pct");
    if (!Array.isArray(shares) || shares.length !== 24) return null;
    var out = [];
    for (var i = 0; i < 24; i++) {
      var v = shares[i];
      if (!isFiniteNumber(v) || v < 0) return null;
      out.push(Math.min(v, 100));
    }
    var rawRush = get(rawCharts, "rush_hours");
    var rush = [];
    if (Array.isArray(rawRush)) {
      for (var j = 0; j < rawRush.length && rush.length < 2; j++) {
        var h = rawRush[j];
        if (isFiniteNumber(h) && Math.floor(h) === h && h >= 0 && h <= 23 && rush.indexOf(h) === -1) rush.push(h);
      }
    }
    return { shares: out, rush: rush };
  }

  function normalizeDaily(rawCharts) {
    var arr = get(rawCharts, "daily_28d");
    if (!Array.isArray(arr) || arr.length !== 28) return null;
    var out = [];
    var valid = 0;
    for (var i = 0; i < 28; i++) {
      var p = arr[i];
      var sales = money(get(p, "sales_inr"));
      var base = money(get(p, "baseline_inr"));
      if (sales !== null) valid++;
      out.push({ date: isoDate(get(p, "date")), sales: sales, baseline: base });
    }
    return valid >= 2 ? out : null;
  }

  function normalizePeer(raw) {
    var pct = get(raw, "percentile");
    if (!isFiniteNumber(pct)) return null;
    return {
      percentile: Math.round(Math.min(100, Math.max(0, pct))),
      groupSize: count(get(raw, "group_size")),
      tierLabel: cleanText(get(raw, "tier_label"), LIMITS.tierLabel),
      movement: oneOf(get(raw, "movement"), MOVEMENTS)
    };
  }

  function normalizeOutlook(raw) {
    var vals = [money(get(raw, "low_inr")), money(get(raw, "mid_inr")), money(get(raw, "high_inr"))];
    if (vals.some(function (x) { return x === null; })) return null;
    vals.sort(function (a, b) { return a - b; });
    return { low: vals[0], mid: vals[1], high: vals[2], label: cleanText(get(raw, "label"), LIMITS.outlookLabel) };
  }

  function normalizeStore(raw) {
    if (!isObject(raw)) return null;
    var rawId = get(raw, "store_id");
    var id = typeof rawId === "number" && isFinite(rawId) ? String(rawId) : cleanText(rawId, LIMITS.idText);
    if (!id) return null;
    var charts = get(raw, "charts");
    var insights = [];
    var rawInsights = get(raw, "insights");
    if (Array.isArray(rawInsights)) {
      var scan = Math.min(rawInsights.length, MAX_INSIGHT_SCAN);
      for (var i = 0; i < scan && insights.length < MAX_INSIGHTS; i++) {
        var card = normalizeInsight(rawInsights[i], i);
        if (card) insights.push(card);
      }
    }
    return {
      id: id,
      name: cleanText(get(raw, "name"), LIMITS.storeName) || "Shop " + truncate(id, 20),
      area: cleanText(get(raw, "area"), LIMITS.area),
      sizeBand: oneOf(get(raw, "size_band"), SIZE_BANDS),
      kpis: normalizeKpis(get(raw, "kpis")),
      hourly: normalizeHourly(charts),
      daily: normalizeDaily(charts),
      peer: normalizePeer(get(raw, "peer")),
      outlook: normalizeOutlook(get(raw, "outlook")),
      insights: insights
    };
  }

  function validateDataset(raw, fallbackId) {
    var errors = [];
    function note(msg) { if (errors.length < MAX_ERRORS) errors.push(msg); }
    try {
      if (!isObject(raw)) return { ok: false, dataset: null, errors: ["dataset is not an object"] };
      var rawStores = get(raw, "stores");
      if (!Array.isArray(rawStores)) return { ok: false, dataset: null, errors: ["stores is not an array"] };

      var stores = [];
      var byId = new Map();
      for (var i = 0; i < rawStores.length; i++) {
        var s = normalizeStore(rawStores[i]);
        if (!s) { note("store[" + i + "] skipped: invalid or missing store_id"); continue; }
        if (byId.has(s.id)) { note("store[" + i + "] skipped: duplicate store_id " + s.id); continue; }
        byId.set(s.id, s);
        stores.push(s);
      }
      if (stores.length === 0) return { ok: false, dataset: null, errors: errors.concat("no valid stores") };

      var meta = get(raw, "meta");
      var rawIdVal = get(meta, "dataset_id");
      var id = typeof rawIdVal === "string" && /^[A-Za-z0-9_-]{1,12}$/.test(rawIdVal) ? rawIdVal : null;
      id = id || (typeof fallbackId === "string" ? fallbackId : "?");
      var name = cleanText(get(meta, "dataset_name"), LIMITS.datasetName) || "Dataset " + id;

      var featured = [];
      var rawFeatured = get(meta, "featured");
      if (Array.isArray(rawFeatured)) {
        for (var f = 0; f < rawFeatured.length && featured.length < 3; f++) {
          var fid = get(rawFeatured[f], "store_id");
          if (typeof fid !== "string" || !byId.has(fid)) continue;
          if (featured.some(function (x) { return x.storeId === fid; })) continue;
          var label = cleanText(get(rawFeatured[f], "label"), LIMITS.featuredLabel) ||
            truncate(byId.get(fid).name, LIMITS.featuredLabel);
          featured.push({ storeId: fid, label: label });
        }
      }

      return {
        ok: true,
        errors: errors,
        dataset: {
          id: id,
          name: name,
          asOf: isoDate(get(meta, "as_of")),
          dataThrough: isoDate(get(meta, "data_through")),
          storeCount: count(get(meta, "store_count")),
          featured: featured,
          stores: stores,
          byId: byId
        }
      };
    } catch (e) {
      return { ok: false, dataset: null, errors: ["validator crashed: " + (e && e.message)] };
    }
  }

  // Parses JSON text and validates it. Never throws.
  function parseDatasetText(text, fallbackId) {
    var raw;
    try {
      raw = JSON.parse(text);
    } catch (e) {
      return { ok: false, dataset: null, errors: ["invalid JSON"] };
    }
    return validateDataset(raw, fallbackId);
  }

  // Picker contents: featured first, then other stores, never more than `cap` in total.
  function buildPicker(dataset, cap) {
    var limit = cap == null ? MAX_PICKER : cap;
    var featured = [];
    var seen = new Set();
    (dataset.featured || []).forEach(function (f) {
      var s = dataset.byId.get(f.storeId);
      if (s && featured.length < limit) { featured.push({ store: s, label: f.label }); seen.add(s.id); }
    });
    var others = [];
    for (var i = 0; i < dataset.stores.length && featured.length + others.length < limit; i++) {
      var st = dataset.stores[i];
      if (!seen.has(st.id)) others.push(st);
    }
    var total = dataset.stores.length;
    return { featured: featured, others: others, total: total, hidden: Math.max(0, total - featured.length - others.length) };
  }

  function pickDefaultStore(dataset, preferredId) {
    if (preferredId && dataset.byId.has(preferredId)) return dataset.byId.get(preferredId);
    if (dataset.featured.length) return dataset.byId.get(dataset.featured[0].storeId);
    return dataset.stores[0] || null;
  }

  return {
    LIMITS: LIMITS,
    MAX_PICKER: MAX_PICKER,
    DASH: DASH,
    truncate: truncate,
    cleanText: cleanText,
    cleanSamjhiye: cleanSamjhiye,
    hasDevanagari: hasDevanagari,
    formatINR: formatINR,
    formatINRCompact: formatINRCompact,
    formatInt: formatInt,
    formatPct: formatPct,
    formatDayMonth: formatDayMonth,
    formatLongDate: formatLongDate,
    hourLabel: hourLabel,
    rushWindows: rushWindows,
    ordinal: ordinal,
    summaryLine: summaryLine,
    pickerLabels: pickerLabels,
    sizeBandLabel: sizeBandLabel,
    peerSentence: peerSentence,
    movementWords: movementWords,
    normalizeInsight: normalizeInsight,
    normalizeStore: normalizeStore,
    validateDataset: validateDataset,
    parseDatasetText: parseDatasetText,
    buildPicker: buildPicker,
    pickDefaultStore: pickDefaultStore
  };
});
