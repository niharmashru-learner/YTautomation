"""Build the Google Sheet template (import into Google Sheets once).
Tabs: Content (one row per video), Ideas (future batches), Log, Settings.
Run: python3 tools/build_sheet.py -> data/Brain_Challenge_Google_Sheet.xlsx"""
import json, os, secrets
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.utils import get_column_letter

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
Q = {q['id']: q for q in json.load(open(os.path.join(ROOT, 'data', 'questions.json'), encoding='utf-8'))['questions']}
CAL = json.load(open(os.path.join(ROOT, 'data', 'calendar.json'), encoding='utf-8'))['entries']

COLUMNS = ['ID', 'Date', 'Day', 'Slot', 'Publish At', 'Category', 'Difficulty', 'Hook', 'Question', 'Option A', 'Option B',
           'Option C', 'Option D', 'Answer', 'Answer Text', 'Explanation', 'YT Title', 'YT Description', 'YT Tags',
           'YT Hashtags', 'Thumbnail Text', 'IG Caption', 'IG Hashtags', 'Cover Text', 'Status', 'Video Link',
           'Video File ID', 'Thumbnail Link', 'Cover Link', 'Subtitles Link', 'YouTube ID', 'YouTube Status',
           'IG Posted', 'Last Error', 'Updated At', 'Notes']
WIDTH = {'ID': 9, 'Date': 11, 'Day': 6, 'Slot': 7, 'Publish At': 22, 'Question': 50, 'Explanation': 50, 'YT Title': 45,
         'YT Description': 60, 'YT Tags': 40, 'IG Caption': 60, 'Status': 12, 'Video Link': 30, 'Last Error': 30, 'Hook': 36}
HF = Font(name='Arial', bold=True, color='FFFFFF'); HFILL = PatternFill('solid', fgColor='1A1A1A'); BF = Font(name='Arial', size=10)


def header(ws, cols):
    ws.append(cols)
    for c in ws[1]: c.font, c.fill = HF, HFILL
    ws.freeze_panes = 'B2'


wb = Workbook(); ws = wb.active; ws.title = 'Content'; header(ws, COLUMNS)
for e in CAL:
    q = Q[e['question_id']]; o = {x['key']: x['text'] for x in q['options']}; yt = q['seo']['youtube']; ig = q['seo']['instagram']
    row = {'ID': q['id'], 'Date': e['date'], 'Day': e['day'], 'Slot': e['publish_time_ist'], 'Publish At': e['publish_at'],
           'Category': q['category'], 'Difficulty': q['difficulty'], 'Hook': q['hook'], 'Question': q['question'],
           'Option A': o['A'], 'Option B': o['B'], 'Option C': o['C'], 'Option D': o['D'], 'Answer': q['answer_key'],
           'Answer Text': q['answer_text'], 'Explanation': q['explanation'], 'YT Title': yt['title'],
           'YT Description': yt['description'], 'YT Tags': ', '.join(yt['tags']), 'YT Hashtags': ' '.join(yt['hashtags']),
           'Thumbnail Text': yt['thumbnail_text'], 'IG Caption': ig['caption'], 'IG Hashtags': ' '.join(ig['hashtags']),
           'Cover Text': ig['cover_text'], 'Status': 'PENDING', 'IG Posted': False, 'YouTube Status': '',
           'Notes': 'TEST video: checks the whole system. YouTube upload stays private. Delete this row after testing.' if q['id'].startswith('TEST') else ''}
    ws.append([row.get(c, '') for c in COLUMNS])
for i, c in enumerate(COLUMNS, 1):
    ws.column_dimensions[get_column_letter(i)].width = WIDTH.get(c, 14)
    for cell in ws[get_column_letter(i)][1:]:
        cell.font = BF; cell.alignment = Alignment(vertical='top', wrap_text=c in ('Question', 'Explanation', 'YT Description', 'IG Caption'))
        if c in ('Date', 'Slot', 'Publish At'): cell.number_format = '@'   # keep as text
st_col = get_column_letter(COLUMNS.index('Status') + 1)
dv = DataValidation(type='list', formula1='"PENDING,QUEUED,READY,FAILED,RETRY,BLOCKED,UPLOADED"', allow_blank=True)
ws.add_data_validation(dv); dv.add(f'{st_col}2:{st_col}1000')

wi = wb.create_sheet('Ideas'); header(wi, ['Idea / Question', 'Answer (if known)', 'Notes', 'Added On', 'Batch Status'])
for c, w in zip('ABCDE', (70, 25, 40, 14, 16)): wi.column_dimensions[c].width = w
wi.append(['(Next batch: add up to 60 ideas here, then ask Claude to verify and produce them)', '', '', '', ''])

wl = wb.create_sheet('Log'); header(wl, ['Time', 'ID', 'Event', 'Detail'])
for c, w in zip('ABCD', (22, 10, 18, 90)): wl.column_dimensions[c].width = w

wsx = wb.create_sheet('Settings'); header(wsx, ['Key', 'Value', 'What it does'])
for k, v, d in (
        ('API_KEY', '', 'Filled automatically by setup(). Copy it into GitHub secret APPS_SCRIPT_KEY. Keep private.'),
        ('APP_PIN', '', 'Set a 4 to 8 digit PIN. Needed to open the app page.'),
        ('DRIVE_FOLDER', 'Brain Challenge Videos', 'Google Drive folder for videos (one subfolder per date).'),
        ('YT_AUTO_UPLOAD', 'FALSE', 'TRUE = upload each finished video to YouTube automatically.'),
        ('YT_MODE', 'scheduled', 'scheduled = private until its slot time, then YouTube publishes it. public / unlisted / private = upload straight away like that.'),
        ('YT_CATEGORY_ID', '27', '27 = Education.'),
        ('TIMEZONE', 'Asia/Kolkata', 'Used for dates and times.'),
        ('GITHUB_REPO', '', 'For the Generate now button: your repo, e.g. yourname/brain-challenge'),
        ('GITHUB_TOKEN', '', 'For the Generate now button: fine-grained token, this repo only, permission Actions: Read and write.'),
        ('GITHUB_BRANCH', 'main', 'Branch the workflow runs on.')):
    wsx.append([k, v, d])
for c, w in zip('ABC', (18, 40, 90)): wsx.column_dimensions[c].width = w
for r in wsx.iter_rows(min_row=2):
    for c in r: c.number_format = '@'

out = os.path.join(ROOT, 'data', 'Brain_Challenge_Google_Sheet.xlsx'); wb.save(out); print('saved', out, len(CAL), 'rows')
