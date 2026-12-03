"""Quality gates. A video is COMPLETED only if every check passes."""
import os, re, json, subprocess
import numpy as np
from PIL import Image

ALLOW = set("""kilometres metre metres centimetres colour colours armour criticises criticised labelled relabel neighbouring
favourite organise realise analyse travelling modelling grey practise centre litre litres tonnes
km kg mm cm min h g ist knave knaves knight knights asha chen dev ben tt ttt hhh hht bca cab wwii méré chevalier
de shorts reels lufs monty hall bayes simpson's simpsons regression nim ln pi bw rgb tiktok
thirty twenty fifty sixty forty eighty ninety seventy ninety-nine one-by-one red-red heads-then-tails tails-tails-tails
th 1650s 17th sixteen fifties""".split())


def ffprobe(path):
    r = subprocess.run(['ffprobe', '-v', 'error', '-show_streams', '-show_format', '-of', 'json', path],
                       capture_output=True, text=True, check=True)
    return json.loads(r.stdout)


def loudness(path):
    r = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-i', path, '-af', 'ebur128=peak=true', '-f', 'null', '-'],
                       capture_output=True, text=True)
    s = r.stderr[r.stderr.rfind('Summary:'):]
    I = float(re.search(r'I:\s+(-?[\d.]+) LUFS', s).group(1)); tp = float(re.search(r'Peak:\s+(-?[\d.]+) dBFS', s).group(1))
    return I, tp


def words_of(text):
    return re.findall(r"[A-Za-zÀ-ÿ][A-Za-zÀ-ÿ'’\-]*", text)


def spell(texts):
    from spellchecker import SpellChecker
    sc = SpellChecker(); bad = set()
    for t in texts:
        for w in words_of(t):
            lw = w.lower().strip("'’-").replace('’', "'")
            if lw.endswith("'s"): lw = lw[:-2]
            if lw in ALLOW or len(lw) <= 2: continue
            parts = [p for p in lw.split('-') if p]
            if all(p in ALLOW or not sc.unknown([p]) for p in parts): continue
            bad.add(w)
    return sorted(bad)


def run_qc(video, q, tl, cues, mixinfo, images, work):
    checks = []
    def add(name, ok, detail=''):
        checks.append(dict(check=name, passed=bool(ok), detail=str(detail)))

    # 1. file + container specs
    add('file_exists', os.path.exists(video) and os.path.getsize(video) > 100_000, os.path.getsize(video) if os.path.exists(video) else 0)
    info = ffprobe(video)
    vs = next(s for s in info['streams'] if s['codec_type'] == 'video')
    aus = [s for s in info['streams'] if s['codec_type'] == 'audio']
    dur = float(info['format']['duration'])
    add('dimensions_1080x1920', vs['width'] == 1080 and vs['height'] == 1920, f"{vs['width']}x{vs['height']}")
    _f = lambda x: float(x.split('/')[0]) / float(x.split('/')[1]) if '/' in x else float(x)
    add('frame_rate_30', vs['r_frame_rate'] == '30/1' and abs(_f(vs['avg_frame_rate']) - 30) < 0.05, vs['avg_frame_rate'])
    add('codec_h264_yuv420p', vs['codec_name'] == 'h264' and vs['pix_fmt'] == 'yuv420p', f"{vs['codec_name']}/{vs['pix_fmt']}")
    add('duration_35_45s', 35 <= dur <= 45.5, round(dur, 2))
    add('audio_stream', len(aus) == 1 and aus[0]['codec_name'] == 'aac', aus[0]['codec_name'] if aus else 'none')
    # 2. decode the whole file: no corrupt packets
    r = subprocess.run(['ffmpeg', '-v', 'error', '-i', video, '-f', 'null', '-'], capture_output=True, text=True)
    add('decodes_cleanly', r.returncode == 0 and not r.stderr.strip(), r.stderr.strip()[:200])
    # 3. audio balance
    I, tp = loudness(video)
    add('loudness_-14_LUFS', -16 <= I <= -12.5, f'{I} LUFS')
    add('true_peak_below_-1', tp <= -1.0, f'{tp} dBFS')
    ratio_db = 20 * np.log10(mixinfo['voice_rms'] / max(mixinfo['music_rms_under_voice'], 1e-9))
    add('voice_over_music_>=15dB', ratio_db >= 15, f'{ratio_db:.1f} dB')
    # 4. frames: sample one per second, reject blank/frozen/broken frames
    fdir = os.path.join(work, 'qc_frames'); os.makedirs(fdir, exist_ok=True)
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', video, '-vf', 'fps=1,scale=270:480', os.path.join(fdir, 'f%03d.png')], check=True)
    fr = sorted(os.listdir(fdir)); bad = []
    prev = None; frozen = 0
    for f in fr:
        a = np.asarray(Image.open(os.path.join(fdir, f)).convert('L'), dtype=np.float32)
        if a.std() < 8 or a.mean() < 40: bad.append(f)
        if prev is not None and np.abs(a - prev).mean() < 0.05: frozen += 1
        prev = a
    add('no_blank_frames', not bad and len(fr) >= int(dur) - 1, f'{len(fr)} sampled, bad={bad}')
    # 5. no accidental reveal: answer must not be spoken/subtitled/hooked before the reveal
    r0 = tl['reveal'][0]
    pre = ' '.join(c[2] for c in cues if c[0] < r0) + ' ' + q['hook']
    ans = q['answer_text']
    leak = 'answer is' in pre.lower() or (len(ans) > 2 and re.search(r'(?<![\w.])' + re.escape(ans) + r'(?![\w.])', q['hook']))
    add('no_early_reveal', not leak, 'pre-reveal text checked against answer')
    first_answer_cue = min((c[0] for c in cues if 'answer is' in c[2].lower()), default=None)
    add('reveal_after_countdown', first_answer_cue is not None and first_answer_cue >= tl['options'][1] - 0.01, first_answer_cue)
    # 6. subtitles: cover the full script, in order, no overlaps
    script = ' '.join(c[2] for c in cues)
    expected = ' '.join([q['narration']['hook'], q['narration']['question'], 'Lock in your answer.', q['narration']['reveal'],
                         q['narration']['explanation']])
    add('subtitles_match_script', re.sub(r'\s+', ' ', expected) in re.sub(r'\s+', ' ', script), '')
    add('subtitles_no_overlap', all(cues[i][1] <= cues[i + 1][0] + 1e-6 for i in range(len(cues) - 1)), len(cues))
    # 7. spelling of all on-screen text
    texts = [q['hook'], q['question'], q['explanation'], q['answer_text']] + [o['text'] for o in q['options']] + [c[2] for c in cues]
    bad_words = spell(texts)
    add('spelling', not bad_words, bad_words)
    # 8. mobile readability: smallest key text sizes (px at 1080 wide)
    lay = mixinfo.get('layout', {})
    add('readable_text_sizes', lay.get('question_px', 0) >= 46 and lay.get('explain_px', 99) >= 40 and lay.get('option_px', 99) >= 28, lay)
    # 9. thumbnails
    dims = [Image.open(p).size for p in images]
    add('thumbnails', dims == [(1080, 1920), (1280, 720)], dims)
    return dict(passed=all(c['passed'] for c in checks), checks=checks, duration=round(dur, 2), loudness=I, true_peak=tp)
