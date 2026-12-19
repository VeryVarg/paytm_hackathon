# Design: Kirana Insights modern-SaaS refresh (approach A+)

**Status:** approach approved by the user ("A+ (Recommended)"), 20 Dec 2026. Demo: 21 Dec 2026.
**Sources:** `UI_Feedback_1a_joy-dashboards.md`, `UI_Feedback_1b_Design_Plugin.md`, and the superpowers code review (`UI_Feedback_2_Superpowers.md`).

## Intent and why
Make the phone UI look like a calm, modern SaaS product, and make every number on screen defensible, so the screen looks designed and survives a sharp-eyed CEO. The SaaS look comes from restraint (flat surfaces, one accent, neutral cards, tabular numbers, hairlines), not from new fonts or a new layout.

## Goals
1. One accent: Paytm navy. Cyan only for the logo and the rush-hour bars. No filled orange, blue or green boxes.
2. A flat summary card (no outer shadow, no cyan glow).
3. The first screen leads to the actions: a slim summary, then the first card in full above the fold at 375×812.
4. Numbers that agree: the average-payment card names its time window, and times use one style.
5. Quieter cards: fewer decorations per card; tone shown by a small dot plus a short word (so tone is no longer colour-only).
6. Type details: tabular figures, weight 600 (not 700), ₹ sign smaller than the digits and rendered in Inter, 13px minimum for small labels.
7. The small bugs the code review found (see "Review fixes").

## Non-goals
- No change to the confirmed card order (action, why, what we saw, Know more), the Hinglish rules, or the data contract.
- No new fonts, no serif, no icon library, no sidebar or tab bar, no collapsing of evidence.
- No change to the pipeline's logic, thresholds, or the peer and forecast calculations (listed as follow-ups).

## Anti-goals (a failure even if it "works")
- Breaking the 107-case fuzz test or the never-blank-screen behaviour.
- Text below 4.5:1 contrast or a target below 44px.
- A number on screen that is not computed from the data.

## Approaches considered
- **A+ (chosen):** restyle plus three small content fixes. Lowest risk; keeps the confirmed layout.
- **B:** A+ plus a new card structure (evidence behind "Why", sticky chips, new peer layout). More change to `app.js` the night before the demo; alters the confirmed card layout.
- **C:** full app-shell redesign (tab bar, dashboard grid). Rejected as too risky and unsuited to a phone column.

## Decisions (the builder follows these)
1. **Summary card:** solid navy with a gentle gradient inside navy shades only; no `box-shadow`; no cyan glow. Sales number large, ₹ sign about 60% size and lighter. Delta chip stays. Under it, one sentence built from data: sales up/down X% versus the previous week, plus, when a rush window exists, "your {window} rush carries N% of them". Omit any part whose data is missing.
2. **Sub-numbers:** one hairline-separated row of four (payments, average payment, customers, repeat rate) inside the summary card; values 17px/600, labels 13px.
3. **Insight card header:** replace the numbered circle and top stripe with an 8px tone dot and a short word ("Needs attention", "Good news", "For your info") on the left and the category tag on the right.
4. **Evidence box ("What we saw"):** neutral light fill with a hairline border; no tone colours.
5. **Impact pill:** directly under the action headline, neutral outline.
6. **Typography:** `font-variant-numeric: tabular-nums` on all numbers; weights 700 become 600; 12px labels become 13px.
7. **Know more:** keep the label; swap the chat-bubble icon for an info icon.
8. **Lower sections:** hourly and 28-day charts share one card with a hairline between; the peer card drops the "holding steady" line.
9. **Shop dropdown:** option text is the shop name only; where two shops share a name add the area, then the ID. Demo story tags removed.
10. **Copy:** the average-payment card names its window ("Over the last 28 days your average UPI payment was ₹50. At similar shops it was ₹120."); the chart caption uses the same "6–8 pm" style as the cards.

## Review fixes (from the superpowers code review; small, in scope)
- Add the ₹ glyph (U+20B9) to the bundled font (Inter latin-ext subset) so ₹ no longer falls back to a system font.
- Remove "Prototype" from the page `<title>`.
- Fix the percentile ordinal in the peer screen-reader label ("23th" etc.).
- Make the "Know more" focus ring visible (it is clipped by `overflow:hidden`).
- Return keyboard focus to the shop dropdown after a shop change, and announce the shop via a polite live region.
- Poll only the active dataset, pause polling when the tab is hidden, and slow it to 30 s.
- Replace developer-facing empty-state text with owner-friendly wording.

Deliberately **not** done now (owner or follow-up): the peer sentence's "N similar shops" wording (the user removed only the header line), dead-code cleanup, and a jsdom smoke test for `app.js`.

## Constraints
Single column 360–430px; `textContent` only; embedded fallback and silent refresh unchanged; Inter bundled; English UI only; Hinglish only inside Know more.

## Left to the builder
Exact spacing values, the info-icon path, and the wording of the one-line summary within the rules above.

## How we will know it worked
`node eval/ui-fuzz.mjs` passes; at 375px and 360px the first card is fully visible above the fold; measured styles show no summary-card shadow, no weight 700, tabular numbers on, and only navy, cyan and neutrals on screen; contrast and touch targets still pass; pipeline guardrails and eval pass after the one card-text change.

## Follow-ups
Finer peer bands (Bottom 25% / 10%); a forecast that reconciles with the latest week and the festival lift; a jsdom smoke test; dead-code cleanup.
