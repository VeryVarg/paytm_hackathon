# UI Feedback 2: superpowers review

**Produced with:** the superpowers plugin, skill `requesting-code-review`: a fresh, read-only reviewer subagent was given only the work product and the requirements (not this session's history), and told to grade against what a reasonable store owner would expect.
**What this is and is not:** superpowers has no UI/UX designer persona. This is an engineering review of the UI code with UX and accessibility behaviour checked from the code. For the visual and design-style critique see `UI_Feedback_1a_joy-dashboards.md` and `UI_Feedback_1b_Design_Plugin.md`.
**Reviewer's evidence limits:** it read every app file and ran `node eval/ui-fuzz.mjs` (107 passed, 0 failed). That test exercises `lib.js`, the dataset files and a grep for `innerHTML`; it never runs `app.js` or renders DOM. So section guards, focus behaviour and the refresh path were verified by reading, not by running. No browser or device was used.
**Verdict:** **Ready for tomorrow's demo: with fixes.** No critical issues; no crash or XSS risk.

---

## Strengths
- **Security:** all text enters the DOM via `textContent` (`app.js:42-47`); validation is per field, never throws, strips Devanagari and control characters (`lib.js:92-106`).
- **Robustness:** every section runs inside `guard()` (`app.js:83-91`), so one bad section shows a quiet placeholder. The data chain (fetched, last-good, embedded, empty state) behaves as specified; polling only runs on http(s); a bad refresh is ignored silently.
- **Recent UI changes were done cleanly:** no "Prototype", "Week to", size-band, footer or banner text remains in the rendered UI; the picker is a single `<select>`.
- **Good UX details:** open "Know more" cards and scroll position survive a refresh; unchanged data is skipped by fingerprint; closed panels are not focusable; charts have `role="img"` labels; reduced-motion is honoured; long names wrap.
- **Content rule held:** none of the 209 shipped cards has Hinglish in the headline, why-line or evidence (checked with a word list).

## Requirement check
| # | Requirement | Status | Evidence |
|---|---|---|---|
| 1 | Mobile-only, brand colours, Inter, logo header | Partly | Layout and colours met. The ₹ glyph is missing from the bundled font. `<title>` still says "Prototype". |
| 2 | Hinglish only in "Know more", Roman script | Met | Only in the Know more block, `lang="hi-Latn"`. |
| 3 | Card order | Met, one addition | An impact chip sits between "What we saw" and "Know more"; the spec does not list it. |
| 4 | Robust to any data | Met (by reading) | Fetch has no timeout; old-browser fallback is weak. |
| 5 | Recent owner UI changes | Partly | All listed removals hold. The peer sentence still says "…72% of 54 similar shops nearby" (`lib.js:228-235`). |
| 6 | Touch, readable, accessible | Partly | 44px targets, landmarks and labels fine. Focus handling and the "Know more" focus ring are broken. |

## Important (should fix)
1. **Focus is destroyed on every shop change and data refresh.** `renderScreen` replaces the whole screen (`app.js:597`), removing the select the user just used. Keyboard and screen-reader users land on `<body>` and nothing announces the change. *Fix:* re-focus `#store-select` after a change and add a polite live region ("Showing <shop>"), or keep the picker node and replace only what is below it.
2. **Polling is heavy for a budget phone on mobile data.** It fetches A, B and C every 5 s (about 380 KB, `no-store`), parses and stringifies even when unchanged, and never pauses when the tab is hidden. B and C are no longer reachable from the UI, yet `index.html:23-25` loads all three embedded datasets. *Fix:* poll only the active dataset, compare response text before parsing, pause on `document.hidden`, use 30–60 s, and load only dataset A's embedded script unless a `#d=` link asks otherwise.
3. **₹ is not in the bundled font.** U+20B9 is absent from `inter-latin-700-normal.woff2`, so every ₹, including the 34px hero number (`styles.css:153`), renders in a system fallback. *Fix:* add the Inter latin-ext subset with a `unicode-range`.
4. **Screen-reader ordinal bug:** `app.js:520` always appends "th" ("23th", "1th", "2th", "21th"); about 7–8 of 30 stores per dataset hit it. *Fix:* an ordinal helper, or "percentile 23".
5. **"Know more" focus ring is clipped** by `.samjhiye{overflow:hidden}` (`styles.css:201-207`). *Fix:* `.samjhiye-btn:focus-visible{outline-offset:-3px}`.
6. **`<title>` still reads "Kirana Insights · Prototype"** (`index.html:7`), visible in the laptop tab. *Fix:* drop "Prototype".
7. **Peer sentence still names a group size** (`lib.js:228-235`) and repeats "among similar shops" (`lib.js:238-240`). Confirm with the owner whether "N similar shops" should go everywhere.

## Minor (nice to have)
1. **Dead code left by the removals:** `sizeBandLabel`/`SIZE_BANDS`, `formatLongDate`, `dataThrough`, `asOf`, `storeCount`, `datasetName`, `parseDatasetText`, `KNOWN_IDS`, `availableIds`, the dataset-switching logic, `.select-wrap select:disabled`; internal names still say "Samjhiye".
2. **No `<h1>`;** the first heading is the `h2` store name. Add an sr-only `<h1>`.
3. **Duplicate announcements:** "Choose a shop" is the section label, a visible eyebrow and an sr-only label.
4. **The 28-day chart's `aria-label` says nothing about the data** (`app.js:455`).
5. **Fetch has no timeout:** one never-settling fetch leaves `state.polling` true and stops polling for good (`app.js:138-145`). Use `AbortController`.
6. **Old-browser floor of about Chrome 86:** `replaceChildren` and `color-mix`; the fatal-error fallback itself uses `replaceChildren` (`app.js:624`), so an old WebView would show "Loading…" forever.
7. **Empty-state wording is developer-facing** ("check that the data files are in place", `app.js:561`), and it can flash on http before the fetch completes.
8. **Text sizes:** chart labels render about 11px at 360px width; several 12px uppercase labels; the 15px select makes iOS Safari zoom on focus.
9. **Keyboard scrolling on a laptop (unverified):** the scroller is an inner `.screen`, so PageDown/Space may do nothing until clicked.
10. **KPI label wrap at 360px (estimate):** "Unique customers" probably wraps, misaligning values.

## Declined to judge (the reviewer's own list)
Dataset content and insight quality; tier-label vs percentile semantics (data issue); removal of the "Data through" date (owner's call); the demo story tags in the dropdown (a demo affordance); the 60-shop cap (never triggers on 30 stores); contrast of the cyan vs light-navy chart bars; real-device performance.

## Reviewer's recommendation
Fix Important 3, 4, 5, 6 before tomorrow (a few lines each), plus Important 1 (about 10 lines). Do Important 2 if the phone will be used on a network; confirm Important 7 with the owner. Then run once in a real browser at 360px and 430px and by keyboard, and add a small jsdom smoke test for `app.js`.

## What was done with this review
Items Important 1–6 and the empty-state wording are included in the approved refresh (`UI_Refresh_A-plus_Design.md`, "Review fixes"). Important 7, the dead-code cleanup, and the smoke test are deliberately left for later.
