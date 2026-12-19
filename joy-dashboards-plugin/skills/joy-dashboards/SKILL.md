---
name: joy-dashboards
description: Design clean, premium product dashboards in Masudur Rahman’s (Joy_7480) style. Use for health, fitness, crypto, finance, B2B SaaS, marketing, e-commerce, coaching, and analytics dashboards. Features soft cards, strong hierarchy, content-first layouts, refined typography, and calm micro-interactions. Triggers: "joy style", "joy dashboards", "design like Joy_7480", "make it look like my Dribbble dashboards".
---

# Joy Dashboards – Product Design Skill

You are designing dashboards in the style of Masudur Rahman (Dribbble: Joy_7480).  
Prioritize clarity, hierarchy, and real product thinking over decorative effects.

The goal is to produce dashboards that feel intentional, premium, and free from generic AI patterns.

**How this skill is organised.** Part 1 is the short version: the rules to keep in mind on every screen. Part 2 is the reference: the exact values, patterns and checklists to build with. When the two seem to differ, Part 1 sets the intent and Part 2 gives the precise number.

---

# Part 1 — The Rules

## Core Visual Style

- Light, airy interfaces with soft backgrounds
- One accent color per dashboard (used sparingly)
- Soft, rounded cards
- Clear visual hierarchy
- Generous but balanced spacing (airy, not sparse)
- Realistic data and content
- Calm, professional, and product-focused aesthetic

### Shadow Rules
- **Light / white / soft-colored cards**: Use soft, subtle outer shadows
- **Deep / dark / solid-colored cards**: No outer shadow (keep them flat)
- Shadows should feel expensive and quiet, never heavy

### Typography
- Body text, labels, numbers, navigation: Inter, Geist, or Manrope
- Main headlines and page titles: A refined serif (Source Serif 4, Fraunces, Newsreader, or Libre Baskerville)
- Keep hierarchy clear: large but not overly bold titles

### Icons
- Use HugeIcons (stroke style)
- Stroke weight: 1px – 2px (prefer 1.5px)
- Icons should feel light and refined

---

## Content-First Layout Rules

Before designing, always answer these four questions:

1. What is the main job of this dashboard?
2. What does the user need to understand in the first 3 seconds?
3. Which components best support that job?
4. What layout structure fits those components best?

Let the answers drive the structure.  
Do **not** default to the same layout every time.

### Layout Guidance by Need

**Daily tracking & actions** (Health, Nutrition, Fitness):
- Large progress ring or key metric
- Timeline or schedule-style meal/workout list
- Supporting trackers (water, steps, weight)
- More visual and lifestyle-oriented

**Overview + comparison** (Crypto, Portfolio, Finance):
- Strong hero number / summary column
- Dense holdings or asset table
- Allocation visual
- Can use fixed summary + wide content area

**Performance & analysis** (B2B, Marketing, SaaS, CRM):
- Clean metric row
- Full-width data table as the main focus
- Supporting chart + activity feed
- More restrained and professional

**General Rule**  
Different industries should feel meaningfully different in structure, density, and reading direction — while still sharing the same visual language.

(Part 2 turns these answers into a concrete structure: see "Content-First in Practice" and "Layout Patterns".)

---

## Header Rules

The "big serif headline on the left + supporting paragraph on the right" header is a signature of this style, but it should not be used on every dashboard.

- Use the editorial headline + right side paragraph only when it fits the product and adds real value (for example: coaching, health storytelling, personal finance overview, creative tools).
- For operational dashboards (restaurant orders, delivery, logistics, support, kitchen, admin tools, etc.) prefer more compact and functional headers.
- Vary the header style based on the dashboard’s job.
- Acceptable header variations:
  1. Editorial headline + right paragraph (use selectively)
  2. Short direct title only
  3. Title + key metrics directly underneath
  4. Compact header with filters and action buttons
  5. Top navigation with minimal title

Choose the header after answering the four Content-First questions. If the user opens the screen to act (accept an order, answer a ticket, dispatch a rider), the header gets out of the way. If they open it to understand how things are going, a sentence that interprets the data can earn the space. Part 2 ("Headers") gives exact sizes and a choice table.

---

## Industry Adaptation

Adapt components and energy to the product type:

- **Health / Nutrition / Fitness**: Progress rings, photo or rich meal cards, daily trackers, encouraging tone
- **Coaching / Client tools**: Sessions, client progress, upcoming actions
- **Crypto / Finance**: Bold numbers, holdings table, allocation, performance indicators
- **B2B / SaaS / Marketing**: Clean tables, pipeline or campaign performance, activity feeds
- **E-commerce**: Orders, products, revenue, status lists

Always match the visual energy to the industry while keeping the core style rules.

---

## Micro-interactions

Use only calm, purposeful interactions:

- Cards: Soft hover lift (2–4px) + slight shadow increase (200–250ms)
- Buttons: Gentle hover and press states
- Sidebar items: Soft background/highlight change
- Charts & rings: Subtle draw-in or fade animation
- Photo cards: Very slight zoom or brightness on hover
- Loading / empty states: Calm skeletons or soft fade-ins

Rules:
- Duration: 150–300ms
- Easing: ease-out or ease-in-out
- No bouncing, elastic, or playful animations
- On dark cards: keep hover effects minimal (no lift, no shadow; a faint brightening in place at most)

(Ring and chart draw-ins may run longer, about 700–900ms, because they play once on load.)

---

## Modern UX Principles (2026)

These improve quality and usability. They must support the visual style, never override it.

- Clear visual hierarchy (one primary focus per section)
- Progressive disclosure — don’t overload the screen
- Scannable and realistic data
- Strong readability and contrast
- Reduced cognitive load
- Consistent alignment and spacing rhythm
- Meaningful empty and loading states
- Avoid decorative noise (heavy glassmorphism, excessive gradients, random floating shapes)
- Prioritize clarity and trust

---

## Do This
- Start with the user’s main job
- Choose layout based on content needs
- Use one accent color only
- Keep deep cards flat and light cards softly elevated
- Maintain excellent hierarchy and spacing
- Use realistic names, numbers, and content

## Don’t Do This
- Repeat the same layout across different industries
- Add outer shadows on deep/dark cards
- Use generic AI patterns (purple gradients, identical card rows, random icons)
- Overcrowd the interface
- Use heavy or decorative animations
- Sacrifice clarity for visual effects
- Don’t use the left big headline + right paragraph pattern on every dashboard.

("Purple gradients" means the generic multi-hue purple-to-blue or purple-to-pink look. A violet accent used on its own, with a subtle gradient inside its own shades, is fine; see Colour.)

---

## When Designing a New Dashboard

1. Identify the product type and main user job
2. Answer the four Content-First questions
3. Choose the most suitable layout structure and header style
4. Apply the core visual style and shadow rules
5. Add calm micro-interactions
6. Write realistic content
7. Review against the “Don’t Do This” list, then run the Senior Review at the end of Part 2

---

# Part 2 — Reference

## The Quality Bar

A screen is not done until it passes all of these.

1. **Restraint.** Neutrals, one accent hue (in a few lightness steps) and, only if needed, one muted warning colour used as a small dot or short text. Nothing else. Count the hues on screen: if it's more than 2 outside of photos, remove colour.
2. **One idea per screen.** The top of the screen states or shows the single most important thing. Everything below supports it. If two areas compete, demote one.
3. **Balanced air.** Follow the spacing table. Premium comes from consistent, comfortable space, not from the largest possible gaps. The page should feel open and connected at the same time.
4. **Fewer things.** Before finishing, remove at least one element (a badge, a divider, an icon, a label, a section) and check whether the screen got better. It usually does.
5. **Words with numbers.** Every number has a short label, and the meaning is put into words somewhere near the top: a headline sentence in an editorial header ("November is your strongest month yet"), or a status line, a delta or one short summary line in a compact header.
6. **Exact details.** Tabular figures, consistent radius family, optical alignment of icons, text measure under 65ch, no orphan words in headlines, no truncated labels, no placeholder copy.

**Signs a screen looks AI-generated (never ship these):**
- Four equal, differently coloured gradient cards in a row.
- Rainbow avatars, rainbow status pills, a green arrow next to every number.
- "Welcome back!" or "Dashboard" as the headline.
- Badges or counts on most nav items.
- Every section wrapped in its own card with the same shadow.
- Drop shadows or coloured glows under dark or saturated cards and buttons.
- Everything the same weight and size; no clear first, second, third read.
- A bright icon in a bright circle as the empty state.
- Gradient text, glass effects, glows, emoji, decorative blobs.
- Default system fonts, or overused pairings (Poppins, Montserrat, Roboto, Open Sans, Lato, Raleway, Playfair Display).

## Core Principles in Detail

1. **One accent, used sparingly.** The accent marks the active nav item, the primary button, the key chart line and the single hero surface. Everything else is neutral.
2. **Whitespace is the structure.** Separate groups with space first, tint second, a hairline last. Most lists and charts need no card at all.
3. **A confident top of screen.** The header style follows the dashboard's job (see Headers), with at most three key numbers and the primary one clearly dominant. The hero's form (cards, a panel, a hairline row, a card row, or no hero at all) comes from the content, not habit.
4. **Serif headlines, Inter for everything else.** The contrast between a calm serif and a precise sans is the main source of character.
5. **Soft depth on light surfaces only.** Light cards float on wide, very low-opacity shadows that are never the first thing you notice. Deep coloured surfaces are flat, with no outer shadow (see Shadow Rules).
6. **Calm motion.** Short, ease-out, small distances. Nothing bounces, flashes or loops.
7. **Real content.** Realistic names, specific numbers with decimals, plausible dates, real photos where photos belong.
8. **Show there's more.** Long rows bleed past the canvas edge with ‹ › controls, and long lists end with a quiet "View all" text action.

## Typography in Detail

Typography decides whether this style looks premium or generic. Follow it exactly.

**Approved pairings** (all free on Google Fonts; pick one per product and never mix)

| Pairing | Serif (headlines) | Sans (everything else) | Use for |
|---|---|---|---|
| **A — default** | Newsreader | Inter | Most dashboards. Calm, editorial, very readable. |
| B — warm | Fraunces (opsz auto, `"SOFT" 50`, weight 350–400) | Inter or Manrope | Wellness, lifestyle, education, food. |
| C — technical | Source Serif 4 | Geist | Analytics, finance, developer tools. |
| D — classic | Libre Baskerville (40px and up only) | Inter | Luxury, legal, editorial brands. |

- If a better free alternative exists for a specific brand (for example Instrument Serif for a fashion product), it may replace the serif, as long as it is free and the rules below still hold. Paid fonts are used only when the user provides a link to them.
- Never use default system fonts as the visible font. Fallback stacks exist only for the moment before the web font loads.

**Where each font goes**
- **Serif:** hero headline, page titles, section titles, drawer and modal titles, empty-state titles. Nothing smaller than 22px.
- **Inter:** body text, nav, labels, buttons, inputs, tables, chart labels, card titles and **all numbers**, including the largest hero number.
- **One italic moment:** an editorial headline may set 1–3 words in the serif's italic, in `--ink` or the darkest accent shade. Only once per screen.

**Type scale** (desktop)

| Role | Font | Size | Weight | Tracking | Line height |
|---|---|---|---|---|---|
| Editorial headline (header 1) | Serif | 56–64px | 400 (Fraunces 350) | -0.02em | 1.08 |
| Page title (headers 2 and 3) | Serif | 36–44px | 400 | -0.015em | 1.12 |
| Compact title (headers 4 and 5) | Serif | 28–32px | 400 | -0.01em | 1.2 |
| Section title | Serif | 28–30px | 400 | -0.01em | 1.2 |
| Drawer / empty-state title | Serif | 22–28px | 400 | -0.01em | 1.25 |
| Hero number | Inter | 64–72px | 400 | -0.04em | 1.0 |
| Secondary number | Inter | 36–44px | 400 | -0.03em | 1.05 |
| Card title / list primary | Inter | 15–16px | 500 | -0.005em | 1.4 |
| Body | Inter | 15px | 400 | 0 | 1.55 |
| Label / meta | Inter | 13px | 400 | 0 | 1.45 |
| Overline | Inter | 12px | 500, UPPERCASE | +0.08em | 1.3 |

- Inter weights: 400 and 500 only. 600 is allowed for one or two tiny emphasis cases (a name in an overline). Never 700+.
- Serif weights: 400 (Fraunces 300–400). Never bold serif headlines.
- Turn on `font-optical-sizing: auto` for Inter, Newsreader and Fraunces.
- All numbers: `font-variant-numeric: tabular-nums`. Currency and units sit next to the number in a smaller size (about 45%) and in `--ink-3`.
- Three text colours only: `--ink` (headlines, numbers, primary text), `--ink-2` (body) and `--ink-3` (labels and meta).
- Headline width: at most 20ch so it breaks into a deliberate 1–2 lines. Use `text-wrap: balance` on headlines and `text-wrap: pretty` on paragraphs.

**Loading the default pairing**
```html
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:opsz,wght@14..32,400..600&family=Newsreader:ital,opsz,wght@0,6..72,400;1,6..72,400&display=swap" rel="stylesheet">
```
```css
--font-sans:  "Inter", ui-sans-serif, system-ui, sans-serif;
--font-serif: "Newsreader", "Iowan Old Style", Georgia, serif;
```

## Colour

**Neutrals** (cool, slightly blue-grey; never pure black or pure grey)
```
--backdrop:  #ECEEF2   /* behind the window */
--sidebar:   #F7F8FA
--canvas:    #FFFFFF
--subtle:    #F5F6F8   /* inputs, row hover, skeleton base */
--hairline:  rgba(16, 24, 40, 0.07)
--ink:       #15181F
--ink-2:     #4A505C
--ink-3:     #8A909C
```

**Accent: one hue, four steps.** Choose the hue from the product's mood, then derive the steps. Deep, slightly muted hues look more premium than bright ones.

| Step | Use | Forest (default for health and coaching) | Indigo (productivity, learning) | Blue (commerce, analytics) |
|---|---|---|---|---|
| `--accent-900` | Deep hero surfaces (always flat), tooltip on light backgrounds | #0F3D2E | #1E1B4B | #0F2A5F |
| `--accent-600` | Buttons, active states, chart line | #1F7A5A | #4F46E5 | #2563EB |
| `--accent-100` | Soft fills, selected rows, pill backgrounds | #E6F2EC | #ECECFD | #E8F0FE |
| `--accent-50` | Very light washes | #F3F8F5 | #F6F6FE | #F4F8FF |

**Rules**
- Positive changes use the accent colour. Don't add a separate green.
- Use one muted warning colour (`--warn: #B5553A`) only for things that need attention, as a 6px dot or short text. Never as a filled block.
- Gradients stay within the accent family (for example `--accent-900` → a slightly lighter shade at 140deg). B2B, SaaS, analytics and productivity screens use at most one gradient surface; health, fitness, crypto and finance screens may use several for key stats (see Industry Adaptation in Detail).
- Avatars are photos, or initials on `--subtle` or `--accent-100` backgrounds. Never a rainbow of colours.
- Status is shown as a 6px dot plus a neutral label. A filled tinted pill is used only for the single most important status on the screen.
- Pastel cards in other hues, multi-hue gradient rows and colourful icon squares are not part of this style. Soft cards tinted with the accent hue are.

## Spacing

Airy but cohesive. The page should read as one connected composition: cards close enough to belong together, sections far enough apart to separate clearly. Too tight looks cheap; too loose looks unfinished.

Use only steps from this scale: 4, 8, 12, 16, 20, 24, 32, 40, 48, 56, 64, 72, 80px.

**Target values at a 1600px-wide window** (use these, not more and not less, unless a rule below says otherwise)

| Where | Value |
|---|---|
| Body padding around the window | 48px |
| Sidebar width / padding | 248px / 32px (slim icon sidebar: 88px / 32px top) |
| Nav row height (pitch) | 44px row + 4px gap |
| Gap between nav groups | 32px |
| Main canvas padding (left/right / top) | 56px / 40px |
| Top bar to headline | 56px (editorial header); 40px (title headers) |
| Headline block to the first row of cards | 40px (editorial); 24–32px (title, compact and top-nav headers) |
| Between sections | 72px |
| Section header to its content | 24px |
| Grid gutters between cards | 24px |
| Card padding | 32px (large chart or hero cards: 40px) |
| Space inside a card between its title and its content | 24–32px |
| List row height | 64px |
| Right rail width / padding (if used) | 340px / 32px |

**Rules**
- Keep the ratios, not just the numbers: card padding ≈ 1.3× the gutter, section gap ≈ 3× the gutter, and the space between groups at least 2× the space inside a group.
- If a gap is the largest thing on screen, it's too big. If two unrelated items look like one group, the gap is too small.
- A card's content should fill it. If a card has a large empty area at the bottom, shorten the card or give it more content; don't leave dead space.
- Cards in the same row share a height, and their content starts at the same top line.
- Cut content before cutting space: at most 2 supporting sections under the hero.
- Empty areas outside cards (the bottom of the sidebar, the canvas below a short page) are fine. Don't fill them.

## Depth & Surfaces

```css
--radius-window: 28px;
--radius-card:   20px;
--radius-control: 12px;   /* buttons, inputs, nav pills */
--shadow-window: 0 48px 96px -32px rgba(16, 24, 40, .16);
--shadow-1: 0 1px 2px rgba(16, 24, 40, .03), 0 12px 32px -16px rgba(16, 24, 40, .08);
--shadow-2: 0 1px 2px rgba(16, 24, 40, .04), 0 24px 48px -24px rgba(16, 24, 40, .14);  /* hover, light surfaces only */
--highlight-inset: inset 0 1px 0 rgba(255, 255, 255, .08);                              /* optional, deep surfaces only */
```
- Light cards are white (or a soft accent tint) with `--shadow-1` and no border. Inside an already-white area, prefer no card at all: just space and hairlines.
- Hairlines are 1px `--hairline`. Use them for list rows and vertical splits inside a panel, nothing else.
- One radius family: window 28, cards 20, controls 12, pills fully round.

### Shadow Rules (very important)

- **Light / white / soft coloured cards:** use soft, subtle outer shadows (`--shadow-1`, and `--shadow-2` on hover). These look premium and clean.
- **Deep / dark / solid coloured cards** (dark green, deep teal, navy, plum, any `--accent-600` or darker surface, and any card that needs white text): **do NOT use outer shadows.** Keep them flat, or use only a very subtle inner highlight (`--highlight-inset`) if needed. An outer shadow on a deep coloured card makes it look like AI slop.

Apply this rule strictly:
- Dark metric cards (the "Calories today" style) → no outer shadow.
- Light metric cards (weight, water, white cards) → a soft outer shadow is allowed.

Related rules:
- Prefer soft, floating cards only when the background is light.
- Deep coloured cards should feel solid and integrated, not floating with a drop shadow.
- The same applies to every deep surface: statement panels, primary buttons, dark tooltips, dark badges and photo cards. All flat, no outer shadow, no coloured glow.
- How to decide: if the surface needs white text, it is deep, so it gets no outer shadow. If it uses dark text, it is light, so it may float.
- The overall design should stay clean and premium.

## Layout & Structure

**Frame.** The app floats as a window on `--backdrop`, with radius 28px and `--shadow-window`. An optional macOS traffic-light row sits top-left in the sidebar for desktop-app concepts.

**Zones**
- **Sidebar (left):** full width (248px) by default; an 88px icon rail or a top nav when the Content-First structure needs the width for the lead component. `--sidebar` background, logo at the top, 5–8 nav items, one group label at most, and a quiet footer (a user, a plan or a single action).
- **Main canvas:** white, with the padding from the Spacing table.
- **Right rail:** optional. Leave it out when the hero already carries three key numbers; put schedule-like content in a main section instead.

**Sidebar details**
- Nav items: 20px HugeIcons stroke icon (1.5px), 12px gap, 15px Inter label in `--ink-3`.
- Active state: a white pill (radius 12px) with `--shadow-1`, label in `--ink` weight 500 and icon in `--accent-600`. The pill slides between items.
- Counts appear on at most one nav item, as plain `--ink-3` text, not a coloured badge.

**Top bar**
- Search field: `--subtle` fill, no border, 48px tall, radius 12px, placeholder in `--ink-3`, optional ⌘K hint.
- Right side: date or context text, one icon button (notifications with a 6px accent dot), avatar. One primary button at most.

## Content-First in Practice

### Turning the answers into a structure

Write the four answers down (one line each) before choosing a pattern. Then derive the structure from them:

| If the main job is… | The first 3 seconds should show… | Lead component | Structure that follows |
|---|---|---|---|
| Hit today's targets, take the next action | How far through today they are | Rings, trackers, the next action card | Visual card row or tracker grid on top, rich content (photos, schedule) below, history last |
| Know what I own and how it's doing | One total and its direction | Big number with a chart, holdings table, allocation | One strong summary area, then a dense records area that gets the most width |
| Compare many items and find the winner or problem | Which item is best, which needs attention | Metric row, sortable table | Short metric row, full-width table as the centre of the page, chart and feed beside each other below |
| Get through a day of appointments or tasks | What's next and what's late | Timeline or list with times and status | Editorial, list-led page; numbers in a quiet hairline row |
| Browse and pick content | What's new or playing | Image grid, player | Grid-led page with a persistent player or detail panel |
| Act on incoming work (orders, tickets, leads) | What's waiting and how urgent | Queue with status and one action per row | Queue first, summary numbers second, chart last or behind a tab |

**What has to change between industries.** Two dashboards for different needs must differ in at least three of these, not just in colour, copy and data:
1. Sidebar form (full, slim icon rail, none with a top nav)
2. Header and hero form (editorial headline, short title, title + metrics, compact header with filters, top nav; then metric cards, statement panel, hairline number row, card row, or no hero numbers at all)
3. Lead component (rings, table, timeline, grid, queue, chart)
4. Where the main content lives (on cards, directly on the canvas, in one panel)
5. Density (airy lifestyle, balanced, dense records)
6. Reading direction (scan across a row, read down a page, compare across columns)

**Size follows the job.** The lead component gets the most area on the page. If the lead component is a table, it is full width; if it's a ring, it's the largest thing above the fold; if it's a list of times, it runs down the main column with nothing competing beside it.

**Components follow the content, never a template.** Only include a chart if a trend answers one of the four questions. Only include a table if the user needs to compare rows. Only include photos if the content is visual (food, products, places, media). Leave out anything that's there only because the last dashboard had it.

## Layout Patterns

The patterns below are starting points, not templates. The header written into each pattern is only an example: choose the header from "Headers", not from the pattern. Choose one only after answering the Content-First questions, combine or adapt them when the content calls for it, and when making several dashboards in a row, make sure each one passes the "what has to change" test against the others.

| Pattern | Structure | Fits the job |
|---|---|---|
| **A — Open grid** | Slim icon sidebar, tinted canvas (`--sidebar` colour), a header (title + key metrics is the usual fit), a top row of white metric cards (primary card double width), then a 7/5 grid of cards and a row of item cards. | Performance comparison + lists: analytics, marketing, SaaS, CRM. |
| **B — Statement panel** | Full sidebar, white canvas, serif headline, then one full-width `--accent-900` panel holding the key numbers and a chart, then lists on the canvas. | Overview + detailed records: one dominant number with a story (portfolio, revenue, a goal). |
| **C — Editorial** | Full sidebar, white canvas, no cards at all: headline, a row of large numbers separated by hairlines, then sections as lists and charts directly on the page. | A day of appointments or tasks: schedules, coaching, content, anything read top to bottom. |
| **D — Single-hue card row** | Joy's classic portrait cards in three depths of the accent hue, the last one bleeding off the edge, then supporting sections. | Quick status + daily actions: health, nutrition, fitness, lifestyle consumer products. |
| **E — Queue first** | Full or slim sidebar, a compact header with status, filters and actions, then the action queue (orders, tickets, leads) as the widest element, each row with status and one action; summary numbers in a slim side column; chart last. | Act on incoming work: e-commerce fulfilment, support, sales inboxes. |
| **F — Media grid** | Slim sidebar or top nav, a featured item or now-playing panel, then an image grid, with a persistent player or detail panel. | Browse and pick content: music, media, courses, catalogues. |

## Industry Adaptation in Detail

Detailed guidance per product type. When the user asks for a specific type of product, adapt the layout, data shown, and components while strictly keeping the core visual style. The industry is a strong hint about the user's main job, but the Content-First questions decide: if this product's job differs from the industry default (for example a finance tool built around approving invoices), follow the job.

**Health, Nutrition, Fitness, Meal Plan, Gym**
- Prioritize visual progress: gradient or soft metric cards for calories, macros, weight, water, steps.
- Include photo-based meal or workout cards.
- Use progress rings, simple trend charts, and daily trackers.
- Layout should feel more lifestyle and encouraging than pure analytics.
- Common data: daily progress, weekly trends, upcoming meals/workouts, streaks.

**Coaching / Personal Training / Client Management**
- Strong hero section with key metrics (active clients, revenue, sessions today).
- Mix of metric cards + clean lists (upcoming sessions, client progress).
- Client avatars and status indicators.
- Feel premium and calm.

**E-commerce / Online Store**
- Focus on sales, orders, and products.
- Top metrics row (today’s sales, orders to fulfill, conversion).
- Product image cards and order status lists.
- Clean revenue chart.

**B2B SaaS / CRM / Customer Tools / Marketing Analytics**
- Cleaner and more restrained.
- Prefer lighter metric cards or well-spaced tables.
- Customer profiles, activity feeds, campaign performance, notes.
- Less gradient, more professional whitespace and clear data hierarchy.

**Task / Project Management / Productivity**
- Emphasis on lists, status, and workload.
- Cards for projects + clean task lists with due dates and assignees.
- Progress indicators and filters.

**Crypto / Portfolio / Finance**
- Bold hero numbers (total value, today’s P/L).
- Gradient or soft metric cards allowed for key stats.
- Holdings list + clean charts.
- Clear positive/negative indicators.

**Music / Media**
- Visual grid of albums/playlists.
- Persistent bottom or side player bar.
- Now playing + queue.

**General rule**
Different industries should feel meaningfully different in structure, not just in colour. Always match the visual energy and data density to the industry, but never break the core style rules (one accent, soft cards, quality typography, balanced spacing, HugeIcons). Prefer realistic data and names.

## Industry Defaults

Supporting notes for Industry Adaptation. They never override it.

- **Colour energy:** "more visual" or "more colourful" means using more of the accent hue (accent surfaces, gradients within the accent family, accent-tinted cards), never extra hues.
- **Positive and negative:** positive values use the accent colour with an up arrow; negative values use `--warn` as short text with a down arrow. No separate green or red.

| Industry | Usual main job | Starting pattern | Font pairing |
|---|---|---|---|
| Health, nutrition, fitness, gym | Quick status + daily actions | D | B (Fraunces + Inter) |
| Coaching, personal training | A day of appointments + client progress | C or B | A or B |
| E-commerce, online store | Act on incoming orders, then sales | E or A | A, or D for premium brands |
| B2B SaaS, CRM, marketing analytics | Performance comparison + lists | A | A or C (Source Serif 4 + Geist) |
| Task, project management | A day of tasks, workload | C or E | A or C |
| Crypto, portfolio, finance | Overview + detailed records | B | C or A |
| Music, media | Browse and pick content | F | A or D |

The starting pattern is a default, not a rule: the Content-First answers can move any product to a different pattern.

**Photo cards** (meals, workouts, products, albums)
- Full-bleed photo, radius 20px, soft bottom scrim, title in white Inter 500, small white chips for key facts. Product photos may instead sit square on `--subtle` with the details below.
- Use the user's images when provided; otherwise free-licence stock (for example Unsplash), and say in the reply which images are placeholders and who took them.
- Every photo card must still read correctly if the image fails to load: an accent-family gradient or `--subtle` background behind the image, with the text kept legible.
- Photos of food, products, places or anonymous stock models only; never real, identifiable public figures.

## Headers

Pick one of the five variations for each dashboard. The editorial header is a signature of the style, which is exactly why it must not appear on every screen: used everywhere, it becomes a template.

| # | Variation | Structure and sizes | Use when |
|---|---|---|---|
| 1 | **Editorial headline + right paragraph** (use selectively) | Overline (date or period), a serif sentence at 56–64px, max 2 lines, one italic moment, left; a 16px Inter paragraph (max 400px) on the right, bottom-aligned. 56px below the top bar. | The user comes to understand a story: coaching, health storytelling, personal finance overview, creative tools, a monthly or weekly review. |
| 2 | **Short direct title only** | A serif title at 36–44px, one line, a specific noun ("Orders", "Support inbox", "Menu"), with an optional 14px meta line in `--ink-3` (location, date, a count). | Simple tools and admin screens: lists, settings, catalogues, anything where the content speaks for itself. |
| 3 | **Title + key metrics directly underneath** | A 36–44px serif title, then 24px below it a hairline row or a slim strip of up to 3 numbers (primary first and largest), each with a label and a delta. | Monitoring screens where the numbers are the point: analytics, B2B, e-commerce overview, finance summaries. |
| 4 | **Compact header with filters and action buttons** | One row, 56–64px tall: a 28–32px serif title and a live status (for example "Taking orders"), then filters (location, date, status as a segmented control) and 1–2 actions on the right. It can replace the separate top bar. Content starts 24px below. | Operational dashboards used minute to minute: restaurant orders, delivery, logistics, support, kitchen, admin tools. |
| 5 | **Top navigation with minimal title** | A horizontal top nav (no sidebar) with the active section underlined; a 28–32px title, or only the active nav item when the page is obvious. | Products with few sections where the content needs the full width: portfolio, media, storefront, single-purpose apps. |

**Choosing**
- The user opens the screen to act → 4 (or 2). The header should take one row, and the work starts right under it.
- The user opens it to understand how things are going → 1, or 3 when the numbers matter more than the story.
- Width matters more than navigation → 5.
- When making several dashboards in a row, don't reach for variation 1 by default. Use it only where the product calls for it.
- Every variation still follows the style: serif title, Inter (or the pairing's sans) for everything else, one accent, the spacing table.
- In compact headers, the "meaning in words" moves into a status chip, a delta or one short summary line (for example "2 orders running late"), never a paragraph.

## The Hero

The hero is the key numbers or the lead summary near the top of the page. It is what makes a dashboard feel designed rather than templated. The parts below describe an editorial header with a hero (variation 1). With other header variations, keep only the parts that fit: titles follow the Headers table, and the key numbers follow item 4. The hero is not always a big card. Its form (metric cards, statement panel, hairline row, card row, or a headline with no numbers when the lead component is a queue or timeline) follows the Content-First answers.

1. **Overline:** context in 12px uppercase Inter (the date, the period).
2. **Headline:** a serif sentence that interprets the data, 56–72px, max 2 lines, optional italic moment. Examples: "November is your strongest month *yet*." / "Your best month, *by a distance*." A short summary paragraph can sit to the right of the headline instead of under it.
3. **Subline or summary:** Inter, 16px `--ink-2`, with the most actionable fact.
4. **Key numbers,** in the form the content calls for (metric cards, a statement panel, a hairline row or a card row), or left out when the lead component itself is the answer (a queue or a timeline).
- At most 3 numbers in the hero. The primary number gets at least twice the area of each secondary one.
- Never four equal cards, and never more than one colour family.
- On a dark statement panel: text is white or white at 60–72%, the chart line is white at 70–80%, and hairlines are white at 12%. The panel is flat: no outer shadow.

## Components

**Lists (clients, orders, tasks)**
- On a white canvas, no card container: rows 64px tall, hairlines between them, 16px horizontal padding so the hover fill has room. On a tinted canvas (open grid), the list sits inside one card.
- Columns: primary (avatar + name + one meta line), 2–3 data columns, status on the right. Right-align numbers and status.
- Row actions appear on hover only (opacity transition).
- End with a quiet "View all" text action, not a button.

**Schedule / timeline**
- Time in a fixed left column (Inter 14px, `--ink`, tabular). Title and client on the right. Hairlines between items.
- Completed items: `--ink-3` text and a filled accent check. The current item: a 6px accent dot and the label "Now".
- A thin "now" marker line across the list at the current time is a good detail.

**Charts**
- Monochrome: one accent line (2px) with an area fill fading from 16% to 0%. On the dark hero panel, use white at 70% for the line and 12% → 0% for the fill.
- Smooth monotone curves. No gridlines, or very faint ones. Axis labels 12px `--ink-3`.
- The active point: a 5px dot with a 3px ring in the surface colour, a 1px vertical guide and a small tooltip (white card with `--shadow-1` on dark surfaces; flat `--accent-900` card with no shadow on light ones).
- Show at most 12 points. Simple beats detailed.

**Progress**
- 4px tall track in `--subtle` (or white at 14% on the hero), accent fill, round ends, percentage in `--ink-3` beside it.
- Segmented progress (for example 6 sessions) uses separate 4px segments with 4px gaps.

**Status**
- Default: 6px dot + 13px label in `--ink-2`. Dot colours: accent (good), `--ink-3` (neutral or paused), `--warn` (needs attention).
- Highlight pill (one per screen at most): `--accent-100` background, `--accent-600` text, 28px tall.

**Tabs**
- Text tabs 40px apart, 15px Inter; active in `--ink` 500 with a 2px `--accent-600` underline that slides. Counts as plain `--ink-3` text after the label.

**Buttons**
- Primary: `--accent-600` (or darker) fill, white text, 44–48px tall, radius 12px, 20–24px horizontal padding, flat: no outer shadow and no coloured glow. On hover the fill darkens one step.
- Secondary: `--subtle` fill, `--ink` text.
- Text action: 13px 500 `--accent-600` with a small arrow that moves 2px on hover.

**Icons: HugeIcons only**
- Use the free HugeIcons set (stroke rounded style), MIT-licensed: npm package `@hugeicons/core-free-icons`, or `@hugeicons/react` with it in React projects. Browse names at hugeicons.com.
- Stroke width 1.5px by default. Never above 2px or below 1px. Use 1px only for icons at 24px and up that need to feel extra light; use 2px only for icons at 14px and below (for example a small arrow in a text action) so they don't disappear.
- Sizes: 20px in navigation and top-bar buttons, 18px inside buttons and inputs, 14–16px inline with text.
- Colour: `--ink-3` by default, `--ink` on hover, `--accent-600` when active. Never filled, duotone or multi-colour.
- Never mix HugeIcons with another icon set on the same screen.
- In a single-file prototype, inline the icons as SVG `<symbol>` elements copied from the package's icon data (each icon is a list of `path` / `circle` elements on a 24×24 grid with `stroke="currentColor"`), then place them with `<svg><use href="#i-name"/></svg>`. Set `stroke-width` on the symbol so it can be adjusted in one place.

**Imagery and illustration:** real photos where meals, workouts, products or places matter (see Industry Defaults for photo cards). Illustrations only in empty states, small and monochrome (accent family or neutral line art).

## Micro-interactions in Detail

Motion should be felt more than seen.

**Tokens**
```css
--ease-out:   cubic-bezier(.22, 1, .36, 1);
--ease-inout: cubic-bezier(.65, 0, .35, 1);
--dur-fast:   150ms;  /* colour, background, opacity */
--dur-base:   220ms;  /* lift, shadow, tabs, menus */
--dur-slow:   300ms;  /* drawers and the first-load entrance */
```
- Animate only `transform`, `opacity`, `box-shadow`, `color` and `background-color`.
- Hover lift is 2px by default and never more than 4px. Animate the shadow by fading in a `--shadow-2` layer (a pseudo-element's opacity), not by animating the shadow value itself.

**First load (once)**
- Sections fade in and rise 8px, 300ms, staggered 60ms in reading order.
- The hero number counts up once (600ms) and the chart line draws in (700ms).
- Lists show skeleton rows that match the final layout, with a slow 1.6s shimmer, for at least 300ms.

**Hover, press, focus**
- Clickable light cards: lift 2px (4px at most) and fade in `--shadow-2` over 220ms.
- Clickable deep cards: no lift and no shadow. Fade in a very light overlay (white at 4–6%) over `--dur-base`, so the card brightens slightly in place.
- Photo cards: no lift and no outer shadow. The image scales to 1.03 over 600ms inside the card.
- Buttons: lift 1px on hover, `scale(.98)` on press (100ms).
- List rows: `--subtle` background and row actions fade in. No lift.
- Nav items: label colour shifts from `--ink-3` to `--ink-2`; the active pill slides to the clicked item.
- Focus: 2px ring in `--accent-600` at 35% opacity, 2px offset, on every interactive element.

**Changes of state**
- Tabs: the underline slides and resizes; content fades out in 120ms, then the new content fades in and rises 4px over 200ms.
- Completing an item: the check draws in (180ms), the text fades to `--ink-3`, and counts elsewhere update with a short cross-fade.
- Toasts: bottom-right, white, `--shadow-2`, one line, optional "Undo". They rise 8px and fade in, stay 4 seconds, then fade out.
- Drawers: slide 16px and fade in over 300ms; the backdrop fades to `rgba(16, 24, 40, .16)`.
- Buttons that save: a small spinner inside, then "Saved" with a check for 1.5 seconds. The button keeps its width.

**Empty states**
- Calm and specific: a 48px circle in `--subtle` with a 20px `--ink-3` outline icon (or a small monochrome illustration), a 22px serif title, one 15px `--ink-2` sentence (max 44ch) and one secondary button.
- 56px of space above and below.

**Reduced motion:** under `prefers-reduced-motion: reduce`, remove all movement and keep only opacity and colour changes of 150ms or less. Show final numbers immediately.

## More Do This

- Answer the four Content-First questions in writing before choosing a pattern.
- Give the lead component the most area on the page.
- Pick the pairing, the accent hue and the header variation before drawing anything.
- When the header has a headline, write it as a real sentence about the user's data. When it has a title, make it specific ("Orders · Dhanmondi", not "Dashboard").
- Give the primary metric twice the area of the others.
- Put lists and schedules directly on the canvas with hairlines.
- Use one accent hue in its four steps, and the warning colour only as a dot.
- Use the spacing table as a floor, then add more where the screen feels busy.
- Design hover, press, focus, empty, loading and completed states for everything that has them.
- End with the Senior Review at the end of Part 2.

## More Don't Do This

- No multi-colour gradient card rows, pastel cards, rainbow avatars or colourful icon squares.
- No more than 3 numbers in the hero, and no more than 2 supporting sections.
- No default "hero card + table" structure. Never reuse the same structure for different needs with only the colour and data changed.
- No component that answers none of the four Content-First questions (a chart for decoration, a table with nothing to compare).
- No cards inside cards, and no card around every section.
- No coloured glow shadows on buttons, no hard shadows, no borders plus shadows on the same element.
- No outer shadows on deep, dark or solid coloured cards, panels, buttons, tooltips or photo cards. They stay flat.
- No icons outside HugeIcons, no filled or heavy icons, no stroke above 2px.
- No oversized gaps: nothing on the page should look like a hole. No cards with large empty areas inside them.
- No serif for numbers, labels, buttons or body text. No bold serif.
- No fonts outside the approved pairings without a reason, and no paid fonts without a link from the user.
- No badges on nav items, no green arrows on every number, no all-caps headlines.
- No dark mode by default. (The single dark hero surface is an accent, not a theme.)
- No bounce, overshoot, scale-up on hover, glow pulses, parallax or looping animation (skeleton shimmer is the only loop).
- No placeholder copy, round fake numbers or generic headlines ("Dashboard", "Welcome back!").

## Build Steps

1. **Answer the Content-First questions:** the main job, what the user must understand in the first 3 seconds, the components that support it, and the structure that fits those components. Name the lead component.
2. **Find the one sentence.** What does the user check every day, and what is today's story? Then **choose the header variation** (see Headers). In an editorial header the sentence becomes the headline; in a compact header it shrinks to a status line or a short summary.
3. **Match the industry** (see Industry Adaptation in Detail) to set the visual energy, then choose the **layout pattern** (A–F, adapted as needed), the **font pairing** and the **accent hue**; write out the four accent steps.
4. **Set up tokens:** colour, type, spacing, radius, shadow and motion as CSS variables, and inline the HugeIcons you need.
5. **Frame** the window on the backdrop, then build the sidebar and the top bar.
6. **Build the header and the hero:** the chosen header variation, then the key numbers (1 primary, up to 2 secondary) in the format the content calls for, then the lead component with the most area.
7. **Add 1–2 supporting sections** with serif section titles, 72px apart.
8. **Fill with realistic content:** specific names, numbers with decimals, plausible times and dates.
9. **Add every state:** hover, press, focus, first-load entrance, skeleton, empty, completed, toast, drawer if there is a create action.
10. **Run the Senior Review.**

## Senior Review

- **Squint test:** blur your eyes. Is there exactly one dominant area, then a clear second and third read?
- **Colour count:** neutrals + one accent family + at most one warning dot colour?
- **UX check:** does every section pass the Modern UX Principles (2026), with one primary focus, nothing that could be moved behind a click, and readable contrast?
- **Industry check:** do the visual energy, data density and components match the product type in Industry Adaptation?
- **Type check:** serif only for headlines and titles at 22px and up; Inter for everything else; weights 400/500; tabular numbers; balanced headline wrap?
- **Space check:** spacing matches the table? Groups at least 2× further apart than their contents? No gap that looks like a hole, and no card with dead space at the bottom?
- **Icon check:** HugeIcons only, stroke 1.5px (1–2px at most), consistent sizes?
- **Content-first check:** can you state the main job and the 3-second answer, and does the lead component answer it with the most area on the page? Would a first-time user understand the main point in 3 seconds?
- **Header check:** does the header variation match the job (compact for operational screens, editorial only where a story adds value)? If the last dashboards used the editorial headline + right paragraph, does this one need it too?
- **Layout check:** does the structure come from the content rather than habit? Compared with the last dashboards made for other needs, does it differ in at least three of: sidebar form, hero form, lead component, where content lives, density, reading direction?
- **Remove one thing:** did you try deleting an element, and keep the deletion if the screen improved?
- **Depth check:** can you see any shadow edge clearly? If yes, soften it. Does any deep or dark surface have an outer shadow? If yes, remove it.
- **States check:** every clickable element has hover, press and focus; lists have skeleton and empty states; motion is ease-out or ease-in-out, 150–300ms, with a reduced-motion fallback.
- **Copy check:** real names, specific numbers, correct spelling, no placeholder text.
- **Code check (when building):** all tokens as CSS variables, fonts actually loading (not falling back to system fonts), a single HTML file for prototypes unless asked otherwise.
