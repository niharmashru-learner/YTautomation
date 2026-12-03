"""Brain Challenge v3 production engine: approved 'cinematic motion' design.
English voice + English subtitles, no schedule labels, puzzle-specific animated stages.
Usage: python3 -m engine.v3 --id BC-002 [--frames]"""
import os, sys, re, json, math, argparse, subprocess, shutil, time, datetime as dt
from PIL import Image, ImageDraw
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..')); sys.path.insert(0, ROOT); sys.path.insert(0, os.path.join(ROOT, 'content'))
from engine import audio, qc as QC
from engine import v2_speed as V
from engine.render import F, tw, ease, ease_io, encode_scene, W, H, FPS
from scripts import SCRIPTS, CTA

IV, OR, CB, YE, GR, BG2, CARD, BG1 = V.IV, V.OR, V.CB, V.YE, V.GR, V.BG2, V.CARD, V.BG1
lerp, seg, chip, fade = V.lerp, V.seg, V.chip, V.fade
VOICE, LANG = os.environ.get('BC_EN_VOICE', 'af_heart'), 'en-us'
SPEED = float(os.environ.get('BC_EN_SPEED', '1.05'))


# ======================= script & timeline =======================
NUMW = {w: i for i, w in enumerate('zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen'.split())}
TENS = {w: 10 * i for i, w in enumerate('_ _ twenty thirty forty fifty sixty seventy eighty ninety'.split()) if w != '_'}


def digits(text):
    """Spoken English -> subtitle English: number words to digits, units abbreviated."""
    toks = re.findall(r"[A-Za-z]+(?:-[A-Za-z]+)*|\d+|[^\sA-Za-z\d]+|\s+", text); out = []; i = 0
    def num_at(j):
        val = None; k = j; cur = 0; seen = False
        while k < len(toks):
            w = toks[k].lower()
            if toks[k].isspace() or w == 'and' and seen: k += 1; continue
            parts = w.split('-')
            if all(p in NUMW or p in TENS for p in parts):
                for p in parts: cur += NUMW.get(p, TENS.get(p, 0))
                seen = True; k += 1; continue
            if w == 'hundred' and seen: cur *= 100; k += 1; continue
            if w == 'a' and k + 2 < len(toks) and toks[k + 2].lower() == 'hundred': cur = 1; seen = True; k += 1; continue
            break
        while k > j and (toks[k - 1].isspace() or toks[k - 1].lower() == 'and'): k -= 1
        return (cur, k) if seen else (None, j)
    while i < len(toks):
        v, k = num_at(i)
        if v is not None and not (v == 1 and toks[i].lower() == 'one' and not re.match(r'\s*(kilo|percent|metre|hour|gram|minute)', ''.join(toks[k:k + 2]).lower())):
            out.append(str(v)); i = k; continue
        out.append(toks[i]); i += 1
    s = ''.join(out)
    for a, b in ((r'kilometres per hour', 'km/h'), (r'kilometres', 'km'), (r'kilograms?', 'kg'), (r' percent', '%'),
                 (r'centimetres', 'cm'), (r'metres', 'm')):
        s = re.sub(a, b, s)
    return s


def highlight(s):
    return re.sub(r'(?<![{\w])(\d[\d,.]*\s?(?:%|km/h|km|kg|cm|m\b|h\b|°)?)', r'{\1}', s)


def sentences(t):
    return [x.strip() for x in re.split(r'(?<=[.?!])\s+(?=[A-Z0-9"])', t) if x.strip()]


def auto_script(q):
    pair = lambda s: (s, highlight(digits(s)))
    letter = q['answer_key']
    return {'hook': [pair(s) for s in sentences(q['hook'])],
            'q': [pair(s) for s in sentences(q['narration']['question'])],
            'prompt': [("Five seconds. Think!", "{5 seconds}. Think!")],
            'reveal': [(f"The answer is {letter}!", f"The answer is {{{letter}}}!")],
            'e': [pair(s) for s in sentences(q['narration']['explanation'])]}


def build_timeline(script, cache, cd_len=5.0, hold=0.0, speed=SPEED):
    T, voice, cues, sfx = {}, [], [], []
    def say(key, t, gap=0.14):
        st = []
        for sp, sub in script[key]:
            a = audio.speak(sp, cache, voice=VOICE, lang=LANG, speed=speed); d = len(a) / audio.SR
            voice.append((t, a)); st.append((t, t + d)); cues.extend(V.chunk(sub, t, d)); t += d + gap
        T[key] = st; return t - gap
    t = say('hook', 0.35); sfx += [(0.0, audio.sfx_whoosh(0.6), 1.0), (0.42, audio.sfx_thump(), 0.9)]
    T['hook_end'] = t + 0.25; sfx.append((T['hook_end'] - 0.15, audio.sfx_whoosh(0.4), 0.6))
    t = say('q', T['hook_end'] + 0.5); T['q_end'] = t + 0.35
    for i in range(4): sfx.append((T['q_end'] + 0.05 + i * 0.15, audio.sfx_pop(), 0.6))
    t = say('prompt', T['q_end'] + 0.75); T['cd0'] = t + 0.15; T['cd_len'] = cd_len
    for k in range(int(cd_len)): sfx.append((T['cd0'] + k, audio.sfx_tick(), 1.0))
    T['r0'] = T['cd0'] + cd_len; sfx.append((T['r0'], audio.sfx_chime(), 0.9))
    t = say('reveal', T['r0'] + 0.3); T['e0'] = t + 0.45; sfx.append((T['e0'] - 0.2, audio.sfx_whoosh(0.4), 0.5))
    t = say('e', T['e0'] + 0.35); T['c0'] = t + 0.6 + hold; sfx.append((T['c0'] - 0.2, audio.sfx_whoosh(0.4), 0.5))
    t = say('cta', T['c0'] + 0.3); T['end'] = t + 0.8
    return T, voice, cues, sfx


# ======================= shared visual pieces =======================
def answer_num(q):
    t = q['answer_text']
    m = re.search(r'(\d+(?:\.\d+)?)\s*(°|%|km/h|kg|cm|mm|min|m\b|h\b)?', t)
    if not m or re.search(r'[A-Za-z]{4,}', re.sub(r'about|km/h|min', '', t, flags=re.I)): return (None, None)
    return float(m.group(1)), ((m.group(2) or '') if m.group(2) != '°' else '°')


def option_cards(im, t, q, t_in, state=None, k=0.0, top=1030):
    opts = q['options']; ans = 'ABCD'.index(q['answer_key'])
    grid = max(len(o['text']) for o in opts) <= 10
    for i, o in enumerate(opts):
        if grid:
            cw, ch = 435, 225; r, c = divmod(i, 2); x, y = 90 + c * (cw + 30), top + r * (ch + 28)
        else:
            cw, ch = 900, 118; c = i % 2; x, y = 90, top + i * (ch + 16)
        e = ease(seg(t, t_in + i * 0.15, t_in + i * 0.15 + 0.45))
        if e <= 0: continue
        x += (1 - e) * (-260 if c == 0 else 260)
        fill, bord, chipc, dim = CARD, (70, 72, 84), (OR if c == 0 else CB), 1.0
        if state == 'reveal':
            if i == ans: fill = tuple(int(lerp(CARD[j], OR[j], k)) for j in range(3)); bord = OR; chipc = BG2
            else: dim = 1 - 0.7 * k
        sc = 1 + (0.06 * math.sin(math.pi * min(1, k * 1.4)) if state == 'reveal' and i == ans else 0)
        lay = Image.new('RGBA', (cw + 20, ch + 20), (0, 0, 0, 0)); dl = ImageDraw.Draw(lay)
        dl.rounded_rectangle([10, 10, cw + 9, ch + 9], 26 if grid else 22, fill=fill, outline=bord, width=3)
        if grid:
            dl.rounded_rectangle([30, 30, 100, 100], 16, fill=chipc); dl.text((65, 65), o['key'], font=F('black', 48), fill=IV, anchor='mm')
            f = F('black', 80)
            while tw(o['text'], f) > cw - 50: f = F('black', f.size - 4)
            dl.text((cw / 2 + 10, 152), o['text'], font=f, fill=IV, anchor='mm')
        else:
            dl.rounded_rectangle([26, 26, ch - 6, ch - 6], 16, fill=chipc); dl.text(((ch + 20) / 2, (ch + 20) / 2), o['key'], font=F('black', 46), fill=IV, anchor='mm')
            f = F('black', 50)
            while tw(o['text'], f) > cw - ch - 40 and f.size > 30: f = F('black', f.size - 2)
            dl.text((ch + 20, (ch + 20) / 2), o['text'], font=f, fill=IV, anchor='lm')
        if sc != 1: lay = lay.resize((int(lay.width * sc), int(lay.height * sc)), Image.BICUBIC)
        if dim < 1: lay.putalpha(lay.getchannel('A').point(lambda v: int(v * dim)))
        im.alpha_composite(lay, (int(x - 10 - (lay.width - cw - 20) / 2), int(y - 10 - (lay.height - ch - 20) / 2)))


def countup(d, t, t0, q, cy=690, size=400):
    v, unit = answer_num(q)
    if v is None:
        f, L, lh = fit(q['answer_text'], 900, size, 150, 70)
        e = ease(seg(t, t0 + 0.1, t0 + 0.5)); y0 = cy - len(L) * lh / 2
        for i, l in enumerate(L): d.text((W / 2, y0 + i * lh + lh / 2 + (1 - e) * 30), l, font=f, fill=YE, anchor='mm')
        return
    k = ease(seg(t, t0 + 0.1, t0 + 0.9)); cur = v * k
    s = (f"{cur:.1f}" if v != int(v) else str(int(round(cur)))) + ('°' if unit == '°' else '')
    if 'about' in q['answer_text'].lower(): s = '≈' + s
    d.text((W / 2, cy), s, font=F('black', size), fill=YE, anchor='mm')
    if unit and unit != '°': d.text((W / 2, cy + size * 0.54), unit, font=F('black', 84), fill=IV, anchor='mm')
    b = seg(t, t0 + 0.85, t0 + 1.45)
    if 0 < b < 1:
        for i in range(12):
            a = i * math.pi / 6 + math.pi / 12; r0 = size * 0.68 + 110 * ease(b); r1 = r0 + 80 * (1 - b)
            d.line([(W / 2 + r0 * math.cos(a), cy + 50 + r0 * .85 * math.sin(a)), (W / 2 + r1 * math.cos(a), cy + 50 + r1 * .85 * math.sin(a))], fill=YE, width=10)


def kinetic(d, t, t0, lines, f, x, y, lh, col=IV, rate=0.09):
    """Words slide up in sequence; {x} words in yellow."""
    i = 0; inside = False
    for li, line in enumerate(lines):
        cx = x
        for w in line.split(' '):
            hi = inside or '{' in w
            inside = (inside or '{' in w) and '}' not in w
            w2 = w.replace('{', '').replace('}', '')
            e = ease(seg(t, t0 + i * rate, t0 + i * rate + 0.35))
            if e > 0:
                c = YE if hi else col
                cc = tuple(int(lerp(BG1[j], c[j], e)) for j in range(3))
                d.text((cx, y + li * lh + (1 - e) * 26), w2, font=f, fill=cc)
            cx += tw(w2 + ' ', f); i += 1


def wrap_words(text, f, maxw):
    lines, cur = [], ''
    for w in text.split(' '):
        tst = (cur + ' ' + w).strip()
        if tw(tst.replace('{', '').replace('}', ''), f) <= maxw or not cur: cur = tst
        else: lines.append(cur); cur = w
    return lines + [cur]


def fit(text, maxw, maxh, smax, smin, name='black', lh=1.12):
    for s in range(smax, smin - 1, -4):
        f = F(name, s); L = wrap_words(text, f, maxw)
        if len(L) * s * lh <= maxh: return f, L, int(s * lh)
    f = F(name, smin); return f, wrap_words(text, f, maxw), int(smin * lh)


# ======================= stages =======================
class Stage:
    """Default typography-led stage (used when a puzzle has no custom animation yet)."""
    ring_cy, ring_r, reveal_cy, reveal_size = 735, 215, 690, 400

    def __init__(self, q, T, script):
        self.q, self.T, self.S = q, T, script
        self.qtext = highlight(re.sub(r'\s*\n\s*', ' ', q['question']))

    def hook(self, im, d, t):
        T = self.T; text = ' '.join(s for _, s in self.S['hook'])
        f, L, lh = fit(text, 900, 900, 130, 72)
        y0 = 930 - len(L) * lh / 2
        a = t * 30
        d.arc([W / 2 - 430, y0 - 160, W / 2 + 430, y0 + len(L) * lh + 160], a, a + 70, fill=OR, width=8)
        kinetic(d, t, 0.15, L, f, 90, y0, lh, rate=0.11)
        fade(im, seg(t, T['hook_end'] - 0.25, T['hook_end']) * 0.85)

    def puzzle(self, im, d, t):
        f, L, lh = fit(self.qtext, 900, 1100, 92, 52)
        kinetic(d, t, self.T['q'][0][0], L, f, 90, 280, lh, rate=max(0.05, (self.T['q'][-1][1] - self.T['q'][0][0]) * 0.8 / max(1, len(self.qtext.split()))))

    def options_header(self, im, d, t):
        f, L, lh = fit(self.qtext, 900, 280, 64, 36, 'xbold')
        for i, l in enumerate(L): V.rich_line(d, W / 2, 250 + i * lh, l, f)

    def options_mid(self, im, d, t, a): pass

    def reveal_header(self, im, d, t): self.options_header(im, d, t)

    def explain(self, im, d, t):
        q = self.q; E = self.T['e']
        chip(d, 90 + 30 + tw(f"ANSWER  {q['answer_text']}", F('black', 50)) / 2, 255, f"ANSWER  {q['answer_text']}", OR, F('black', 50), IV, 44)
        y = 360
        for i, (sp, sub) in enumerate(self.S['e']):
            f, L, lh = fit(sub, 900, 300, 76, 50, 'xbold')
            kinetic(d, t, E[i][0], L, f, 90, y, lh, rate=0.06); y += len(L) * lh + 40

    def cam(self, t):
        T = self.T
        if t < T['hook_end']: return 1.0 + 0.04 * (1 - ease(seg(t, 0.3, 1.0)))
        if t < T['q_end']: return 1.0 + 0.03 * ease_io(seg(t, T['q'][-1][0] - 0.3, T['q_end']))
        if T['r0'] <= t < T['e0']: return 1.0 + 0.03 * math.sin(math.pi * seg(t, T['r0'], T['r0'] + 0.6))
        return 1.0

    def hero(self, im, d, y): pass


class SpeedStage(Stage):
    def hook(self, im, d, t): V.hook(im, d, t, self.T)
    def puzzle(self, im, d, t): V.puzzle(im, d, t, self.T)
    def options_header(self, im, d, t):
        f = F('black', 92); d.text((90, 260), 'Average speed', font=f, fill=IV); d.text((90 + tw('Average speed ', f), 260), '= ?', font=f, fill=YE)
        f2 = F('xbold', 62); x = 90
        for s_, c_ in (('Go ', GR), ('30 km/h', OR), ('   Back ', GR), ('60 km/h', CB)):
            d.text((x, 390), s_, font=f2, fill=c_); x += tw(s_, f2)
    def options_mid(self, im, d, t, a):
        lay = Image.new('RGBA', (W, H), (0, 0, 0, 0)); dl = ImageDraw.Draw(lay)
        V.road(dl, 800, 1.0, k=1.15); V.car(dl, V.RX0 + 60, 792, CB, -1, 1.15)
        if a < 1: lay.putalpha(lay.getchannel('A').point(lambda v: int(v * a)))
        im.alpha_composite(lay)
    def reveal_header(self, im, d, t):
        f = F('black', 92); d.text((90, 260), 'Average speed', font=f, fill=IV); d.text((90 + tw('Average speed ', f), 260), '=', font=f, fill=YE)
    def explain(self, im, d, t): V.explain(im, d, t, self.T)
    def cam(self, t): return V.cam_zoom(t, self.T)
    def hero(self, im, d, y):
        V.road(d, y + 330, 1.0, k=1.5); V.car(d, V.RX0 + 300, y + 320, OR, 1, 1.6); V.speed_lines(d, V.RX0 + 300, y + 320, 1, 4, 150)


class SequenceStage(Stage):
    """Number tiles that flip in as they are spoken; gaps + second-level pattern animate in the explanation."""
    ring_cy, ring_r, reveal_cy, reveal_size = 800, 185, 820, 330
    ratio = 1.25

    def __init__(self, q, T, script):
        super().__init__(q, T, script)
        line = q['question'].split('\n')[-1]
        self.nums = re.findall(r'\d+|\?', line)
        self.vals = [int(x) for x in self.nums if x != '?']
        self.ans = int(re.sub(r'\D', '', q['answer_text']))
        self.gaps = [b - a for a, b in zip(self.vals, self.vals[1:])] + [self.ans - self.vals[-1]]

    def tiles(self, d, t, y, tw_=None, appear=None, answer=False, flip=1.0, hl=None):
        n = len(self.nums); gap = 14; w = tw_ or (900 - gap * (n - 1)) / n; h = w * self.ratio
        x0 = 90 + (900 - (n * w + gap * (n - 1))) / 2; pos = []
        for i, v in enumerate(self.nums):
            k = 1.0 if appear is None else appear[i]
            if k <= 0: pos.append(None); continue
            x = x0 + i * (w + gap); hh = h * ease(k); yy = y + (h - hh) / 2
            last = v == '?'
            if last and answer:
                sy = abs(math.cos(math.pi * flip)) if flip < 1 else 1
                hh2 = hh * max(0.05, sy); yy = y + (h - hh2) / 2
                showans = flip >= 0.5
                d.rounded_rectangle([x, yy, x + w, yy + hh2], 18, fill=OR if showans else IV)
                if showans and sy > 0.3:
                    s = str(self.ans); f = F('black', int(w * (0.5 if len(s) <= 2 else 0.38)))
                    d.text((x + w / 2, y + h / 2), s, font=f, fill=IV, anchor='mm')
            else:
                fill = IV if last else (CARD if not (hl and i in hl) else (60, 62, 72))
                d.rounded_rectangle([x, yy, x + w, yy + hh], 18, fill=fill, outline=(84, 86, 98) if not last else IV, width=3)
                if hh > h * 0.4:
                    f = F('black', int(w * (0.5 if len(v) <= 2 else 0.38)))
                    d.text((x + w / 2, y + h / 2), v, font=f, fill=OR if last else IV, anchor='mm')
            pos.append((x, y, w, h))
        return pos

    def hook(self, im, d, t):
        T = self.T
        appear = [seg(t, 0.05 + i * 0.09, 0.3 + i * 0.09) for i in range(len(self.nums))]
        self.ratio = 1.7
        self.tiles(d, t, 860, appear=appear); self.ratio = 1.25
        if t > 0.9:
            x0 = 90 + 900 - (900 - 14 * (len(self.nums) - 1)) / len(self.nums); p = 4 + 4 * abs(math.sin(t * 6))
            d.rounded_rectangle([x0 - 10, 850, 990 + 10, 860 + 1.7 * (900 - 14 * (len(self.nums) - 1)) / len(self.nums) + 10], 24, outline=YE, width=int(p))
        text = ' '.join(s for _, s in self.S['hook']); f, L, lh = fit(text, 900, 360, 110, 70)
        kinetic(d, t, 0.5, L, f, 90, 360, lh, rate=0.1)
        fade(im, seg(t, T['hook_end'] - 0.25, T['hook_end']) * 0.85)

    def puzzle(self, im, d, t):
        T = self.T; s2 = T['q'][1]
        f = F('black', 110); kinetic(d, t, T['q'][0][0], ['What comes', '{next?}'], f, 90, 270, 124, rate=0.12)
        n = len(self.nums); per = (s2[1] - s2[0]) / max(1, n - 1)
        appear = [seg(t, s2[0] + i * per - 0.05, s2[0] + i * per + 0.25) for i in range(n - 1)] + [seg(t, s2[1] - 0.1, s2[1] + 0.3)]
        self.ratio = 1.7; self.tiles(d, t, 820, appear=appear)
        # thinking cue: question-mark tile pulses after it lands
        if t > s2[1] + 0.3:
            pos = self.tiles(d, t, 820, appear=[1] * n)[-1]; x, y, w, h = pos; p = 4 + 3 * abs(math.sin(t * 5))
            d.rounded_rectangle([x - 8, y - 8, x + w + 8, y + h + 8], 24, outline=YE, width=int(p))
        self.ratio = 1.25

    def options_header(self, im, d, t):
        d.text((90, 250), 'What comes next?', font=F('black', 84), fill=IV)
        self.tiles(d, t, 390)

    def reveal_header(self, im, d, t):
        d.text((90, 250), 'What comes next?', font=F('black', 84), fill=IV)
        self.tiles(d, t, 390, answer=True, flip=seg(t, self.T['r0'], self.T['r0'] + 0.5))

    def explain(self, im, d, t):
        T = self.T; E = T['e']; q = self.q
        chip(d, 90 + 30 + tw(f"ANSWER  {self.ans}", F('black', 50)) / 2, 255, f"ANSWER  {self.ans}", OR, F('black', 50), IV, 44)
        pos = self.tiles(d, t, 360, answer=True, flip=1)
        # gaps appear one by one while they're read out (sentence 2); last gap waits for sentence 4
        s2 = E[1]; per = (s2[1] - s2[0]) / max(1, len(self.gaps) - 1)
        for i, g in enumerate(self.gaps):
            last = i == len(self.gaps) - 1
            a = ease(seg(t, (E[3][0] if last else s2[0] + i * per - 0.1), (E[3][0] + 0.4 if last else s2[0] + i * per + 0.25)))
            if a <= 0 or t < E[0][0]: continue
            x1, y1, w1, h1 = pos[i]; x2 = pos[i + 1][0]
            cx = (x1 + w1 + x2) / 2; top = y1 + h1 + 20
            d.arc([x1 + w1 / 2, top - 50, x2 + w1 / 2, top + 70], 15, 165, fill=OR if not last else YE, width=6)
            d.text((cx, top + 110 + (1 - a) * 20), f'+{g}', font=F('black', 50), fill=OR if not last else YE, anchor='mm')
        # second level: squares, appear on 'perfect squares'
        s3 = E[2]
        if t >= s3[0]:
            for i, g in enumerate(self.gaps):
                last = i == len(self.gaps) - 1
                a = ease(seg(t, (E[3][0] + 0.3 if last else s3[0] + i * 0.12), (E[3][0] + 0.7 if last else s3[0] + i * 0.12 + 0.35)))
                if a <= 0: continue
                r = round(math.sqrt(g)); x1, y1, w1, h1 = pos[i]; x2 = pos[i + 1][0]; cx = (x1 + w1 + x2) / 2
                yy = y1 + h1 + 200
                d.rounded_rectangle([cx - 56, yy, cx + 56, yy + 100 * a], 18, fill=YE)
                if a > 0.6: d.text((cx, yy + 50), f'{r}²', font=F('black', 54), fill=BG2, anchor='mm')
        # final equation
        s4 = E[3]
        if t >= s4[0] + 0.6:
            g = ease(seg(t, s4[0] + 0.6, s4[0] + 1.2)); f = F('black', 120)
            line = f"{self.vals[-1]} + {self.gaps[-1]} = "
            d.text((90, 1080 + (1 - g) * 40), line, font=f, fill=IV)
            v = int(round(self.ans * g)) if g < 1 else self.ans
            d.text((90 + tw(line, f), 1080 + (1 - g) * 40), str(v), font=f, fill=YE)
            d.text((90, 1240), 'Gaps are 1², 2², 3², 4², 5², 6²', font=F('xbold', 50), fill=GR)

    def hero(self, im, d, y):
        self.ratio = 1.7; self.tiles(d, 0, y + 60); self.ratio = 1.25


class PotatoStage(Stage):
    """Tank whose height = weight. The 1 kg solid layer never changes; water drains; weight halves."""
    ring_cy, ring_r, reveal_cy, reveal_size = 760, 200, 700, 380
    TX, TW_ = 100, 330

    def tank(self, d, base_y, total_kg, water_pct_label, solid_label=True, scale_px=7.0, pulse=0.0):
        hpx = total_kg * scale_px; solid = 56
        x0, x1 = self.TX, self.TX + self.TW_
        d.rounded_rectangle([x0 - 8, base_y - hpx - 8, x1 + 8, base_y + 8], 26, outline=(84, 86, 98), width=4)
        d.rectangle([x0, base_y - hpx, x1, base_y - solid], fill=(56, 96, 210))
        for k in range(1, 5):   # gentle water lines
            yy = base_y - hpx + k * (hpx - solid) / 5
            if yy < base_y - solid: d.line([(x0 + 20, yy), (x1 - 20, yy)], fill=(84, 128, 240), width=3)
        d.rectangle([x0, base_y - solid, x1, base_y], fill=OR)
        if pulse > 0: d.rounded_rectangle([x0 - 16, base_y - solid - 10, x1 + 16, base_y + 10], 14, outline=YE, width=int(3 + 4 * pulse))
        d.text(((x0 + x1) / 2, base_y - hpx + 50), water_pct_label, font=F('black', 46), fill=IV, anchor='mm')
        if solid_label: d.text(((x0 + x1) / 2, base_y - solid / 2), '1 kg solid', font=F('black', 40), fill=BG2, anchor='mm')

    def readout(self, d, x, y, kg, blink=False, t=0):
        d.rounded_rectangle([x, y, x + 400, y + 150], 26, fill=CARD, outline=(84, 86, 98), width=3)
        s = '? kg' if blink else f'{int(round(kg))} kg'
        col = YE if blink and int(t * 3) % 2 == 0 else IV
        d.text((x + 200, y + 75), s, font=F('black', 96), fill=col, anchor='mm')

    def pile(self, d, x, y, n=9, a=1.0):
        pts = [(0, 0), (90, 6), (180, 0), (45, -60), (135, -56), (90, -112), (-30, -30), (210, -36), (180, -90)]
        for i, (px, py) in enumerate(pts[:n]):
            k = ease(seg(a, i * 0.07, i * 0.07 + 0.4))
            if k <= 0: continue
            cx, cy = x + px, y + py - (1 - k) * 120
            d.ellipse([cx - 56, cy - 40, cx + 56, cy + 40], fill=(176, 124, 72), outline=(120, 82, 46), width=4)
            d.ellipse([cx - 20, cy - 12, cx - 10, cy - 4], fill=(120, 82, 46))

    def hook(self, im, d, t):
        T = self.T; f = F('black', 300)
        a = ease(seg(t, 0.1, 0.45)); b = ease(seg(t, 0.9, 1.3))
        d.text((W / 2, 640), '99%', font=f, fill=CB, anchor='mm') if b < 0.5 else None
        if b >= 0.5: d.text((W / 2, 640), '98%', font=f, fill=CB, anchor='mm')
        d.text((W / 2, 830), 'WATER', font=F('black', 70), fill=GR, anchor='mm')
        if a > 0:
            d.text((W / 2, 1080), 'WEIGHT = ?', font=F('black', int(130 * lerp(1.4, 1, a))), fill=YE, anchor='mm')
        if 0 < b < 1:
            d.line([(W / 2 - 240, 500), (W / 2 + 240, 780)], fill=OR, width=int(10 * (1 - abs(b - .5) * 2)) + 1)
        self.pile(d, W / 2 - 90, 1380, a=seg(t, 0.2, 1.2))
        fade(im, seg(t, T['hook_end'] - 0.25, T['hook_end']) * 0.85)

    def puzzle(self, im, d, t):
        T = self.T; Q = T['q']; f = F('black', 92)
        kinetic(d, t, Q[0][0], ['{100 kg} of potatoes'], f, 90, 260, 110, rate=0.1)
        if t >= Q[1][0]: kinetic(d, t, Q[1][0], ['{99%} water'], f, 90, 380, 110, rate=0.1)
        if t >= Q[2][0]:
            kinetic(d, t, Q[2][0], ['Dry to {98%} water'], f, 90, 500, 110, rate=0.1)
        # pile on a scale with readout
        k = seg(t, Q[0][0], Q[0][0] + 1.2)
        self.pile(d, 170, 1020, a=k)
        d.rounded_rectangle([110, 1070, 470, 1100], 12, fill=(70, 72, 84)); d.rectangle([270, 1100, 310, 1180], fill=(70, 72, 84))
        d.rounded_rectangle([140, 1180, 440, 1210], 12, fill=(70, 72, 84))
        blink = t >= Q[3][0]
        self.readout(d, 90 + 30, 1240, 100 * ease(k), blink, t)
        # composition tank on the right
        a = ease(seg(t, Q[1][0], Q[1][0] + 0.6))
        if a > 0:
            base = 1380; hpx = 640 * a; x0, x1 = 600, 800
            d.rounded_rectangle([x0 - 8, base - hpx - 8, x1 + 8, base + 8], 22, outline=(84, 86, 98), width=4)
            if hpx > 40: d.rectangle([x0, base - hpx, x1, base - 40], fill=(56, 96, 210))
            d.rectangle([x0, base - min(40, hpx), x1, base], fill=OR)
            lab = '98%' if t >= Q[2][0] + 0.8 else '99%'
            d.text((x0 + 100, base - hpx - 70), lab, font=F('black', 64), fill=CB, anchor='mm')
            d.text((x1 + 20, base - 20), '1%' if lab == '99%' else '2%', font=F('black', 44), fill=OR, anchor='lm')

    def options_header(self, im, d, t):
        d.text((90, 250), 'New weight = ?', font=F('black', 92), fill=IV)
        f2 = F('xbold', 60); x = 90
        for s_, c_ in (('100 kg  ', IV), ('99%', CB), (' → ', GR), ('98%', CB), (' water', GR)):
            d.text((x, 380), s_, font=f2, fill=c_); x += tw(s_, f2)
    reveal_header = options_header

    def explain(self, im, d, t):
        T = self.T; E = T['e']
        chip(d, 90 + 175, 255, 'ANSWER  50 kg', OR, F('black', 50), IV, 44)
        base = 1430
        drain = ease_io(seg(t, E[1][0] + 0.3, E[1][1] - 0.2))
        kg = lerp(100, 50, drain)
        lab = f"{lerp(99, 98, drain):.0f}% water" if drain < 1 else '98% water'
        pulse = abs(math.sin((t - E[0][0]) * 5)) if E[0][0] <= t < E[1][0] + 0.5 else 0
        self.tank(d, base, kg, lab, True, 7.6, pulse)
        # right column: live weight
        X = 500
        d.text((X, 350), 'WEIGHT', font=F('tbold', 44), fill=GR)
        d.text((X, 400), f'{int(round(kg))} kg', font=F('black', 150), fill=YE if drain >= 1 else IV)
        if t >= E[2][0]:
            g = ease(seg(t, E[2][0], E[2][0] + 0.5)); y = 640 + (1 - g) * 30
            d.text((X, y), '1 kg', font=F('black', 96), fill=OR)
            d.text((X, y + 115), 'is 2% of', font=F('xbold', 64), fill=IV)
            d.text((X, y + 200), '50 kg', font=F('black', 96), fill=YE)
        if t >= E[3][0]:
            g = ease(seg(t, E[3][0], E[3][0] + 0.4)); y = 1020 + (1 - g) * 30
            d.rounded_rectangle([X - 20, y, 990, y + 300], 28, fill=CARD, outline=YE, width=5)
            d.text((X + 225, y + 85), '−1% water', font=F('black', 66), fill=CB, anchor='mm')
            d.text((X + 225, y + 205), '−50% weight', font=F('black', 66), fill=YE, anchor='mm')

    def hero(self, im, d, y):
        self.pile(d, 200, y + 330, a=1.0)
        d.rounded_rectangle([600, y + 40, 800, y + 420], 22, outline=(84, 86, 98), width=4)
        d.rectangle([608, y + 48, 792, y + 372], fill=(56, 96, 210)); d.rectangle([608, y + 372, 792, y + 412], fill=OR)
        d.text((700, y - 30), '99%', font=F('black', 64), fill=CB, anchor='mm')



# ---------------------------------------------------------------- Day 2 stages
def clock_xy(cx, cy, r, deg):
    a = math.radians(deg); return cx + r * math.sin(a), cy - r * math.cos(a)


def draw_clock(d, cx, cy, r, hour_deg, min_deg, wedge=0.0, arc30=0.0, hi_min=0.0):
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=CARD, outline=IV, width=8)
    for i in range(60):
        a = i * 6; L = 34 if i % 5 == 0 else 14
        x1, y1 = clock_xy(cx, cy, r - 16, a); x2, y2 = clock_xy(cx, cy, r - 16 - L, a)
        d.line([(x1, y1), (x2, y2)], fill=IV if i % 5 == 0 else GR, width=6 if i % 5 == 0 else 3)
    for n in range(1, 13):
        x, y = clock_xy(cx, cy, r - 92, n * 30); d.text((x, y), str(n), font=F('black', int(r * 0.17)), fill=IV, anchor='mm')
    if arc30 > 0:   # the 30 degrees between 3 and 4
        d.pieslice([cx - r + 6, cy - r + 6, cx + r - 6, cy + r - 6], 0, 30 * arc30, fill=(40, 58, 120))
    if wedge > 0:   # 7.5 degree gap, drawn exactly
        d.pieslice([cx - r + 6, cy - r + 6, cx + r - 6, cy + r - 6], 0, (hour_deg - 90) * wedge, fill=YE)
    hx, hy = clock_xy(cx, cy, r * 0.55, hour_deg); mx, my = clock_xy(cx, cy, r * 0.82, min_deg)
    d.line([(cx, cy), (mx, my)], fill=OR if hi_min > 0 else IV, width=14)
    d.line([(cx, cy), (hx, hy)], fill=CB, width=22)
    d.ellipse([cx - 20, cy - 20, cx + 20, cy + 20], fill=IV)


class ClockStage(Stage):
    ring_cy, ring_r, reveal_cy, reveal_size = 720, 200, 700, 380

    def hook(self, im, d, t):
        T = self.T; k = ease(seg(t, 0.0, 1.1))
        m = 360 * 3 * k + 90 * k; h = m / 12            # hands spin, landing on 3:15
        draw_clock(d, W / 2, 900, 360, (90 + 7.5) * k if k < 1 else 97.5, m % 360 if k < 1 else 90)
        a = ease(seg(t, 1.0, 1.35))
        if a > 0:
            d.text((W / 2, 380 + (1 - a) * 30), '0°?', font=F('black', int(220 * lerp(1.4, 1, a))), fill=YE, anchor='mm')
        fade(im, seg(t, T['hook_end'] - 0.25, T['hook_end']) * 0.85)

    def puzzle(self, im, d, t):
        T = self.T; Q = T['q']
        kinetic(d, t, Q[0][0], ['It\'s exactly {3:15}'], F('black', 96), 90, 260, 110, rate=0.12)
        if t >= Q[1][0]: kinetic(d, t, Q[1][0], ['Angle between', 'the hands = {?}'], F('black', 80), 90, 400, 94, rate=0.1)
        k = ease_io(seg(t, Q[0][0], Q[0][1] + 0.4))      # hands move from 12:00 to 3:15 while it is said
        draw_clock(d, W / 2, 1100, 330, 97.5 * k, 450 * k % 360 if k < 1 else 90)

    def options_header(self, im, d, t):
        d.text((90, 250), 'Angle at 3:15 = ?', font=F('black', 88), fill=IV)
    reveal_header = options_header

    def explain(self, im, d, t):
        T = self.T; E = T['e']
        chip(d, 90 + 170, 255, 'ANSWER  7.5°', OR, F('black', 50), IV, 44)
        hi = 1.0 if E[0][0] <= t < E[1][0] + 0.3 else 0.0
        move = ease(seg(t, E[1][0], E[1][0] + 1.2))     # hour hand slides from 3 to its real place
        arc = ease(seg(t, E[2][0], E[2][0] + 0.6)); wed = ease(seg(t, E[3][0], E[3][0] + 0.6))
        draw_clock(d, W / 2, 800, 380, 90 + 7.5 * move, 90, wedge=wed, arc30=arc, hi_min=hi)
        if arc > 0: d.text((W / 2 + 250, 940), '30°', font=F('black', 60), fill=IV, anchor='mm')
        if t >= E[3][0]:
            g = ease(seg(t, E[3][0], E[3][0] + 0.5)); f = F('black', 96)
            d.text((W / 2, 1300 + (1 - g) * 30), '¼ × 30° = 7.5°', font=f, fill=YE, anchor='mm')

    def hero(self, im, d, y): draw_clock(d, W / 2, y + 300, 300, 97.5, 90, wedge=1, arc30=1)


class GridStage(Stage):
    ring_cy, ring_r, reveal_cy, reveal_size = 870, 150, 880, 300
    ROWS = [(5, 3, '34'), (4, 6, '52'), (7, 2, '?')]

    def row(self, d, y, a, b, res, k=1.0, big=True, reveal=None):
        if k <= 0: return
        tw_, th = (150, 150) if big else (110, 104); f = F('black', 80 if big else 58)
        x = 90 - (1 - ease(k)) * 200
        for i, v in enumerate((a, b)):
            xx = x + i * (tw_ + 24)
            d.rounded_rectangle([xx, y, xx + tw_, y + th], 20, fill=CARD, outline=(84, 86, 98), width=3)
            d.text((xx + tw_ / 2, y + th / 2), str(v), font=f, fill=IV, anchor='mm')
        ax = x + 2 * (tw_ + 24) + 20
        d.text((ax + 50, y + th / 2), '→', font=f, fill=GR, anchor='mm')
        rx = ax + 120; rw = 230 if big else 170
        q = res == '?' and reveal is None
        d.rounded_rectangle([rx, y, rx + rw, y + th], 20, fill=IV if q else (OR if reveal else CARD), outline=IV if q else (84, 86, 98), width=3)
        d.text((rx + rw / 2, y + th / 2), reveal if reveal else res, font=f, fill=OR if q else IV, anchor='mm')

    def hook(self, im, d, t):
        T = self.T
        for i, (a, b, r) in enumerate(self.ROWS): self.row(d, 640 + i * 200, a, b, r, seg(t, 0.1 + i * 0.2, 0.5 + i * 0.2))
        text = ' '.join(s for _, s in self.S['hook']); f, L, lh = fit(text, 900, 300, 96, 64)
        kinetic(d, t, 0.6, L, f, 90, 280, lh, rate=0.09)
        fade(im, seg(t, T['hook_end'] - 0.25, T['hook_end']) * 0.85)

    def puzzle(self, im, d, t):
        T = self.T; Q = T['q']
        kinetic(d, t, Q[0][0], ['Find the', '{missing number}'], F('black', 100), 90, 260, 116, rate=0.12)
        for i, (a, b, r) in enumerate(self.ROWS):
            self.row(d, 620 + i * 210, a, b, r, seg(t, Q[i + 1][0], Q[i + 1][0] + 0.5))
        if t > Q[3][1]:
            p = 4 + 3 * abs(math.sin(t * 5)); x = 90 + 2 * 174 + 140
            d.rounded_rectangle([x - 8, 620 + 420 - 8, x + 238, 620 + 420 + 158], 26, outline=YE, width=int(p))

    def options_header(self, im, d, t, reveal=None):
        d.text((90, 240), 'Find the missing number', font=F('black', 64), fill=IV)
        for i, (a, b, r) in enumerate(self.ROWS): self.row(d, 340 + i * 124, a, b, r, big=False, reveal=reveal if i == 2 else None)

    def reveal_header(self, im, d, t):
        self.options_header(im, d, t, reveal='53' if t >= self.T['r0'] + 0.3 else None)

    def explain(self, im, d, t):
        T = self.T; E = T['e']
        chip(d, 90 + 130, 255, 'ANSWER  53', OR, F('black', 50), IV, 44)
        a0 = ease(seg(t, E[0][0], E[0][0] + 0.5))
        if a0 > 0: d.text((90, 360 + (1 - a0) * 20), 'a² + b²', font=F('black', 110), fill=YE)
        for i, (a, b, r) in enumerate(self.ROWS):
            y = 560 + i * 280; k = seg(t, E[i + 1][0], E[i + 1][0] + 0.9)
            self.row(d, y, a, b, r if i < 2 else '?', big=False, reveal='53' if (i == 2 and k >= 1) else None)
            if k > 0:
                g = ease(k); f = F('black', 70)
                txt = f"{a}² + {b}² = {a*a} + {b*b} = {a*a + b*b}"
                cut = max(1, int(len(txt) * g))
                d.text((90, y + 130), txt[:cut], font=f, fill=YE if i == 2 else IV)

    def hero(self, im, d, y):
        for i, (a, b, r) in enumerate(self.ROWS): self.row(d, y + 40 + i * 190, a, b, r)


class RopeStage(Stage):
    ring_cy, ring_r, reveal_cy, reveal_size = 690, 190, 690, 300

    def earth(self, d, cx, cy, r, gap=0.0, rope=True, label=None):
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(38, 74, 170))
        for k in (0.35, 0.7):     # latitude lines
            d.arc([cx - r, cy - r * k, cx + r, cy + r * k], 0, 360, fill=(60, 100, 200), width=3)
        d.ellipse([cx - r * 0.35, cy - r, cx + r * 0.35, cy + r], outline=(60, 100, 200), width=3)
        for (ox, oy, rw, rh) in ((-0.35, -0.25, 0.32, 0.22), (0.2, 0.1, 0.28, 0.34), (-0.1, 0.45, 0.2, 0.14)):
            d.ellipse([cx + ox * r - rw * r, cy + oy * r - rh * r, cx + ox * r + rw * r, cy + oy * r + rh * r], fill=(64, 150, 96))
        if rope:
            R = r + 6 + gap
            d.ellipse([cx - R, cy - R, cx + R, cy + R], outline=OR, width=8)
        if label and gap > 6:
            x = cx + r * math.cos(-0.5); y = cy + r * math.sin(-0.5); x2 = cx + (r + gap) * math.cos(-0.5); y2 = cy + (r + gap) * math.sin(-0.5)
            d.line([(x, y), (x2, y2)], fill=YE, width=5)
            d.text((x2 + 20, y2 - 10), label, font=F('black', 64), fill=YE, anchor='lm')

    def hook(self, im, d, t):
        T = self.T; k = ease(seg(t, 0.0, 0.6))
        self.earth(d, W / 2, 1050, 380 * lerp(0.7, 1, k), rope=k > 0.5)
        a = ease(seg(t, 0.7, 1.1))
        if a > 0: d.text((W / 2, 470 + (1 - a) * 20), '+1 m', font=F('black', int(230 * lerp(1.4, 1, a))), fill=YE, anchor='mm')
        fade(im, seg(t, T['hook_end'] - 0.25, T['hook_end']) * 0.85)

    def puzzle(self, im, d, t):
        T = self.T; Q = T['q']; f = F('black', 84)
        kinetic(d, t, Q[0][0], ['Rope around', 'the {equator}'], f, 90, 240, 96, rate=0.1)
        if t >= Q[1][0]: kinetic(d, t, Q[1][0], ['Add just {1 metre}'], f, 90, 440, 96, rate=0.1)
        if t >= Q[3][0]: kinetic(d, t, Q[3][0], ['Gap = {?}'], f, 90, 540, 96, rate=0.1)
        gap = 70 * ease_io(seg(t, Q[2][0], Q[2][1]))     # lifted (gap exaggerated for visibility)
        self.earth(d, W / 2, 1110, 330, gap=gap, label='?' if gap > 20 else None)
        if Q[1][0] <= t < Q[2][0] + 0.5:
            d.text((W / 2, 1110 - 330 - 70), '+1 m of rope', font=F('black', 56), fill=OR, anchor='mm')

    def options_header(self, im, d, t):
        d.text((90, 250), 'Gap under the rope = ?', font=F('black', 76), fill=IV)
    reveal_header = options_header

    def explain(self, im, d, t):
        T = self.T; E = T['e']
        chip(d, 90 + 190, 255, 'ANSWER  ≈16 cm', OR, F('black', 50), IV, 44)
        f = F('black', 70)
        lines = [(E[0][0], 'C = 2π × r', IV), (E[1][0], '+1 m  →  r + 1 ÷ 2π', OR), (E[2][0], '1 ÷ 2π ≈ 0.16 m = 16 cm', YE)]
        for i, (t0, txt, col) in enumerate(lines):
            g = ease(seg(t, t0, t0 + 0.5))
            if g > 0: d.text((90, 360 + i * 100 + (1 - g) * 20), txt, font=f, fill=col)
        gap = 60 * ease(seg(t, E[2][0], E[2][0] + 0.8))
        self.earth(d, 380, 1100, 270, gap=gap, label='16 cm' if gap > 10 else None)
        s4 = E[3][0]
        if t >= s4[0] if isinstance(s4, tuple) else t >= s4:
            g = ease(seg(t, E[3][0], E[3][0] + 0.6)); bx, by, br = 840, 1240, 70 * g
            d.ellipse([bx - br, by - br, bx + br, by + br], fill=IV)
            for k in range(5):       # simple football patches
                a = k * 72; px, py = bx + br * 0.55 * math.sin(math.radians(a)), by - br * 0.55 * math.cos(math.radians(a))
                d.ellipse([px - br * 0.18, py - br * 0.18, px + br * 0.18, py + br * 0.18], fill=BG2)
            if t >= E[4][0]:
                gg = ease(seg(t, E[4][0], E[4][0] + 0.6)); R = br + 6 + 60 * gg
                d.ellipse([bx - R, by - R, bx + R, by + R], outline=OR, width=6)
                d.text((bx, by + R + 50), '16 cm too', font=F('black', 50), fill=YE, anchor='mm')

    def hero(self, im, d, y): self.earth(d, W / 2, y + 330, 300, gap=40, label='?')


STAGES = {'avg_speed': SpeedStage, 'seq_sqdiff': SequenceStage, 'potato': PotatoStage,
          'clock_315': ClockStage, 'grid_sq': GridStage, 'rope': RopeStage}



# ======================= frame composition =======================
def make_frame(stage, q, T, cues):
    def frame(t):
        im = V.BG.copy(); d = ImageDraw.Draw(im)
        if t < T['hook_end']: stage.hook(im, d, t)
        elif t < T['q_end']: stage.puzzle(im, d, t)
        elif t < T['r0']:
            stage.options_header(im, d, t)
            if t < T['cd0']: stage.options_mid(im, d, t, 1 - seg(t, T['cd0'] - 0.4, T['cd0']))
            else:
                left = T['cd_len'] - (t - T['cd0']); n = max(1, math.ceil(left - 1e-6))
                pop = 1 + 0.2 * max(0, 1 - ((t - T['cd0']) % 1) / 0.18); e = ease(seg(t, T['cd0'], T['cd0'] + 0.3))
                V.ring(d, W / 2, stage.ring_cy, stage.ring_r * (0.8 + 0.2 * e), left / T['cd_len'], str(n), pop)
            option_cards(im, t, q, T['q_end'])
        elif t < T['e0']:
            stage.reveal_header(im, d, t)
            countup(d, t, T['r0'], q, stage.reveal_cy, stage.reveal_size)
            option_cards(im, t, q, -10, 'reveal', ease(seg(t, T['r0'], T['r0'] + 0.5)))
            fade(im, seg(t, T['e0'] - 0.25, T['e0']) * 0.9)
        elif t < T['c0']: stage.explain(im, d, t)
        else: V.cta(im, d, t, T)
        im = V.camera(im, stage.cam(t), W / 2, 760 if t < T['q_end'] else H / 2)
        V.deco(im, t); V.hud(im, t, T); V.subs(im, t, cues)
        return im
    return frame


def thumbs(stage, q, out_cover, out_yt):
    im = V.BG.copy(); d = ImageDraw.Draw(im)
    V.hud(im, 0, {'end': 1}); V.deco(im, 2)
    f, L, lh = fit(q['seo']['youtube']['thumbnail_text'], 900, 520, 190, 100)
    y = 300
    for l in L: d.text((90, y), l, font=f, fill=YE if l == L[-1] else IV); y += lh
    d.rectangle([90, y + 20, 420, y + 40], fill=OR)
    stage.hero(im, d, max(y + 140, 860))
    chip(d, W / 2, 1520, 'CAN YOU SOLVE IT?', YE, F('black', 60), BG2, 54)
    im.convert('RGB').save(out_cover, quality=93)
    yt = Image.new('RGB', (1280, 720), BG2); dy = ImageDraw.Draw(yt)
    small = im.convert('RGB').resize((405, 720)); yt.paste(small, (875, 0))
    dy.rectangle([860, 0, 875, 720], fill=OR)
    f, L, lh = fit(q['seo']['youtube']['thumbnail_text'], 780, 480, 170, 90)
    yy = 120
    for l in L: dy.text((60, yy), l, font=f, fill=YE if l == L[-1] else IV); yy += lh
    x = 60
    for ch, c in (('BRAIN ', IV), ('CHALLENGE', OR)): dy.text((x, 620), ch, font=F('black', 40), fill=c); x += tw(ch, F('black', 40))
    yt.save(out_yt, quality=93)


# ======================= QC =======================
SCHEDULE_RE = re.compile(r'\b(0?8:30|13:30|18:30)\b|\bIST\b|Quick Curiosity|Analytical Challenge|Prime-?Time', re.I)


def qc_v3(video, q, T, cues, mixinfo, images, work, script):
    checks = []
    add = lambda n, ok, det='': checks.append(dict(check=n, passed=bool(ok), detail=str(det)))
    info = QC.ffprobe(video); vs = next(s for s in info['streams'] if s['codec_type'] == 'video')
    aus = [s for s in info['streams'] if s['codec_type'] == 'audio']; dur = float(info['format']['duration'])
    add('dimensions_1080x1920', (vs['width'], vs['height']) == (1080, 1920), f"{vs['width']}x{vs['height']}")
    def _fps(x):
        a, b = (x.split('/') + ['1'])[:2]
        return float(a) / float(b) if float(b) else 0.0
    # ffmpeg builds differ in how they write the average rate (e.g. 17495040/583163 = 30.0002): allow tiny rounding
    add('frame_rate_30', vs['r_frame_rate'] == '30/1' and abs(_fps(vs['avg_frame_rate']) - 30) < 0.05,
        f"r={vs['r_frame_rate']} avg={_fps(vs['avg_frame_rate']):.4f}")
    add('duration_30_45s', 30 <= dur <= 45.5, round(dur, 2))
    add('audio_aac', len(aus) == 1 and aus[0]['codec_name'] == 'aac')
    r = subprocess.run(['ffmpeg', '-v', 'error', '-i', video, '-f', 'null', '-'], capture_output=True, text=True)
    add('decodes_cleanly', r.returncode == 0 and not r.stderr.strip(), r.stderr[:200])
    I, tp = QC.loudness(video)
    add('loudness_-14_LUFS', -16.5 <= I <= -12.5, I); add('true_peak_below_-1', tp <= -1.0, tp)
    ratio = 20 * math.log10(mixinfo['voice_rms'] / max(mixinfo['music_rms_under_voice'], 1e-9))
    add('voice_over_music_>=15dB', ratio >= 15, f'{ratio:.1f} dB')
    fdir = os.path.join(work, 'qc'); os.makedirs(fdir, exist_ok=True)
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', video, '-vf', 'fps=1,scale=270:480', os.path.join(fdir, 'f%03d.png')], check=True)
    import numpy as np
    arrs = [np.asarray(Image.open(os.path.join(fdir, f)).convert('L'), dtype=np.float32) for f in sorted(os.listdir(fdir))]
    blank = [i for i, a in enumerate(arrs) if a.std() < 6]
    static = sum(1 for a, b in zip(arrs, arrs[1:]) if np.abs(a - b).mean() < 0.15)
    add('no_blank_frames', not blank, blank)
    add('motion_present', static <= len(arrs) * 0.25, f'{static}/{len(arrs)} near-identical consecutive seconds')
    pre = ' '.join(c[2] for c in cues if c[0] < T['r0']).lower()
    ans = q['answer_text'].lower()
    add('no_early_reveal', 'answer is' not in pre and not (len(ans) > 2 and re.search(r'(?<![\w.])' + re.escape(ans) + r'(?![\w.])', ' '.join(s for _, s in script['hook']).lower())), '')
    allsub = ' '.join(c[2] for c in cues)
    add('no_schedule_labels', not SCHEDULE_RE.search(allsub + json.dumps(q['seo'])), '')
    joined_sub = re.sub(r'[{}]', '', allsub)
    expected = ' '.join(re.sub(r'[{}]', '', s) for k in ('hook', 'q', 'prompt', 'reveal', 'e', 'cta') for _, s in script[k])
    add('subtitles_cover_script', re.sub(r'\s+', ' ', expected) == re.sub(r'\s+', ' ', joined_sub).strip(), '')
    bad = QC.spell([joined_sub])
    add('spelling', not bad, bad)
    add('thumbnails', [Image.open(p).size for p in images] == [(1080, 1920), (1280, 720)])
    return dict(passed=all(c['passed'] for c in checks), checks=checks, duration=round(dur, 2), loudness=I, true_peak=tp)


# ======================= produce =======================
def produce(qid, frames_only=False):
    t_start = time.time()
    qs = {x['id']: x for x in json.load(open(os.path.join(ROOT, 'data', 'questions.json'), encoding='utf-8'))['questions']}
    q = qs[qid]
    sys.path.insert(0, os.path.join(ROOT, 'tools')); import verify_bank as vb
    if q['verification']['check'] != 'logic_note':
        got = getattr(vb, 'V_' + q['verification']['check'])()
        assert vb.norm(got) == vb.norm(q['answer_text']) or vb.mc_frac(got) == vb.mc_frac(q['answer_text']), (got, q['answer_text'])
    script = dict(SCRIPTS.get(qid) or SCRIPTS.get(q.get('script_of', '')) or auto_script(q)); script['cta'] = CTA
    out = os.path.join(ROOT, 'out', 'v3', qid)
    if not frames_only: shutil.rmtree(out, ignore_errors=True)      # fresh output: no stale files
    work = os.path.join(out, '_work'); os.makedirs(work, exist_ok=True)
    cache = os.path.join(ROOT, 'out', '_tts_cache')
    sp = SPEED
    T, voice, cues, sfx = build_timeline(script, cache, speed=sp)
    while T['end'] > 45 and sp < 1.2:
        sp = round(sp + 0.05, 2); T, voice, cues, sfx = build_timeline(script, cache, speed=sp)
    if T['end'] < 30: T, voice, cues, sfx = build_timeline(script, cache, hold=30.3 - T['end'], speed=sp)
    V.BG = V.gradient()
    stage = STAGES.get(q['slug'], Stage)(q, T, script)
    frame = make_frame(stage, q, T, cues)
    if frames_only:
        for nm, tt in (('hook', 1.2), ('q', (T['q'][-1][0] + T['q_end']) / 2), ('cd', T['cd0'] + 1.5), ('rev', T['r0'] + 1.2),
                       ('e1', (T['e'][0][0] + T['e'][1][1]) / 2), ('e2', T['e'][-1][0] + 1.0), ('cta', T['end'] - 0.4)):
            frame(tt).convert('RGB').save(os.path.join(out, f'f_{nm}.jpg'), quality=88)
        return dict(total=T['end'])
    n = round(T['end'] * FPS); cuts = [0, round(T['q_end'] * FPS), round(T['r0'] * FPS), round(T['c0'] * FPS), n]
    files = []
    for i in range(4):
        p = os.path.join(work, f'part{i}.mp4'); a = cuts[i]
        encode_scene(lambda tt, a=a: frame(a / FPS + tt), (cuts[i + 1] - a) / FPS, p); files.append(p)
    open(os.path.join(work, 'l.txt'), 'w').write(''.join(f"file '{f}'\n" for f in files))
    sil = os.path.join(work, 'v.mp4')
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-f', 'concat', '-safe', '0', '-i', os.path.join(work, 'l.txt'), '-c', 'copy', sil], check=True)
    wav = os.path.join(work, 'a.wav'); mi = audio.mix(n / FPS, voice, sfx, 'tense', wav, seed=int(qid[-3:]))
    final = os.path.join(out, f'{qid}.mp4')
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', sil, '-i', wav, '-map', '0:v', '-map', '1:a', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k',
                    '-shortest', '-movflags', '+faststart', final + '.part.mp4'], check=True)
    os.replace(final + '.part.mp4', final)
    cover, yt = os.path.join(out, f'{qid}_cover_1080x1920.jpg'), os.path.join(out, f'{qid}_thumb_1280x720.jpg')
    thumbs(stage, q, cover, yt)
    with open(os.path.join(out, f'{qid}.srt'), 'w') as f:
        ts = lambda x: f"{int(x // 3600):02d}:{int(x % 3600 // 60):02d}:{x % 60:06.3f}".replace('.', ',')
        for i, (a, b, c) in enumerate(cues, 1): f.write(f"{i}\n{ts(a)} --> {ts(b)}\n{re.sub('[{}]', '', c)}\n\n")
    json.dump(q['seo'], open(os.path.join(out, f'{qid}_seo.json'), 'w'), ensure_ascii=False, indent=2)
    res = qc_v3(final, q, T, cues, mi, [cover, yt], work, script)
    man = dict(id=qid, design='v3-cinematic', stage=type(stage).__name__, tts=dict(voice=VOICE, speed=sp),
               status='COMPLETED' if res['passed'] else 'FAILED', qc=res, render_seconds=round(time.time() - t_start, 1),
               finished=dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds'),
               script=script)
    json.dump(man, open(os.path.join(out, f'{qid}_manifest.json'), 'w'), indent=2, ensure_ascii=False)
    if res['passed']: shutil.rmtree(work, ignore_errors=True)
    return man


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--id', required=True); ap.add_argument('--frames', action='store_true')
    a = ap.parse_args(); r = produce(a.id, a.frames)
    if a.frames: print(r); sys.exit(0)
    print(r['id'], r['status'], r['qc']['duration'], [c['check'] + ':' + c['detail'] for c in r['qc']['checks'] if not c['passed']])
    sys.exit(0 if r['status'] == 'COMPLETED' else 2)
