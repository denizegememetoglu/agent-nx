import os
import re
import subprocess
import shutil

DOWNLOAD_DIR = os.environ.get("GAMES_DOWNLOAD_DIR", os.path.expanduser("~/Downloads"))
# Use /var/tmp since it is on the root partition which has 31GB free space
TMP_EXTRACT_DIR = "/var/tmp/tmp_nsp_extraction"

def clean_game_name(filename):
    name, _ = os.path.splitext(filename)
    if name.lower().endswith('.tar'):
        name, _ = os.path.splitext(name)
    name = name.replace('-', ' ').replace('_', ' ')
    name = re.sub(r'\bv\d+(\.\d+)*\b', '', name, flags=re.IGNORECASE)
    name = re.sub(r'\[[^\]]*\]', '', name)
    name = re.sub(r'\([^)]*\)', '', name)
    name = re.sub(r'\s+', ' ', name).strip()
    return name

def get_game_groups():
    files = os.listdir(DOWNLOAD_DIR)
    supported_exts = ('.7z', '.rar', '.zip')
    archive_files = [f for f in files if f.lower().endswith(supported_exts)]
    
    groups = {}
    for f in archive_files:
        cleaned = clean_game_name(f)
        key = re.sub(r'[^a-z0-9]', '', cleaned.lower())
        if key not in groups:
            groups[key] = {'name': cleaned, 'files': []}
        groups[key]['files'].append(f)
    
    # Sort groups by their cleaned names alphabetically
    sorted_groups = sorted(groups.values(), key=lambda x: x['name'].lower())
    return sorted_groups

def run_extraction(dry_run=True):
    groups = get_game_groups()
    print("=" * 60)
    print(f"GAME ORGANIZATION PLAN (Dry Run: {dry_run})")
    print("=" * 60)
    
    if not groups:
        print("No supported archive files (.7z, .rar, .zip) found in Downloads.")
        return

    for idx, group in enumerate(groups, start=1):
        game_name = group['name']
        folder_name = f"{idx} - {game_name}"
        target_dir = os.path.join(DOWNLOAD_DIR, folder_name)
        
        print(f"\n[{idx}] Game: {game_name}")
        print(f"    Target Folder: {target_dir}")
        print(f"    Source Archives:")
        for f in group['files']:
            print(f"      - {f}")
            
    if dry_run:
        print("\n" + "=" * 60)
        print("This was a DRY RUN. No files were extracted or deleted.")
        print("To execute, run with dry_run=False.")
        print("=" * 60)
        return

    # Real execution
    print("\nStarting execution (using /var/tmp for space-efficient extraction)...")
    for idx, group in enumerate(groups, start=1):
        game_name = group['name']
        folder_name = f"{idx} - {game_name}"
        target_dir = os.path.join(DOWNLOAD_DIR, folder_name)
        
        print(f"\nProcessing Group {idx}/{len(groups)}: {game_name}")
        os.makedirs(target_dir, exist_ok=True)
        
        for archive in group['files']:
            archive_path = os.path.join(DOWNLOAD_DIR, archive)
            if not os.path.exists(archive_path):
                print(f"  Archive {archive} already processed/deleted. Skipping.")
                continue
                
            print(f"  Extracting: {archive} to /var/tmp...")
            
            # Prepare fresh temp extract dir in /var/tmp
            if os.path.exists(TMP_EXTRACT_DIR):
                shutil.rmtree(TMP_EXTRACT_DIR)
            os.makedirs(TMP_EXTRACT_DIR, exist_ok=True)
            
            # 7z extraction command focusing on *.nsp, *.nsz, *.xci, *.xcz recursively
            # Note: We now support extracting both .nsp and .xci!
            cmd = ["7z", "x", "-y", f"-o{TMP_EXTRACT_DIR}", archive_path, "-r"]
            try:
                result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                if result.returncode != 0:
                    print(f"    [ERROR] 7z failed for {archive}. Return code: {result.returncode}")
                    print(f"    Stderr: {result.stderr}")
                    continue
            except Exception as e:
                print(f"    [ERROR] Failed to run 7z for {archive}: {e}")
                continue
                
            # Find all game files (.nsp, .nsz, .xci, .xcz) in the temp directory
            found_games = []
            for root, dirs, files in os.walk(TMP_EXTRACT_DIR):
                for f in files:
                    if f.lower().endswith(('.nsp', '.nsz', '.xci', '.xcz')):
                        found_games.append(os.path.join(root, f))
            
            if found_games:
                # 1. First, delete the archive from /home to free up space
                print(f"    Deleting original archive from /home: {archive}")
                try:
                    os.remove(archive_path)
                except Exception as e:
                    print(f"    [ERROR] Could not delete original archive: {e}")
                    # If deletion fails, we should not move the files to prevent overfilling disk
                    continue
                
                # 2. Move the extracted files to /home
                for src_file in found_games:
                    filename = os.path.basename(src_file)
                    dst_file = os.path.join(target_dir, filename)
                    
                    # Avoid conflicts
                    counter = 1
                    base, ext = os.path.splitext(filename)
                    while os.path.exists(dst_file):
                        dst_file = os.path.join(target_dir, f"{base}_{counter}{ext}")
                        counter += 1
                    
                    print(f"    Moving to destination: {os.path.basename(dst_file)}")
                    shutil.move(src_file, dst_file)
            else:
                print(f"    [WARNING] No game files (.nsp/.xci) found in {archive}. Keeping archive.")
                
        # Clean up temp extraction folder after each group
        if os.path.exists(TMP_EXTRACT_DIR):
            shutil.rmtree(TMP_EXTRACT_DIR)

    print("\n" + "=" * 60)
    print("ALL EXTRACTION COMPLETED!")
    print("=" * 60)

if __name__ == "__main__":
    import sys
    dry_run = True
    if len(sys.argv) > 1 and sys.argv[1] == "--execute":
        dry_run = False
    run_extraction(dry_run=dry_run)
