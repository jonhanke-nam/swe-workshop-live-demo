#!/bin/bash
# Install a macOS launchd agent that runs the WRI jobs scraper once per day.
# Idempotent: re-running updates the schedule. Default time: 09:00 local.
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LABEL="com.wrijobs.daily"
PLIST="$HOME/Library/LaunchAgents/${LABEL}.plist"
HOUR="${WRIJOBS_HOUR:-9}"
MINUTE="${WRIJOBS_MINUTE:-0}"

mkdir -p "$HOME/Library/LaunchAgents" "$REPO_DIR/logs"

cat > "$PLIST" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
  "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>${LABEL}</string>
    <key>ProgramArguments</key>
    <array>
        <string>/bin/bash</string>
        <string>${REPO_DIR}/scripts/run_update.sh</string>
    </array>
    <key>WorkingDirectory</key>
    <string>${REPO_DIR}</string>
    <key>StartCalendarInterval</key>
    <dict>
        <key>Hour</key>
        <integer>${HOUR}</integer>
        <key>Minute</key>
        <integer>${MINUTE}</integer>
    </dict>
    <key>RunAtLoad</key>
    <false/>
    <key>StandardOutPath</key>
    <string>${REPO_DIR}/logs/scrape.log</string>
    <key>StandardErrorPath</key>
    <string>${REPO_DIR}/logs/scrape.err.log</string>
</dict>
</plist>
PLIST

# Reload if already present.
launchctl bootout "gui/$(id -u)/${LABEL}" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"

echo "Installed launchd agent '${LABEL}' -> runs daily at ${HOUR}:$(printf '%02d' "$MINUTE")."
echo "Plist: $PLIST"
echo "Run now to test:   launchctl kickstart -k gui/$(id -u)/${LABEL}"
echo "Logs:              $REPO_DIR/logs/scrape.log"
echo "Uninstall:         scripts/uninstall_scheduler.sh"
