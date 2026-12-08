# agent-nx

Scripts and an agent skill for controlling a homebrew-enabled Nintendo Switch (Atmosphere CFW)
from a Linux PC over the local network: remote button input and screenshots, streaming web
videos to the console, and installing your own game backups.

Status: personal project, published as is. Most of it was written for one Arch Linux laptop and
one console. Only syntax checks (`py_compile`, `bash -n`) were run while preparing this
repository. Nothing was run against a console during that process, so treat every
feature below as "worked for the author at some point", not as tested.

## What is in here

- `switch_ctl.py`: CLI (`status`, `screenshot`, `press`, `hbmenu`, `home`, `close`, `video`,
  `elements`, `wait`, `titles`, `sleep`). Talks to the `sys-autopilot` sysmodule over HTTP and to
  NX-Cast over DLNA/SSDP. Screen reading uses `tesseract` OCR on the PC.
- `skill/`: agent skill (`SKILL.md`, architecture notes) that lets an AI agent drive the console
  through that CLI. `skill/scripts/switch_ctl.py` is a symlink to the root script.
- `cast/yt-cast.py`: `yt-dlp` + `ffmpeg` to MPEG-TS over HTTP, then SetAVTransportURI/Play to NX-Cast.
- `sys-autopilot/`: client script, notes, a low-memory patch and `memprobe` (a small NRO that
  measures free System memory). The sysmodule itself is upstream code, not included.
- Install helpers for your own game backups: `lan-install.sh` (ns-usbloader, Awoo over LAN),
  `usb-install.sh` (Awoo over USB), `dbi-install.sh`, `run-backend.sh`, `interactive-install.sh`,
  `auto-monitor-install.sh`, `auto-mtp-install.py`, `organize_games.py` (extracts downloaded archives).
- `switch-video-server.py`, `video-stream.sh`: serve a local folder over HTTP for an NXMP source.
- `xbox-bridge/xbox_bridge.py`: relays an Xbox pad (evdev) to a Switch running sys-hidplus over UDP.
- `pc-tools/`: `nxlink.py` (NRO sender), `bt_agent.py` (BlueZ auto-pairing agent), `run-nxbt.py` wrapper.
- `voice-recorder/`: only a plan and a Makefile scaffold. There is no source yet.
- `docs/agent-instructions.md`: short rules for agents working in this repository.

## Requirements

- A Nintendo Switch with Atmosphere CFW, and `sys-autopilot` installed on it for `switch_ctl.py`.
- Linux PC on the same LAN. Python 3, `curl`, `ffmpeg`, `yt-dlp`, `tesseract`, ImageMagick (`magick`).
- For installs: `ns-usbloader` (and `lsusb`); for DBI: `pyusb`, `tkinter`, libusb; for MTP: `jmtpfs`; `7z` for archives.
- For building NROs and sysmodules: devkitPro with `switch-dev`.

## Setup

```bash
cp .env.example .env     # fill in what you need
set -a; source .env; set +a
```

Create the sys-autopilot token on the console (`sdmc:/config/sys-autopilot/config.ini`, `token=`)
and put the same value in the file named by `SWITCH_TOKEN_FILE`. If `SWITCH_IP` is empty,
`switch_ctl.py` and `sys-autopilot/switch.sh` scan the local /24 subnet for the console.

Game files go in `games/` (ignored by git) or any folder you pass to the install scripts.
Bring only content you are entitled to use.

## Usage

```bash
./switch_ctl.py status
./switch_ctl.py screenshot out.jpg
./switch_ctl.py press DOWN --observe
./switch_ctl.py video "https://example.com/watch?v=..." --quality 720

# install over Wi-Fi: open Awoo > "Install over LAN or internet" on the console first
./lan-install.sh <SWITCH_IP> [folder]
```

For the agent skill, make `switch` point to `switch_ctl.py` (alias or symlink in `$PATH`) and
install `skill/` the way your agent expects.

## Layout

```
switch_ctl.py            CLI controller
skill/                   agent skill (SKILL.md, references/, scripts/)
cast/                    yt-cast.py
sys-autopilot/           switch.sh, patches, memprobe/
xbox-bridge/             xbox_bridge.py
pc-tools/                nxlink.py, bt_agent.py, run-nxbt.py
voice-recorder/          plan only
docs/                    agent instructions
*.sh, *.py (root)        install and streaming helpers
```

## DBI helpers

`dbi-install.sh`, `run-backend.sh`, `interactive-install.sh` and `auto-monitor-install.sh` expect
the DBI PC backend script at `dbi/dbibackend.py`. It is not included, get it from the DBI project.
`run-backend.sh` and `auto-monitor-install.sh` call it with `--cli`, a local modification that is
not included either, so those two need adapting before they work.

## Third-party code

- `sys-autopilot/`: patches against TooTallNate/sys-autopilot (MIT per its `package.json`).
  The patch files contain upstream context lines.
- `voice-recorder/Makefile`, `sys-autopilot/memprobe/Makefile`:
  derived from the devkitPro libnx template.
- Needs these tools at runtime but does not ship them: ns-usbloader, Awoo Installer, DBI, NX-Cast, NXMP, sys-hidplus.

## Notes

- Code comments and CLI messages are mostly in Turkish.
- Licence: MIT, see `LICENSE`.
