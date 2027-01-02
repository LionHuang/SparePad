#!/usr/bin/env python3
"""Turns a handheld into a Bluetooth LE gamepad (HID over GATT) using BlueZ.

Started by supervisor.sh while the menu entry is open. ui.py draws the screen; the two
only share status.json. Everything specific to a firmware is in systems/<name>.sh and
everything specific to a handheld is in devices/<name>.json.
Exit code 0: closed normally. Anything else: Bluetooth was reset, start again.
"""
import glob
import json
import os
import re
import select
import signal
import struct
import subprocess
import sys
import time

LIB = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, LIB)
import padmap  # noqa: E402
from minidbus import Bus, DBusError, Variant as V  # noqa: E402

DIR, SYSTEM = os.environ.get('DIR', '/roms/ports/sparepad'), os.environ.get('SYSTEM', 'nuubos')
ROOT = '/sparepad'
BLUEZ, HCI = 'org.bluez', '/org/bluez/hci0'
PROPS, OM = 'org.freedesktop.DBus.Properties', 'org.freedesktop.DBus.ObjectManager'
SVC, CHR, DSC = 'org.bluez.GattService1', 'org.bluez.GattCharacteristic1', 'org.bluez.GattDescriptor1'
ADV, AGENT, DEV = 'org.bluez.LEAdvertisement1', 'org.bluez.Agent1', 'org.bluez.Device1'
DIM_AFTER, CONFIRM_FOR, TRY_FOR, MENU_FOR, AVOID_FOR = 30, 25, 15, 60, 60
COMBOS = {'start': 2.0, 'l1': 1.0, 'r1': 1.0}       # held together with Select
DEFAULTS = {'swap': False, 'ab': False, 'xy': False, 'screen': 'off', 'device': 'auto', 'bt_name': ''}
NAME_MAX = 18                                       # what fits in one advertising packet
KEYBOARD = ('ABCDEFGHIJ', 'KLMNOPQRST', 'UVWXYZ-_.+', '0123456789')
LOW = (10, 5)                                       # battery warnings, percent

# 15 buttons (same order as Linux BTN_GAMEPAD), hat, two sticks, brake and accelerator
REPORT_MAP = bytes.fromhex(
    '05010905a1018501'
    '05091901290f150025017501950f8102' '95018103'
    '05010939150025073500463b016514750495018142' '65004500750495018103'
    '0930093109320935' '1581257f750895048102'
    '050209c509c4' '150026ff00750895028102'
    'c0')


ADDRESS = re.compile(r'([0-9A-Fa-f]{2}[:_]){5}[0-9A-Fa-f]{2}')
log_left = [5000]       # lines; something that repeats for hours must not fill the card


def log(*a):
    """One line in logs/log.txt. People share these files: no phone names, and addresses are masked."""
    if log_left[0] > 0:
        log_left[0] -= 1
        text = ADDRESS.sub('(address)', ' '.join(map(str, a)))
        try:
            os.write(1, ('%s %s\n' % (time.strftime('%F %T'), text)).encode())
        except OSError:
            pass        # card full or read-only: playing is more important


def crashed(*e):
    import traceback
    log('crash', ''.join(traceback.format_exception(*e)).strip())


def changes(old, new):
    """What to log about settings; the Bluetooth name was typed by a person, so not its text."""
    return ['%s=%s' % (k, ('typed' if v else 'automatic') if k == 'bt_name' else v)
            for k, v in new.items() if old.get(k) != v]


def system(*cmd):
    """Run a command of the system file; returns (ok, output)."""
    try:
        r = subprocess.run(['sh', '%s/systems/%s.sh' % (LIB, SYSTEM), *cmd],
                           capture_output=True, text=True, timeout=8)
        return r.returncode == 0, r.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return False, ''


def version():
    try:
        with open(os.path.join(LIB, 'VERSION')) as f:
            return f.read(32).strip()
    except OSError:
        return '?'


def charging():
    for p in glob.glob('/sys/class/power_supply/*/status'):
        try:
            with open(p) as f:
                if f.read().strip() in ('Charging', 'Full'):
                    return True
        except OSError:
            pass
    return False


def cut(name):
    return name.strip().encode()[:NAME_MAX].decode('utf-8', 'ignore').strip()


def port_open(cache=[0.0, True]):
    """Is the menu entry still open? Asks the system at most twice a second."""
    if time.monotonic() - cache[0] > 0.5:
        cache[:] = time.monotonic(), system('active')[0]
    return cache[1]


def battery():
    for p in glob.glob('/sys/class/power_supply/*/capacity'):
        try:
            with open(p) as f:
                return int(f.read())
        except (OSError, ValueError):
            pass
    return 100


def save(name, data):
    """Write a JSON file in the ports folder. Never follow a link another port left there."""
    path = os.path.join(DIR, name)
    tmp = path + '.new'
    try:
        os.unlink(tmp)
    except OSError:
        pass
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def load_settings():
    out = dict(DEFAULTS)
    try:
        with open(os.path.join(DIR, 'settings.json'), encoding='utf-8') as f:
            d = json.loads(f.read(65536))
        out.update({k: v for k, v in d.items() if k in out and type(v) is type(out[k])})
    except (OSError, ValueError, AttributeError):
        pass
    if out['screen'] not in ('off', 'dim', 'on'):
        out['screen'] = DEFAULTS['screen']
    out['bt_name'] = cut(''.join(c for c in out['bt_name'] if c.isprintable()))
    return out


def load_profiles():
    out = {}
    for p in sorted(glob.glob(os.path.join(glob.escape(DIR), 'devices', '*.json')))[:100]:
        key = os.path.basename(p)[:-5]
        if re.fullmatch(r'[\w .()+-]{1,40}', key) and key != 'auto':
            try:
                out[key] = padmap.load(p)
            except (OSError, ValueError, TypeError, RecursionError) as e:
                log('device file ignored:', key, repr(e))
    return out


def pick(profiles, want, model):
    """Name of the profile to use: the chosen one, else by model, else by system, else None."""
    if want in profiles:
        return want
    for test in (lambda p: model in p.get('models', ()), lambda p: SYSTEM in p.get('systems', ())):
        for k, p in profiles.items():
            if test(p):
                return k
    return None


VERSION = version()


class Restart(Exception):
    """The Bluetooth chip was reset, so everything we registered is gone."""


class Radio:
    """The BlueZ side: GATT services, advertising, pairing agent."""

    def __init__(self, name):
        self.objs, self.values = {}, {}
        self.lost, self.changed = False, []
        self.host, self.host_name, self.ask, self.ask_end = None, '', None, 0.0
        self.last_host = None
        self.advertising, self.avoid, self.avoid_end = False, None, 0.0
        h = self.service(0, '1812')
        self.char(h, 0, '2a4a', ['read'], bytes([0x11, 0x01, 0, 0x02]))
        self.char(h, 1, '2a4b', ['encrypt-read'], REPORT_MAP)
        self.char(h, 2, '2a4c', ['write-without-response'], b'\0')
        self.char(h, 3, '2a4e', ['read', 'write-without-response'], b'\1')
        self.input = self.char(h, 4, '2a4d', ['encrypt-read', 'encrypt-notify'], padmap.NEUTRAL)
        self.objs[self.input + '/desc0'] = {DSC: {
            'UUID': V('s', self.uuid('2908')), 'Characteristic': V('o', self.input),
            'Flags': V('as', ['encrypt-read'])}}
        self.values[self.input + '/desc0'] = b'\1\1'
        b = self.service(1, '180f')
        self.batt = self.char(b, 0, '2a19', ['read', 'notify'], bytes([battery()]))
        d = self.service(2, '180a')
        self.char(d, 0, '2a50', ['read'], struct.pack('<BHHH', 2, 0x1d6b, 0x0246, 0x0100))
        self.adv = {'Type': V('s', 'peripheral'), 'ServiceUUIDs': V('as', [self.uuid('1812')]),
                    'LocalName': V('s', name), 'Appearance': V('q', 0x03c4), 'Discoverable': V('b', True),
                    'MinInterval': V('u', 100), 'MaxInterval': V('u', 150)}
        self.bus = Bus()
        self.bus.on_call, self.bus.on_signal = self.on_call, self.on_signal

    @staticmethod
    def uuid(short):
        return '0000%s-0000-1000-8000-00805f9b34fb' % short

    def service(self, n, u):
        p = '%s/service%d' % (ROOT, n)
        self.objs[p] = {SVC: {'UUID': V('s', self.uuid(u)), 'Primary': V('b', True)}}
        return p

    def char(self, svc, n, u, flags, value):
        p = '%s/char%d' % (svc, n)
        self.objs[p] = {CHR: {'UUID': V('s', self.uuid(u)), 'Service': V('o', svc), 'Flags': V('as', flags)}}
        self.values[p] = value
        return p

    def props(self, path, iface):
        if path == ROOT + '/adv' and iface == ADV:
            return self.adv
        return self.objs.get(path, {}).get(iface, {})

    def on_call(self, m):
        b, mem, path, a = self.bus, m['member'], m['path'], m['args']
        if m['iface'] == OM and mem == 'GetManagedObjects':
            b.reply(m, 'a{oa{sa{sv}}}', (self.objs,))
        elif m['iface'] == PROPS and mem == 'GetAll':
            b.reply(m, 'a{sv}', (self.props(path, a[0]),))
        elif m['iface'] == PROPS and mem == 'Get' and a[1] in self.props(path, a[0]):
            b.reply(m, 'v', (self.props(path, a[0])[a[1]],))
        elif mem == 'ReadValue' and path in self.values:
            off = a[0].get('offset', 0)
            log('read', path[len(ROOT):], 'offset', off)
            b.reply(m, 'ay', (self.values[path][off:],))
        elif mem == 'WriteValue' and path in self.values:
            b.reply(m)
        elif mem in ('StartNotify', 'StopNotify'):
            log(mem, path[len(ROOT):])
            b.reply(m)
        elif m['iface'] == AGENT:
            log('agent', mem)
            if mem in ('RequestAuthorization', 'RequestConfirmation') and not self.ask:
                self.ask, self.ask_end = m, time.monotonic() + CONFIRM_FOR      # wait for A or B
                self.host_name = self.device(a[0]).get('Alias', '')
            elif mem in ('Release', 'Cancel'):
                self.ask = None
                b.reply(m)
            elif mem == 'AuthorizeService' and a[0] == self.host:
                b.reply(m)
            else:
                b.fail(m, 'org.bluez.Error.Rejected')
        elif m['iface'] == ADV and mem == 'Release':
            log('advertisement released')
            b.reply(m)
        else:
            b.fail(m, 'org.freedesktop.DBus.Error.UnknownMethod', mem or '')

    def device(self, path):
        try:
            return self.bus.call(BLUEZ, path, PROPS, 'GetAll', 's', (DEV,))[0]
        except (DBusError, TimeoutError):
            return {}

    def on_signal(self, m):
        path, a = m['path'] or '', m['args']
        if m['member'] == 'InterfacesRemoved' and a[0] == HCI:
            self.lost = True
        elif m['member'] == 'PropertiesChanged' and path == HCI and a[1].get('Powered') is False:
            self.lost = True
        elif m['member'] == 'PropertiesChanged' and path.startswith(HCI + '/dev_') and 'Connected' in a[1]:
            self.changed.append((path, a[1]['Connected']))
        elif m['member'] == 'Disconnected' and path == self.last_host and a:
            log('reason:', str(a[0]).rpartition('.')[2])        # Timeout, Remote, Local...

    def on_device(self, path, connected):
        if not connected:
            if path == self.host:
                log('phone disconnected')
                self.host = self.ask = None
            return
        d = self.device(path)
        icon = d.get('Icon', '')
        log('connected', icon or '-', 'bonded', d.get('Bonded'))
        if path == self.avoid and time.monotonic() < self.avoid_end:
            self.hang_up(path)              # another phone was asked for, this one has to wait
        elif d.get('Connected') and not icon.startswith(('audio', 'input')):
            self.host, self.host_name = path, d.get('Alias', '')
            self.last_host = path

    def hang_up(self, path):
        try:
            self.bus.call(BLUEZ, path, DEV, 'Disconnect')
        except (DBusError, TimeoutError) as e:
            log('disconnect failed', type(e).__name__)

    def rename(self, name):
        self.adv['LocalName'] = V('s', name)
        if self.advertising:
            self.advertise(False)
            self.advertise(True)

    def advertise(self, on):
        """Stop advertising once connected: saves power and keeps a second phone out."""
        if on != self.advertising:
            args = ('oa{sv}', (ROOT + '/adv', {})) if on else ('o', (ROOT + '/adv',))
            self.bus.call(BLUEZ, HCI, 'org.bluez.LEAdvertisingManager1',
                          'RegisterAdvertisement' if on else 'UnregisterAdvertisement', *args)
            self.advertising = on
            log('advertising', 'on' if on else 'off')

    def answer(self, ok):
        m, self.ask = self.ask, None
        log('pairing', 'accepted' if ok else 'rejected')
        if ok:
            self.bus.reply(m)
        else:
            self.bus.fail(m, 'org.bluez.Error.Rejected')

    def start(self):
        b = self.bus
        for rule in ("type='signal',sender='org.bluez',interface='%s'" % PROPS,
                     "type='signal',sender='org.bluez',interface='%s',member='InterfacesRemoved'" % OM,
                     "type='signal',sender='org.bluez',interface='%s',member='Disconnected'" % DEV):
            b.call('org.freedesktop.DBus', '/org/freedesktop/DBus', 'org.freedesktop.DBus', 'AddMatch', 's', (rule,))
        b.call(BLUEZ, '/org/bluez', 'org.bluez.AgentManager1', 'RegisterAgent', 'os',
               (ROOT + '/agent', 'NoInputNoOutput'))
        b.call(BLUEZ, '/org/bluez', 'org.bluez.AgentManager1', 'RequestDefaultAgent', 'o', (ROOT + '/agent',))
        system('prepare')
        b.call(BLUEZ, HCI, 'org.bluez.GattManager1', 'RegisterApplication', 'oa{sv}', (ROOT, {}))
        log('GATT registered')
        # a phone left over from last time must reconnect to see the new services
        try:
            known = b.call(BLUEZ, '/', OM, 'GetManagedObjects')[0]
        except DBusError as e:          # a sandbox may hide the list of paired devices
            log('no device list', e.args[0])
            known = {}
        for path, ifs in known.items():
            d = ifs.get(DEV, {})
            if d.get('Connected') and not d.get('Icon', '').startswith(('audio', 'input')):
                log('dropping the previous connection')
                self.hang_up(path)
        self.advertise(True)

    def push(self, path, value):
        self.values[path] = value
        self.bus.signal(path, PROPS, 'PropertiesChanged', 'sa{sv}as', (CHR, {'Value': V('ay', value)}, []))

    def leave(self):
        """Release every button, then hang up, so the phone never keeps one pressed."""
        try:
            self.push(self.input, padmap.NEUTRAL)
            time.sleep(0.1)
            if self.host:
                self.hang_up(self.host)
        except OSError as e:
            log('disconnect', repr(e))


class Wizard:
    """Asks for each button in turn and builds a profile from what was pressed."""
    STEPS = ('a', 'b', 'x', 'y', 'south', 'l1', 'r1', 'l2', 'r2', 'select', 'start', 'up', 'down', 'left', 'right',
             'lx', 'ly', 'rx', 'ry', 'l3', 'r3')

    def __init__(self, model, now, patient=False):
        self.model, self.patient = model, patient
        self.i, self.used, self.layout, self.end = 0, {}, None, now + MENU_FOR
        self.wait, self.quiet = None, now + 0.5
        self.nodes, count = {}, {}
        for name, path in padmap.devices():
            node = padmap.Node(path)
            if any(k == 'k' and (0x120 <= c < 0x140 or 0x220 <= c < 0x224) or k == 'a' for k, c in node.now):
                if name not in count:
                    self.nodes[node.fd] = name, node, dict(node.now)
                    count[name] = 1
                    continue
            node.close()

    @property
    def step(self):
        return self.STEPS[self.i]

    def fds(self):
        return list(self.nodes)

    def feed(self, ready, now):
        """Returns True when finished, False when it gave up, None while running."""
        if now > self.end and not self.patient:
            return False
        for fd in [f for f in ready if f in self.nodes]:
            name, node, rest = self.nodes[fd]
            try:
                events = node.read()
            except OSError:
                node.close()
                del self.nodes[fd]
                if not self.nodes:
                    return False
                continue
            for kind, code, v in events:
                key = name, kind, code
                move = v if kind == 'k' else v - rest.get(('a', code), 0)
                if self.wait:
                    if key == self.wait and abs(move) < 0.3:
                        self.wait, self.quiet = None, now + 0.25
                    continue
                if now < self.quiet or abs(move) < 0.6:
                    continue
                bind = name, kind, code, '' if kind == 'k' else '-' if move < 0 else '+'
                if self.step == 'south':    # which of A and B is at the bottom tells the layout
                    self.layout = {self.used['b']: 'nintendo', self.used['a']: 'xbox'}.get(bind)
                    if self.layout:
                        self.wait, self.end, self.i = key, now + MENU_FOR, self.i + 1
                    continue
                skip = self.i > 4 and bind == self.used.get('a')
                axis = len(self.step) == 2 and self.step[1] in 'xy'
                if not skip and (bind in self.used.values() or axis and kind == 'k'):
                    continue
                if not skip:
                    self.used[self.step] = bind
                self.wait, self.end = key, now + MENU_FOR
                self.i += 1
                if self.i == len(self.STEPS):
                    return True
        return None

    def profile(self):
        inputs = sorted({b[0] for b in self.used.values()})

        def text(b, axis):
            sign = '' if axis and b[3] == '+' else b[3]
            return '%d:%s%d%s' % (inputs.index(b[0]), b[1], b[2], sign)
        out = {'format': 1, 'name': self.model or 'Custom', 'models': [self.model], 'inputs': inputs,
               'layout': self.layout,
               'buttons': {k: text(b, False) for k, b in self.used.items() if k not in padmap.AXES},
               'axes': {k: text(b, True) for k, b in self.used.items() if k in padmap.AXES}}
        return padmap.check(out)

    def close(self):
        for _, node, _ in self.nodes.values():
            node.close()
        self.nodes = {}


class App:
    def __init__(self):
        self.model = system('model')[1][:32]
        self.lang = system('lang')[1][:16]
        self.set, self.profiles = load_settings(), load_profiles()
        self.key = pick(self.profiles, self.set['device'], self.model)
        self.pad = padmap.Reader(self.profiles[self.key]) if self.key else None
        self.name = self.auto_name()
        self.radio, self.typed, self.key_at = None, '', (0, 0)
        self.mode, self.menu_i, self.menu_end, self.staged = 'play', 0, 0.0, None
        self.wizard, self.trial, self.end = None, None, 0.0
        self.combo, self.fired, self.mute, self.tap, self.lower = None, False, set(), None, False
        self.toast, self.toast_end = '', 0.0
        self.dim, self.awake_at, self.shown, self.sent = False, time.monotonic(), None, 0
        self.level, self.minutes, self.logged = battery(), 0, dict(self.set)

    # ---- Bluetooth name: typed by the user, else from the profile, else the model ----
    def auto_name(self):
        p = self.pad.profile if self.pad else {}
        own = '' if 'systems' in p else p.get('name', '')       # a profile for a whole firmware is no name
        return next(n for n in map(cut, (self.set['bt_name'], p.get('bt_name', ''), own, self.model,
                                         'Handheld Gamepad')) if n)

    def refresh_name(self):
        name = self.auto_name()
        if name != self.name:
            self.name = name
            self.radio.rename(name)

    # ---- screen ----
    def say(self, what, now):
        self.toast, self.toast_end, self.awake_at = what, now + 4, now

    def show(self, state, now):
        if now > self.toast_end:
            self.toast = ''
        d = dict(state=state, name=self.radio.host_name if self.radio else '', bt=self.name, battery=self.level,
                 dim=self.dim, lang=self.lang, version=VERSION, model=self.model,
                 sec=dict(off=DIM_AFTER, swap=COMBOS['l1'], menu=COMBOS['r1'], leave=COMBOS['start'], keep=TRY_FOR),
                 swap=self.set['swap'], screen=self.set['screen'], toast=self.toast,
                 pad=self.pad.profile if self.pad else None)
        if self.mode == 'menu':
            d['menu'] = dict(sel=self.menu_i, items=[[k, self.shown_value(k)] for k in self.items()])
        elif self.mode == 'wizard':
            d['wizard'] = dict(step=self.wizard.step, n=self.wizard.i + 1, of=len(Wizard.STEPS),
                               layout=self.wizard.layout)
        elif self.mode == 'name':
            d['typing'] = dict(text=self.typed, max=NAME_MAX, at=self.key_at, lower=self.lower,
                               rows=[r.lower() if self.lower else r for r in KEYBOARD])
        if d != self.shown:                 # only on change: this file is on the SD card
            self.shown = d
            save('status.json', d)

    def set_dim(self, on):
        if on != self.dim:
            self.dim = on
            system({'off': 'screen-off', 'dim': 'dim'}.get(self.set['screen'], 'awake') if on else 'screen-on')

    # ---- menu ----
    def items(self):
        return ('swap', 'ab', 'xy', 'screen', 'name', 'device', 'wizard', *(['phone'] if self.radio.host else []), 'close')

    def shown_value(self, k):
        if k == 'device':
            return self.staged if self.staged == 'auto' else self.profiles[self.staged]['name']
        return self.name if k == 'name' else self.set.get(k)

    def open_menu(self, now):
        self.mode, self.menu_i, self.menu_end = 'menu', 0, now + MENU_FOR
        self.staged = self.set['device'] if self.set['device'] in self.profiles else 'auto'

    def on_menu(self, k, now):
        self.menu_end = now + MENU_FOR
        items = self.items()
        self.menu_i = min(self.menu_i, len(items) - 1)      # the phone may have left meanwhile
        item = items[self.menu_i]
        if k in ('up', 'down'):
            self.menu_i = (self.menu_i + (1 if k == 'down' else -1)) % len(items)
        elif k == 'b' or (k == 'a' and item == 'close'):
            self.close_menu(now)
        elif k in ('a', 'left', 'right'):
            step = -1 if k == 'left' else 1
            if item in ('swap', 'ab', 'xy'):
                self.set[item] = not self.set[item]
            elif item == 'screen':
                opts = ('off', 'dim', 'on')
                self.set['screen'] = opts[(opts.index(self.set['screen']) + step) % 3]
            elif item == 'device':
                opts = ['auto', *self.profiles]
                self.staged = opts[(opts.index(self.staged) + step) % len(opts)]
            elif item == 'name' and k == 'a':
                self.mode, self.typed, self.lower, self.key_at = 'name', self.name, False, (0, 0)
            elif item == 'phone' and k == 'a':
                self.radio.avoid, self.radio.avoid_end = self.radio.host, now + AVOID_FOR
                self.radio.hang_up(self.radio.host)
                self.close_menu(now)
                self.say('switch', now)
            elif item == 'wizard' and k == 'a':
                self.store()
                self.start_wizard(now)

    def on_name(self, k, now):
        self.menu_end = now + MENU_FOR
        row, col = self.key_at
        if k in padmap.DPAD:
            dx, dy = padmap.DPAD[k]
            self.key_at = (row + dy) % len(KEYBOARD), (col + dx) % len(KEYBOARD[0])
        elif k in ('a', 'y'):
            c = KEYBOARD[row][col]
            if len(self.typed.encode()) < NAME_MAX:
                self.typed += ' ' if k == 'y' else c.lower() if self.lower else c
        elif k == 'x':
            self.lower = not self.lower
        elif k == 'b':
            self.typed = self.typed[:-1]
        elif k in ('start', 'select'):
            if k == 'start':                # an empty name means: back to automatic
                self.set['bt_name'] = cut(self.typed)
                self.refresh_name()
                self.store()
            self.mode, self.mute = 'menu', set(self.pad.down)

    def close_menu(self, now):
        self.play()
        if self.staged != (self.set['device'] if self.set['device'] in self.profiles else 'auto'):
            key = pick(self.profiles, self.staged, self.model)
            if key == self.key:             # same mapping: nothing to try out
                self.set['device'] = self.staged
                self.refresh_name()
            elif key:
                self.try_profile(self.profiles[key], self.staged, now)
        self.store()

    def store(self):
        new = changes(self.logged, self.set)
        if new:
            log('settings', *new)
            self.logged = dict(self.set)
        try:
            save('settings.json', self.set)
        except OSError as e:
            log('settings not saved', repr(e))

    def play(self):
        """Back to playing; whatever is still held must be let go before it counts."""
        self.mode = 'play'
        self.mute = set(self.pad.down) if self.pad else set()

    # ---- a new button map is only kept if its A button works ----
    def try_profile(self, profile, key, now):
        new = padmap.Reader(profile)
        if not new.open():
            self.say('noinput', now)
            return
        self.trial, self.pad = (self.pad, key), new
        self.mode, self.end = 'try', now + TRY_FOR

    def end_trial(self, keep, now):
        (old, key), self.trial = self.trial, None
        if keep:
            if key == 'my-device':
                save('devices/my-device.json', self.pad.profile)
                self.profiles['my-device'] = self.pad.profile
            self.set['device'], self.key = key, pick(self.profiles, key, self.model)
            if old:
                old.close()
            self.refresh_name()
            self.store()
            self.say('saved', now)
        else:
            self.pad.close()
            self.pad = old
            self.say('reverted', now)
        self.play()

    def start_wizard(self, now, patient=False):
        self.mode, self.wizard = 'wizard', Wizard(self.model, now, patient)

    def end_wizard(self, done, now):
        w, self.wizard = self.wizard, None
        w.close()
        self.play()
        if done:
            try:
                self.try_profile(w.profile(), 'my-device', now)
            except ValueError as e:
                log('wizard', repr(e))
                self.say('incomplete', now)
        else:
            self.say('reverted', now)

    # ---- playing ----
    def on_press(self, k, now):
        if self.combo:
            return
        if k in COMBOS and 'select' in self.pad.down:
            self.combo, self.fired = (k, now), False
        elif k == 'select' and 'start' in self.pad.down:
            self.combo, self.fired = ('start', now), False

    def on_combo(self, now):
        """Returns True when it is time to leave."""
        k, since = self.combo
        both = {k, 'select'} <= self.pad.down
        if not self.fired:
            if both and now - since >= COMBOS[k]:
                self.fired, self.awake_at = True, now
                if k == 'l1':
                    self.set['swap'] = not self.set['swap']
                    self.store()
                    self.say('swap_on' if self.set['swap'] else 'swap_off', now)
            elif not both:                  # let go early: it was meant for the game
                self.combo = None
                if k not in self.pad.down:
                    self.tap = k, now + 0.06
            return False
        if k == 'r1':
            self.combo = None
            self.open_menu(now)
        elif k == 'l1' and not both:
            self.combo = None
            self.mute |= {'l1', 'select'}
        elif k == 'start' and not {'start', 'select'} & self.pad.down:
            return True                     # after release: Start may mean something to the system menu
        return False

    def report(self, now):
        if self.mode != 'play' or self.radio.ask or not self.pad:
            return padmap.NEUTRAL
        self.mute &= self.pad.down
        down = self.pad.down - self.mute
        if self.combo:
            down = down - {self.combo[0]}
        if self.tap:
            if now < self.tap[1]:
                down = down | {self.tap[0]}
            else:
                self.tap = None
        return padmap.build_report(down, self.pad.axes, self.set['swap'], self.set['ab'], self.set['xy'],
                                   self.pad.profile['layout'])

    def each_minute(self, now):
        before, self.level = self.level, battery()
        if any(self.level <= n < before for n in LOW) and not charging():
            self.say('low', now)            # the screen is probably off, so light it up
        r = self.radio
        if r.values[r.batt] != bytes([self.level]):
            r.push(r.batt, bytes([self.level]))
        if r.host:
            system('awake')                 # cut scenes have no input, do not fall asleep
        if self.minutes % 5 == 0:
            log('battery %d%%%s,' % (self.level, ' charging' if charging() else ''),
                'connected' if r.host else 'waiting', 'sent', self.sent)
        self.minutes += 1

    def run(self):
        r, last, host = self.radio, padmap.NEUTRAL, None
        gone = minute = time.monotonic()
        while True:
            now = time.monotonic()
            if r.lost:
                raise Restart
            while r.changed:
                r.on_device(*r.changed.pop(0))
            if r.host != host:
                host, self.awake_at = r.host, now
            r.advertise(r.host is None)
            if self.mode in ('play', 'menu', 'name') and not (self.pad and self.pad.open()):
                if now - gone > 1 and not port_open():
                    log('menu entry closed')
                    return
                if now - gone > 5:
                    log('no known gamepad, starting the wizard')
                    self.start_wizard(now, patient=True)
            elif self.pad and self.pad.nodes:
                gone = now
            elif not port_open():
                return
            if r.ask and now > r.ask_end:
                r.answer(False)
            if self.mode in ('menu', 'name') and now > self.menu_end:
                self.close_menu(now)
            if self.mode == 'try' and now > self.end:
                self.end_trial(False, now)
            leaving = self.combo and self.combo[0] == 'start' and self.fired
            busy = self.mode != 'play' or r.ask or leaving
            self.set_dim(bool(r.host and not busy and self.set['screen'] != 'on' and now - self.awake_at > DIM_AFTER))
            self.show('confirm' if r.ask else self.mode if self.mode != 'play' else 'leaving' if leaving
                      else 'connected' if r.host else 'waiting', now)
            if now >= minute:
                minute = now + 60
                self.each_minute(now)

            fds = self.wizard.fds() if self.wizard else self.pad.fds() if self.pad else []
            wait = 0.03 if self.tap else 0.1 if self.combo or self.toast or busy or not fds else 1
            ready = select.select([r.bus, *fds], [], [], wait)[0]
            now = time.monotonic()
            if r.bus in ready:
                r.bus.pump()
            if self.wizard:
                done = self.wizard.feed(ready, now)
                if done is not None:
                    self.end_wizard(done, now)
                continue
            if self.pad and any(f in ready for f in fds):
                try:
                    pressed = self.pad.read(ready)
                except OSError:
                    self.pad.close()
                    self.combo, pressed = None, []
                    if self.mode == 'try':
                        self.end_trial(False, now)
                for k in pressed:
                    if r.ask:
                        if k in 'ab':       # A accepts, B refuses
                            r.answer(k == 'a')
                            self.mute = set(self.pad.down)
                    elif self.mode == 'menu':
                        self.on_menu(k, now)
                    elif self.mode == 'name':
                        self.on_name(k, now)
                    elif self.mode == 'try' and k in 'ab':
                        self.end_trial(k == 'a', now)
                    elif self.mode == 'play':
                        self.on_press(k, now)
            if self.combo and self.on_combo(now):
                log('Select + Start')
                return
            rep = self.report(now)
            if rep != last:
                last = r.values[r.input] = rep
                if r.host:
                    r.push(r.input, rep)
                    self.sent += 1


def main():
    signal.signal(signal.SIGTERM, lambda *a: sys.exit(0))
    sys.excepthook = crashed
    app = App()
    log('sparepad', VERSION, 'model', app.model or '?', 'system', SYSTEM, 'profile', app.key)
    log('settings', *(changes(DEFAULTS, app.set) or ['all default']))
    for n in range(4):
        radio = None
        try:
            radio = Radio(app.name)
            radio.start()
            app.radio = radio
            break
        except (TimeoutError, DBusError, OSError) as e:      # Bluetooth off, or a lost reply
            log('setup failed', repr(e))
            if radio:
                radio.bus.s.close()
            if n:
                app.show('error', time.monotonic())
            time.sleep(1.5)
    else:
        return 1
    try:
        app.run()
    except Restart:
        log('Bluetooth was reset')
        app.show('starting', time.monotonic())
        return 3
    finally:
        log('sent', app.sent, 'reports')
        app.set_dim(False)
        if not radio.lost:
            radio.leave()
    if port_open():
        system('quit')
        for _ in range(20):
            if not port_open():
                break
            time.sleep(0.25)
    return 0


if __name__ == '__main__':
    sys.exit(main())
