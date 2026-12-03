"""Open apps_script/Index.html in headless Chrome at phone size with a mocked google.script.run; screenshot key screens."""
import json, sys
from playwright.sync_api import sync_playwright
book = json.load(open('/tmp/sheet.json')); head = book['Content'][0]
rows = [dict(zip(head, r)) for r in book['Content'][1:]]
for r in rows:
    r['IG Posted'] = False
for i, r in enumerate(rows[:3]):
    r['Status'] = 'READY'; r['Video File ID'] = f'file{i}'
rows[0]['Status'] = 'UPLOADED'; rows[0]['IG Posted'] = True; rows[0]['YouTube ID'] = 'abc'; rows[0]['YouTube Status'] = 'SCHEDULED 03 Dec 08:30'
for r in rows[3:6]: r['Status'] = 'BLOCKED'; r['Last Error'] = 'No custom animated stage yet for this puzzle type.'
data = {'rows': rows, 'today': '2026-12-03', 'ytAuto': False,
        'log': [{'time': '2026-12-03 02:05:11', 'id': 'BC-003', 'event': 'ready', 'detail': '39.7s, QC passed'},
                {'time': '2026-12-03 02:03:40', 'id': 'BC-004', 'event': 'blocked', 'detail': 'No custom animated stage yet'}]}
mock = """<script>window.__D=%s;window.google={script:{run:(function(){function R(){var s,f;var o={withSuccessHandler:function(h){s=h;return o},withFailureHandler:function(h){f=h;return o}};
['uiLogin','uiData','uiSave','uiYoutube','uiGenerate','uiGenerateDay'].forEach(function(n){o[n]=function(){var a=arguments;setTimeout(function(){
 if(n==='uiLogin'){a[0]==='4321'?s(true):f({message:'Wrong PIN'})} else if(n==='uiData'){s(JSON.parse(JSON.stringify(window.__D)))} else if(n==='uiGenerateDay'){s({ok:true,count:2})} else s({ok:true,status:'SCHEDULED'})},20);}});return o}
 return new Proxy({},{get:function(_,k){return R()[k]}})})()}};</script>""" % json.dumps(data)
html = open('apps_script/Index.html').read().replace('<head>', '<head>' + mock, 1)
open('/tmp/ui_test.html', 'w').write(html)
errs = []
with sync_playwright() as p:
    b = p.chromium.launch(executable_path='/usr/bin/google-chrome', args=['--no-sandbox'])
    pg = b.new_page(viewport={'width': 390, 'height': 844}, device_scale_factor=2)
    pg.on('pageerror', lambda e: errs.append(str(e))); pg.on('console', lambda m: m.type == 'error' and errs.append(m.text))
    pg.goto('file:///tmp/ui_test.html'); pg.screenshot(path='/tmp/ui_0_login.png')
    pg.fill('#pin', '1111'); pg.click('text=Open'); pg.wait_for_timeout(200); assert 'Wrong PIN' in pg.inner_text('#lerr')
    pg.fill('#pin', '4321'); pg.click('text=Open'); pg.wait_for_timeout(300)
    assert pg.locator('.card').count() == 4, 'today should show 4 cards (3 + test)'
    pg.screenshot(path='/tmp/ui_1_today.png')
    pg.on('dialog', lambda d: d.accept())
    pg.locator('text=Generate now').first.click(); pg.wait_for_timeout(200)
    assert 'QUEUED' in pg.inner_text('#main'), 'card should show QUEUED after Generate now'
    pg.screenshot(path='/tmp/ui_5_generate.png')
    pg.click('#t-cal'); pg.wait_for_timeout(150); pg.screenshot(path='/tmp/ui_2_cal.png')
    assert pg.locator('.list .item').count() == 61
    pg.click('#t-issues'); pg.wait_for_timeout(150); pg.screenshot(path='/tmp/ui_3_issues.png')
    assert pg.locator('.card').count() == 3
    pg.click('#t-today'); pg.wait_for_timeout(150); pg.locator('text=Details / edit').nth(1).click(); pg.wait_for_timeout(150)
    pg.screenshot(path='/tmp/ui_4_detail.png')
    pg.click('text=Save changes'); pg.wait_for_timeout(200)
    pg.locator('text=Copy IG caption').first.click(); pg.wait_for_timeout(100)
    pg.click('.daybar button >> nth=1'); pg.wait_for_timeout(150); assert 'BC-004' in pg.inner_text('#main')
    b.close()
print('UI checks passed; JS errors:', errs or 'none')
