"""Draws every state in every language without a screen: python tests/test_ui.py"""
import ctypes, json, os, sys, types
from unittest import mock
HERE = os.path.dirname(os.path.abspath(__file__)); BT = os.path.join(HERE, '..', 'sparepad')
sys.path[:0] = [BT, os.path.join(BT, 'lib')]; sys.dont_write_bytecode = True
sys.modules.setdefault('fcntl', types.ModuleType('fcntl'))
with mock.patch.object(ctypes, 'CDLL', lambda name: mock.MagicMock()):
    import ui
import sparepad as b, padmap as m

class Fake:
    r = None
    def __init__(self, low=False): self.said, self.low, self.page = [], low, 480 if low else 720
    def pick(self, square, wide): return wide if self.low else square
    def text(self, s, x, y, size, *a, **k):
        self.said.append(s); assert '{' not in s and s, s
        assert size / 2 <= y <= self.page - size / 2 and size >= 14, (s, y, size)
        return 100
    def dot(self, x, y, rad, c): assert rad <= y <= self.page - rad and rad <= x <= 720 - rad, (x, y, rad)
    def box(self, x, y, w, h, rad, c): assert 0 <= x and x + w <= 720 and 0 <= y and y + h <= self.page, (x, y, w, h)
good = m.load(os.path.join(BT, 'devices', 'nuubos.json'))
few = m.check({'format': 1, 'name': 'Few', 'layout': 'xbox', 'inputs': ['x'], 'labels': {'select': '-', 'start': '+'},
               'buttons': {'a': 'k1', 'b': 'k2', 'select': 'k3', 'start': 'k4'}})
base = dict(name='Phone', bt='RG Toy', battery=9, lang='en', version='1', model='RG Toy', swap=True, screen='off', toast='',
            sec=dict(off=30, swap=1.0, menu=1.0, leave=2.0, keep=15))
items = [['swap', True], ['ab', False], ['xy', False], ['screen', 'dim'], ['name', 'RG Toy'], ['device', 'auto'], ['wizard', None], ['phone', None], ['close', None]]
count = 0
for lang in sorted(f[:-5] for f in os.listdir(os.path.join(BT, 'lang'))):
    t = ui.Words(lang)
    cases = [dict(state=s, screen=v, name=n) for s in ('starting', 'waiting', 'connected', 'leaving', 'error', 'missing', 'confirm', 'try') for v in ('off', 'dim', 'on') for n in ('Phone', '')]
    cases += [dict(state='menu', menu=dict(sel=i, items=items)) for i in range(len(items))]
    cases += [dict(state='wizard', wizard=dict(step=s, n=i + 1, of=21, layout=l)) for i, s in enumerate(b.Wizard.STEPS) for l in (None, 'nintendo', 'xbox')]
    cases += [dict(state='name', typing=dict(text=x, max=18, at=[0, 0], lower=False, rows=list(b.KEYBOARD))) for x in ('', 'RG')]
    cases += [dict(state='waiting', toast=k) for k in ('saved', 'reverted', 'noinput', 'incomplete', 'switch', 'low', 'swap_on', 'swap_off')]
    for c in cases:
        for pad in (None, good, few):
            st = {**base, 'pad': pad, **c}; t.update(st, 3)
            for low in (True, False):
                s = Fake(low); ui.draw(s, st, t, frozenset({'a', 'up'}), (16, 16, -16, -16), len(pad['axes']) if pad else 4); count += 1
            if pad is few and c['state'] == 'waiting': assert any('- + L1' in x or '-＋L1' in x for x in s.said), s.said
    s = Fake(); st = dict(state='missing', pad=None); t.update(st, 0); ui.draw(s, st, t, frozenset(), (0,) * 4, 4)      # no status file at all
    assert ui.load_text('zh_TW.UTF-8')['title'] == ui.load_text('zh-cn')['title'] != ui.load_text('xx')['title']
sc = object.__new__(ui.Screen); sc.fonts, sc.cache = {}, {}
for w, h, low, k, ox, oy in ((720, 720, False, 1, 0, 0), (640, 480, True, 8 / 9, 0, 26.7), (720, 480, True, 1, 0, 0), (1024, 768, True, 1024 / 720, 0, 42.7),
                             (1280, 720, True, 1.5, 100, 0), (480, 640, False, 2 / 3, 0, 80)):
    sc.set_size(w, h); assert (sc.low, round(sc.k, 3), round(sc.ox, 1), round(sc.oy, 1)) == (low, round(k, 3), ox, oy), (w, h, sc.k, sc.ox, sc.oy)
print('ui OK,', count, 'screens')
