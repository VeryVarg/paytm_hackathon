# Kirana Insights A+ UI Refresh Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. (No git repo here: skip commit steps; "checkpoint" = copy `app/` to `/private/tmp/claude-501/s/712133215160/scratchpad/app-before` once, before Task 1.)

**Goal:** Restyle the phone UI to a calm, flat, one-accent SaaS look, make on-screen numbers agree, and fix the code-review bugs, without changing the confirmed card layout.

**Architecture:** Pure-logic helpers go in `app/lib.js` (unit-tested by `eval/ui-fuzz.mjs`); `app/app.js` only composes them into DOM; `app/styles.css` carries all visual change. One pipeline copy change (T12 window, en-dash hours) is regenerated into the dataset files.

**Tech Stack:** plain HTML/CSS/ES5-style JS (no build), Node for `eval/ui-fuzz.mjs`, Python venv (`./.venv/bin/python`) for the pipeline, the Browser pane for measurements.

**Spec:** `feedback/UI_Refresh_A-plus_Design.md` (read it first). Source reviews: `feedback/UI_Feedback_1a_joy-dashboards.md`, `1b_Design_Plugin.md`, `2_Superpowers.md`.

## Global Constraints
- Single column 360–430px; no breakpoints; no horizontal scroll at 360px.
- Text only via `textContent` (no `innerHTML`); `app.js` keeps the `guard()` per-section pattern; embedded fallback and silent-refresh behaviour unchanged.
- Palette: navy `#172B75` is the only accent; cyan `#00BCF1` only for logo and rush bars; neutrals otherwise. Inter only, weights 400/500/600 (no 700); `font-variant-numeric: tabular-nums` on all figures; smallest text 13px.
- Card order unchanged: action headline, why, What we saw, Know more. Hinglish only inside Know more. Label stays "Know more".
- Contrast ≥ 4.5:1 for text; touch targets ≥ 44px.
- Cards' copy has no literal digits (numbers come from slots); pipeline guardrails and eval must still pass.
- Do not publish or host anything; do not touch `pitch/`.

## Review Focus (inputs the spec implies but no happy path tests)
1. Shop with **no insights** or missing `hourly`/`kpis.changePct`: the summary line is omitted cleanly, never "undefined" or "NaN%" (Task 2 test; Task 4 browser check on A-0001).
2. **Very long or duplicate shop names** in the dropdown: option text stays short, unique, never empty (Task 2 test).
3. **Data refresh while a "Know more" is open or the dropdown has focus:** open state and focus survive (Task 5 browser check).
4. **Hidden tab / slow network:** no polling while `document.hidden`; a hung fetch cannot stop polling forever (Task 5).
5. **360px width:** four sub-numbers row does not wrap awkwardly or overflow (Task 4 measurement).

---

### Task 1: Pipeline copy, T12 window and en-dash hours

**Files:**
- Modify: `pipeline/triggers.py` (`hour_label`, line ~59; T12 `_fire` call, line ~322)
- Modify: `pipeline/cards.py` (T12 `default` template evidence, line ~164)
- Regenerate: `app/data/dataset-{A,B,C}.json` and `.js`

**Interfaces:**
- Produces: `hour_label(hours) -> str` returning `"6–8 pm"` (en dash U+2013) / `"11 am–1 pm"` / `"9 am and 6 pm"`; T12 evidence slot `days` (=28).

- [ ] **Step 1: Write the check first.** Add to a scratch script (not committed) an assertion that after regeneration no T12 card in `app/data/dataset-A.json` contains "average UPI payment is" and every one contains "last 28 days"; and that no card contains an ASCII hyphen between digits and "am"/"pm" (regex `\d-\d+ ?[ap]m`). Run it now: expect FAIL.
- [ ] **Step 2: Implement.** In `hour_label`, replace the `-` joiners with `–`. In the T12 `_fire(...)` call add `days=28`. In the T12 evidence template use: `"Over the last {days:int} days your average UPI payment was {ticket:inr}. At similar shops it was {peer:inr}."` (action, why, title, Hinglish unchanged).
- [ ] **Step 3: Regenerate and verify.** Run `./.venv/bin/python pipeline/run_pipeline.py all` then `./.venv/bin/python eval/run_eval.py`. Expected: exactness 0 mismatches, guardrails 0 failures, thresholds hash still `f6637307f658`. Re-run the Step 1 check: PASS.

### Task 2: Pure helpers in `lib.js` (TDD)

**Files:**
- Modify: `app/lib.js` (export on `KiranaLib` next to `formatINR`, line ~464; edit `rushWindows` line ~205 and `hourLabel` line ~195)
- Test: `eval/ui-fuzz.mjs` (new section "Refresh helpers"; update the old hour-label assertions at lines ~505–510)

**Interfaces:**
- Produces:
  - `K.rushWindows(hours: number[]) -> string`: `[18,19]→"6–8 pm"`, `[23]→"11 pm–12 am"`, `[9,18]→"9–10 am and 6–7 pm"`, `[]/undefined→""` (same style as the pipeline).
  - `K.hourLabel(h) -> string` unchanged (`"6 PM"` axis labels keep uppercase).
  - `K.ordinal(n: number) -> string`: `1st 2nd 3rd 4th 11th 12th 13th 21st 22nd 23rd 100th`; non-finite → `""`.
  - `K.summaryLine(kpis: {changePct: number|null}, hourly: {shares: number[], rush: number[]}|null) -> string|null`.
  - `K.pickerLabels(stores: {id,name,area}[], tags?: string[]) -> string[]` (same length/order; name only; if a name repeats add ` · area`; if still repeating add ` · id`; each part truncated to 56 chars; never empty, falling back to the id).

- [ ] **Step 1: Write failing tests** in `ui-fuzz.mjs`:
  - `eq(L.rushWindows([18,19]), "6–8 pm")`, `eq(L.rushWindows([9,18]), "9–10 am and 6–7 pm")`.
  - `["1st","2nd","3rd","4th","11th","12th","13th","21st","22nd","23rd"]` each equal `L.ordinal(n)`; `eq(L.ordinal(NaN), "")`.
  - `summaryLine({changePct:-13.5}, {shares, rush:[18,19]})` equals `"Sales are down 13.5% on last week; your 6–8 pm rush brings about 38% of them."` for shares summing 38 over hours 18–19; `{changePct:null}` with rush gives `"Your 6–8 pm rush brings about 38% of your UPI sales."`; `{changePct:0.02}` gives `"Sales are flat on last week"` (plus the rush clause); `({changePct:null}, null)` is `null`; `({changePct:NaN}, undefined)` is `null`; output never contains `undefined` or `NaN`.
  - `pickerLabels`: two stores named "Rao Kirana" in different areas produce `"Rao Kirana · Adyar"` and `"Rao Kirana · Velachery"`; same name and area produce labels ending in their ids; a 200-character name is ≤ 60 characters; an empty name falls back to the id; tags argument is ignored (story tags never appear).
- [ ] **Step 2: Run** `node eval/ui-fuzz.mjs`. Expected: new cases FAIL (functions missing), old cases pass except the edited hour-label ones.
- [ ] **Step 3: Implement** the four functions and the `rushWindows` restyle (lower-case am/pm, shared suffix collapsed when both ends are in the same half-day, en dash). Reuse `formatInt`/`truncate`; round the rush share with `Math.round`.
- [ ] **Step 4: Run** `node eval/ui-fuzz.mjs`. Expected: `0 failed`.

### Task 3: Font and page title

**Files:**
- Create: `app/assets/fonts/inter-latin-ext-wght-normal.woff2` (copy of `/Applications/OpenMausBot.app/Contents/Resources/ui/assets/inter-latin-ext-wght-normal-DO1Apj_S.woff2`; Inter is SIL OFL, which allows bundling)
- Modify: `app/styles.css` (top `@font-face` block), `app/index.html` (`<title>`)

**Interfaces:** Produces the `Inter` face covering U+20A0–20C0 (includes ₹ U+20B9) for weights 100–900.

- [ ] **Step 1: Failing check.** In the Browser pane on the running app run `document.fonts.check('600 16px Inter', '₹')` after load and note whether the rupee is drawn by Inter: expect the latin files lack U+20B9 (the review confirmed this).
- [ ] **Step 2: Implement.** Add `@font-face { font-family:"Inter"; font-style:normal; font-weight:100 900; font-display:swap; src:url("assets/fonts/inter-latin-ext-wght-normal.woff2") format("woff2"); unicode-range:U+0100-02BA,U+02BD-02C5,U+02C7-02CC,U+02CE-02D7,U+02DD-02FF,U+0304,U+0308,U+0329,U+1D00-1DBF,U+1E00-1E9F,U+1EF2-1EFF,U+2020,U+20A0-20AB,U+20AD-20C0,U+2113,U+2C60-2C7F,U+A720-A7FF; }`. Set `<title>Kirana Insights</title>`.
- [ ] **Step 3: Verify.** Reload; `performance.getEntriesByType('resource')` lists the latin-ext file, and a screenshot of the hero shows the ₹ drawn in Inter style (same stroke weight as digits). Tab title has no "Prototype".

### Task 4: Visual restyle (`styles.css`)

**Files:** Modify `app/styles.css` only (markup hooks come from Task 5; keep old selectors working until then).

**Interfaces:** Produces classes used by Task 5: `.kpi-sentence`, `.kpi-row`, `.kpi-stat`, `.tone-row`, `.tone-dot`, `.tone-word`, `.impact` (restyled), `.card-group`, `.card-divider`, `.sr-live`.

- [ ] **Step 1: Write the measurement script** (saved in scratchpad as `measure.js`, run via `javascript_tool` at 375px and 360px) asserting: `getComputedStyle(.kpi).boxShadow === "none"`; no element has `fontWeight >= 700`; `.kpi-value, .kpi-stat-value, .range-v, .peer-pct` have `fontVariantNumeric` containing `tabular-nums`; no computed font-size below 13px on visible text; `document.documentElement.scrollWidth <= window.innerWidth`; no `.saw` background other than the neutral token. Run now: expect failures.
- [ ] **Step 2: Implement tokens and rules:**
  - Add `--neutral-50:#F6F8FC` (evidence fill) and `--line:#E1E7F4` hairline. Remove use of `--green-bg`, `--amber-bg`, `--cyan-50` as fills (keep variables for the dot colours: positive `--green-mid`, attention `--amber-mid`, neutral `--navy-200`).
  - `.kpi`: `background: linear-gradient(160deg,#172B75 0%,#1D3283 100%)`; `box-shadow:none`; delete the cyan radial gradient. `.kpi-value` 36px/600; `.kpi-value .rupee` 22px/500 at 80% opacity. `.kpi-sentence` 15px/1.45, colour `rgba(255,255,255,.86)`, margin 10px 0 0.
  - `.kpi-row`: 4-column grid, top hairline `rgba(255,255,255,.16)`, `margin:16px -18px 0`, `padding:12px 18px 14px`; `.kpi-stat-value` 17px/600; `.kpi-stat-label` 13px. At ≤380px width allow `grid-template-columns:repeat(2,1fr)` via `@media (max-width:380px)`.
  - Insight card: remove `::before` stripe and `.insight-num`; `.tone-row` flex space-between; `.tone-dot` 8px circle `background:var(--tone)`; `.tone-word` 13px/600 `--ink-2`; `.insight-tag` 13px/500 `--ink-3`, no fill. `.saw`: `background:var(--neutral-50); border:1px solid var(--line)`; `.saw-label` 13px `--ink-3`. `.impact`: moves under headline in markup; style `border:1px solid var(--navy-100); color:var(--navy); background:#fff; font-weight:600`.
  - Global: replace `font-weight:700` with `600` everywhere; `body{font-variant-numeric:tabular-nums}`; `.eyebrow`, `.chart text`, `.insight-tag` min 13px. `.samjhiye-btn:focus-visible{outline-offset:-3px}`. `.card-group` = one `.card` containing two sections separated by `.card-divider` (1px `--line`, margin 16px 0). `.sr-live` = the existing `.sr-only` rule.
- [ ] **Step 3: Run** `measure.js` at 375 and 360. Expected: all assertions pass (some depend on Task 5 markup; re-run after Task 5 and require all green then).

### Task 5: Markup, behaviour and accessibility (`app.js`, `index.html`)

**Files:** Modify `app/app.js`, `app/index.html`.

**Interfaces:**
- Consumes: Task 2 `K.summaryLine`, `K.pickerLabels`, `K.ordinal`, `K.rushWindows`; Task 4 classes.
- Produces: `kpiSection(store)` (hero with `.kpi-sentence` and `.kpi-row`), `insightCard(ins, rank, key)` (tone row, headline, impact pill, why, evidence, Know more), `chartsGroupCard(store) -> HTMLElement` (hourly + 28-day in one `.card-group`), `announce(text)`, `loadEmbeddedFor(id, done)`.

- [ ] **Step 1: Hero and cards.** `kpiSection`: split `₹` from the number into `<span class="rupee">`; add `.kpi-sentence` from `K.summaryLine(k, store.hourly)` only when non-null; the four stats become `.kpi-stat` in `.kpi-row` (labels: Payments, Average payment, Customers, Repeat rate). `insightCard`: build `.tone-row` with dot, word (`attention→"Needs attention"`, `positive→"Good news"`, `neutral→"For your info"`) and category tag; place `.impact` directly under `.insight-action`; remove the number badge; set the dot `aria-hidden` (word carries the meaning). Swap `ICON_CHAT` for an info icon (circle plus "i" stroke paths).
- [ ] **Step 2: Lower sections.** Replace `hourlyCard` + `trendCard` calls in `renderScreen`'s section list with one `guard("Charts", ...)` that builds a `.card-group` from the existing chart builders refactored to return their inner nodes; chart caption wording uses `K.rushWindows`. In `peerCard` drop the `movementWords` line, and set the track `aria-label` to `"You are at the " + K.ordinal(p.percentile) + " percentile"`.
- [ ] **Step 3: Picker and a11y.** Use `K.pickerLabels(stores)` for option text (no story tags, no truncation by the select). After `selectStore`, call `focusPicker()` (re-focus `#store-select` after `renderScreen`) and `announce("Showing " + name)` into a persistent `<div id="live" class="sr-live" role="status" aria-live="polite">` added in `index.html` outside `#screen`. Add a visually hidden `<h1>Kirana Insights</h1>` in the header. Remove the duplicate visible "Choose a shop" eyebrow (keep the sr-only label). Empty-state text: "No shop data to show right now. Please try again in a moment."
- [ ] **Step 3: Polling and loading.** `POLL_MS = 30000`; `fetchAll` fetches only `state.datasetId` (plus nothing else); skip when `document.hidden`; add a `visibilitychange` listener that triggers one fetch when the tab becomes visible; wrap `fetch` with an `AbortController` 8s timeout so `state.polling` always resets. Remove B and C `<script>` tags from `index.html`; `init()` calls `loadEmbeddedFor(hashDatasetOrA, start)` which injects `data/dataset-<id>.js` for A (always) and for the `#d=` id, calling `start` when all have loaded or errored.
- [ ] **Step 4: Verify.** `node eval/ui-fuzz.mjs` → `0 failed`; `rg innerHTML app/` → no matches. In the Browser pane (served with `python3 -m http.server 8765` from `app/`, stop it afterwards): select another shop with the keyboard and confirm focus stays on the dropdown and the live region text updates; open Know more, force a refresh by editing nothing and calling the fetch via console, confirm it stays open; confirm no network requests while `document.hidden` (emulate via `Object.defineProperty(document,'hidden',{value:true,configurable:true})`) and one request on `visibilitychange`; load `#d=B&s=B-0345` and confirm dataset B renders.

### Task 6: Whole-screen verification and report

**Files:** none modified (fix findings in the owning task's files).

- [ ] **Step 1: Re-run** `node eval/ui-fuzz.mjs` (0 failed), `./.venv/bin/python eval/run_eval.py` (0 exactness mismatches, 0 guardrail failures), and `measure.js` at 375, 360 and 430 (all pass).
- [ ] **Step 2: Visual check.** Screenshots at 375×812 of A-0056, A-0040 and A-0001 (empty state). Confirm: first card headline, why-line and evidence visible without scrolling at 375×812 is NOT required, but the first card's headline and impact pill must be above the fold; hero has no shadow; evidence boxes neutral; ₹ in Inter; `6–8 pm` identical in summary, card and chart caption; ₹50 card states "last 28 days".
- [ ] **Step 3: Contrast and targets.** Re-measure text contrast (≥4.5:1) and touch targets (≥44px) with the same JS used earlier; list any failure and fix in Task 4.
- [ ] **Step 4: Report** what changed, the before/after first-screen height, anything not done (peer sentence "N similar shops" wording left for the owner; dead-code cleanup; jsdom test), and stop the local server by its process id.

## Self-review notes
- Spec coverage: goals 1–6 map to Tasks 4–5; review fixes map to Tasks 3 (font, title), 2 and 5 (ordinal, focus, live region, polling, empty state), 4 (focus ring); copy decision 10 maps to Tasks 1–2.
- Types: `summaryLine`, `pickerLabels`, `ordinal`, `rushWindows` are defined in Task 2 and consumed unchanged in Task 5.
- Deliberately excluded (per spec): peer-band redesign, forecast reconciliation, dead-code cleanup, jsdom smoke test.
