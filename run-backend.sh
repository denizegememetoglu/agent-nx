#!/usr/bin/env bash
# Switch DBI Backend Launcher
# Serves the entire Downloads directory so you can batch install everything at once.

set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
DOWNLOADS_DIR="${GAMES_DOWNLOAD_DIR:-$HOME/Downloads}"

echo "=========================================================="
echo "      Switch DBI Backend Auto-Installer"
echo "=========================================================="
echo "How to use:"
echo "1) On your Switch, press 'B' to exit MTP mode (if active)."
echo "2) In the DBI main menu, select 'Install via DBI backend'."
echo "3) The Switch will wait for the PC backend to start."
echo "4) Once this script starts, the Switch will show the file browser."
echo "5) Select the games you want to install by pressing 'Y' on their folders."
echo "   (Press 'Y' on each numbered folder to queue all of them)"
echo "6) Press 'A' to start installation, choose 'SD Card' as target."
echo "7) Walk away! DBI will install everything automatically."
echo "=========================================================="
echo ""
read -rp "Press [Enter] to start the DBI backend server..."

echo "🚀 Starting DBI Backend for: $DOWNLOADS_DIR"
exec python3 "$HERE/dbi/dbibackend.py" --cli "$DOWNLOADS_DIR"
