# Brain Challenge: content and video engine

Status: design approved (v3 cinematic). Day 1 rendered. Deployment: see **SETUP.md**.

Production entry points: `engine/v3.py` (one video), `tools/run_daily.py` (daily batch, used by `.github/workflows/daily-render.yml`), `apps_script/` (Google Sheet + Drive + YouTube backend and the mobile app page). Tests: `node tests/gas_harness.js`, `python3 tests/ui_preview.py`, `python3 tools/verify_bank.py`.

## Layout
```
content/bank_src.py      approved 60-question bank (source of truth for content)
content/audit_src.py     verdict + reason for each of the 60 original questions
tools/verify_bank.py     independently recomputes every answer (brute force / exact fractions / simulation)
tools/build_content.py   -> data/questions.json, data/calendar.json, data/audit_log.json (with integrity checks)
tools/build_xlsx.py      -> data/Brain_Challenge_Approved_Calendar.xlsx (generated from the JSON)
engine/produce.py        one video end to end: verify -> TTS -> timeline -> render -> mix -> mux -> thumbnails -> QC
engine/render.py         layouts, 3 slot themes, kinetic text, puzzle visuals, subtitles, thumbnails
engine/audio.py          Kokoro TTS (offline), generated music + SFX, ducking, two-pass loudnorm (-14 LUFS)
engine/qc.py             quality gates (specs, decode, loudness, frames, early-reveal, subtitles, spelling, sizes)
data/production_status.json  status of rendered items
assets/fonts/            Inter + Instrument Serif (SIL OFL)
```

## Run
```bash
pip install kokoro-onnx soundfile pyspellchecker scipy pillow numpy openpyxl
# TTS model (about 120 MB, not committed):
#   models/kokoro.onnx  <- github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.int8.onnx
#   models/voices.bin   <- .../model-files-v1.0/voices-v1.0.bin      (or set BC_TTS_MODEL_DIR)
python3 tools/verify_bank.py          # must report 0 failures
python3 tools/build_content.py && python3 tools/build_xlsx.py
python3 -m engine.produce --id BC-001 # writes out/BC-001/{mp4, cover, thumb, srt, seo.json, manifest.json}
python3 -m engine.produce --id BC-004 --frames-only   # quick still preview of each scene
```
Exit code is 0 only if the MP4 exists and every QC check passes. Otherwise the manifest says FAILED and lists the failing checks.

Environment: `BC_TTS_VOICE` (default `af_heart`) and `BC_TTS_SPEED` (default 1.05, raised automatically if a video would run past 45 s).

## Known limitations (to address in Phase 3)
- Custom puzzle diagrams exist for `road`, `sequence` and `potato`. Other visual types (clock, dice, coins, grid, doors, scale, etc.) currently render text-only and still need their diagram renderers.
- Voice clarity is checked by level and voice-to-music ratio, not speech recognition. Speech-recognition models couldn't be downloaded in this build environment; add Whisper in CI.
- ffmpeg is required on PATH.
