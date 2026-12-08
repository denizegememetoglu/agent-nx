#!/usr/bin/env bash
# Switch Auto-Monitor & Installer
# Waits for all active downloads (.part files) to finish, extracts game archives, and launches the DBI Backend.

set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
DOWNLOADS_DIR="${GAMES_DOWNLOAD_DIR:-$HOME/Downloads}"

echo "=========================================================="
echo "      Switch Auto-Monitor & Installer Started"
echo "=========================================================="
echo "Listening to: $DOWNLOADS_DIR"
echo "1) Waiting for all active downloads (.part files) to complete..."

while true; do
    shopt -s nullglob
    parts=("$DOWNLOADS_DIR"/*.part)
    shopt -u nullglob
    
    if [ "${#parts[@]}" -eq 0 ]; then
        echo "🎉 No active downloads (.part files) detected!"
        break
    else
        echo "⏳ ${#parts[@]} downloads still in progress. Checking again in 30 seconds..."
        sleep 30
    fi
done

echo "=========================================================="
echo "2) Checking for downloaded game archives..."
shopt -s nullglob
archives=("$DOWNLOADS_DIR"/*.7z "$DOWNLOADS_DIR"/*.rar "$DOWNLOADS_DIR"/*.zip)
shopt -u nullglob

if [ "${#archives[@]}" -gt 0 ]; then
    echo "📦 Found ${#archives[@]} archives. Starting automatic extraction..."
    python3 "$HERE/organize_games.py" --execute || echo "⚠️ Extraction encountered an error but continuing..."
else
    echo "ℹ️ No archive files (.7z, .rar, .zip) found. Skipping extraction."
fi

echo "=========================================================="
echo "3) Preparing the DBI Backend..."
echo "💡 Switch Hazırlığı:"
echo "   -> Switch'inizden 'Install via DBI backend' seçeneğini açın."
echo "   -> Ardından PC'de bu sunucu başlayacaktır."
echo "=========================================================="

echo "🚀 Starting DBI Backend for: $DOWNLOADS_DIR"
exec python3 "$HERE/dbi/dbibackend.py" --cli "$DOWNLOADS_DIR"
