#!/bin/bash
# Run one scrape/catalog pass. Used both for manual updates and by launchd.
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_DIR"

mkdir -p logs
ts="$(date '+%Y-%m-%d %H:%M:%S')"
echo "[$ts] starting WRI jobs update"
exec ./.venv/bin/python -m wrijobs.scraper
