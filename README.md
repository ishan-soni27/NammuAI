# Kestrel Bay ordering

A web app that **replaces Dana Okafor's Monday spreadsheet**. Dana is VP Purchasing at Kestrel Bay Seafood, a frozen
seafood distributor in New Bedford. The app opens on one screen that answers her two questions:

1. **What will run out before a new order can arrive?**
2. **What am I stuck with?** That means stock inside the six-month line, expired or dead stock, and long stock at Harbor
   Cold Storage, which charges by the pallet.

Last December the 16/20 shrimp ran out ten days before Christmas. With the files Kestrel Bay sent, the app shows
SHR-1620 running out on Dec 14 again, because BlueTide dates its 600-case PO with the old 8-week lead time. At
Vietnam's real 12 weeks, it lands Jan 25.

It counts only stock she can sell and real customer demand, and every number clicks through to the lots, orders and
POs behind it. Each Monday she uploads BlueTide's latest exports and everything recalculates. **BlueTide stays the
system of record.** The app stores only what BlueTide doesn't know: real lead times, a PO's real arrival date, "I've
handled this one", and how many cases fit on a pallet.

![The Monday screen: a one-line summary, red/yellow/green tiles, What to order grouped by status, and What you're stuck with](docs/images/monday.png)

**Live:** https://nammu-ai.vercel.app (API docs at https://nammu-ai.vercel.app/api/v1/docs)

> **The app opens on the day after BlueTide's latest count**: Mon Nov 16, 2026 with the current files (ADR-037). The
> screenshots and numbers below are that view. **See today** in the header shows where things stand on the real
> date: stock since the count is estimated and shown next to it, and anything that has run out by the estimate, or
> whose order date has passed, turns red (ADR-034).

---

## What I built: the weekly loop
**Beyond the brief.** The brief said a one-time load was fine. I built weekly uploads because Dana orders every Monday,
and a one-time load is out of date by the next one.

1. **Upload (Data page).** Dana drops in BlueTide's seven exports; any she leaves out reuse last week's copy. A check
   runs first and changes nothing. It shows:
   - the count's date, and the day the numbers will start from;
   - how the sales file merged with the history (new, changed, kept);
   - anything that looks wrong (an older stock count is blocked; the same night twice is a warning).

   Then she presses Load. Sales history builds up across uploads, so an export of recent weeks never loses the year
   the season pattern needs.
2. **Look (Monday).** The two answers, most urgent first:
   - What to order is grouped as Out of stock / Too late / Overdue / Order this week / Order soon, then Handled, Late
     or unknown, and Fine;
   - the stuck list is grouped by problem, with dollars at cost.

   Click any item for the **why, as numbers**, one row per number the engine used, each linking to the table that
   holds its source rows:
   - can sell, not counted, promised, on the way, late;
   - selling per week, the season ahead;
   - runs out, when a new order lands, short, order at least.
3. **Adjust.** Tell it what BlueTide doesn't know:
   - a supplier's real lead time and cushion (Suppliers);
   - a late PO's real date (On the way, or on the item);
   - "I've handled this one", with a quantity and date if she's ordered;
   - cases per pallet (Harbor).

   Every change is audited.
4. **Order.** She orders the way she does today, by phone and in BlueTide. Next Monday's upload brings the PO in, and
   her handled note offers to clear itself.

### Why it's built this way
Dana said that if the app tells her something she doesn't believe, she needs to click in and see why, or she'll go
back to her spreadsheet. So every number on screen is one the engine actually used, and each one leads to the rows
behind it. The planning engine is pure Python, with no database, clock or AI in it, so the same inputs always give
the same answer and every rule has a test. The exports are cleaned by rules, never by hand: the original files are
never changed, and every row the loader corrects or leaves out is logged with its file, line and reason. And BlueTide
stays the record, so nothing Dana's team already enters is entered twice (ADR-032).

**Between uploads, looking back, and future files:** the See today view, past days and undo, and cleaning that holds
up are in [`docs/WEEKLY_LOOP.md`](docs/WEEKLY_LOOP.md).

| SHR-1620: why it's too late, as numbers | On the way: BlueTide's open POs, late ones first |
|---|---|
| ![Item page for SHR-1620: the numbers-only why, the 26-week chart, every lot](docs/images/item-shr-1620.png) | ![On the way: open PO lines with our date, BlueTide's date, and Set real date](docs/images/on-the-way.png) |

### Use it in one minute
1. Open the link and type your name. It goes on every change you make (there are no logins in v1, ADR-011).
2. Read the top line: *"3 items will run out before a new order can arrive. 1 order is overdue. 5 more need an order
   this week and 5 should be ordered soon."* The colours:
   - **red** = out of stock, too late, or overdue;
   - **yellow** = order this week (solid) or soon (light);
   - **green** = fine;
   - **grey** = handled.
3. Under **Too late**, click **White shrimp 16/20 (SHR-1620)**, then **See why and all the numbers**:
   - can sell **480** (80 on hold not counted);
   - promised **201** (largest: Seabright, 120 on Dec 14);
   - on the way **600** on PO-260443, Jan 25 (BlueTide says Dec 28, but 12 weeks from Vietnam won't allow it);
   - selling **53 a week**, December **1.6×**;
   - runs out **Dec 14**; a new order lands **Feb 8**, so it's **short 382 until Jan 25**.
4. Open **SHR-2125**. Only a late PO would cover it, so it gives one instruction: *"Order at least 127 cases, unless
   PO-260394 (800 cases) is really coming. Ask the supplier for its date and set it here, and these numbers update."*
5. **What you're stuck with:** the Chilean salmon portions (SAL-POR6), 1,350 cases, 1,050 of them at Harbor,
   **$81,232 at cost inside the six-month line**.

A 10-minute walkthrough for Dana is in [`docs/DEMO_SCRIPT.md`](docs/DEMO_SCRIPT.md).

| Page | What Dana does there |
|---|---|
| **Monday** | Reads the two answers; opens a card for its numbers; marks an item handled; downloads either list for Excel. |
| **Item** (click any item) | Reads the numbers-only why, the 26-week chart, every lot (counted or not, and why), promised orders, what's on the way and what's late. Sets a PO's real date, marks it handled, changes its cushion. |
| **On the way** | BlueTide's open PO lines from the last upload: our date, BlueTide's date, late ones first. "Set real date". Read only otherwise. |
| **Suppliers** | Time to arrive and cushion per supplier, in weeks ("BlueTide says 8 weeks, you say 12"). |
| **Harbor** | Types how many cases fit on a pallet; sees pallets and dollars a month at $30 a pallet; keeps a table to download. |
| **Data** | The weekly upload (check, then load), undo, past uploads, the second check on the data in use, and every data note: what the loader corrected or left out, with file and line. |
| **Activity** | Imports, downloads for Excel, and changes (who, when, before and after). Nothing technical. |

---

## How it works
```mermaid
flowchart TD
  subgraph IN["Every Monday"]
    BT["BlueTide's 7 CSV exports<br/>(uploaded on the Data page)"]
    KN["What Dana knows<br/>(lead times, PO dates, handled notes,<br/>item settings, cases per pallet)"]
  end
  subgraph LD["Loader"]
    RR["read every row as text"] --> MG["merge sales with the stored history<br/>(order + line; the new file wins)"]
    MG --> RU["32 data rules, T01 to T32<br/>(each change logged)"] --> CL["clean tables"]
  end
  subgraph DB["Supabase Postgres"]
    RAW[("raw rows, newest 8 loads<br/>+ every load's summary")]
    BTT[("BlueTide's data<br/>replaced by each load")]
    APP[("Dana's knowledge<br/>never touched by a load")]
    LOG[("data notes, audit log,<br/>events, request log")]
  end
  BT --> RR
  RR --> RAW
  CL --> BTT
  RU --> LOG
  KN --> API
  API["FastAPI /api/v1"] -->|"each change + its audit row,<br/>one transaction"| APP
  BTT --> PI["planning inputs<br/>opens on the day after the count;<br/>See today = Boston's date"]
  APP --> PI
  PI --> EN["pure planning engine<br/>selling rate x season, supply, run-out,<br/>order-by, stuck list, Harbor cost,<br/>the numbers-only why"]
  EN --> API
  API --> WEB["React website<br/>Monday, item, on the way, suppliers,<br/>Harbor, data, activity"]
  API --> XL["Download for Excel (CSV)"]
```

**In words:**
- **Loading.** The loader reads BlueTide's seven exports as text and keeps every raw row (for the newest 8 loads). It
  merges the sales file with the stored history, then applies one rule per known data problem.
  - Every row it corrects or leaves out is written down with its file, line and reason, as a data note.
  - A load is one transaction (all or nothing) and never touches Dana's knowledge.
  - A load describes its files as of the day after their own stock count (expiry, late POs, stopped selling).
- **Planning.** The planning engine (`backend/app/planning/`) is pure: no database, no clock, no I/O, and no AI. So
  every rule has a unit test, and the same inputs always give the same answer. For each item:
  - **Sellable stock:** the latest count, in a sellable building, not expired, not on hold or damaged.
  - **Selling rate:** the last 8 weeks of real demand, adjusted by the category's month-by-month season (shrimp 1.6×
    in December, groundfish 2.0× in March for Lent). Real demand means no transfers, samples, credits, cancellations,
    or the one-off cruise order.
  - **Supply:** promised orders are taken out on their ship dates. POs count on a re-derived arrival date: never
    earlier than order date + the real lead time. Late POs count as nothing until Dana types a date. Neither do POs
    due since the last upload, nor dates (hers or a handled note's) that have passed.
  - **Between the count and a later day** (See today, ADR-034): the count − expected sales − scheduled orders, with
    sales lost while out of stock written off. It's shown next to the count, never instead of it.
  - **The day it runs out,** compared with when an order placed today would land (lead time, plus a cushion).
- **Statuses** (judged against the day shown: the day after the count, or Boston's date under See today):
  - **Out of stock:** it has run out by that day (by the estimate since the count).
  - **Too late:** it runs out before a new order can land.
  - **Overdue:** the order-by date has passed, but an order placed today still lands in time.
  - **Order this week:** the order-by date is within 7 days.
  - **Order soon:** within 21 days.
  - **"Order at least":** enough to cover from the order's arrival until next Monday's order could arrive, plus the
    cushion.
- **Stuck:**
  - expired;
  - stopped selling (no sales in 60 days, a legacy ZZ item, or Dana says discontinued);
  - inside the six-month line;
  - more than 12 weeks of supply at Harbor;
  - more than 26 weeks of supply (overstock).
- **The chart and the why agree by test:** the chart's stock on any day = can sell − promised + arrivals − forecast +
  the sales lost while out of stock (they're lost, not paid back when stock lands).
- **All business numbers** live in one file, `backend/app/config/business_rules.py`, each with its source, plus the
  human-maintained seeds in `data/reference/`. The API lists them with their sources at `/api/v1/settings`.

**Stack:**
- **Backend:** Python 3.12, FastAPI, SQLAlchemy 2 and Alembic on Supabase Postgres.
- **Website:** React 18, Vite and TypeScript (strict), with Tailwind 4, TanStack Query and Recharts.
- **Hosting:** one Vercel project with two services, website and API on one domain (ADR-002). There's a daily cron
  on `/api/v1/health` so Supabase never pauses.

---

## What I cut, and why
In Phase 6 I built a second system of record: POs, receipts, shipments and stock moves were recorded in the app as
well as in BlueTide. I caught it in my scope review and cut it, so BlueTide stays the record and the app replaces the
Monday spreadsheet (ADR-032). The code is on the git tag `archive/system-of-record`, and the longer story is in
[How I used AI](#how-i-used-ai).

---

## Key assumptions
Every default, where it came from, and whether Dana confirmed it: [`docs/ASSUMPTIONS.md`](docs/ASSUMPTIONS.md)
(A01–A68; A27–A45 retired with the cut). The ones that move the numbers most:

| Assumption | Where it came from |
|---|---|
| **Lead times** are the upper end of Dana's ranges: Vietnam 12 weeks (BlueTide says 8), Chile 6, Canada 2, Alaska 4, Maine 3 | The call. Dana confirmed Vietnam, Alaska and Maine by email. Chile's 6 weeks is from the call; BlueTide has it blank, and I didn't re-ask. |
| **Cushion:** 2 weeks on imports from Vietnam and Chile, 1 week for Canada, Alaska and Maine | The call ("about two weeks of extra stock" on imports). Dana confirmed the 1 week by email. |
| **A late PO is not counted as coming** until Dana types a real date. Items only a late PO would cover get one instruction. | Dana's email reply |
| **QA hold and damaged stock is shown, never counted** | Walt: "If I can't sell it, it isn't inventory." Dana confirmed. |
| **Stopped selling** means no sales in 60 days, a legacy ZZ code, or a discontinued status | The call. Dana confirmed the three items I asked about. |
| **Real demand** leaves out transfers, $0 samples, credits, cancellations and the cruise line one-off | Marco and Dana on the call |
| **Selling rate** = the last 8 weeks of real demand, times the category's month-by-month season pattern | The call (Lent, holidays). The 8 weeks is my choice. |
| **Last December's SHR-1620 stockout** is kept out of the selling rate; there were no other stockouts | Dana's email reply |
| **Open customer orders count once,** taken out on their ship date and not added to the selling rate | My decision (A23) |
| **Age comes from the expiry date only.** Received dates aren't age: the Chilean salmon was packed a year before it arrived (T30). | The call ("The expiration date is on every lot") |
| **Long stock at Harbor** means more than 12 weeks of supply there; **overstock** means more than 26 weeks | My thresholds, in `business_rules.py` |
| **Harbor costs $30 per pallet per month.** Each lot sits on its own pallets, and a part pallet is charged whole. | Dana's email reply for the rate; the pallet rule is mine (A47) |
| **The app opens on the day after the latest count.** See today shows Boston's date, with stock since the count estimated and shown next to it. | The assignment (treat Nov 16 as today); ADR-037, A52–A53 |
| **POs due since the upload, and dates that have passed, aren't counted** | My decision (A54, A25) |
| **Sales history accumulates** by order + line; **raw rows are kept** for the newest 8 loads | My decisions (A50, A51) |
| **When in doubt, the app picks whatever makes a stockout less likely,** and says so | My rule |

**Versus my rough model from planning:** this is a model Claude and I built in the planning chat (the "answer key" in
`docs/BUILD_PROMPT.md` §7), not something Nammu provided. `scripts/compare_answer_key.py` (backend virtualenv) prints the
two side by side, and the logic was never tuned to it.
- The stuck list and the "not counted" totals match, and SHR-1620 runs out Dec 14 in both.
- Other run-out dates move because of two decisions: open orders counted once, and late POs not counted. Counting
  open orders the model's way puts every run-out date within 0–4 days, though two items then tip from "this week" to
  "too late" by a day.
- **LOB-MEAT:** the model says "this week"; the app says **Overdue**, because its order-by date (Nov 13) had passed by
  Nov 16 (ADR-034).
- The app's order list also has CAL-RING (only a late PO covers it) and SHR-1215 (order-by Nov 20, just inside this
  week).

---

## Data problems found, and how they're handled
BlueTide's exports have 32 known problems, each with a rule, a test named after it, and a section in
[`docs/DATA_AUDIT.md`](docs/DATA_AUDIT.md). The files themselves are never changed. Instead, every correction is
logged, and Dana can browse all of them on the **Data** page. The latest load produced **4,047 data notes**: 3,842
rows left out, 145 corrected, 60 flagged for her.

| Problem | What the app does |
|---|---|
| Two nights of stock in one file (T01) | Uses only the latest night (115 older rows set aside) |
| Item codes typed different ways, duplicate item rows (T02, T03) | Reads `shr-1620 ` as SHR-1620 and keeps the spelling as an alias (78 rows) |
| Cases and pounds mixed (T10) | Converts with a pack-size table a person checked |
| "Locations" that are really QA hold or damaged (T11) | Shown, never counted |
| Transfers between buildings recorded as sales (T16) | Not demand (378 rows) |
| Samples as $0 orders, credits as negative sales, cancelled sales (T17–T19) | Not demand (104, 76 and 294 rows) |
| The one-off cruise line order (T20) | Kept out of the selling rate |
| Stockout weeks hiding true demand (T23) | Last December's SHR-1620 stockout is left out of the selling rate |
| PO dates that can't be right (T26), lead times missing or wrong (T27) | Arrival re-derived from the real lead time; Dana's numbers win |
| Legacy ZZ items and quietly dead items (T05, T06) | Stock flagged as stuck, never reordered |

---

## Out of scope, with reasons

| Left out | Why |
|---|---|
| Recording transactions in the app (POs, receipts, shipments, moves, new items or suppliers) | BlueTide already records them, so doing it here means entering everything twice. Cut; see above. |
| A direct BlueTide connection | BlueTide is ancient with no known API. Weekly uploads of its exports are the interface, and the loader's rules are pure functions a nightly feed could reuse. |
| Fresh and day-boat ordering | Dana: "It's daily and I don't need help with it." |
| Marco's features (availability and price for a customer, route planning, emails) | Walt: "Dana first." Prices are loaded, so phase 2 starts from clean data. |
| Statistical or machine-learning forecasting | Only one year of history, and a skeptical Dana needs to see why. Worth revisiting with 2+ years. There is no AI in the numbers. |
| User accounts and roles | One user, fictional data. The name prompt goes on every change for now. |
| A native mobile app | The website works at phone width. |
| Pricing, margin and customer analytics | Not asked for. |
| A chat assistant (my idea for later) | It could explain the same numbers-only rows, never compute them. |
| Multi-tenant support for other Nammu clients | The code keeps config separate, so it's possible later. |

---

## What I'd do next
In order (the P1 list in [`docs/PRIORITIES.md`](docs/PRIORITIES.md)):

| Next | Why |
|---|---|
| 1. **A simple passcode** | Anyone with the link can upload files or undo a load today. |
| 2. **A "what if the QA hold clears" switch** | On-hold stock is shown separately today; this would show the plan with it. |
| 3. **Stock projected to expire before it sells,** lot by lot | Soonest to expire first, so Dana can discount it before it's inside the six-month line. |
| 4. **A stockout detector** | Suggest zero-sales runs for Dana to confirm, so stockouts don't drag the selling rate down. |
| 5. **Order rounding** to supplier minimums or container sizes | Once we have them from Dana. |
| 6. **Easter-aligned Lent** and **thresholds Dana can edit on screen** | Lent moves every year; the thresholds are in code today. |
| 7. **A quiet age hint in the default header** | ADR-037's tradeoff: after a missed upload, only See today shows how old the count is. |

**Scaling it:**
- a nightly BlueTide feed in place of the upload, reusing the loader's rules;
- logins (Supabase Auth) once a second person edits;
- loads in a background job, for files over 4.4 MB;
- caching the plan per load and per edit (the engine takes about 60 ms for all items);
- per-client config for the seeds and business rules.

---

## How I used AI
**Tools:**
- **Claude in claude.ai** for the up-front work: the data audit (the data traps and 17 "golden" facts), the strategy,
  my rough model of the expected answer, and the email to Dana with a default for every question. These are entries
  #0.1–#0.3 in the log.
- **Claude in claude.ai again, twice as a reviewer:** my scope review after Phase 6 (#34), and a review of the
  finished app against the brief before submitting.
- **Claude Code** for the build.
- I wrote and decided the spec ([`docs/BUILD_PROMPT.md`](docs/BUILD_PROMPT.md)). Claude Code implemented it, explained it and
  flagged problems. Every business rule I decided is recorded with my name in DECISIONS or ASSUMPTIONS.

**Workflow:**
- Work went in phases with a stop after each: a plan first (in plan mode for the big ones), then my "go".
- Small conventional commits.
- One test per data trap, golden tests on the real data, and a reconciliation test that the chart adds up.
- A headless-browser click-through with screenshots at desktop and phone width (1280 and 375 px).
- A smoke test on the live site after every deploy.
- [`CLAUDE.md`](CLAUDE.md) carries the six boundaries and the rules Claude follows each session:
  - BlueTide owns every fact;
  - the app opens on the day after the latest count; See today uses Boston's date;
  - never touch the raw files;
  - business numbers live in one file;
  - pick the conservative option and record it;
  - never tune to the rough model.
- **Every prompt is logged** in [`docs/PROMPT_LOG.md`](docs/PROMPT_LOG.md): what changed, the impact, who decided, and
  the AI's mistakes.

**Where the AI (or I) was wrong, and how it was caught:**

| What went wrong | How it was caught, and the fix |
|---|---|
| **The scope.** When I asked for an ERP-style system Dana could log her work in, Claude built a second system of record: POs, receipts, shipments, moves, her own items and templates, with ten matching rules to keep two records honest. | My scope review: it doubled the rules and Dana's data entry. I cut it and made the app the weekly planning layer over BlueTide (ADR-032). |
| **The day the app opened on.** I asked for the real calendar date (ADR-034), though the assignment says to treat Nov 16 as today. | The review against the brief before submitting. The app now opens on the day after the latest count, with See today for the real date (ADR-037). |
| **My rough model was wrong at first.** In the planning chat, Claude's first run took every open customer order out of stock on day one, which made the snow crab look too late. | Caught before the build started. It became rule T22: take an order out on its ship date. |
| **A config file would have broken the deploy.** Claude had added a `pyproject.toml` for tool settings, and on Vercel any `pyproject.toml` replaces `requirements.txt`. | Reading Vercel's build code before deploying. A test now guards it. |
| **The loader wiped data it shouldn't have.** The first writer dropped every field named `source`, including the seeds' provenance text. | The database's NOT NULL check on the first real load. The transaction rolled back, leaving nothing behind. |
| **The chart carried lost sales forward.** After a stockout it showed SHR-1620 at about 218 cases when its 600-case PO lands, instead of about 594. | Reading `projection.py` while planning the cut. Fixed, and pinned by the reconciliation test. |
| **The chart showed "−1,200 cases".** The engine uses negatives to measure a shortage, but a shelf can't hold negative stock. | The screenshots. The chart now stops at zero with an out-of-stock band. |
| **Two lines that contradicted each other.** Late-PO items said "order at least N" and also "you wouldn't need to order". | I noticed it. They now get one instruction. |
| **A design that would have double-counted.** The first plan for matching records with BlueTide's used a date cut-off, but BlueTide's receipts have no date. | A design review against the code. It was matched by document and quantity instead, and later cut entirely. |
| **Edits that silently didn't apply.** A find-and-replace missed because the formatter had reshaped the code, so a screen stopped refreshing. | The browser click-through. Every replacement now checks it matched. |
| **Hover definitions that wouldn't go away.** A shared CSS group class made every definition appear when a card opened. | A screenshot. Every dropdown now has its own named group. |

---

## Run it locally
**Backend** (Python 3.12):
```bash
cd backend && python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
cp .env.example .env                          # paste the Supabase session pooler URL (port 5432) into DATABASE_URL
python3 ../scripts/set_database_password.py   # puts the password in safely (hidden, URL-encoded)
alembic upgrade head                          # create/upgrade tables (RLS on every table)
python -m app.loader.run                      # load data/raw (~2 min; safe to re-run; writes docs/DATA_LOAD_REPORT.md)
uvicorn app.main:app --reload                 # API on http://localhost:8000, docs at /api/v1/docs
```

**Website** (Node 22.12 or newer):
```bash
cd frontend && npm install && npm run dev     # http://localhost:5173 (forwards /api to :8000)
```

**Tests and checks:**
```bash
cd backend && pytest && ruff check . && ruff format --check .   # never touches the real database (SQLite copy, ADR-023)
cd frontend && npm run build && npm run lint && npm run format:check
shasum -a 256 -c data/raw_checksums.sha256    # from the repo root: raw files byte-identical to the client's
python3 scripts/profile_data.py               # independent re-check of the audit's facts
python3 scripts/compare_answer_key.py         # the engine next to my rough model (backend venv)
```

**Deploy:**
- **The project:** one Vercel project from the repo root. `vercel.json` declares the `web` (frontend/) and `api`
  (backend/) services. A push to `main` deploys.
- **Environment variables:** only `DATABASE_URL` (the Supabase *transaction* pooler, port 6543) and
  `APP_ENV=production`. Don't set `AS_OF_DATE`: it pins both the default day and the calendar, and it's meant for
  tests.
- **Migrations** run from a laptop through the session pooler, never on deploy. An additive one runs before the push;
  one that drops something runs after.
- **The daily cron** (`/api/v1/health`, 12:00 UTC) shows under Vercel → Project → Settings → Cron Jobs. Each call is
  logged with actor "Vercel cron": `python ../scripts/check_cron.py`.

---

## Where things are
| | |
|---|---|
| [`docs/BUILD_PROMPT.md`](docs/BUILD_PROMPT.md) | The original spec (later decisions override it where DECISIONS and CLAUDE.md say so) |
| [`CLAUDE.md`](CLAUDE.md) | The short version: boundaries, invariants, code map, live-change playbook |
| [`docs/DECISIONS.md`](docs/DECISIONS.md) | ADR-001 to ADR-037 |
| [`docs/ASSUMPTIONS.md`](docs/ASSUMPTIONS.md) | Every default and its status |
| [`docs/DATA_AUDIT.md`](docs/DATA_AUDIT.md) | The 32 data traps and 17 golden facts |
| [`docs/DATA_LOAD_REPORT.md`](docs/DATA_LOAD_REPORT.md) | What the last laptop load did |
| [`docs/PRIORITIES.md`](docs/PRIORITIES.md) | P0 (done, with the cut items marked), P1, P2 |
| [`docs/PROMPT_LOG.md`](docs/PROMPT_LOG.md) | Every prompt, change and AI mistake |
| [`docs/DEMO_SCRIPT.md`](docs/DEMO_SCRIPT.md) | The 10-minute walkthrough for Dana |
| [`docs/WEEKLY_LOOP.md`](docs/WEEKLY_LOOP.md) | Between uploads (See today), past days and undo, cleaning for future files |
| [`docs/TECH_STACK.md`](docs/TECH_STACK.md) | Every tool, library and config file, and what each part of the backend, frontend and scripts does |
| [`docs/OVERVIEW_FOR_DANA.md`](docs/OVERVIEW_FOR_DANA.md) | The same, in plain English, to read aloud to Dana |
| [`docs/client/`](docs/client/) | The assignment, kickoff transcript, the email to Dana and her replies |
| [`kestrel-bay/`](kestrel-bay/) | The client's original files, untouched (working copies in `data/raw/`) |
| `archive/system-of-record` (git tag) | The cut Phase 6 record-keeping (ADR-032) |