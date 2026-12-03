"""Brain Challenge v2 design sample: 'Cinematic Motion' direction.
Hinglish voiceover (Hindi voice, Devanagari input), English subtitles, no schedule labels.
Puzzle: average speed (BC-001). Run: python3 -m engine.v2_speed"""
import os, sys, math, json, re, subprocess, shutil
import numpy as np
from PIL import Image, ImageDraw
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..')); sys.path.insert(0, ROOT)
from engine import audio
from engine.render import F, tw, ease, ease_io, encode_scene, W, H, FPS

VOICE, LANG = os.environ.get('BC_EN_VOICE', 'af_heart'), 'en-us'
BG1, BG2 = (24, 25, 30), (11, 12, 15)
IV = (246, 241, 230); OR = (255, 112, 38); CB = (84, 128, 255); YE = (255, 204, 64)
GR = (128, 130, 142); LN = (46, 48, 56); CARD = (30, 32, 38)

# ---- script: (Hinglish voice in Devanagari, English subtitle; {x} = highlighted) ----
SCRIPT = {   # (spoken English, on-screen subtitle; {x} = highlighted)
 'hook': [("Most people instantly say forty-five.", "Most people instantly say {45}."), ("Will you?", "Will you?")],
 'q': [("You drive to a city at thirty kilometres per hour.", "You drive to a city at {30 km/h}."),
       ("And come back the same way at sixty.", "And come back the same way at {60}."),
       ("What's the average speed for the whole trip?", "What's the {average speed} for the whole trip?")],
 'prompt': [("Five seconds. Think!", "{5 seconds}. Think!")],
 'reveal': [("The answer is forty kilometres per hour!", "The answer is {40 km/h}!")],
 'e': [("Say the city is sixty kilometres away.", "Say the city is {60 km} away."),
       ("Going takes two hours. Coming back, just one.", "Going takes {2 hours}. Coming back, just {1}."),
       ("That's a hundred and twenty kilometres in three hours.", "That's {120 km} in {3 hours}."),
       ("So, forty!", "So, {40}!"),
       ("You spent more time at the slow speed, so it's not forty-five.", "You spent {more time} at the slow speed, so it's not {45}.")],
 'cta': [("What was your answer? Comment below!", "What was {your answer}? Comment below!"),
         ("And follow for more puzzles.", "And {follow} for more puzzles.")],
}
OPTS = [('A', '45 km/h'), ('B', '50 km/h'), ('C', '42.5 km/h'), ('D', '40 km/h')]; ANS = 3


# ---------------- timeline ----------------
def build(cache):
    T, voice, cues, sfx = {}, [], [], []
    def say(key, t, gap=0.14):
        starts = []
        for hi, en in SCRIPT[key]:
            a = audio.speak(hi, cache, voice=VOICE, lang=LANG, speed=float(os.environ.get('BC_EN_SPEED', '1.05'))); d = len(a) / audio.SR
            voice.append((t, a)); starts.append((t, t + d)); cues.extend(chunk(en, t, d)); t += d + gap
        T[key] = starts; return t - gap
    t = say('hook', 0.35); sfx.append((0.0, audio.sfx_whoosh(0.6), 1.0)); sfx.append((0.42, audio.sfx_thump(), 0.9))
    T['hook_end'] = t + 0.25
    sfx.append((T['hook_end'] - 0.15, audio.sfx_whoosh(0.4), 0.6))
    t = say('q', T['hook_end'] + 0.55)
    T['q_end'] = t + 0.35
    for i in range(4): sfx.append((T['q_end'] + 0.05 + i * 0.15, audio.sfx_pop(), 0.6))
    t = say('prompt', T['q_end'] + 0.75)
    T['cd0'] = t + 0.15; T['cd_len'] = 5.0
    for k in range(5): sfx.append((T['cd0'] + k, audio.sfx_tick(), 1.0))
    T['r0'] = T['cd0'] + T['cd_len']; sfx.append((T['r0'], audio.sfx_chime(), 0.9))
    t = say('reveal', T['r0'] + 0.3)
    T['e0'] = t + 0.45; sfx.append((T['e0'] - 0.2, audio.sfx_whoosh(0.4), 0.5))
    t = say('e', T['e0'] + 0.35)
    T['c0'] = t + 0.6; sfx.append((T['c0'] - 0.2, audio.sfx_whoosh(0.4), 0.5))
    t = say('cta', T['c0'] + 0.3)
    T['end'] = t + 0.8
    return T, voice, cues, sfx


def chunk(en, start, dur, maxw=5):
    words = en.split(); ch, cur = [], []
    for w in words:
        cur.append(w)
        if len(cur) >= maxw or (w.endswith(('.', ',', '?', '!')) and len(cur) >= 3):
            ch.append(' '.join(cur)); cur = []
    if cur: ch.append(' '.join(cur))
    # keep {...} groups intact across chunks
    fixed, buf = [], ''
    for c in ch:
        buf = (buf + ' ' + c).strip()
        if buf.count('{') == buf.count('}'): fixed.append(buf); buf = ''
    if buf: fixed.append(buf)
    tot = sum(len(c) for c in fixed); t = start; out = []
    for c in fixed:
        d = dur * len(c) / tot; out.append((t, t + d, c)); t += d
    return out


# ---------------- drawing helpers ----------------
def gradient():
    y = np.linspace(0, 1, H)[:, None, None]
    c = (np.array(BG1) * (1 - y) + np.array(BG2) * y)
    im = np.broadcast_to(c, (H, W, 3)).astype(np.uint8).copy()
    im[::54, :, :] = np.maximum(im[::54, :, :], 0); bg = Image.fromarray(im).convert('RGBA')
    d = ImageDraw.Draw(bg)
    for yy in range(27, H, 54):
        for xx in range(27, W, 54): d.point((xx, yy), fill=(40, 42, 50))
    return bg
BG = None


def hud(im, t, T):
    d = ImageDraw.Draw(im)
    x = 90; fw = F('black', 42)
    for ch in 'BRAIN': d.text((x, 100), ch, font=fw, fill=IV); x += tw(ch, fw) + 4
    x += 12
    for ch in 'CHALLENGE': d.text((x, 100), ch, font=fw, fill=OR); x += tw(ch, fw) + 4
    d.rectangle([0, 0, W * min(1, t / T['end']), 7], fill=OR)   # progress bar: retention cue


def deco(im, t):
    d = ImageDraw.Draw(im); a = t * 18
    d.arc([W - 150, -110, W + 150, 190], a, a + 120, fill=OR, width=5)
    d.arc([W - 115, -75, W + 115, 155], -a * 1.4 + 40, -a * 1.4 + 130, fill=CB, width=3)


def txt(d, xy, s, f, fill, anchor='la'):
    d.text(xy, s, font=f, fill=fill, anchor=anchor)


def rich_line(d, cx, y, s, f, base=IV, hi=YE):
    """Draw text with {highlights}, centred on cx."""
    parts = re.split(r'(\{[^}]*\})', s); segs = [(p.strip('{}'), hi if p.startswith('{') else base) for p in parts if p]
    w = sum(tw(p, f) for p, _ in segs); x = cx - w / 2
    for p, c in segs:
        d.text((x, y), p, font=f, fill=c); x += tw(p, f)


def subs(im, t, cues):
    for a, b, c in cues:
        if a <= t < b:
            d = ImageDraw.Draw(im); f = F('xbold', 60)
            words = c.split(); lines = []; cur = ''
            for w in words:
                if tw(re.sub(r'[{}]', '', (cur + ' ' + w).strip()), f) > 900 and cur: lines.append(cur); cur = w
                else: cur = (cur + ' ' + w).strip()
            lines.append(cur)
            # balance braces per line
            fixed = []; open_ = False
            for l in lines:
                l2 = ('{' if open_ else '') + l
                open_ = l2.count('{') > l2.count('}')
                fixed.append(l2 + ('}' if open_ else ''))
            k = ease((t - a) / 0.12); y0 = 1585 + (1 - k) * 14
            for i, l in enumerate(fixed): rich_line(d, W / 2, y0 + i * 74, l, f)
            return


def car(d, x, y, col, facing=1, s=1.0):
    w, h = 170 * s, 56 * s
    x0 = x - w / 2
    d.rounded_rectangle([x0, y - h, x0 + w, y], int(16 * s), fill=col)
    cab = [(x0 + w * (0.22 if facing > 0 else 0.18), y - h), (x0 + w * (0.34 if facing > 0 else 0.30), y - h - 38 * s),
           (x0 + w * (0.70 if facing > 0 else 0.66), y - h - 38 * s), (x0 + w * (0.82 if facing > 0 else 0.78), y - h)]
    d.polygon(cab, fill=col)
    wx = [(0.3, 0.36), (0.52, 0.66)] if facing > 0 else [(0.34, 0.48), (0.64, 0.70)]
    d.polygon([(x0 + w * 0.36, y - h - 4), (x0 + w * 0.40, y - h - 32 * s), (x0 + w * 0.64, y - h - 32 * s), (x0 + w * 0.68, y - h - 4)], fill=(20, 22, 28))
    for fx in (0.24, 0.76):
        cx = x0 + w * fx; r = 19 * s
        d.ellipse([cx - r, y - r, cx + r, y + r], fill=(14, 15, 18), outline=IV, width=4)
    hx = x0 + w - 6 if facing > 0 else x0 + 6
    d.ellipse([hx - 7, y - h + 12, hx + 7, y - h + 26], fill=YE)


RX0, RX1 = 170, 910
SC = 1.45   # global scale for road scene objects


def road(d, y, p=1.0, dash_off=0.0, labels=True, k=SC):
    xe = RX0 + (RX1 - RX0) * ease(p)
    d.rounded_rectangle([RX0 - 40, y - 8, xe + 40, y + 70 * k], 18, fill=(36, 38, 46))
    x = RX0 - dash_off % 70
    while x < xe:
        if x > RX0 - 30: d.rectangle([x, y + 30 * k, min(x + 36, xe), y + 38 * k], fill=(90, 92, 104))
        x += 70
    if labels and p > 0.2:
        hx = RX0 - 10
        d.polygon([(hx - 46 * k, y - 70 * k), (hx, y - 115 * k), (hx + 46 * k, y - 70 * k)], fill=IV)
        d.rectangle([hx - 36 * k, y - 70 * k, hx + 36 * k, y - 14], fill=IV); d.rectangle([hx - 10 * k, y - 44 * k, hx + 10 * k, y - 14], fill=BG2)
        txt(d, (hx, y + 70 * k + 18), 'HOME', F('tbold', 38), GR, 'ma')
    if labels and p > 0.95:
        cx = RX1 + 10
        for bx, bh in ((-56, 120), (-14, 175), (30, 96)):
            x0 = cx + bx * k; bw = 38 * k
            d.rectangle([x0, y - 14 - bh * k, x0 + bw, y - 14], fill=CB if bh == 175 else (70, 74, 90))
            for wy in range(int(y - bh * k + 6), int(y - 40), int(30 * k)): d.rectangle([x0 + 14, wy, x0 + 26, wy + 14], fill=YE)
        txt(d, (cx, y + 70 * k + 18), 'CITY', F('tbold', 38), GR, 'ma')


def chip(d, cx, cy, s, col, f=None, fg=None, h=40):
    f = f or F('black', 44); w = tw(s, f) + 2 * h
    d.rounded_rectangle([cx - w / 2, cy - h, cx + w / 2, cy + h], h, fill=col)
    txt(d, (cx, cy), s, f, fg or BG2, 'mm')


def speed_lines(d, x, y, facing, n=4, L=120):
    for i in range(n):
        yy = y - 24 - i * 20; xs = x - facing * (150 + i * 22)
        d.line([(xs, yy), (xs - facing * (L - i * 20), yy)], fill=(120, 122, 134), width=6)


def camera(im, z, cx=W / 2, cy=H / 2):
    if abs(z - 1) < 1e-3: return im
    w, h = W / z, H / z; x0 = min(max(0, cx - w / 2), W - w); y0 = min(max(0, cy - h / 2), H - h)
    return im.resize((W, H), Image.BICUBIC, box=(x0, y0, x0 + w, y0 + h))


def fade(im, a, col=BG2):
    if a > 0: im.alpha_composite(Image.new('RGBA', (W, H), col + (int(255 * min(1, a)),)))


def lerp(a, b, k): return a + (b - a) * k


def seg(t, a, b): return max(0.0, min(1.0, (t - a) / max(1e-6, b - a)))


# ---------------- master frame function ----------------
def frame(t, T, cues):
    im = BG.copy(); d = ImageDraw.Draw(im)
    if t < T['hook_end']: hook(im, d, t, T)
    elif t < T['q_end']: puzzle(im, d, t, T)
    elif t < T['r0'] + 0.0: options(im, d, t, T)
    elif t < T['e0']: reveal(im, d, t, T)
    elif t < T['c0']: explain(im, d, t, T)
    else: cta(im, d, t, T)
    im = camera(im, cam_zoom(t, T), W / 2, cam_cy(t, T))
    deco(im, t); hud(im, t, T); subs(im, t, cues)
    return im


def cam_zoom(t, T):
    if t < T['hook_end']: return 1.0 + 0.05 * (1 - ease(seg(t, 0.4, 1.0)))       # punch on the 45
    if t < T['q_end']: return 1.0 + 0.05 * ease_io(seg(t, T['q'][2][0] - 0.3, T['q_end']))  # slow push-in on the question
    if T['r0'] <= t < T['e0']: return 1.0 + 0.03 * math.sin(math.pi * seg(t, T['r0'], T['r0'] + 0.6))
    return 1.0


def cam_cy(t, T):
    return 760 if t < T['q_end'] else H / 2


def hook(im, d, t, T):
    # car blasts across, then 45? slams in
    k = seg(t, 0.0, 0.7)
    if k < 1:
        x = lerp(-300, W + 320, ease_io(k)); car(d, x, 1330, OR, 1, 2.0); speed_lines(d, x, 1330, 1, 5, 260)
    a = ease(seg(t, 0.4, 0.75)); s = lerp(1.6, 1.0, a)
    if a > 0:
        f = F('black', int(470 * s)); g = F('black', int(470 * s))
        wd = tw('45', f) + tw('?', g)
        x0 = W / 2 - wd / 2
        layer = Image.new('RGBA', (W, H), (0, 0, 0, 0)); dl = ImageDraw.Draw(layer)
        dl.text((x0, 980), '45', font=f, fill=YE + (int(255 * a),), anchor='ls')
        wob = math.sin(t * 9) * 6 if t > T['hook'][1][0] else 0
        dl.text((x0 + tw('45', f), 980 + wob), '?', font=g, fill=OR + (int(255 * a),), anchor='ls')
        im.alpha_composite(layer)
    b = ease(seg(t, 0.8, 1.2))
    if b > 0:
        f = F('tbold', 52); s = 'AVERAGE SPEED'; x = W / 2 - (tw(s, f) + 6 * len(s)) / 2
        col = tuple(int(BG1[j] + (GR[j] - BG1[j]) * b) for j in range(3))
        for ch in s: d.text((x, 1070 + (1 - b) * 20), ch, font=f, fill=col); x += tw(ch, f) + 6
    out = seg(t, T['hook_end'] - 0.25, T['hook_end'])
    fade(im, out * 0.85)


RY = 1180


def journey(d, t, t_out, d_out, t_back, d_back, col_out=OR, col_back=CB, label_out='30 km/h', label_back='60 km/h', clock=False, ry=None, k=SC):
    ry = ry or RY
    """Car goes HOME->CITY in d_out, waits, comes back in d_back. Returns progress dict."""
    ko = ease_io(seg(t, t_out, t_out + d_out)); kb = ease_io(seg(t, t_back, t_back + d_back))
    if t < t_back:
        x = lerp(RX0 + 70, RX1 - 70, ko); fac = 1; col = col_out; lab = label_out; moving = 0 < ko < 1
    else:
        x = lerp(RX1 - 70, RX0 + 70, kb); fac = -1; col = col_back; lab = label_back; moving = 0 < kb < 1
    if moving: speed_lines(d, x, ry - 10, fac, 4, 130)
    car(d, x, ry - 10, col, fac, k)
    if clock:
        hrs = 2 * ko if t < t_back else 1 * kb
        lab = f"{hrs:.1f} h" if (t < t_back and ko < 1) or (t >= t_back and kb < 1) else ('2 h' if t < t_back else '1 h')
    chip(d, x, ry - 170 * k - 30, lab, col, F('black', 58), IV, 48)
    return ko, kb


def headline(d, t, T, k_lines):
    f = F('black', 96)
    rows = [("Go at", "30 km/h", OR), ("Back at", "60 km/h", CB)]
    for i, (a, b, c) in enumerate(rows):
        e = ease(seg(t, T['q'][i][0], T['q'][i][0] + 0.45))
        if e <= 0: continue
        y = 270 + i * 150 + (1 - e) * 40
        d.text((90, y), a, font=f, fill=IV)
        x = 90 + tw(a + '  ', f)
        w = tw(b, f) + 44; d.rounded_rectangle([x - 22, y - 2, x + w - 22, y + 122], 24, fill=c)
        d.text((x, y), b, font=f, fill=IV)
    e = ease(seg(t, T['q'][2][0], T['q'][2][0] + 0.45))
    if e > 0:
        y = 590 + (1 - e) * 40; f2 = F('black', 84)
        d.text((90, y), 'Average speed', font=f2, fill=IV); d.text((90 + tw('Average speed ', f2), y), '= ?', font=f2, fill=YE)


def puzzle(im, d, t, T):
    s1 = T['q'][0]; s2 = T['q'][1]
    road(d, RY, seg(t, T['hook_end'], T['hook_end'] + 0.7), dash_off=0)
    d_out = max(1.6, s1[1] - s1[0] - 0.2); t_back = s2[0] + 0.2
    journey(d, t, s1[0] + 0.1, d_out, t_back, d_out / 2)
    headline(d, t, T, None)


def option_cards(im, d, t, T, t_in, state=None, k_state=0.0):
    cw, ch = 435, 225; xs = (90, 90 + cw + 30); ys = (1030, 1030 + ch + 28)
    for i, (key, val) in enumerate(OPTS):
        r, c = divmod(i, 2)
        e = ease(seg(t, t_in + i * 0.15, t_in + i * 0.15 + 0.45))
        if e <= 0: continue
        x = xs[c] + (1 - e) * (-260 if c == 0 else 260); y = ys[r]
        dim = 1.0; fill = CARD; bord = (70, 72, 84); tc = IV; chipc = OR if c == 0 else CB
        if state == 'reveal':
            if i == ANS:
                fill = tuple(int(lerp(CARD[j], OR[j], k_state)) for j in range(3)); bord = OR; chipc = BG2
            else:
                dim = 1 - 0.7 * k_state
        sc = 1 + (0.06 * math.sin(math.pi * min(1, k_state * 1.4)) if state == 'reveal' and i == ANS else 0)
        layer = Image.new('RGBA', (cw + 20, ch + 20), (0, 0, 0, 0)); dl = ImageDraw.Draw(layer)
        dl.rounded_rectangle([10, 10, cw + 9, ch + 9], 26, fill=fill, outline=bord, width=3)
        dl.rounded_rectangle([30, 30, 100, 100], 16, fill=chipc); dl.text((65, 65), key, font=F('black', 48), fill=IV, anchor='mm')
        dl.text((cw / 2 + 10, 152), val, font=F('black', 80), fill=tc, anchor='mm')
        if sc != 1: layer = layer.resize((int(layer.width * sc), int(layer.height * sc)), Image.BICUBIC)
        if dim < 1:
            al = layer.getchannel('A').point(lambda v: int(v * dim)); layer.putalpha(al)
        im.alpha_composite(layer, (int(x - 10 - (layer.width - cw - 20) / 2), int(y - 10 - (layer.height - ch - 20) / 2)))


def ring(d, cx, cy, r, frac, num, pop):
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(44, 46, 54), width=24)
    if frac > 0: d.arc([cx - r, cy - r, cx + r, cy + r], -90, -90 + 360 * frac, fill=YE, width=24)
    f = F('black', int(230 * pop)); d.text((cx, cy + 6), num, font=f, fill=IV, anchor='mm')


def options(im, d, t, T):
    # condensed question on top
    f = F('black', 92); d.text((90, 260), 'Average speed', font=f, fill=IV); d.text((90 + tw('Average speed ', f), 260), '= ?', font=f, fill=YE)
    f2 = F('xbold', 62); x = 90
    for s_, c_ in (('Go ', GR), ('30 km/h', OR), ('   Back ', GR), ('60 km/h', CB)):
        d.text((x, 390), s_, font=f2, fill=c_); x += tw(s_, f2)
    cd0 = T['cd0']
    if t < cd0:
        a = 1 - seg(t, cd0 - 0.4, cd0)
        lay = Image.new('RGBA', (W, H), (0, 0, 0, 0)); dl = ImageDraw.Draw(lay)
        road(dl, 800, 1.0, k=1.15); car(dl, RX0 + 60, 792, CB, -1, 1.15)
        if a < 1: lay.putalpha(lay.getchannel('A').point(lambda v: int(v * a)))
        im.alpha_composite(lay)
    else:
        left = T['cd_len'] - (t - cd0); n = max(1, math.ceil(left - 1e-6))
        pop = 1 + 0.2 * max(0, 1 - ((t - cd0) % 1) / 0.18)
        e = ease(seg(t, cd0, cd0 + 0.3))
        ring(d, W / 2, 735, 215 * (0.8 + 0.2 * e), left / T['cd_len'], str(n), pop)
    option_cards(im, d, t, T, T['q_end'])


def reveal(im, d, t, T):
    k = ease(seg(t, T['r0'], T['r0'] + 0.5))
    f = F('black', 92); d.text((90, 260), 'Average speed', font=f, fill=IV); d.text((90 + tw('Average speed ', f), 260), '=', font=f, fill=YE)
    v = int(round(40 * ease(seg(t, T['r0'] + 0.1, T['r0'] + 0.9))))
    d.text((W / 2, 690), str(v), font=F('black', 400), fill=YE, anchor='mm')
    d.text((W / 2, 905), 'km/h', font=F('black', 84), fill=IV, anchor='mm')
    burst = seg(t, T['r0'] + 0.85, T['r0'] + 1.45)
    if 0 < burst < 1:
        for i in range(12):
            a = i * math.pi / 6 + math.pi / 12; r0 = 270 + 110 * ease(burst); r1 = r0 + 80 * (1 - burst)
            d.line([(W / 2 + r0 * math.cos(a), 740 + r0 * 0.85 * math.sin(a)), (W / 2 + r1 * math.cos(a), 740 + r1 * 0.85 * math.sin(a))], fill=YE, width=10)
    option_cards(im, d, t, T, -10, 'reveal', k)
    out = seg(t, T['e0'] - 0.25, T['e0'])
    fade(im, out * 0.9)


def explain(im, d, t, T):
    E = T['e']; ERY = 880; k = 1.3
    chip(d, 90 + 220, 255, 'ANSWER  40 km/h', OR, F('black', 50), IV, 44)
    road(d, ERY, 1.0, k=k)
    # 1. distance marker
    q1 = ease(seg(t, E[0][0], E[0][0] + 0.8))
    my = ERY + 70 * k + 95
    if q1 > 0:
        xe = lerp(RX0, RX1, q1)
        d.line([(RX0, my), (xe, my)], fill=IV, width=5); d.line([(RX0, my - 22), (RX0, my + 22)], fill=IV, width=5)
        if q1 >= 1: d.line([(RX1, my - 22), (RX1, my + 22)], fill=IV, width=5)
        chip(d, (RX0 + RX1) / 2, my, '60 km', IV, F('black', 54), BG2, 42)
    # 2. the two trips with a running clock + growing time bars
    s2 = E[1]; dur = s2[1] - s2[0]; t_out = s2[0]; d_out = dur * 0.55; t_back = s2[0] + dur * 0.6; d_back = dur * 0.3
    if t >= t_out - 0.2: ko, kb = journey(d, t, t_out, d_out, t_back, d_back, clock=True, ry=ERY, k=k)
    else:
        car(d, RX0 + 70, ERY - 10, OR, 1, k); ko = kb = 0
    by = my + 160; unit = 290
    for i, (lab, hrs, col, kk) in enumerate((('30 km/h', 2, OR, ko), ('60 km/h', 1, CB, kb))):
        if t < t_out: break
        y = by + i * 150
        d.text((90, y + 52), lab, font=F('xbold', 50), fill=GR, anchor='lm')
        x0 = 330; w = unit * hrs * kk
        d.rounded_rectangle([x0, y, x0 + max(16, w), y + 104], 18, fill=col)
        if kk >= 1: d.text((x0 + w + 22, y + 52), f'{hrs} h', font=F('black', 60), fill=IV, anchor='lm')
    # 3. equation builds: 120 km / 3 h = 40
    s3 = E[2]; f = F('black', 100); y = 345
    if t >= s3[0]:
        q = ease(seg(t, s3[0], s3[0] + 0.9))
        dist = int(round(120 * q)); hrs = 3 if q >= 0.99 else round(3 * q, 1)
        line = f"{dist} km ÷ {hrs:g} h"
        d.text((90, y), line, font=f, fill=IV)
        if t >= E[3][0]:
            g = ease(seg(t, E[3][0], E[3][0] + 0.35)); x = 90 + tw(line + ' ', f)
            d.text((x, y), '=', font=f, fill=IV)
            sz = int(100 * lerp(1.5, 1, g)); d.text((x + tw('= ', f), y + 100), '40', font=F('black', sz), fill=YE, anchor='ls')
    else:
        d.text((90, y), 'Why?', font=f, fill=IV)
    # 4. insight: more time at the slow speed
    s4 = E[4]
    if t >= s4[0]:
        p = ease(seg(t, s4[0], s4[0] + 0.5)); pulse = 4 + 3 * abs(math.sin((t - s4[0]) * 5))
        d.rounded_rectangle([316, by - 14, 330 + unit * 2 + 14, by + 118], 24, outline=YE, width=int(pulse))
        d.text((356, by + 52), 'MORE TIME', font=F('black', 48), fill=BG2, anchor='lm')
        fn = F('black', 76); d.text((90, 475), 'not 45', font=fn, fill=GR)
        d.line([(90, 523), (90 + tw('not 45', fn) * p, 523)], fill=OR, width=8)


def cta(im, d, t, T):
    c0 = T['c0']
    # big speech bubble with a pulsing question mark fills the top half
    e = ease(seg(t, c0, c0 + 0.45)); sc = lerp(0.6, 1, e)
    if e > 0:
        cx, cy, rw, rh = W / 2, 620, 360 * sc, 250 * sc
        d.rounded_rectangle([cx - rw, cy - rh, cx + rw, cy + rh], int(70 * sc), fill=CARD, outline=OR, width=6)
        d.polygon([(cx - 120 * sc, cy + rh - 4), (cx - 40 * sc, cy + rh - 4), (cx - 150 * sc, cy + rh + 110 * sc)], fill=OR)
        for i, (lab, col) in enumerate((('A', OR), ('B', CB), ('C', OR), ('D', CB))):
            bx = cx - 270 * sc + i * 180 * sc; by_ = cy - 40 * sc + math.sin(t * 5 + i) * 10
            d.rounded_rectangle([bx - 62 * sc, by_ - 62 * sc, bx + 62 * sc, by_ + 62 * sc], int(18 * sc), fill=col)
            d.text((bx, by_), lab, font=F('black', int(80 * sc)), fill=IV, anchor='mm')
        d.text((cx, cy + 150 * sc), '?', font=F('black', int(120 * sc)), fill=YE, anchor='mm')
    for i, (s_, col, y) in enumerate((('What was', IV, 960), ('your answer?', YE, 1085))):
        g = ease(seg(t, c0 + 0.25 + i * 0.15, c0 + 0.65 + i * 0.15)); d.text((90, y + (1 - g) * 40), s_, font=F('black', 116), fill=col)
    g = ease(seg(t, c0 + 0.6, c0 + 1.0))
    if g > 0:
        bob = math.sin(t * 6) * 14; fb = F('xbold', 70)
        d.text((90, 1250), 'Comment below', font=fb, fill=IV)
        ax = 90 + tw('Comment below ', fb) + 40; ay = 1300 + bob
        d.polygon([(ax - 32, ay), (ax + 32, ay), (ax, ay + 42)], fill=OR); d.rectangle([ax - 10, ay - 48, ax + 10, ay], fill=OR)
    g2 = ease(seg(t, T['cta'][1][0] + 0.5, T['cta'][1][0] + 0.9))
    if g2 > 0: chip(d, 90 + 300, 1440 + (1 - g2) * 30, 'FOLLOW FOR MORE', YE, F('black', 58), BG2, 50)


def main():
    global BG
    BG = gradient()
    out = os.path.join(ROOT, 'out', 'v2'); work = os.path.join(out, '_work'); os.makedirs(work, exist_ok=True)
    T, voice, cues, sfx = build(os.path.join(ROOT, 'out', '_tts_cache'))
    total = T['end']; print('duration', round(total, 2))
    if '--frames' in sys.argv:
        for name, tt in (('hook', 1.0), ('q', T['q'][1][0] + 0.8), ('q3', T['q_end'] - 0.2), ('cd', T['cd0'] + 1.5),
                         ('rev', T['r0'] + 1.2), ('e2', T['e'][1][1]), ('e5', T['e'][4][0] + 1.5), ('cta', total - 0.5)):
            frame(tt, T, cues).convert('RGB').save(os.path.join(out, f'f_{name}.jpg'), quality=88)
        return
    # 4 encoded chunks, concatenated (frame-accurate)
    n = round(total * FPS); cuts = [0, round(T['q_end'] * FPS), round(T['r0'] * FPS), round(T['c0'] * FPS), n]
    files = []
    for i in range(4):
        p = os.path.join(work, f'part{i}.mp4'); a = cuts[i]
        encode_scene(lambda tt, a=a: frame(a / FPS + tt, T, cues), (cuts[i + 1] - a) / FPS, p); files.append(p)
    open(os.path.join(work, 'l.txt'), 'w').write(''.join(f"file '{f}'\n" for f in files))
    sil = os.path.join(work, 'v.mp4')
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-f', 'concat', '-safe', '0', '-i', os.path.join(work, 'l.txt'), '-c', 'copy', sil], check=True)
    wav = os.path.join(work, 'a.wav'); mi = audio.mix(n / FPS, voice, sfx, 'tense', wav, seed=7)
    final = os.path.join(out, 'BrainChallenge_v3_sample_avg_speed_EN.mp4')
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', sil, '-i', wav, '-map', '0:v', '-map', '1:a', '-c:v', 'copy', '-c:a', 'aac',
                    '-b:a', '192k', '-shortest', '-movflags', '+faststart', final + '.part.mp4'], check=True)
    os.replace(final + '.part.mp4', final)
    json.dump(dict(T={k: v for k, v in T.items()}, cues=cues, mix=mi), open(os.path.join(out, 'timeline.json'), 'w'), indent=1, default=str)
    print(final)


if __name__ == '__main__':
    main()
