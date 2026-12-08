#!/usr/bin/env python3
"""YouTube (veya yt-dlp'nin açtığı herhangi bir site) -> Switch NX-Cast (DLNA).

PC, yt-dlp ile HLS m3u8 akışlarını alır, ffmpeg ile kopyalayarak (yeniden
kodlamadan) MPEG-TS'e birleştirir ve HTTP'den sunar; NX-Cast'e SetAVTransportURI+Play
gönderilir. Switch'te NX-Cast açık olmalı. Tek veya birden fazla video (liste) oynatabilir.

  ./yt-cast.py <url1> [url2 ...] [--quality 720] [--start 4:30]
"""
import argparse
import http.server
import os
import re
import socket
import socketserver
import subprocess
import sys
import threading
import time
import urllib.request
from xml.sax.saxutils import escape

PORT = 8765

current_stream = {
    "urls": [],
    "start": "0",
    "procs": [],
}


def discover():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(3)
    s.sendto(
        b'M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\nMAN: "ssdp:discover"\r\n'
        b'MX: 2\r\nST: urn:schemas-upnp-org:service:AVTransport:1\r\n\r\n',
        ("239.255.255.250", 1900),
    )
    try:
        while True:
            d, _ = s.recvfrom(4096)
            m = re.search(rb"(?i)location:\s*(\S+)", d)
            if not m:
                continue
            loc = m.group(1).decode()
            desc = urllib.request.urlopen(loc, timeout=3).read().decode()
            if "NX-Cast" not in desc:
                continue
            for blk in re.findall(r"<service>(.*?)</service>", desc, re.S):
                if "AVTransport" in blk:
                    ctrl = re.search(r"<controlURL>(.*?)<", blk).group(1)
                    base = re.match(r"(https?://[^/]+)", loc).group(1)
                    return base + ("" if ctrl.startswith("/") else "/") + ctrl, loc
    except socket.timeout:
        pass
    sys.exit("NX-Cast bulunamadı — Switch'te NX-Cast açık mı?")


def soap(ctrl, action, body=""):
    env = (
        '<?xml version="1.0" encoding="utf-8"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
        's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body>'
        f'<u:{action} xmlns:u="urn:schemas-upnp-org:service:AVTransport:1"><InstanceID>0</InstanceID>{body}'
        f'</u:{action}></s:Body></s:Envelope>'
    )
    req = urllib.request.Request(
        ctrl,
        env.encode(),
        {
            "Content-Type": 'text/xml; charset="utf-8"',
            "SOAPAction": f'"urn:schemas-upnp-org:service:AVTransport:1#{action}"',
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status
    except Exception:
        return 0


def get_transport_state(ctrl):
    try:
        env = (
            '<?xml version="1.0" encoding="utf-8"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
            's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body>'
            '<u:GetTransportInfo xmlns:u="urn:schemas-upnp-org:service:AVTransport:1"><InstanceID>0</InstanceID>'
            '</u:GetTransportInfo></s:Body></s:Envelope>'
        )
        req = urllib.request.Request(
            ctrl,
            env.encode(),
            {
                "Content-Type": 'text/xml; charset="utf-8"',
                "SOAPAction": '"urn:schemas-upnp-org:service:AVTransport:1#GetTransportInfo"',
            },
        )
        with urllib.request.urlopen(req, timeout=3) as resp:
            content = resp.read().decode()
            m = re.search(r"<CurrentTransportState>(.*?)</CurrentTransportState>", content)
            return m.group(1) if m else "UNKNOWN"
    except Exception:
        return "UNKNOWN"


class StreamHandler(http.server.BaseHTTPRequestHandler):
    def do_HEAD(self):
        self.send_response(200)
        self.send_header("Content-Type", "video/mp2t")
        self.end_headers()

    def do_GET(self):
        self.do_HEAD()
        urls = list(current_stream["urls"])
        start = current_stream["start"]
        if not urls:
            return

        cmd = ["ffmpeg", "-loglevel", "error"]
        for u in urls:
            cmd += ["-reconnect", "1", "-reconnect_streamed", "1", "-reconnect_delay_max", "5"]
            if start and start != "0":
                cmd += ["-ss", start]
            cmd += ["-i", u]
        cmd += ["-map", "0:v:0", "-map", f"{len(urls)-1}:a:0", "-c", "copy", "-f", "mpegts", "pipe:1"]

        p = subprocess.Popen(cmd, stdout=subprocess.PIPE)
        current_stream["procs"].append(p)
        try:
            while chunk := p.stdout.read(65536):
                self.wfile.write(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass
        finally:
            try:
                p.kill()
            except Exception:
                pass
            if p in current_stream["procs"]:
                current_stream["procs"].remove(p)

    def log_message(self, *a):
        print("switch:", self.requestline, flush=True)


class ThreadingServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def main():
    # hypridle suspend engelleme
    if not os.environ.get("YT_CAST_INHIBITED"):
        os.environ["YT_CAST_INHIBITED"] = "1"
        os.execvp(
            "systemd-inhibit",
            [
                "systemd-inhibit",
                "--what=sleep:idle",
                "--who=yt-cast",
                "--why=Switch'e yayın",
                sys.executable,
                os.path.abspath(__file__),
                *sys.argv[1:],
            ],
        )

    ap = argparse.ArgumentParser(description="Switch NX-Cast Video Streamer")
    ap.add_argument("urls", nargs="+", help="Video veya YouTube URL'leri")
    ap.add_argument("--quality", type=int, default=720)
    ap.add_argument("--start", default="0", help="başlangıç zamanı, ör. 4:30")
    a = ap.parse_args()

    ctrl, _ = discover()
    myip = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    myip.connect((re.match(r"https?://([^:/]+)", ctrl).group(1), 9))
    myip = myip.getsockname()[0]

    srv = ThreadingServer(("0.0.0.0", PORT), StreamHandler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    total_videos = len(a.urls)

    try:
        for idx, video_url in enumerate(a.urls):
            fmt = (
                f"bv*[vcodec^=avc1][height<={a.quality}][fps<=30][protocol^=m3u8]+ba[protocol^=m3u8]/"
                f"bv*[vcodec^=avc1][height<={a.quality}][fps<=30]+ba[acodec^=mp4a]/"
                f"b[height<={a.quality}]/"
                f"best"  # canlı IPTV/tek birleşik akış yedeği (yükseklik metadata'sı yoksa)
            )
            out = subprocess.run(
                ["yt-dlp", "-g", "-f", fmt, "--get-title", video_url],
                capture_output=True,
                text=True,
            )
            lines = out.stdout.strip().splitlines()
            if out.returncode or len(lines) < 2:
                print(f"[{idx+1}/{total_videos}] yt-dlp hata ({video_url}):\n{out.stderr}", flush=True)
                continue

            title, stream_urls = lines[0], lines[1:]

            # Önceki ffmpeg süreçlerini sonlandır
            for p in list(current_stream["procs"]):
                try:
                    p.kill()
                except Exception:
                    pass
            current_stream["procs"].clear()

            current_stream["urls"] = stream_urls
            current_stream["start"] = a.start if idx == 0 else "0"

            media = f"http://{myip}:{PORT}/stream.ts"
            meta = (
                '<DIDL-Lite xmlns="urn:schemas-upnp-org:metadata-1-0/DIDL-Lite/" '
                'xmlns:dc="http://purl.org/dc/elements/1.1/" '
                'xmlns:upnp="urn:schemas-upnp-org:metadata-1-0/upnp/">'
                f'<item id="0" parentID="-1" restricted="1">'
                f'<dc:title>{escape(title)}</dc:title>'
                f'<upnp:class>object.item.videoItem</upnp:class>'
                f'<res protocolInfo="http-get:*:video/mp2t:*">{escape(media)}</res>'
                f'</item></DIDL-Lite>'
            )

            soap(ctrl, "Stop", "")
            time.sleep(0.5)
            print(f"[{idx+1}/{total_videos}] Oynatılıyor: {title}", flush=True)
            soap(
                ctrl,
                "SetAVTransportURI",
                f"<CurrentURI>{escape(media)}</CurrentURI><CurrentURIMetaData>{escape(meta)}</CurrentURIMetaData>",
            )
            soap(ctrl, "Play", "<Speed>1</Speed>")

            # Oynatmanın başlamasını bekle (en fazla 25 saniye)
            has_started = False
            for _ in range(25):
                time.sleep(1.0)
                st = get_transport_state(ctrl)
                if st in ("PLAYING", "TRANSITIONING"):
                    has_started = True
                    break

            # Oynatma sürdüğü sürece bekle
            consecutive_unknown = 0
            playing_seconds = 0
            while True:
                time.sleep(3.0)
                st = get_transport_state(ctrl)

                if st == "UNKNOWN":
                    consecutive_unknown += 1
                    if consecutive_unknown >= 10:
                        print("NX-Cast bağlantısı koptu.", flush=True)
                        break
                    continue
                else:
                    consecutive_unknown = 0

                if st in ("PLAYING", "TRANSITIONING"):
                    has_started = True
                    playing_seconds += 3

                # Oynatma başlamış ve artık durmuşsa (en az 12 saniye oynatıldıktan sonra)
                if has_started and playing_seconds >= 12 and st in ("STOPPED", "NO_MEDIA_PRESENT"):
                    break

            print(f"[{idx+1}/{total_videos}] Tamamlandı: {title}", flush=True)
            time.sleep(1.5)

        print("Tüm oynatma listesi tamamlandı.", flush=True)
    except KeyboardInterrupt:
        pass
    finally:
        soap(ctrl, "Stop", "")
        for p in list(current_stream["procs"]):
            try:
                p.kill()
            except Exception:
                pass


if __name__ == "__main__":
    main()
