# Tech stack and project map

Every tool, library, config file and folder in this repo: what it is, what it does here, and where it's set up. Read
this to find your way around the code. Why things were decided is in [`DECISIONS.md`](DECISIONS.md) (ADR-001 to
ADR-037). What the app does for Dana is in the [README](../README.md). The rules Claude follows are in
[`CLAUDE.md`](../CLAUDE.md).

Contents:
1. [The project in one minute](#1-the-project-in-one-minute)
2. [Tech stack at a glance](#2-tech-stack-at-a-glance)
3. [Configuration files, one by one](#3-configuration-files-one-by-one)
4. [Environment variables](#4-environment-variables)
5. [Backend (`backend/app/`)](#5-backend-backendapp)
6. [API reference](#6-api-reference)
7. [Database](#7-database)
8. [Frontend (`frontend/src/`)](#8-frontend-frontendsrc)
9. [Scripts (`scripts/`)](#9-scripts-scripts)
10. [Data (`data/`)](#10-data-data)
11. [Tests (`backend/tests/`)](#11-tests-backendtests)
12. [Docs and other folders](#12-docs-and-other-folders)
13. [How it's run, checked and deployed](#13-how-its-run-checked-and-deployed)

---

## 1. The project in one minute

**What it is.** A web app that replaces the Monday spreadsheet of Dana Okafor (VP Purchasing, Kestrel Bay Seafood).
Every Monday she uploads BlueTide's seven CSV exports. The app cleans them, plans every item, and answers two
questions:
- what will run out before a new order can arrive?
- what is she stuck with (expired, stopped selling, inside the six-month line, long at Harbor, overstock)?

**The boundaries** (ADR-032, CLAUDE.md):
- **BlueTide owns every fact** (stock, sales, POs, receipts). Facts enter only through uploaded files, and the app
  never records a transaction.
- **The app stores only two things:** Dana's knowledge (lead times, real PO dates, "I've handled this", item settings,
  cases per pallet, her Harbor table) and logs.
- **The math is deterministic, with no AI in it.** Every number traces back to an uploaded row.

**The dates** (ADR-034, ADR-037):
- The app opens on the **data date**: the day after the latest BlueTide stock count (Mon Nov 16, 2026 with the current
  files).
- **See today** shows Boston's calendar date. Stock between the count and that date is estimated.

**How a request flows:**
```
Browser (React, https://nammu-ai.vercel.app)
  │  /api/v1/...  with X-Actor, X-Request-ID, and X-As-Of when a day other than the default is shown
  ▼
Vercel (one project, two services; vercel.json)
  ├─ /api/*  → "api" service: FastAPI (backend/, app.main:app)
  │             middleware (request id, actor, timing, request log)
  │             → api/v1 router → api/deps.request_rules (which day is shown)
  │             → services/ (database ↔ engine)
  │                 → planning_inputs (BlueTide's data cached per load, Dana's knowledge read fresh)
  │                 → planning/engine.py (pure: no database, no clock, no I/O)
  │                 → presenters (engine results → API shapes)
  │             → JSON (schemas.py)
  └─ /*      → "web" service: the built Vite site (frontend/), index.html for deep links
                         │
                         ▼
Supabase Postgres (us-east-1): BlueTide's cleaned data, Dana's knowledge, logs. RLS on every table.
```

**The weekly upload flow:**
```
Data page → POST /imports → PUT each file into a slot → POST /check (a dry run: rules + second check, writes nothing)
          → POST /load with the check's one-time code → loader/write.py (one transaction) → a new load run
```

---

## 2. Tech stack at a glance

### Languages and runtimes
| What | Version | Where it's set | Used for |
|---|---|---|---|
| Python | 3.12 (3.12.12 locally, `/opt/homebrew/bin/python3.12`) | `backend/.python-version` | The API, the loader, the planning engine, the scripts and the tests |
| TypeScript | 5.9.3, strict | `frontend/tsconfig*.json` | The website |
| Node.js | 22.x (22.12 or newer) | `frontend/package.json` → `engines` | Building and running the website's tooling |
| SQL (Postgres) | Supabase's managed Postgres | migrations in `backend/migrations/versions/` | The database |

### Backend runtime libraries (`backend/requirements.txt`, all pinned)
| Library | Version | What it does here |
|---|---|---|
| **FastAPI** | 0.165.0 | The HTTP API: routers in `app/api/v1/`, dependency injection (`Depends`), and the OpenAPI docs at `/api/v1/docs` (ADR-001) |
| **uvicorn[standard]** | 0.54.0 | The ASGI server for local development (`uvicorn app.main:app --reload`). On Vercel, the platform runs the app itself |
| **SQLAlchemy** | 2.1.9 | The ORM and query layer (typed 2.x style): table models in `app/db/models.py`, engine and sessions in `app/db/session.py` |
| **Alembic** | 1.20.1 | Schema migrations, run by hand from a laptop (`alembic upgrade head`, ADR-015) |
| **Pydantic** | 2.14.4 | Request and response models (`app/api/v1/schemas.py`). They validate input and generate the OpenAPI schema |
| **pydantic-settings** | 2.16.3 | Typed environment settings read from env vars or `backend/.env` (`app/config/settings.py`) |
| **psycopg[binary]** | 3.3.9 | The Postgres driver (psycopg 3). URLs are rewritten to `postgresql+psycopg://` automatically |
| **python-json-logger** | 4.2.0 | One JSON object per log line on stdout, so Vercel's log viewer can filter by request id or actor (`app/logging_setup.py`) |
| **tzdata** | 2026.6 | The IANA timezone database for `zoneinfo`, so Boston's date (`America/New_York`) works on Vercel images without `/usr/share/zoneinfo` |

### Backend development tools (`backend/requirements-dev.txt`)
| Tool | Version | What it does here |
|---|---|---|
| **pytest** | 9.2.0 | The test runner (`pytest` from `backend/`; settings in `pytest.ini`) |
| **httpx2** | 2.16.2 | The transport behind FastAPI/Starlette's `TestClient`, used by the API tests |
| **ruff** | 0.17.6 | The linter and the formatter in one tool (`ruff check .` and `ruff format --check .`; settings in `ruff.toml`) |

### Python standard library, used on purpose
| Module | Why |
|---|---|
| `csv` | Reads BlueTide's exports as exact strings. pandas was rejected because it silently "fixes" values: it strips codes, turns blanks into NaN and drops leading zeros (ADR-019) |
| `decimal` | Quantities and money stay exact through the loader (invariant 6) |
| `zoneinfo` | Boston's calendar date (`config/clock.py`) |
| `gzip` + `json` | Each load keeps a compressed copy of its seven files (`load_inputs`, about 0.36 MB a load; ADR-035) |
| `dataclasses` | The planning engine's inputs and outputs (`planning/types.py`), and `BusinessRules` |
| `hashlib` | Row hashes, the rules fingerprint logged with every computation, and the raw-file checksum test |

### Frontend runtime libraries (`frontend/package.json` → `dependencies`, pinned)
| Library | Version | What it does here |
|---|---|---|
| **React** + **react-dom** | 18.3.1 | The UI |
| **React Router** | 7.18.7 | Page routes (`App.tsx`, `BrowserRouter` in `main.tsx`); old paths redirect to their new pages |
| **TanStack Query** | 5.108.4 | Every API call: loading, error and retry states, and the cache. One hook per endpoint in `api/queries.ts`. Refetch on window focus is off |
| **Recharts** | 3.11.1 | The 26-week stock chart on the item page (`components/ProjectionChart.tsx`) |
| **date-fns** | 4.4.0 | Date formatting ("Mon Dec 14", "in 4 weeks") in `lib/dates.ts`, `lib/format.ts`, the chart and the item page |

### Frontend development tools (`frontend/package.json` → `devDependencies`)
| Tool | Version | What it does here |
|---|---|---|
| **Vite** | 8.3.8 | The dev server (port 5173, proxies `/api` to `:8000`) and the production build (`vite.config.ts`) |
| **@vitejs/plugin-react** | 6.3.0 | React support in Vite (JSX, fast refresh) |
| **Tailwind CSS** + **@tailwindcss/vite** | 4.3.5 | Utility CSS. v4 runs through its Vite plugin, so there's no PostCSS config. Design tokens are in `src/styles/index.css` (`@theme`) |
| **TypeScript** | 5.9.3 | Type checking (`tsc -b`) before every build |
| **ESLint** | 10.15.0 | Linting (`npm run lint`), flat config in `eslint.config.js` |
| **@eslint/js** | 10.0.1 | ESLint's recommended JavaScript rules |
| **typescript-eslint** | 8.74.0 | TypeScript-aware ESLint rules and parser |
| **eslint-plugin-react-hooks** | 7.1.1 | The rules of hooks (hooks at the top level, complete effect dependencies) |
| **eslint-plugin-react-refresh** | 0.5.8 | Warns when a file exports things that break fast refresh |
| **eslint-config-prettier** | 10.1.8 | Turns off ESLint's formatting rules, so Prettier alone owns formatting |
| **globals** | 17.14.0 | Browser global names for ESLint |
| **Prettier** | 3.10.1 | The formatter (`npm run format`, `npm run format:check`); settings in `.prettierrc.json` |
| **@types/react**, **@types/react-dom** | 18.3.32, 18.3.7 | Type definitions for React 18 |

### Hosting and services
| Service | What it does here | Where it's set up |
|---|---|---|
| **Vercel** | Hosts the website and the API as **one project with two services** (Services, beta). Region `iad1`, next to Supabase. A push to `main` deploys both. A daily cron calls `/api/v1/health` at 12:00 UTC so Supabase never pauses (ADR-002) | `vercel.json` (root); env vars in Vercel → Settings |
| **Supabase** | Managed Postgres in us-east-1. The **session pooler** (port 5432) is for migrations and the laptop loader; the **transaction pooler** (port 6543) is for the deployed API. Row-level security is on for every table | `DATABASE_URL`; `backend/migrations/` |
| **GitHub** | The repo. Pushing to `main` triggers Vercel's deploy | – |
| **Google Fonts** | Atkinson Hyperlegible Next, a typeface designed so every digit is unambiguous (BUILD_PROMPT §9.1) | `frontend/index.html`, `--font-sans` in `src/styles/index.css` |

### Used while building, but not part of the app
- **Claude Code** (implementation) and **Claude in claude.ai** (planning, the data audit, the scope review). See the
  README's "How I used AI" and `docs/PROMPT_LOG.md`.
- **puppeteer-core + the local Google Chrome** for headless click-throughs and the README screenshots (1280 and 375 px).
  The scripts live in a scratch folder outside the repo, so they aren't a dependency.

---

## 3. Configuration files, one by one

### Repo root
| File | What it does |
|---|---|
| `vercel.json` | **The only Vercel config** (a test guards that there's one). It declares two services: `web` (root `frontend/`, every path rewritten to `index.html` for deep links) and `api` (root `backend/`, entrypoint `app.main:app`). It sends `/api/(.*)` to the API with the path intact and everything else to the website. It pins region `iad1` and sets the daily health cron |
| `.gitignore` | Keeps out secrets (`.env`, `.env.*`, except `.env.example`), Python caches (`.venv/`, `__pycache__/`, `.pytest_cache/`, **`.ruff_cache/`**, `.mypy_cache/`), Node output (`node_modules/`, `dist/`, `.vite/`, `.vercel/`), editor files, and `docs/screenshots/` (per-phase screenshots kept locally) |
| `.gitattributes` | `data/raw/*.csv` and `kestrel-bay/**/*.csv` are `-text`, so git never changes their CRLF line endings. The raw files must stay byte-identical to what Kestrel Bay sent |
| `README.md` | What the app does, how it works, assumptions, how to run it |
| `CLAUDE.md` | The short version of the spec: boundaries, invariants, a code map, commands and the live-change playbook. Where it differs from the spec (`docs/BUILD_PROMPT.md`, see [§12](#12-docs-and-other-folders)), CLAUDE.md wins |

### `backend/`
| File | What it does |
|---|---|
| `.python-version` | `3.12`. Vercel picks the Python version from it (a test checks it's major.minor only) |
| `requirements.txt` | The runtime dependencies, pinned. **Vercel installs exactly these.** Comments sit on their own lines (a test checks), because some parsers misread trailing comments |
| `requirements-dev.txt` | pytest, httpx2 and ruff. Installed locally only |
| **`ruff.toml`** | ruff's lint and format settings: line length 110, target `py312`; `migrations/versions` is excluded (autogenerated, reviewed by hand). Rules: `E`/`F` (errors), `I` (import order), `UP` (modern syntax), `B` (likely bugs), `SIM` (simplifications). `B008` is ignored because FastAPI's `Depends(...)` default arguments are the documented pattern, and tests may have long lines (`E501`). ruff writes its cache to `backend/.ruff_cache/` (gitignored) |
| `pytest.ini` | `testpaths = tests`, `pythonpath = .`, `-ra --strict-markers`, and the `db` marker (tests that need a real Postgres via `DATABASE_URL_TEST`; skipped when it isn't set) |
| `alembic.ini` | Where the migrations live and how they're named (`<rev>_<slug>`). **No database URL in it:** `migrations/env.py` reads `DATABASE_URL` through `app.config.settings`, so the password never sits in a committed file |
| `migrations/env.py` | Alembic's runner: it loads the app's models and settings, then runs migrations against the database (online) or prints their SQL (offline, `--sql`) |
| `migrations/script.py.mako` | The template for a new migration file |
| `.env.example` | Every setting, documented (a test checks). Copy it to `backend/.env` (gitignored) |

**Why there's no `pyproject.toml`:** Vercel treats any `backend/pyproject.toml` as *the* dependency list and would
then ignore `requirements.txt`. So pytest and ruff are configured in their own files, and
`tests/unit/test_deploy_config.py` fails if a `pyproject.toml` without a `[project]` table appears.

### `frontend/`
| File | What it does |
|---|---|
| `package.json` | Dependencies (pinned), `engines.node = 22.x`, and the scripts: `dev`, `build` (`tsc -b && vite build`), `preview`, `typecheck`, `lint`, `format`, `format:check` |
| `package-lock.json` | The exact dependency tree, so every install builds the same thing |
| `vite.config.ts` | The React and Tailwind plugins. The dev server is on port 5173 (strict) and proxies `/api` to `http://localhost:8000`, the same relative URLs as production |
| `tsconfig.json` | A solution file that points at the two configs below |
| `tsconfig.app.json` | The app's compiler settings: ES2022, `strict`, `noUncheckedIndexedAccess`, `noUnusedLocals`/`Parameters`, `noFallthroughCasesInSwitch`, `verbatimModuleSyntax`, `jsx: react-jsx`, `noEmit` (Vite does the emitting) |
| `tsconfig.node.json` | The same strictness, for `vite.config.ts` only |
| `eslint.config.js` | Flat config: JS recommended + typescript-eslint recommended + Prettier, the react-hooks rules, and react-refresh's `only-export-components` (a warning) |
| `.prettierrc.json` | `printWidth: 100`, double quotes, trailing commas everywhere |
| `.prettierignore` | `dist`, `node_modules`, `package-lock.json` |
| `.env.example` | Documents the optional `VITE_API_BASE_URL`. Leave it unset: the site calls its own `/api/v1` |
| `index.html` | The page shell: meta tags, the favicon, the Google Fonts link, and `<div id="root">` + `src/main.tsx` |
| `public/favicon.svg` | The tab icon |
| `src/vite-env.d.ts` | Types for Vite's `import.meta.env` (the optional `VITE_API_BASE_URL`) |

### `data/`
| File | What it does |
|---|---|
| `raw_checksums.sha256` | SHA-256 of every original in `kestrel-bay/` and its working copy in `data/raw/` and `docs/client/`, side by side. Check with `shasum -a 256 -c data/raw_checksums.sha256` from the root; a test runs it too |
| `reference/README.md` | What each seed file holds and how the loader treats it (see [§10](#10-data-data)) |

---

## 4. Environment variables

| Variable | Where | Default | Meaning |
|---|---|---|---|
| `DATABASE_URL` | backend (`.env` locally; Vercel) | empty | The Supabase URL. Locally, the **session pooler** (5432); on Vercel, the **transaction pooler** (6543). Empty means "not configured": the API still starts, and health says `db: "not_configured"`. Set the password with `scripts/set_database_password.py` |
| `AS_OF_DATE` | backend | unset | **For tests only.** It pins both the default day and Boston's calendar date. Never set it on Vercel. `tests/conftest.py` sets it to 2026-11-16 |
| `CORS_ORIGINS` | backend | `http://localhost:5173` | Comma-separated browser origins allowed to call the API (trailing slashes are stripped) |
| `LOG_LEVEL` | backend | `INFO` | `DEBUG`, `INFO`, `WARNING` or `ERROR` |
| `APP_ENV` | backend | `local` | `production` on Vercel: internal error details are hidden from responses (they still go to the logs) |
| `VERCEL_GIT_COMMIT_SHA` / `GIT_COMMIT` | backend | empty | The running commit, shown as `version` in health and recorded on load runs. Vercel sets the first automatically |
| `VERCEL` | backend | empty | Vercel sets `1` inside its functions. The API then keeps a small connection pool (1 + 2) |
| `DATABASE_URL_TEST` | backend tests | unset | Only for tests marked `db` (a real Postgres). Not used by the normal suite |
| `VITE_API_BASE_URL` | frontend | unset | Points a local website at another API. Vite exposes only `VITE_*` variables to the browser, so the database URL can never reach the bundle |

---

## 5. Backend (`backend/app/`)

The backend is four layers with one direction of travel:

**api → services → planning (pure) and loader (pure until `write.py`) → db**

### Entry point and cross-cutting
| File | What it does |
|---|---|
| `main.py` | The FastAPI app factory (`create_app()`, plus the `app` Vercel and uvicorn run). It wires JSON logging, the request-context middleware, CORS, the error envelope and the `/api/v1` routers. It holds no business logic, and logs "api starting" with the rules fingerprint and a redacted database URL |
| `middleware.py` | Runs on every request: it assigns a request id (reusing a safe incoming `X-Request-ID`), reads the actor (`X-Actor`), times the request, writes a `request_log` row, and returns the error envelope if something escapes |
| `errors.py` | The one error shape every failure uses: `{"error": {"code", "message", "request_id"}}`. `AppError(status, code, message)` raises it. Messages are plain English for Dana |
| `logging_setup.py` | JSON log lines with `request_id` and `actor` on each (logging layer 1 of 4) |

### `config/`
| File | What it does |
|---|---|
| `settings.py` | Environment settings (infrastructure only): `get_settings()` is cached. It normalizes Supabase URLs to psycopg 3 and treats a blank `AS_OF_DATE` as unset |
| `business_rules.py` | **Every tunable business number, in one file** (invariant 3). Each field carries a plain-English explanation and its source, which `GET /settings` shows verbatim. Among them: the six-month line, overstock and Harbor-long weeks, the Harbor pallet rate ($30), dormant days, the selling-rate and season windows, the projection horizon, the "order this week / soon" thresholds, default lead time, cushion and cycle, `raw_rows_keep_loads` (8), `history_keep_days` (365), and the stale-data thresholds (7 and 14 days). Its helpers: `server_today()` (Boston's date, or `AS_OF_DATE`), `default_day()` (the latest data date, ADR-037), `rules_for()` (the rules for a request), `rules_for_load()` (the rules for a load) and `data_date_of()` |
| `clock.py` | **The only place a business date is read from the clock** (`business_today("America/New_York")`). A test fails if business code anywhere else calls the clock |

### `db/`
| File | What it does |
|---|---|
| `models.py` | Every table, in four layers with different lifetimes (see [§7](#7-database)). `RAW_LAYER`, `CLEAN_LAYER`, `APP_LAYER` and `LOGGING_LAYER` list them; `DROPPED_IN_0006` lists the cut tables so a test can prove they stay gone |
| `session.py` | One lazily created engine per process, and `get_db` (one session per request, always closed). The pool is 1 + 2 on Vercel and 5 + 5 locally, with `pool_pre_ping` and `prepare_threshold=None` (prepared statements break behind the transaction pooler). `use_engine()` lets tests and local previews point the app at SQLite |
| `sql.py` | `utc_now()`: the database's wall clock (`clock_timestamp()` on Postgres) for log and audit timestamps |

### `api/`
| File | What it does |
|---|---|
| `deps.py` | `request_rules`: the business rules for this request. No day named → the latest load's data date (`default_day`); `X-As-Of` or `?as_of=` → that day, from a year back to today (out of range → a plain-English 422). A day before the latest count is a **past day**, rebuilt from the load current then. `edit_rules` adds the past-day lock: a change on a past day is refused (409 `past_day_read_only`) without `X-Past-Edit: confirmed` |
| `v1/__init__.py` | Collects every v1 router into `api_router`; `main.py` mounts it at `/api/v1` |
| `v1/health.py` | Health, the default day, Boston's date and the count's age |
| `v1/items.py` | The Monday screen, the item drill-down, handled notes and item settings |
| `v1/suppliers.py` | Supplier lead times and cushions, and the real arrival date of a PO line |
| `v1/purchase_orders.py` | On the way: BlueTide's open PO lines, read only |
| `v1/imports.py` | The weekly upload (start, add files, check, load, discard) and undo of the last load |
| `v1/exports.py` | CSV downloads for Excel; each download is recorded on Activity |
| `v1/harbor.py` | The Harbor storage cost and Dana's saved table |
| `v1/activity.py` | Data notes, the audit log, imports, events, load runs, the settings list, and browser error reports |
| `v1/schemas.py` | Every request and response model (Pydantic v2). `frontend/src/api/types.ts` mirrors it field for field |

### `services/` (the only layer that touches both the database and the engine)
| File | What it does |
|---|---|
| `planning_inputs.py` | Builds the engine's inputs. `inputs_from_dataset` works from the loader's clean dataset with no database (golden tests, scripts). `build_context` works from the database: BlueTide's data is cached per load run, and Dana's knowledge is read fresh on every request. It also finds the load for a past day (`load_for_day`), the latest load, and the history window |
| `planning_service.py` | Database → engine inputs → engine → API responses: the plan, the item page, On the way. Computed on every request (about 60 ms for all items), with the item count, timing, counts by status and the rules fingerprint logged |
| `presenters.py` | Pure mapping from engine results to API shapes. It **assembles the Monday screen**: which items go in which section, in what order, and the summary sentences. It never changes a number |
| `import_service.py` | Weekly uploads (ADR-029): files into slots (one per request, under Vercel's 4.5 MB cap), the check (a dry run with blockers and warnings, the merged sales history and the second check), the load with a one-time code, and undo. It refuses non-CSV files and reads Excel's Windows-1252 CSVs with a warning |
| `export_service.py` | Each CSV download, built from the same service as its screen. UTF-8 with a byte-order mark, ISO dates, numbers without units plus a unit column, statuses in Dana's words |
| `harbor_service.py` | Harbor cost: stock at Harbor in the count behind the day shown × Dana's cases per pallet → pallets → dollars a month; her saved table |
| `health_service.py` | Pings the database and reads the latest load, the history window and the viewable counts. It never raises, so health always answers |
| `audit.py` | Writes `audit_log` rows **in the same session as the change** (both commit or neither does), `event_log` rows, and the current actor |
| `housekeeping.py` | `clean_activity`: removes test and setup noise from the logs in one transaction (`TEST_ACTORS`), with a dry run first |

### `planning/` (the pure engine: no database, no clock, no I/O)
| File | What it does |
|---|---|
| `types.py` | The engine's input and output dataclasses (`PlanningInputs`, `ItemPlan`, `Scenario`, `BreakdownRow`, `PlanResult`, …) |
| `engine.py` | The entry point: `plan(inputs, rules) -> PlanResult`. For every item it computes on hand, promised orders, supply (dated and late), seasonal demand, the projection, the status, "order at least", the late-PO what-if, the stuck list and the trust strip |
| `supply.py` | Sellable stock (sellable location, not expired, not on hold or damaged) and incoming POs on a re-derived arrival date (never earlier than order date + the real lead time). Late POs, POs due since the upload and passed dates are not counted |
| `demand.py` | The selling rate over the last 8 weeks (stockout days left out), times what the season does next |
| `seasonality.py` | The month-by-month season index per category, computed from a year of real demand |
| `projection.py` | The day-by-day run-out, the status (Out of stock, Too late, Overdue, Order this week, Order soon, Fine), the shortage and when stock comes back, and the estimate between the count and the day shown |
| `ordering.py` | "Order at least": enough to cover from the new order's arrival until next Monday's order could arrive, plus the cushion |
| `stuck.py` | What she's stuck with, lot by lot: Expired › Stopped selling › Inside six-month line › Long at Harbor › Overstock |
| `storage.py` | Harbor pallets per lot (a part pallet is charged whole) and dollars a month (A47) |
| `explain.py` | The numbers-only "why" (`breakdown`, one `BreakdownRow` per number, each linked to its source table) and the one instruction for items only a late PO would cover (ADR-033) |
| `calendar.py` | Pure date arithmetic: month adding, Easter, season bands |

### `loader/` (BlueTide's CSVs → clean tables)
Pure until `write.py`. The order is set in `pipeline.py`: vendors → items → customers → locations → sales → POs →
inventory → prices.

| File | What it does |
|---|---|
| `read_raw.py` | Reads the seven exports as exact strings with the `csv` module (CRLF, nothing trimmed or guessed) |
| `reference.py` | Reads the seeds in `data/reference/`. A bad seed row **stops** the load with the file and line, because a silently ignored lead time would be worse than a failed load |
| `normalize.py` | Small parsers (dates, numbers, codes, lead times, pack sizes). Each says what it changed, so the caller can log it |
| `classify.py` | What kind of sale a line is (real demand, transfer, sample, credit, cancelled, one-off) and whether an item is alive (active, dormant, discontinued, legacy ZZ) |
| `convert.py` | Plans each item in its selling unit (cases or pounds) with the checked pack sizes, and keeps the original quantity next to it |
| `rules.py` | **The 32 cleaning rules, T01–T32**, one builder per file. Each names its trap ID in a comment and in the data note it logs. `drop_repeats` handles rows that appear twice in any file (T32) |
| `pipeline.py` | Runs every rule in order and returns the clean dataset plus its data notes (pure) |
| `check.py` | **The second check** (ADR-036): six checks on the finished data with their own simpler logic (unique, references, one stock night, sane values, every raw row accounted for, a stock recount from the raw file). A blocking failure stops the load |
| `accumulate.py` | Merges the uploaded sales file with the stored history by order + line (the new file wins), so a few weeks' export never loses the year the season needs (A50) |
| `history.py` | Reads an earlier load's files back, from raw rows (newest 8 loads) or from the compressed `load_inputs` copy (a year) |
| `write.py` | Stores one load **in one transaction**: raw rows, the rebuilt clean layer, data notes and the load run. It never truncates Dana's tables, and it prunes raw rows beyond 8 loads and copies beyond a year |
| `report.py` | Writes `docs/DATA_LOAD_REPORT.md` after a laptop load (what came in, what was done to it, per file and per trap) |
| `run.py` | The command line: `python -m app.loader.run` (load `data/raw` into `DATABASE_URL`) or `--dry-run` (run every rule and write the report, touching no database) |
| `types.py` | The loader's shapes: raw records in; clean rows and issues out |

### `migrations/versions/` (Alembic, run by hand through the session pooler)
| Migration | What it does |
|---|---|
| `0001_initial_schema` | All four layers (raw, clean, app, logging), with RLS on every table |
| `0002_dana_records` | Phase 6 record-keeping: suppliers, items, POs, a stock ledger (ADR-026/027; later cut) |
| `0003_shipments` | Phase 6 shipments and stock moves (ADR-028; later cut) |
| `0004_imports` | Website uploads and their files (ADR-029) |
| `0005_harbor_storage` | Cases per pallet per item, and Dana's saved Harbor rows (ADR-031) |
| `0006_bluetide_stays_the_record` | **Drops the 12 Phase 6 tables** (ADR-032). The code is on the git tag `archive/system-of-record` |
| `0007_weekly_uploads` | Handled notes dated in business time; sales lines that accumulate |
| `0008_load_history` | `load_inputs` (each load's files for a year) and the undo columns (ADR-035) |

Order matters on deploy: an additive migration runs before the push; one that drops something runs after the new code
is live.

---

## 6. API reference

Everything is under `/api/v1`. Interactive docs are at `/api/v1/docs`.

| Method | Path | What it does |
|---|---|---|
| GET, HEAD | `/health` | Up? Database reachable? `as_of` (the default day), `calendar_today`, the count, its age, the history window, the version |
| GET | `/dashboard` | Everything the Monday screen shows |
| GET | `/items` | Every item with its status |
| GET | `/items/{item_code}` | One item's full "why" (`shr-1620 ` finds SHR-1620) |
| POST | `/items/{item_code}/handled` | "I've handled this", with an optional quantity and date |
| DELETE | `/handled/{note_id}` | Clear a handled note |
| PATCH | `/items/{item_code}/settings` | Item settings: lifecycle override, cushion override, cases per pallet, a note |
| GET | `/vendors` | Suppliers: BlueTide's lead time next to Dana's |
| PATCH | `/vendors/{vendor_code}` | Change a lead time, cushion or order cycle |
| GET | `/purchase-orders` | On the way: open BlueTide PO lines, our date and BlueTide's |
| PATCH | `/purchase-orders/{po_no}/lines/{line_no}` | Set or clear a PO line's real arrival date |
| GET, POST | `/imports` | List recent imports; start one |
| GET, DELETE | `/imports/{upload_id}` | One import; discard it |
| PUT | `/imports/{upload_id}/files/{slot}` | Upload one file into its slot (raw CSV body) |
| POST | `/imports/{upload_id}/check` | The dry run: what would change, blockers, warnings, the second check |
| POST | `/imports/{upload_id}/load` | Load it, with the check's one-time code |
| GET, POST | `/loads/undo` | What undo would do; undo the last load |
| GET | `/exports/{name}.csv` | `order-list`, `stuck-list`, `purchase-orders`, `data-notes`, `harbor-storage` |
| GET | `/harbor-storage` | What's at Harbor, pallets, dollars a month, her table |
| POST | `/harbor-storage/rows` | Add lines to her table |
| DELETE | `/harbor-storage/rows/{row_id}` | Remove a row |
| GET | `/data-issues/summary` | What we cleaned up, grouped by trap |
| GET | `/data-issues` | The individual data notes, with the original CSV values |
| GET | `/audit-log` | Who changed what, before and after |
| GET | `/activity/imports` | Imports for the Activity page |
| GET | `/events` | The event log |
| GET | `/load-runs` | Every load run and its summary |
| GET | `/settings` | Every business rule, with its explanation and source |
| POST | `/client-events` | Browser error reports, written to `event_log` |

**Headers and parameters the website sends:**
- `X-Actor` (the name typed in, for the audit log);
- `X-Request-ID` (so a browser error and the server's log line share one reference);
- `X-As-Of` (the day shown, when it isn't the default);
- `X-Past-Edit: confirmed` (a change on a past day, after the four-box warning).

A plain download link can't send headers, so downloads use `?as_of=` and `?by=` instead.

---

## 7. Database

Supabase Postgres, created and changed only by Alembic, with row-level security on every table. The tables come in
four layers (`app/db/models.py`); a test checks that every table belongs to exactly one:

| Layer | Tables | Lifetime and who writes it |
|---|---|---|
| **Raw** | `raw_rows` | Every CSV row exactly as exported (JSON, untrimmed). Written by the loader, never edited; kept for the newest 8 loads. Every number on screen traces back to one |
| **Clean** | `vendors`, `items`, `item_aliases`, `customers`, `locations`, `inventory_lots`, `sales_lines`, `purchase_order_lines`, `prices`, `stockout_periods`, `excluded_orders` | BlueTide's data after cleaning. **Rebuilt by every load**; each row points back to its raw row |
| **App** (Dana's knowledge) | `vendor_settings`, `item_settings`, `po_eta_overrides`, `handled_flags`, `harbor_storage_rows`, `uploads`, `upload_files` | **Never truncated by a load**, and no foreign keys into the clean layer (a test checks both). Vendor seeds are inserted only if missing |
| **Logging** | `load_runs`, `load_inputs`, `data_issues`, `audit_log`, `event_log`, `request_log` | Load summaries kept forever; `load_inputs` (gzip copies) for a year; data notes with their raw rows (8 loads); audit, events and requests as they happen |

---

## 8. Frontend (`frontend/src/`)

### Entry and routes
| File | What it does |
|---|---|
| `main.tsx` | Providers only: TanStack Query (with failed reads reported to `/client-events`, refetch on focus off) and React Router's `BrowserRouter` |
| `App.tsx` | The routes. Every page shares the header and the date strips; the item page is lazy-loaded (it carries the chart) |

| Route | Page |
|---|---|
| `/` | `MondayPage` |
| `/items/:code` | `ItemPage` |
| `/on-the-way` | `OnTheWayPage` (`/purchase-orders/*` redirects here) |
| `/suppliers` | `LeadTimesPage` (`/lead-times` redirects here) |
| `/harbor` | `HarborPage` |
| `/data` | `DataPage` (`/data-notes` redirects here) |
| `/activity` | `ActivityPage` |
| `*` | `NotFoundPage` (`/shipments/*` and `/items` redirect to `/`) |

### `api/`
| File | What it does |
|---|---|
| `client.ts` | **The one place the website talks to the API.** It sends `X-Actor`, `X-Request-ID`, `X-As-Of` (when a day is picked) and `X-Past-Edit` (on unlocked past-day changes), and turns the error envelope into an `ApiError` with the server's reference id |
| `queries.ts` | One TanStack Query hook per endpoint, plus the mutations for Dana's edits (each refreshes what it affects) |
| `health.ts` | `useHealth()`: the first call every page makes (the default day, Boston's date, the count, the history window). It retries, because a sleeping server can take a while |
| `types.ts` | TypeScript mirrors of `schemas.py`, field for field |

### `pages/`
| File | What Dana does there |
|---|---|
| `MondayPage.tsx` | Reads the two answers: the summary line, the tiles, "What to order" grouped by status, "What you're stuck with", and what isn't counted |
| `ItemPage.tsx` | Reads one item's numbers-only why, the 26-week chart, every lot, promised orders, what's on the way and what's late; sets a PO's date; marks it handled |
| `OnTheWayPage.tsx` | BlueTide's open PO lines, late ones first, with "Set real date" |
| `LeadTimesPage.tsx` | The Suppliers page: lead time and cushion per supplier, in weeks |
| `HarborPage.tsx` | Types cases per pallet; sees pallets and dollars a month; keeps a table to download |
| `DataPage.tsx` | The weekly upload, undo, past uploads, the second check and the data notes |
| `DataNotesPage.tsx` | "What we cleaned up and why", by problem, with the original rows (shown inside the Data page) |
| `ActivityPage.tsx` | Imports, downloads and changes, newest first. Nothing editable |
| `NotFoundPage.tsx` | A mistyped link: a plain message and a way back |

### `components/`
| File | What it does |
|---|---|
| `AppHeader.tsx` | The top bar: the day shown, the count and its age, **See today**, the page links, View as of, and who's using the app. `DateBanners` holds the strips: past day (read only / editing), today (with the stale-data warning), another day |
| `PastEditDialog.tsx` | The four-box warning before editing a past day |
| `OrderRow.tsx` | One item card in "What to order": closed it's a summary; opened it shows the short facts and the actions |
| `StatusGroup.tsx` | One status as its own dropdown group, with what the status means |
| `RunwayBar.tsx` | The runway bar: how long stock lasts, when a new order lands, and the cushion |
| `ProjectionChart.tsx` | The 26-week stock chart (Recharts): confirmed plan, the late-PO best case, out-of-stock bands, season bands |
| `StuckList.tsx` | "What you're stuck with", grouped by worst problem, with dollars at cost |
| `StatusChip.tsx` | Status labels: traffic-light colour + icon + words, never colour alone |
| `SetPoDate.tsx` | "Set real date" for a PO line |
| `MarkHandledDialog.tsx` | "I've handled this", with an optional quantity and date |
| `HandledNoteView.tsx` | A handled note on a card or the item page, and a hint when BlueTide has caught up |
| `ImportPanel.tsx` | One upload in progress: slots → check → load |
| `SecondCheck.tsx` | The six checks' results, on the Data page and in an upload's check |
| `UndoLoad.tsx` | "Undo the last load", with a confirm box |
| `DownloadLink.tsx` | "Download for Excel": a plain link that adds `?as_of=` and `?by=` |
| `Term.tsx` | A word with a plain-English definition on hover or focus |
| `ActorPrompt.tsx` | "Who's using this?": asked once, remembered on this device |
| `Dialog.tsx`, `Disclosure.tsx` | An accessible dialog (native `<dialog>`) and an open/close section (native `<details>`) |
| `QueryState.tsx`, `LoadingState.tsx`, `ErrorState.tsx`, `ColdStartNotice.tsx` | Shared loading, error (with a reference id and retry) and "the server is waking up" states |
| `Toast.tsx` | The short message after an edit ("Arrival date saved") |

### `lib/`
| File | What it does |
|---|---|
| `viewDate.ts` | The day being viewed (null = the default day), kept for this tab in sessionStorage, plus the in-memory "editing a past day" switch. Changing it resets every query except health |
| `editLock.ts` | `useEditLock()`: edit controls are off on a past day until it's unlocked; `countFor()` finds the count behind a day |
| `actor.ts` | The name sent as `X-Actor` (defaults to "Dana"), kept in localStorage |
| `dates.ts` | Business dates in and out ("YYYY-MM-DD" → "Mon Dec 14", "Monday, November 16, 2026") |
| `format.ts` | Units always spelled out, whole cases or pounds, money, "in 4 weeks", and the count's age |
| `names.ts` | Sentence case for BlueTide's all-caps descriptions, keeping codes and sizes |
| `reportError.ts` | Sends unexpected browser errors to `/client-events`. It never throws and never floods |
| `ui.ts` | Shared class names for inputs and buttons |
| `useShowAfter.ts` | True once something has stayed true for N ms (the cold-start notice after 3 s) |

### `styles/index.css`
The global styles and design tokens (Tailwind v4 `@theme`). Each `--color-*` becomes a utility (`bg-hull`,
`text-ink`, …): ice (page), hull (cards), ink (text), fog (secondary text), rope (borders), and the traffic lights red,
yellow, green and grey with their tints. The font is Atkinson Hyperlegible Next.

---

## 9. Scripts (`scripts/`)

Run them from the repo root or `backend/` as shown; the ones that need the app use the backend's virtualenv.

| Script | What it does | Touches the database? |
|---|---|---|
| `profile_data.py` | Re-derives the data-audit facts straight from the raw CSVs, independently of the loader (`python3 scripts/profile_data.py`) | No |
| `compare_answer_key.py` | Prints the engine's results next to the rough model from planning (BUILD_PROMPT §7) | No |
| `set_database_password.py` | Puts the Supabase password into `backend/.env`, hidden as you type and URL-encoded | No (edits `.env`) |
| `check_cron.py` | When Vercel's daily cron last called the API (logged as actor "Vercel cron") | Reads |
| `clean_activity.py` | Clears test and setup noise from the logs (`services/housekeeping.py`). A dry run unless `--apply`; `--loads` names setup loads to remove | Writes (only with `--apply`) |
| `reencode_load_copies.py` | Rewrites stored `load_inputs` with the current encoder, only where the rows come back identical. A dry run unless `--apply` | Writes (only with `--apply`) |

Plus the loader's command line, `python -m app.loader.run` (from `backend/`, see [§5](#loader-bluetides-csvs--clean-tables)).

---

## 10. Data (`data/`)

| Path | What it is |
|---|---|
| `raw/bluetide_*.csv` | Byte-identical working copies of the seven BlueTide exports: customers, inventory on hand, items, price list, purchase orders, sales lines, vendors. **Never modified**; all cleaning happens in code and is logged as data notes |
| `raw_checksums.sha256` | Proves the copies match the originals in `kestrel-bay/` |
| `reference/pack_sizes.csv` | Pounds per case for each item, checked by a person (T09/T10) |
| `reference/vendor_settings_seed.csv` | Dana's lead time, cushion and order cycle per stock supplier. Inserted only if a vendor has no row yet, so her edits in the app are never overwritten |
| `reference/vendor_types.csv` | Stock supplier, fresh supplier, service provider or legacy (only stock suppliers are planned; T28) |
| `reference/locations.csv` | Which locations are sellable, third-party (Harbor), or may come back (QA hold) (T11) |
| `reference/stockout_periods.csv` | Known stockout windows, left out of the selling rate (T23) |
| `reference/excluded_orders.csv` | One-off orders that aren't real demand (T20) |

Every load stores a copy of the reference seeds on its load run, and the website's import uses the last copy
(ADR-029).

---

## 11. Tests (`backend/tests/`)

**371 tests.** They never touch Supabase:
- `tests/conftest.py` blanks `DATABASE_URL` and pins `AS_OF_DATE=2026-11-16` before any app module loads;
- API tests run on an in-memory SQLite copy of the **real** data, loaded by the **real** loader writer once per session
  and copied per test (ADR-023).

| Folder / file | What it covers |
|---|---|
| `conftest.py` | The isolation above, and fresh config caches for every test |
| `unit/loader/` | One test per data trap: items and inventory (`test_items_and_inventory_rules.py`); sales, POs, vendors and prices (`test_sales_po_vendor_rules.py`); parsers and the seed files; the sales merge (`test_accumulate.py`); repeated rows (`test_repeated_rows.py`, T32); and the second check (`test_second_check.py`). `factories.py` builds tiny fake exports |
| `unit/planning/` | Engine rules, one per spec rule (`test_engine_rules.py`); the real calendar and the estimate (`test_real_calendar.py`); Harbor pallets (`test_storage.py`); supply and month arithmetic. `builders.py` builds tiny engine inputs |
| `unit/test_config.py` | Settings and rules: every rule is explained, the clock is read only when `AS_OF_DATE` is unset, `default_day` |
| `unit/test_invariants.py` | CLAUDE.md's invariants: app tables have no foreign keys into the clean layer, every table has one layer, RLS on every table, the cut tables stay gone, no clock reads outside `config/`, the raw-file checksums, password redaction, JSON log lines, `.env.example` documents every setting |
| `unit/test_deploy_config.py` | Vercel guards: one `vercel.json`, the entrypoint resolves, the API rewrite keeps its path, deep links, the cron, no `pyproject.toml`, the Python version, requirements without trailing comments, the commit from Vercel, a small pool on serverless |
| `golden/test_real_data.py` | The golden facts G01–G17 on the real exports |
| `golden/test_reconciliation.py` | The chart adds up: can sell − promised + arrivals − forecast + lost sales, day by day |
| `api/test_api_endpoints.py` | The Monday screen, the drill-down, edits audited and validated, data notes, settings, the request log |
| `api/test_breakdown.py` | The numbers-only why, and the one late-PO instruction |
| `api/test_default_day.py` | ADR-037 with `AS_OF_DATE` unset and the clock patched: no header = Nov 16, See today, health's two dates, downloads |
| `api/test_real_calendar.py` | 11 days after the count: Out of stock, Overdue, the estimate, POs due since the upload, edits judged against the day |
| `api/test_history_and_undo.py` | Past days for a year, read only until unlocked, and undo |
| `api/test_imports.py`, `api/test_weekly_uploads.py` | Uploads: check, then load; blockers; the sales merge across uploads |
| `api/test_exports.py` | Each CSV opens cleanly and matches its screen |
| `api/test_harbor.py`, `api/test_purchase_orders.py` | Harbor cost and the saved table; On the way |
| `api/test_activity_cleanup.py` | Activity shows imports, downloads and changes; the clean-up |
| `api/test_health.py`, `api/test_request_context_and_errors.py` | Health in every database state; request ids, the actor and the error envelope |

Test names carry trap IDs (T01–T32) and golden-fact IDs (G01–G17), so a rule, its test and its entry in
`docs/DATA_AUDIT.md` can be found from each other.

---

## 12. Docs and other folders

| Path | What it is |
|---|---|
| `docs/BUILD_PROMPT.md` | The original spec Ishan wrote. Later decisions override it where DECISIONS and CLAUDE.md say so |
| `docs/DECISIONS.md` | ADR-001 to ADR-037: context, decision, alternatives, tradeoffs, revisit-when, and who decided |
| `docs/ASSUMPTIONS.md` | A01–A68: every default, its source, and whether Dana confirmed it |
| `docs/DATA_AUDIT.md` | The 32 data traps and 17 golden facts, in plain English |
| `docs/DATA_LOAD_REPORT.md` | What the last laptop load did (generated by `app.loader.run`, never edited by hand) |
| `docs/PRIORITIES.md` | P0 (done), P1, P2 |
| `docs/DEMO_SCRIPT.md` | The 10-minute walkthrough for Dana |
| `docs/WEEKLY_LOOP.md` | Between uploads (See today), past days and undo, cleaning that holds up for future files |
| `docs/PROMPT_LOG.md` | Every prompt to Claude: what changed, the impact, who decided, and the AI's mistakes |
| `docs/TECH_STACK.md` | This file |
| `docs/OVERVIEW_FOR_DANA.md` | A plain-English summary of this file, written to be read aloud to Dana |
| `docs/images/` | The README's four screenshots |
| `docs/client/` | Copies of the assignment, the kickoff transcript, the email to Dana and her replies |
| `kestrel-bay/` | The client's original zip contents, untouched (checked by `data/raw_checksums.sha256`) |
| git tag `archive/system-of-record` | The Phase 6 record-keeping that was cut (ADR-032) |

---

## 13. How it's run, checked and deployed

**Locally:**
```bash
# API (Python 3.12)
cd backend && /opt/homebrew/bin/python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
cp .env.example .env && python3 ../scripts/set_database_password.py   # session pooler URL (5432)
alembic upgrade head            # create or upgrade the tables
python -m app.loader.run        # load data/raw (about 2 minutes from a laptop)
uvicorn app.main:app --reload   # http://localhost:8000, docs at /api/v1/docs

# Website (Node 22.12 or newer)
cd frontend && npm install && npm run dev   # http://localhost:5173, /api proxied to :8000
```

**Checks before every commit:**
```bash
cd backend && pytest && ruff check . && ruff format --check .
cd frontend && npm run build && npm run lint && npm run format:check
shasum -a 256 -c data/raw_checksums.sha256   # from the root: raw files unchanged
```

**Deploying:**
1. Run any additive migration first, from a laptop through the session pooler (`alembic upgrade head`).
2. Push to `main`. Vercel builds both services from the root `vercel.json`:
   - `web`: the Vite site in `frontend/` (its `build` script);
   - `api`: the FastAPI app in `backend/`, with exactly `requirements.txt` installed, serving `app.main:app`.
3. Run a migration that drops something only after the new code is live.
4. Check the live site with **reads only** (ADR-036): `GET /api/v1/health` shows the new `version`. Anything that
   writes is tested locally on a throwaway SQLite database.

On Vercel, the environment variables are `DATABASE_URL` (the transaction pooler, 6543) and `APP_ENV=production`.
`AS_OF_DATE` is never set there.
