#!/usr/bin/env bash
# Switch DBI USB-install launcher
# Kullanim:
#   1) Switch'te DBI ac -> "Install title from USB" sec (USB bekleme ekranina gec)
#   2) Bu scripti calistir:  ./dbi-install.sh            (games/ klasorunu kullanir)
#                       veya: ./dbi-install.sh /baska/klasor
#   3) Acilan GUI'de dosyalar listelenir -> Switch'te oyunu sec -> kurulur
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
TARGET="${1:-$HERE/games}"
echo "[dbi] hedef klasor: $TARGET"
exec python "$HERE/dbi/dbibackend.py" "$TARGET"
