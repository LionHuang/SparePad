"""Runs on any computer: python tests/test_local.py"""
import json, os, sys, types, copy, random, re
HERE = os.path.dirname(os.path.abspath(__file__)); BT = os.path.join(HERE, '..', 'sparepad')
sys.path.insert(0, os.path.join(BT, 'lib')); sys.dont_write_bytecode = True
sys.modules.setdefault('fcntl', types.ModuleType('fcntl'))
import minidbus as d, padmap as m, sparepad as b
V = d.Variant

# D-Bus encoding round trip
objs = {'/a': {'i.f': {'UUID': V('s', 'x'), 'Flags': V('as', ['r', 'w']), 'P': V('b', True), 'Q': V('q', 964)}}, '/b/c': {}}
raw = d.encode(2, 7, dict(dest=':1.5', reply=9), 'a{oa{sa{sv}}}say', (objs, '測試', b'\1\2\3'))
got, n = d.decode(raw + b'zz')
assert n == len(raw) and got['args'][1:] == ['測試', [1, 2, 3]] and got['args'][0]['/a']['i.f']['Q'] == 964
assert d.decode(raw[:-1]) == (None, 0)

# the report descriptor must describe exactly 9 bytes
i = bits = size = count = 0
while i < len(b.REPORT_MAP):
    h = b.REPORT_MAP[i]; n = [0, 1, 2, 4][h & 3]; v = int.from_bytes(b.REPORT_MAP[i+1:i+1+n], 'little'); i += 1 + n
    if h & 0xfc == 0x74: size = v
    if h & 0xfc == 0x94: count = v
    if h & 0xfc == 0x80: bits += size * count
assert bits == 72 == 8 * len(m.NEUTRAL)

# mapping
R = m.build_report
s8 = lambda x: x - 256 if x > 127 else x
lxy = lambda r: (s8(r[3]), s8(r[4]))
assert R(set(), {}) == m.NEUTRAL
r = R({'b', 'r3', 'r2', 'right', 'up'}, {}); assert (r[0], r[1], r[2], r[7], r[8]) == (1, 0x42, 1, 0, 255)
assert R({'a'}, {})[0] == 2 and R({'a'}, {}, ab=True)[0] == 1 and R({'x'}, {})[0] == 16 and R({'x'}, {}, xy=True)[0] == 8
assert [R({k}, {}, layout='xbox')[0] for k in 'abxy'] == [1, 2, 8, 16]    # an Xbox layout is sent as printed
assert lxy(R(set(), {'lx': 1, 'ly': -1})) == (127, -127) and lxy(R(set(), {'lx': .05})) == (0, 0)
# swapped: d-pad drives the left stick, left stick drives the d-pad, right stick untouched
r = R({'right'}, {'rx': 1}, swap=True); assert lxy(r) == (127, 0) and r[2] == 8 and r[5] == 127
r = R({'left', 'up'}, {}, swap=True); assert lxy(r)[0] == lxy(r)[1] < -90 and r[2] == 8
for x, y, hat in ((0, -1, 0), (.7, -.7, 1), (1, .1, 2), (.7, .7, 3), (0, 1, 4), (-.7, .7, 5), (-1, 0, 6), (-.7, -.7, 7), (.3, .3, 8)):
    r = R(set(), {'lx': x, 'ly': y}, swap=True); assert r[2] == hat and lxy(r) == (0, 0), (x, y, r[2])

# evdev decoding: an axis going back to 0 counts, key repeat does not
import struct, tempfile
f = tempfile.NamedTemporaryFile(delete=False)
for e in ((3, 17, -1), (0, 0, 0), (3, 17, 0), (1, 304, 1), (1, 304, 2), (1, 304, 0)): f.write(struct.pack('<qqHHi', 0, 0, *e))
f.close(); node = object.__new__(m.Node); node.now, node.range = {}, {17: (-1, 1)}
node.fd = os.open(f.name, os.O_RDONLY | getattr(os, 'O_BINARY', 0))
assert node.read() == [('a', 17, -1.0), ('a', 17, 0.0), ('k', 304, 1), ('k', 304, 0)]; node.close(); os.unlink(f.name)

# profiles: every shipped one is valid, broken ones are refused
for f in os.listdir(os.path.join(BT, 'devices')):
    if f.endswith('.json'): m.load(os.path.join(BT, 'devices', f))
m.check(json.loads(open(os.path.join(HERE, '..', 'docs', 'devices.md'), encoding='utf-8').read().split('```')[1][4:]))
good = m.load(os.path.join(BT, 'devices', 'nuubos.json'))
def bad(**k):
    p = copy.deepcopy(good); p.update(k)
    try: m.check(p)
    except ValueError: return
    raise AssertionError(k)
bad(format=2); bad(inputs=[]); bad(inputs='x'); bad(buttons={}); bad(buttons={**good['buttons'], 'evil': 'k1'})
bad(buttons={**good['buttons'], 'a': '1:k305'}); bad(buttons={**good['buttons'], 'a': 'a17'}); bad(axes={'lx': 'k3'}); bad(buttons=[1])
b.SYSTEM = 'nuubos'; mine = dict(good, models=['Z'], systems=[])
assert b.pick({'my': mine, 'n': good}, 'auto', 'Z') == 'my' and b.pick({'my': mine, 'n': good}, 'auto', 'Q') == 'n'
assert b.pick({'my': mine, 'n': good}, 'n', 'Z') == 'n' and b.pick({'my': mine}, 'gone', 'Q') is None

# languages: same keys, same variables, and only variables that ui.py fills in
L = {f: json.load(open(os.path.join(BT, 'lang', f), encoding='utf-8')) for f in os.listdir(os.path.join(BT, 'lang'))}
KNOWN = {*m.BUTTONS, 'name', 'bt', 'title', 'battery', 'command', 'terminal', 'key', 'left', 'sec_off', 'sec_swap', 'sec_menu', 'sec_leave'}
marks = lambda v: set(re.findall(r'{(\w+)}', v))
for f, t in L.items():
    assert set(t) == set(L['en.json']), (f, set(t) ^ set(L['en.json']))
    for k, v in t.items():
        assert marks(v) == marks(L['en.json'][k]) <= KNOWN, (f, k, marks(v))
en = L['en.json']; src = open(os.path.join(BT, 'lib', 'sparepad.py'), encoding='utf-8').read()
for k in re.findall(r"say\('(\w+)'", src): assert k in en, k
for k in b.App.items(types.SimpleNamespace(radio=types.SimpleNamespace(host=1))): assert 'menu_' + k in en and 'menu_help_' + k in en, k
for k in b.Wizard.STEPS: assert 'step_' + k in en or k in m.BUTTONS, k

# combos, driven without hardware
class FakePad:
    profile, axes = good, {}
    def __init__(self): self.down = set()
    def open(self): return True
class FakeRadio:
    ask, host, avoid, avoid_end, names = None, None, None, 0, ()
    def rename(self, n): self.names += (n,)
    def hang_up(self, p): self.host = None
b.save = lambda name, data: json.dumps(data)
def app(**s):
    a = object.__new__(b.App)
    a.set, a.profiles, a.key, a.model = dict(b.DEFAULTS, **s), {'nuubos': good}, 'nuubos', 'Z'
    a.pad, a.radio, a.mode, a.staged, a.trial, a.wizard = FakePad(), FakeRadio(), 'play', None, None, None
    a.combo, a.fired, a.mute, a.tap, a.toast, a.toast_end, a.awake_at = None, False, set(), None, '', 0, 0
    a.menu_i = a.menu_end = 0; a.store = lambda: None; a.lower, a.typed, a.key_at = False, '', (0, 0); a.name = a.auto_name()
    return a
def press(a, t, *ks):
    new = set(ks) - a.pad.down; a.pad.down = set(ks)
    for k in sorted(new, key=lambda k: k != 'select'):
        {'menu': a.on_menu, 'name': a.on_name}.get(a.mode, a.on_press)(k, t)
    return tick(a, t)
def tick(a, t):
    leave = bool(a.combo and a.on_combo(t)); return leave, a.report(t)
bitof = lambda r, k: bool((r[0] | r[1] << 8) >> (m.FACE[m.LAYOUTS['nintendo'][k]] if k in 'abxy' else m.BUTTONS[k]) & 1)
a = app()
_, r = press(a, 0, 'select'); assert bitof(r, 'select')
_, r = press(a, .1, 'select', 'l1'); assert not bitof(r, 'l1')          # held back
_, r = tick(a, 1.2); assert a.set['swap'] and a.toast == 'swap_on'
_, r = tick(a, 1.5); assert a.set['swap']                               # fires once
_, r = press(a, 2, 'l1'); assert r == m.NEUTRAL                         # still held, ignored
_, r = press(a, 2.1); _, r = press(a, 2.2, 'l1'); assert bitof(r, 'l1')
a = app(); press(a, 0, 'select'); press(a, .1, 'select', 'l1'); _, r = press(a, .3, 'select'); assert bitof(r, 'l1')    # short press reaches the game
_, r = tick(a, .5); assert not bitof(r, 'l1') and bitof(r, 'select') and not a.set['swap']
a = app(); press(a, 0, 'l1'); _, r = press(a, .1, 'l1', 'select'); assert bitof(r, 'l1'); tick(a, 3); assert not a.set['swap']  # L1 first is normal play
a = app(); press(a, 0, 'select'); press(a, .1, 'select', 'start'); assert not tick(a, 1.9)[0]
assert not tick(a, 2.5)[0]; assert not press(a, 2.6, 'start')[0]; assert press(a, 2.7)[0]       # leaves only after release
a = app(); press(a, 0, 'start'); press(a, .1, 'select', 'start'); tick(a, 2.5); assert press(a, 2.7)[0]
# menu: nothing reaches the phone, B closes, the held B is ignored afterwards
a = app(); press(a, 0, 'select'); press(a, .1, 'select', 'r1'); tick(a, 1.3); tick(a, 1.4); assert a.mode == 'menu'
press(a, 1.5); _, r = press(a, 1.6, 'a'); assert a.set['swap'] and r == m.NEUTRAL
press(a, 1.7); press(a, 1.8, 'down'); press(a, 1.9); press(a, 2, 'right'); assert a.set['ab']
press(a, 2.1); _, r = press(a, 2.2, 'b'); assert a.mode == 'play' and r == m.NEUTRAL
press(a, 2.3); _, r = press(a, 2.4, 'b'); assert bitof(r, 'a')           # A/B swapped now

# Bluetooth name: model by default, follows the profile, and can be typed
a = app(); a.model = 'RG Toy'; assert a.auto_name() == 'RG Toy'
a.pad.profile = dict(good, bt_name='Profile Name'); assert a.auto_name() == 'Profile Name'
a.pad.profile = {k: v for k, v in good.items() if k != 'systems'} | {'name': 'My Pad'}; assert a.auto_name() == 'My Pad'
a.set['bt_name'] = 'Typed'; assert a.auto_name() == 'Typed'
assert b.cut('搖桿搖桿搖桿搖桿') == '搖桿搖桿搖桿' and b.cut('  ') == ''
a = app(); a.name = 'Old'; a.mode = 'menu'; a.menu_i = a.items().index('name'); t = 0
def tapk(k):
    global t
    t += .2; press(a, t, k); t += .2; return press(a, t)
tapk('a'); assert a.mode == 'name' and a.typed == 'Old'
for k in ('b', 'b', 'b', 'b', 'right', 'a', 'x', 'down', 'a', 'y', 'up', 'left', 'left', 'a', 'start'): tapk(k)
assert a.mode == 'menu' and a.set['bt_name'] == a.name == 'Bl j' and a.radio.names == ('Bl j',), a.set
tapk('a'); [tapk('b') for _ in range(9)]; tapk('select'); assert a.name == 'Bl j'          # cancelled
tapk('a'); [tapk('b') for _ in range(9)]; tapk('start'); assert a.name == 'Z'              # empty: automatic again
# another phone
a = app(); a.mode = 'menu'; a.staged = 'auto'; a.radio.host = '/phone1'; a.menu_i = a.items().index('phone'); t = 5; tapk('a')
assert a.radio.avoid == '/phone1' and a.radio.host is None and a.mode == 'play' and a.toast == 'switch'
# low battery lights the screen once per threshold
class Batt(FakeRadio): batt, values = 'x', {'x': b''}
Batt.push = lambda *z: None
a = app(); a.radio, a.level, a.sent = Batt(), 11, 0; a.minutes = 0; b.charging = lambda: False
for lv, want in ((10, 'low'), (9, ''), (5, 'low'), (4, '')):
    a.toast = ''; b.battery = lambda lv=lv: lv; a.each_minute(1); assert a.toast == want, lv

# start-up: a phone left over from last time is dropped; a system that hides the device list is fine too
class FakeBus:
    def __init__(self, objects): self.objects, self.calls = objects, []
    def call(self, dest, path, iface, member, sig='', args=()):
        self.calls.append((member, path))
        if member == 'GetManagedObjects':
            if isinstance(self.objects, Exception): raise self.objects
            return [self.objects]
        return []
b.system = lambda *cmd: None
def start(objects):
    rad = object.__new__(b.Radio); rad.bus, rad.advertising = FakeBus(objects), False
    rad.start(); assert rad.advertising and rad.bus.calls[-1] == ('RegisterAdvertisement', b.HCI)
    return [p for member, p in rad.bus.calls if member == 'Disconnect']
dev = lambda icon, on=True: {b.DEV: {'Connected': on, 'Icon': icon}}
assert start({'/phone': dev('phone'), '/away': dev('phone', False), '/buds': dev('audio-headset'), '/pad': dev('input-gaming'), '/x': {}}) == ['/phone']
assert start(d.DBusError('org.freedesktop.DBus.Error.AccessDenied', [])) == []
try: start(TimeoutError())
except TimeoutError: pass
else: raise AssertionError('a lost reply must start over')

# log files: settings changes without the typed name, reasons for a lost connection, no addresses, a limit
import shutil, subprocess
real_write, out = os.write, []
os.write = lambda fd, data: out.append(data.decode()) or len(data)
a = app(); a.logged = dict(a.set); a.set.update(xy=True, bt_name='Secret'); b.App.store(a); b.App.store(a)
assert len(out) == 1 and 'xy=True' in out[0] and 'bt_name=typed' in out[0] and 'Secret' not in out[0], out
b.log('x', '/org/bluez/hci0/dev_AA_BB_CC_DD_EE_0F', 'aa:bb:cc:dd:ee:0f'); assert out[1].count('(address)') == 2 and 'BB' not in out[1].upper().replace('ADDRESS', '')
rad = object.__new__(b.Radio); rad.last_host, rad.changed = b.HCI + '/dev_1', []
for p in (b.HCI + '/dev_1', b.HCI + '/dev_2'):
    b.Radio.on_signal(rad, dict(member='Disconnected', path=p, args=['org.bluez.Reason.Timeout', 'text']))
assert len(out) == 3 and out[2].endswith('reason: Timeout\n'), out
b.log_left[0] = 1; b.log('last'); b.log('too many'); assert len(out) == 4
def full(fd, data): raise OSError(28, 'full')
b.log_left[0] = 5000; os.write = full; b.log('card full, keep playing'); os.write = real_write; b.log_left[0] = 0

# log files: the newest ten are kept, and an unusable card falls back to /tmp
if shutil.which('sh'):
    src_sh = open(os.path.join(BT, 'lib', 'supervisor.sh'), encoding='utf-8').read()
    func = src_sh[src_sh.index('new_log() {'):src_sh.index('sys() {')]
    with tempfile.TemporaryDirectory() as tmp:
        go = lambda code: subprocess.run(['sh', '-c', func + code], cwd=tmp, capture_output=True, text=True).stdout
        go('DIR="with space"; mkdir "$DIR"; for i in 1 2 3 4 5 6 7 8 9 10 11 12; do new_log; echo $i > "$LOG"; done')
        logs = os.path.join(tmp, 'with space', 'logs')
        assert {f: open(os.path.join(logs, f)).read().strip() for f in os.listdir(logs)} == \
            {'log.txt': '12', **{'log-%d.txt' % n: str(12 - n) for n in range(1, 10)}}
        go('DIR="with space"; new_log; new_log'); assert open(os.path.join(logs, 'log-1.txt')).read().strip() == '12'   # an empty one is reused
        assert go('echo x > file; DIR=file; new_log; echo "$LOG"').strip() == '/tmp/sparepad.log'

# random mashing: no crash, nothing leaks while a menu is open, nothing stays pressed
random.seed(int(os.environ.get('SEED', 1))); NAMES = [*m.BUTTONS, *m.DPAD]
b.padmap.Reader = lambda p: FakePad(); seen = set(); steps = int(os.environ.get('STEPS', 60000))
a = app(); a.start_wizard = lambda *z, **k: None; a.end = 0; t = 0; down = set(); a.radio.host = '/p'
for i in range(steps):
    t += random.choice((.01, .05, .3, 1.1, 2.1)); down ^= {random.choice(NAMES if random.random() < .5 else ['select', 'l1', 'r1', 'start', 'a', 'down'])}
    if len(down) > 4: down = set()
    a.pad.axes = {k: random.choice((0, 0, 1, -1, .4)) for k in m.AXES}
    if a.mode == 'try':
        new = down - a.pad.down; a.pad.down = set(down); r = m.NEUTRAL
        if new & {'a', 'b'}: a.end_trial('a' in new, t)
    else: leave, r = press(a, t, *down)
    seen.add(a.mode); assert len(r) == 9 and (a.mode == 'play' or r == m.NEUTRAL), a.mode
    json.dumps([a.shown_value(k) for k in a.items()]) if a.mode == 'menu' else 0
    if i % 97 == 0:
        down = set(); a.pad.axes = {}; press(a, t); t += 1; r = tick(a, t)[1]; assert r == m.NEUTRAL, (a.mode, r)
        a.combo = None; a.radio.host = random.choice((None, '/p'))
assert {'play', 'menu', 'name'} <= seen, seen

# wizard on a made-up handheld: two nodes, d-pad on keys, analog triggers, inverted stick, no L3/R3
class FakeNode:
    def __init__(self, now): self.now, self.q = now, []
    def read(self): q, self.q = self.q, []; return q
    def close(self): pass
w = object.__new__(b.Wizard)
w.layout = None; w.model, w.patient, w.i, w.used, w.end, w.wait, w.quiet = 'Toy', False, 0, {}, 1e9, None, 0
keys = FakeNode({('k', 304): 0}); ana = FakeNode({('a', 0): 0.0, ('a', 2): -1.0})
w.nodes = {3: ('keys', keys, dict(keys.now)), 4: ('ana', ana, dict(ana.now))}
t = 0; done = None
K = lambda c: (3, keys, 'k', c, 1, 0); A = lambda c, v, rest=0.0: (4, ana, 'a', c, v, rest)
SEQ = [K(305), K(305), K(304), K(307), K(308), K(307), K(304), K(310), K(311), A(2, 1.0, -1.0), A(5, 1.0, -1.0), K(314), K(315), K(544), K(545), K(546), K(547),
       A(0, -1.0), A(1, 1.0), K(305), K(305), K(305), K(305)]
w.nodes[4][2][('a', 5)] = -1.0
for fd, node, kind, c, v, rest in SEQ:
    t += 1; node.q = [(kind, c, v)]; done = w.feed([fd], t)
    t += .5; node.q = [(kind, c, rest)]; done = w.feed([fd], t) if done is None else done
assert done is True, (w.i, w.used)
p = w.profile(); A_ = p['buttons']; assert p['layout'] == 'nintendo'
assert p['inputs'] == ['ana', 'keys'] and A_['a'] == '1:k305' and A_['b'] == '1:k304' and A_['l2'] == '0:a2+' and A_['up'] == '1:k544'
assert p['axes'] == {'lx': '0:a0-', 'ly': '0:a1'} and 'l3' not in A_, p
print('local OK')
