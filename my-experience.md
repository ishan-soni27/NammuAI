## What I built, and why

Dana's Monday spreadsheet takes half a day and still misses things. Last December the 16/20 shrimp ran out ten days before Christmas, and she saw it too late. This app replaces that spreadsheet. It opens on one screen that answers her two questions from the kickoff call: what will run out before a new order can arrive, and what she's stuck with (stock inside the six-month line, expired or dead stock, and long stock at Harbor).

It counts only stock she can sell and real customer demand. Every number clicks through to the lots, orders and POs behind it, because Dana said that if she can't see why, she goes back to Excel. She can also tell it what BlueTide doesn't know: a supplier's real lead time and cushion, a late PO's real date, "I've handled this one", and how many cases fit on a pallet at Harbor. Every change records who made it.

With the files Kestrel Bay sent, the app opens on Monday, November 16, the day after BlueTide's Nov 15 count. 3 items run out before a new order can land, 1 order is overdue, 5 need an order this week and 5 soon, and $108,799 of stock is inside the six-month line. The headline is SHR-1620: it runs out Dec 14, ten days before Christmas again. BlueTide dates its 600-case PO with the old 8-week lead time (Dec 28); at 12 weeks it lands Jan 25. "See today" in the header shows the same screen on the real date.

Three choices shape the rest. BlueTide stays the system of record: the app stores only what Dana knows and BlueTide doesn't, so nothing is entered twice (ADR-032). The planning engine is pure Python, with no database, clock or AI in it, so the same inputs always give the same answer and every rule has a test. And the data is cleaned by rules, not by hand: the original files are never changed, each known problem in the exports has its own rule and test, and every row the loader corrects or leaves out is logged with its file, line and reason ([`docs/DATA_AUDIT.md`](docs/DATA_AUDIT.md)).

**Beyond the brief.** The brief said a one-time load was fine. I built weekly uploads (check first, then load, with undo) because Dana orders every Monday, and a one-time load is out of date by the next one.

**Stack:** FastAPI, SQLAlchemy 2 and Alembic on Supabase Postgres; React 18, Vite and TypeScript with Tailwind, TanStack Query and Recharts; one Vercel project serving both. **Live:** https://nammu-ai.vercel.app

## Key assumptions

| Assumption | Where it came from |
|---|---|
| Lead times: Vietnam 12 weeks (BlueTide says 8), Chile 6, Canada 2, Alaska 4, Maine 3 | The call. Dana confirmed Vietnam, Alaska and Maine by email. Chile is from the call; BlueTide has it blank. |
| Extra stock (cushion): 2 weeks on imports from Vietnam and Chile, 1 week for Canada, Alaska and Maine | The call. Dana confirmed the 1 week by email. |
| A late PO counts as nothing until Dana enters a real date, and any item that only a late PO would cover is flagged | Dana's email reply |
| QA-HOLD and DAMAGED stock is shown but never counted | Walt on the call; Dana confirmed |
| An item has stopped selling if it has no sales in 60 days, a ZZ code, or a discontinued status | The call. Dana confirmed the three items I asked about. |
| Real demand leaves out transfers, $0 samples, credits, cancellations and the cruise line one-off | Marco and Dana on the call |
| Selling rate = the last 8 weeks of real demand, times the category's month-by-month season pattern | The call (Lent, holidays). The 8 weeks is my choice. |
| Last December's SHR-1620 stockout is kept out of the selling rate; there were no other stockouts | Dana's email reply |
| Open customer orders are taken out of stock on their ship date, and counted once | My decision |
| Age comes from the expiry date; the six-month line is measured from the day being viewed | The call ("the expiration date is on every lot") |
| Long stock at Harbor means more than 12 weeks of supply there; overstock means more than 26 weeks | My thresholds, in `business_rules.py` |
| Harbor charges $30 per pallet per month; each lot sits on its own pallets, and a part pallet is charged whole | Dana's email reply for the rate; the pallet rule is mine |
| "Today" is the day after the latest stock count; "See today" shows the real date | The assignment (treat Nov 16 as today); ADR-037 |
| When in doubt, the app picks whatever makes a stockout less likely, and says so | My rule |

Every default and its status is in [`docs/ASSUMPTIONS.md`](docs/ASSUMPTIONS.md).

## Out of scope

| Left out | Why |
|---|---|
| Recording POs, receipts, shipments or stock moves | BlueTide already records them, so doing it here means entering everything twice. I built this in an early phase and cut it (ADR-032). |
| A live BlueTide connection | It has no known API. Weekly uploads of its exports are the interface. |
| Fresh and day-boat ordering | Dana: it's daily, separate, and she doesn't need help with it. |
| Marco's requests (availability and price for a customer, route planning, emails) | Walt: "Dana first." Prices are already loaded, so this can start from clean data. |
| Statistical or machine-learning forecasting | One year of history, and Dana needs to see why. There's no AI in the numbers. |
| Logins and roles | One user and fictional data. A name prompt goes on every change instead. |
| A native mobile app | The website works at phone width. |
| Pricing, margin and customer analytics | Not asked for. |

## What I'd do next

| Next | Why |
|---|---|
| A passcode | Anyone with the link can upload files or undo a load. |
| A "what if the QA hold clears" switch | On-hold stock is shown separately; this would show the plan with it included. |
| Lot-by-lot stock that will expire before it sells | Today the stuck list flags lots by date; this would flag them by how fast they'll actually sell. |
| A stockout detector | Suggest runs of zero sales for Dana to confirm, so a stockout doesn't drag the selling rate down. |
| Order rounding to supplier minimums and container sizes | Once we have them from Dana. |
| Lent aligned to Easter, and thresholds Dana can edit on screen | The season pattern uses fixed months today. |
| A quiet hint in the header when the latest count is more than a week old | The tradeoff of opening on the count's date (ADR-037). |

At larger scale: a nightly BlueTide feed in place of the upload (the loader's rules are pure functions it can reuse), logins once a second person edits, loads as a background job for bigger files, and caching the plan per load.

## How I used AI

I used Claude in claude.ai and Claude Code. Before any code, I used Claude in claude.ai to audit the exports (the traps, and the facts the app had to get right), plan the approach, build a rough model of the expected answer as a sanity check, and draft the email to Dana with a default answer for every question. I wrote and decided the build spec ([`BUILD_PROMPT.md`](BUILD_PROMPT.md)), and Claude Code implemented it.

Claude Code worked in phases: a plan, my "go", then a stop. [`CLAUDE.md`](CLAUDE.md) holds the rules it follows every session: BlueTide owns every fact, the raw files are never changed, business numbers live in one file, it picks the conservative option and records it, and it never tunes the logic to match my rough model. Every change came with tests: one per data trap, golden tests on the real data, and a reconciliation test that the chart and the numbers agree. A headless browser clicked through the screens at desktop and phone width. Every prompt is in [`docs/PROMPT_LOG.md`](docs/PROMPT_LOG.md), with what changed, who decided, and the AI's mistakes.

I also used Claude in claude.ai twice as a reviewer: a scope review partway through the build, and a check of the finished app against the brief before submitting. The second one caught that the app opened on the real calendar date, though the assignment says to treat Nov 16 as today. I had asked for that myself; the fix is ADR-037.

| Where it went wrong | How it was caught |
|---|---|
| I asked for something Dana could log her work in, and Claude built a second system of record (POs, receipts, shipments, moves) with ten rules to keep it matched to BlueTide | My scope review. I cut it, and BlueTide stays the record (ADR-032). |
| The rough model took every open customer order out of stock on day one, which made the snow crab look too late | Caught before the build. It became rule T22: take an order out on its ship date. |
| A `pyproject.toml` would have broken the Vercel deploy, because it overrides `requirements.txt` | Reading Vercel's build code before deploying. A test guards it now. |
| The loader dropped every field named `source`, including the seed files' provenance | The database's NOT NULL check on the first real load. The transaction rolled back, leaving nothing behind. |
| The chart carried lost sales forward, showing SHR-1620 at about 218 cases when its PO lands instead of about 594 | Reading `projection.py`. The reconciliation test pins it now. |
| The app opened on the real date instead of Nov 16 | The review against the brief (ADR-037). |
