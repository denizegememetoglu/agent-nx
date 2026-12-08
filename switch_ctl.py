#!/usr/bin/env python3
"""Nintendo Switch Remote Automation & CLI Controller

Tek bir komutla Switch üzerinde işlemler (video oynatma, menü geçişleri,
hbmenu açma, oyun kapatma, durum ve ekran görüntüsü) gerçekleştirir.
sys-autopilot (HTTP port 4150) ve NX-Cast (DLNA/UPnP) protokollerini kullanır.
"""

import argparse
import json
import os
import re
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Dict, List, Optional, Tuple

# Ayarlar ortam değişkenlerinden okunur (bkz. .env.example).
SWITCH_PORT = int(os.environ.get("SWITCH_PORT", "4150"))
TOKEN_PATH = os.path.expanduser(os.environ.get("SWITCH_TOKEN_FILE", "~/.config/sys-autopilot/token"))
IP_CACHE_PATH = os.path.expanduser("~/.cache/switch-ip")
LOG_PATH = os.path.expanduser("~/.local/state/switch-yt-cast.log")
# realpath: skill/scripts/switch_ctl.py symlink olarak da çalışabilsin
YT_CAST_SCRIPT = os.path.join(os.path.dirname(os.path.realpath(__file__)), "cast", "yt-cast.py")


class SwitchClient:
    """sys-autopilot HTTP istemcisi."""

    def __init__(self, ip: Optional[str] = None):
        self.token = self._load_token()
        self.ip = ip or os.environ.get("SWITCH_IP") or self.find_ip()

    @staticmethod
    def _load_token() -> str:
        if not os.path.isfile(TOKEN_PATH):
            raise RuntimeError(f"sys-autopilot token bulunamadı: {TOKEN_PATH}")
        with open(TOKEN_PATH, "r", encoding="utf-8") as f:
            return f.read().strip()

    def probe_ip(self, test_ip: str, timeout: float = 1.0) -> bool:
        url = f"http://{test_ip}:{SWITCH_PORT}/status"
        req = urllib.request.Request(url, headers={"Authorization": f"Bearer {self.token}"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.status == 200
        except Exception:
            return False

    def find_ip(self) -> str:
        # 1. Önce önbelleğe bak
        if os.path.isfile(IP_CACHE_PATH):
            try:
                with open(IP_CACHE_PATH, "r", encoding="utf-8") as f:
                    cached = f.read().strip()
                if cached and self.probe_ip(cached, timeout=1.2):
                    return cached
            except Exception:
                pass

        # 2. Yerel subnet'i tara
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(("1.1.1.1", 80))
            local_ip = s.getsockname()[0]
        except Exception:
            raise RuntimeError("Yerel IP belirlenemedi; SWITCH_IP ortam değişkenini ayarla")
        finally:
            s.close()

        subnet_prefix = ".".join(local_ip.split(".")[:3])

        # Hızlı çoklu tarama
        import concurrent.futures

        def check_host(host_num: int) -> Optional[str]:
            target = f"{subnet_prefix}.{host_num}"
            if self.probe_ip(target, timeout=1.0):
                return target
            return None

        found = None
        with concurrent.futures.ThreadPoolExecutor(max_workers=50) as executor:
            futures = [executor.submit(check_host, i) for i in range(1, 255)]
            for fut in concurrent.futures.as_completed(futures):
                res = fut.result()
                if res:
                    found = res
                    break

        if not found:
            raise RuntimeError("Nintendo Switch yerel ağda bulunamadı (Switch açık mı, aynı WiFi'da mı?)")

        os.makedirs(os.path.dirname(IP_CACHE_PATH), exist_ok=True)
        with open(IP_CACHE_PATH, "w", encoding="utf-8") as f:
            f.write(found)
        return found

    def api(self, method: str, path: str, body: Optional[dict] = None, timeout: float = 3.0) -> dict:
        url = f"http://{self.ip}:{SWITCH_PORT}{path}"
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json",
        }
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                content = resp.read().decode("utf-8")
                return json.loads(content) if content else {"ok": True}
        except urllib.error.HTTPError as e:
            err_body = e.read().decode("utf-8", errors="ignore")
            raise RuntimeError(f"HTTP {e.code} ({path}): {err_body}")
        except Exception as e:
            raise RuntimeError(f"İstek hatası ({path}): {e}")

    def status(self) -> dict:
        return self.api("GET", "/status")

    def screenshot(self, out_path: str) -> str:
        url = f"http://{self.ip}:{SWITCH_PORT}/screenshot"
        req = urllib.request.Request(url, headers={"Authorization": f"Bearer {self.token}"})
        os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
        with urllib.request.urlopen(req, timeout=4.0) as resp:
            data = resp.read()
        with open(out_path, "wb") as f:
            f.write(data)
        return out_path

    def tap(self, buttons: List[str], duration_ms: int = 100):
        return self.api("POST", "/input/tap", {"buttons": buttons, "durationMs": duration_ms})

    def hold(self, buttons: List[str]):
        return self.api("POST", "/input/hold", {"buttons": buttons})

    def release(self, buttons: List[str]):
        return self.api("POST", "/input/release", {"buttons": buttons})

    def clear(self):
        return self.api("POST", "/input/clear")

    def titles(self) -> List[dict]:
        res = self.api("GET", "/titles")
        return res.get("titles", [])

    def power_sleep(self):
        return self.api("POST", "/power/sleep")

    def power_restart(self):
        return self.api("POST", "/power/restart")


SCREEN_PATH = os.path.expanduser("~/.cache/switch-screen.jpg")
OCR_SCALE = 1.5


def ocr_elements(image_path: str) -> List[dict]:
    """Ekran görüntüsünü PC'de tesseract ile okur; her satır için metin ve merkez noktası döner.
    Gri + 1.5x büyütme renkli buton ve küçük yazıları yakalatıyor; koordinatlar orijinal 1280x720'ye geri ölçeklenir.
    """
    prep = os.path.splitext(image_path)[0] + "-ocr.pgm"  # sıkıştırmasız, PNG'den hızlı
    subprocess.run(["magick", image_path, "-colorspace", "Gray", "-resize", f"{OCR_SCALE * 100:.0f}%", prep], check=True)
    out = subprocess.run(
        ["tesseract", prep, "stdout", "-l", "eng", "--psm", "11", "tsv"],
        capture_output=True, text=True, check=True,
    ).stdout
    lines: Dict[tuple, dict] = {}
    for row in out.splitlines()[1:]:
        cols = row.split("\t")
        if len(cols) < 12 or not cols[11].strip() or float(cols[10]) < 40:
            continue
        x, y, w, h = map(int, cols[6:10])
        key = tuple(map(int, cols[1:5]))
        ln = lines.setdefault(key, {"words": [], "x0": x, "y0": y, "x1": x + w, "y1": y + h})
        ln["words"].append(cols[11].strip())
        ln["x0"], ln["y0"] = min(ln["x0"], x), min(ln["y0"], y)
        ln["x1"], ln["y1"] = max(ln["x1"], x + w), max(ln["y1"], y + h)
    elems = [
        {"text": " ".join(l["words"]), "x": round((l["x0"] + l["x1"]) / 2 / OCR_SCALE), "y": round((l["y0"] + l["y1"]) / 2 / OCR_SCALE)}
        for l in lines.values()
    ]
    # ikon gürültüsünü at: en az 2 harf/rakam olmalı
    elems = [e for e in elems if sum(c.isalnum() for c in e["text"]) >= 2]
    return sorted(elems, key=lambda e: (e["y"] // 12, e["x"]))


def print_elements(elems: List[dict], as_json: bool = False):
    if as_json:
        print(json.dumps(elems, ensure_ascii=False, indent=2))
        return
    for i, e in enumerate(elems):
        print(f"[{i}] {e['text']}  ({e['x']},{e['y']})")


class NXCastManager:
    """NX-Cast (DLNA/UPnP) ve yt-cast süreç yöneticisi."""

    @staticmethod
    def discover(timeout: float = 1.0) -> Tuple[bool, Optional[str], Optional[str]]:
        """NX-Cast DLNA servisini keşfeder.
        Döner: (çalışıyor_mu, ctrl_url, location_url)
        """
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(timeout)
        msg = (
            b'M-SEARCH * HTTP/1.1\r\n'
            b'HOST: 239.255.255.250:1900\r\n'
            b'MAN: "ssdp:discover"\r\n'
            b'MX: 1\r\n'
            b'ST: urn:schemas-upnp-org:service:AVTransport:1\r\n\r\n'
        )
        s.sendto(msg, ("239.255.255.250", 1900))
        start_time = time.time()
        while time.time() - start_time < timeout:
            try:
                data, _ = s.recvfrom(4096)
                m = re.search(rb"(?i)location:\s*(\S+)", data)
                if not m:
                    continue
                loc = m.group(1).decode()
                try:
                    desc = urllib.request.urlopen(loc, timeout=1.0).read().decode()
                except Exception:
                    continue
                if "NX-Cast" in desc:
                    ctrl_match = re.search(r"<controlURL>(.*?)<", desc)
                    ctrl = ctrl_match.group(1) if ctrl_match else "/AVTransport/action"
                    base = re.match(r"(https?://[^/]+)", loc).group(1)
                    full_ctrl = base + ("" if ctrl.startswith("/") else "/") + ctrl
                    s.close()
                    return True, full_ctrl, loc
            except socket.timeout:
                break
            except Exception:
                pass
        s.close()
        return False, None, None

    @staticmethod
    def soap_action(ctrl_url: str, action: str, body: str = "") -> bool:
        env = (
            '<?xml version="1.0" encoding="utf-8"?>'
            '<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
            's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/">'
            f'<s:Body><u:{action} xmlns:u="urn:schemas-upnp-org:service:AVTransport:1">'
            f'<InstanceID>0</InstanceID>{body}'
            f'</u:{action}></s:Body></s:Envelope>'
        )
        req = urllib.request.Request(
            ctrl_url,
            env.encode("utf-8"),
            {
                "Content-Type": 'text/xml; charset="utf-8"',
                "SOAPAction": f'"urn:schemas-upnp-org:service:AVTransport:1#{action}"',
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=3.0) as resp:
                return resp.status == 200
        except Exception:
            return False

    @staticmethod
    def stop_active_cast():
        """Eski yt-cast ve ffmpeg süreçlerini sonlandırır."""
        # Varsa çalışan yt-cast'e Stop sinyali ver
        running, ctrl, _ = NXCastManager.discover(timeout=0.5)
        if running and ctrl:
            NXCastManager.soap_action(ctrl, "Stop")

        # Yerel süreçleri sonlandır
        subprocess.run(["pkill", "-f", "yt-cast.py"], capture_output=True)
        subprocess.run(["pkill", "-f", "ffmpeg.*pipe:1"], capture_output=True)
        time.sleep(0.2)

    @staticmethod
    def start_cast_daemon(urls, quality: int = 720, start: str = "0") -> int:
        """yt-cast.py'yi setsid ve systemd-inhibit altında arka planda başlatır."""
        NXCastManager.stop_active_cast()
        os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)

        url_list = urls if isinstance(urls, list) else [urls]
        cmd = [
            "systemd-inhibit",
            "--what=sleep:idle",
            "--who=yt-cast",
            "--why=Switch'e yayın",
            sys.executable,
            YT_CAST_SCRIPT,
            *url_list,
            "--quality",
            str(quality),
            "--start",
            start,
        ]

        with open(LOG_PATH, "a", encoding="utf-8") as log_f:
            p = subprocess.Popen(
                cmd,
                stdout=log_f,
                stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL,
                start_new_session=True,
            )
        return p.pid


class SwitchController:
    """Yüksek seviyeli, deterministik Switch orkestrasyonu."""

    def __init__(self, client: Optional[SwitchClient] = None):
        self.client = client or SwitchClient()

    def read_screen(self) -> List[dict]:
        """Anlık ekranı alıp OCR'lar."""
        return ocr_elements(self.client.screenshot(SCREEN_PATH))

    def settled_screen(self, timeout: float = 6.0) -> List[dict]:
        """Art arda iki okumada metin aynı kalana kadar bekler (yükleme ekranını bitmiş sanmamak için)."""
        prev = None
        deadline = time.time() + timeout
        while True:
            elems = self.read_screen()
            texts = [e["text"] for e in elems]
            if texts == prev or time.time() > deadline:
                return elems
            prev = texts

    def wait_text(self, text: str, absent: bool = False, timeout: float = 10.0) -> Tuple[bool, List[dict]]:
        """Metin ekranda görünene (absent=True ise kaybolana) kadar bekler; büyük/küçük harf duyarsız."""
        needle = text.lower()
        deadline = time.time() + timeout
        while True:
            elems = self.read_screen()
            found = any(needle in e["text"].lower() for e in elems)
            if found != absent:
                return True, elems
            if time.time() > deadline:
                return False, elems

    def home(self):
        """Home menüsüne döner."""
        self.client.tap(["HOME"], duration_ms=100)
        time.sleep(0.3)

    def close_active_game(self):
        """Mevcut açık oyunu kapatır: HOME -> X -> A."""
        self.client.tap(["HOME"], duration_ms=100)
        time.sleep(0.35)
        self.client.tap(["X"], duration_ms=100)
        time.sleep(0.35)
        self.client.tap(["A"], duration_ms=100)
        time.sleep(0.6)

    def open_hbmenu(self):
        """Homebrew menüsünü (Title Override / Full RAM modu) açar.
        Home menüsünde seçili oyun kartında R basılı tutularak açılır.
        """
        # Önce açık oyunu kapatıp Home'a gel
        self.close_active_game()
        time.sleep(0.4)

        # R basılı tut, sonra R+A ile oyunu aç, sonra bırak
        self.client.hold(["R"])
        time.sleep(0.15)
        self.client.hold(["R", "A"])
        time.sleep(0.25)
        self.client.clear()
        time.sleep(1.0)

    def launch_nx_cast(self, max_wait: float = 6.0) -> bool:
        """NX-Cast'in açık olduğundan emin olur; açık değilse hbmenu'den başlatır."""
        # 1. Zaten açık mı?
        # ÖNEMLİ: NX-Cast video decode ederken SSDP yanıtı gecikebilir. Tek kısa
        # probe (0.6s) yanlış "kapalı" verirse open_hbmenu() HOME→X→A basıp
        # ÇALIŞAN NX-Cast'i ana ekrana atıyordu. Birkaç kez dene; sadece gerçekten
        # bulunamazsa hbmenu akışına geç.
        for _ in range(4):
            running, _, _ = NXCastManager.discover(timeout=1.5)
            if running:
                return True

        # 2. Açık değilse hbmenu'ye geç
        self.open_hbmenu()

        # hbmenu'de NX-Cast konumu: Moonlight'tan 2 sağda veya hbmenu menüsünde
        # hbmenu alfabetik sıralıdır. Güvenli geçiş:
        # Moonlight'a gitmek veya sağa ilerleyip A basmak
        # Önceki doğrulanmış bilgi: NX-Cast Moonlight'tan 2 sağda.
        # İki kez SAĞ ve A:
        time.sleep(0.5)
        self.client.tap(["RIGHT"], duration_ms=100)
        time.sleep(0.2)
        self.client.tap(["RIGHT"], duration_ms=100)
        time.sleep(0.2)
        self.client.tap(["A"], duration_ms=150)

        # NX-Cast SSDP'de görünene kadar bekle
        start_t = time.time()
        while time.time() - start_t < max_wait:
            running, _, _ = NXCastManager.discover(timeout=0.5)
            if running:
                return True
            time.sleep(0.3)

        return False

    def play_video(self, urls, quality: int = 720, start: str = "0") -> dict:
        """Tek komutla video veya oynatma listesi açar:
        1. NX-Cast açık mı kontrol eder, değilse anında deterministik açar.
        2. Arka planda yayını başlatır.
        3. NX-Cast ana menüde takıldıysa Player ekranına geçirir (B tuşu).
        """
        # Adım 1: NX-Cast hazırla
        ready = self.launch_nx_cast()
        if not ready:
            # Bir kez daha deneyelim (bazen ilk hbmenu açılışında imleç ilk sıradadır)
            time.sleep(0.5)
            ready = self.launch_nx_cast()

        # Adım 2: Yayını başlat
        url_list = urls if isinstance(urls, list) else [urls]
        pid = NXCastManager.start_cast_daemon(url_list, quality=quality, start=start)

        time.sleep(1.0)

        return {
            "status": "playing",
            "urls": url_list,
            "quality": quality,
            "start": start,
            "daemon_pid": pid,
            "log": LOG_PATH,
        }

    def stop_video(self) -> dict:
        """Aktif video yayınını durdurur."""
        NXCastManager.stop_active_cast()
        return {"status": "stopped"}


def cmd_video(args, ctrl: SwitchController):
    res = ctrl.play_video(args.url, quality=args.quality, start=args.start)
    print(json.dumps(res, ensure_ascii=False, indent=2))


def cmd_stop_video(args, ctrl: SwitchController):
    res = ctrl.stop_video()
    print(json.dumps(res, ensure_ascii=False, indent=2))


def cmd_status(args, ctrl: SwitchController):
    status_data = ctrl.client.status()
    running, ctrl_url, _ = NXCastManager.discover(timeout=0.5)
    status_data["nx_cast_running"] = running
    status_data["ip"] = ctrl.client.ip
    print(json.dumps(status_data, ensure_ascii=False, indent=2))


def cmd_screenshot(args, ctrl: SwitchController):
    out = args.output or os.path.expanduser("~/.cache/switch-screen.jpg")
    path = ctrl.client.screenshot(out)
    print(path)


def cmd_hbmenu(args, ctrl: SwitchController):
    ctrl.open_hbmenu()
    print(json.dumps({"ok": True, "message": "hbmenu (full ram) açıldı"}))


def cmd_home(args, ctrl: SwitchController):
    ctrl.home()
    print(json.dumps({"ok": True, "message": "Home menüsüne dönüldü"}))


def cmd_close(args, ctrl: SwitchController):
    ctrl.close_active_game()
    print(json.dumps({"ok": True, "message": "Açık oyun kapatıldı"}))


def cmd_press(args, ctrl: SwitchController):
    buttons = [b.upper() for b in args.buttons]
    ctrl.client.tap(buttons, duration_ms=args.duration)
    if args.observe:
        print_elements(ctrl.settled_screen())
        return
    print(json.dumps({"ok": True, "pressed": buttons}))


def cmd_elements(args, ctrl: Optional[SwitchController]):
    elems = ocr_elements(args.image) if args.image else ctrl.read_screen()
    print_elements(elems, args.json)


def cmd_wait(args, ctrl: SwitchController):
    ok, elems = ctrl.wait_text(args.text, absent=args.absent, timeout=args.timeout)
    print_elements(elems)
    if not ok:
        print(f"Zaman aşımı: '{args.text}' {'kaybolmadı' if args.absent else 'görünmedi'}", file=sys.stderr)
        sys.exit(1)


def cmd_titles(args, ctrl: SwitchController):
    titles = ctrl.client.titles()
    print(json.dumps(titles, ensure_ascii=False, indent=2))


def cmd_sleep(args, ctrl: SwitchController):
    res = ctrl.client.power_sleep()
    print(json.dumps(res, ensure_ascii=False, indent=2))


def main():
    parser = argparse.ArgumentParser(
        description="Nintendo Switch Remote Automation CLI",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # video / play
    p_video = sub.add_parser("video", aliases=["play", "cast"], help="Switch'te video/YouTube oynat")
    p_video.add_argument("url", nargs="+", help="Video veya YouTube URL'leri")
    p_video.add_argument("--quality", type=int, default=720, help="Maksimum video kalitesi (varsayılan: 720)")
    p_video.add_argument("--start", default="0", help="Başlangıç süresi (ör. 4:30)")
    p_video.set_defaults(func=cmd_video)

    # stop-video
    p_stop = sub.add_parser("stop-video", aliases=["stop"], help="Aktif video yayınını durdur")
    p_stop.set_defaults(func=cmd_stop_video)

    # status
    p_status = sub.add_parser("status", help="Konsol durumu, pil, FW ve NX-Cast durumu")
    p_status.set_defaults(func=cmd_status)

    # screenshot
    p_sc = sub.add_parser("screenshot", aliases=["ss"], help="Ekran görüntüsü al")
    p_sc.add_argument("output", nargs="?", default=None, help="Çıktı dosya yolu (varsayılan: ~/.cache/switch-screen.jpg)")
    p_sc.set_defaults(func=cmd_screenshot)

    # hbmenu
    p_hb = sub.add_parser("hbmenu", help="Homebrew menüsünü aç (Title Override / Full RAM)")
    p_hb.set_defaults(func=cmd_hbmenu)

    # home
    p_home = sub.add_parser("home", help="Home menüsüne dön")
    p_home.set_defaults(func=cmd_home)

    # close
    p_close = sub.add_parser("close", aliases=["close-game"], help="Açık oyunu kapat")
    p_close.set_defaults(func=cmd_close)

    # press
    p_press = sub.add_parser("press", aliases=["tap"], help="Tuş veya tuş kombinasyonuna bas")
    p_press.add_argument("buttons", nargs="+", help="Tuş isimleri: A, B, X, Y, HOME, R, L, ZL, ZR, PLUS, MINUS vb.")
    p_press.add_argument("--duration", type=int, default=100, help="Basılı tutma süresi (ms)")
    p_press.add_argument("--observe", action="store_true", help="Bastıktan sonra ekran oturunca OCR metnini yazdır")
    p_press.set_defaults(func=cmd_press)

    # elements
    p_el = sub.add_parser("elements", aliases=["read"], help="Ekrandaki metinleri OCR ile oku (satır + merkez noktası)")
    p_el.add_argument("--image", help="Switch yerine bu görüntü dosyasını oku")
    p_el.add_argument("--json", action="store_true", help="JSON çıktı")
    p_el.set_defaults(func=cmd_elements)

    # wait
    p_wait = sub.add_parser("wait", help="Metin ekranda görünene/kaybolana kadar bekle")
    p_wait.add_argument("text", help="Aranan metin (büyük/küçük harf duyarsız)")
    p_wait.add_argument("--absent", action="store_true", help="Metin kaybolana kadar bekle")
    p_wait.add_argument("--timeout", type=float, default=10.0, help="Saniye (varsayılan: 10)")
    p_wait.set_defaults(func=cmd_wait)

    # titles
    p_titles = sub.add_parser("titles", help="Kurulu oyunları listele")
    p_titles.set_defaults(func=cmd_titles)

    # sleep
    p_sleep = sub.add_parser("sleep", help="Konsolu uyku moduna al")
    p_sleep.set_defaults(func=cmd_sleep)

    args = parser.parse_args()

    try:
        # --image ile offline OCR'da Switch'e bağlanma
        ctrl = None if getattr(args, "image", None) else SwitchController()
        args.func(args, ctrl)
    except Exception as e:
        print(f"Hata: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
