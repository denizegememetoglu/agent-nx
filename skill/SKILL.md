---
name: nintendo-switch
description: Use this skill whenever the user wants to interact with, control, or automate actions on their Nintendo Switch console. Triggers include: playing/streaming videos or YouTube on Switch, opening NX-Cast, launching homebrew or games, opening hbmenu, closing active games, returning to the HOME screen, capturing Switch screenshots, checking battery/CFW status, sending controller inputs, or managing Switch CFW remotely. Always use this skill to run deterministic single-command CLI actions instead of manual step-by-step button/screenshot loops.
---

# Nintendo Switch Automation & Remote Control

This skill enables agents and users to control and automate the Nintendo Switch with deterministic, single-command CLI actions.

> [!IMPORTANT]
> **DO NOT** manually loop through individual button presses, waiting, and screenshot analysis for standard tasks like opening hbmenu, launching NX-Cast, or playing a video.
> Use the unified `switch` CLI tool (`switch`, an alias or symlink to `switch_ctl.py`), which automatically handles state detection, menu traversal, and error recovery in a single synchronous command.

---

## Quick Reference CLI Commands

The CLI tool is globally available in `$PATH` as `switch` (source: `switch_ctl.py` in the repository root; `skill/scripts/switch_ctl.py` links to it).

| Command | Description | What it does under the hood |
| :--- | :--- | :--- |
| `switch video "<url>"` | Play any YouTube/web video on Switch | Detects NX-Cast via SSDP; if closed, closes active game, boots hbmenu with Full-RAM override, launches NX-Cast, and starts background stream |
| `switch stop-video` | Stop active video stream | Sends UPnP `Stop` SOAP action to NX-Cast and terminates local `yt-cast` daemon |
| `switch hbmenu` | Open Homebrew Menu | Closes any running game (`HOME -> X -> A`), holds `R + A` over game icon for Title Override, enters full-memory hbmenu |
| `switch home` | Return to HOME screen | Taps `HOME` button |
| `switch close` | Close running game/applet | Sends `HOME -> X -> A` with safety delays |
| `switch status` | Console & service health check | Queries battery %, charging, FW version, sys-autopilot heap, active Switch IP, and NX-Cast DLNA status |
| `switch screenshot [path]` | Instant 720p screen capture | Downloads JPEG directly from sys-autopilot in <200ms (default: `~/.cache/switch-screen.jpg`) |
| `switch press <KEY...>` | Tap button(s) | Taps one or multiple buttons (`A`, `B`, `X`, `Y`, `HOME`, `R`, `L`, `ZL`, `ZR`, `PLUS`, `MINUS`, `UP`, `DOWN`, `LEFT`, `RIGHT`) |
| `switch titles` | List installed titles | Lists all games installed on NAND and SD card |
| `switch sleep` | Put console to sleep | Sends power sleep request to Atmosphere |

---

## Video Streaming Workflow (`switch video <url>`)

To play a YouTube or web video on the Switch:

```bash
switch video "https://www.youtube.com/watch?v=..." [--quality 720] [--start 4:30]
```

### How it works:
1. **Zero-latency detection**: Probes the network via SSDP M-SEARCH (port 1900) to check if NX-Cast is already active.
   - If NX-Cast is **already running**: It immediately dispatches the video stream without touching any buttons or interrupting the Switch UI.
   - If NX-Cast is **not running**:
     - Sends `HOME -> X -> A` to clean up any suspended title.
     - Performs the Title Override sequence: holds `R`, taps `A`, releases `R` to boot hbmenu with 3+ GB RAM headroom.
     - Navigates to and launches NX-Cast.
     - Waits for NX-Cast's DLNA server to advertise itself.
2. **Streaming pipeline**: Launches `yt-cast.py` wrapped in `systemd-inhibit` (to prevent PC idle sleep) and `setsid` in the background. Stream logs are written to `~/.local/state/switch-yt-cast.log`.
3. **Player switch**: Taps `B` to switch from the NX-Cast menu to the video playback viewport if required.

---

## Troubleshooting & Edge Cases

- **Video stuck on "Playback in progress" text screen:**
  Run `switch press B` to toggle to the player view.
- **High FPS stream stopping on NX-Cast:**
  NX-Cast player can choke on 60fps streams. The CLI defaults to `<=30fps` (`720p30` or `480p30`).
- **IP Change:**
  The Switch uses DHCP. The CLI automatically checks `~/.cache/switch-ip` and rescans the local subnet if the IP changes.

For internal architecture and sys-autopilot API details, see [references/architecture.md](references/architecture.md).

## Ekranı okuma ve bekleme (PC-side OCR, tesseract)
Switch'e hiçbir şey eklemez; `/screenshot` alıp PC'de okur (~2 sn/okuma: screenshot + gri 1.5x OCR). Dokunmatik yok, menüde D-pad ile gez.
- `switch elements [--json]` → `[i] metin  (x,y)` satırları. Görmeden tuşa basma, önce oku.
- `switch press DOWN --observe` → bastıktan sonra ekran oturunca (iki okuma aynı) metni yazdırır. Arka arkaya hızlı tap düşer; her adımı `--observe` ile yap.
- `switch wait "Data Management" [--absent] [--timeout 10]` → metin gelene/gidene kadar bekler, olmazsa exit 1.
- `switch elements --image x.jpg` → Switch'e bağlanmadan dosyadan oku.
