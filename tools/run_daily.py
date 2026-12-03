"""Daily production runner (used by GitHub Actions; also runnable locally).
  python3 tools/run_daily.py                      # today's 3 slots (IST)
  python3 tools/run_daily.py --date 2026-12-04
  python3 tools/run_daily.py --ids BC-005 --force  # regenerate one video (same question, no duplicate)
Rules: skips anything already COMPLETED (duplicate protection) unless --force; retries failures;
never marks COMPLETED unless the MP4 exists, passed QC and (if storage is configured) was uploaded and verified;
puzzles without a custom animation are BLOCKED rather than rendered as plain text (set BC_ALLOW_FALLBACK=1 to override)."""
import os, sys, json, argparse, datetime as dt, traceback
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..')); sys.path.insert(0, ROOT)
from engine import v3, storage, gapps

IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
D = lambda n: os.path.join(ROOT, 'data', n)


def load(n, default):
    try: return json.load(open(D(n), encoding='utf-8'))
    except FileNotFoundError: return default


def save(n, obj):
    tmp = D(n) + '.tmp'; json.dump(obj, open(tmp, 'w', encoding='utf-8'), ensure_ascii=False, indent=2); os.replace(tmp, D(n))


def log_event(ev):
    ev['at'] = dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')
    with open(D('production_log.jsonl'), 'a', encoding='utf-8') as f: f.write(json.dumps(ev, ensure_ascii=False) + '\n')


def preflight():
    """Printed at the top of every GitHub run: which secrets were found and whether Apps Script answers."""
    if os.environ.get('GITHUB_ACTIONS') != 'true':
        return 0
    if True:
        url = os.environ.get('APPS_SCRIPT_URL', '').strip(); key = os.environ.get('APPS_SCRIPT_KEY', '').strip()
        print('================ PREFLIGHT ================')
        print('APPS_SCRIPT_URL found :', 'YES' if url else 'NO  <-- add repository secret named exactly APPS_SCRIPT_URL')
        print('APPS_SCRIPT_KEY found :', 'YES' if key else 'NO  <-- add repository secret named exactly APPS_SCRIPT_KEY')
        if url: print('URL looks right       :', 'YES' if url.startswith('https://script.google.com/macros/s/') and url.endswith('/exec') else 'NO  <-- must start https://script.google.com/macros/s/ and end with /exec')
        problem = None
        if not (url and key):
            problem = 'Missing secret(s): see lines above.'
        else:
            try:
                gapps.call('ping', retries=1); print('Apps Script answers  : YES, key accepted')
            except Exception as ex:
                msg = str(ex)
                problem = ('API key rejected: APPS_SCRIPT_KEY must equal the API_KEY value in the Sheet Settings tab.' if 'bad key' in msg else msg)
                print('Apps Script answers  : NO ->', problem)
        print('===========================================')
        if problem:
            if os.environ.get('GITHUB_STEP_SUMMARY'):
                open(os.environ['GITHUB_STEP_SUMMARY'], 'a').write(f'## ❌ Preflight failed\n{problem}\n')
            return 1
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--date', default=''); ap.add_argument('--ids', default=''); ap.add_argument('--force', action='store_true')
    ap.add_argument('--retries', type=int, default=2); ap.add_argument('--no-upload', action='store_true')
    a = ap.parse_args()
    if preflight(): return 1
    cal = load('calendar.json', None); status = load('production_status.json', {})
    qs = {q['id']: q for q in load('questions.json', None)['questions']}
    if a.ids:
        targets = [e for e in cal['entries'] if e['question_id'] in [x.strip() for x in a.ids.split(',')]]
    else:
        today = dt.datetime.now(IST).date()
        days = [a.date] if a.date else [today.isoformat(), (today + dt.timedelta(days=1)).isoformat()]   # look one day ahead
        targets = [e for e in cal['entries'] if e['date'] in days]
    if not targets and not gapps.enabled():
        print('nothing scheduled'); return 0
    sheet_status, sheet_has_video = {}, {}
    if gapps.enabled():
        try:
            retry_ids = gapps.call('retries')['ids']
            for rid in retry_ids:
                e = next((x for x in cal['entries'] if x['question_id'] == rid), None)
                if e and e not in targets: targets.append(e)
            sheet_rows = gapps.call('rows')['rows']
            sheet_status = {r['ID']: str(r.get('Status', '')).upper() for r in sheet_rows}
            sheet_has_video = {r['ID']: bool(str(r.get('Video File ID', '')).strip()) for r in sheet_rows}
            sheet_date = {r['ID']: str(r.get('Date', '')) for r in sheet_rows}
            for e in cal['entries']:                      # the Sheet is the calendar: follow its dates
                if sheet_date.get(e['question_id']): e['date'] = sheet_date[e['question_id']]
            if not a.ids:
                keep = [t for t in targets if t['question_id'] in retry_ids]
                targets = [e for e in cal['entries'] if e['date'] in days] + [t for t in keep if t['date'] not in days]
            if retry_ids: print('retry requested in Sheet:', retry_ids)
        except Exception as ex:
            print('WARNING: could not read Sheet:', ex)
    allow_fallback = os.environ.get('BC_ALLOW_FALLBACK') == '1'
    summary, failed = [], 0
    for e in targets:
        qid = e['question_id']; q = qs[qid]; st = status.get(qid, {})
        prefix = f"videos/{e['date']}/{qid}/"
        if gapps.enabled():
            done = sheet_status.get(qid) in ('READY', 'UPLOADED') and sheet_has_video.get(qid, False)   # no file = not done
        else:
            done = st.get('status') == 'COMPLETED' or (storage.enabled() and storage.exists(prefix + f'{qid}.mp4'))
        if not a.force and sheet_status.get(qid) != 'RETRY' and done:
            summary.append((qid, 'SKIPPED (already completed)')); continue
        if q['slug'] not in v3.STAGES and not allow_fallback:
            st.update(status='BLOCKED_NEEDS_ANIMATION', note='No custom animated stage yet for this puzzle type.')
            status[qid] = st; e['production_status'] = st['status']; summary.append((qid, st['status']))
            failed += 1   # surfaces as a failed run -> GitHub emails the repo owner
            if gapps.enabled():
                try: gapps.call('status', id=qid, fields={'Status': 'BLOCKED', 'Last Error': st['note']}, event='blocked', detail=st['note'])
                except Exception as ex: print('sheet update failed:', ex)
            log_event(dict(id=qid, event='blocked', reason='no animated stage')); continue
        result, err = None, None
        for attempt in range(1, a.retries + 2):
            try:
                result = v3.produce(qid)
                if result['status'] == 'COMPLETED': break
                err = [c['check'] + ': ' + c['detail'] for c in result['qc']['checks'] if not c['passed']]
            except Exception as ex:
                err = f'{type(ex).__name__}: {ex}'; traceback.print_exc()
            log_event(dict(id=qid, event='attempt_failed', attempt=attempt, error=err))
        st['attempts'] = st.get('attempts', 0) + attempt
        if result and result['status'] == 'COMPLETED':
            out = os.path.join(ROOT, 'out', 'v3', qid); files = {}
            try:
                if gapps.enabled() and not a.no_upload:
                    links = {}
                    for f in (f'{qid}.mp4', f'{qid}_cover_1080x1920.jpg', f'{qid}_thumb_1280x720.jpg', f'{qid}.srt'):
                        links[f] = gapps.upload(os.path.join(out, f), qid, e['date'])
                    vid = links[f'{qid}.mp4']
                    files = {k: v['id'] for k, v in links.items()}
                    gapps.call('status', id=qid, event='ready', detail=f"{result['qc']['duration']}s, QC passed", fields={
                        'Status': 'READY', 'Video Link': vid['url'], 'Video File ID': vid['id'],
                        'Thumbnail Link': links.get(f'{qid}_thumb_1280x720.jpg', {}).get('url', ''),
                        'Cover Link': links.get(f'{qid}_cover_1080x1920.jpg', {}).get('url', ''),
                        'Subtitles Link': links.get(f'{qid}.srt', {}).get('url', ''), 'Last Error': ''})
                    yt = gapps.call('youtube', id=qid)
                    if yt.get('youtubeId') and not yt.get('skipped'): print(qid, 'YouTube:', yt.get('status'))
                elif storage.enabled() and not a.no_upload:
                    for f in sorted(os.listdir(out)):
                        if os.path.isfile(os.path.join(out, f)): files[f] = storage.upload(os.path.join(out, f), prefix + f)
                st.update(status='COMPLETED', storage=('gdrive' if gapps.enabled() else 'r2') if files else 'local', files=files or sorted(os.listdir(out)),
                          duration=result['qc']['duration'], finished=result['finished'], last_error=None)
                e.update(production_status='COMPLETED', video_file=prefix + f'{qid}.mp4', thumbnail_file=prefix + f'{qid}_thumb_1280x720.jpg', last_error=None)
                log_event(dict(id=qid, event='completed', duration=result['qc']['duration'], storage=st['storage']))
            except Exception as ex:
                err = f'upload failed: {ex}'; result = None
        if not (result and result['status'] == 'COMPLETED'):
            failed += 1
            st.update(status='FAILED', last_error=err); e.update(production_status='FAILED', last_error=str(err)[:500])
            if gapps.enabled():
                try: gapps.call('status', id=qid, fields={'Status': 'FAILED', 'Last Error': str(err)[:500]}, event='failed', detail=str(err)[:500])
                except Exception as ex: print('sheet update failed:', ex)
            log_event(dict(id=qid, event='failed', error=err))
        e['attempts'] = st['attempts']; status[qid] = st; summary.append((qid, st['status']))
        save('production_status.json', status); save('calendar.json', cal)   # persist after every item
    save('production_status.json', status); save('calendar.json', cal)
    lines = ['| Video | Result |', '|---|---|'] + [f'| {i} | {r} |' for i, r in summary]
    print('\n'.join(lines))
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        open(os.environ['GITHUB_STEP_SUMMARY'], 'a').write('## Brain Challenge render\n' + '\n'.join(lines) + '\n')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
