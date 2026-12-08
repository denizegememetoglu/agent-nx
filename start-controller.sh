#!/usr/bin/env bash
# Nintendo Switch PC Controller Starter
set -e

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PYTHON="${NXBT_PYTHON:-/tmp/nxbt-env/bin/python}"
RUNNER="$DIR/pc-tools/run-nxbt.py"

case "${1:-tui}" in
    tui)
        echo "Starting Terminal Controller (Press keys to control Switch)..."
        echo "Ensure Switch is on 'Change Grip/Order' screen!"
        sudo "$PYTHON" "$RUNNER" tui
        ;;
    web|webapp)
        echo "Starting Web Controller at http://0.0.0.0:8000 ..."
        echo "You can open http://localhost:8000 on PC or http://$(ip -4 route get 1.1.1.1 | sed -n 's/.* src \([0-9.]*\) .*/\1/p'):8000 on your phone!"
        sudo "$PYTHON" "$RUNNER" webapp -i 0.0.0.0
        ;;
    demo)
        sudo "$PYTHON" "$RUNNER" demo
        ;;
    *)
        echo "Usage: $0 [tui|web]"
        exit 1
        ;;
esac
