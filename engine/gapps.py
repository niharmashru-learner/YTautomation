"""Client for the Apps Script web app (Google Sheet + Drive + YouTube).
Env: APPS_SCRIPT_URL (the /exec URL), APPS_SCRIPT_KEY (API_KEY from the Settings tab)."""
import os, json, base64, mimetypes, time
import httpx


def enabled():
    return bool(os.environ.get('APPS_SCRIPT_URL') and os.environ.get('APPS_SCRIPT_KEY'))


def call(action, retries=3, **payload):
    """POST JSON. Apps Script answers POST with a 302 to a googleusercontent URL that must be fetched with GET;
    httpx follows that redirect as a GET automatically."""
    body = dict(payload, key=os.environ['APPS_SCRIPT_KEY'], action=action)
    last = None
    for i in range(retries):
        try:
            r = httpx.post(os.environ['APPS_SCRIPT_URL'], content=json.dumps(body), headers={'Content-Type': 'application/json'},
                           follow_redirects=True, timeout=180)
            r.raise_for_status()
            if 'application/json' not in r.headers.get('content-type', ''):
                txt = r.text[:3000].lower()
                if 'accounts.google.com' in txt or 'sign in' in txt or 'signin' in txt:
                    raise RuntimeError("Apps Script asked for a Google sign-in: set Deploy > Manage deployments > Who has access = 'Anyone', then New version > Deploy")
                if 'script function not found' in txt:
                    raise RuntimeError('Apps Script has no doGet/doPost: paste Code.gs, Save, then Deploy > Manage deployments > New version')
                raise RuntimeError(f'Apps Script did not return JSON (HTTP {r.status_code}). Check that APPS_SCRIPT_URL is the /exec web app URL.')
            js = r.json()
            if not js.get('ok', False) and 'skipped' not in js:
                raise RuntimeError(js.get('error', 'unknown error'))
            return js
        except Exception as ex:
            last = ex
            if 'bad key' in str(ex) or 'sign-in' in str(ex) or 'doGet' in str(ex): break   # retrying won't help
            time.sleep(3 * (i + 1))
    raise RuntimeError(f'Apps Script {action} failed: {last}')


def upload(path, qid, date):
    data = base64.b64encode(open(path, 'rb').read()).decode()
    return call('upload', id=qid, date=date, name=os.path.basename(path), mime=mimetypes.guess_type(path)[0] or 'application/octet-stream', data=data)
