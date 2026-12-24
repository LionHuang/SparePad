#!/usr/bin/env python3
"""The screen. Reads status.json (written by lib/sparepad.py) and draws it with SDL2.

It never talks to Bluetooth, so it can run inside a sandbox. Buttons are read
separately, only to light them up.
"""
import ctypes as C
import json
import os
import re
import select
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'lib'))
import padmap  # noqa: E402

S, T = C.CDLL('libSDL2-2.0.so.0'), C.CDLL('libSDL2_ttf-2.0.so.0')
G = C.CDLL('libSDL2_gfx-1.0.so.0')
P, I, U8, I16 = C.c_void_p, C.c_int, C.c_uint8, C.c_int16
W, H, LOW = 720, 720, 480       # design size: square screens, and the height used on wide ones
FONTS = {False: ('/usr/share/fonts/noto/NotoSansCJK-Regular.ttc', '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'),
         True: ('/usr/share/fonts/noto/NotoSansCJK-Bold.ttc', '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf')}
BG, PANEL, LINE, TEXT, DIM = (13, 14, 16), (24, 25, 29), (62, 65, 74), (240, 241, 244), (150, 153, 162)
BLUE, GREEN, AMBER, RED, PICK = (99, 162, 255), (74, 206, 132), (255, 190, 80), (255, 110, 110), (32, 48, 78)

for f, res, args in (
        (S.SDL_CreateWindow, P, [C.c_char_p, I, I, I, I, C.c_uint32]), (S.SDL_CreateRenderer, P, [P, I, C.c_uint32]),
        (S.SDL_CreateTextureFromSurface, P, [P, P]), (S.SDL_RenderClear, I, [P]), (S.SDL_RenderPresent, None, [P]),
        (S.SDL_GetError, C.c_char_p, []), (S.SDL_SetRenderDrawColor, I, [P] + [U8] * 4),
        (S.SDL_RenderCopy, I, [P, P, P, P]), (S.SDL_QueryTexture, I, [P, P, P, P, P]),
        (S.SDL_FreeSurface, None, [P]), (S.SDL_DestroyTexture, None, [P]),
        (S.SDL_GetRendererOutputSize, I, [P, P, P]), (S.SDL_PollEvent, I, [P]),
        (T.TTF_OpenFontIndex, P, [C.c_char_p, I, C.c_long]), (T.TTF_FontFaces, C.c_long, [P]),
        (T.TTF_FontFaceFamilyName, C.c_char_p, [P]), (T.TTF_CloseFont, None, [P]),
        (T.TTF_RenderUTF8_Blended, P, [P, C.c_char_p, C.c_uint32]),
        (G.filledCircleRGBA, I, [P, I16, I16, I16] + [U8] * 4), (G.aacircleRGBA, I, [P, I16, I16, I16] + [U8] * 4),
        (G.roundedBoxRGBA, I, [P] + [I16] * 5 + [U8] * 4)):
    f.restype, f.argtypes = res, args


def load_text(lang):
    """English first, then the closest language file on top, so a missing line still shows."""
    lang = (lang or '').split('.')[0].replace('_', '-').lower()
    have = {n[:-5].lower(): n for n in os.listdir(os.path.join(HERE, 'lang')) if n.endswith('.json')}
    near = [k for k in sorted(have) if k.split('-')[0] == lang.split('-')[0]]
    out = {}
    for k in ('en', lang if lang in have else near[0] if near else 'en'):
        with open(os.path.join(HERE, 'lang', have[k]), encoding='utf-8') as f:
            out.update(json.load(f))
    return out


class Screen:
    def __init__(self):
        if S.SDL_Init(0x20):
            raise SystemExit(S.SDL_GetError().decode())
        T.TTF_Init()
        self.win = S.SDL_CreateWindow(b'SparePad', 0, 0, W, H, 0x1001)
        self.r = S.SDL_CreateRenderer(self.win, -1, 0)
        if not self.r:
            raise SystemExit(S.SDL_GetError().decode())
        S.SDL_ShowCursor(0)
        self.fonts, self.cache, self.region = {}, {}, b' TC'
        self.fit_screen()

    def fit_screen(self):
        w, h = I(), I()
        S.SDL_GetRendererOutputSize(self.r, C.byref(w), C.byref(h))
        self.set_size(w.value or W, h.value or H)

    def set_size(self, w, h):
        """Everything is placed on a 720 x 720 page, or 720 x 480 when the screen is wider than high.
        The page is centred and drawn at the real resolution, so text stays sharp."""
        self.low = h / w < 0.95
        page = LOW if self.low else H
        self.k = min(w / W, h / page)
        self.ox, self.oy = (w - W * self.k) / 2, (h - page * self.k) / 2
        self.fonts.clear()
        self.cache.clear()

    def pick(self, square, wide):
        return wide if self.low else square

    def set_lang(self, lang):
        """The CJK font file holds several regional variants; take the one for this language."""
        lang = (lang or '').lower()
        self.region = b' JP' if lang.startswith('ja') else b' KR' if lang.startswith('ko') else \
            b' SC' if lang in ('zh-cn', 'zh-sg') else b' TC'
        self.fonts.clear()
        self.cache.clear()

    def font(self, bold, size):
        if (bold, size) not in self.fonts:
            path = next((p for p in (os.environ.get('SPAREPAD_FONT', ''), *FONTS[bold]) if os.path.exists(p)), None)
            if not path:
                raise SystemExit('no font found; set SPAREPAD_FONT')
            path, px = path.encode(), max(8, round(size * self.k))
            best = T.TTF_OpenFontIndex(path, px, 0)
            for i in range(1, T.TTF_FontFaces(best)):
                f = T.TTF_OpenFontIndex(path, px, i)
                name = T.TTF_FontFaceFamilyName(f) or b''
                if name.endswith(self.region) and b'Mono' not in name:
                    T.TTF_CloseFont(best)
                    best = f
                    break
                T.TTF_CloseFont(f)
            self.fonts[bold, size] = best
        return self.fonts[bold, size]

    def text(self, s, x, y, size, color=TEXT, bold=False, align='c', fit=680):
        """Draw one line; it is made smaller when it would be wider than `fit`."""
        key = (s, size, color, bold, fit)
        if key not in self.cache:
            while True:
                su = T.TTF_RenderUTF8_Blended(self.font(bold, size), (s or ' ').encode(),
                                              color[0] | color[1] << 8 | color[2] << 16 | 0xff000000)
                tex = S.SDL_CreateTextureFromSurface(self.r, su)
                S.SDL_FreeSurface(su)
                w, h = I(), I()
                S.SDL_QueryTexture(tex, None, None, C.byref(w), C.byref(h))
                if w.value <= fit * self.k or size <= 12:
                    break
                S.SDL_DestroyTexture(tex)
                size = max(12, min(size - 1, int(size * fit * self.k / w.value)))
            if len(self.cache) > 80:
                for t, _, _ in self.cache.values():
                    S.SDL_DestroyTexture(t)
                self.cache.clear()
            self.cache[key] = tex, w.value, h.value
        tex, w, h = self.cache[key]
        x = round(self.ox + x * self.k) - {'c': w // 2, 'l': 0, 'r': w}[align]
        S.SDL_RenderCopy(self.r, tex, None, (I * 4)(x, round(self.oy + y * self.k) - h // 2, w, h))
        return round(w / self.k)

    def dot(self, x, y, rad, c):
        x, y, rad = round(self.ox + x * self.k), round(self.oy + y * self.k), round(rad * self.k)
        G.filledCircleRGBA(self.r, x, y, rad, *c, 255)
        G.aacircleRGBA(self.r, x, y, rad, *c, 255)

    def box(self, x, y, w, h, rad, c):
        x, y, w, h, rad = self.ox + x * self.k, self.oy + y * self.k, w * self.k, h * self.k, round(rad * self.k)
        G.roundedBoxRGBA(self.r, round(x), round(y), round(x + w), round(y + h), rad, *c, 255)


ALONE = ('starting', 'error', 'missing')     # nobody else listens to the buttons in these states
LEAVE = 2.0


def any_profile():
    """The first profile that fits, for when the service is not there to choose one."""
    folder = os.path.join(HERE, 'devices')
    for f in sorted(os.listdir(folder)):
        try:
            p = padmap.load(os.path.join(folder, f))
            r = padmap.Reader(p)
            if r.open():
                r.close()
                return p
        except (OSError, ValueError):
            pass


class Words:
    """Texts of one language. {name} is filled in from `vars`; nothing about a handheld is written in them."""

    def __init__(self, lang):
        self.text, self.vars = load_text(lang), {}

    def __call__(self, key, /, **more):
        have = {**self.vars, **more}
        return re.sub(r'\{(\w+)\}', lambda m: str(have.get(m[1], m[0])), self.text.get(key, key))

    def update(self, st, waited):
        labels = (st.get('pad') or {}).get('labels', {})
        self.vars = {k: labels.get(k, k.upper() if len(k) < 3 else k.capitalize()) for k in padmap.BUTTONS}
        self.vars.update(name=st.get('name') or self.text['phone'], bt=st.get('bt', ''), title=self.text['title'],
                         battery=st.get('battery', ''), command=os.environ.get('SPAREPAD_INSTALL', 'install.sh'),
                         terminal=os.environ.get('SPAREPAD_TERMINAL', 'Terminal'))
        for k, v in st.get('sec', {}).items():
            self.vars['sec_' + k] = '%g' % v
        self.vars.setdefault('sec_leave', '%g' % LEAVE)
        self.vars['left'] = max(0, round(st.get('sec', {}).get('keep', 0) - waited))


def controller(sc, t, down, axes, sticks, top=226, layout='nintendo', only=None):
    """A drawing of the handheld: d-pad top left, ABXY top right, sticks below (if it has any).
    `only` leaves out buttons this handheld does not have; without a layout ABXY stay blank."""
    k = sc.pick(1, 0.7)

    def at(y):
        return top + (y - 226) * k

    def on(name):
        return BLUE if name in down else LINE
    sc.box(90, at(268), 540, 290 * k, 44 * k, PANEL)
    for name, x in (('l1', 120), ('l2', 214), ('r2', 424), ('r1', 518)):
        if only is None or name in only:
            sc.box(x, at(226), 82, 32 * k, 10 * k, on(name))
            sc.text(t('{%s}' % name), x + 41, at(242), sc.pick(18, 15), fit=74)
    for name, (dx, dy) in padmap.DPAD.items():
        sc.box(190 + (dx * 36 - 17) * k, at(350 + dy * 36 - 17), 34 * k, 34 * k, 7 * k, on(name))
    sc.box(190 - 17 * k, at(333), 34 * k, 34 * k, 3, LINE)
    names = {where: name for name, where in padmap.LAYOUTS.get(layout, {}).items()}
    for where, dx, dy in (('north', 0, -1), ('west', -1, 0), ('east', 1, 0), ('south', 0, 1)):
        name = names.get(where)
        x, y = 530 + dx * 42 * k, at(350 + dy * 42)
        sc.dot(x, y, 23 * k, on(name or where))
        if name and (only is None or name in only):
            sc.text(t('{%s}' % name), x, y, sc.pick(22, 17), bold=True, fit=40 * k)
    for x, name, a, b in ((190, 'l3', 0, 1), (530, 'r3', 2, 3)):
        if sticks > a:
            sc.dot(x, at(484), 46 * k, LINE)
            sc.dot(x, at(484), 43 * k, BG)
            sc.dot(x + axes[a] * 20 / 16 * k, at(484 + axes[b] * 20 / 16), 25 * k,
                   BLUE if name in down or abs(axes[a]) > 1 or abs(axes[b]) > 1 else DIM)
    for name, x in (('select', 292), ('start', 370)):
        sc.box(x, at(506), 64, 28 * k, 10 * k, on(name))
        sc.text(t('{%s}' % name), x + 32, at(520), sc.pick(16, 14), fit=58)


def choice(sc, y, t, yes, no):
    for x, s, k, c in ((230, 'a', yes, GREEN), (450, 'b', no, RED)):
        sc.dot(x - 34, y, sc.pick(28, 24), c)
        sc.text(t('{%s}' % s), x - 34, y, sc.pick(28, 24), BG, True, fit=48)
        sc.text(t(k), x + 8, y, sc.pick(28, 24), align='l', fit=150)


def menu(sc, st, t):
    y, step, high, size = sc.pick((140, 50, 48, 24), (82, 35, 34, 20))
    for i, (k, v) in enumerate(st['menu']['items']):
        if i == st['menu']['sel']:
            sc.box(50, y - high / 2, 620, high, 13, PICK)
        sc.text(t('menu_' + k), 78, y, size, align='l', fit=360 if v is not None else 560)
        if k in ('device', 'name'):
            sc.text(t('auto') if (k, v) == ('device', 'auto') else v, 642, y, size - 2, BLUE, align='r', fit=220)
        elif isinstance(v, bool):
            sc.box(580, y - high * 0.3, 60, high * 0.6, high * 0.3, GREEN if v else LINE)
            sc.dot(626 if v else 594, y, high * 0.21, TEXT)
        elif v is not None:
            sc.text(t('%s_%s' % (k, v)), 642, y, size - 2, BLUE, align='r', fit=220)
        y += step
    sc.text(t('menu_help_' + st['menu']['items'][st['menu']['sel']][0]), 360, sc.pick(600, 400), sc.pick(21, 18), TEXT)
    sc.text(t('menu_keys'), 360, sc.pick(644, 430), sc.pick(19, 16), DIM)
    sc.text('SparePad %s · %s · %s' % (st.get('version'), st.get('model') or '?', (st.get('pad') or {}).get('name', '-')),
            360, sc.pick(688, 460), sc.pick(16, 15), DIM)


def typing(sc, st, t):
    n = st['typing']
    sc.box(90, sc.pick(124, 62), 540, sc.pick(64, 48), 14, PANEL)
    sc.text(n['text'] + '_', 360, sc.pick(156, 86), sc.pick(32, 26), BLUE, True, fit=500)
    sc.text('%d / %d' % (len(n['text'].encode()), n['max']), 360, sc.pick(212, 126), sc.pick(18, 15), DIM)
    y0, step, high, size = sc.pick((276, 62, 54, 28), (166, 46, 42, 24))
    for r, row in enumerate(n['rows']):
        for c, ch in enumerate(row):
            x, y, here = 90 + c * 60, y0 + r * step, [r, c] == list(n['at'])
            if here:
                sc.box(x - 26, y - high / 2, 52, high, 12, BLUE)
            sc.text(ch, x, y, size, BG if here else TEXT, True)
    sc.text(t('name_keys'), 360, sc.pick(556, 362), sc.pick(21, 18))
    sc.text(t('name_keys2'), 360, sc.pick(594, 392), sc.pick(21, 18))
    sc.text(t('name_hint'), 360, sc.pick(654, 440), sc.pick(19, 16), DIM)


def draw(sc, st, t, down, axes, sticks):
    S.SDL_SetRenderDrawColor(sc.r, *BG, 255)
    S.SDL_RenderClear(sc.r)
    at = sc.pick
    state, pad = st.get('state', 'starting'), st.get('pad') or {}
    only = set(pad.get('buttons', padmap.BUTTONS))
    look = dict(layout=pad.get('layout', 'nintendo'), only=only)
    sc.text(t({'menu': 'menu_title', 'name': 'menu_name', 'wizard': 'wizard_title'}.get(state, 'title')),
            360, at(64, 32), at(40, 30), bold=True, fit=440)
    if 'battery' in st:
        sc.text('%d%%' % st['battery'], 690, at(64, 32), at(20, 17), RED if st['battery'] <= 15 else DIM, align='r')
    if state == 'confirm':
        sc.text(t('confirm'), 360, at(250, 160), at(32, 28), AMBER, True)
        choice(sc, at(370, 250), t, 'accept', 'refuse')
        sc.text(t('confirm_hint'), 360, at(480, 340), at(22, 19), DIM)
    elif state == 'try':
        sc.text(t('try'), 360, at(134, 76), at(28, 24), AMBER, True)
        controller(sc, t, down, axes, sticks, at(206, 108), **look)
        choice(sc, at(610, 384), t, 'keep', 'revert')
        sc.text(t('try_hint'), 360, at(674, 440), at(19, 17), DIM)
    elif state == 'menu':
        menu(sc, st, t)
    elif state == 'name':
        typing(sc, st, t)
    elif state == 'wizard':
        w = st['wizard']
        step = w['step']
        controller(sc, t, {step}, [16 * (step == a) for a in padmap.AXES], 4, at(206, 140), w['layout'])
        sc.text('%d / %d' % (w['n'], w['of']), 360, at(118, 70), at(20, 16), DIM)
        sc.text(t('step_' + step) if 'step_' + step in t.text else t('step', key=t('{%s}' % step)),
                360, at(160, 104), at(32, 26), AMBER, True)
        sc.text(t('step_skip' if w['n'] > 5 else 'step_hint'), 360, at(612, 414), at(22, 19))
    else:
        color = {'connected': GREEN, 'waiting': AMBER, 'leaving': AMBER, 'error': RED, 'missing': RED}.get(state, DIM)
        w = sc.text(t(state), 372, at(134, 74), at(28, 24), bold=True, fit=620)
        sc.dot(372 - w // 2 - 22, at(135, 75), at(8, 7), color)
        hint = 'connected_' + st.get('screen', 'dim') if state == 'connected' else state + '_hint'
        if t.text.get(hint) and not (state == 'leaving' and not st.get('name')):
            sc.text(t(hint), 360, at(182, 106), at(20, 17), DIM)
        if state == 'missing':
            sc.text(t('{command}'), 360, at(300, 200), at(26, 24), AMBER)
            sc.text(t('missing_then'), 360, at(360, 250), at(20, 17), DIM)
            sc.text(t('exit'), 360, at(652, 430), at(20, 17))
        else:
            controller(sc, t, down, axes, sticks, at(226, 130), **look)
            if state in ALONE:
                sc.text(t('exit'), 360, at(622, 410), at(20, 17))
            else:
                sc.text(t('swap_on' if st.get('swap') else 'swap_off'), 360, at(586, 382), at(19, 16),
                        BLUE if st.get('swap') else DIM)
                sc.text(t('keys'), 360, at(622, 409), at(20, 17))
                sc.text(t('keys2'), 360, at(652, 434), at(20, 17))
                sc.text(t('no_power'), 360, at(688, 461), at(17, 15), DIM)
    if st.get('toast'):
        y = at(370, 240)
        sc.box(110, y - 34, 500, 68, 20, BLUE)
        sc.text(t(st['toast']), 360, y, 26, BG, True, fit=470)
    S.SDL_RenderPresent(sc.r)


def main():
    path = os.path.join(HERE, 'status.json')
    try:
        os.remove(path)     # never show what was left from last time
    except OSError:
        pass
    sc, ev = Screen(), (C.c_uint8 * 128)()
    st, stamp, last, start = {}, None, None, S.SDL_GetTicks()
    lang, t, reader, since, held = None, None, None, start, None
    while True:
        while S.SDL_PollEvent(ev):
            kind = C.cast(ev, C.POINTER(C.c_uint32))[0]
            if kind == 0x100:
                return
            if kind == 0x200:           # shown again, or a new size
                sc.fit_screen()
                last = None
        try:
            now = os.stat(path).st_mtime_ns
            if now != stamp:
                with open(path, encoding='utf-8') as f:
                    new = json.load(f)
                if new.get('pad') != st.get('pad') and reader:
                    reader.close()
                    reader = None
                if new.get('state') != st.get('state'):
                    since = S.SDL_GetTicks()
                st, stamp = new, now
        except (OSError, ValueError):
            if not st and S.SDL_GetTicks() - start > 12000:
                st = {'state': 'missing', 'pad': any_profile()}
        want_lang = st.get('lang') or os.environ.get('SPAREPAD_LANG') or os.environ.get('LANG', 'en')
        if want_lang != lang:
            lang, t = want_lang, Words(want_lang)
            sc.set_lang(lang)
        if st.get('dim'):               # nobody is looking: no drawing, no input, few wake-ups
            if reader:
                reader.close()
                reader = None
            last = None
            S.SDL_Delay(400)
            continue
        if not reader and st.get('pad'):
            reader = padmap.Reader(st['pad'])
        if reader and reader.open():
            ready = select.select(reader.fds(), [], [], 0.05)[0]
            try:
                reader.read(ready)
            except OSError:
                reader.close()
        else:
            S.SDL_Delay(100)
        down = frozenset(reader.down) if reader else frozenset()
        axes = tuple(round(reader.axes[a] * 16) for a in padmap.AXES) if reader else (0,) * 4
        sticks = len(reader.sticks) if reader else 4
        if st.get('state') in ALONE and {'select', 'start'} <= down:
            held = held or S.SDL_GetTicks()
            if S.SDL_GetTicks() - held > LEAVE * 1000:
                return
        else:
            held = None
        t.update(st, (S.SDL_GetTicks() - since) / 1000)
        want = json.dumps(st, sort_keys=True), down, axes, sticks, lang, st.get('state') == 'try' and t.vars['left']
        if want != last:
            draw(sc, st, t, down, axes, sticks)
            last = want
            S.SDL_Delay(15)


if __name__ == '__main__':
    main()
