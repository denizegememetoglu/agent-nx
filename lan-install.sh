#!/usr/bin/env bash
# Switch LAN (WiFi/network) install launcher  —  NS-USBloader + Awoo Installer
# Bypasses USB entirely. Game file stays on the PC and streams to the Switch over WiFi.
#
# KULLANIM:
#   1) Switch'te homebrew menu (Album'a R basili tutarak gir) -> Awoo Installer
#   2) Awoo'da:  "Install over LAN or internet"  sec  -> ekranda Switch'in IP'si cikar
#   3) PC'de:    ./lan-install.sh <SWITCH_IP> [klasor]
#        ornek:  ./lan-install.sh <SWITCH_IP>   (veya SWITCH_IP ortam degiskeni)
#        klasor verilmezse  games/  kullanilir
#   4) Awoo'da dosya listede cikar -> sec -> hedef sorunca **SD card** sec -> kurulur
#
# Not: SD'ye kurmak FAT32 4GB limitine TAKILMAZ (installer parcalara boler).

set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"

# --- Switch IP (Awoo "Install over LAN" ekraninda yazar) ---
SWITCH_IP="${1:-${SWITCH_IP:-}}"
if [ -z "$SWITCH_IP" ]; then
    read -rp "Switch IP (Awoo 'Install over LAN' ekranindaki): " SWITCH_IP
fi
if ! [[ "$SWITCH_IP" =~ ^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
    echo "[lan-install] gecersiz IP: '$SWITCH_IP'" >&2
    exit 1
fi

# --- Hedef klasor ---
TARGET="${2:-$HERE/games}"

# --- PC'nin LAN IP'sini otomatik bul (Switch'e giden arayuzun src adresi) ---
HOST_IP="$(ip route get "$SWITCH_IP" 2>/dev/null | grep -oP 'src \K[0-9.]+' | head -1 || true)"
[ -z "$HOST_IP" ] && HOST_IP="$(ip route 2>/dev/null | awk '/default/{for(i=1;i<=NF;i++)if($i=="src")print $(i+1)}' | head -1)"
if [ -z "$HOST_IP" ]; then
    echo "[lan-install] PC LAN IP otomatik bulunamadi. Elle ver:  HOST_IP_OVERRIDE=<pc-ip> $0 ..." >&2
    exit 1
fi
HOST_IP="${HOST_IP_OVERRIDE:-$HOST_IP}"   # gerekirse HOST_IP_OVERRIDE=... ile ez

# --- Kurulabilir dosyalari topla (isim ekrana basilmaz) ---
shopt -s nullglob
FILES=("$TARGET"/*.nsp "$TARGET"/*.nsz "$TARGET"/*.xci "$TARGET"/*.xcz)
shopt -u nullglob
if [ "${#FILES[@]}" -eq 0 ]; then
    echo "[lan-install] '$TARGET' icinde nsp/nsz/xci/xcz bulunamadi." >&2
    exit 1
fi

echo "[lan-install] Switch: $SWITCH_IP   PC: $HOST_IP   klasor: $TARGET   dosya: ${#FILES[@]}"
echo "[lan-install] Switch'te Awoo 'Install over LAN or internet' BEKLEME ekraninda olmali."
echo "[lan-install] Push baslatiliyor... (Awoo'da liste cikinca dosyayi sec, hedef: SD card)"

exec ns-usbloader -n "nsip=$SWITCH_IP" "hostip=$HOST_IP" "${FILES[@]}"
