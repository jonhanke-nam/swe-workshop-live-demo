"""Scrape WRI job postings from the server-rendered careers board.

The board at /careers/jobs renders openings as an HTML table (title+link,
location, posted date). Each job has a detail page whose `.region-content`
holds the full description plus structured fields (deadline, function,
schedule, salary). We catalog the listing, enrich with detail text, and track
each posting's lifecycle (first_seen / last_seen / closed).
"""

import argparse
import re
import sys
import time
from datetime import date
from typing import Optional

import requests
from bs4 import BeautifulSoup

from . import config, db

# Boilerplate that repeats on every detail page; stripped from descriptions.
_BANNER_RE = re.compile(
    r"Recruitment scam alert:.*?Learn More", re.IGNORECASE | re.DOTALL
)
_BACKLINK_RE = re.compile(r"^\s*Back to job list\s*", re.IGNORECASE)


def _session() -> requests.Session:
    s = requests.Session()
    s.headers.update({"User-Agent": config.USER_AGENT})
    return s


def fetch(session: requests.Session, url: str) -> Optional[str]:
    """GET a URL, returning text or None on failure (with one retry)."""
    for attempt in (1, 2):
        try:
            resp = session.get(url, timeout=config.REQUEST_TIMEOUT)
            resp.raise_for_status()
            return resp.text
        except requests.RequestException as exc:
            if attempt == 2:
                print(f"  ! failed to fetch {url}: {exc}", file=sys.stderr)
                return None
            time.sleep(1.5)
    return None


def slug_from_href(href: str) -> str:
    """Stable id = final path segment of the job URL."""
    return href.rstrip("/").rsplit("/", 1)[-1]


def parse_listing(html: str) -> list[dict]:
    """Extract job rows from one listing page."""
    soup = BeautifulSoup(html, "html.parser")
    jobs: list[dict] = []
    for tr in soup.select("tr"):
        a = tr.select_one("td.views-field-title a[href]")
        if not a:
            continue
        href = a["href"].strip()
        loc = tr.select_one("td.views-field-field-job-location")
        pub = tr.select_one("td.views-field-field-job-pubdate")
        jobs.append(
            {
                "slug": slug_from_href(href),
                "title": a.get_text(strip=True),
                "url": href if href.startswith("http") else config.BASE_URL + href,
                "location": loc.get_text(" ", strip=True) if loc else None,
                "pubdate": pub.get_text(" ", strip=True) if pub else None,
            }
        )
    return jobs


def parse_detail(html: str) -> Optional[str]:
    """Extract the full job description text from a detail page."""
    soup = BeautifulSoup(html, "html.parser")
    container = soup.select_one(".region-content") or soup.select_one("main")
    if container is None:
        return None
    for tag in container.select("script, style, nav"):
        tag.decompose()
    text = container.get_text("\n", strip=True)
    text = _BANNER_RE.sub("", text)
    text = _BACKLINK_RE.sub("", text)
    # Collapse runs of blank lines.
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return text or None


def scrape(fetch_details: bool = True, verbose: bool = True) -> dict:
    """Scrape the board, upsert jobs, and reconcile closed postings.

    Returns a summary dict: {found, new, closed}.
    """
    db.init_db()
    session = _session()
    today = date.today().isoformat()

    seen_slugs: set[str] = set()
    listing: list[dict] = []

    # Loop pages defensively: stop when a page adds no new slugs (handles both
    # the current single-page board and real pagination if WRI adds it).
    for page in range(config.MAX_PAGES):
        url = config.LISTING_URL if page == 0 else f"{config.LISTING_URL}?page={page}"
        html = fetch(session, url)
        if html is None:
            break
        rows = parse_listing(html)
        fresh = [r for r in rows if r["slug"] not in seen_slugs]
        if not fresh:
            break
        for r in fresh:
            seen_slugs.add(r["slug"])
            listing.append(r)
        if verbose:
            print(f"  page {page}: +{len(fresh)} jobs (total {len(listing)})")
        time.sleep(config.REQUEST_DELAY)

    new_count = 0
    with db.connect() as conn:
        for r in listing:
            description = None
            if fetch_details:
                html = fetch(session, r["url"])
                if html:
                    description = parse_detail(html)
                time.sleep(config.REQUEST_DELAY)
            is_new = db.upsert_job(
                conn,
                slug=r["slug"],
                title=r["title"],
                url=r["url"],
                location=r["location"],
                pubdate=r["pubdate"],
                description=description,
                today=today,
            )
            if is_new:
                new_count += 1
                if verbose:
                    print(f"  NEW: {r['title']}")

        closed_count = db.mark_missing_as_closed(conn, seen_slugs, today)

    summary = {"found": len(listing), "new": new_count, "closed": closed_count}
    if verbose:
        print(
            f"Done: {summary['found']} open, "
            f"{summary['new']} new, {summary['closed']} newly closed."
        )
    return summary


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Scrape and catalog WRI jobs.")
    parser.add_argument(
        "--no-details",
        action="store_true",
        help="Skip fetching detail pages (titles/locations only, much faster).",
    )
    parser.add_argument(
        "--quiet", action="store_true", help="Suppress progress output."
    )
    args = parser.parse_args(argv)
    scrape(fetch_details=not args.no_details, verbose=not args.quiet)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
