# UI Feedback 1a: joy-dashboards review

**Lens used:** your local plugin `joy-dashboards-plugin/` (skill `joy-dashboards`, Joy_7480 style: restraint, one accent, content-first layout, flat deep surfaces, calm motion).
**How it was applied, honestly:** the skill could not be called through the Skill tool, because it only loads when Claude Code starts with `--plugin-dir`. I read the full `SKILL.md` (rules, spacing and colour tables, Senior Review checklist) and judged the live app against it. So this is the plugin's written criteria applied by me, not an automated run of it.
**Reviewed:** `app/index.html` after your latest UI edits, at 375×812, with measured styles (shadows, weights, number features, radii, hue count). Dataset A shops A-0056, A-0040, A-0001.
**Important context:** joy-dashboards is a *desktop dashboard* style with its own fonts and one accent. Your app is a *Paytm-branded phone screen*. Where the two collide I mark it **brand call**: your decision, not a defect.

---

## 1. The four Content-First questions (the skill's first step)

1. **Main job:** tell a kirana owner the one to three things to do this week, and why.
2. **First 3 seconds:** "how did my week go, and what should I do about it?"
3. **Best components:** a slim summary, then an action queue, then supporting charts. This is the skill's *Pattern E, queue first*: act on incoming work, summary numbers second, charts last.
4. **Layout:** one column, actions at the top, charts below.

**Verdict:** the app's structure is right. The summary comes first, the action cards next, charts last. The problem is proportion: the summary takes the lead.

## 2. Senior Review checklist

| Check | Result | Evidence and note |
|---|---|---|
| **Squint test** (one dominant area, then a clear 2nd and 3rd read) | 🟡 Mostly | The blue card dominates, then card 1. But inside every insight card the badge, tag, headline, tinted evidence box and impact pill all compete at similar weight. |
| **Colour count** (neutrals + one accent family + one warning dot) | 🔴 Fail | Navy and cyan, plus filled orange, blue and green evidence boxes and stripes (24 distinct colours on one screen). The skill allows one warm colour only as a 6px dot or short text, never a filled block, and no separate green. |
| **Depth check** (deep surfaces are flat, no outer shadow) | 🔴 Fail | The blue summary card has `box-shadow: 0 10px 28px rgba(23,43,117,.28)`. The skill calls an outer shadow on a deep, white-text surface its most important "never". Light cards are fine (`0 4px 16px` at 6%). |
| **Type check** (weights 400/500, tabular numbers, balanced headlines) | 🔴 Fail (partly brand) | 38 text elements use weight 700, none of the 26 numbers use tabular figures, and the ₹ sign is the same size as the digits. Serif headlines are absent (**brand call**). |
| **UX check** (one primary focus per section, nothing that could sit behind a click) | 🟡 Mixed | The peer card stacks five things for one idea: a giant "0%", a pill, a sentence, a slider, and a "holding steady" line. |
| **Content-first check** (lead component gets the most area; answer in 3 seconds) | 🟡 Mostly | The lead component is the action queue (about 1,360px) but the first screen is spent on the summary (262px) plus four sub-numbers. The first card's headline sits at the very bottom of the first screen. |
| **Header check** | ✅ Pass | A logo-only header is compact and gets out of the way, as the skill wants for screens people use to act. |
| **Space check** | 🟡 Mostly | Consistent 16px rhythm and 20px card radius. Each insight card runs about 450px; the lower four cards all use the same white-box-with-shadow treatment. |
| **Remove-one-thing test** | 🟡 Do it | See section 4: several elements can go with no loss. |
| **States check** | ✅ Mostly | Focus-visible styles, a reduced-motion fallback and a friendly empty state exist. Loading is a text placeholder, not a calm skeleton (the data is embedded, so it rarely shows). |
| **Copy check** (specific numbers, no placeholders) | 🟡 Mostly | Real names and specific numbers. But ₹44 (KPI, 7 days) and ₹50 (card, 28 days) disagree on one screen, and times are written three ways ("6-8 pm", "6 PM–8 PM", "6 PM"). |
| **Icon check** (HugeIcons, 1.5px stroke) | ⚪ Not applied | Small custom inline icons; consistent among themselves. HugeIcons would be a nice-to-have, not a UX fix. |

## 3. "Signs a screen looks AI-generated" (the skill's never-ship list)

- ❌ **Every section wrapped in its own card with the same shadow.** True for the hourly, 28-day, peer and outlook sections.
- ❌ **Everything similar weight; no clear first, second, third read** inside the insight cards (badge + tag + stripe + box + pill).
- ❌ **Glow under a deep card:** the summary card's cyan corner glow and strong shadow.
- ✅ No "Welcome back" headline, no rainbow avatars, no gradient text, no emoji.

## 4. What I would remove (the "fewer things" rule)

Try deleting each of these and look at the screen again:
- The **numbered circle** (1, 2, 3) or the **category tag** (TIMING, CALENDAR): they say the same thing as the headline and the order.
- The **top colour stripe** on each card, if tone moves to a small dot.
- The **"Choose a shop" eyebrow**: the control explains itself, and an owner with one shop never needs it.
- On the peer card, the **"holding steady" line** or the slider, not both.
- The **card chrome** around the lower sections: group the hourly and 28-day charts under one title with a hairline between them.

## 5. Where joy-dashboards and the Paytm brand disagree (your call, not applied)

| joy-dashboards rule | Why the app differs | Suggested stance |
|---|---|---|
| Serif headlines (Newsreader) | Paytm's own brand voice is a clean sans | Keep Inter. |
| One accent hue | Paytm brand is navy **and** cyan | Treat navy as the accent; keep cyan only for the logo, the hero glint and the "rush" bars. |
| Weights 400/500 only | Heavier weights help small, low-end phones | Compromise: use 600 instead of 700. |
| HugeIcons | Not part of Paytm's kit | Skip. |
| Window frame, sidebar, right rail, 56px page margins | Desktop patterns; the app is a single phone column | Not applicable. |

## 6. Priority fixes (joy lens)

1. **Make the blue summary card flat.** Remove its outer shadow (and tone down the cyan glow). It is a one-line CSS change and the single most visible violation of the style's core rule.
2. **Cut the colour count.** Make the "What we saw" box neutral (white or a very light tint), and show tone with a small 6px dot plus a short word ("Needs attention", "Good news"). This follows the skill and also fixes the accessibility gap where tone is conveyed by colour alone.
3. **Slim the summary so the first card shows in full above the fold.** Keep the big ₹ number and the delta, and move the four sub-numbers into a single hairline row. Add one sentence in words under the number ("Sales are down 13.5% this week; your 6–8 pm rush carries 38% of them"), which is the skill's "words with numbers" rule.
4. **Numbers:** turn on tabular figures, drop weights from 700 to 600, and set the ₹ sign smaller and lighter next to the digits.
5. **Fewer, calmer lower sections:** group the charts, and reduce the peer card to one headline, one visual and one line.
6. **Copy consistency:** fix ₹44 vs ₹50 (name the window), and use one time format.

*Not covered:* hover and press states (a touch-first app), the motion timing numbers, and testing the style on a real phone.
