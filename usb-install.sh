#!/usr/bin/env bash
# Switch USB install launcher  —  NS-USBloader (Awoo USB mode)
# CALISIR DURUM (2026-06-27): USB-C PD bug yuzunden Type-C port'ta link ~0.4s'te dusuyordu.
# Cozum: laptopun USB-A portunu kullan (A->C kablo). USB-A'da PD pazarligi yok -> link stabil.
#
# KULLANIM:
#   1) Switch: homebrew menu -> Awoo Installer -> "Install from USB"  (bu ekranda BEKLE)
#   2) Kabloyu laptopun USB-A portuna tak (Type-C portu DEGIL).
#   3) PC'de:  ./usb-install.sh [klasor]   (klasor verilmezse games/)
#   4) Awoo'da dosya listesi cikar -> sec -> hedef sorunca SD card -> kurulur.
#
# Not: SD'ye kurmak FAT32 4GB limitine TAKILMAZ (installer parcalara boler).

set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
TARGET="${1:-$HERE/games}"

# Switch USB device (057e:3000) gercekten bagli mi?
if ! lsusb | grep -qi '057e:3000'; then
    echo "[usb-install] Switch USB cihazi (057e:3000) gorunmuyor." >&2
    echo "  -> Awoo 'Install from USB' ekraninda misin? Kablo USB-A portunda mi?" >&2
    exit 1
fi

shopt -s nullglob
FILES=("$TARGET"/*.nsp "$TARGET"/*.nsz "$TARGET"/*.xci "$TARGET"/*.xcz)
shopt -u nullglob
if [ "${#FILES[@]}" -eq 0 ]; then
    echo "[usb-install] '$TARGET' icinde nsp/nsz/xci/xcz bulunamadi." >&2
    exit 1
fi

echo "[usb-install] USB cihaz OK. klasor: $TARGET   dosya sayisi: ${#FILES[@]}"
echo "[usb-install] Awoo 'Install from USB' ekraninda olmali. Liste cikinca sec, hedef: SD card."

exec ns-usbloader -t "${FILES[@]}"
