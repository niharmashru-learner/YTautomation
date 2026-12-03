"""Frame renderer for Brain Challenge videos (PIL -> ffmpeg). 1080x1920, 30 fps.
Each scene is a function t -> PIL.Image; every scene is encoded to its own MP4 and concatenated."""
import os, re, math, subprocess, functools
from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1080, 1920, 30
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
FD = os.path.join(ROOT, 'assets', 'fonts')

IVORY = (251, 247, 238); PAPER = (255, 253, 248); INK = (26, 26, 26); COBALT = (31, 79, 216)
ORANGE = (242, 107, 29); MUTE = (120, 114, 102); RULE = (226, 219, 203); COBALT_T = (232, 238, 252)
ORANGE_T = (253, 236, 225)

ML, MR = 90, 990           # content left/right
MR_LOW = 950               # right edge below y=1000 (keeps clear of Shorts/Reels action buttons)
SUB_Y = 1478               # subtitle band top (above platform caption area)

THEMES = {
 'S1': dict(name='QUICK CURIOSITY', time='08:30', accent=ORANGE, accent2=COBALT, chip=ORANGE, header='light',
            motif='circle', options='grid', mood='warm'),
 'S2': dict(name='ANALYTICAL CHALLENGE', time='13:30', accent=COBALT, accent2=ORANGE, chip=COBALT, header='light',
            motif='graph', options='list', mood='cool'),
 'S3': dict(name='PRIME-TIME BRAIN TEST', time='18:30', accent=ORANGE, accent2=COBALT, chip=INK, header='dark',
            motif='frame', options='list', mood='tense'),
}


@functools.lru_cache(None)
def F(name, size):
    files = {'black': 'InterDisplay-Black.otf', 'xbold': 'InterDisplay-ExtraBold.otf', 'bold': 'InterDisplay-Bold.otf',
             'semi': 'InterDisplay-SemiBold.otf', 'med': 'Inter-Medium.otf', 'tsemi': 'Inter-SemiBold.otf',
             'tbold': 'Inter-Bold.otf', 'serif': 'InstrumentSerif-Regular.ttf', 'serifi': 'InstrumentSerif-Italic.ttf'}
    return ImageFont.truetype(os.path.join(FD, files[name]), size)


_M = ImageDraw.Draw(Image.new('RGB', (10, 10)))


def tw(text, f):
    return _M.textlength(text, font=f)


def ease(x):  # ease-out cubic
    x = max(0.0, min(1.0, x)); return 1 - (1 - x) ** 3


def ease_io(x):
    x = max(0.0, min(1.0, x)); return 3 * x * x - 2 * x * x * x


UNIT_RE = re.compile(r'(\d) (km/h|km|kg|mm|cm|m|g|h|min|%|minutes|hours)\b')


def wrap(text, f, maxw):
    text = UNIT_RE.sub('\\1\u00a0\\2', text)
    lines = []
    for para in text.split('\n'):
        cur = ''
        for w in para.split(' '):
            t = (cur + ' ' + w).strip()
            if tw(t, f) <= maxw or not cur:
                cur = t
            else:
                lines.append(cur); cur = w
        lines.append(cur)
    return lines


def fit_text(text, fname, maxw, maxh, smax, smin, lh=1.18):
    for s in range(smax, smin - 1, -2):
        f = F(fname, s); L = wrap(text, f, maxw)
        if len(L) * s * lh <= maxh and all(tw(l, f) <= maxw for l in L):
            return f, L, int(s * lh)
    f = F(fname, smin); return f, wrap(text, f, maxw), int(smin * lh)


def letter_spaced(d, xy, text, f, fill, sp=2):
    x, y = xy
    for ch in text:
        d.text((x, y), ch, font=f, fill=fill); x += tw(ch, f) + sp
    return x


def spaced_w(text, f, sp=2):
    return sum(tw(c, f) + sp for c in text) - sp


# ---------------- sprites ----------------
class Sprite:
    def __init__(self, im, x, y):
        self.im, self.x, self.y = im, int(x), int(y); self._c = {}

    def alpha(self, a):
        k = int(round(max(0, min(1, a)) * 20))
        if k == 20: return self.im
        if k not in self._c:
            im = self.im.copy(); al = im.getchannel('A').point(lambda v: v * k // 20); im.putalpha(al); self._c[k] = im
        return self._c[k]

    def draw(self, base, a=1.0, dx=0, dy=0):
        if a <= 0.01: return
        base.alpha_composite(self.alpha(a), (self.x + int(dx), self.y + int(dy)))


def text_sprite(lines, f, color, lh, x, y, align='left', width=None):
    width = width or int(max(tw(l, f) for l in lines)) + 8
    im = Image.new('RGBA', (width, lh * len(lines) + int(f.size * 0.35)), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    for i, l in enumerate(lines):
        lx = 0 if align == 'left' else (width - tw(l, f)) / 2
        d.text((lx, i * lh), l, font=f, fill=color)
    return Sprite(im, x if align == 'left' else x, y)


def word_sprites(lines, f, color, lh, x, y):
    """One sprite per word, for kinetic reveals."""
    out = []
    for i, l in enumerate(lines):
        cx = x
        for w in l.split(' '):
            if not w: continue
            ww = int(tw(w, f)) + 6
            im = Image.new('RGBA', (ww, int(f.size * 1.35)), (0, 0, 0, 0))
            ImageDraw.Draw(im).text((0, 0), w, font=f, fill=color)
            out.append(Sprite(im, cx, y + i * lh)); cx += tw(w + ' ', f)
    return out


def draw_words(base, words, p, rise=18):
    """Reveal words progressively; p in [0,1]."""
    n = len(words); fpos = p * n
    for i, s in enumerate(words):
        a = ease((fpos - i) / 1.6)
        if a <= 0: break
        s.draw(base, a, dy=(1 - a) * rise)


# ---------------- backgrounds ----------------
@functools.lru_cache(None)
def background(slot, number, category, diff, header_label=True):
    th = THEMES[slot]
    im = Image.new('RGBA', (W, H), IVORY + (255,)); d = ImageDraw.Draw(im)
    if th['motif'] == 'graph':
        for x in range(0, W, 60): d.line([(x, 0), (x, H)], fill=(236, 231, 218), width=1)
        for y in range(0, H, 60): d.line([(0, y), (W, y)], fill=(236, 231, 218), width=1)
        d.rectangle([W - 150, 0, W, 18], fill=COBALT)
    if th['motif'] == 'circle':
        d.ellipse([W - 230, -230, W + 230, 230], fill=ORANGE)
    if th['motif'] == 'frame':
        d.rectangle([0, 0, W, 250], fill=INK)
        d.rectangle([0, 250, W, 262], fill=ORANGE)
        d.line([(28, 262), (28, H - 28), (W - 28, H - 28), (W - 28, 262)], fill=INK, width=3)
    # wordmark
    dark = th['header'] == 'dark'
    wy = 120 if not dark else 104
    x = letter_spaced(d, (ML, wy), 'BRAIN', F('black', 40), IVORY if dark else INK, 3)
    letter_spaced(d, (x + 12, wy), 'CHALLENGE', F('black', 40), th['accent'] if not dark else ORANGE, 3)
    # slot chip (left aligned under wordmark so it never collides with the corner motif)
    chip = f"{th['time']} IST  ·  {th['name']}"
    cf = F('tbold', 24); cw = spaced_w(chip, cf, 2) + 40
    cy = wy + 66
    if dark:
        d.rounded_rectangle([ML, cy, ML + cw, cy + 46], 23, fill=ORANGE)
        letter_spaced(d, (ML + 20, cy + 9), chip, cf, INK, 2)
    else:
        d.rounded_rectangle([ML, cy, ML + cw, cy + 46], 23, outline=INK, width=3, fill=PAPER)
        letter_spaced(d, (ML + 20, cy + 9), chip, cf, INK, 2)
    if header_label:
        lf = F('tbold', 26); ly = 318
        label = f"#{number:03d}  ·  {category.upper()}"
        letter_spaced(d, (ML, ly), label, lf, th['accent2'] if slot == 'S1' else th['accent'], 2)
        # difficulty: 5 squares
        k = max(1, min(5, math.ceil(diff / 2)))
        for i in range(5):
            x0 = MR - 5 * 34 + i * 34
            d.rectangle([x0, ly + 4, x0 + 22, ly + 26], fill=(INK if i < k else None), outline=INK, width=2)
    return im


# ---------------- puzzle visuals ----------------
def seq_numbers(q):
    lines = q['question'].split('\n')
    if len(lines) >= 2:
        nums = re.findall(r'\d+|\?', lines[-1])
        if len(nums) >= 4: return lines[0], nums
    return None, None


def draw_seq(base, nums, y, theme, p_in=1.0, reveal=None, gaps=None, gap_p=0.0, x0=ML, x1=MR):
    d = ImageDraw.Draw(base)
    n = len(nums); gap = 14; bw = min(150, int((x1 - x0 - gap * (n - 1)) / n)); bh = int(bw * 1.15)
    tot = n * bw + (n - 1) * gap; sx = x0 + (x1 - x0 - tot) / 2
    for i, v in enumerate(nums):
        a = ease(p_in * n - i)
        if a <= 0: continue
        bx = sx + i * (bw + gap); by = y + (1 - a) * 30
        last = (v == '?')
        if last and reveal is not None:
            d.rounded_rectangle([bx, by, bx + bw, by + bh], 16, fill=ORANGE, outline=INK, width=3)
            v = reveal; col = PAPER
        elif last:
            d.rounded_rectangle([bx, by, bx + bw, by + bh], 16, fill=INK, outline=INK, width=3); col = ORANGE
        else:
            d.rounded_rectangle([bx, by, bx + bw, by + bh], 16, fill=PAPER, outline=INK, width=3); col = INK
        f = F('black', int(bw * (0.52 if len(v) <= 2 else 0.40 if len(v) == 3 else 0.32)))
        d.text((bx + (bw - tw(v, f)) / 2, by + bh / 2 - f.size * 0.62), v, font=f, fill=col)
    if gaps:
        gf = F('xbold', 34)
        for i, g in enumerate(gaps):
            a = ease(gap_p * len(gaps) - i)
            if a <= 0: continue
            cx = sx + i * (bw + gap) + bw + gap / 2; top = y + bh + 26
            d.arc([cx - bw / 2 - 4, top - 36, cx + bw / 2 + 4, top + 44], 20, 160, fill=theme['accent'], width=4)
            txt = g; tx = cx - tw(txt, gf) / 2
            im = Image.new('RGBA', (int(tw(txt, gf)) + 6, 50), (0, 0, 0, 0)); ImageDraw.Draw(im).text((0, 0), txt, font=gf, fill=theme['accent'])
            Sprite(im, tx, top + 52).draw(base, a)
    return y + bh


def draw_road(base, y, p, theme, explain=False):
    d = ImageDraw.Draw(base)
    x0, x1 = ML + 40, MR_LOW - 40; mid = y + 170
    a = ease(p * 3)
    # endpoints & road
    d.line([(x0, mid), (x0 + (x1 - x0) * a, mid)], fill=INK, width=6)
    for (x, lab) in ((x0, 'HOME'), (x1, 'CITY')):
        if x == x1 and a < 1: continue
        d.ellipse([x - 22, mid - 22, x + 22, mid + 22], fill=PAPER, outline=INK, width=6)
        f = F('tbold', 30); d.text((x - tw(lab, f) / 2, mid + 40), lab, font=f, fill=INK)
    b = ease(p * 3 - 1); c = ease(p * 3 - 2)
    if b > 0:  # outbound arrow
        yy = mid - 90; xe = x0 + (x1 - x0) * b
        d.line([(x0, yy), (xe, yy)], fill=ORANGE, width=8)
        d.polygon([(xe + 4, yy), (xe - 26, yy - 18), (xe - 26, yy + 18)], fill=ORANGE)
        f = F('black', 54); t = '30 km/h' if not explain else '60 km · 2 h'
        d.text(((x0 + x1) / 2 - tw(t, f) / 2, yy - 82), t, font=f, fill=ORANGE)
    if c > 0:
        yy = mid + 130; xs = x1 - (x1 - x0) * c
        d.line([(xs, yy), (x1, yy)], fill=COBALT, width=8)
        d.polygon([(xs - 4, yy), (xs + 26, yy - 18), (xs + 26, yy + 18)], fill=COBALT)
        f = F('black', 54); t = '60 km/h' if not explain else '60 km · 1 h'
        d.text(((x0 + x1) / 2 - tw(t, f) / 2, yy + 22), t, font=f, fill=COBALT)
    if explain:
        e = ease(p * 3 - 2.6)
        if e > 0:
            t = '120 km ÷ 3 h = 40 km/h'; f = F('black', 50)
            im = Image.new('RGBA', (int(tw(t, f)) + 60, 92), (0, 0, 0, 0)); dd = ImageDraw.Draw(im)
            dd.rounded_rectangle([0, 0, im.width - 1, 91], 18, fill=INK)
            dd.text((30, 14), t, font=f, fill=PAPER)
            Sprite(im, (x0 + x1) / 2 - im.width / 2, mid + 260).draw(base, e, dy=(1 - e) * 20)


def draw_potato(base, y, p, theme, explain=False):
    d = ImageDraw.Draw(base)
    def bar(x, top, h_total, label, water_lab, solid_lab, a, bw=230):
        bot = top + 440; sh = 34                       # solid layer drawn at a fixed, visible height
        d.rounded_rectangle([x, bot - h_total, x + bw, bot], 16, outline=INK, width=5)
        hh = h_total * a; ft = bot - hh + 5
        if ft < bot - sh: d.rectangle([x + 5, ft, x + bw - 5, bot - sh], fill=COBALT_T)
        if max(ft, bot - sh) < bot - 5: d.rectangle([x + 5, max(ft, bot - sh), x + bw - 5, bot - 5], fill=ORANGE)
        f = F('black', 60); d.text((x + bw / 2 - tw(label, f) / 2, bot - h_total - 82), label, font=f, fill=INK)
        if a >= 0.99:
            lf = F('xbold', 40)
            d.text((x + bw + 24, bot - h_total + 6), water_lab, font=lf, fill=COBALT)
            d.text((x + bw + 24, bot - 46), solid_lab, font=lf, fill=ORANGE)
            d.line([(x + bw + 4, bot - 18), (x + bw + 18, bot - 18)], fill=ORANGE, width=4)
    a = ease(p * 2)
    if not explain:
        bar(ML + 60, y + 10, 420, '100 kg', '99% water', '1% solid', a)
    else:
        bar(ML, y + 10, 420, '100 kg', '99 kg', '1 kg', a, bw=200)
        b = ease(p * 2 - 1)
        if b > 0:
            bar(ML + 430, y + 10, 210, '50 kg', '49 kg', '1 kg = 2%', b, bw=200)


VISUALS = {'road': draw_road, 'potato': draw_potato}


# ---------------- UI pieces ----------------
def option_layout(q, slot):
    th = THEMES[slot]; opts = q['options']; out = []
    top = 905
    if th['options'] == 'grid':
        cw = (MR_LOW - ML - 24) // 2; ch = 250
        for i, o in enumerate(opts):
            r, c = divmod(i, 2); x = ML + c * (cw + 24); y = top + r * (ch + 24)
            out.append((o, x, y, cw, ch))
    else:
        ch = 118; gap = 18
        for i, o in enumerate(opts):
            out.append((o, ML, top + i * (ch + gap), MR_LOW - ML, ch))
    return out


def option_sprite(o, w, h, slot, state='idle'):
    if not hasattr(option_sprite, 'sizes'): option_sprite.sizes = []
    th = THEMES[slot]
    im = Image.new('RGBA', (w, h), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    correct = state == 'correct'
    fill = th['accent'] if correct else PAPER
    d.rounded_rectangle([0, 0, w - 1, h - 1], 20, fill=fill, outline=INK, width=4)
    chipc = INK if correct else th['chip']
    if th['options'] == 'grid':
        d.rounded_rectangle([18, 18, 78, 78], 12, fill=chipc)
        lf = F('black', 40); d.text((48 - tw(o['key'], lf) / 2, 22), o['key'], font=lf, fill=PAPER)
        f, L, lh = fit_text(o['text'], 'black', w - 50, h - 110, 64, 34)
        ty = 92 + (h - 92 - 10 - lh * len(L)) / 2
        for i, l in enumerate(L):
            d.text(((w - tw(l, f)) / 2, ty + i * lh), l, font=f, fill=PAPER if correct else INK)
    else:
        d.rounded_rectangle([16, 16, h - 16, h - 16], 14, fill=chipc)
        lf = F('black', 48); d.text((h / 2 - tw(o['key'], lf) / 2, h / 2 - 30), o['key'], font=lf, fill=PAPER)
        f, L, lh = fit_text(o['text'], 'bold', w - h - 40, h - 20, 50, 28, 1.12)
        ty = (h - lh * len(L)) / 2 - 4
        for i, l in enumerate(L):
            d.text((h + 14, ty + i * lh), l, font=f, fill=PAPER if correct else INK)
    option_sprite.sizes.append(f.size)
    if correct:
        cf = F('black', 52); d.text((w - 64, (h - 60) / 2 if th['options'] != 'grid' else 18), '✓', font=F('tbold', 52), fill=PAPER)
    return im


def subtitle_sprite(text):
    f = F('tbold', 40); L = wrap(text, f, 820)
    lh = 52; h = lh * len(L) + 34; w = int(max(tw(l, f) for l in L)) + 56
    im = Image.new('RGBA', (w, h), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, w - 1, h - 1], 18, fill=INK)
    for i, l in enumerate(L):
        d.text(((w - tw(l, f)) / 2, 14 + i * lh), l, font=f, fill=PAPER)
    return Sprite(im, (ML + MR_LOW) / 2 - w / 2, SUB_Y)


class Subs:
    def __init__(self, cues):
        self.cues = cues; self._s = {}

    def draw(self, base, t):
        for i, (a, b, txt) in enumerate(self.cues):
            if a <= t < b:
                if i not in self._s: self._s[i] = subtitle_sprite(txt)
                k = ease((t - a) / 0.12); self._s[i].draw(base, k, dy=(1 - k) * 10)
                return


def countdown(base, t, total, theme):
    d = ImageDraw.Draw(base)
    left = max(0.0, total - t); n = int(math.ceil(left - 1e-6)) if left > 0 else 0
    x0, y0, x1, y1 = ML, SUB_Y - 6, MR_LOW, SUB_Y + 104
    d.rounded_rectangle([x0, y0, x1, y1], 24, fill=PAPER, outline=INK, width=4)
    frac = left / total
    d.rounded_rectangle([x0 + 130, y0 + 44, x0 + 130 + (x1 - x0 - 160) * frac, y0 + 66], 11, fill=theme['accent'])
    d.rounded_rectangle([x0 + 130, y0 + 44, x1 - 30, y0 + 66], 11, outline=INK, width=2)
    pop = 1 + 0.18 * max(0, 1 - ((total - left) % 1) / 0.2)
    r = 40 * pop; cx, cy = x0 + 62, (y0 + y1) / 2
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=INK)
    f = F('black', int(52 * pop)); s = str(max(n, 0))
    d.text((cx - tw(s, f) / 2, cy - f.size * 0.62), s, font=f, fill=PAPER)
    lf = F('tbold', 24); letter_spaced(d, (x0 + 130, y0 + 12), 'THINK IT THROUGH', lf, INK, 3)


# ---------------- scene builders ----------------
class Ctx:
    """Everything a scene needs: question, slot, timings, subtitles."""
    def __init__(self, q, slot, number, tl, subs):
        self.q, self.slot, self.th, self.n, self.tl, self.subs = q, slot, THEMES[slot], number, tl, subs
        self.bg = background(slot, number, q['category'], q['difficulty_score'])
        self.bg_plain = background(slot, number, q['category'], q['difficulty_score'], header_label=False)
        title, nums = seq_numbers(q)
        self.seq = nums; qtext = title if nums else q['question']
        maxh = 330 if nums else (520 if (q['visual'] in VISUALS or q['slug'] in VISUALS) else 540)
        f, L, lh = fit_text(qtext, 'bold', MR - ML, maxh, 76 if nums else 68, 46)
        self.qf, self.qL, self.qlh = f, L, lh
        self.qwords = word_sprites(L, f, INK, lh, ML, 372)
        self.qbottom = 372 + lh * len(L)
        self.opts = option_layout(q, slot)
        option_sprite.sizes = []
        self.opt_idle = [Sprite(option_sprite(o, w, h, slot), x, y) for o, x, y, w, h in self.opts]
        self.opt_ok = [Sprite(option_sprite(o, w, h, slot, 'correct'), x, y) for o, x, y, w, h in self.opts]
        self.opt_px = min(option_sprite.sizes)
        self.ans_i = 'ABCD'.index(q['answer_key'])
        self.explain_px = None

    def question_block(self, base, p):
        draw_words(base, self.qwords, p)
        if self.seq:
            draw_seq(base, self.seq, self.qbottom + 40, self.th, p_in=ease((p - 0.25) / 0.75) if p < 1 else 1)

    def visual_zone_y(self):
        return max(self.qbottom + 40, 880)


def scene_hook(ctx, dur, t0):
    q = ctx.q; f, L, lh = fit_text(q['hook'], 'xbold', MR - ML, 560, 96, 64, 1.1)
    y0 = 760 - lh * len(L) / 2
    words = word_sprites(L, f, INK, lh, ML, y0)
    num = text_sprite([f"PUZZLE #{ctx.n:03d}"], F('tbold', 30), ctx.th['accent'], 40, ML, y0 - 90)
    def fr(t):
        im = ctx.bg_plain.copy()
        num.draw(im, ease(t / 0.3))
        draw_words(im, words, min(1, (t - 0.1) / max(0.5, dur * 0.55)), rise=30)
        u = ease((t - 0.3) / 0.6)
        if u > 0:
            ImageDraw.Draw(im).rectangle([ML, y0 + lh * len(L) + 26, ML + 320 * u, y0 + lh * len(L) + 40], fill=ctx.th['accent'])
        ctx.subs.draw(im, t0 + t)
        return im
    return fr


def scene_question(ctx, dur, t0, speak_dur):
    vis = VISUALS.get(ctx.q['slug']) or VISUALS.get(ctx.q['visual'])
    def fr(t):
        im = ctx.bg.copy()
        ctx.question_block(im, min(1, t / max(0.8, speak_dur * 0.8)))
        if vis and not ctx.seq:
            vp = (t - speak_dur * 0.35) / 1.6
            if vp > 0: vis(im, ctx.visual_zone_y(), min(1, vp), ctx.th)
        ctx.subs.draw(im, t0 + t)
        return im
    return fr


def scene_options(ctx, dur, t0, cd_start, cd_len):
    def fr(t):
        im = ctx.bg.copy(); ctx.question_block(im, 1)
        for i, s in enumerate(ctx.opt_idle):
            a = ease((t - i * 0.18) / 0.3); s.draw(im, a, dy=(1 - a) * 40)
        if t >= cd_start:
            countdown(im, t - cd_start, cd_len, ctx.th)
        else:
            ctx.subs.draw(im, t0 + t)
        return im
    return fr


def scene_reveal(ctx, dur, t0):
    def fr(t):
        im = ctx.bg.copy(); ctx.question_block(im, 1)
        k = ease(t / 0.25)
        for i, s in enumerate(ctx.opt_idle):
            if i == ctx.ans_i:
                pop = 1 + 0.035 * math.sin(min(1, t / 0.35) * math.pi)
                spr = ctx.opt_ok[i]
                if pop != 1:
                    w, h = spr.im.size; big = spr.im.resize((int(w * pop), int(h * pop)), Image.LANCZOS)
                    Sprite(big, spr.x - (big.width - w) / 2, spr.y - (big.height - h) / 2).draw(im, 1)
                else:
                    spr.draw(im, 1)
            else:
                s.draw(im, 1 - 0.7 * k)
        ctx.subs.draw(im, t0 + t)
        return im
    return fr


def scene_explain(ctx, dur, t0, speak_dur):
    q = ctx.q; th = ctx.th
    lab = text_sprite(['ANSWER'], F('tbold', 28), th['accent2'] if ctx.slot == 'S1' else th['accent'], 36, ML, 372)
    card_t = f"{q['answer_key']}  ·  {q['answer_text']}"
    cf, cL, clh = fit_text(card_t, 'black', MR - ML - 70, 200, 84, 48, 1.08)
    ch = clh * len(cL) + 60
    card = Image.new('RGBA', (MR - ML, ch), (0, 0, 0, 0)); d = ImageDraw.Draw(card)
    d.rounded_rectangle([0, 0, card.width - 1, ch - 1], 24, fill=th['accent'], outline=INK, width=4)
    for i, l in enumerate(cL): d.text((36, 26 + i * clh), l, font=cf, fill=PAPER)
    card = Sprite(card, ML, 420)
    ey = 420 + ch + 50
    vis = VISUALS.get(q['slug']) or VISUALS.get(q['visual'])
    maxh = (860 - ey) if (vis or ctx.seq) else (1400 - ey)
    ef, eL, elh = fit_text(q['explanation'], 'semi', MR - ML, maxh, 54, 40, 1.22)
    ewords = word_sprites(eL, ef, INK, elh, ML, ey); ctx.explain_px = ef.size
    ebottom = ey + elh * len(eL)
    gaps = None
    if ctx.seq:
        nums = [int(x) for x in ctx.seq if x != '?']
        gaps = ['+' + str(b - a) for a, b in zip(nums, nums[1:])] + ['+' + str(int(re.sub(r'\D', '', q['answer_text']) or 0) - nums[-1])]
    def fr(t):
        im = ctx.bg.copy()
        lab.draw(im, ease(t / 0.2)); k = ease(t / 0.3); card.draw(im, k, dy=(1 - k) * 30)
        p = min(1, (t - 0.3) / max(0.8, speak_dur * 0.85))
        draw_words(im, ewords, p)
        if ctx.seq:
            simple = all(g.lstrip('+').isdigit() for g in gaps) and ctx.q['visual'] == 'sequence' and ctx.q['slug'] in ('seq_sqdiff', 'seq_tetra')
            draw_seq(im, ctx.seq, max(ebottom + 70, 1020), th, 1, reveal=re.sub(r'[^\d]', '', q['answer_text']),
                     gaps=gaps if simple else None, gap_p=min(1, max(0, (t - 0.6) / max(1, speak_dur * 0.6))))
        elif vis:
            vis(im, max(ebottom + 40, 900), min(1, max(0, (t - 0.5) / max(1.2, speak_dur * 0.7))), th, explain=True)
        ctx.subs.draw(im, t0 + t)
        return im
    return fr


def scene_cta(ctx, dur, t0):
    th = ctx.th
    big = text_sprite(['Did you', 'get it?'], F('black', 120), INK, 128, ML, 520)
    l1 = text_sprite(['Comment your answer', 'and how long it took.'], F('semi', 54), INK, 66, ML, 820)
    chips = Image.new('RGBA', (MR_LOW - ML, 260), (0, 0, 0, 0)); d = ImageDraw.Draw(chips)
    letter_spaced(d, (0, 0), 'FOLLOW FOR 3 PUZZLES A DAY', F('tbold', 28), th['accent2'] if ctx.slot == 'S1' else th['accent'], 3)
    for i, (tm, nm) in enumerate((('08:30', 'Quick'), ('13:30', 'Analytical'), ('18:30', 'Prime-Time'))):
        x = i * 284; active = tm == th['time']
        d.rounded_rectangle([x, 60, x + 262, 220], 20, fill=(th['accent'] if active else PAPER), outline=INK, width=4)
        c = PAPER if active else INK
        d.text((x + 24, 78), tm, font=F('black', 60), fill=c); d.text((x + 24, 158), nm, font=F('tsemi', 32), fill=c)
    chips = Sprite(chips, ML, 1050)
    def fr(t):
        im = ctx.bg_plain.copy()
        for i, s in enumerate((big, l1, chips)):
            a = ease((t - i * 0.2) / 0.35); s.draw(im, a, dy=(1 - a) * 30)
        ctx.subs.draw(im, t0 + t)
        return im
    return fr


# ---------------- encoding ----------------
def encode_scene(frame_fn, dur, path):
    n = int(round(dur * FPS)); tmp = path[:-4] + '.part.mp4'
    p = subprocess.Popen(['ffmpeg', '-y', '-hide_banner', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
                          '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-', '-c:v', 'libx264', '-preset', 'veryfast',
                          '-crf', '18', '-pix_fmt', 'yuv420p', '-r', str(FPS), tmp], stdin=subprocess.PIPE)
    for i in range(n):
        p.stdin.write(frame_fn(i / FPS).convert('RGB').tobytes())
    p.stdin.close()
    if p.wait() != 0: raise RuntimeError(f'ffmpeg failed for {path}')
    os.replace(tmp, path)
    return n


# ---------------- thumbnails ----------------
def thumbnails(ctx, out_cover, out_yt):
    q, th = ctx.q, ctx.th
    im = ctx.bg_plain.copy(); d = ImageDraw.Draw(im)
    f, L, lh = fit_text(q['seo']['youtube']['thumbnail_text'], 'black', MR - ML, 520, 170, 96, 1.0)
    y = 440
    for l in L:
        d.text((ML, y), l, font=f, fill=INK); y += lh
    d.rectangle([ML, y + 30, ML + 360, y + 52], fill=th['accent'])
    if ctx.seq:
        draw_seq(im, ctx.seq, y + 130, th)
    elif (VISUALS.get(q['slug']) or VISUALS.get(q['visual'])):
        (VISUALS.get(q["slug"]) or VISUALS.get(q["visual"]))(im, y + 190, 1.0, th)
    tf = F('tbold', 34); letter_spaced(d, (ML, 1420), 'CAN YOU SOLVE IT?', tf, th['accent2'] if ctx.slot == 'S1' else th['accent'], 3)
    im.convert('RGB').save(out_cover, quality=95)
    # 1280x720 landscape
    yt = Image.new('RGB', (1280, 720), IVORY); dd = ImageDraw.Draw(yt)
    if th['header'] == 'dark': dd.rectangle([0, 0, 1280, 16], fill=ORANGE); dd.rectangle([0, 16, 18, 720], fill=INK)
    elif th['motif'] == 'circle': dd.ellipse([1280 - 200, -200, 1280 + 200, 200], fill=ORANGE)
    else:
        for x in range(0, 1280, 48): dd.line([(x, 0), (x, 720)], fill=(236, 231, 218))
        for yy in range(0, 720, 48): dd.line([(0, yy), (1280, yy)], fill=(236, 231, 218))
    x = letter_spaced(dd, (70, 60), 'BRAIN', F('black', 34), INK, 3); letter_spaced(dd, (x + 10, 60), 'CHALLENGE', F('black', 34), th['accent'], 3)
    f, L, lh = fit_text(q['seo']['youtube']['thumbnail_text'], 'black', 1140, 330, 170, 90, 1.0)
    y = 150
    for l in L: dd.text((70, y), l, font=f, fill=INK); y += lh
    dd.rectangle([70, y + 20, 400, y + 38], fill=th['accent'])
    lab = f"#{ctx.n:03d} · {q['category'].upper()}"; letter_spaced(dd, (70, 640), lab, F('tbold', 30), th['accent'], 2)
    yt.save(out_yt, quality=95)
