#!/usr/bin/env python3
# Switch Fully Automated MTP Installer
# Mounts the Switch via MTP and installs all games sequentially without user interaction.

import os
import re
import sys
import time
import subprocess
import shutil

DOWNLOADS_DIR = os.environ.get("GAMES_DOWNLOAD_DIR", os.path.expanduser("~/Downloads"))
WORKSPACE_DIR = os.path.dirname(os.path.abspath(__file__))
MNT_DIR = os.path.join(WORKSPACE_DIR, "mnt")
INSTALL_TARGET_DIR = os.path.join(MNT_DIR, "5: SD Card install")

def is_switch_connected():
    try:
        result = subprocess.run(["lsusb"], capture_output=True, text=True)
        # 057e:201d is Nintendo Switch in DBI MTP mode
        return "057e:201d" in result.stdout
    except Exception as e:
        print(f"Error checking USB: {e}")
        return False

def sort_game_files(files):
    def get_score(filename):
        fn = filename.lower()
        if 'base' in fn or '[v0]' in fn or 'v0' in fn:
            return 0
        if 'update' in fn:
            return 2
        if 'dlc' in fn:
            return 3
        # Check version indicators like [v123456] or v123456
        if re.search(r'\[v[1-9]\d*\]', fn) or re.search(r'\bv[1-9]\d*', fn):
            return 2
        return 1
    return sorted(files, key=get_score)

def copy_with_progress(src, dst):
    total_size = os.path.getsize(src)
    copied = 0
    chunk_size = 4 * 1024 * 1024  # 4MB chunks
    
    start_time = time.time()
    with open(src, 'rb') as fsrc, open(dst, 'wb') as fdst:
        while True:
            chunk = fsrc.read(chunk_size)
            if not chunk:
                break
            fdst.write(chunk)
            copied += len(chunk)
            
            elapsed = time.time() - start_time
            speed = (copied / (1024 * 1024)) / elapsed if elapsed > 0 else 0
            percent = (copied / total_size) * 100
            
            sys.stdout.write(
                f"\r    Progress: {percent:6.2f}% | "
                f"Copied: {copied/(1024*1024*1024):5.2f}/{total_size/(1024*1024*1024):5.2f} GB | "
                f"Speed: {speed:5.1f} MB/s"
            )
            sys.stdout.flush()
    print()

def main():
    print("==========================================================")
    print("      Switch Fully Automated MTP Installer")
    print("==========================================================")
    
    # 1. Wait for Switch MTP mode
    if not is_switch_connected():
        print("⏳ Switch is not in MTP mode yet.")
        print("👉 Action Required on Switch:")
        print("   1) Open DBI.")
        print("   2) Navigate to 'Start MTP connection' and press A.")
        print("   3) Make sure USB cable is plugged into the laptop's USB-A port.")
        print("⏳ Waiting for connection...")
        
        while not is_switch_connected():
            time.sleep(1)
            
    print("🚀 Switch MTP Connection Detected!")
    
    # 2. Mount MTP Device
    if os.path.exists(MNT_DIR):
        # Force unmount if directory exists from previous crash
        subprocess.run(["fusermount", "-u", MNT_DIR], capture_output=True)
        shutil.rmtree(MNT_DIR)
        
    os.makedirs(MNT_DIR, exist_ok=True)
    print("📦 Mounting Switch file system via jmtpfs...")
    
    mount_cmd = ["jmtpfs", MNT_DIR]
    mount_res = subprocess.run(mount_cmd, capture_output=True, text=True)
    if mount_res.returncode != 0:
        print(f"❌ Failed to mount: {mount_res.stderr}")
        return
        
    if not os.path.exists(INSTALL_TARGET_DIR):
        print("❌ Could not locate '5: SD Card install' folder on mounted Switch.")
        # Cleanup
        subprocess.run(["fusermount", "-u", MNT_DIR])
        os.rmdir(MNT_DIR)
        return
        
    # 3. Find games in Downloads
    game_folders = []
    for entry in os.listdir(DOWNLOADS_DIR):
        full_path = os.path.join(DOWNLOADS_DIR, entry)
        if os.path.isdir(full_path) and re.match(r'^\d+\s+-', entry):
            game_folders.append(full_path)
            
    if not game_folders:
        print("❌ No numbered game folders found in Downloads.")
        subprocess.run(["fusermount", "-u", MNT_DIR])
        os.rmdir(MNT_DIR)
        return
        
    game_folders.sort(key=lambda x: [int(s) if s.isdigit() else s for s in re.split(r'(\d+)', os.path.basename(x))])
    
    print(f"Found {len(game_folders)} games to install. Beginning installation sequence...")
    print("=" * 60)
    
    try:
        for idx, folder in enumerate(game_folders, start=1):
            folder_name = os.path.basename(folder)
            print(f"\n[{idx}/{len(game_folders)}] Installing Game: {folder_name}")
            
            # Find game files
            files = [f for f in os.listdir(folder) if f.lower().endswith(('.nsp', '.nsz', '.xci', '.xcz'))]
            if not files:
                print("  ⚠️ No game files found in this folder. Skipping.")
                continue
                
            sorted_files = sort_game_files(files)
            
            for game_file in sorted_files:
                src_path = os.path.join(folder, game_file)
                dst_path = os.path.join(INSTALL_TARGET_DIR, game_file)
                
                print(f"  -> Installing file: {game_file}")
                copy_with_progress(src_path, dst_path)
                # Sleep briefly between files to let DBI finalize installation
                time.sleep(2)
                
            print(f"✅ Game {idx} fully installed!")
            
    except KeyboardInterrupt:
        print("\n⚠️ Installation interrupted by user.")
    finally:
        # 4. Cleanup and Unmount
        print("\n🔌 Unmounting Switch MTP connection safely...")
        subprocess.run(["fusermount", "-u", MNT_DIR])
        if os.path.exists(MNT_DIR):
            os.rmdir(MNT_DIR)
        print("🎉 Finished! You can safely disconnect your Switch now.")

if __name__ == "__main__":
    main()
