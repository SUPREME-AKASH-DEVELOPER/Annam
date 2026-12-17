# Annam

**AI powered food waste prediction, recovery and redistribution.**

Annam watches a food business's stock, forecasts what will not sell, and moves
the surplus before the date runs out. First to a markdown, then to a kitchen,
and whatever is left down a recovery cascade so that even spoiled food becomes
compost or energy rather than landfill.

> Predict the waste. Rescue the food.

This repository holds only the application: the FastAPI backend, the React
front end and the deployment configuration. Nothing else.

---

## Deploy: one Vercel project, one URL

The front end and the API ship in the **same deployment**. Vercel serves the
built React app as static files and `api/index.py` as a serverless function,
so the browser calls `/api/v1/...` on its own origin. One domain, no second
service to point at, and no CORS to configure.

You need a Postgres database, because a serverless filesystem is read only
and SQLite cannot live there. Vercel gives you one in the same dashboard.

### 1. Import the repository

Vercel, **Add New > Project**, import this repository, **Deploy**. Leave every
build setting alone: `vercel.json` already sets the install command, the build
command, the output directory, the function and the single page rewrite.

The first deploy will build, and the API will report an error until step 2
gives it a database. That is expected.

### 2. Add the database

In the project, **Storage > Create Database > Neon** (Postgres, free tier),
and connect it to the project. It sets `DATABASE_URL` for you.

### 3. Set two secrets

**Settings > Environment Variables**, for Production, Preview and Development:

| Key | Value |
|---|---|
| `SECRET_KEY` | a long random string: `python3 -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `CRON_SECRET` | another one, same command |

`SECRET_KEY` signs every session token, so the app refuses to start in
production while it is missing or short. `CRON_SECRET` guards the scheduled
run. Nothing else is required: `CORS_ORIGINS` is derived from the deployment's
own URL, and the scheduler switches itself off.

### 4. Redeploy, then prepare the database once

**Deployments > Redeploy** so the new variables are picked up. Then run this
once, with your own domain and `SECRET_KEY`:

```bash
curl -X POST https://your-project.vercel.app/api/v1/jobs/bootstrap \
  -H "Authorization: Bearer YOUR_SECRET_KEY"
```

That creates the schema and the Pune demo network, then runs the first
forecast and scoring pass. It refuses to touch a database that already holds
data, so running it twice is safe.

Open the domain. The app is live, both halves, on one link.

### What runs where

| | |
|---|---|
| `frontend/` | built to static files, served from the edge |
| `api/index.py` | the whole FastAPI app, one function, 1 GB, 60 s ceiling |
| Scheduled work | a Vercel cron calls `POST /api/v1/jobs/cron` at 02:00 daily |
| API docs | `https://your-project.vercel.app/docs` |
| Health | `https://your-project.vercel.app/api/v1/health` |

### Three honest limits of serverless

1. **The live feed polls instead of streaming.** A serverless function cannot
   hold a WebSocket open. The NGO feed notices the socket is unavailable and
   refreshes every 20 seconds instead, so it still updates by itself. Run the
   same code locally, in Docker or on Render and the socket connects, the
   badge turns live and updates are instant.
2. **Prophet and the LSTM are not installed.** scipy, scikit-learn and pandas
   unzip to 170 MB, over the 250 MB function budget. Ridge forecasting is
   unaffected: without scikit-learn the identical model is fitted in numpy,
   and `backend/tests/test_ridge_parity.py` asserts the coefficients and the
   forecast match scikit-learn to four decimal places. The measured MASE of
   0.814 is the numpy path's too, and the quality gates pass against it.
3. **The free tier allows one cron a day.** The hourly expiry sweep becomes
   part of the nightly run. Any signed in user can still trigger their own
   with `POST /api/v1/jobs/nightly`.

If you would rather have the WebSocket feed, the hourly sweep and the full
model stack, `render.yaml` still deploys the API as a long running container.
That is the two URL arrangement; this one trades those three things for a
single link.

## Run it locally in two commands

**Terminal one, the API:**

```bash
cd backend
python3.12 -m venv .venv && ./.venv/bin/python -m pip install -r requirements-dev.txt   # Python 3.11+
./.venv/bin/python -m scripts.seed --reset        # demo data, about 2 seconds
./.venv/bin/python -m uvicorn app.main:app --reload --port 8000
```

**Terminal two, the web app:**

```bash
cd frontend
npm install
npm run dev
```

Then open **http://localhost:5173**. There is also a one command helper:
`./run.sh` starts both servers together. With Docker installed,
`docker compose up` runs the same pair.

| | | |
|---|---|---|
| Web app | http://localhost:5173 | the product |
| API docs | http://localhost:8000/docs | every endpoint, try them live |
| Health | http://localhost:8000/api/v1/health | status and which model backends are installed |

In development Vite proxies `/api` to port 8000, so no API URL is needed. The
dev server also prints a `Network:` address. Open that on your phone to use
the barcode scanner with a real camera.

---

## What it does

**For a food business**

- Stock in four ways: a form, a CSV from any POS, a barcode scanned in the
  phone browser, or a live POS connection over REST with per till API keys.
- Expiry alerts that raise themselves: a built in scheduler sweeps every hour
  and runs the full forecast and scoring batch every night.
- A demand forecast per product, with the error it achieved in backtesting.
- A waste risk score from 0 to 100 for every batch, with a plain sentence
  explaining it and the action to take.
- A markdown that is chosen by an optimiser, not a fixed ladder, so it never
  takes less money than selling at full price.
- Reorder advice that says how much to buy next, and why.

**For an NGO, community kitchen or food bank**

- A live feed of nearby donations over a WebSocket, nearest first.
- One click booking, with the cold chain and food type rules enforced.
- Multi stop route planning for volunteers, shortened with 2-opt.

**For both**

- An impact dashboard: meals, carbon, water, rupees, an animated cascade
  donut, a leaderboard and badges.
- The recovery cascade: people, then animals, then compost, then biogas, and
  landfill only as a logged last resort.
- **Light and dark themes**, following the system by default, remembered per
  browser and applied before first paint so there is no flash.
- **Hindi and English**, switchable in one click. Not only the interface:
  every generated explanation, markdown rationale, cascade reason and alert
  is produced in the chosen language, and a test asserts that no English
  leaks into a Hindi response.

---

## The cascade

```
         still safe for a person?  --yes-->  PEOPLE      NGOs, kitchens, food banks
                   | no
         sound, just past its date? -yes-->  ANIMALS     gaushalas, shelters, farms
                   | no
            organic and clean?      -yes-->  COMPOST     fertiliser for farms
                   | no
            will it digest?         -yes-->  BIOGAS      gas and electricity
                   | no
                                             LANDFILL    logged, never hidden
```

Two rules are absolute and no score overrides them:

1. Food that is mouldy, spoiled, chemically contaminated or temperature abused
   **never** goes to an animal.
2. Anything a person can still safely eat **never** leaves the top rung.

---

## Stack, and why every piece is free

| Need | Chosen | Why |
|---|---|---|
| API | FastAPI, Python | free, async, generates its own docs |
| Database | PostgreSQL, SQLite in development | SQLite needs no setup, Render, Neon and Supabase have free tiers |
| Forecasting | scikit learn ridge, Prophet and LSTM optional | open source, trains in milliseconds per product |
| Front end | React, TypeScript, Vite, Tailwind | free and fast |
| Charts | Recharts | free, built for React |
| Maps and distance | OpenStreetMap, Leaflet, Haversine | no key, no card, no billing account |
| Barcodes | html5-qrcode, Open Food Facts | runs in the phone browser, no scanning licence |
| Live feed | FastAPI WebSockets | already in the backend, unlike metered Pusher |
| Alerts | email, web push, Telegram | zero cost per message. **Annam never sends SMS**, which is billed per message |

Total running cost: **zero rupees.**

---

## Project layout

```
annam/
  backend/
    app/
      core/        settings and security
      db/          engine, session, declarative base
      models/      17 tables, every tenant row carries organization_id
      schemas/     request and response validation
      api/v1/      auth, inventory, surplus, pickups, recovery, analytics, alerts, system
      ml/          forecasting, risk, reorder, discount, matching
      services/    taxonomy, geo, routing, recovery cascade, impact, CSV, barcode,
                   notifications, realtime, engine (the orchestration layer)
    migrations/    Alembic, one revision per schema change
    scripts/
      seed.py            the Pune demo network
      benchmark_seed.py  a large dataset for load testing
      evaluate_models.py the model evaluation harness
    tests/         the full suite
  frontend/
    src/pages/       public homepage, sign up, login, overview, inventory, surplus,
                     recovery, pickups (with a week calendar), impact, scan,
                     NGO feed, admin console, settings
    src/components/  shell, charts, map, shared UI
    src/lib/         typed API client, auth, theme, i18n, formatting
    src/lib/locales/ English and Hindi dictionaries
  api/index.py     the whole API as one Vercel serverless function
  vercel.json      one deployment: static front end, the function, cron, rewrites
  requirements.txt the function's trimmed dependencies (not backend's)
  render.yaml      the alternative: the API as a long running container
```

---

## Tests and measurement

```bash
cd backend
./.venv/bin/python -m pytest                      # about 2 seconds

# The identical suite against PostgreSQL
ANNAM_TEST_DATABASE_URL="postgresql+psycopg2://user@localhost/annam_test" \
  ./.venv/bin/python -m pytest

./.venv/bin/python -m scripts.evaluate_models     # model evaluation report

cd ../frontend && npm run typecheck && npm run build
```

The suite passes on both SQLite and PostgreSQL. It covers the models as pure
functions, the API end to end, tenant isolation (one business cannot read,
change or delete another's data, and six tests prove it), rate limiting and
security headers, translation coverage in both languages, and model quality
gates that fail the build if the forecast gets worse.

### What has actually been measured

| | |
|---|---|
| Forecast | **MASE 0.814** over six demand regimes, beating seasonal naive on 6 of 6 |
| Prediction intervals | 80 percent band measured at **80.4 percent** coverage |
| Waste risk score | **ROC AUC 0.962** against simulated ground truth, precision 0.994 at the high band |
| API latency | every endpoint under **100 ms at p95** with 65 orgs and 24.5k ledger rows |
| Accessibility | **zero** serious or critical axe-core violations, both themes |
| Browsers | identical rendering, zero console errors, in Chromium, Firefox and WebKit |

### Other commands

```bash
./.venv/bin/alembic upgrade head                  # migrate a PostgreSQL database
./.venv/bin/python -m scripts.seed --reset        # rebuild the demo data
```

---

## Licence

MIT.
