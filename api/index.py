"""The Annam API, as a single Vercel serverless function.

Vercel serves everything in this folder as a function and the built front
end as static files, from one deployment and one domain. The browser then
calls /api/v1/... on its own origin, so there is no second URL to configure
and no CORS to get wrong.

Three things differ from running uvicorn, and all three are handled here or
in vercel.json rather than by changing how the app works elsewhere:

* There is no process between requests, so the in-process scheduler cannot
  run. vercel.json registers a cron that calls POST /api/v1/jobs/cron.
* The front end and the API share an origin, so the allowed origins default
  to this deployment's own URLs. The production guard in app/main.py still
  wants real values, and these are real.
* The filesystem is read only apart from /tmp, so SQLite is not an option.
  DATABASE_URL must point at Postgres.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

os.environ.setdefault("ENABLE_SCHEDULER", "false")

if not os.getenv("CORS_ORIGINS"):
    hosts = [
        os.getenv("VERCEL_PROJECT_PRODUCTION_URL"),
        os.getenv("VERCEL_URL"),
        os.getenv("VERCEL_BRANCH_URL"),
    ]
    seen = list(dict.fromkeys(h for h in hosts if h))
    if seen:
        os.environ["CORS_ORIGINS"] = ",".join(f"https://{h}" for h in seen)

from app.main import app  # noqa: E402

__all__ = ["app"]
