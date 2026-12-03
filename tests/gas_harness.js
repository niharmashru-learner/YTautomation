// Runs apps_script/Code.gs unchanged inside Node with mocked Google services.
const fs = require('fs'), vm = require('vm'), assert = require('assert');
const book = JSON.parse(fs.readFileSync('/tmp/sheet.json', 'utf8'));
let uuid = 0, fileSeq = 0, ytCalls = [], fetches = [];
function Range(sh, r, c) { return { setValue(v) { while (sh.data.length < r) sh.data.push([]); sh.data[r-1][c-1] = v; return this; }, setNumberFormat() { return this; } }; }
function Sheet(name) { const sh = { data: book[name] }; return Object.assign(sh, {
  getDataRange() { return { getValues: () => sh.data.map(r => r.slice()) }; },
  getRange(r, c) { return Range(sh, r, c); }, appendRow(row) { sh.data.push(row); } }); }
const sheets = {}; Object.keys(book).forEach(n => sheets[n] = Sheet(n));
const folders = [];
function Folder(name) { const f = { name, files: [], subs: [] }; return Object.assign(f, {
  getFoldersByName(n) { const m = f.subs.filter(x => x.name === n); return iter(m); },
  createFolder(n) { const x = Folder(n); f.subs.push(x); return x; },
  getFilesByName(n) { return iter(f.files.filter(x => x.name === n && !x.trashed)); },
  createFile(blob) { const id = 'file' + (++fileSeq); const file = { id, name: blob.name, bytes: blob.bytes, trashed: false,
    getId: () => id, getUrl: () => 'https://drive.google.com/file/d/' + id + '/view', getSize: () => blob.bytes.length,
    setTrashed(v) { file.trashed = v; }, getBlob: () => blob }; f.files.push(file); return file; } }); }
function iter(a) { let i = 0; return { hasNext: () => i < a.length, next: () => a[i++] }; }
const ctx = {
  SpreadsheetApp: { getActiveSpreadsheet: () => ({ getSheetByName: n => sheets[n] || null }) },
  DriveApp: { getFoldersByName: n => iter(folders.filter(x => x.name === n)), createFolder: n => { const f = Folder(n); folders.push(f); return f; },
              getFileById: id => { for (const f of folders) for (const s of [f, ...f.subs]) for (const x of s.files) if (x.id === id) return x; throw new Error('no file'); } },
  Utilities: { getUuid: () => 'u' + (++uuid) + '-aaaa-bbbb-cccc-dddddddddddd', base64Decode: s => Buffer.from(s, 'base64'),
               newBlob: (bytes, mime, name) => ({ bytes, mime, name }),
               parseDate: (str, tz, fmt) => new Date(str.replace(' ', 'T') + ':00+05:30'),
               formatDate: (d, tz, fmt) => { const x = new Date(d.getTime() + 330 * 60000).toISOString();
                 if (fmt === 'yyyy-MM-dd') return x.slice(0, 10); if (fmt === 'HH:mm') return x.slice(11, 16);
                 if (fmt.indexOf("'T'") >= 0) return x.slice(0, 19) + '+05:30'; return x.slice(0, 16).replace('T', ' '); } },
  ContentService: { MimeType: { JSON: 'json' }, createTextOutput: t => ({ text: t, setMimeType() { return this; } }) },
  HtmlService: { XFrameOptionsMode: { ALLOWALL: 1 }, createHtmlOutputFromFile: n => ({ page: n, setTitle() { return this; }, addMetaTag() { return this; }, setXFrameOptionsMode() { return this; } }) },
  LockService: { getScriptLock: () => ({ waitLock() {}, releaseLock() {} }) },
  UrlFetchApp: { fetch: (url, opt) => { fetches.push({ url, opt }); return { getResponseCode: () => 204, getContentText: () => '' }; } },
  YouTube: { Videos: { insert: (res, part, blob) => { ytCalls.push({ res, part, size: blob.bytes.length }); return { id: 'yt' + ytCalls.length }; } } },
  console, Date, JSON, Math, String, Object, Array, Error
};
vm.createContext(ctx); vm.runInContext(fs.readFileSync('apps_script/Code.gs', 'utf8'), ctx);
const post = b => JSON.parse(ctx.doPost({ postData: { contents: JSON.stringify(b) } }).text);
const get = p => ctx.doGet({ parameter: p });
const row = id => { const d = sheets.Content.data, h = d[0]; const r = d.find(x => x[0] === id); const o = {}; h.forEach((k, i) => o[k] = r[i]); return o; };
const setting = (k, v) => { const d = sheets.Settings.data; d.find(x => x[0] === k)[1] = v; };
let n = 0; const ok = (c, m) => { assert.ok(c, m); n++; console.log('  ✓ ' + m); };

console.log('setup'); const msg = ctx.setup(); const KEY = sheets.Settings.data.find(x => x[0] === 'API_KEY')[1];
ok(KEY && KEY.length >= 32, 'setup() creates an API key'); ok(folders.length === 1 && folders[0].name === 'Brain Challenge Videos', 'setup() creates the Drive folder');
console.log('auth'); ok(post({ key: 'wrong', action: 'ping' }).error === 'bad key', 'wrong key rejected (POST)');
ok(JSON.parse(get({ api: 'rows', key: 'nope' }).text).error === 'bad key', 'wrong key rejected (GET)');
ok(post({ key: KEY, action: 'ping' }).ok, 'ping works with key');
console.log('rows'); const rows = JSON.parse(get({ api: 'rows', key: KEY, date: '2026-12-04' }).text).rows;
ok(rows.length === 3 && rows.map(r => r.Slot).join() === '08:30,13:30,18:30', 'rows for a date: 3 slots in order');
console.log('upload'); const data = Buffer.from('fake mp4 bytes').toString('base64');
const u1 = post({ key: KEY, action: 'upload', id: 'BC-001', date: '2026-12-03', name: 'BC-001.mp4', mime: 'video/mp4', data });
ok(u1.ok && u1.id && u1.download.includes(u1.id), 'upload saves file to Drive and returns links');
ok(folders[0].subs[0].name === '2026-12-03', 'file goes in a per-date subfolder');
const u2 = post({ key: KEY, action: 'upload', id: 'BC-001', date: '2026-12-03', name: 'BC-001.mp4', mime: 'video/mp4', data });
ok(folders[0].subs[0].files.filter(f => !f.trashed).length === 1 && u2.id !== u1.id, 're-upload replaces the old file (no duplicates)');
console.log('status'); ok(post({ key: KEY, action: 'status', id: 'BC-001', fields: { Status: 'READY', 'Video File ID': u2.id, 'Video Link': u2.url }, event: 'ready' }).ok, 'status update ok');
ok(row('BC-001').Status === 'READY' && row('BC-001')['Video File ID'] === u2.id && row('BC-001')['Updated At'], 'sheet row updated + timestamp');
ok(sheets.Log.data.length > 1, 'events written to Log tab');
ok(post({ key: KEY, action: 'status', id: 'BC-999', fields: { Status: 'READY' } }).error.includes('Unknown ID'), 'unknown ID rejected');
ok(post({ key: KEY, action: 'status', id: 'BC-001', fields: { Bogus: 1 } }).error.includes('Unknown column'), 'unknown column rejected');
console.log('retries'); post({ key: KEY, action: 'status', id: 'BC-005', fields: { Status: 'RETRY' } });
ok(JSON.stringify(post({ key: KEY, action: 'retries' }).ids) === '["BC-005"]', 'retry queue read back');
console.log('app page'); ok(get({}).page === 'Index', 'GET without api serves the app page');
assert.throws(() => ctx.uiLogin('1234'), /APP_PIN/); n++; console.log('  ✓ app refuses to open until APP_PIN is set');
setting('APP_PIN', '4321'); assert.throws(() => ctx.uiLogin('1111'), /Wrong PIN/); n++; console.log('  ✓ wrong PIN rejected');
ok(ctx.uiLogin('4321') === true, 'correct PIN accepted');
const ud = ctx.uiData('4321'); ok(ud.rows.length === 61 && ud.today && Array.isArray(ud.log), 'uiData returns 61 rows (60 + test), today, log');
ok(ctx.uiSave('4321', 'BC-002', { 'YT Title': 'New title', 'IG Posted': true }) === true && row('BC-002')['YT Title'] === 'New title', 'app can edit SEO fields');
assert.throws(() => ctx.uiSave('4321', 'BC-002', { 'Answer': 'A' }), /not editable/); n++; console.log('  ✓ app cannot change answers/questions');
assert.throws(() => ctx.uiSave('4321', 'BC-002', { Status: 'READY ' + 'x' }), /Status can only/); n++; console.log('  ✓ app status limited to RETRY/UPLOADED/READY');
console.log('youtube'); ok(post({ key: KEY, action: 'youtube', id: 'BC-001' }).skipped === 'YT_AUTO_UPLOAD is off', 'auto-upload off by default');
setting('YT_AUTO_UPLOAD', 'TRUE');
const fd = new Date(Date.now() + 86400000 + 330 * 60000).toISOString().slice(0, 10);
const r1 = sheets.Content.data.find(x => x[0] === 'BC-001'); r1[1] = fd; r1[3] = '08:30';
const future = fd + 'T08:30:00+05:30';
const y1 = post({ key: KEY, action: 'youtube', id: 'BC-001' });
ok(y1.ok && y1.youtubeId === 'yt1' && ytCalls[0].res.status.privacyStatus === 'private' && ytCalls[0].res.status.publishAt === new Date(future).toISOString(), 'scheduled upload: private + publishAt slot time');
ok(ytCalls[0].res.status.selfDeclaredMadeForKids === false && ytCalls[0].res.snippet.title.length <= 100, 'made-for-kids flag + title length ok');
ok(row('BC-001')['YouTube ID'] === 'yt1' && /SCHEDULED/.test(row('BC-001')['YouTube Status']), 'YouTube ID written to sheet');
ok(post({ key: KEY, action: 'youtube', id: 'BC-001' }).skipped === 'already uploaded' && ytCalls.length === 1, 'never uploads the same video twice');
ok(ctx.uiYoutube('4321', 'BC-001').skipped === 'already uploaded', 'manual button also blocked from duplicates');
const y3 = (setting('YT_AUTO_UPLOAD','TRUE'), post({ key: KEY, action: 'youtube', id: 'BC-003' }));
ok(y3.error && y3.error.includes('no video file'), 'no upload attempted before the video exists');
console.log('time changes');
const tmr = new Date(Date.now() + 2 * 86400000 + 330 * 60000).toISOString().slice(0, 10);
const c = sheets.Content.data, H = c[0], ri = c.findIndex(x => x[0] === 'BC-006');
c[ri][H.indexOf('Video File ID')] = 'file2';
ok(ctx.uiSave('4321', 'BC-006', { Date: tmr, Slot: '10:15' }) === true, 'app can change date + time');
ok(row('BC-006')['Publish At'].startsWith(tmr + 'T10:15'), 'Publish At follows the new date/time');
assert.throws(() => ctx.uiSave('4321', 'BC-006', { Slot: '25:99' }), /Time must/); n++; console.log('  ✓ bad time rejected');
assert.throws(() => ctx.uiSave('4321', 'BC-006', { Date: '4 Dec' }), /Date must/); n++; console.log('  ✓ bad date rejected');
const yt6 = post({ key: KEY, action: 'youtube', id: 'BC-006' });
ok(yt6.ok && ytCalls[ytCalls.length - 1].res.status.publishAt === new Date(tmr + 'T10:15:00+05:30').toISOString(), 'YouTube schedules at the NEW time (10:15 IST)');
c[ri][H.indexOf('Slot')] = '19:45';
ctx.onEdit({ range: { getSheet: () => ({ getName: () => 'Content', getRange: (r, cc, nr, nc) => nr ? { getValues: () => [H] } : { getValue: () => c[r - 1][cc - 1] }, getLastColumn: () => H.length }), getRow: () => ri + 1, getColumn: () => H.indexOf('Slot') + 1 } });
ok(row('BC-006')['Publish At'].startsWith(tmr + 'T19:45'), 'editing Slot directly in the Sheet updates Publish At (onEdit)');
console.log('test video');
const ti = c.findIndex(x => x[0] === 'TEST-001'); c[ti][H.indexOf('Video File ID')] = 'file2'; c[ti][1] = tmr; c[ti][3] = '12:00';
const yt7 = post({ key: KEY, action: 'youtube', id: 'TEST-001' }); const last = ytCalls[ytCalls.length - 1].res;
ok(yt7.ok && last.status.privacyStatus === 'private' && !last.status.publishAt, 'test videos stay private on YouTube (never scheduled public)');
ok(last.snippet.title.startsWith('[TEST]'), 'test video title marked [TEST]');
console.log('generate now');
assert.throws(() => ctx.uiGenerate('4321', 'BC-010'), /GITHUB_REPO/); n++; console.log('  ✓ asks for GitHub settings first');
setting('GITHUB_REPO', 'me/brain-challenge'); setting('GITHUB_TOKEN', 'tok');
ok(ctx.uiGenerate('4321', 'BC-010').ok && fetches.length === 1, 'Generate now calls GitHub once');
const body = JSON.parse(fetches[0].opt.payload);
ok(fetches[0].url.endsWith('/repos/me/brain-challenge/actions/workflows/daily-render.yml/dispatches') && body.inputs.ids === 'BC-010' && body.inputs.force === true && body.ref === 'main', 'correct workflow, ID and force flag');
ok(fetches[0].opt.headers.Authorization === 'Bearer tok', 'token sent as Bearer');
ok(row('BC-010').Status === 'QUEUED', 'row marked QUEUED');
assert.throws(() => ctx.uiGenerate('4321', 'BC-010'), /Already generating/); n++; console.log('  ✓ double-tap protection (no duplicate runs)');
const dRows = sheets.Content.data.filter(x => x[1] === '2026-12-08').map(x => x[0]);
const g = ctx.uiGenerateDay('4321', '2026-12-08'); const b2 = JSON.parse(fetches[1].opt.payload);
ok(g.ok && g.count === 3 && b2.inputs.ids === dRows.join(','), 'Generate day sends all 3 IDs in one run');
dRows.forEach(id => post({ key: KEY, action: 'status', id, fields: { Status: 'READY', 'Video File ID': 'f-' + id } }));
ok(ctx.uiGenerateDay('4321', '2026-12-08').skipped && fetches.length === 2, 'Generate day skips a day that is already ready');
const d9 = sheets.Content.data.filter(x => x[1] === '2026-12-09').map(x => x[0]);
d9.forEach(id => post({ key: KEY, action: 'status', id, fields: { Status: 'UPLOADED' } }));     // marked by hand, no file
const g9 = ctx.uiGenerateDay('4321', '2026-12-09');
ok(g9.count === 3, 'UPLOADED/READY without a video file still gets generated');
console.log(`\n${n} checks passed`);
