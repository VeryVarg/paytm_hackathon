# PRD: Kirana Insights (working title)

An AI business analyst for kirana stores, built on UPI transaction data.

| | |
|---|---|
| **Status** | Draft v1, for review |
| **Date** | 20 Dec 2026 |
| **Demo** | 21 Dec 2026 (local prototype, shown on a laptop) |
| **Audience of the demo** | Paytm CEO |
| **Scope of this PRD** | V1 prototype, plus the path to production at ~13M stores |

---

## 1. TL;DR

Every kirana owner who takes UPI already generates the data needed to run their shop better, and nobody turns it into advice they can act on. We turn each store's UPI transactions into **three plain-English, actionable insights a week**, ranked by rupee impact, shown inside the merchant app.

V1 is a mobile-only web prototype that runs on pre-built synthetic data. It proves three things to the CEO:
1. The insights are specific and useful, not generic dashboards.
2. The same app produces different, correct stories on different data.
3. The economics work at 13M stores (SQL, templates, no per-store LLM cost, in-app delivery).

**The bet:** insight quality comes from deterministic analytics plus careful wording. A forecasting model or an LLM per store is not required to deliver it.

---

## 2. Problem

- Kirana owners see a payment list and a settlement total. They don't see *why* sales dropped, *when* their rush is, *which regulars stopped coming*, or *how they compare with similar shops nearby*.
- They have no analyst, and most won't read a dashboard. Advice must be short, in plain words, and say what to do.
- The aggregator already holds the data. The gap is the analysis, not the data.

**Why now:** UPI is the default payment mode at small shops, so a store's UPI history is a reasonable view of its business. Cheap SQL engines and LLMs make per-store analysis and plain-language explanation affordable.

**Known limits of the data** (these shape every claim we make):
- UPI shows only UPI sales. Cash is invisible, so we always say "UPI sales".
- There is no item-level data, so we never recommend specific products.
- Payer IDs are stable per payer, which makes repeat and lapse analysis valid.

---

## 3. Users

| User | Job to be done | What they need from us |
|---|---|---|
| **Kirana owner** (primary) | "Tell me what to do this week to earn more." | 3 short insights, each starting with an action |
| **Paytm leadership** (demo audience) | "Is this real, differentiated and cheap to run at our scale?" | A convincing demo, with clear scale economics |

Out of scope as users in V1: lenders, aggregator ops teams, consumers.

---

## 4. Goals and non-goals

### Goals (V1)
1. Deliver the **insight card experience** end to end on three synthetic datasets.
2. Generate every number from **deterministic SQL**, so every figure on a card is traceable.
3. Show different insight types from different datasets via a dropdown, live.
4. Never break on screen. Bad or missing data degrades gracefully.
5. Ship an evaluation harness that reports correctness before the demo.

### Non-goals (V1)
- No conversational agent (V2).
- No forecasting model such as LightGBM (V2, only if it beats the baseline on real data).
- No WhatsApp or other outbound channels. In-app only.
- No payment, credit, loan or lender features.
- No item-level or SKU recommendations.
- No Hindi script. English UI only, with Hinglish in Roman letters inside one expandable card.
- No real merchant data in the demo.

---

## 5. Success metrics

### Demo (21 Dec)
| Metric | Target |
|---|---|
| Datasets that load and render without error | 3 of 3 |
| Broken-file fuzz set survived (app never shows a blank or crashed screen) | 100% |
| Numbers on cards that match the pipeline output | 100% |
| Time to show three distinct stories | under 5 minutes |
| CEO questions answerable from the Q&A sheet (section 17) | all prepared ones |

### Pilot (after the demo, on real anonymised data)
| Metric | Target (to calibrate) |
|---|---|
| Owner rates insight "useful" | at least 70% |
| Owner rates insight "clear" | at least 80% |
| Card opened by owners | to be measured |
| Samjhiye card expanded | to be measured |
| Planted or known events detected (recall) | at least 80% |
| False alarms (precision) | at least 80% |

---

## 6. Product overview

```
UPI transactions ─► 1. Validate & clean ─► 2. Daily metrics per store
                                                │
     ┌──────────────────────────────────────────┼─────────────────────────┐
     ▼                                          ▼                         ▼
 3. Peer benchmarks                    4. Triggers (rules)        5. Baselines (SQL)
 (pincode × size band)                 19 rules, thresholds       seasonal medians +
                                                                  festival / month-start ratios
     └───────────────┬──────────────────────────┴─────────────────────────┘
                     ▼
        6. Ranker: ₹ impact × confidence × actionability, top 3, cooldowns
                     ▼
        7. Card builder: fills template slots (English) + Hinglish from brief
                     ▼
        8. Guardrails: numeric faithfulness, script checks, caps
                     ▼
        9. JSON per dataset ─► Mobile web app (dropdown: Dataset A / B / C)
```

Design principles:
- **Numbers by code, words by templates.** The LLM never computes a figure.
- **Action first.** Every card leads with what to do.
- **Cheapest tier that works.** SQL for everyone. A model tier only when real data proves it pays.
- **V2-ready.** Metrics and benchmark logic are clean functions with typed inputs and outputs, so a V2 agent can call them as tools.

---

## 7. The insight catalog (19 triggers)

Initial thresholds are starting points. We tune them on **dev stores only** and freeze them before touching holdout stores.

Priority: **P0** is built and shown for tomorrow. **P1** is built if time allows.

| ID | Family | Trigger (data condition) | Action the owner sees | Pri |
|---|---|---|---|---|
| T1 | Revenue | 7-day UPI sales vs median of the prior 4 weeks changes by 15% or more and by at least ₹2,000 | Weekly up or down, with the main driver | P0 |
| T2 | Revenue | 3 or more consecutive days more than 2 robust σ below the same-weekday baseline | Dip alert with the top cause | P0 |
| T3 | Revenue | Best day in 90 days | Reinforce what worked that day | P0 |
| T4 | Revenue | One weekday is 25% or more below the store's weekday average for 4 weeks | Fix the weak day | P1 |
| T5 | Timing | Top 2 hours hold 30% or more of daily sales, stable for 4 weeks | Be fully stocked at the rush | P0 |
| T6 | Timing | Open hours with under 30% of average hourly sales | Use quiet hours (restock, offers) | P1 |
| T7 | Timing | Morning or evening share is 10pp or more below the peer median | Timing gap vs similar shops | P1 |
| T8 | Customers | Repeat-customer rate below the peer 25th percentile | Loyalty nudge | P0 |
| T9 | Customers | At least 8 payers (or 3% of sales) with 3+ payments in the prior 60 days and none in the last 21 days | Message your lapsed regulars | P0 |
| T10 | Customers | New-payer share changes by 20% or more week on week | New-customer surge or drop | P1 |
| T11 | Customers | Top 10 payers account for over 30% of sales | Don't depend on a few customers | P1 |
| T12 | Ticket | Average ticket 15% or more below the peer median | Bundling or add-on idea | P1 |
| T13 | Ticket | Share of payments under ₹20 up 5pp or more over 3 weeks | Many tiny payments, suggest minimum bundles | P1 |
| T14 | Ticket | No ₹500+ stock-up payments in days 1–7 of the month, while peers have them | Prepare for month-start stock-up | P1 |
| T15 | Bank | Failure rate for one payer bank is at least 3× its norm, reason is bank-side | "Customers of Bank X see failed payments, not a problem at your shop" (**not showcased in the demo**) | P1 |
| T19 | Peers | Peer percentile band changes (top 10 / 25 / 50 / …) | "You moved to the top 25% nearby" | P0 |
| T20 | Peers | Own 4-week growth minus peer median growth is 10pp or more | Outperforming or lagging peers | P0 |
| T21 | Calendar | Festival in the next 14 days, last year's same window was 15% or more above that store's baseline | Prepare for the demand spike | P0 |
| T22 | Calendar | Days 1–7 have a historic uplift of 10% or more and the next window starts within 7 days | Month-start readiness | P1 |

Removed after review: T16 (offline device: a quiet stretch proves nothing, since customers can pay at the sticker), T17 (refund spike: no refunds in scope), T18 (identical-payment flag: unclear action, could read as an accusation).

### Eligibility, ranking and caps
- **Eligibility:** a store needs at least 8 weeks of history and at least 20 successful payments a week. Peer insights need a peer group of at least 30 stores, widened to city tier if smaller. T21 needs a prior-year window.
- **Peer group:** pincode × store size band.
- **Rank:** score = estimated monthly ₹ impact × confidence × actionability.
- **Show:** the top 3 per store per week, at most one per family.
- **Cooldown:** the same trigger does not repeat for 3 weeks unless its severity rose.
- **₹ impact** is a documented formula per trigger (for example T9 = lapsed payers' average weekly spend × 4.3). It is labelled "about" on cards.

---

## 8. Insight card specification

Each trigger has a template with typed slots. The card layout, top to bottom:

1. **Action** (headline, English). *Message your 42 lapsed regulars this week.*
2. **Why the action works** (English). *They already know your shop, and a reminder costs nothing.*
3. **The fact and its graph** (a one-line English headline, then one graph drawn from live data). *42 regular customers haven't paid in 3 weeks.* Below it: the sales-by-hour bars (T5), the next-7-days range (T21), your average payment against shops like yours (T12), an expandable list of the regulars to call (T9), or a pie of new against returning customers' payments (T10). There is no separate "What we saw" block.
4. **"Samjhiye"** (expandable). Hinglish in Roman script only, explaining the insight in plain words.

### The explainer brief
The brief is **a hidden instruction stored with each trigger template. Only the LLM reads it.** It tells the LLM how to write the Samjhiye text for that insight: what to define, the tone, what to avoid, the length limit, and Roman script only. Owners never see the brief, only the text generated from it.

| Stage | How Hinglish is produced |
|---|---|
| **Prototype** | Pre-generated for every demo card and shipped inside the data files, so nothing can fail on stage |
| **Production** | Generated live when the owner taps Samjhiye, then cached by trigger and value bucket. Cost scales with taps, not stores |

### Rules
- English only in the action, the why-it-works line and the evidence.
- Hinglish only inside Samjhiye, Roman script only, no Devanagari anywhere.
- No claim beyond the data: no product advice, no guesses about why a customer left, no accusing language.
- Every number in any card text must match the structured data behind it.
- If Samjhiye text is missing or fails a check, the expandable card is hidden. The rest of the card still shows.

---

## 9. Data specification

Datasets are designed **backwards from outcomes**. For each insight bundle, we asked what data must exist and what events must be planted for the insight to be provable.

| Dataset | Outcome bundle | Triggers | Must contain |
|---|---|---|---|
| **A: Sales and timing** | Revenue shifts, rush hours, weak days, ticket size | T1–T7, T12–T14 | Hourly timestamps, planted dips, weak weekdays, rush-hour patterns |
| **B: Customers** | Repeat behaviour, lapsed regulars, new-customer waves, concentration | T8–T11 | Stable payer IDs with visit cycles and planted lapse events |
| **C: Peers and calendar** | Peer percentile, growth vs peers, festival and month-start prep, bank-side failures | T15, T19–T22 | At least 30 stores per peer group, a prior-year festival window, issuer-bank failure windows |

Shared realism rules:
- **Stable payer IDs.** A payer never changes handle. There are no shared family handles.
- **No refunds, no retries, no test transactions.**
- Failures exist only as a status with a reason (for example bank-side), used for T15.
- Seasonality: weekday effect, hour-of-day shape, month-start salary effect, festival effect.
- Calibration: the NPCI monthly UPI series for growth and seasonality shape. Public card or payments datasets (for example PersonaLedger, DABstep) only for ticket-size and hour-of-day shapes, if their columns are verified. No public dataset has store-level UPI with payer repeat behaviour, so the store world is generated.

### Schema (draft)

`merchants`: merchant_id, name (synthetic), pincode, city_tier, size_band, onboarded_on
`transactions`: txn_id, merchant_id, ts, amount_inr, payer_id (hashed), payer_bank, status (SUCCESS or FAILED), failure_reason (nullable)
`planted_events` (ground truth, never shown in the app): merchant_id, event_type, trigger_id, start, end, parameters

### Size and time window (indicative, adjustable)
- History from mid-Nov 2025 to 20 Dec 2026, about 13 months. This gives one prior-year festival window for T21.
- As-of date: **21 Dec 2026**. The festival window is **Christmas (25 Dec) and New Year**, with the effect strength a parameter of the synthetic world. Real kirana impact will vary by region, which is why it is a parameter.
- Approximate stores: A about 400, B about 400, C about 1,500 (so every peer group has 30 or more stores).
- Each dataset has **dev stores and holdout stores** generated from different seeds. Thresholds are frozen before holdout scoring.

### App data (output of the pipeline)
One JSON file per dataset. Each store contains: id and display fields, KPI summary, chart series (sales by hour, last 7 and 28 days), peer percentile and group size, an expected-next-week range from the SQL baseline, and up to 3 insight cards with all card fields and the pre-generated Hinglish text. Ground-truth events are not included.

---

## 10. UI specification (prototype)

### Platform
- Web app, **mobile only**. Fluid from 360 px and capped at **430 px** wide. On a desktop browser the app shows as a centred phone-width column. There are no desktop breakpoints.
- Runs locally on the presenter's laptop. It opens with a double-click, with the datasets embedded. Optionally, a launcher script serves the files so edited data refreshes within seconds (**P1**).

### Brand
- Colours: Paytm Blue `#172B75` and Paytm Light Blue `#00BCF1`, taken from brandcolorcode.com, which marks its CMYK and Pantone values as approximate. Neutrals and up/down colours are our own, used sparingly.
- Type: **Inter**, bundled with the app so it works offline.
- Logo: the Paytm logo image supplied for this demo, in the header.
- A small, visible **"Prototype · synthetic data"** label.
- The prototype is for a private demo. It stays local and is not published to a public link.

### Screens
1. **Home:** header with logo, dataset dropdown (Dataset A / B / C) and store picker (3 featured stores per dataset, one for each story). KPI strip with this week's UPI sales vs last week. Top 3 insight cards. Sales-by-hour chart. Peer percentile and expected-next-week range.
2. **Card expanded:** the Samjhiye card opens in place.
3. **Empty state:** "No new insights this week".
4. **Notice state:** a small banner if the app fell back to the last good data.

### Robustness requirements
- Every field is type-checked. An invalid card is skipped and the others still render.
- Missing, NaN, negative or huge numbers show a dash or are clamped.
- All text is rendered as plain text and truncated if too long. Nothing in the data can inject HTML.
- A last-known-good copy sits in memory, backed by the embedded copy. The page never goes blank.
- Missing Hinglish hides the Samjhiye card only.
- A fuzz set of broken files is part of the test suite (section 12).

---

## 11. Cost and scale (13M stores)

Treat figures as estimates, not benchmarks. "13M" is the commonly cited kirana count and should be validated.

| Decision | Choice | Reason |
|---|---|---|
| Analytics | SQL baselines, one global weekly batch | Lowest cost, fully explainable |
| Forecast model | **Not in V1.** LightGBM is a V2 option if it beats the SQL baseline on real data | Training on synthetic data would only learn our generator |
| Hosted decision model (Jev AI) | **Rejected** | It is a text decision model, not a forecaster. It is hosted by a third party with no self-hosting option and is limited to 1,000 requests a minute, so a 13M-store run would take about 9 days. Token cost at an assumed 500 tokens per store is roughly $1,800–3,900 per weekly run. Sending merchant data to an outside API is also a privacy issue |
| Hinglish | Live on tap with caching (production), pre-generated (prototype) | Cost scales with taps, not stores |
| Delivery | In-app only | Near-zero marginal cost. WhatsApp at this scale would be a large recurring cost |
| Compute | SQL over daily metrics, weekly scoring | Order of tens to low hundreds of dollars per weekly run (unvalidated) |

The V1 pipeline also records the baseline's forecast error (WAPE). That number is the bar any V2 model has to beat.

---

## 12. Evaluation plan

| Layer | Question | Method | Pass bar |
|---|---|---|---|
| **Metrics** | Are computed figures right? | Compare with an independent SQL calculation | 100% match |
| **Golden set: triggers** | Does each trigger fire when it should and not when it shouldn't? | Planted events with known answers, plus negative-control stores where nothing should fire | Precision and recall at least 0.8 on dev, within 10 points on holdout |
| **Golden set: ranker** | Is the most important planted insight in the top 3? | Compare ranker output with the planted ground truth | At least 90% |
| **Guardrails** | Is it safe to show? | Automatic checks on every card | Critical checks 100% |
| **Insight quality** | Is it useful and clear? | Human rubric on a sample: correct, relevant, actionable, clear, right tone | Prototype: you and 2 colleagues rate 30 cards. Pilot: owners and field staff |
| **App robustness** | Does the screen survive bad data? | Fuzz set: empty file, wrong types, missing fields, huge values, HTML in text, 1 store, 10,000 stores | Zero crashes or blank screens |

Guardrail checks: numeric faithfulness (every number in text matches the data), no Devanagari characters, no Hinglish in the action, why-it-works or evidence text, no payer identity in any text the model writes (the T9 call list is data drawn separately, never model text), peer groups of at least 30, no product claims, tone and length limits, and the 3-a-week cap and cooldowns.

Evaluations run automatically after every pipeline change, and a drop in any bar fails the run.

---

## 13. Privacy and compliance

- Payer IDs are hashed. The lapsed-regulars card (T9) lists up to 10 of the owner's own lapsed regulars by that hashed ID, with what each used to spend a month and how many days since their last payment, so the owner knows who to call. In the demo these are synthetic IDs. In production the owner would see the customer's own UPI handle or phone, which needs the consent design below. Every other card shows only counts and aggregates. The IDs are never sent to the text model.
- Peer comparisons use groups of at least 30 stores and never name other stores.
- The demo uses **synthetic data only**. If a real anonymised sample is arranged for the final check, it is run **locally only** and never placed in anything that is hosted or shared.
- Production needs a consent and purpose-limitation design under India's DPDP Act. That work is outside V1 and is flagged for the pilot.

---

## 14. Delivery plan

Demo is tomorrow, so scope has a hard cut line.

| Phase | Work | Priority |
|---|---|---|
| **0** | PRD sign-off, answers to open questions | Tonight |
| **1** | Synthetic world and datasets A, B, C with planted events and holdouts | P0 |
| **2** | SQL metrics, 9 P0 triggers (T1, T2, T3, T5, T8, T9, T19, T20, T21), ranker, card builder, pre-generated Hinglish | P0 |
| **3** | Mobile web app: Paytm look, dropdown for 3 datasets, store picker, robust rendering | P0 |
| **4** | Golden-set checks, guardrails, fuzz tests, demo rehearsal | P0 |
| **5** | Remaining 10 P1 triggers, local launcher with file refresh, fuller evaluation reporting | P1 |

**Cut rule:** if time runs short, drop P1 items and never drop the robustness and guardrail work. A smaller trigger set with correct numbers beats a larger one that is wrong or that crashes on stage.

An honest note: the full scope above is aggressive for one night. The P0 set is what I'd commit to for tomorrow.

---

## 15. Risks

| Risk | Impact | Mitigation |
|---|---|---|
| CEO asks "is this real data?" | Credibility | Say plainly that it is synthetic, calibrated to public UPI statistics, with a real anonymised check planned. The label stays visible |
| Synthetic data makes the system look better than it will on real data | Overconfidence | Holdouts, negative controls and a real-data check before any claim |
| UPI-only view misses cash | Insights understate or mislead | Always say "UPI sales"; no cash claims |
| No item-level data | Weak product advice | Advice limited to timing, customers, ticket size, peers, calendar |
| Festival effect differs by region | T21 wrong in some places | Per-store last-year uplift, not a national assumption |
| Wrong or alarming wording | Trust loss | Templates, tone rules, guardrails |
| Peer groups too small | Noisy or identifying benchmarks | Minimum 30, fall back to a wider group |
| Demo-day failure | Embarrassment | Embedded data, fallbacks, fuzz-tested UI, a rehearsal |
| Brand use | Perception | Private, local use, with a "Prototype" label |

---

## 16. V2 and beyond

1. **Conversational agent.** Metrics and benchmark functions become its tools, scoped to the logged-in merchant.
2. **Forecast tier.** A global LightGBM, adopted only if it beats the SQL baseline on real data by a meaningful margin.
3. **Live Hinglish on tap** with caching and the same guardrails.
4. **Real-data validation** with owner ratings, then a pilot.
5. **More languages** beyond English and Roman-script Hinglish.

---

## 17. Demo script (about 5 minutes)

1. **Frame (30 sec).** "Every kirana owner already generates the data. Nobody turns it into advice."
2. **Dataset A.** Open a store with a dip. Show the action first, then the evidence. Expand Samjhiye. Point at rush hours.
3. **Switch to Dataset B** via the dropdown. Show the lapsed-regulars story.
4. **Switch to Dataset C.** Show peer percentile and festival prep for the Christmas and New Year week.
5. **Scale (60 sec).** SQL tier, template-driven, in-app delivery, no per-store LLM or forecasting cost.

### Prepared answers
- *Is this real data?* Synthetic, calibrated to public UPI statistics. A real anonymised check is planned.
- *How does it scale to millions of stores?* A weekly SQL batch, and Hinglish generated only when someone taps.
- *Why not a forecasting model?* A SQL baseline meets V1's needs, and a model gets added only if real data shows it pays.
- *What about cash sales?* We say "UPI sales" and don't pretend otherwise.
- *Privacy?* Hashed payer IDs, no individual customer shown, peer groups of 30 or more.

---

## 18. Decisions log

| Decision | Source |
|---|---|
| Audience is the kirana owner; the CEO is the demo audience | User |
| In-app delivery only, no WhatsApp | User |
| English UI. Hinglish only inside an expandable card, Roman script only | User |
| No conversational agent in V1 | User |
| SQL baseline for everyone; no LightGBM in V1 | User, after review |
| Jev AI rejected | Research |
| Datasets built backwards from outcomes | User |
| No refunds, retries, test transactions, handle changes or shared handles | User |
| Payment-health insights removed from the demo; T16, T17, T18 dropped | User, after review |
| Card order: action, why it works, the fact with its graph, Samjhiye ("What we saw" block removed) | User |
| Dropdown switches between three dataset pages | User |
| Inter font; Paytm colours from brandcolorcode.com | User |
| Local prototype on a laptop, no shared hosted file | User |
| Pre-generated Hinglish for the prototype; live on tap for production | User |

## 19. Open questions

1. Is a laptop with Chrome the demo device, and at what screen size?
2. Is a ~13-month history acceptable, with one prior-year festival window?
3. Should the Christmas and New Year week be the festival for T21, given regional variation?
4. Are synthetic store names fine (for example "Sharma General Store")?
5. Is the optional file-refresh mode (P1) still wanted now that the dropdown exists?
6. Who reviews the sample cards for quality before the demo?
