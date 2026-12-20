// UI robustness fuzz: feeds app/lib.js (the exact validator the browser runs) many broken inputs.
// Run: node eval/ui-fuzz.mjs      Prints PASS/FAIL per case, exits 1 if any case fails.
// No dependencies. Broken inputs are generated in memory; no fixture files are needed.
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { readFileSync, existsSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import vm from "node:vm";

const require = createRequire(import.meta.url);
const HERE = dirname(fileURLToPath(import.meta.url));
const APP = join(HERE, "..", "app");
const L = require(join(APP, "lib.js"));

const DEVANAGARI = /[\u0900-\u097F]/;
const LONE_SURROGATE = /[\uD800-\uDBFF](?![\uDC00-\uDFFF])|(?<![\uD800-\uDBFF])[\uDC00-\uDFFF]/;

let passed = 0, failed = 0;
function run(name, fn) {
  try {
    fn();
    passed++;
    console.log(`PASS  ${name}`);
  } catch (e) {
    failed++;
    console.log(`FAIL  ${name}\n      ${String(e && e.message).split("\n").slice(0, 4).join("\n      ")}`);
  }
}
function section(title) { console.log(`\n== ${title} ==`); }

// ---------- factories ----------
const day = (i) => new Date(Date.UTC(2026, 10, 23 + i)).toISOString().slice(0, 10);
const insight = (n = 1, over = {}) => ({
  insight_id: `X-${n}`, trigger_id: "T2", family: "revenue", tone: "attention",
  impact_inr_month: 18500, impact_label: "About ₹18,500 a month",
  action_title: "Check what changed on Tue–Thu and fix it first",
  why_action_works: "Dips that last 3+ days usually have one cause you can fix.",
  saw_title: "Sales were below normal for 4 days in a row",
  saw_evidence: "UPI sales were ₹5,200 a day against a usual ₹7,600.",
  samjhiye: "Pichhle 4 din se aapki sales roz ke mukable kam rahi.",
  key_numbers: { days_below: 4 }, ...over
});
const store = (id = "A-0001", over = {}) => ({
  store_id: id, name: "Sharma General Store", area: "Andheri West, Mumbai", size_band: "small",
  kpis: { sales_7d_inr: 48250, sales_prev_7d_inr: 56100, change_pct: -14, txn_7d: 312, avg_ticket_inr: 155, unique_customers_7d: 201, repeat_rate_pct: 38.5 },
  charts: {
    hourly_share_pct: Array.from({ length: 24 }, (_, i) => (i === 18 || i === 19 ? 12 : 4)),
    rush_hours: [18, 19],
    daily_28d: Array.from({ length: 28 }, (_, i) => ({ date: day(i), sales_inr: 7400 + i * 10, baseline_inr: i < 3 ? null : 7600 }))
  },
  peer: { percentile: 72, group_size: 54, tier_label: "Top 30% nearby", movement: "up" },
  outlook: { low_inr: 44000, mid_inr: 50500, high_inr: 57000, label: "Based on your last 8 weeks" },
  insights: [insight(1), insight(2, { trigger_id: "T5", family: "timing", tone: "neutral" }), insight(3, { trigger_id: "T19", family: "peers", tone: "positive" })],
  ...over
});
const dataset = (stores = [store()], meta = {}) => ({
  schema_version: 1,
  meta: { dataset_id: "A", dataset_name: "Dataset A · Sales & timing", as_of: "2026-12-21", data_through: "2026-12-20", currency: "INR", synthetic: true, store_count: stores.length, featured: [{ store_id: stores[0] && stores[0].store_id, label: "Sales dip" }], ...meta },
  stores
});

const validate = (raw) => L.validateDataset(raw, "A");
const okStore = (over) => {
  const res = validate(dataset([store("A-1", over)]));
  assert.equal(res.ok, true, "dataset should still be valid: " + res.errors.join("; "));
  return res.dataset.stores[0];
};
const okCard = (over) => okStore({ insights: [insight(1, over)] }).insights[0];

function walk(value, visit, seen = new Set()) {
  if (value instanceof Map) return;
  if (value && typeof value === "object") {
    if (seen.has(value)) return;
    seen.add(value);
    for (const v of Object.values(value)) walk(v, visit, seen);
  } else visit(value);
}

// ---------- whole-file problems ----------
section("Broken files");
for (const [name, text] of [
  ["empty file", ""], ["whitespace only", "   \n"], ["literal null", "null"], ["empty array", "[]"],
  ["a number", "42"], ["a string", '"hello"'], ["empty object", "{}"], ["truncated JSON", '{"stores":[{"store_id":"A-1"'],
  ["HTML error page", "<!doctype html><title>404</title>"], ["JSON with BOM", "\uFEFF" + JSON.stringify(dataset())]
]) {
  run(`file: ${name} -> rejected without throwing`, () => {
    const res = L.parseDatasetText(text, "A");
    assert.equal(res.ok, false);
    assert.equal(res.dataset, null);
  });
}
for (const [name, stores] of [["object", { a: 1 }], ["string", "x"], ["null", null], ["number", 7], ["missing", undefined]]) {
  run(`stores is ${name} -> rejected`, () => assert.equal(validate({ meta: {}, stores }).ok, false));
}
run("zero stores -> rejected (app shows friendly empty state)", () => assert.equal(validate(dataset([])).ok, false));
run("only unusable store entries -> rejected", () => assert.equal(validate({ stores: [null, 5, "x", [], {}] }).ok, false));
run("hostile objects never throw (getter, proxy, cycle)", () => {
  const evil = new Proxy({}, { get() { throw new Error("boom"); }, has() { throw new Error("boom"); }, ownKeys() { throw new Error("boom"); }, getOwnPropertyDescriptor() { throw new Error("boom"); } });
  const getter = {}; Object.defineProperty(getter, "stores", { enumerable: true, get() { throw new Error("boom"); } });
  const cyc = { stores: [] }; cyc.stores.push(cyc);
  for (const x of [evil, getter, cyc, { stores: [evil] }]) assert.doesNotThrow(() => validate(x));
});
run("getter that throws inside a store -> field degrades", () => {
  const s = store(); Object.defineProperty(s, "kpis", { enumerable: true, get() { throw new Error("boom"); } });
  const out = validate(dataset([s]));
  assert.equal(out.ok, true);
  assert.equal(out.dataset.stores[0].kpis.sales7d, null);
});
run("__proto__ key in data does not pollute Object.prototype", () => {
  const text = '{"stores":[{"store_id":"A-1","name":"x","__proto__":{"polluted":1},"insights":[{"action_title":"a","saw_title":"b","__proto__":{"polluted2":1}}]}]}';
  const res = L.parseDatasetText(text, "A");
  assert.equal(res.ok, true);
  assert.equal({}.polluted, undefined);
  assert.equal({}.polluted2, undefined);
});
run("store_id '__proto__' / 'constructor' works as a plain id", () => {
  const res = validate(dataset([store("__proto__"), store("constructor")]));
  assert.equal(res.ok, true);
  assert.equal(res.dataset.stores.length, 2);
});

// ---------- store counts ----------
section("Store counts");
run("1 store -> valid, picker shows it", () => {
  const res = validate(dataset([store()]));
  assert.equal(res.ok, true);
  const pk = L.buildPicker(res.dataset);
  assert.equal(pk.featured.length + pk.others.length, 1);
});
run("10,000 stores -> valid, picker capped at 500, under 2s", () => {
  const stores = Array.from({ length: 10000 }, (_, i) => store("A-" + i));
  const t0 = Date.now();
  const res = validate(dataset(stores));
  const pk = L.buildPicker(res.dataset);
  const ms = Date.now() - t0;
  assert.equal(res.ok, true);
  assert.equal(res.dataset.stores.length, 10000);
  assert.equal(pk.featured.length + pk.others.length, 500);
  assert.equal(pk.hidden, 9500);
  assert.ok(ms < 2000, `took ${ms}ms`);
});
run("duplicate store_id -> later copy skipped", () => {
  const res = validate(dataset([store("A-1"), store("A-1", { name: "Other" }), store("A-2")]));
  assert.equal(res.dataset.stores.length, 2);
  assert.equal(res.dataset.stores[0].name, "Sharma General Store");
});
run("store without store_id skipped, others survive", () => {
  const bad = store(); delete bad.store_id;
  const res = validate(dataset([bad, store("A-2"), { store_id: "" }, { store_id: 12 }, { store_id: {} }]));
  assert.deepEqual(res.dataset.stores.map((s) => s.id), ["A-2", "12"]);
});
run("picker: featured first, never more than 3 featured, labels <= 24 chars", () => {
  const stores = ["A-1", "A-2", "A-3", "A-4", "A-5"].map((i) => store(i));
  const featured = [{ store_id: "A-3", label: "x".repeat(100) }, { store_id: "nope", label: "ghost" }, { store_id: "A-1", label: 5 }, { store_id: "A-3", label: "dup" }, { store_id: "A-2" }, { store_id: "A-4", label: "fourth" }];
  const res = validate(dataset(stores, { featured }));
  const f = res.dataset.featured;
  assert.deepEqual(f.map((x) => x.storeId), ["A-3", "A-1", "A-2"]);
  assert.ok(f.every((x) => x.label.length <= 24 && x.label.length > 0));
  const pk = L.buildPicker(res.dataset);
  assert.deepEqual(pk.others.map((s) => s.id), ["A-4", "A-5"]);
});
run("featured missing / wrong type -> no featured, default store still found", () => {
  for (const featured of [undefined, "A-1", 5, null, {}]) {
    const res = validate(dataset([store("A-9")], { featured }));
    assert.equal(res.ok, true);
    assert.equal(L.pickDefaultStore(res.dataset, null).id, "A-9");
  }
});
run("pickDefaultStore falls back when the remembered store vanished", () => {
  const res = validate(dataset([store("A-1"), store("A-2")]));
  assert.equal(L.pickDefaultStore(res.dataset, "A-404").id, "A-1");
  assert.equal(L.pickDefaultStore(res.dataset, "A-2").id, "A-2");
});

// ---------- meta ----------
section("Dataset meta");
run("missing meta -> defaults, still valid", () => {
  const res = validate({ stores: [store()] });
  assert.equal(res.ok, true);
  assert.equal(res.dataset.name, "Dataset A");
});
run("meta with wrong types -> defaults", () => {
  const res = validate({ meta: { dataset_name: 12, dataset_id: { x: 1 }, as_of: 20261221, data_through: "tomorrow", store_count: "many" }, stores: [store()] });
  assert.equal(res.ok, true);
  assert.equal(res.dataset.name, "Dataset A");
  assert.equal(res.dataset.asOf, null);
  assert.equal(res.dataset.dataThrough, null);
  assert.equal(res.dataset.storeCount, null);
});
run("dataset_name over 40 chars truncated with ellipsis", () => {
  const n = validate(dataset([store()], { dataset_name: "N".repeat(500) })).dataset.name;
  assert.ok(n.length <= 40 && n.endsWith("…"));
});
run("impossible dates rejected (2026-02-31, 2026-13-01)", () => {
  assert.equal(validate(dataset([store()], { data_through: "2026-02-31" })).dataset.dataThrough, null);
  assert.equal(validate(dataset([store()], { as_of: "2026-13-01" })).dataset.asOf, null);
});

// ---------- numbers ----------
section("Numbers: missing, NaN, negative, huge, wrong type");
const KPI_FIELDS = { sales_7d_inr: "sales7d", sales_prev_7d_inr: "salesPrev7d", txn_7d: "txn7d", avg_ticket_inr: "avgTicket", unique_customers_7d: "uniqueCustomers" };
for (const [bad, label] of [[NaN, "NaN"], [Infinity, "Infinity"], [-Infinity, "-Infinity"], [-5, "negative"], ["12000", "numeric string"], ["abc", "text"], [null, "null"], [undefined, "missing"], [[], "array"], [{}, "object"], [true, "boolean"]]) {
  run(`kpi values ${label} -> null (shown as dash)`, () => {
    const kpis = {};
    for (const k of Object.keys(KPI_FIELDS)) kpis[k] = bad;
    kpis.change_pct = bad; kpis.repeat_rate_pct = bad;
    const s = okStore({ kpis });
    for (const v of Object.values(KPI_FIELDS)) assert.equal(s.kpis[v], null, v);
    if (label !== "negative") assert.equal(s.kpis.changePct, null); // a negative week-on-week change is legitimate
    assert.equal(s.kpis.repeatRate, label === "negative" ? 0 : null); // out-of-range percentages are clamped
    assert.equal(L.formatINR(s.kpis.sales7d), "–");
  });
}
run("kpis missing / wrong type entirely -> all dashes", () => {
  for (const kpis of [undefined, null, "x", 5, []]) {
    const s = okStore({ kpis });
    assert.ok(Object.values(s.kpis).every((v) => v === null));
  }
});
run("huge numbers are clamped (money 1e300, counts 1e300, pct 1e9)", () => {
  const s = okStore({ kpis: { sales_7d_inr: 1e300, sales_prev_7d_inr: Number.MAX_VALUE, change_pct: 1e9, txn_7d: 1e300, avg_ticket_inr: 9e99, unique_customers_7d: 1e20, repeat_rate_pct: 1e9 } });
  assert.equal(s.kpis.sales7d, 1e9);
  assert.equal(s.kpis.changePct, 999);
  assert.equal(s.kpis.repeatRate, 100);
  assert.equal(s.kpis.txn7d, 1e9);
  assert.ok(L.formatINR(s.kpis.sales7d).length < 20);
});
run("repeat_rate -5 clamped to 0, change_pct keeps its sign", () => {
  const s = okStore({ kpis: { repeat_rate_pct: -5, change_pct: -14.2 } });
  assert.equal(s.kpis.repeatRate, 0);
  assert.equal(s.kpis.changePct, -14.2);
});
run("no non-finite number anywhere in a messy dataset", () => {
  const messy = store("A-1", { kpis: { sales_7d_inr: NaN, change_pct: Infinity }, peer: { percentile: NaN }, outlook: { low_inr: NaN, mid_inr: 1, high_inr: 2 }, insights: [insight(1, { impact_inr_month: NaN })] });
  walk(validate(dataset([messy])).dataset, (v) => { if (typeof v === "number") assert.ok(Number.isFinite(v)); });
});

// ---------- charts ----------
section("Chart arrays");
for (const [name, arr] of [["23 values", Array(23).fill(4)], ["25 values", Array(25).fill(4)], ["empty", []], ["not an array", "x"], ["null", null], ["object", { 0: 1 }],
  ["contains a string", Array.from({ length: 24 }, (_, i) => (i === 5 ? "7" : 4))], ["contains NaN", Array.from({ length: 24 }, (_, i) => (i === 5 ? NaN : 4))], ["contains negative", Array.from({ length: 24 }, (_, i) => (i === 5 ? -1 : 4))]]) {
  run(`hourly_share_pct ${name} -> placeholder chart (null)`, () => {
    const s = okStore({ charts: { hourly_share_pct: arr, rush_hours: [18], daily_28d: store().charts.daily_28d } });
    assert.equal(s.hourly, null);
    assert.notEqual(s.daily, null, "other chart must be unaffected");
  });
}
run("hourly values above 100 are clamped", () => {
  const s = okStore({ charts: { hourly_share_pct: Array(24).fill(5000), rush_hours: [], daily_28d: [] } });
  assert.ok(s.hourly.shares.every((v) => v === 100));
});
run("rush_hours garbage filtered, max 2, ints 0..23", () => {
  const rush = (r) => okStore({ charts: { hourly_share_pct: Array(24).fill(4), rush_hours: r, daily_28d: [] } }).hourly.rush;
  assert.deepEqual(rush([18, 18, 19, 20]), [18, 19]);
  assert.deepEqual(rush([24, -1, 1.5, "7", NaN, null, 5]), [5]);
  assert.deepEqual(rush("18"), []);
  assert.deepEqual(rush(undefined), []);
  assert.deepEqual(rush([]), []);
});
for (const [name, n] of [["27 entries", 27], ["29 entries", 29], ["0 entries", 0]]) {
  run(`daily_28d ${name} -> placeholder chart (null)`, () => {
    const daily = Array.from({ length: n }, (_, i) => ({ date: day(i), sales_inr: 100, baseline_inr: 100 }));
    assert.equal(okStore({ charts: { hourly_share_pct: Array(24).fill(4), rush_hours: [], daily_28d: daily } }).daily, null);
  });
}
run("daily_28d not an array / charts missing -> null charts, store still renders", () => {
  for (const charts of [undefined, null, "x", { daily_28d: "x" }, {}]) {
    const s = okStore({ charts });
    assert.equal(s.daily, null);
    assert.equal(s.hourly, null);
  }
});
run("daily_28d: null baselines kept as null (skipped by chart), bad entries become gaps", () => {
  const daily = Array.from({ length: 28 }, (_, i) => ({ date: day(i), sales_inr: 5000, baseline_inr: i % 2 ? null : 5200 }));
  daily[4] = null; daily[5] = "x"; daily[6] = { date: 7, sales_inr: "5", baseline_inr: "6" }; daily[7] = { date: "2026-11-30", sales_inr: -3, baseline_inr: NaN };
  const d = okStore({ charts: { hourly_share_pct: Array(24).fill(4), rush_hours: [], daily_28d: daily } }).daily;
  assert.equal(d.length, 28);
  assert.equal(d[1].baseline, null);
  assert.equal(d[4].sales, null);
  assert.equal(d[6].date, null);
  assert.equal(d[7].sales, null);
  assert.equal(d[7].baseline, null);
});
run("daily_28d with fewer than 2 usable points -> null", () => {
  const daily = Array.from({ length: 28 }, (_, i) => ({ date: day(i), sales_inr: i === 3 ? 100 : null, baseline_inr: 100 }));
  assert.equal(okStore({ charts: { hourly_share_pct: Array(24).fill(4), rush_hours: [], daily_28d: daily } }).daily, null);
});

// ---------- peer / outlook ----------
section("Peer and outlook cards");
run("peer percentile invalid -> peer null; out of range -> clamped", () => {
  for (const p of ["high", NaN, null, undefined, {}]) assert.equal(okStore({ peer: { percentile: p, group_size: 40 } }).peer, null);
  assert.equal(okStore({ peer: { percentile: 150 } }).peer.percentile, 100);
  assert.equal(okStore({ peer: { percentile: -20 } }).peer.percentile, 0);
  assert.equal(okStore({ peer: { percentile: 71.6 } }).peer.percentile, 72);
});
run("peer other fields degrade independently", () => {
  const p = okStore({ peer: { percentile: 50, group_size: -3, tier_label: "t".repeat(100), movement: "sideways" } }).peer;
  assert.equal(p.groupSize, null);
  assert.ok(p.tierLabel.length <= 24);
  assert.equal(p.movement, null);
  for (const m of ["up", "down", "same"]) assert.equal(okStore({ peer: { percentile: 50, movement: m } }).peer.movement, m);
});
run("peer / outlook missing or wrong type -> null", () => {
  for (const v of [undefined, null, "x", 3, []]) {
    const s = okStore({ peer: v, outlook: v });
    assert.equal(s.peer, null);
    assert.equal(s.outlook, null);
  }
});
run("outlook: any bad number -> null; unordered values sorted; label truncated", () => {
  assert.equal(okStore({ outlook: { low_inr: "1", mid_inr: 2, high_inr: 3 } }).outlook, null);
  assert.equal(okStore({ outlook: { low_inr: 1, mid_inr: NaN, high_inr: 3 } }).outlook, null);
  assert.equal(okStore({ outlook: { low_inr: -1, mid_inr: 2, high_inr: 3 } }).outlook, null);
  const o = okStore({ outlook: { low_inr: 900, mid_inr: 100, high_inr: 500, label: "l".repeat(400) } }).outlook;
  assert.deepEqual([o.low, o.mid, o.high], [100, 500, 900]);
  assert.ok(o.label.length <= 80);
});

// ---------- insight cards ----------
section("Insight cards");
run("insights not an array -> empty (renders 'No new insights this week')", () => {
  for (const v of [undefined, null, "x", 5, {}]) assert.deepEqual(okStore({ insights: v }).insights, []);
  assert.deepEqual(okStore({ insights: [] }).insights, []);
});
run("invalid cards skipped, valid neighbours survive", () => {
  const cards = [insight(1), 42, null, "x", [], { action_title: 5 }, { insight_id: "no-title", saw_title: "x" }, { action_title: "only a headline" }, insight(2)];
  const out = okStore({ insights: cards }).insights;
  assert.deepEqual(out.map((c) => c.id), ["X-1", "X-2"]);
});
run("more than 3 valid cards -> first 3 only; 100k raw cards stay fast", () => {
  assert.equal(okStore({ insights: Array.from({ length: 10 }, (_, i) => insight(i)) }).insights.length, 3);
  const t0 = Date.now();
  assert.equal(okStore({ insights: Array.from({ length: 100000 }, (_, i) => insight(i)) }).insights.length, 3);
  assert.ok(Date.now() - t0 < 1000);
});
run("card without why_action_works is kept, why = null", () => {
  assert.equal(okCard({ why_action_works: undefined }).why, null);
  assert.equal(okCard({ why_action_works: 7 }).why, null);
});
run("card with only saw_title or only saw_evidence is kept", () => {
  assert.ok(okCard({ saw_evidence: undefined }));
  assert.ok(okCard({ saw_title: undefined }));
});
run("card with neither saw_title nor saw_evidence is skipped", () => {
  assert.deepEqual(okStore({ insights: [insight(1, { saw_title: undefined, saw_evidence: null })] }).insights, []);
});
run("unknown tone / family / trigger_id -> neutral styling fallbacks", () => {
  const c = okCard({ tone: "angry", family: "astrology", trigger_id: "'; DROP TABLE" });
  assert.equal(c.tone, "neutral");
  assert.equal(c.family, "other");
  assert.equal(c.triggerId, null);
  for (const t of [5, null, {}, undefined]) assert.equal(okCard({ tone: t, family: t }).tone, "neutral");
  for (const t of ["positive", "neutral", "attention"]) assert.equal(okCard({ tone: t }).tone, t);
});
run("impact fields: negative/NaN money -> null, non-string label -> null", () => {
  assert.equal(okCard({ impact_inr_month: -5 }).impactInr, null);
  assert.equal(okCard({ impact_inr_month: NaN }).impactInr, null);
  assert.equal(okCard({ impact_label: 9 }).impactLabel, null);
  assert.equal(okCard({ impact_label: null }).impactLabel, null);
  assert.ok(okCard({ impact_label: "x".repeat(300) }).impactLabel.length <= 40);
});
run("missing insight_id gets a stable fallback id", () => {
  const c = okStore({ insights: [insight(1, { insight_id: undefined })] }).insights[0];
  assert.equal(c.id, "idx-0");
});

section("Text safety: HTML, scripts, control characters");
const HTML = '<img src=x onerror=alert(1)><script>alert("x")</script><b>bold</b>';
run("HTML/script in text stays literal text (rendered via textContent), nothing throws", () => {
  const c = okCard({ action_title: HTML, why_action_works: HTML, saw_title: HTML, saw_evidence: HTML, samjhiye: HTML, impact_label: "<i>x</i>" });
  assert.equal(c.actionTitle, HTML);
  assert.equal(c.samjhiye, HTML);
  const s = okStore({ name: HTML, area: HTML });
  assert.ok(s.name.includes("<script>"));
});
run("app source never uses innerHTML / outerHTML / insertAdjacentHTML / document.write / eval", () => {
  for (const f of ["app.js", "lib.js"]) {
    const src = readFileSync(join(APP, f), "utf8").replace(/\/\*[\s\S]*?\*\//g, "").replace(/^\s*\/\/.*$/gm, "");
    for (const bad of [/\.innerHTML/, /\.outerHTML/, /insertAdjacentHTML/, /document\.write/, /\beval\s*\(/, /new Function/]) assert.ok(!bad.test(src), `${f} uses ${bad}`);
  }
});
run("control, zero-width and bidi-override characters stripped", () => {
  const c = okCard({ action_title: "Hello\u0000\u0007 wor\u200Bld\u202E!\u2028x\uFEFF" });
  assert.equal(c.actionTitle, "Hello world! x");
});
run("newlines and tabs collapse to single spaces; whitespace-only text -> card skipped", () => {
  assert.equal(okCard({ action_title: "a\n\n b\t\tc" }).actionTitle, "a b c");
  assert.deepEqual(okStore({ insights: [insight(1, { action_title: "  \n\t " })] }).insights, []);
});
run("5 MB string in a field is handled quickly and truncated", () => {
  const t0 = Date.now();
  const c = okCard({ saw_evidence: "word ".repeat(1_000_000) });
  assert.ok(c.sawEvidence.length <= 320 && c.sawEvidence.endsWith("…"));
  assert.ok(Date.now() - t0 < 500);
});
run("truncating never leaves a lone surrogate (emoji at the cut)", () => {
  for (const pad of [87, 88, 89, 90]) {
    const c = okCard({ action_title: "a".repeat(pad) + "😀😀😀😀" });
    assert.ok(!LONE_SURROGATE.test(c.actionTitle), `pad ${pad}`);
    assert.ok(c.actionTitle.length <= 90);
  }
});

section("Devanagari");
run("Devanagari stripped from English fields", () => {
  const c = okCard({ action_title: "Message regulars नमस्ते today", why_action_works: "क्योंकि it works", saw_title: "Sales गिरी", saw_evidence: "₹5,200 रोज़", impact_label: "About ₹1 महीना" });
  for (const f of [c.actionTitle, c.why, c.sawTitle, c.sawEvidence, c.impactLabel]) assert.ok(!DEVANAGARI.test(f), f);
  assert.equal(c.actionTitle, "Message regulars today");
});
run("headline that is entirely Devanagari -> card skipped", () => {
  assert.deepEqual(okStore({ insights: [insight(1, { action_title: "अपने ग्राहकों को संदेश भेजें" }), insight(2)] }).insights.map((c) => c.id), ["X-2"]);
});
run("Devanagari in samjhiye -> Samjhiye hidden (null), rest of the card still shows", () => {
  for (const sam of ["Namaste नमस्ते", "आपकी बिक्री कम रही", "Roman text then \u0900"]) {
    const c = okCard({ samjhiye: sam });
    assert.equal(c.samjhiye, null);
    assert.ok(c.actionTitle && c.sawTitle);
  }
});
run("samjhiye null / empty / whitespace / wrong type -> hidden", () => {
  for (const sam of [null, undefined, "", "   ", 5, {}, [], true]) assert.equal(okCard({ samjhiye: sam }).samjhiye, null);
});
run("good Hinglish samjhiye passes through; overlong is truncated to 500", () => {
  const sample = "Pichhle 2 mahine mein 3 ya zyada baar payment kiya, par pichhle 3 hafte se nahi aaye";
  assert.equal(okCard({ samjhiye: sample }).samjhiye, sample);
  const long = okCard({ samjhiye: "kam rahi. ".repeat(500) }).samjhiye;
  assert.ok(long.length <= 500 && long.endsWith("…"));
});
// ---------- in-card chart data (from the card's key_numbers) ----------
const NO_CHART = { ticket: null, peer: null, lapsedPayers: null, newInr: null, returningInr: null };
run("a card without chart numbers gets an all-null chart object", () => {
  assert.deepEqual(okCard({}).chart, NO_CHART);
  for (const kn of [null, undefined, "x", 5, [], { ticket: "50" }]) assert.deepEqual(okCard({ key_numbers: kn }).chart, NO_CHART);
});
run("average-payment numbers (ticket, peer) pass through when valid", () => {
  assert.deepEqual(okCard({ key_numbers: { ticket: 50, peer: 120, junk: "x" } }).chart, { ...NO_CHART, ticket: 50, peer: 120 });
  assert.deepEqual(okCard({ key_numbers: { ticket: -5, peer: NaN } }).chart, NO_CHART);
});
run("lapsed payers: valid rows kept, bad rows dropped, at most 10", () => {
  const row = (i, over = {}) => ({ payer_id: String(1000 + i), monthly_inr: 500 + i, days_silent: 21 + i, ...over });
  const good = okCard({ key_numbers: { lapsed_payers: [row(0), row(1)] } }).chart.lapsedPayers;
  assert.deepEqual(good, [{ payerId: "1000", monthly: 500, daysSilent: 21 }, { payerId: "1001", monthly: 501, daysSilent: 22 }]);
  // a 19-digit id must survive exactly, which a JavaScript number cannot do
  assert.equal(okCard({ key_numbers: { lapsed_payers: [row(0, { payer_id: "7019261661310397123" })] } }).chart.lapsedPayers[0].payerId, "7019261661310397123");
  const bad = [row(0, { payer_id: 12 }), row(1, { payer_id: "1.5" }), row(2, { payer_id: "-3" }), row(3, { payer_id: "" }), row(4, { payer_id: "1".repeat(21) }), row(5, { payer_id: "12a" }), row(6, { monthly_inr: NaN }), row(7, { days_silent: -1 }), null, "x", 7];
  assert.equal(okCard({ key_numbers: { lapsed_payers: bad } }).chart.lapsedPayers, null);
  const many = Array.from({ length: 30 }, (_, i) => row(i));
  assert.equal(okCard({ key_numbers: { lapsed_payers: many } }).chart.lapsedPayers.length, 10);
  for (const v of [null, "x", 5, {}, []]) assert.equal(okCard({ key_numbers: { lapsed_payers: v } }).chart.lapsedPayers, null);
});
run("new vs returning amounts need both numbers; a zero total is not drawn", () => {
  assert.deepEqual(okCard({ key_numbers: { new_inr: 1200, returning_inr: 8800 } }).chart, { ...NO_CHART, newInr: 1200, returningInr: 8800 });
  assert.deepEqual(okCard({ key_numbers: { new_inr: 1200 } }).chart, NO_CHART);
  assert.deepEqual(okCard({ key_numbers: { new_inr: 0, returning_inr: 0 } }).chart, NO_CHART);
  assert.deepEqual(okCard({ key_numbers: { new_inr: -1, returning_inr: 5 } }).chart, NO_CHART);
});
run("hostile key_numbers never throw and never pollute", () => {
  const evil = JSON.parse('{"__proto__":{"polluted3":1},"lapsed_payers":[{"payer_id":"1","__proto__":{"polluted4":1},"monthly_inr":1e999,"days_silent":3}],"ticket":1e999}');
  const c = okCard({ key_numbers: evil });
  assert.equal({}.polluted3, undefined);
  assert.equal({}.polluted4, undefined);
  assert.ok(c.chart.ticket === null || c.chart.ticket <= 1e9);
});
run("no Devanagari anywhere in the validated output of a hostile dataset", () => {
  const dev = "नमस्ते";
  const hostile = store("A-1", { name: dev + "Store", area: dev, peer: { percentile: 5, tier_label: dev + "Top" }, outlook: { low_inr: 1, mid_inr: 2, high_inr: 3, label: dev + "x" }, insights: [insight(1, { action_title: dev + "act", why_action_works: dev, saw_title: dev + "s", saw_evidence: dev + "e", samjhiye: dev })] });
  const res = validate(dataset([hostile], { dataset_name: dev + "Dataset", featured: [{ store_id: "A-1", label: dev + "Lbl" }] }));
  walk(res.dataset, (v) => { if (typeof v === "string") assert.ok(!DEVANAGARI.test(v), v); });
});

section("Long text is truncated to the contract limits");
run("every field is cut to its limit with an ellipsis", () => {
  const big = (n) => "y".repeat(n + 50);
  const res = validate(dataset([store("A-1", {
    name: big(40), area: big(48),
    insights: [insight(1, { action_title: big(90), why_action_works: big(160), saw_title: big(110), saw_evidence: big(320), samjhiye: big(500), impact_label: big(40) })]
  })]));
  const s = res.dataset.stores[0], c = s.insights[0];
  const limits = [[s.name, 40], [s.area, 48], [c.actionTitle, 90], [c.why, 160], [c.sawTitle, 110], [c.sawEvidence, 320], [c.samjhiye, 500], [c.impactLabel, 40]];
  for (const [text, max] of limits) { assert.equal(text.length, max); assert.ok(text.endsWith("…")); }
});
run("text exactly at the limit is untouched", () => {
  const exact = "z".repeat(90);
  assert.equal(okCard({ action_title: exact }).actionTitle, exact);
});

section("Store fields");
run("store name / area / size_band degrade", () => {
  const s = okStore({ name: 5, area: null, size_band: "gigantic" });
  assert.equal(s.name, "Shop A-1");
  assert.equal(s.area, null);
  assert.equal(s.sizeBand, null);
});

// ---------- formatting ----------
section("Formatting helpers");
const eq = (a, b) => assert.equal(a, b);
run("Indian rupee grouping", () => {
  eq(L.formatINR(125000), "₹1,25,000");
  eq(L.formatINR(1234567), "₹12,34,567");
  eq(L.formatINR(12500000), "₹1,25,00,000");
  eq(L.formatINR(999), "₹999");
  eq(L.formatINR(1000), "₹1,000");
  eq(L.formatINR(100000), "₹1,00,000");
  eq(L.formatINR(0), "₹0");
  eq(L.formatINR(48250.6), "₹48,251");
  eq(L.formatINR(-1500), "-₹1,500");
  eq(L.formatINR(-0.2), "₹0");
});
run("formatINR with bad input -> en dash, never 'NaN' or 'undefined'", () => {
  for (const v of [NaN, Infinity, -Infinity, null, undefined, "12", "", {}, [], true]) eq(L.formatINR(v), "–");
  for (const v of [NaN, null, undefined, "x"]) { eq(L.formatInt(v), "–"); eq(L.formatPct(v), "–"); eq(L.formatINRCompact(v), "–"); }
});
run("formatINR of astronomically large numbers has no exponent", () => {
  assert.ok(!/e\+/i.test(L.formatINR(1e300)));
  assert.ok(!/e\+/i.test(L.formatInt(1e300)));
  assert.ok(!/e\+/i.test(L.formatINRCompact(1e300)));
});
run("compact rupees for chart axes", () => {
  eq(L.formatINRCompact(950), "₹950");
  eq(L.formatINRCompact(48200), "₹48.2K");
  eq(L.formatINRCompact(10000), "₹10K");
  eq(L.formatINRCompact(125000), "₹1.3L");
  eq(L.formatINRCompact(12500000), "₹1.3Cr");
});
run("formatInt / formatPct", () => {
  eq(L.formatInt(1234567), "12,34,567");
  eq(L.formatInt(312), "312");
  eq(L.formatPct(38.5, 1), "38.5%");
  eq(L.formatPct(38.5), "39%");
});
run("dates", () => {
  eq(L.formatDayMonth("2026-11-23"), "23 Nov");
  eq(L.formatLongDate("2026-12-20"), "20 Dec 2026");
  for (const bad of ["", "2026-13-01", "2026-02-30", "20 Dec", null, 5]) { eq(L.formatDayMonth(bad), "–"); eq(L.formatLongDate(bad), "–"); }
});
run("hour labels and rush windows", () => {
  eq(L.hourLabel(0), "12 AM"); eq(L.hourLabel(12), "12 PM"); eq(L.hourLabel(18), "6 PM"); eq(L.hourLabel(23), "11 PM"); eq(L.hourLabel(NaN), "–");
  eq(L.rushWindows([18, 19]), "6–8 pm");
  eq(L.rushWindows([23]), "11 pm–12 am");
  eq(L.rushWindows([9, 18]), "9–10 am and 6–7 pm");
  eq(L.rushWindows([]), "");
  eq(L.rushWindows(undefined), "");
});
run("truncate", () => {
  eq(L.truncate("hello", 10), "hello");
  eq(L.truncate("hello world", 8), "hello w…");
  eq(L.truncate("hello world   ", 7), "hello…");
  eq(L.truncate(5, 3), "");
  eq(L.truncate("abc", 0), "abc");
});
run("peer sentence in plain words", () => {
  eq(L.peerSentence({ percentile: 72, groupSize: 54 }), "You earn more than 72% of 54 shops like yours nearby.");
  eq(L.peerSentence({ percentile: 31, groupSize: 72 }), "69% of 72 shops like yours nearby earn more than you.");
  eq(L.peerSentence({ percentile: 72, groupSize: null }), "You earn more than 72% of shops like yours nearby.");
  eq(L.peerSentence(null), null);
  eq(L.peerSentence({ percentile: NaN }), null);
});

// ---------- shipped datasets ----------
section("Shipped datasets in app/data (contract conformance)");
for (const id of ["A"]) {
  const jsonPath = join(APP, "data", `dataset-${id}.json`);
  const jsPath = join(APP, "data", `dataset-${id}.js`);
  if (!existsSync(jsonPath) && !existsSync(jsPath)) { console.log(`SKIP  dataset-${id}: no files yet`); continue; }
  run(`dataset-${id}.json is valid, every store and card survives unchanged`, () => {
    const raw = JSON.parse(readFileSync(jsonPath, "utf8"));
    const res = L.validateDataset(raw, id);
    assert.equal(res.ok, true, res.errors.join("; "));
    assert.equal(res.errors.length, 0, res.errors.join("; "));
    assert.equal(res.dataset.stores.length, raw.stores.length, "stores dropped");
    assert.ok(res.dataset.featured.length >= 1, "no featured stores");
    const same = (a, b) => a === b || (a == null && b == null);
    raw.stores.forEach((s, i) => {
      const n = res.dataset.stores[i];
      assert.equal(n.insights.length, (s.insights || []).length, `${s.store_id}: card dropped`);
      assert.ok(n.hourly && n.daily && n.peer && n.outlook, `${s.store_id}: a section is missing or invalid`);
      (s.insights || []).forEach((c, k) => {
        const m = n.insights[k];
        assert.ok(same(c.action_title, m.actionTitle) && same(c.why_action_works, m.why) && same(c.saw_title, m.sawTitle) && same(c.saw_evidence, m.sawEvidence) && same(c.samjhiye, m.samjhiye) && same(c.impact_label, m.impactLabel), `${c.insight_id}: text changed by validator (too long or Devanagari?)`);
      });
    });
  });
  if (existsSync(jsPath) && existsSync(jsonPath)) {
    run(`dataset-${id}.js (embedded copy) matches dataset-${id}.json`, () => {
      const sandbox = { window: {} };
      vm.runInNewContext(readFileSync(jsPath, "utf8"), sandbox);
      assert.deepEqual(JSON.parse(JSON.stringify(sandbox.window.KIRANA_DATASETS[id])), JSON.parse(readFileSync(jsonPath, "utf8")));
    });
  }
}

section("Refresh helpers");
run("ordinal", () => {
  const exp = { 1: "1st", 2: "2nd", 3: "3rd", 4: "4th", 11: "11th", 12: "12th", 13: "13th", 21: "21st", 22: "22nd", 23: "23rd", 100: "100th" };
  for (const [n, s] of Object.entries(exp)) eq(L.ordinal(Number(n)), s);
  eq(L.ordinal(NaN), ""); eq(L.ordinal(undefined), "");
});
run("summaryLine", () => {
  const shares = Array(24).fill(0); shares[18] = 20; shares[19] = 18;
  const h = { shares, rush: [18, 19] };
  eq(L.summaryLine({ changePct: -13.5 }, h), "Sales are down 13.5% on last week; over the last 4 weeks your 6–8 pm rush brought about 38% of your sales.");
  eq(L.summaryLine({ changePct: 4.2 }, h), "Sales are up 4.2% on last week; over the last 4 weeks your 6–8 pm rush brought about 38% of your sales.");
  eq(L.summaryLine({ changePct: null }, h), "Over the last 4 weeks your 6–8 pm rush brought about 38% of your UPI sales.");
  eq(L.summaryLine({ changePct: 0.02 }, null), "Sales are flat on last week.");
  eq(L.summaryLine({ changePct: -13.5 }, { shares, rush: [] }), "Sales are down 13.5% on last week.");
  eq(L.summaryLine({ changePct: null }, null), null);
  eq(L.summaryLine({ changePct: NaN }, undefined), null);
  eq(L.summaryLine(undefined, undefined), null);
  for (const out of [L.summaryLine({ changePct: NaN }, h), L.summaryLine({ changePct: -1 }, { shares: [], rush: [18] })]) {
    if (out !== null) assert.ok(!/undefined|NaN/.test(out), out);
  }
});
run("pickerLabels", () => {
  eq(L.pickerLabels([{ id: "A-1", name: "Rao Kirana", area: "Adyar" }, { id: "A-2", name: "Rao Kirana", area: "Velachery" }, { id: "A-3", name: "Solo Store", area: "X" }]).join("|"), "Rao Kirana · Adyar|Rao Kirana · Velachery|Solo Store");
  const same = L.pickerLabels([{ id: "A-1", name: "Rao", area: "Adyar" }, { id: "A-2", name: "Rao", area: "Adyar" }]);
  assert.ok(same[0].endsWith("A-1") && same[1].endsWith("A-2"), same.join("|"));
  assert.ok(L.pickerLabels([{ id: "A-9", name: "x".repeat(200), area: "" }])[0].length <= 60);
  eq(L.pickerLabels([{ id: "A-7", name: "", area: "" }])[0], "A-7");
  assert.ok(!/\(/.test(L.pickerLabels([{ id: "A-1", name: "Rao", area: "Adyar" }], ["Rush hours"])[0]));
});

console.log(`\n${passed} passed, ${failed} failed`);
process.exit(failed ? 1 : 0);
