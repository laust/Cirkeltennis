"""Tastaturinput til to spillere. Kun standardbiblioteket - ingen GUI, ingen tilladelser.

P1: w = op, z = ned.   P2: i = op, m = ned.   mellemrum starter spillet.   q eller Ctrl-C afslutter.

Tre backends med samme interface (start/stop/poll/controls/quit):
- EvdevKeys   Linux (Raspberry Pi): læser /dev/input/event* direkte. Rigtige tryk/slip,
              virker headless. Kræver at brugeren er i gruppen `input`.
- KittyKeys   Terminal med "kitty keyboard protocol" (iTerm2, kitty, WezTerm, foot,
              Ghostty ...): terminalen melder tryk, repeat og slip.
- TimeoutKeys Fallback til almindelige terminaler: de melder kun tryk/auto-repeat, så en tast
              regnes som holdt en kort tid efter sidste tryk.
"""
import os
import re
import select
import struct
import sys
import termios
import time
import tty

MAP = {"w": (0, -1), "z": (0, 1), "i": (1, -1), "m": (1, 1)}


class _Base:
    quit = False
    start_pressed = False     # sættes når mellemrum trykkes; main nulstiller den

    def start(self):
        pass

    def stop(self):
        pass

    def poll(self):
        pass

    def active(self) -> bool:
        return True

    def controls(self, now: float | None = None) -> tuple[int, int]:
        raise NotImplementedError

    @staticmethod
    def _sum(keys) -> tuple[int, int]:
        out = [0, 0]
        for k in keys:
            p, d = MAP[k]
            out[p] += d
        return (max(-1, min(1, out[0])), max(-1, min(1, out[1])))


class _TtyBase(_Base):
    """Fælles for backends der læser fra stdin i cbreak-tilstand."""

    def __init__(self):
        self._fd = None
        self._old = None

    def start(self):
        if sys.stdin.isatty():
            self._fd = sys.stdin.fileno()
            self._old = termios.tcgetattr(self._fd)
            tty.setcbreak(self._fd)

    def stop(self):
        if self._old is not None:
            termios.tcsetattr(self._fd, termios.TCSADRAIN, self._old)
            self._old = None

    def active(self) -> bool:
        return self._fd is not None

    def _read_ready(self) -> str:
        if self._fd is None:
            return ""
        data = b""
        while select.select([self._fd], [], [], 0)[0]:
            chunk = os.read(self._fd, 1024)
            if not chunk:
                break
            data += chunk
        return data.decode("utf-8", "ignore")

    def poll(self):
        s = self._read_ready()
        if s:
            self.feed(s)


# --------------------------------------------------------------------------- timeout
class TimeoutKeys(_TtyBase):
    FIRST_HOLD = 0.15     # sek et enkelt tryk regnes som holdt
    REPEAT_HOLD = 0.10    # sek efter hvert auto-repeat
    REPEAT_GAP = 0.20     # tryk inden for så lang tid efter forrige regnes som auto-repeat

    def __init__(self):
        super().__init__()
        self.expires = {}
        self.last_press = {}

    def feed(self, chars: str, now: float | None = None):
        now = time.monotonic() if now is None else now
        for ch in chars.lower():
            if ch in ("q", "\x03"):
                self.quit = True
            elif ch == " ":
                self.start_pressed = True
            elif ch in MAP:
                repeating = now - self.last_press.get(ch, -1e9) <= self.REPEAT_GAP
                self.last_press[ch] = now
                self.expires[ch] = now + (self.REPEAT_HOLD if repeating else self.FIRST_HOLD)
                p, d = MAP[ch]
                for other, (op, od) in MAP.items():
                    if op == p and od == -d:
                        self.expires.pop(other, None)

    def controls(self, now: float | None = None) -> tuple[int, int]:
        now = time.monotonic() if now is None else now
        return self._sum(k for k, exp in self.expires.items() if exp > now)


# --------------------------------------------------------------------------- kitty
# CSI unicode-key-code[:alt] ; modifiers[:event-type] [; text] u
_KITTY_RE = re.compile(r"\x1b\[(\d+)(?::\d*)*(?:;(\d*)(?::(\d))?)?(?:;[\d:]*)?u")
_KITTY_FLAGS = 1 | 2 | 8      # disambiguate | report event types | report all keys as escapes


class KittyKeys(_TtyBase):
    def __init__(self):
        super().__init__()
        self.held = set()
        self._buf = ""
        self._enabled = False

    def start(self):
        super().start()
        if self._fd is not None:
            sys.stdout.write(f"\x1b[>{_KITTY_FLAGS}u")
            sys.stdout.flush()
            self._enabled = True

    def stop(self):
        if self._enabled:
            sys.stdout.write("\x1b[<u")
            sys.stdout.flush()
            self._enabled = False
        super().stop()

    def feed(self, s: str):
        self._buf += s
        pos = 0
        for m in _KITTY_RE.finditer(self._buf):
            pos = m.end()
            code = int(m.group(1))
            mods = int(m.group(2) or 1) - 1
            event = int(m.group(3) or 1)          # 1 tryk, 2 repeat, 3 slip
            ch = chr(code).lower() if 0 < code < 0x110000 else ""
            if event != 3 and ((ch == "c" and mods & 4) or ch == "q"):
                self.quit = True
            elif ch == " ":
                if event == 1:
                    self.start_pressed = True
            elif ch in MAP:
                if event == 3:
                    self.held.discard(ch)
                else:
                    self.held.add(ch)
        # drop konsumeret tekst; behold evt. ufuldstændig escape-sekvens til næste poll
        rest = self._buf[pos:]
        esc = rest.rfind("\x1b")
        self._buf = rest[esc:] if esc != -1 and len(rest) - esc < 32 else ""

    def controls(self, now: float | None = None) -> tuple[int, int]:
        return self._sum(self.held)

    @staticmethod
    def supported(timeout: float = 0.3) -> bool:
        """Spørg terminalen: CSI ? u (kitty-flags) efterfulgt af CSI c. Svarer den på ?u, er den med."""
        if not (sys.stdin.isatty() and sys.stdout.isatty()):
            return False
        fd = sys.stdin.fileno()
        old = termios.tcgetattr(fd)
        try:
            tty.setcbreak(fd)
            sys.stdout.write("\x1b[?u\x1b[c")
            sys.stdout.flush()
            data = ""
            end = time.monotonic() + timeout
            while time.monotonic() < end:
                if select.select([fd], [], [], 0.05)[0]:
                    data += os.read(fd, 1024).decode("utf-8", "ignore")
                    if re.search(r"\x1b\[\?[\d;]*c", data):   # DA-svar = terminalen er færdig
                        break
            return bool(re.search(r"\x1b\[\?\d+u", data))
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, old)


# --------------------------------------------------------------------------- evdev
# Linux input_event: struct timeval (2 x long), u16 type, u16 code, s32 value
_EV_FMT = "llHHi"
_EV_SIZE = struct.calcsize(_EV_FMT)
_EV_KEY = 1
_EVDEV_CODES = {17: "w", 44: "z", 23: "i", 50: "m", 16: "q", 57: " "}   # KEY_W/Z/I/M/Q/SPACE


class EvdevKeys(_Base):
    def __init__(self, devices: list[str] | None = None):
        self.held = set()
        self._fds = []
        self._buf = {}
        self._devices = devices

    @staticmethod
    def available() -> bool:
        return sys.platform.startswith("linux") and any(
            os.access(f"/dev/input/{n}", os.R_OK) for n in os.listdir("/dev/input")
            if n.startswith("event")) if os.path.isdir("/dev/input") else False

    def start(self):
        paths = self._devices or [f"/dev/input/{n}" for n in sorted(os.listdir("/dev/input"))
                                  if n.startswith("event")]
        for p in paths:
            try:
                fd = os.open(p, os.O_RDONLY | os.O_NONBLOCK)
            except OSError:
                continue
            self._fds.append(fd)
            self._buf[fd] = b""

    def stop(self):
        for fd in self._fds:
            os.close(fd)
        self._fds = []

    def active(self) -> bool:
        return bool(self._fds)

    def poll(self):
        if not self._fds:
            return
        for fd in select.select(self._fds, [], [], 0)[0]:
            try:
                data = os.read(fd, _EV_SIZE * 64)
            except OSError:
                continue
            self.feed(data, fd)

    def feed(self, data: bytes, fd: int = -1):
        buf = self._buf.get(fd, b"") + data
        n = len(buf) // _EV_SIZE * _EV_SIZE
        for off in range(0, n, _EV_SIZE):
            _, _, etype, code, value = struct.unpack_from(_EV_FMT, buf, off)
            ch = _EVDEV_CODES.get(code) if etype == _EV_KEY else None
            if ch is None:
                continue
            if ch == "q":
                if value == 1:
                    self.quit = True
            elif ch == " ":
                if value == 1:
                    self.start_pressed = True
            elif value == 0:
                self.held.discard(ch)
            else:               # 1 = tryk, 2 = repeat
                self.held.add(ch)
        self._buf[fd] = buf[n:]

    def controls(self, now: float | None = None) -> tuple[int, int]:
        return self._sum(self.held)


# --------------------------------------------------------------------------- factory
def open_keys(mode: str = "auto"):
    """Vælg backend. mode: auto | evdev | kitty | timeout. Returnerer (keys, navn)."""
    if mode in ("auto", "evdev") and EvdevKeys.available():
        k = EvdevKeys()
        k.start()
        if k.active():
            return k, "evdev"
        k.stop()
    if mode == "evdev":
        raise SystemExit("evdev: ingen læsbare /dev/input/event* (er du i gruppen 'input'?)")
    if mode == "kitty" or (mode == "auto" and KittyKeys.supported()):
        k = KittyKeys()
        k.start()
        return k, "kitty"
    k = TimeoutKeys()
    k.start()
    return k, "timeout"
