"""Imitates the Apps Script web app contract, including its POST -> 302 -> GET redirect, for end-to-end tests."""
import json, uuid, base64
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse
book = json.load(open('/tmp/sheet.json')); head = book['Content'][0]
ROWS = {r[0]: dict(zip(head, r)) for r in book['Content'][1:]}
KEY = 'testkey'; PENDING = {}; FILES = {}; CALLS = []
ROWS['BC-001']['Status'] = 'READY'; ROWS['BC-001']['Video File ID'] = 'f1'; ROWS['BC-002']['Status'] = 'READY'; ROWS['BC-002']['Video File ID'] = 'f2'
ROWS['BC-003']['Status'] = 'UPLOADED'   # marked by hand, but no video file exists

app = FastAPI()

def handle(b):
    if b.get('key') != KEY: return {'ok': False, 'error': 'bad key'}
    a = b['action']; CALLS.append((a, b.get('id'), {k: v for k, v in b.items() if k not in ('data', 'key')}))
    if a == 'rows': return {'ok': True, 'rows': list(ROWS.values())}
    if a == 'retries': return {'ok': True, 'ids': [i for i, r in ROWS.items() if r['Status'] == 'RETRY']}
    if a == 'upload':
        fid = 'f' + uuid.uuid4().hex[:8]; FILES[fid] = (b['date'], b['name'], len(base64.b64decode(b['data'])))
        return {'ok': True, 'id': fid, 'url': f'https://drive.google.com/file/d/{fid}/view', 'download': f'https://drive.google.com/uc?export=download&id={fid}'}
    if a == 'status': ROWS[b['id']].update(b['fields']); return {'ok': True}
    if a == 'youtube': return {'ok': True, 'skipped': 'YT_AUTO_UPLOAD is off'}
    return {'ok': False, 'error': 'unknown action'}

@app.post('/exec')
async def post(req: Request):
    tok = uuid.uuid4().hex; PENDING[tok] = handle(json.loads(await req.body()))
    return RedirectResponse(f'/echo?t={tok}', status_code=302)

@app.get('/echo')
def echo(t: str): return JSONResponse(PENDING.pop(t))

@app.get('/debug')
def debug(): return {'rows': {k: {c: ROWS[k][c] for c in ('Status', 'Video File ID', 'Last Error')} for k in ('BC-001', 'BC-002', 'BC-003', 'BC-004')},
                     'files': FILES, 'calls': [(a, i) for a, i, _ in CALLS]}
