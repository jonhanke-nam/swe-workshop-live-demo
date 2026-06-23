"""Shared configuration and paths."""

from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
LOG_DIR = BASE_DIR / "logs"
DB_PATH = DATA_DIR / "wrijobs.db"

# WRI careers board (server-rendered Drupal listing).
BASE_URL = "https://www.wri.org"
LISTING_PATH = "/careers/jobs"
LISTING_URL = BASE_URL + LISTING_PATH

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0 Safari/537.36 (wri-jobs-catalog; personal use)"
)

# Politeness / safety knobs for scraping.
REQUEST_TIMEOUT = 30
REQUEST_DELAY = 0.5  # seconds between requests
MAX_PAGES = 25  # hard cap on listing pagination to avoid runaway loops


def ensure_dirs() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)
