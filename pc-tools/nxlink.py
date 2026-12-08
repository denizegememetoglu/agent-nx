#!/usr/bin/env python3
import sys
import os
import socket
import struct
import zlib

CHUNK_SIZE = 16 * 1024

def send_nro(switch_ip, filepath, target_name=None):
    if not os.path.isfile(filepath):
        print(f"Error: {filepath} not found", file=sys.stderr)
        return False

    filesize = os.path.getsize(filepath)
    if not target_name:
        target_name = os.path.basename(filepath)
    name_bytes = target_name.encode('utf-8')

    print(f"Connecting to {switch_ip}:28280...")
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(15)
    try:
        sock.connect((switch_ip, 28280))
    except Exception as e:
        print(f"Connection failed: {e}", file=sys.stderr)
        return False

    print(f"Connected! Sending header for {target_name} ({filesize:,} bytes)...")
    # 1. namelen (4 bytes LE), name, filesize (4 bytes LE)
    sock.sendall(struct.pack("<I", len(name_bytes)))
    sock.sendall(name_bytes)
    sock.sendall(struct.pack("<I", filesize))

    # 2. Wait for initial response (0 = OK)
    resp_raw = sock.recv(4)
    if len(resp_raw) != 4:
        print("Failed to receive initial response from Switch", file=sys.stderr)
        sock.close()
        return False
    resp = struct.unpack("<i", resp_raw)[0]
    if resp != 0:
        print(f"Switch rejected file: code {resp}", file=sys.stderr)
        sock.close()
        return False

    print("Switch ready. Compressing and sending chunks...")
    compressor = zlib.compressobj(zlib.Z_DEFAULT_COMPRESSION, zlib.DEFLATED)
    sent_bytes = 0
    total_chunks = 0

    with open(filepath, "rb") as f:
        while True:
            chunk = f.read(CHUNK_SIZE)
            if not chunk:
                break
            compressed = compressor.compress(chunk)
            if compressed:
                sock.sendall(struct.pack("<I", len(compressed)))
                sock.sendall(compressed)
                total_chunks += 1
            sent_bytes += len(chunk)
            pct = (sent_bytes / filesize) * 100
            print(f"\rProgress: {pct:.1f}% ({sent_bytes:,}/{filesize:,})", end="", flush=True)

        final_compressed = compressor.flush(zlib.Z_FINISH)
        if final_compressed:
            sock.sendall(struct.pack("<I", len(final_compressed)))
            sock.sendall(final_compressed)
            total_chunks += 1

    print(f"\nAll data sent ({total_chunks} blocks). Waiting for completion confirmation...")
    resp_raw = sock.recv(4)
    if len(resp_raw) != 4:
        print("Failed to receive final confirmation from Switch", file=sys.stderr)
        sock.close()
        return False
    resp = struct.unpack("<i", resp_raw)[0]
    if resp != 0:
        print(f"Switch transfer error: {resp}", file=sys.stderr)
        sock.close()
        return False

    # Send command line (cmdlen = 0)
    sock.sendall(struct.pack("<I", 0))
    print("Success! NRO sent and launching on Switch.")
    sock.close()
    return True

if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: nxlink.py <switch_ip> <file.nro> [target_name]")
        sys.exit(1)
    ip = sys.argv[1]
    nro = sys.argv[2]
    name = sys.argv[3] if len(sys.argv) > 3 else None
    success = send_nro(ip, nro, name)
    sys.exit(0 if success else 1)
