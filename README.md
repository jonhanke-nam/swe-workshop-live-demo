# WRI Jobs Catalog

Scrape, catalog, and search job postings from the
[World Resources Institute](https://www.wri.org/careers/jobs) careers board.

It pulls the openings from WRI's careers page, fetches each job's full
description, stores everything in a local SQLite database with full-text
search, and serves a small web UI where you can browse and search the
postings. Re-running the scraper keeps the catalog current and tracks each
posting's lifecycle (when it first appeared, and when it closed).

![WRI Jobs Catalog web UI](docs/screenshot.png)

## What it does

- **Indexes** every open posting (title, location, posted date, full description).
- **Full-text search** across titles, locations, and the complete job text
  (powered by SQLite FTS5), so a search for `GIS` finds jobs that only mention
  it in the body, not just the title.
- **Catalogs over time**: each run records `first_seen` / `last_seen`, flags
  postings as **new today**, and marks postings that disappear from the board
  as **closed** (instead of deleting them), so you keep a history.

## How it works

```
WRI careers board  ──scrape──▶  SQLite (FTS5)  ──serve──▶  Web UI
 /careers/jobs                  data/wrijobs.db            localhost:5000
```

| Piece | File | Role |
|-------|------|------|
| Config | `wrijobs/config.py` | URLs, paths, scraping politeness knobs |
| Storage | `wrijobs/db.py` | SQLite schema + FTS5 search helpers |
| Scraper | `wrijobs/scraper.py` | Fetch listing + detail pages, upsert, reconcile closed jobs |
| Web app | `wrijobs/app.py` | Flask JSON API (`/api/jobs`, `/api/counts`, `/api/jobs/<slug>`) |
| UI | `wrijobs/static/index.html` | React single-page browser/search interface |

The WRI board is server-rendered HTML (no login, no hidden API), so the
scraper reads the listing table directly and follows each job link for the
full description.

## Setup

Requires Python 3.11+ (uses SQLite FTS5, included with Python on macOS).

```bash
python3 -m venv .venv
./.venv/bin/pip install -r requirements.txt
```

## Usage

**1. Build / update the catalog** (scrapes the live board):

```bash
./scripts/run_update.sh
# or directly:
./.venv/bin/python -m wrijobs.scraper
# titles & locations only (skip detail pages, much faster):
./.venv/bin/python -m wrijobs.scraper --no-details
```

**2. Run the web app:**

```bash
./.venv/bin/python -m wrijobs.app
```

Then open <http://127.0.0.1:5000>. Use the search box for full-text search,
the dropdown to filter open/closed/all, and the "new today" checkbox.

## Keeping it current

Run `./scripts/run_update.sh` whenever you want fresh data. Each run is
incremental: new postings are added, existing ones refreshed, and postings
that have left the board are marked closed.

### Optional: automatic daily updates (macOS)

Scripts are included to run the update once a day via `launchd`:

```bash
./scripts/install_scheduler.sh     # daily at 09:00 (override with WRIJOBS_HOUR / WRIJOBS_MINUTE)
./scripts/uninstall_scheduler.sh   # remove it
```

> **macOS caveat:** if this project lives under `~/Documents`, `~/Desktop`, or
> `~/Downloads`, macOS privacy protection (TCC) blocks background `launchd`
> jobs from reading those folders, so the scheduled run fails with
> `Operation not permitted` even though manual runs work. To use the
> scheduler, either grant **Full Disk Access** to `/bin/bash`
> (System Settings → Privacy & Security → Full Disk Access), or move the
> project to a non-protected location (e.g. `~/wri-jobs-catalog`) and re-run
> the installer. Otherwise, just use manual updates above.

## Data

The catalog lives in `data/wrijobs.db` (gitignored). Logs from scheduled runs,
if enabled, go to `logs/`. Delete `data/wrijobs.db` to start fresh.

## Notes

The scraper identifies itself with a descriptive User-Agent and rate-limits
its requests. It only reads publicly available pages. Please use considerately.
