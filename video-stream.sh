#!/usr/bin/env bash
# Serve a local video folder over HTTP for NXMP on the Switch.
#
# Usage:
#   ./video-stream.sh
#   ./video-stream.sh "/path/to/videos"
#   ./video-stream.sh "/path/to/videos" 8000
#
# Optional:
#   SWITCH_IP=<switch-ip> ./video-stream.sh
#
# NXMP source:
#   http://<printed-pc-ip>:<port>/

set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
VIDEO_DIR="${1:-$HERE/videos}"
PORT="${2:-${PORT:-8000}}"
SWITCH_IP="${SWITCH_IP:-}"
HOST_IP="${HOST_IP_OVERRIDE:-}"

if [ ! -d "$VIDEO_DIR" ]; then
    echo "[video-stream] folder not found: $VIDEO_DIR" >&2
    exit 1
fi

if ! [[ "$PORT" =~ ^[0-9]+$ ]] || [ "$PORT" -lt 1 ] || [ "$PORT" -gt 65535 ]; then
    echo "[video-stream] invalid port: $PORT" >&2
    exit 1
fi

if [ -z "${HOST_IP:-}" ]; then
    if [ -n "$SWITCH_IP" ]; then
        HOST_IP="$(ip route get "$SWITCH_IP" 2>/dev/null | grep -oP 'src \K[0-9.]+' | head -1 || true)"
    else
        HOST_IP="$(ip route get 1.1.1.1 2>/dev/null | grep -oP 'src \K[0-9.]+' | head -1 || true)"
    fi
fi

if [ -z "${HOST_IP:-}" ]; then
    HOST_IP="$(ip route 2>/dev/null | awk '/default/{for(i=1;i<=NF;i++)if($i=="src")print $(i+1)}' | head -1 || true)"
fi

if [ -z "${HOST_IP:-}" ]; then
    echo "[video-stream] PC LAN IP not found. Try: HOST_IP_OVERRIDE=<pc-ip> $0 ..." >&2
    exit 1
fi

echo "[video-stream] folder: $VIDEO_DIR"
echo "[video-stream] URL:    http://$HOST_IP:$PORT/"
echo
echo "Switch / NXMP:"
echo "  Add or open HTTP source: http://$HOST_IP:$PORT/"
echo "  Then pick a video file from the folder listing."
echo
echo "Stop server with Ctrl+C."
echo

exec python3 "$HERE/switch-video-server.py" --port "$PORT" --bind 0.0.0.0 --directory "$VIDEO_DIR"
