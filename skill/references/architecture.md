# Nintendo Switch Remote Control Architecture

## System Overview

- **Hardware**: Nintendo Switch running Atmosphere CFW
- **Remote Bridge Module**: `sys-autopilot` v1.5.0 (Low-memory patched edition, port 4150)
- **DLNA Receiver Homebrew**: `NX-Cast` (DLNA AVTransport renderer, port 49152)

---

## 1. sys-autopilot Module

- **Port**: `4150` (HTTP REST + MCP protocol)
- **Authentication**: Bearer token located at `~/.config/sys-autopilot/token`
- **Memory footprint**: Inner heap patched to 512 KiB (peak usage ~344 KiB).
- **Core Endpoints**:
  - `GET /status`: Returns battery %, charging status, FW version, uptime, heap.
  - `GET /screenshot`: Captures JPEG image directly from VI buffer (1280x720).
  - `POST /input/tap`: Taps buttons `{ "buttons": ["A"], "durationMs": 100 }`.
  - `POST /input/hold`: Holds buttons.
  - `POST /input/release`: Releases buttons.
  - `POST /input/clear`: Releases all buttons and recenters analog sticks.
  - `GET /titles`: Lists installed NAND/SD titles.
  - `POST /power/sleep`: Puts console to sleep.
  - `POST /power/restart`: Reboots console.

---

## 2. Title Override (Full RAM) vs Applet Mode

- **Applet Mode**: Opening the Album icon directly boots `hbmenu` in Applet mode, which restricts RAM allocation to ~400 MB. Heavy applications (NX-Cast, Moonlight, web browsers) can crash or run out of memory.
- **Title Override (Full RAM)**: Holding `R` while launching an installed retail game or gamecard boots `hbmenu` under the game's execution context, granting access to 3+ GB of system memory.
- **Automated Sequence**:
  1. `tap HOME`
  2. `tap X` -> `tap A` (close currently running game if any)
  3. `hold R`
  4. `hold R, A`
  5. `clear`
  6. Wait ~800ms for hbmenu to initialize.

---

## 3. NX-Cast & Video Pipeline

- **NX-Cast**: Open-source DLNA MediaRenderer homebrew for Nintendo Switch.
- **Discovery**: SSDP M-SEARCH query to multicast address `239.255.255.250:1900` searching for `urn:schemas-upnp-org:service:AVTransport:1`. Responds with description XML pointing to control URL `/AVTransport/action`.
- **yt-cast Pipeline**:
  1. `yt-dlp`: Fetches separate video + audio streams from YouTube/web URL (constrained to `<=30fps` to avoid NX-Cast hardware buffer stalls).
  2. `ffmpeg`: Demuxes and remuxes streams into an MPEG-TS container without re-encoding (`-c copy -f mpegts`).
  3. `http.server`: Streams MPEG-TS live on local port `8765`.
  4. `UPnP SOAP`: Sends `SetAVTransportURI` and `Play` commands to NX-Cast.
  5. `systemd-inhibit`: Inhibits Arch Linux laptop sleep/idle during active playback.
