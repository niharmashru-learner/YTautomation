/**
 * Brain Challenge: Google Sheet + Drive + YouTube backend, and the mobile app page.
 * Paste into Extensions > Apps Script of the Brain Challenge sheet (with Index.html).
 * One-time: run setup(), then Deploy > New deployment > Web app (Execute as: Me, Who has access: Anyone).
 */
var CONTENT = 'Content', LOG = 'Log', SETTINGS = 'Settings';
var UI_EDITABLE = ['Date', 'Slot', 'YT Title', 'YT Description', 'YT Tags', 'YT Hashtags', 'Thumbnail Text', 'IG Caption',
                   'IG Hashtags', 'Cover Text', 'Notes', 'IG Posted', 'Status'];
var UI_STATUSES = ['RETRY', 'UPLOADED', 'READY'];
var WORKFLOW = 'daily-render.yml';

/* ---------------- one-time setup ---------------- */
function setup() {
  var s = settings_();
  if (!s.API_KEY) setSetting_('API_KEY', Utilities.getUuid().replace(/-/g, '') + Utilities.getUuid().replace(/-/g, '').slice(0, 8));
  rootFolder_();
  log_('', 'setup', 'API key ready, Drive folder ready');
  return 'Setup done. Copy API_KEY from the Settings tab into GitHub secret APPS_SCRIPT_KEY. Set APP_PIN too.';
}

/* ---------------- helpers ---------------- */
function ss_() { return SpreadsheetApp.getActiveSpreadsheet(); }
function sheet_(n) { var sh = ss_().getSheetByName(n); if (!sh) throw new Error('Missing tab: ' + n); return sh; }
function settings_() {
  var v = sheet_(SETTINGS).getDataRange().getValues(), o = {};
  for (var i = 1; i < v.length; i++) if (v[i][0]) o[String(v[i][0]).trim()] = String(v[i][1]).trim();
  return o;
}
function setSetting_(key, value) {
  var sh = sheet_(SETTINGS), v = sh.getDataRange().getValues();
  for (var i = 1; i < v.length; i++) if (String(v[i][0]).trim() === key) { sh.getRange(i + 1, 2).setNumberFormat('@').setValue(value); return; }
  sh.appendRow([key, value, '']);
}
function tz_() { return settings_().TIMEZONE || 'Asia/Kolkata'; }
function norm_(h, v) {
  if (v instanceof Date) {
    if (h === 'Date') return Utilities.formatDate(v, tz_(), 'yyyy-MM-dd');
    if (h === 'Slot') return Utilities.formatDate(v, tz_(), 'HH:mm');
    return Utilities.formatDate(v, tz_(), "yyyy-MM-dd'T'HH:mm:ssXXX");
  }
  return v;
}
function table_() {
  var sh = sheet_(CONTENT), v = sh.getDataRange().getValues(), head = v[0].map(String);
  var rows = [];
  for (var r = 1; r < v.length; r++) {
    if (!v[r][0]) continue;
    var o = { _row: r + 1 };
    for (var c = 0; c < head.length; c++) o[head[c]] = norm_(head[c], v[r][c]);
    rows.push(o);
  }
  return { sh: sh, head: head, rows: rows };
}
function find_(id) {
  var t = table_();
  for (var i = 0; i < t.rows.length; i++) if (String(t.rows[i].ID) === String(id)) return { t: t, row: t.rows[i] };
  throw new Error('Unknown ID ' + id);
}
function setFields_(id, fields) {
  var f = find_(id), t = f.t;
  Object.keys(fields).forEach(function (k) {
    var c = t.head.indexOf(k);
    if (c < 0) throw new Error('Unknown column ' + k);
    t.sh.getRange(f.row._row, c + 1).setValue(fields[k]);
  });
  var u = t.head.indexOf('Updated At');
  if (u >= 0) t.sh.getRange(f.row._row, u + 1).setValue(Utilities.formatDate(new Date(), tz_(), 'yyyy-MM-dd HH:mm'));
}
function log_(id, event, detail) {
  try { sheet_(LOG).appendRow([Utilities.formatDate(new Date(), tz_(), 'yyyy-MM-dd HH:mm:ss'), id || '', event, String(detail || '').slice(0, 2000)]); } catch (e) {}
}
function json_(o) { return ContentService.createTextOutput(JSON.stringify(o)).setMimeType(ContentService.MimeType.JSON); }
function rootFolder_() {
  var name = settings_().DRIVE_FOLDER || 'Brain Challenge Videos', it = DriveApp.getFoldersByName(name);
  return it.hasNext() ? it.next() : DriveApp.createFolder(name);
}
function subFolder_(parent, name) {
  var it = parent.getFoldersByName(name);
  return it.hasNext() ? it.next() : parent.createFolder(name);
}
function checkKey_(k) { var s = settings_(); return s.API_KEY && k === s.API_KEY; }

/* ---------------- web entry points ---------------- */
function doGet(e) {
  var p = (e && e.parameter) || {};
  if (p.api) {
    if (!checkKey_(p.key)) return json_({ ok: false, error: 'bad key' });
    try { return json_(api_(p.api, p)); } catch (err) { log_(p.id, 'api_error', err); return json_({ ok: false, error: String(err) }); }
  }
  return HtmlService.createHtmlOutputFromFile('Index').setTitle('Brain Challenge')
    .addMetaTag('viewport', 'width=device-width, initial-scale=1, viewport-fit=cover')
    .setXFrameOptionsMode(HtmlService.XFrameOptionsMode.ALLOWALL);
}
function doPost(e) {
  var b;
  try { b = JSON.parse(e.postData.contents); } catch (err) { return json_({ ok: false, error: 'bad json' }); }
  if (!checkKey_(b.key)) return json_({ ok: false, error: 'bad key' });
  var lock = LockService.getScriptLock(); lock.waitLock(30000);
  try { return json_(api_(b.action, b)); }
  catch (err) { log_(b.id, 'api_error', err); return json_({ ok: false, error: String(err) }); }
  finally { lock.releaseLock(); }
}

/* ---------------- API used by GitHub ---------------- */
function api_(action, b) {
  switch (action) {
    case 'ping': return { ok: true, time: new Date().toISOString() };
    case 'rows': return { ok: true, rows: table_().rows.filter(function (r) { return !b.date || r.Date === b.date; }) };
    case 'retries': return { ok: true, ids: table_().rows.filter(function (r) { return String(r.Status).toUpperCase() === 'RETRY'; }).map(function (r) { return r.ID; }) };
    case 'upload': return upload_(b);
    case 'status': setFields_(b.id, b.fields || {}); if (b.event) log_(b.id, b.event, b.detail); return { ok: true };
    case 'youtube': return youtube_(b.id, false);
    case 'log': log_(b.id, b.event, b.detail); return { ok: true };
  }
  throw new Error('unknown action ' + action);
}

function upload_(b) {
  if (!b.name || !b.data || !b.date) throw new Error('upload needs name, date, data');
  var folder = subFolder_(rootFolder_(), b.date);
  var old = folder.getFilesByName(b.name);
  while (old.hasNext()) old.next().setTrashed(true);            // regenerated video replaces the old file
  var blob = Utilities.newBlob(Utilities.base64Decode(b.data), b.mime || 'application/octet-stream', b.name);
  var file = folder.createFile(blob);
  return { ok: true, id: file.getId(), url: file.getUrl(), download: 'https://drive.google.com/uc?export=download&id=' + file.getId(), size: file.getSize() };
}

/* Publish time always comes from the Date + Slot columns, so editing them in the Sheet or app reschedules. */
function publishTime_(r) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(String(r.Date)) || !/^\d{1,2}:\d{2}$/.test(String(r.Slot))) return null;
  return Utilities.parseDate(r.Date + ' ' + r.Slot, tz_(), 'yyyy-MM-dd HH:mm');
}
function syncPublishAt_(id) {
  var r = find_(id).row, w = publishTime_(r);
  if (w) setFields_(id, { 'Publish At': Utilities.formatDate(w, tz_(), "yyyy-MM-dd'T'HH:mm:ssXXX") });
}
/* Runs automatically when you edit the Sheet by hand: keeps Publish At in step with Date/Slot. */
function onEdit(e) {
  try {
    var sh = e.range.getSheet(); if (sh.getName() !== CONTENT || e.range.getRow() < 2) return;
    var head = sh.getRange(1, 1, 1, sh.getLastColumn()).getValues()[0].map(String);
    var col = head[e.range.getColumn() - 1];
    if (col !== 'Date' && col !== 'Slot') return;
    var id = sh.getRange(e.range.getRow(), 1).getValue();
    if (id) syncPublishAt_(id);
  } catch (err) {}
}

/* ---------------- YouTube (optional) ---------------- */
function youtube_(id, manual) {
  var s = settings_(), r = find_(id).row;
  if (!manual && String(s.YT_AUTO_UPLOAD).toUpperCase() !== 'TRUE') return { ok: true, skipped: 'YT_AUTO_UPLOAD is off' };
  if (r['YouTube ID']) return { ok: true, skipped: 'already uploaded', youtubeId: r['YouTube ID'] };   // never upload twice
  if (!r['Video File ID']) throw new Error('no video file yet');
  var mode = (s.YT_MODE || 'scheduled').toLowerCase();
  var status = { selfDeclaredMadeForKids: false, embeddable: true };
  var when = publishTime_(r);
  if (mode === 'scheduled' && when && when.getTime() > Date.now() + 10 * 60 * 1000) {
    status.privacyStatus = 'private'; status.publishAt = when.toISOString();
  } else {
    status.privacyStatus = (mode === 'scheduled') ? 'public' : mode;
  }
  if (/^TEST/i.test(String(r.ID))) status = { selfDeclaredMadeForKids: false, embeddable: true, privacyStatus: 'private' };   // test videos never go public
  var tags = String(r['YT Tags'] || '').split(',').map(function (x) { return x.trim(); }).filter(String);
  var total = 0; tags = tags.filter(function (x) { total += x.length + 3; return total < 480; });
  var resource = {
    snippet: { title: String(r['YT Title']).slice(0, 100), description: String(r['YT Description']).slice(0, 4900),
               tags: tags, categoryId: s.YT_CATEGORY_ID || '27' },
    status: status
  };
  try {
    var v = YouTube.Videos.insert(resource, 'snippet,status', DriveApp.getFileById(r['Video File ID']).getBlob());
    var label = status.publishAt ? 'SCHEDULED ' + Utilities.formatDate(when, tz_(), 'dd MMM HH:mm') : status.privacyStatus.toUpperCase();
    setFields_(id, { 'YouTube ID': v.id, 'YouTube Status': label });
    log_(id, 'youtube', label + ' https://youtu.be/' + v.id);
    return { ok: true, youtubeId: v.id, status: label };
  } catch (err) {
    setFields_(id, { 'YouTube Status': 'ERROR' }); log_(id, 'youtube_error', err);
    return { ok: false, error: String(err) };
  }
}

/* ---------------- functions called by the app page (google.script.run) ---------------- */
function checkPin_(pin) {
  var p = settings_().APP_PIN;
  if (!p) throw new Error('Set APP_PIN in the Settings tab first.');
  if (String(pin) !== p) throw new Error('Wrong PIN');
}
function uiLogin(pin) { checkPin_(pin); return true; }
function uiData(pin) {
  checkPin_(pin);
  var s = settings_();
  var keep = ['ID', 'Date', 'Day', 'Slot', 'Category', 'Difficulty', 'Hook', 'Question', 'Option A', 'Option B', 'Option C',
              'Option D', 'Answer', 'Answer Text', 'Explanation', 'YT Title', 'YT Description', 'YT Tags', 'YT Hashtags',
              'Thumbnail Text', 'IG Caption', 'IG Hashtags', 'Cover Text', 'Status', 'Video Link', 'Video File ID',
              'Thumbnail Link', 'Cover Link', 'YouTube ID', 'YouTube Status', 'IG Posted', 'Last Error', 'Updated At', 'Notes'];
  var rows = table_().rows.map(function (r) { var o = {}; keep.forEach(function (k) { o[k] = r[k] === undefined ? '' : r[k]; }); return o; });
  var logv = sheet_(LOG).getDataRange().getValues().slice(1).slice(-40).reverse();
  return { rows: rows, today: Utilities.formatDate(new Date(), tz_(), 'yyyy-MM-dd'), ytAuto: String(s.YT_AUTO_UPLOAD).toUpperCase() === 'TRUE',
           log: logv.map(function (l) { return { time: String(l[0]), id: l[1], event: l[2], detail: l[3] }; }) };
}
function uiSave(pin, id, fields) {
  checkPin_(pin);
  var clean = {};
  Object.keys(fields || {}).forEach(function (k) {
    if (UI_EDITABLE.indexOf(k) < 0) throw new Error('Field not editable from the app: ' + k);
    if (k === 'Status' && UI_STATUSES.indexOf(String(fields[k])) < 0) throw new Error('Status can only be set to ' + UI_STATUSES.join(', '));
    if (k === 'Date' && !/^\d{4}-\d{2}-\d{2}$/.test(String(fields[k]))) throw new Error('Date must look like 2026-12-04');
    if (k === 'Slot' && !/^([01]?\d|2[0-3]):[0-5]\d$/.test(String(fields[k]))) throw new Error('Time must look like 08:30');
    clean[k] = fields[k];
  });
  setFields_(id, clean);
  if ('Date' in clean || 'Slot' in clean) syncPublishAt_(id);
  log_(id, 'edited_in_app', Object.keys(clean).join(', '));
  return true;
}
function uiYoutube(pin, id) { checkPin_(pin); return youtube_(id, true); }

/* ---------------- "Generate now": start the GitHub render immediately ---------------- */
function dispatch_(inputs) {
  var s = settings_();
  if (!s.GITHUB_REPO || !s.GITHUB_TOKEN) throw new Error('Add GITHUB_REPO and GITHUB_TOKEN in the Settings tab first.');
  var res = UrlFetchApp.fetch('https://api.github.com/repos/' + s.GITHUB_REPO + '/actions/workflows/' + WORKFLOW + '/dispatches', {
    method: 'post', contentType: 'application/json', muteHttpExceptions: true,
    headers: { Authorization: 'Bearer ' + s.GITHUB_TOKEN, Accept: 'application/vnd.github+json', 'X-GitHub-Api-Version': '2022-11-28' },
    payload: JSON.stringify({ ref: s.GITHUB_BRANCH || 'main', inputs: inputs })
  });
  if (res.getResponseCode() !== 204) throw new Error('GitHub refused (' + res.getResponseCode() + '): ' + res.getContentText().slice(0, 200));
}
function recentlyQueued_(r) {
  if (String(r.Status) !== 'QUEUED' || !r['Updated At']) return false;
  var t = Utilities.parseDate(String(r['Updated At']), tz_(), 'yyyy-MM-dd HH:mm');
  return Date.now() - t.getTime() < 20 * 60 * 1000;          // a render normally finishes within 20 min
}
function uiGenerate(pin, id) {
  checkPin_(pin);
  var r = find_(id).row;
  if (recentlyQueued_(r)) throw new Error('Already generating ' + id + '. Wait a few minutes, then refresh.');
  dispatch_({ ids: String(id), force: true });
  setFields_(id, { Status: 'QUEUED', 'Last Error': '' }); log_(id, 'generate_now', 'started from app');
  return { ok: true };
}
function uiGenerateDay(pin, date) {
  checkPin_(pin);
  if (!/^\d{4}-\d{2}-\d{2}$/.test(String(date))) throw new Error('Bad date');
  var rows = table_().rows.filter(function (r) { return r.Date === date; });
  if (!rows.length) throw new Error('Nothing scheduled on ' + date);
  var todo = rows.filter(function (r) {
    var done = ['READY', 'UPLOADED'].indexOf(String(r.Status)) >= 0 && String(r['Video File ID'] || '').trim();
    return !done && !recentlyQueued_(r);
  });
  if (!todo.length) return { ok: true, skipped: 'All videos for this day are already ready.' };
  dispatch_({ ids: todo.map(function (r) { return r.ID; }).join(','), force: true });
  todo.forEach(function (r) { setFields_(r.ID, { Status: 'QUEUED', 'Last Error': '' }); });
  log_('', 'generate_day', date + ': ' + todo.map(function (r) { return r.ID; }).join(', '));
  return { ok: true, count: todo.length };
}
