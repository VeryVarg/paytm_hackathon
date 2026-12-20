# Data contract: pipeline → app

The pipeline writes one file per dataset. The app reads it. Both sides must follow this exactly.
The app must still survive any deviation (see PRD §10, robustness requirements).

## Files per dataset (ID is `A`, `B` or `C`)

| File | Purpose |
|---|---|
| `app/data/dataset-<ID>.json` | Plain JSON. Used in fetch mode (served over http) |
| `app/data/dataset-<ID>.js` | `window.KIRANA_DATASETS = window.KIRANA_DATASETS \|\| {}; window.KIRANA_DATASETS["<ID>"] = { ...same JSON... };` Loaded with `<script>` tags so it works when index.html is opened by double-click (file://) |

## Shape

```jsonc
{
  "schema_version": 1,
  "meta": {
    "dataset_id": "A",                       // "A" | "B" | "C"
    "dataset_name": "Dataset A · Sales & timing",   // dropdown label, <= 40 chars
    "as_of": "2026-12-21",                   // YYYY-MM-DD, the "today" of the data
    "data_through": "2026-12-20",            // last full day of data
    "currency": "INR",
    "synthetic": true,                        // always true in the demo
    "generated_at": "2026-12-20T20:00:00Z",
    "store_count": 400,                       // stores analysed by the pipeline
    "featured": [                             // 1..3 entries, shown first in the store picker
      { "store_id": "A-0007", "label": "Sales dip" }   // label <= 24 chars
    ]
  },
  "stores": [ /* 1..500 store objects, featured stores included */ ]
}
```

### Store object

```jsonc
{
  "store_id": "A-0007",                       // string, unique in the file
  "name": "Sharma General Store",             // <= 40 chars (synthetic names)
  "area": "Andheri West, Mumbai",             // <= 48 chars
  "size_band": "small",                       // "small" | "medium" | "large"
  "kpis": {
    "sales_7d_inr": 48250,                    // number >= 0, last 7 full days of UPI sales
    "sales_prev_7d_inr": 56100,               // number >= 0, the 7 days before
    "change_pct": -14.0,                      // number, week on week, one decimal
    "txn_7d": 312,                            // integer >= 0, successful payments in 7 days
    "avg_ticket_inr": 155,                    // number >= 0
    "unique_customers_7d": 201,               // integer >= 0
    "repeat_rate_pct": 38.5                   // number 0..100, share of customers who paid 2+ times in 28 days
  },
  "charts": {
    "hourly_share_pct": [0,0,0,0,0,1,3,6,8,7,5,4,4,4,4,5,6,9,12,11,6,3,1,1],  // exactly 24 numbers, hour 0..23, sums to ~100
    "rush_hours": [18, 19],                   // 0..2 integers 0..23, hours to highlight (may be empty)
    "daily_28d": [                            // exactly 28 entries, oldest first, last = data_through
      { "date": "2026-11-23", "sales_inr": 7400, "baseline_inr": 7600 }   // baseline_inr number or null
    ]
  },
  "peer": {
    "percentile": 72,                         // integer 0..100: share of nearby similar stores this store out-earns
    "group_size": 54,                         // integer >= 30
    "tier_label": "Top 30% nearby",           // string <= 24 chars
    "movement": "up"                          // "up" | "down" | "same" | null
  },
  "outlook": {                                // expected next 7 days, from the SQL baseline
    "low_inr": 44000, "mid_inr": 50500, "high_inr": 57000,
    "label": "Based on your last 8 weeks and same weeks last year"   // <= 80 chars
  },
  "insights": [ /* 0..3 insight objects, already ranked, best first */ ]
}
```

### Insight object (the card)

```jsonc
{
  "insight_id": "A-0007-T2",
  "trigger_id": "T2",                         // "T1".."T22"
  "family": "revenue",                        // "revenue"|"timing"|"customers"|"ticket"|"bank"|"peers"|"calendar"
  "tone": "attention",                        // "positive" | "neutral" | "attention"  (drives accent colour)
  "impact_inr_month": 18500,                  // number >= 0 or null
  "impact_label": "About ₹18,500 a month",    // string <= 40 chars or null
  "action_title": "Check what changed on Tue–Thu and fix it first",   // 1. headline, English, <= 90 chars
  "why_action_works": "Dips that last 3+ days usually have one cause you can fix.", // 2. English, <= 160 chars
  "saw_title": "Sales were below normal for 4 days in a row",          // 3a. English, <= 110 chars
  "saw_evidence": "UPI sales were ₹5,200 a day against a usual ₹7,600 ...",   // 3b. English, <= 320 chars
  "samjhiye": "Pichhle 4 din se aapki sales roz ke mukable kam rahi ...",    // 4. Hinglish, ROMAN script only, <= 500 chars, or null
  "key_numbers": { "days_below": 4, "daily_actual_inr": 5200, "daily_usual_inr": 7600 }   // numbers used in the text (guardrail checks); a few keys also feed the card's graph, see below
}
```

### Graph inside a card

Each insight card shows one graph under its `saw_title` headline (there is no separate "What we saw" block; `saw_evidence` is only shown when `saw_title` is missing). The graph is chosen by `trigger_id` and drawn from live data, so it moves when the published rows change:

| `trigger_id` | Graph | Data |
|---|---|---|
| `T5` | Sales by hour, rush hours highlighted | the store's `hourly` (`store_hourly` table) |
| `T21` | Next-7-days range: low, most likely, high | the store's `outlook` (`store_outlook` table) |
| `T12` | Two bars: your average payment vs shops like yours | `key_numbers.ticket`, `key_numbers.peer` |
| `T9` | Expandable list of lapsed regulars to call | `key_numbers.lapsed_payers` |
| `T10` | Pie: payments from new vs returning customers, last 7 days | `key_numbers.new_inr`, `key_numbers.returning_inr` |

Extra `key_numbers` keys (all optional; if missing or malformed the card simply shows no graph):
```jsonc
"lapsed_payers": [ { "payer_id": "7019261661310397212",  // digits as a STRING: real ids have 19 digits, more than a JSON number keeps exactly
                     "monthly_inr": 980,                  // what they used to spend a month, rounded rupees
                     "days_silent": 29 } ],               // days since their last payment; at most 10, biggest spenders first
"new_inr": 4200,        // last 7 days: payments from payers whose first-ever payment to this store was in those days
"returning_inr": 9800   // last 7 days: payments from everyone else
```
`lapsed_payers` and the pie numbers are never sent to the text model.

## Rules the app can rely on (and must not trust blindly)
- English fields never contain Devanagari. `samjhiye` never contains Devanagari.
- `samjhiye` may be `null`: the app hides the Samjhiye card in that case.
- Money is a plain number in rupees. The app formats it (₹ and Indian digit grouping, e.g. ₹1,25,000).
- Dates are `YYYY-MM-DD` strings. Strings are plain text, never HTML.
- Everything above can be missing or the wrong type in a bad file. The app validates per field and degrades.

## Card layout (top to bottom, from PRD §8)
1. `action_title` (headline)
2. `why_action_works`
3. `saw_title` as a one-line headline (`saw_evidence` only if there is no title), then the card's graph (see "Graph inside a card")
4. Expandable "Samjhiye" card showing `samjhiye`
