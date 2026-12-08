#!/usr/bin/env bash
# Switch Interactive Sequential USB Installer
# Helps you install games one by one from your organized Downloads folders.

set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
DOWNLOADS_DIR="${GAMES_DOWNLOAD_DIR:-$HOME/Downloads}"

# 1. Check if Switch is connected
echo "=========================================================="
echo "      Switch Interactive Sequential USB Installer"
echo "=========================================================="

if ! lsusb | grep -qi '057e:3000'; then
    echo "⚠️ [Warning] Switch USB device (057e:3000) not detected."
    echo "  Make sure:"
    echo "  1) Switch is connected to the laptop's USB-A port (using A->C cable)."
    echo "  2) Switch is in USB installation mode (Awoo: Install from USB / DBI: Install title from USB)."
    echo ""
fi

# 2. Choose installer method
echo "Choose Installer Method:"
echo "1) DBI (dbibackend.py) - [RECOMMENDED: Extremely stable, handles updates/XCI perfectly]"
echo "2) Awoo Installer (ns-usbloader)"
read -rp "Enter choice (1 or 2, default 1): " INSTALLER_CHOICE
INSTALLER_CHOICE="${INSTALLER_CHOICE:-1}"

# 3. Find and sort game folders in Downloads
shopt -s nullglob
GAME_DIRS=()
for d in "$DOWNLOADS_DIR"/[0-9]*\ -\ */; do
    GAME_DIRS+=("$d")
done
shopt -u nullglob

if [ "${#GAME_DIRS[@]}" -eq 0 ]; then
    echo "❌ No numbered game folders found in $DOWNLOADS_DIR"
    exit 1
fi

# Sort game folders numerically
sorted_dirs=($(printf '%s\n' "${GAME_DIRS[@]}" | sort -V))

echo ""
echo "Found ${#sorted_dirs[@]} games to install:"
for i in "${!sorted_dirs[@]}"; do
    dirname=$(basename "${sorted_dirs[$i]}")
    echo "  $((i+1))) $dirname"
done
echo "=========================================================="

for i in "${!sorted_dirs[@]}"; do
    dir_path="${sorted_dirs[$i]}"
    dirname=$(basename "$dir_path")
    
    echo ""
    echo "----------------------------------------------------------"
    echo "👉 [Game $((i+1))/${#sorted_dirs[@]}] Processing: $dirname"
    echo "Files in folder:"
    ls -lh "$dir_path" | grep -E '\.(nsp|nsz|xci|xcz)$' | awk '{print "  - " $9 " (" $5 ")"}' || echo "  No game files found!"
    echo "----------------------------------------------------------"
    
    echo "💡 Switch Hazırlığı:"
    if [ "$INSTALLER_CHOICE" -eq 1 ]; then
        echo "  -> DBI uygulamasını açın ve 'Install title from USB DB' seçeneğini seçin."
    else
        echo "  -> Awoo Installer açın ve 'Install from USB' seçeneğini seçin."
    fi
    echo ""
    read -rp "Press [Enter] to start sending this game to Switch (or 'q' to quit, 's' to skip)... " action
    
    if [ "$action" = "q" ] || [ "$action" = "Q" ]; then
        echo "Exiting installer."
        break
    elif [ "$action" = "s" ] || [ "$action" = "S" ]; then
        echo "Skipping $dirname..."
        continue
    fi
    
    echo "🚀 Starting backend for: $dirname"
    if [ "$INSTALLER_CHOICE" -eq 1 ]; then
        # Run DBI Backend
        python3 "$HERE/dbi/dbibackend.py" "$dir_path" || echo "⚠️ Backend closed or encountered an error."
    else
        # Run Awoo / ns-usbloader
        shopt -s nullglob
        files=("$dir_path"/*.nsp "$dir_path"/*.nsz "$dir_path"/*.xci "$dir_path"/*.xcz)
        shopt -u nullglob
        if [ "${#files[@]}" -gt 0 ]; then
            ns-usbloader -t "${files[@]}" || echo "⚠️ NS-USBloader closed or encountered an error."
        else
            echo "❌ No compatible files found in $dir_path."
        fi
    fi
    
    echo ""
    echo "✅ finished with $dirname."
    if [ $((i+1)) -lt ${#sorted_dirs[@]} ]; then
        read -rp "Press [Enter] to continue to the next game..."
    fi
done

echo ""
echo "=========================================================="
echo "🎉 All done! Enjoy your games!"
echo "=========================================================="
