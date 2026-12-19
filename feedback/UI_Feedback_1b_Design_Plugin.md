# UI Feedback 1b: Design plugin critique

**Produced with:** the Anthropic *Design* plugin, `design:design-critique` (framework: first impression, usability, hierarchy, consistency, accessibility).
**Why this exists:** when you asked for `joy-dashboards:joy-dashboards` it was not installed as a skill and not in your plugin catalog, so you chose the Design plugin instead. I then found your own local joy-dashboards plugin in the project folder; that review is `UI_Feedback_1a_joy-dashboards.md`. This doc is the Design plugin's independent view and is **not** joy-dashboards output.
**What was reviewed:** the live app at `app/index.html` after your latest UI edits (logo-only header, single shop dropdown, "Know more", no footer). Dataset A, shops A-0056 (Rao Kirana), A-0040 (Chopra Super Shop) and A-0001 (a shop with no insights).
**How:** rendered in the browser at 375×812 (phone) and the laptop pane, scrolled top to bottom, with measured text sizes, contrast and touch targets. Contrast on the white-on-gradient blue summary card could not be measured by script, so it was judged visually: it reads clearly.
**Stage:** near-final, for a CEO demo on 21 Dec 2026. Primary user: a kirana owner.

---

## Design Critique: Kirana Insights (mobile)

### Overall impression
A calm, trustworthy, clearly Paytm-branded screen. The big blue sales number and the numbered action cards tell an owner what to do within seconds. The biggest opportunity is **consistency of the numbers and tone**: a few figures on the same screen disagree or read harshly, and a sharp-eyed viewer will notice them before they notice the polish.

### First impression (2 seconds)
- **Eye goes first to:** the large white ₹ figure on the blue summary card. Correct: sales is the headline.
- **Emotional reaction:** confident and friendly. Plain words, no jargon.
- **Purpose clear?** Yes: "Your top insights this week" is the product.

### Usability
| Finding | Severity | Recommendation |
|---|---|---|
| **Two different average payments on one screen.** The KPI says average ticket ₹44 (last 7 days) while the first card on the same shop says "Your average UPI payment is ₹50". The card uses 28 days, but the text never says so. | 🔴 Critical for the demo | Say the window in the evidence ("over the last 28 days"), or compute both over the same period. An observant viewer will ask which is right. |
| **The shop dropdown leaks demo scaffolding and truncates.** The closed select reads "Rao Kirana · Adyar, Chennai (Low ave…". Story tags like "(Rush hours)" are demo labels an owner would never see, and the long text is cut. | 🟡 Moderate | Show only the shop name in the options and keep story tags out of the owner view (or move them to a demo-only mode). The shop header below already shows name and area. |
| **Peer card is blunt.** A huge "0%", "100% of 40 similar shops nearby earn more than you", and a "Bottom 50%" pill for someone at the very bottom. "Bottom 50%" understates the position, and the framing may discourage the person it should motivate. | 🟡 Moderate | Add finer bands (Bottom 10% / 25%) and lead with the one thing to do, for example "Most shops like yours earn more; here is the quickest gap to close". Keep the ladder, soften the headline. |
| **"Next 7 days" forecast contradicts the trend.** Most likely ₹12,414 against ₹15,761 last week (up 47.7%), and the low–high range does not contain last week. The festival card on the same page promises extra sales but the outlook never mentions it. | 🟡 Moderate | Add one line on what the baseline is ("average of your last 6 weeks") and include the festival lift, or widen the range so last week sits inside it. |
| **One long scroll (about 3,050px, nearly four phone screens).** The three insight cards alone are about 1,360px. There is no way to jump to the charts. | 🟡 Moderate | Fine for a demo; for real use, keep card 1 open and shorten cards 2–3, or add a tiny sticky section jump. |
| **Impact figure is easy to miss.** The most useful number ("About ₹3,600 extra expected") is a small pill under the evidence box, below the fold of each card. | 🟡 Moderate | Move the pill up beside the headline, or make it the first line of "Why this works". |
| **Chat-bubble icon on "Know more".** It suggests a conversation, but V1 has no chat. | 🟢 Minor | Use an info or book icon. |
| **Empty state is good.** "No new insights this week" with a tick and a promise is friendly and complete. | 🟢 Keep | None. |

### Visual hierarchy
- **What draws the eye first:** the ₹ headline on the blue card. Correct.
- **Reading flow:** logo → shop → sales → numbered insights (tag, action, why, evidence, know more) → hourly chart → 28-day chart → peer ladder → outlook. A sensible top-to-bottom story.
- **Emphasis:** action titles (20px bold navy) are right. The tinted "What we saw" box is as heavy as the headline, so each card runs about 450px tall. Lighten it (a thin border or no tint) to save roughly 60px per card and let the action lead.
- **Colour meaning:** orange, blue and green top stripes and evidence boxes convey attention, neutral and positive. That is colour-only: the pill text names the category ("TIMING"), not the tone.

### Consistency
| Element | Issue | Recommendation |
|---|---|---|
| Time format | Card says "6-8 pm", chart caption says "6 PM–8 PM", axis says "6 PM" | Pick one style ("6–8 pm") everywhere |
| Number precision | KPI shows exact values (₹28,524, ▼ 13.5%); cards round to the nearest 100 and whole percents | Fine, but add "about" consistently, or round the KPIs the same way |
| Window wording | Cards say "last 4 weeks" or "last 7 days" in different places without a visible pattern | Always name the window in the evidence line |
| Spacing, radius, type scale | Consistent: one card style, one radius family, a clear 12/14/15/20/34px scale | None |

### Accessibility
- **Colour contrast:** all measured text passes WCAG AA (4.5:1). The lowest were the green "Calendar" tag (4.77:1) and the "Choose a shop" label (4.95:1), both at 12px, so they pass with little margin. The pale lavender "Other hours" bars on the white card look low-contrast; I did not measure them and the legend carries the meaning.
- **Touch targets:** every button and select measured 44px or taller. Pass.
- **Text readability:** body text is 14–15px with a 1.4–1.5 line height. Good. But 12px is used for the eyebrows, category tags and chart tick labels (14 elements on one screen). For older eyes and budget phones, raise these to 13–14px.
- **Screen readers:** charts carry `role="img"` with descriptive labels, decorative icons are hidden, `lang` is set (Hinglish text is marked `hi-Latn`), and a header and main landmark exist. Good.
- **Motion:** reduced-motion is respected; a `focus-visible` style exists.

### What works well
- Action first, then why, then evidence, matching how an owner thinks.
- Plain English; no analyst jargon; Hinglish tucked behind "Know more".
- Clean Paytm branding and a calm palette. The logo-only header is confident.
- Charts state their takeaway in words ("Your busiest hours are 6 PM–8 PM, bringing about 39% of your UPI sales").
- Quiet shops get a graceful empty state instead of a blank.

### Priority recommendations
1. **Make every number on a screen agree (or say why not).** State the time window in each evidence line and fix the ₹44 vs ₹50 mismatch. This is the one issue most likely to be noticed in the demo.
2. **Tidy the shop dropdown for the demo.** Short option text, no truncated story tags in the owner view.
3. **Explain or soften the peer and outlook cards.** Add finer bands, a one-line baseline for the forecast, and the festival lift so the page tells one story.
4. **Then polish:** promote the ₹ impact pill, unify time formats, raise 12px text to 13–14px, swap the chat icon.

*Not covered:* real-device testing on a low-end Android phone, slow-network behaviour, and usability testing with actual kirana owners.
