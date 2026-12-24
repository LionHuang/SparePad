"""Draws the screens into image files at any size, with the real fonts. Needs SDL2, not a display.

    python3 tests/render_ui.py OUTDIR [WIDTHxHEIGHT ...]

Prints every pair of texts that touch and every text that leaves the screen.
"""
import ctypes as C, json, os, sys
os.environ['SDL_VIDEODRIVER'] = 'dummy'
BT = os.environ.get('SPAREPAD_DIR') or os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'sparepad')
sys.path[:0] = [BT, os.path.join(BT, 'lib')]; sys.dont_write_bytecode = True
import ui, padmap
from ui import S, P, I
S.SDL_CreateRGBSurface.restype, S.SDL_CreateRGBSurface.argtypes = P, [C.c_uint32, I, I, I] + [C.c_uint32] * 4
S.SDL_CreateSoftwareRenderer.restype, S.SDL_CreateSoftwareRenderer.argtypes = P, [P]
S.SDL_RWFromFile.restype, S.SDL_RWFromFile.argtypes = P, [C.c_char_p, C.c_char_p]
S.SDL_SaveBMP_RW.argtypes = [P, P, I]

class Paper(ui.Screen):
    def __init__(self, w, h):
        S.SDL_Init(0x20); ui.T.TTF_Init()
        self.w, self.h, self.surface = w, h, S.SDL_CreateRGBSurface(0, w, h, 32, 0xff0000, 0xff00, 0xff, 0)
        self.r = S.SDL_CreateSoftwareRenderer(self.surface)
        self.fonts, self.cache, self.region, self.rects = {}, {}, b' TC', []
        self.set_size(w, h)
    def text(self, s, x, y, size, color=ui.TEXT, bold=False, align='c', fit=680):
        w = super().text(s, x, y, size, color, bold, align, fit)
        h = size * 0.95
        left = x - {'c': w / 2, 'l': 0, 'r': w}[align]
        self.rects.append((s, left, y - h / 2, left + w, y + h / 2))
        return w

def problems(sc, page):
    out = []
    for i, (s, a, b, c, d) in enumerate(sc.rects):
        if a < 8 or c > 712 or b < 0 or d > page: out.append('outside: %s' % s)
        out += ['touching: %s | %s' % (s, u) for u, e, f, g, h in sc.rects[:i] if a < g and e < c and b < h and f < d]
    return out

pad = padmap.load(os.path.join(BT, 'devices', 'nuubos.json'))
none = dict(pad, buttons={k: v for k, v in pad['buttons'].items() if k not in ('l3', 'r3')})
base = dict(name='Phone with a long name', bt='RG Handheld', battery=100, version='0.0', model='RG Handheld', pad=pad, swap=False, screen='off', toast='',
            sec=dict(off=30, swap=1.0, menu=1.0, leave=2.0, keep=15))
items = [['swap', True], ['ab', False], ['xy', False], ['screen', 'dim'], ['name', 'RG Handheld'], ['device', 'auto'], ['wizard', None], ['phone', None], ['close', None]]
os.environ.setdefault('SPAREPAD_INSTALL', 'sh /userdata/roms/ports/sparepad/install.sh')
cases = {k: dict(state=k) for k in ('starting', 'waiting', 'connected', 'leaving', 'confirm', 'try', 'error', 'missing')}
cases.update({'connected_' + v: dict(state='connected', screen=v) for v in ('dim', 'on')})
cases.update({'menu%d' % i: dict(state='menu', menu=dict(sel=i, items=items)) for i in range(9)})
cases['name'] = dict(state='name', typing=dict(text='WWWWWWWWWWWWWWWWWW', max=18, at=[1, 4], rows=['ABCDEFGHIJ', 'KLMNOPQRST', 'UVWXYZ-_.+', '0123456789']))
cases.update({'wizard_' + s: dict(state='wizard', wizard=dict(step=s, n=6 if s not in 'ay' and s != 'south' else 1, of=21, layout='nintendo')) for s in ('a', 'south', 'lx', 'l3', 'r3')})
cases['toast'] = dict(state='waiting', toast='incomplete')
cases['one_stick'], cases['no_stick'] = dict(state='connected'), dict(state='connected', pad=none)
out, bad = sys.argv[1], 0
os.makedirs(out, exist_ok=True)
for size in sys.argv[2:] or ['720x720', '640x480', '720x480', '1024x768']:
    w, h = map(int, size.split('x'))
    sc = Paper(w, h)
    for lang in sorted(f[:-5] for f in os.listdir(os.path.join(BT, 'lang')) if f.endswith('.json')):
        t = ui.Words(lang); sc.set_lang(lang)
        for name, c in cases.items():
            st = {**base, **c}; t.update(st, 3); sc.rects = []
            ui.draw(sc, st, t, frozenset({'a', 'up'}), (0,) * 4, {'one_stick': 2, 'no_stick': 0}.get(name, 4))
            for e in problems(sc, 480 if sc.low else 720):
                if name != 'toast' or not e.startswith('touching'): bad += 1; print(size, lang, name, e)
            S.SDL_SaveBMP_RW(sc.surface, S.SDL_RWFromFile(('%s/%s_%s_%s.bmp' % (out, size, lang, name)).encode(), b'wb'), 1)
print('problems:', bad)
