"""Produce one Brain Challenge video end to end.
Usage: python3 -m engine.produce --id BC-001 [--out out/] [--frames-only]
Steps: load approved question -> verify answer -> TTS -> timeline -> render scenes -> mix audio -> mux
       -> thumbnails -> QC -> manifest. Never reports success unless the MP4 exists and QC passes."""
import os, sys, re, json, math, argparse, subprocess, shutil, time, datetime as dt
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, ROOT)
from engine import audio, render
from engine.qc import run_qc

CTA_LINE = "Did you get it? Comment your answer, and follow for three new puzzles every day."
PROMPT_LINE = "Lock in your answer."
GAP = 0.16
SPEEDS = [1.05, 1.12, 1.2]


def sentences(text):
    return [s.strip() for s in re.split(r'(?<=[.?!…:])\s+(?=[A-Z0-9])', text) if s.strip()]


def chunk_cues(sent, start, dur, maxw=6, maxc=34):
    """Split one spoken sentence into subtitle cues, timed by character share."""
    words = sent.split(); chunks, cur = [], []
    for w in words:
        if cur and (len(cur) >= maxw or len(' '.join(cur + [w])) > maxc):
            chunks.append(' '.join(cur)); cur = []
        cur.append(w)
    if cur: chunks.append(' '.join(cur))
    tot = sum(len(c) + 1 for c in chunks); t = start; out = []
    for c in chunks:
        d = dur * (len(c) + 1) / tot; out.append([t, t + d, c]); t += d
    return out


def say_block(lines, t, cache, voice_ev, cues):
    for s in lines:
        a = audio.speak(s, cache); d = len(a) / audio.SR
        voice_ev.append((t, a)); cues += chunk_cues(s, t, d); t += d + GAP
    return t - GAP


def load_question(qid):
    qs = json.load(open(os.path.join(ROOT, 'data', 'questions.json'), encoding='utf-8'))['questions']
    cal = json.load(open(os.path.join(ROOT, 'data', 'calendar.json'), encoding='utf-8'))['entries']
    q = next(x for x in qs if x['id'] == qid); c = next(x for x in cal if x['question_id'] == qid)
    return q, c


def verify_answer(q):
    sys.path.insert(0, os.path.join(ROOT, 'tools'))
    import verify_bank as vb
    key = q['verification']['check']
    if key == 'logic_note':
        return dict(ok=True, method='manual-reviewed')
    got = getattr(vb, 'V_' + key)()
    ok = vb.norm(got) == vb.norm(q['answer_text']) or vb.mc_frac(got) == vb.mc_frac(q['answer_text'])
    return dict(ok=ok, method='computed', computed=str(got))


def build_timeline(q, cache, cd_len=5.0, hold=0.0):
    voice, cues, sfx = [], [], []
    tl = {}
    t = 0.25
    tl['hook'] = (0.0, None)
    t = say_block([q['narration']['hook']], t, cache, voice, cues)
    sfx.append((0.05, audio.sfx_thump(), 0.8))
    tl['hook'] = (0.0, t + 0.35)
    q0 = tl['hook'][1]; t = q0 + 0.2
    t = say_block(sentences(q['narration']['question']), t, cache, voice, cues)
    tl['question'] = (q0, t + 0.35); tl['q_speak'] = t - q0
    o0 = tl['question'][1]
    for i in range(4): sfx.append((o0 + i * 0.18 + 0.05, audio.sfx_pop(), 0.6))
    t = say_block([PROMPT_LINE], o0 + 0.85, cache, voice, cues)
    cd0 = t + 0.25
    for k in range(int(cd_len)): sfx.append((cd0 + k, audio.sfx_tick(), 0.9))
    tl['options'] = (o0, cd0 + cd_len); tl['cd_start'] = cd0 - o0; tl['cd_len'] = cd_len
    r0 = tl['options'][1]
    sfx.append((r0, audio.sfx_chime(), 0.8))
    t = say_block([q['narration']['reveal']], r0 + 0.35, cache, voice, cues)
    tl['reveal'] = (r0, t + 0.45)
    e0 = tl['reveal'][1]
    t = say_block(sentences(q['narration']['explanation']), e0 + 0.25, cache, voice, cues)
    tl['explain'] = (e0, t + 0.7 + hold); tl['e_speak'] = t - e0
    c0 = tl['explain'][1]
    t = say_block(sentences(CTA_LINE), c0 + 0.3, cache, voice, cues)
    tl['cta'] = (c0, max(t + 0.8, c0 + 3.2))
    tl['total'] = tl['cta'][1]
    return tl, voice, cues, sfx


def produce(qid, out_root, frames_only=False):
    t_start = time.time()
    q, cal = load_question(qid)
    slot = cal['slot']; number = int(qid.split('-')[1])
    out = os.path.join(out_root, qid); os.makedirs(out, exist_ok=True)
    work = os.path.join(out, '_work'); os.makedirs(work, exist_ok=True)
    log = dict(id=qid, slot=slot, date=cal['date'], started=dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds'),
               steps=[])
    v = verify_answer(q); log['steps'].append(dict(step='verify_answer', **v))
    if not v['ok']:
        raise RuntimeError(f'answer verification failed: {v}')
    cache = os.path.join(out_root, '_tts_cache')
    # duration fitting: try default speed with 5 s countdown, speed up if long, stretch countdown if short
    for sp in SPEEDS:
        audio.SPEED = sp
        tl, voice, cues, sfx = build_timeline(q, cache)
        if tl['total'] <= 45: break
    if tl['total'] < 35:
        cd = float(min(7, 5 + math.ceil(35 - tl['total'])))
        tl, voice, cues, sfx = build_timeline(q, cache, cd_len=cd)
        if tl['total'] < 35.3:  # still short: hold the explanation (with its diagram) a little longer
            tl, voice, cues, sfx = build_timeline(q, cache, cd_len=cd, hold=35.3 - tl['total'])
    log['steps'].append(dict(step='timeline', tts_speed=audio.SPEED, total=round(tl['total'], 2),
                             scenes={k: [round(x, 2) for x in v] for k, v in tl.items() if isinstance(v, tuple)}))
    subs = render.Subs(cues)
    ctx = render.Ctx(q, slot, number, tl, subs)
    scenes = [
        ('01_hook', render.scene_hook(ctx, tl['hook'][1] - tl['hook'][0], tl['hook'][0])),
        ('02_question', render.scene_question(ctx, None, tl['question'][0], tl['q_speak'])),
        ('03_options', render.scene_options(ctx, None, tl['options'][0], tl['cd_start'], tl['cd_len'])),
        ('04_reveal', render.scene_reveal(ctx, None, tl['reveal'][0])),
        ('05_explain', render.scene_explain(ctx, None, tl['explain'][0], tl['e_speak'])),
        ('06_cta', render.scene_cta(ctx, None, tl['cta'][0])),
    ]
    keys = ['hook', 'question', 'options', 'reveal', 'explain', 'cta']
    # frame-accurate scene boundaries so the concatenated video matches the audio timeline
    bounds = [round(tl[k][0] * render.FPS) for k in keys] + [round(tl['total'] * render.FPS)]
    if frames_only:
        fdir = os.path.join(out, 'preview_frames'); os.makedirs(fdir, exist_ok=True)
        for (name, fn), k in zip(scenes, keys):
            d = tl[k][1] - tl[k][0]
            for frac in (0.5, 0.97):
                fn(d * frac).convert('RGB').save(os.path.join(fdir, f'{name}_{int(frac*100)}.jpg'), quality=90)
        return dict(frames=fdir, total=tl['total'])
    files = []
    for i, (name, fn) in enumerate(scenes):
        n = bounds[i + 1] - bounds[i]
        p = os.path.join(work, name + '.mp4'); render.encode_scene(fn, n / render.FPS, p); files.append(p)
    lst = os.path.join(work, 'concat.txt')
    open(lst, 'w').write(''.join(f"file '{os.path.abspath(f)}'\n" for f in files))
    silent = os.path.join(work, 'video_silent.mp4')
    subprocess.run(['ffmpeg', '-y', '-hide_banner', '-loglevel', 'error', '-f', 'concat', '-safe', '0', '-i', lst,
                    '-c', 'copy', silent], check=True)
    wav = os.path.join(work, 'mix.wav')
    mixinfo = audio.mix(bounds[-1] / render.FPS, voice, sfx, render.THEMES[slot]['mood'], wav, seed=number)
    final = os.path.join(out, f"{qid}_{cal['date']}_{slot}.mp4"); tmp = final[:-4] + '.part.mp4'
    subprocess.run(['ffmpeg', '-y', '-hide_banner', '-loglevel', 'error', '-i', silent, '-i', wav, '-map', '0:v',
                    '-map', '1:a', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k', '-shortest', '-movflags', '+faststart',
                    tmp], check=True)
    os.replace(tmp, final)
    cover = os.path.join(out, f'{qid}_cover_1080x1920.jpg'); thumb = os.path.join(out, f'{qid}_thumb_1280x720.jpg')
    render.thumbnails(ctx, cover, thumb)
    # save subtitles as SRT too (useful for platform captions)
    def ts(x):
        h, r = divmod(x, 3600); m, s = divmod(r, 60); return f"{int(h):02d}:{int(m):02d}:{s:06.3f}".replace('.', ',')
    srt = os.path.join(out, f'{qid}.srt')
    with open(srt, 'w', encoding='utf-8') as f:
        for i, (a, b, txt) in enumerate(cues, 1): f.write(f"{i}\n{ts(a)} --> {ts(b)}\n{txt}\n\n")
    with open(os.path.join(out, f'{qid}_seo.json'), 'w', encoding='utf-8') as f:
        json.dump(q['seo'], f, ensure_ascii=False, indent=2)
    mixinfo['layout'] = dict(question_px=ctx.qf.size, option_px=ctx.opt_px, explain_px=ctx.explain_px, subtitle_px=40)
    qc = run_qc(final, q, tl, cues, mixinfo, [cover, thumb], work)
    log['steps'].append(dict(step='qc', **qc))
    log['finished'] = dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')
    log['render_seconds'] = round(time.time() - t_start, 1)
    log['status'] = 'COMPLETED' if qc['passed'] else 'FAILED'
    log['files'] = dict(video=os.path.basename(final), cover=os.path.basename(cover), thumbnail=os.path.basename(thumb),
                        srt=os.path.basename(srt), seo=f'{qid}_seo.json')
    with open(os.path.join(out, f'{qid}_manifest.json'), 'w') as f: json.dump(log, f, indent=2)
    if qc['passed']: shutil.rmtree(work, ignore_errors=True)
    return log


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--id', required=True); ap.add_argument('--out', default=os.path.join(ROOT, 'out'))
    ap.add_argument('--frames-only', action='store_true'); a = ap.parse_args()
    r = produce(a.id, a.out, a.frames_only)
    print(json.dumps(r, indent=2)[:3000])
    sys.exit(0 if a.frames_only or r.get('status') == 'COMPLETED' else 2)
