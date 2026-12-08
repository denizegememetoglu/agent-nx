# Instructions for AI agents

This repository lets an agent control a Nintendo Switch running Atmosphere CFW from the
command line. The agent skill itself is in `skill/SKILL.md`.

## Rules

- Prefer the single-command CLI (`switch_ctl.py`) over manual loops of button presses and screenshots.
- Read the screen before pressing buttons: `switch elements`, `switch press <KEY> --observe`, `switch wait "<text>"`.
- Do not read or list the contents of `games/`. If a file there is needed, generate the file list by other means.
- Never print or commit the sys-autopilot token, IP addresses or other device identifiers.
- Do not trigger an online firmware update.
- Power the console off completely before removing the SD card.
- Do not delete installed titles over MTP. Uninstall on the console.
- Do not send anything to the Switch unless the user asked for that action.

## Configuration

All site specific values come from environment variables, see `.env.example`
(`SWITCH_IP`, `SWITCH_PORT`, `SWITCH_TOKEN_FILE`, `GAMES_DOWNLOAD_DIR`, ...).
