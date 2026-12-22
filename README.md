# Your shop's QR code knows things you don't.

**Who stopped coming. When your money walks in. How you stack up against the shops around you.**

It's all sitting in your UPI payments. Nobody ever told you.

**Kirana Insights tells you. Then it tells you what to do about it.**

### [Try the live prototype](https://paytmhackathon.vercel.app/#d=A&s=A-0040)

It opens on your phone, with no sign-up and nothing to type.

---

## The 5 things from the tweet

Meet Chopra Super Shop, Adyar, Chennai. The shop and its payments are made up. Here's what those payments say:

| # | The question | What the owner hears |
|---|---|---|
| 1 | Who quietly left? | "8 regulars haven't paid in 21 days. They used to bring about ₹2,400 a month." Call them this week. |
| 2 | How much should I order? | Next 7 days: about ₹32,189 in UPI, likely between ₹24,418 and ₹39,961. Plan your stock around that. |
| 3 | When is my money made? | "Your rush is 6–8 pm: 35% of your UPI sales." Be at the counter and stocked for it. |
| 4 | Where do I rank nearby? | "77% of 40 shops like yours nearby earn more than you." |
| 5 | What's coming that I can sell into? | "Christmas and New Year week starts in 3 days. Last year, your UPI sales were 19% above normal." Stock up now. |

A card shows up only when the shop's own numbers support it, and the figures move when the payments do.

<p align="center">
  <a href="https://paytmhackathon.vercel.app/#d=A&s=A-0040">
    <img src="docs/img/dashboard.jpeg" alt="Kirana Insights for Chopra Super Shop: weekly UPI sales, and a card telling the owner to be stocked for the 6 to 8 pm rush" width="380">
  </a>
</p>

---

## Why a card, not a chart

A shop owner has a queue, a supplier on the phone and no time to read graphs.

So every card leads with the action. The proof sits right under it. And there's a Hinglish explanation for the owner who'd rather hear it that way.

---

## One rule: code does the math. AI does the talking.

One wrong number and the owner never trusts you again.

So the model **never calculates anything**.

- **Code** computes every figure, decides which cards appear and ranks them.
- **AI** rewrites the card in plain English and Hinglish.
- **A checker** reads what the AI wrote. A number that doesn't match the real data? Rejected. One retry. Still wrong? The plain template ships instead.

If the AI goes down, the page keeps working.

---

## Under the hood

```mermaid
flowchart TD
    A[(payments<br/>Supabase Postgres)] -- LISTEN / NOTIFY --> B[Python worker<br/>DuckDB]
    B -- facts only --> C[OpenAI]
    C -- wording --> D{Number check}
    D -- verified cards --> E[(7 result tables)]
    E -- Realtime WebSocket --> F[Web page<br/>on Vercel]
```

**One payment changes. Here's what happens next.**

1. **Postgres notifies the worker.** A trigger on `payments` sends it the changed rows, so it doesn't have to keep polling.
2. **The worker recomputes.** It updates a local DuckDB copy and works out the affected shop's numbers again: hourly sales, same-weekday baselines, regulars who went quiet, last year's festival lift.
3. **Triggers decide what matters.** Rules fire on those numbers. Cards are ranked by money at stake × signal strength × how easy it is to act on. Three cards max.
4. **The model writes.** OpenAI (`gpt-6-luna`) gets the card's facts and template text. Shop names and payer IDs are never sent.
5. **The checker checks.** Numbers, length, banned words, Hinglish in Roman script only.
6. **Only changed rows get written.** One transaction per shop.
7. **The page redraws itself.** Supabase Realtime pushes the update to the browser.

**Edit to screen: about 3 to 4 seconds.** About 11 when the model has to write fresh words. (Measured with the worker on a laptop.) Wording is cached, so unchanged facts cost zero new model calls.

**Shop-vs-shop ranking** compares each shop with similar shops in its area, using a benchmark frozen from a 400-shop synthetic run.

### The stack

| Layer | What runs it |
|---|---|
| Data | Supabase (Postgres, Row Level Security, Realtime) |
| Brain | Python, DuckDB, pandas, NumPy |
| Words | OpenAI API |
| Screen | Plain HTML, CSS and JavaScript. No framework. No build step. |
| Hosting | Vercel for the page. Deploy files for the worker on [AWS EC2 with systemd](ops/aws/README.md). |

### Private stays private

The page can read only the seven result tables. It can't read raw payments or write anything.

---

## Run it yourself

You need Python 3.12+, a Supabase project and (optionally) an OpenAI API key.

```bash
git clone https://github.com/VeryVarg/paytm_hackathon.git
cd paytm_hackathon
python3 -m venv .venv
./.venv/bin/pip install -r requirements-dev.txt
cp .env.example .env   # fill in your keys. Never commit this file.
```

In `.env`, swap the Supabase project values for your own. No OpenAI key? Set `KIRANA_LLM=off` and cards use template text.

Run [`db/schema.sql`](db/schema.sql), then [`db/live.sql`](db/live.sql), in the Supabase SQL editor. Then:

```bash
./.venv/bin/python generator/generate.py all      # build the synthetic world
./.venv/bin/python db/load_payments.py            # load the demo shops' payments
./.venv/bin/python -m worker.write_config         # point the page at your project
./.venv/bin/python -m worker.run --watch          # go live
```

In a second terminal:

```bash
python3 -m http.server -d app
```

Open `localhost:8000`. Edit a recent payment in Supabase. Watch the card change.

Design docs: [ARCHITECTURE.txt](ARCHITECTURE.txt) · [PRD.md](PRD.md) · [DATA_CONTRACT.md](DATA_CONTRACT.md)

---

<sub>A hackathon prototype, not an official Paytm product. All shops and payments are synthetic. No real merchant or customer data.</sub>
