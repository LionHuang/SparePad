"""Device profiles, evdev input and the HID report. Shared by sparepad.py and ui.py.

A profile is data only (JSON). A binding is "k305" (key 305), "a17-" (axis 17, negative
side) and, when a device has several input nodes, "1:k305" (second entry of "inputs").
Sticks are "a0", or "a0-" when the axis runs backwards.
"""
import fcntl
import glob
import json
import math
import os
import re
import struct

# bit positions follow Linux BTN_GAMEPAD (0x130 + bit); a phone reads 0 1 3 4 as Xbox A B X Y,
# so the four face buttons are sent by where they are, not by what is printed on them
FACE = {'south': 0, 'east': 1, 'west': 3, 'north': 4}
LAYOUTS = {'nintendo': {'a': 'east', 'b': 'south', 'x': 'north', 'y': 'west'},
           'xbox': {'a': 'south', 'b': 'east', 'x': 'west', 'y': 'north'}}
BUTTONS = {'a': None, 'b': None, 'x': None, 'y': None, 'l1': 6, 'r1': 7, 'l2': 8, 'r2': 9,
           'select': 10, 'start': 11, 'l3': 13, 'r3': 14}
DPAD = {'up': (0, -1), 'down': (0, 1), 'left': (-1, 0), 'right': (1, 0)}
AXES = ('lx', 'ly', 'rx', 'ry')
HATS = {(0, -1): 0, (1, -1): 1, (1, 0): 2, (1, 1): 3, (0, 1): 4, (-1, 1): 5, (-1, 0): 6, (-1, -1): 7}
NEUTRAL = bytes([0, 0, 8, 0, 0, 0, 0, 0, 0])
BIND = re.compile(r'(?:([0-7]):)?([ka])(\d{1,3})([+-]?)')
DEAD = 0.08


def parse(text, axis=False):
    """'1:a17-' -> (1, 'a', 17, -1). Raises ValueError on anything else."""
    m = BIND.fullmatch(text) if isinstance(text, str) else None
    if not m or (axis and m[2] != 'a') or (not axis and (m[2] == 'a') != bool(m[4])):
        raise ValueError('bad binding %r' % (text,))
    return int(m[1] or 0), m[2], int(m[3]), -1 if m[4] == '-' else 1


def check(d):
    """Validate a profile and return a clean copy. The file may come from anyone."""
    if not isinstance(d, dict) or d.get('format') != 1:
        raise ValueError('format')
    inputs = d.get('inputs')
    if not isinstance(inputs, list) or not 1 <= len(inputs) <= 8 or not all(isinstance(s, str) and s for s in inputs):
        raise ValueError('inputs')
    out = {'format': 1, 'name': str(d.get('name', ''))[:32] or '?', 'inputs': [s[:120] for s in inputs],
           'buttons': {}, 'axes': {}}
    for part, names in (('buttons', (*BUTTONS, *DPAD)), ('axes', AXES)):
        got = d.get(part, {})
        if not isinstance(got, dict):
            raise ValueError(part)
        for k, v in got.items():
            if k not in names or parse(v, part == 'axes')[0] >= len(inputs):
                raise ValueError('%s.%s' % (part, k))
            out[part][k] = v
    if not {'a', 'b', 'select', 'start'} <= set(out['buttons']):
        raise ValueError('a, b, select and start are required')
    out['layout'] = 'xbox' if d.get('layout') == 'xbox' else 'nintendo'
    if isinstance(d.get('labels'), dict):       # what is printed on the buttons, when it differs
        out['labels'] = {k: v[:8] for k, v in d['labels'].items() if k in BUTTONS and isinstance(v, str) and v}
    for k in ('bt_name', 'sticks_from'):
        if isinstance(d.get(k), str):
            out[k] = d[k][:120]
    for k in ('models', 'systems'):
        if isinstance(d.get(k), list):
            out[k] = [str(s) for s in d[k]][:64]
    return out


def load(path):
    with open(path, encoding='utf-8') as f:
        return check(json.loads(f.read(16384)))


def ioc(fd, nr, size):
    b = bytearray(size)
    fcntl.ioctl(fd, 0x80004500 | size << 16 | nr, b)
    return bytes(b)


def bits(fd, kind):
    m = int.from_bytes(ioc(fd, 0x20 + kind, 96), 'little')
    return {i for i in range(768) if m >> i & 1}


def devices():
    """[(name, path)] of every readable input node."""
    out = []
    for p in sorted(glob.glob('/dev/input/event*'), key=lambda s: int(s[16:])):
        try:
            fd = os.open(p, os.O_RDONLY | os.O_NONBLOCK)
        except OSError:
            continue
        try:
            out.append((ioc(fd, 6, 128).split(b'\0')[0].decode('utf-8', 'replace'), p))
        except OSError:
            pass
        os.close(fd)
    return out


class Node:
    """One evdev node; values are 0/1 for keys and -1..1 for axes."""

    def __init__(self, path):
        self.fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
        self.range, self.now = {}, {}
        self.sync()

    def sync(self):
        """Read the current state (at start, and when the kernel dropped events)."""
        held = int.from_bytes(ioc(self.fd, 0x18, 96), 'little')
        for k in bits(self.fd, 1):
            self.now['k', k] = held >> k & 1
        for a in bits(self.fd, 3) if 3 in bits(self.fd, 0) else ():
            if a < 64:
                v, lo, hi = struct.unpack_from('<3i', ioc(self.fd, 0x40 + a, 24))
                self.range[a] = lo, max(hi, lo + 1)
                self.now['a', a] = self.norm(a, v)

    def norm(self, a, v):
        lo, hi = self.range.get(a, (-1, 1))
        return max(-1.0, min(1.0, (2 * v - lo - hi) / (hi - lo)))

    def read(self):
        """Yield (kind, code, value) changes. OSError means the node is gone."""
        try:
            data = os.read(self.fd, 24 * 64)
        except BlockingIOError:
            return []
        if not data:
            raise OSError('input closed')
        out = []
        for i in range(0, len(data) - 23, 24):
            t, c, v = struct.unpack_from('<HHi', data, i + 16)
            if (t, c) == (0, 3):
                self.sync()
                out += [(k, n, x) for (k, n), x in self.now.items()]
            elif t in (1, 3) and not (t == 1 and v == 2):     # skip key repeat
                key = ('k', c) if t == 1 else ('a', c)
                self.now[key] = v if t == 1 else self.norm(c, v)
                out.append((*key, self.now[key]))
        return out

    def close(self):
        os.close(self.fd)


class Reader:
    """Turns the nodes named by a profile into button names and stick positions."""

    def __init__(self, profile):
        self.profile, self.nodes = profile, []
        self.down, self.axes = set(), dict.fromkeys(AXES, 0.0)
        self.buttons = {k: parse(v) for k, v in profile['buttons'].items()}
        self.sticks = {k: parse(v, True) for k, v in profile['axes'].items()}

    def open(self):
        if self.nodes:
            return True
        have = dict(reversed(devices()))
        if not all(n in have for n in self.profile['inputs']):
            return False
        try:
            for n in self.profile['inputs']:
                self.nodes.append(Node(have[n]))
        except OSError:
            self.close()
            return False
        src = self.profile.get('sticks_from')      # some systems always report two sticks
        if src:
            real = 0
            if src in have:
                node = Node(have[src])
                real = len(node.range)
                node.close()
            self.sticks = {k: v for k, v in self.sticks.items() if AXES.index(k) < real // 2 * 2}
        self.update()
        return True

    def update(self):
        """Refresh names from raw values; returns the names that were just pressed."""
        def value(b):
            return self.nodes[b[0]].now.get(b[1:3], 0)
        down = {k for k, b in self.buttons.items() if (value(b) if b[1] == 'k' else value(b) * b[3] > 0.5)}
        new, self.down = down - self.down, down
        for k, b in self.sticks.items():
            self.axes[k] = value(b) * b[3]
        return new

    def read(self, ready):
        """Process readable fds; returns newly pressed names in order. OSError if a node vanished."""
        new = []
        for n in self.nodes:
            if n.fd in ready:
                n.read()
        for k in self.update():
            new.append(k)
        return sorted(new, key=lambda k: k != 'select')     # select first: it starts the combos

    def fds(self):
        return [n.fd for n in self.nodes]

    def close(self):
        for n in self.nodes:
            n.close()
        self.nodes, self.down, self.axes = [], set(), dict.fromkeys(AXES, 0.0)


def stick(x):
    if abs(x) < DEAD:
        return 0
    return round(math.copysign((abs(x) - DEAD) / (1 - DEAD), x) * 127)


def build_report(down, axes, swap=False, ab=False, xy=False, layout='nintendo'):
    trade = {**({'a': 'b', 'b': 'a'} if ab else {}), **({'x': 'y', 'y': 'x'} if xy else {})}
    down = {trade.get(k, k) for k in down}
    dx = ('right' in down) - ('left' in down)
    dy = ('down' in down) - ('up' in down)
    lx, ly = axes.get('lx', 0), axes.get('ly', 0)
    if swap:
        full = 0.8 if dx and dy else 1.0            # what a real stick reaches on a diagonal
        x, y = lx, ly
        lx, ly, dx, dy = dx * full, dy * full, 0, 0
        if math.hypot(x, y) > 0.5:                  # stick to d-pad, eight directions
            a = round(math.atan2(y, x) / (math.pi / 4)) % 8
            dx, dy = ((1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1))[a]
    face = LAYOUTS[layout]
    mask = sum(1 << (FACE[face[k]] if k in face else BUTTONS[k]) for k in down if k in BUTTONS)
    return struct.pack('<HB4bBB', mask, HATS.get((dx, dy), 8), stick(lx), stick(ly),
                       stick(axes.get('rx', 0)), stick(axes.get('ry', 0)),
                       255 * ('l2' in down), 255 * ('r2' in down))
