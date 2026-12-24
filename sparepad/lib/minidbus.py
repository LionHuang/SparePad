"""Minimal D-Bus client (standard library only): just what the gamepad needs."""
import os
import socket
import struct

FIXED = {'y': ('B', 1), 'n': ('h', 2), 'q': ('H', 2), 'i': ('i', 4), 'u': ('I', 4),
         'x': ('q', 8), 't': ('Q', 8), 'd': ('d', 8), 'b': ('I', 4), 'h': ('I', 4)}


class Variant:
    def __init__(self, sig, value):
        self.sig, self.value = sig, value

    def __repr__(self):
        return 'V(%s,%r)' % (self.sig, self.value)


class DBusError(Exception):
    pass


def one(sig, i=0):
    """End of the complete type that starts at sig[i]."""
    c = sig[i]
    if c == 'a':
        return one(sig, i + 1)
    if c in '({':
        close = {'(': ')', '{': '}'}[c]
        i += 1
        while sig[i] != close:
            i = one(sig, i)
        return i + 1
    return i + 1


def split(sig):
    out, i = [], 0
    while i < len(sig):
        j = one(sig, i)
        out.append(sig[i:j])
        i = j
    return out


def align_of(t):
    c = t[0]
    if c in FIXED:
        return FIXED[c][1]
    return {'s': 4, 'o': 4, 'a': 4, 'g': 1, 'v': 1, '(': 8, '{': 8}[c]


def pad(buf, n):
    while len(buf) % n:
        buf.append(0)


def put(buf, t, v):
    c = t[0]
    if c in FIXED:
        fmt, n = FIXED[c]
        pad(buf, n)
        buf += struct.pack('<' + fmt, int(v) if c != 'd' else v)
    elif c in 'so':
        b = v.encode()
        pad(buf, 4)
        buf += struct.pack('<I', len(b)) + b + b'\0'
    elif c == 'g':
        b = v.encode()
        buf += bytes([len(b)]) + b + b'\0'
    elif c == 'v':
        put(buf, 'g', v.sig)
        put(buf, v.sig, v.value)
    elif c == 'a':
        el = t[1:]
        pad(buf, 4)
        at = len(buf)
        buf += b'\0\0\0\0'
        pad(buf, align_of(el))
        start = len(buf)
        if el[0] == '{':
            k, val = split(el[1:-1])
            for a, b in v.items():
                pad(buf, 8)
                put(buf, k, a)
                put(buf, val, b)
        else:
            for x in v:
                put(buf, el, x)
        buf[at:at + 4] = struct.pack('<I', len(buf) - start)
    elif c == '(':
        pad(buf, 8)
        for s, x in zip(split(t[1:-1]), v):
            put(buf, s, x)


def up(p, n):
    return (p + n - 1) // n * n


def get(d, p, t, e='<'):
    c = t[0]
    if c in FIXED:
        fmt, n = FIXED[c]
        p = up(p, n)
        v = struct.unpack_from(e + fmt, d, p)[0]
        return (bool(v) if c == 'b' else v), p + n
    if c in 'so':
        p = up(p, 4)
        n = struct.unpack_from(e + 'I', d, p)[0]
        return d[p + 4:p + 4 + n].decode('utf-8', 'replace'), p + 5 + n
    if c == 'g':
        n = d[p]
        return d[p + 1:p + 1 + n].decode(), p + 2 + n
    if c == 'v':
        s, p = get(d, p, 'g', e)
        return get(d, p, s, e)          # unwrap variants on read
    if c == 'a':
        p = up(p, 4)
        n = struct.unpack_from(e + 'I', d, p)[0]
        el = t[1:]
        p = up(p + 4, align_of(el))
        end = p + n
        if el[0] == '{':
            k, val = split(el[1:-1])
            out = {}
            while p < end:
                p = up(p, 8)
                a, p = get(d, p, k, e)
                out[a], p = get(d, p, val, e)
            return out, end
        out = []
        while p < end:
            x, p = get(d, p, el, e)
            out.append(x)
        return out, end
    if c == '(':
        p = up(p, 8)
        out = []
        for s in split(t[1:-1]):
            x, p = get(d, p, s, e)
            out.append(x)
        return tuple(out), p
    raise ValueError(t)


CALL, RETURN, ERROR, SIGNAL = 1, 2, 3, 4
HDR = {1: ('path', 'o'), 2: ('iface', 's'), 3: ('member', 's'), 4: ('error', 's'),
       5: ('reply', 'u'), 6: ('dest', 's'), 7: ('sender', 's'), 8: ('sig', 'g')}


def encode(kind, serial, fields, sig='', args=(), flags=0):
    body = bytearray()
    for t, v in zip(split(sig), args):
        put(body, t, v)
    if sig:
        fields = dict(fields, sig=sig)
    arr = [(n, Variant(s, fields[k])) for n, (k, s) in HDR.items() if fields.get(k) is not None]
    buf = bytearray(b'l' + bytes([kind, flags, 1]) + struct.pack('<II', len(body), serial))
    put(buf, 'a(yv)', arr)
    pad(buf, 8)
    return bytes(buf + body)


def decode(data):
    """Return (message, bytes used), or (None, 0) if data is incomplete."""
    if len(data) < 16:
        return None, 0
    e = '<' if data[0:1] == b'l' else '>'
    blen, serial, hlen = struct.unpack_from(e + 'III', data, 4)
    start = up(16 + hlen, 8)
    if len(data) < start + blen:
        return None, 0
    m = dict(kind=data[1], flags=data[2], serial=serial, path=None, iface=None, member=None,
             error=None, reply=None, dest=None, sender=None, sig='')
    for n, v in get(data, 12, 'a(yv)', e)[0]:
        if n in HDR:
            m[HDR[n][0]] = v
    body, p, args = data[start:start + blen], 0, []
    for t in split(m['sig']):
        v, p = get(body, p, t, e)
        args.append(v)
    m['args'] = args
    return m, start + blen


class Bus:
    def __init__(self, path='/run/dbus/system_bus_socket'):
        self.s = socket.socket(socket.AF_UNIX)
        self.s.connect(path)
        self.s.sendall(b'\0AUTH EXTERNAL ' + str(os.getuid()).encode().hex().encode() + b'\r\n')
        if not self.s.recv(512).startswith(b'OK'):
            raise DBusError('auth')
        self.s.sendall(b'BEGIN\r\n')
        self.buf, self.serial, self.waiting = b'', 0, {}
        self.on_call = lambda m: None
        self.on_signal = lambda m: None
        self.name = self.call('org.freedesktop.DBus', '/org/freedesktop/DBus',
                              'org.freedesktop.DBus', 'Hello')[0]

    def fileno(self):
        return self.s.fileno()

    def send(self, kind, fields, sig='', args=()):
        self.serial += 1
        self.s.sendall(encode(kind, self.serial, fields, sig, args))
        return self.serial

    def call_async(self, dest, path, iface, member, sig='', args=(), cb=None):
        n = self.send(CALL, dict(dest=dest, path=path, iface=iface, member=member), sig, args)
        self.waiting[n] = cb or (lambda m: None)

    def call(self, *a, **k):
        """Blocking call. Keeps serving incoming calls (bluetoothd asks for our objects)."""
        got = []
        self.call_async(*a, cb=got.append, **k)
        self.s.settimeout(5)
        while not got:
            self.pump()
        if got[0]['kind'] == ERROR:
            raise DBusError(got[0]['error'], got[0]['args'])
        return got[0]['args']

    def reply(self, m, sig='', args=()):
        if not m['flags'] & 1:
            self.send(RETURN, dict(dest=m['sender'], reply=m['serial']), sig, args)

    def fail(self, m, name, text=''):
        self.send(ERROR, dict(dest=m['sender'], reply=m['serial'], error=name), 's', (text,))

    def signal(self, path, iface, member, sig='', args=()):
        self.send(SIGNAL, dict(path=path, iface=iface, member=member), sig, args)

    def pump(self):
        d = self.s.recv(65536)
        if not d:
            raise DBusError('bus closed')
        self.buf += d
        while True:
            m, n = decode(self.buf)
            if m is None:
                return
            self.buf = self.buf[n:]
            if m['kind'] in (RETURN, ERROR):
                self.waiting.pop(m['reply'], lambda m: None)(m)
            elif m['kind'] == CALL:
                self.on_call(m)
            else:
                self.on_signal(m)
