#!/usr/bin/env python3
"""
xbox_bridge.py — relay a BLE Xbox Series (1914) controller paired to THIS PC
to a Switch running the sys-hidplus sysmodule, over WiFi/UDP.

Pipeline:  Xbox pad --BLE--> Linux evdev --> this script --UDP:8000--> sys-hidplus --> virtual Pro Controller

Protocol derived directly from sys-hidplus/source/udp_manager.hpp (struct input_message, packed):
    u16 magic (0x3276), u16 con_count, then 8 controller blocks of:
        u16 con_type, u64 keys, s32 joy_l_x, s32 joy_l_y, s32 joy_r_x, s32 joy_r_y
    con_type: 0=none, 1=Pro Controller.  keys = HidNpadButton bitmask.  sticks: -32767..32767.

Usage:  python3 xbox_bridge.py <SWITCH_IP> [--no-negate-y] [--swap-ab]
"""
import argparse, socket, struct, threading, time, sys

try:
    import evdev
    from evdev import ecodes
except ImportError:
    sys.exit("python-evdev not installed.  Run:  sudo pacman -S python-evdev   (or: pip install evdev)")

MAGIC          = 0x3276
CON_TYPE_PRO   = 1
STICK_MAX      = 32767
SEND_HZ        = 120          # matches the sysmodule's 8ms loop; keeps it from timing out
PORT           = 8000

# HidNpadButton bits (libnx hid.h)
A, B, X, Y          = 0x1, 0x2, 0x4, 0x8
STICK_L, STICK_R    = 0x10, 0x20
L, R, ZL, ZR        = 0x40, 0x80, 0x100, 0x200
PLUS, MINUS         = 0x400, 0x800
DLEFT, DUP, DRIGHT, DDOWN = 0x1000, 0x2000, 0x4000, 0x8000

# Positional mapping (Switch on-screen prompts match physical position).
# Xbox South=bottom, East=right, North=top, West=left.
def button_map(swap_ab):
    m = {
        ecodes.BTN_SOUTH: B,   # bottom  -> Switch B (bottom)
        ecodes.BTN_EAST:  A,   # right   -> Switch A (right)
        ecodes.BTN_NORTH: X,   # top     -> Switch X (top)
        ecodes.BTN_WEST:  Y,   # left    -> Switch Y (left)
        ecodes.BTN_TL:    L,
        ecodes.BTN_TR:    R,
        ecodes.BTN_TL2:   ZL,  # digital fallback if triggers report as buttons
        ecodes.BTN_TR2:   ZR,
        ecodes.BTN_START: PLUS,
        ecodes.BTN_SELECT:MINUS,
        ecodes.BTN_THUMBL:STICK_L,
        ecodes.BTN_THUMBR:STICK_R,
    }
    if swap_ab:  # label mapping: Xbox-A(bottom) confirms as Switch-A
        m[ecodes.BTN_SOUTH] = A
        m[ecodes.BTN_EAST]  = B
        m[ecodes.BTN_NORTH] = Y
        m[ecodes.BTN_WEST]  = X
    return m

def find_pad():
    for path in evdev.list_devices():
        d = evdev.InputDevice(path)
        if any(k in d.name for k in ("Xbox", "Microsoft", "X-Box")):
            return d
    sys.exit("No Xbox controller found in /dev/input. Pair it first, then check `evtest`.")

def pack(state):
    # header + controller 1 populated, controllers 2-8 zeroed
    data = struct.pack('<HH', MAGIC, 1)
    data += struct.pack('<HQiiii', CON_TYPE_PRO, state['keys'],
                        state['lx'], state['ly'], state['rx'], state['ry'])
    data += b'\x00' * (struct.calcsize('<HQiiii') * 7)   # controllers 2..8 = none
    return data

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('switch_ip')
    ap.add_argument('--no-negate-y', action='store_true', help='do not invert Y (flip if up/down reversed)')
    ap.add_argument('--swap-ab', action='store_true', help='label mapping (Xbox A = Switch A) instead of positional')
    ap.add_argument('--trigger-threshold', type=int, default=8192)
    args = ap.parse_args()

    BMAP = button_map(args.swap_ab)
    negate = -1 if not args.no_negate_y else 1
    pad = find_pad()
    print(f"[bridge] using {pad.name} @ {pad.path}  ->  {args.switch_ip}:{PORT}")
    try:
        pad.grab()   # exclusive: keep PC apps from also reacting
    except OSError:
        pass

    # axis ranges for scaling (looked up lazily, cached)
    _rng_cache = {}
    def rng(code):
        try:
            ai = pad.absinfo(code); return ai.min, ai.max
        except Exception:
            return -32768, 32767

    st = {'keys': 0, 'lx': 0, 'ly': 0, 'rx': 0, 'ry': 0}
    lock = threading.Lock()

    def scale(code, val):
        lo, hi = rng(code); mid = (lo + hi) / 2; half = (hi - lo) / 2 or 1
        return max(-STICK_MAX, min(STICK_MAX, int((val - mid) / half * STICK_MAX)))

    def reader():
        for e in pad.read_loop():
            with lock:
                if e.type == ecodes.EV_KEY:
                    bit = BMAP.get(e.code, 0)
                    if bit:
                        st['keys'] = st['keys'] | bit if e.value else st['keys'] & ~bit
                elif e.type == ecodes.EV_ABS:
                    if   e.code == ecodes.ABS_X:  st['lx'] = scale(e.code, e.value)
                    elif e.code == ecodes.ABS_Y:  st['ly'] = negate * scale(e.code, e.value)
                    elif e.code == ecodes.ABS_RX: st['rx'] = scale(e.code, e.value)
                    elif e.code == ecodes.ABS_RY: st['ry'] = negate * scale(e.code, e.value)
                    elif e.code == ecodes.ABS_Z:                      # left trigger (analog)
                        st['keys'] = st['keys'] | ZL if e.value > args.trigger_threshold else st['keys'] & ~ZL
                    elif e.code == ecodes.ABS_RZ:                     # right trigger (analog)
                        st['keys'] = st['keys'] | ZR if e.value > args.trigger_threshold else st['keys'] & ~ZR
                    elif e.code == ecodes.ABS_HAT0X:
                        st['keys'] &= ~(DLEFT | DRIGHT)
                        if e.value < 0: st['keys'] |= DLEFT
                        elif e.value > 0: st['keys'] |= DRIGHT
                    elif e.code == ecodes.ABS_HAT0Y:
                        st['keys'] &= ~(DUP | DDOWN)
                        if e.value < 0: st['keys'] |= DUP
                        elif e.value > 0: st['keys'] |= DDOWN

    threading.Thread(target=reader, daemon=True).start()

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    addr = (args.switch_ip, PORT)
    period = 1.0 / SEND_HZ
    print("[bridge] streaming... (Ctrl+C to stop)")
    try:
        while True:
            with lock:
                pkt = pack(st)
            sock.sendto(pkt, addr)
            time.sleep(period)
    except KeyboardInterrupt:
        print("\n[bridge] stopped")

if __name__ == '__main__':
    main()
