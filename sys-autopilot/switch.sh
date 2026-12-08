#!/usr/bin/env bash
# sys-autopilot istemcisi. Switch'in IP'sini bulur (cache -> LAN taramasi), token'i ekler.
#   ./switch.sh status | screenshot [dosya.jpg] | GET /yol | POST /yol '{json}' | ip
# Token: ~/.config/sys-autopilot/token (repoya GIRMEZ). Port: 4150.
# SWITCH_IP, SWITCH_PORT, SWITCH_TOKEN_FILE ortam değişkenleriyle ezilebilir (bkz. .env.example).
set -euo pipefail
PORT="${SWITCH_PORT:-4150}"
TOKEN=$(cat "${SWITCH_TOKEN_FILE:-$HOME/.config/sys-autopilot/token}")
CACHE=~/.cache/switch-ip

probe() { curl -s -m 2 -o /dev/null -w '%{http_code}' -H "Authorization: Bearer $TOKEN" "http://$1:$PORT/status" | grep -q 200; }

find_ip() {
    if [[ -s $CACHE ]] && probe "$(cat "$CACHE")"; then cat "$CACHE"; return; fi
    local net
    net=$(ip -4 route get 1.1.1.1 | sed -n 's/.* src \([0-9.]*\)\.[0-9]* .*/\1/p')
    local hit
    hit=$(seq 1 254 | xargs -P 64 -I{} sh -c \
        "curl -s -m 1 -o /dev/null -w '%{http_code}' 'http://$net.{}:$PORT/status' | grep -qE '200|401' && echo $net.{}" | head -1)
    [[ -n $hit ]] || { echo "Switch bulunamadi (acik mi, ayni WiFi'da mi?)" >&2; exit 1; }
    mkdir -p "$(dirname "$CACHE")"; echo "$hit" > "$CACHE"; echo "$hit"
}

IP="${SWITCH_IP:-$(find_ip)}"
api() { curl -s -m 3 -H "Authorization: Bearer $TOKEN" "$@"; }
case "${1:-status}" in
    ip)         echo "$IP" ;;
    status)     api "http://$IP:$PORT/status"; echo ;;
    screenshot) api "http://$IP:$PORT/screenshot" -o "${2:-switch.jpg}"; echo "${2:-switch.jpg}" ;;
    GET)        api "http://$IP:$PORT$2"; echo ;;
    POST|PUT|DELETE) api -X "$1" -H 'Content-Type: application/json' --data-binary "${3:-}" "http://$IP:$PORT$2"; echo ;;
    *) echo "kullanim: $0 status|screenshot [f]|ip|GET /yol|POST /yol '{json}'" >&2; exit 2 ;;
esac
