// Tests for app/live.js: table rows -> dataset object, loading, realtime debounce and status.
// Run: node --test tests/js
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import test from "node:test";

const require = createRequire(import.meta.url);
const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
const Live = require(join(ROOT, "app", "live.js"));
const Lib = require(join(ROOT, "app", "lib.js"));
const baseline = JSON.parse(readFileSync(join(ROOT, "tests", "fixtures", "baseline_dataset_A_3shops.json"), "utf8"));

// The same flattening the Python publisher does, written independently here.
function toRows(payload) {
  const labels = new Map(payload.meta.featured.map((f) => [f.store_id, f.label]));
  const rows = { stores: [], store_kpis: [], store_hourly: [], store_daily: [], store_peer: [], store_outlook: [], insights: [] };
  for (const s of payload.stores) {
    rows.stores.push({ store_id: s.store_id, name: s.name, area: s.area, size_band: s.size_band,
      dataset_id: "A", as_of: payload.meta.as_of, data_through: payload.meta.data_through,
      featured_label: labels.get(s.store_id) ?? null });
    rows.store_kpis.push({ store_id: s.store_id, ...s.kpis });
    s.charts.hourly_share_pct.forEach((share, hour) =>
      rows.store_hourly.push({ store_id: s.store_id, hour, share_pct: share, is_rush: s.charts.rush_hours.includes(hour) }));
    s.charts.daily_28d.forEach((d) =>
      rows.store_daily.push({ store_id: s.store_id, day: d.date, sales_inr: d.sales_inr, baseline_inr: d.baseline_inr }));
    rows.store_peer.push({ store_id: s.store_id, ...s.peer });
    rows.store_outlook.push({ store_id: s.store_id, ...s.outlook });
    s.insights.forEach((c, i) => rows.insights.push({ ...c, store_id: s.store_id, rank: i + 1 }));
  }
  return rows;
}

const byId = (list) => Object.fromEntries(list.map((s) => [s.store_id, s]));

test("assemble gives back exactly the shops that were published", () => {
  const raw = Live.assemble(toRows(baseline));
  assert.deepEqual(byId(raw.stores), byId(baseline.stores));
});

test("assembled data passes the app's own validator with all three featured shops", () => {
  const res = Lib.validateDataset(Live.assemble(toRows(baseline)), "A");
  assert.equal(res.ok, true);
  assert.equal(res.dataset.stores.length, 3);
  assert.deepEqual(res.dataset.featured.map((f) => f.label).sort(), baseline.meta.featured.map((f) => f.label).sort());
  assert.equal(res.dataset.asOf, "2026-12-21");
  assert.equal(res.dataset.dataThrough, "2026-12-20");
});

test("rows may arrive in any order", () => {
  const rows = toRows(baseline);
  for (const k of Object.keys(rows)) rows[k].reverse();
  assert.deepEqual(byId(Live.assemble(rows).stores), byId(baseline.stores));
});

test("cards follow rank, not arrival order", () => {
  const rows = toRows(baseline);
  rows.insights.reverse();
  const first = Live.assemble(rows).stores.find((s) => s.store_id === baseline.stores[0].store_id);
  assert.deepEqual(first.insights.map((c) => c.insight_id), baseline.stores[0].insights.map((c) => c.insight_id));
});

test("a shop with no kpis row still renders: the block is left out, not faked", () => {
  const rows = toRows(baseline);
  rows.store_kpis = rows.store_kpis.filter((k) => k.store_id !== "A-0040");
  const raw = Live.assemble(rows);
  const shop = raw.stores.find((s) => s.store_id === "A-0040");
  assert.equal("kpis" in shop, false);
  assert.equal(Lib.validateDataset(raw, "A").ok, true);
});

test("a shop with no cards has an empty card list", () => {
  const rows = toRows(baseline);
  rows.insights = rows.insights.filter((c) => c.store_id !== "A-0056");
  assert.deepEqual(Live.assemble(rows).stores.find((s) => s.store_id === "A-0056").insights, []);
});

test("rows of a shop that is not in the stores table are ignored", () => {
  const rows = toRows(baseline);
  rows.store_kpis.push({ store_id: "A-9999", sales_7d_inr: 1 });
  assert.equal(Live.assemble(rows).stores.length, 3);
});

test("no stores at all gives an empty list the validator rejects cleanly", () => {
  const raw = Live.assemble({ stores: [], store_kpis: [], store_hourly: [], store_daily: [], store_peer: [], store_outlook: [], insights: [] });
  assert.equal(Lib.validateDataset(raw, "A").ok, false);
});

function fakeClient(tables, { failOn = null } = {}) {
  const calls = { selects: [], channels: [], removed: 0, ranges: [], orders: [] };
  const handlers = [];
  let statusCb = null;
  return {
    calls, handlers,
    emitStatus: (s) => statusCb && statusCb(s),
    from: (t) => {
      const q = { from: 0, to: Infinity };
      const b = {
        select: (cols) => { calls.selects.push([t, cols]); return b; },
        order: (col) => { calls.orders.push([t, col]); return b; },
        range: (a, z) => { q.from = a; q.to = z; calls.ranges.push([t, a, z]); return b; },
        then: (ok, bad) => Promise.resolve(t === failOn ? { data: null, error: { message: "boom" } }
          : { data: tables[t].slice(q.from, q.to + 1), error: null }).then(ok, bad),
      };
      return b;
    },
    channel: (name) => { calls.channels.push(name); const ch = {
      on: (kind, filter, cb) => { handlers.push({ kind, filter, cb }); return ch; },
      subscribe: (cb) => { statusCb = cb; return ch; } }; return ch; },
    removeChannel: () => { calls.removed += 1; return Promise.resolve("ok"); },
  };
}

test("load reads all seven tables and returns one dataset", async () => {
  const client = fakeClient(toRows(baseline));
  const raw = await Live.load(client);
  assert.deepEqual(client.calls.selects.map((c) => c[0]).sort(), Object.keys(toRows(baseline)).sort());
  assert.equal(raw.stores.length, 3);
});

test("load fails as a whole when any table fails, so a half-read dataset is never shown", async () => {
  const client = fakeClient(toRows(baseline), { failOn: "insights" });
  await assert.rejects(() => Live.load(client), /insights/);
});

function fakeTimers() {
  let now = 0, next = 1; const pending = new Map();
  return {
    setTimeout: (fn, ms) => { pending.set(next, { fn, at: now + ms }); return next++; },
    clearTimeout: (id) => pending.delete(id),
    advance(ms) { now += ms; for (const [id, t] of [...pending]) if (t.at <= now) { pending.delete(id); t.fn(); } },
  };
}

test("a burst of realtime events causes one reload after the quiet period", () => {
  const client = fakeClient(toRows(baseline)), timers = fakeTimers(); let reloads = 0;
  Live.subscribe(client, { onChange: () => { reloads += 1; }, onStatus: () => {}, debounceMs: 300, timers });
  assert.equal(client.handlers.length, 7, "one binding per result table");
  for (let i = 0; i < 20; i++) { client.handlers[i % 7].cb({}); timers.advance(100); }
  assert.equal(reloads, 0, "events keep arriving, so we keep waiting");
  timers.advance(300);
  assert.equal(reloads, 1);
});

test("realtime bindings are public-schema, all events, no filter (deletes cannot be filtered)", () => {
  const client = fakeClient(toRows(baseline));
  Live.subscribe(client, { onChange: () => {}, onStatus: () => {}, timers: fakeTimers() });
  for (const h of client.handlers) {
    assert.equal(h.kind, "postgres_changes");
    assert.equal(h.filter.schema, "public");
    assert.equal(h.filter.event, "*");
    assert.equal("filter" in h.filter, false);
  }
});

test("channel status maps to subscribed / lost", () => {
  const client = fakeClient(toRows(baseline)); const seen = [];
  Live.subscribe(client, { onChange: () => {}, onStatus: (s) => seen.push(s), timers: fakeTimers() });
  client.emitStatus("SUBSCRIBED"); client.emitStatus("CHANNEL_ERROR"); client.emitStatus("TIMED_OUT"); client.emitStatus("CLOSED");
  assert.deepEqual(seen, ["subscribed", "lost", "lost", "lost"]);
});

test("unsubscribe stops the debounce timer and removes the channel", () => {
  const client = fakeClient(toRows(baseline)), timers = fakeTimers(); let reloads = 0;
  const sub = Live.subscribe(client, { onChange: () => { reloads += 1; }, onStatus: () => {}, timers });
  client.handlers[0].cb({});
  sub.stop();
  timers.advance(1000);
  assert.equal(reloads, 0);
  assert.equal(client.calls.removed, 1);
});

test("display status: connecting, live, reconnecting, offline", () => {
  const s = Live.displayStatus;
  assert.equal(s({ channel: "unknown", loadOk: null, haveData: false }), "connecting");
  assert.equal(s({ channel: "subscribed", loadOk: true, haveData: true }), "live");
  assert.equal(s({ channel: "lost", loadOk: true, haveData: true }), "reconnecting");
  assert.equal(s({ channel: "subscribed", loadOk: false, haveData: true }), "reconnecting");
  assert.equal(s({ channel: "lost", loadOk: false, haveData: false }), "offline");
});

test("the config check accepts only a real https supabase url and a key", () => {
  const jwt = (role) => "h." + Buffer.from(JSON.stringify({ role })).toString("base64url") + ".s";
  assert.equal(Live.configured({ SUPABASE_URL: "https://abc.supabase.co", SUPABASE_ANON_KEY: jwt("anon") }), true);
  assert.equal(Live.configured({ SUPABASE_URL: "https://abc.supabase.co", SUPABASE_ANON_KEY: jwt("service_role") }), false);
  assert.equal(Live.configured({ SUPABASE_URL: "https://abc.supabase.co", SUPABASE_ANON_KEY: "sb_publishable_abcdefgh12345678" }), true);
  assert.equal(Live.configured({ SUPABASE_URL: "https://abc.supabase.co", SUPABASE_ANON_KEY: "sb_secret_abc123" }), false);
  assert.equal(Live.configured({ SUPABASE_URL: "https://abc.supabase.co", SUPABASE_ANON_KEY: "a.b.c" }), false);
  assert.equal(Live.configured({ SUPABASE_URL: "", SUPABASE_ANON_KEY: jwt("anon") }), false);
  assert.equal(Live.configured({ SUPABASE_URL: "http://abc.supabase.co", SUPABASE_ANON_KEY: jwt("anon") }), false);
  assert.equal(Live.configured({ SUPABASE_URL: "https://abc.supabase.co", SUPABASE_ANON_KEY: "" }), false);
  assert.equal(Live.configured(undefined), false);
});

test("load pages through a table bigger than the 1000-row API cap and never truncates", async () => {
  const rows = toRows(baseline);
  const big = Array.from({ length: 2350 }, (_, i) => ({ store_id: "S" + String(i).padStart(4, "0"), hour: i % 24,
    share_pct: 1, is_rush: false }));
  const client = fakeClient({ ...rows, store_hourly: big });
  await Live.load(client);
  const hourlyRanges = client.calls.ranges.filter(([t]) => t === "store_hourly");
  assert.deepEqual(hourlyRanges.map(([, a, z]) => [a, z]), [[0, 999], [1000, 1999], [2000, 2999]]);
  assert.ok(client.calls.orders.some(([t]) => t === "store_hourly"), "paging needs a stable order");
});

test("load reads small tables in a single request", async () => {
  const client = fakeClient(toRows(baseline));
  await Live.load(client);
  assert.equal(client.calls.ranges.filter(([t]) => t === "stores").length, 1);
});

test("featured shops come out in the pipeline's story order, not by id", () => {
  const raw = Live.assemble(toRows(baseline));
  assert.deepEqual(raw.meta.featured.map((f) => f.label), baseline.meta.featured.map((f) => f.label));
});

test("a channel that comes back after being lost asks for a reload, but the first subscribe does not", () => {
  const client = fakeClient(toRows(baseline));
  const timers = { fns: [], setTimeout(fn) { this.fns.push(fn); return this.fns.length; }, clearTimeout() {} };
  let reloads = 0;
  Live.subscribe(client, { onChange: () => { reloads += 1; }, onStatus: () => {}, timers });
  client.emitStatus("SUBSCRIBED");
  timers.fns.splice(0).forEach((fn) => fn());
  assert.equal(reloads, 0);
  client.emitStatus("CLOSED");
  client.emitStatus("SUBSCRIBED");
  timers.fns.splice(0).forEach((fn) => fn());
  assert.equal(reloads, 1);
});
