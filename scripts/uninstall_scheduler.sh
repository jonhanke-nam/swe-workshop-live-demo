#!/bin/bash
# Remove the WRI jobs daily launchd agent.
set -euo pipefail

LABEL="com.wrijobs.daily"
PLIST="$HOME/Library/LaunchAgents/${LABEL}.plist"

launchctl bootout "gui/$(id -u)/${LABEL}" 2>/dev/null || true
rm -f "$PLIST"
echo "Removed launchd agent '${LABEL}'."
