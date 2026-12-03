"""Voiceover (Kokoro TTS, offline), procedural music + SFX, and the final mix.
Everything here is generated locally: no licensed music, no paid TTS."""
import os, hashlib, json, subprocess, numpy as np, soundfile as sf

SR = 24000
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
MODEL_DIR = os.environ.get('BC_TTS_MODEL_DIR') or (os.path.join(ROOT, 'models') if os.path.isdir(os.path.join(ROOT, 'models')) else os.path.join(ROOT, '..', 'models'))
VOICE = os.environ.get('BC_TTS_VOICE', 'af_heart')
SPEED = float(os.environ.get('BC_TTS_SPEED', '1.05'))
MUSIC_GAIN = float(os.environ.get('BC_MUSIC_GAIN', '0.45'))
_k = None


def _kokoro():
    global _k
    if _k is None:
        from kokoro_onnx import Kokoro
        _k = Kokoro(os.path.join(MODEL_DIR, 'kokoro.onnx'), os.path.join(MODEL_DIR, 'voices.bin'))
    return _k


def trim(x, thr=0.01, pad=0.03):
    """Trim leading/trailing silence; returns (audio, lead_trimmed_s)."""
    env = np.abs(x)
    idx = np.where(env > thr)[0]
    if len(idx) == 0:
        raise RuntimeError('TTS produced silence')
    a = max(0, idx[0] - int(pad * SR)); b = min(len(x), idx[-1] + int(pad * SR))
    return x[a:b].astype(np.float32)


def speak(text, cache_dir, voice=None, lang='en-us', speed=None):
    """Synthesize one line; cached by (voice, speed, lang, text)."""
    voice = voice or VOICE; speed = speed or SPEED
    os.makedirs(cache_dir, exist_ok=True)
    h = hashlib.sha1(f'{voice}|{speed}|{lang}|{text}'.encode()).hexdigest()[:16]
    p = os.path.join(cache_dir, h + '.wav')
    if not os.path.exists(p):
        s, sr = _kokoro().create(text, voice=voice, speed=speed, lang=lang)
        assert sr == SR
        sf.write(p, trim(np.asarray(s, dtype=np.float32)), SR)
    x, _ = sf.read(p, dtype='float32')
    return x


# ---------------- procedural music & SFX ----------------
def _note(f):  # midi->Hz
    return 440.0 * 2 ** ((f - 69) / 12)


def _env(n, a=0.01, r=0.2):
    t = np.arange(n) / SR
    e = np.minimum(1, t / max(a, 1e-4)) * np.exp(-t / max(r, 1e-4))
    return e


def music_bed(duration, tempo=92, seed=0, mood='warm'):
    """Soft pad + gentle pluck arpeggio. Quiet by design; mixed well under narration."""
    n = int(duration * SR); t = np.arange(n) / SR
    rng = np.random.default_rng(seed)
    prog = {'warm': [(57, 60, 64), (53, 57, 60), (48, 52, 55), (55, 59, 62)],     # Am F C G
            'cool': [(50, 53, 57), (46, 50, 53), (53, 57, 60), (52, 55, 59)],     # Dm Bb F Em
            'tense': [(52, 55, 59), (48, 52, 55), (50, 53, 57), (47, 50, 54)]}[mood]
    beat = 60 / tempo; bar = beat * 4
    out = np.zeros(n, np.float32)
    for i in range(int(duration / bar) + 1):
        chord = prog[i % 4]; s0 = int(i * bar * SR); s1 = min(n, int((i + 1) * bar * SR) + int(0.3 * SR))
        if s0 >= n: break
        tt = np.arange(s1 - s0) / SR
        fade = np.minimum(1, tt / 0.6) * np.minimum(1, (tt[::-1]) / 0.6)
        for m in chord:
            f = _note(m)
            out[s0:s1] += (0.5 * np.sin(2 * np.pi * f * tt) + 0.18 * np.sin(2 * np.pi * 2 * f * tt + 0.3)) * fade * 0.09
        # pluck arpeggio, 8th notes
        for k in range(8):
            m = chord[k % 3] + 12 * (k // 3 % 2)
            p0 = s0 + int(k * beat / 2 * SR); L = int(0.45 * SR)
            if p0 + L > n: continue
            tt = np.arange(L) / SR; f = _note(m)
            out[p0:p0 + L] += np.sin(2 * np.pi * f * tt) * _env(L, 0.004, 0.12) * 0.05 * (0.8 + 0.4 * rng.random())
    # soft low-pass (one-pole)
    from scipy.signal import lfilter
    a = 0.12
    return lfilter([a], [1, -(1 - a)], out).astype(np.float32)


def sfx_tick():
    L = int(0.06 * SR); t = np.arange(L) / SR
    return (np.sin(2 * np.pi * 1800 * t) * _env(L, 0.001, 0.012) * 0.5).astype(np.float32)


def sfx_pop():
    L = int(0.09 * SR); t = np.arange(L) / SR
    f = 520 + 400 * np.exp(-t * 40)
    return (np.sin(2 * np.pi * np.cumsum(f) / SR) * _env(L, 0.002, 0.03) * 0.35).astype(np.float32)


def sfx_chime():
    L = int(1.1 * SR); t = np.arange(L) / SR; out = np.zeros(L, np.float32)
    for f, d, g in ((_note(76), 0.0, 0.32), (_note(83), 0.11, 0.30)):
        s = int(d * SR); tt = t[:L - s]
        out[s:] += (np.sin(2 * np.pi * f * tt) + 0.3 * np.sin(2 * np.pi * 2 * f * tt)) * _env(L - s, 0.003, 0.35) * g
    return out


def sfx_whoosh(dur=0.5):
    L = int(dur * SR); rng = np.random.default_rng(3); n = rng.standard_normal(L).astype(np.float32)
    from scipy.signal import lfilter
    t = np.arange(L) / L; out = np.zeros(L, np.float32); y = 0.0
    a = 0.02 + 0.25 * np.sin(np.pi * t) ** 2   # sweeping one-pole low-pass
    for i in range(L):
        y += a[i] * (n[i] - y); out[i] = y
    return out * np.sin(np.pi * t) ** 1.5 * 0.9


def sfx_thump():
    L = int(0.25 * SR); t = np.arange(L) / SR
    f = 90 + 60 * np.exp(-t * 30)
    return (np.sin(2 * np.pi * np.cumsum(f) / SR) * _env(L, 0.002, 0.08) * 0.6).astype(np.float32)


def mix(duration, voice_events, sfx_events, mood, out_wav, seed=0):
    """voice_events: [(start_s, array)], sfx_events: [(start_s, array, gain)].
    Music is ducked under narration. Final loudness normalised by ffmpeg (two-pass loudnorm)."""
    n = int(duration * SR)
    voice = np.zeros(n, np.float32); fx = np.zeros(n, np.float32)
    for s, a in voice_events:
        i = int(s * SR); j = min(n, i + len(a)); voice[i:j] += a[:j - i]
    for s, a, g in sfx_events:
        i = int(s * SR); j = min(n, i + len(a)); fx[i:j] += a[:j - i] * g
    mus = music_bed(duration, seed=seed, mood=mood)
    # ducking envelope from voice activity
    act = (np.abs(voice) > 0.01).astype(np.float32)
    win = int(0.25 * SR); k = np.ones(win, np.float32) / win
    act = np.clip(np.convolve(act, k, mode='same') * 4, 0, 1)
    duck = 1.0 - 0.55 * act
    fade = np.minimum(1, np.arange(n) / (0.8 * SR)) * np.minimum(1, np.arange(n)[::-1] / (1.2 * SR))
    vnorm = voice / (np.max(np.abs(voice)) + 1e-9) * 0.8
    mixd = vnorm + mus * duck * fade * MUSIC_GAIN + fx * 0.7
    mixd = mixd / max(1.0, np.max(np.abs(mixd)) / 0.95)
    tmp = out_wav + '.raw.wav'
    sf.write(tmp, mixd, SR)
    # two-pass loudnorm to -14 LUFS / -1.5 dBTP
    r = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-i', tmp, '-af',
                        'loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json', '-f', 'null', '-'],
                       capture_output=True, text=True)
    js = json.loads(r.stderr[r.stderr.rfind('{'):r.stderr.rfind('}') + 1])
    af = (f"loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={js['input_i']}:measured_TP={js['input_tp']}:"
          f"measured_LRA={js['input_lra']}:measured_thresh={js['input_thresh']}:offset={js['target_offset']}:linear=true")
    subprocess.run(['ffmpeg', '-y', '-hide_banner', '-loglevel', 'error', '-i', tmp, '-af', af, '-ar', '48000',
                    '-ac', '2', out_wav], check=True)
    os.remove(tmp)
    return dict(voice_rms=float(np.sqrt(np.mean(vnorm[act > 0.5] ** 2))) if act.any() else 0.0,
                music_rms_under_voice=float(np.sqrt(np.mean((mus * duck * MUSIC_GAIN)[act > 0.5] ** 2))) if act.any() else 0.0)
