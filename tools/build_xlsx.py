"""Write the approved workbook from data/*.json. Run after build_content.py."""
import json, os, sys
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
D = lambda n: json.load(open(os.path.join(ROOT, 'data', n), encoding='utf-8'))
Q = {q['id']: q for q in D('questions.json')['questions']}
CAL = D('calendar.json')['entries']
AUD = D('audit_log.json')['entries']
META = D('questions.json')['meta']

INK, COBALT, ORANGE, IVORY = '1A1A1A', '1F4FD8', 'F26B1D', 'FBF7EE'
HF = Font(name='Arial', bold=True, color='FFFFFF', size=10)
HFILL = PatternFill('solid', fgColor=INK)
BF = Font(name='Arial', size=10, color=INK)
WRAP = Alignment(wrap_text=True, vertical='top')
THIN = Border(bottom=Side(style='thin', color='D9D4C7'))
TIERFILL = {'S1': PatternFill('solid', fgColor='FFFFFF'), 'S2': PatternFill('solid', fgColor='EEF2FD'),
            'S3': PatternFill('solid', fgColor='FDEFE6')}


def sheet(wb, title, headers, rows, widths, fills=None):
    ws = wb.create_sheet(title)
    ws.append(headers)
    for c in ws[1]:
        c.font, c.fill, c.alignment = HF, HFILL, Alignment(wrap_text=True, vertical='center')
    for i, r in enumerate(rows):
        ws.append(r)
        for c in ws[ws.max_row]:
            c.font, c.alignment, c.border = BF, WRAP, THIN
            if fills: c.fill = fills[i]
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = 'A2'
    ws.auto_filter.ref = ws.dimensions
    ws.row_dimensions[1].height = 30
    return ws


wb = Workbook(); wb.remove(wb.active)

# Summary
ws = wb.create_sheet('Summary')
lines = [
    ('Brain Challenge: approved 20-day content plan', Font(name='Arial', bold=True, size=16, color=INK)),
    (f"Generated {META['generated_at']} · Timezone Asia/Kolkata (IST) · {META['start_date']} to day 20", BF),
    ('', BF),
    ('Audit result', Font(name='Arial', bold=True, size=12, color=COBALT)),
    (f"Original questions audited: 60", BF),
    (f"Kept (reworded, re-graded or re-slotted): {META['counts']['kept']}", BF),
    (f"Replaced: {META['counts']['replaced']}, including 3 with real errors (Q001 wrong explanation, Q004 logically broken, Q047 wrong answer)", BF),
    ('Every answer is recomputed by tools/verify_bank.py (brute force / exact fractions / simulation). The 6 verbal-reasoning answers were checked by hand.', BF),
    ('', BF),
    ('Sheets', Font(name='Arial', bold=True, size=12, color=COBALT)),
    ('Calendar: date-wise schedule, 3 slots/day, production status', BF),
    ('Question Bank: question, options, answer, explanation, narration script, verification', BF),
    ('SEO YouTube / SEO Instagram: full metadata per video', BF),
    ('Audit Log: verdict and reason for each of the 60 original questions', BF),
    ('Design + System Rules: brand and pipeline rules (from the original workbook, updated)', BF),
    ('', BF),
    ('Source of truth: data/questions.json, data/calendar.json and data/audit_log.json in the repository. This workbook is generated from them.', Font(name='Arial', italic=True, size=10, color='666666')),
]
for t, f in lines:
    ws.append([t]); ws.cell(ws.max_row, 1).font = f
ws.column_dimensions['A'].width = 130

rows, fills = [], []
for c in CAL:
    q = Q[c['question_id']]
    rows.append([c['date'], f"Day {c['day']}", c['publish_time_ist'] + ' IST', c['theme'], q['id'], q['difficulty'],
                 q['difficulty_score'], q['category'], q['hook'], q['seo']['youtube']['title'], q['source'],
                 c['production_status']])
    fills.append(TIERFILL[c['slot']])
sheet(wb, 'Calendar', ['Date', 'Day', 'Publish Slot', 'Slot Theme', 'Question ID', 'Difficulty', 'Score (1–10)',
                       'Category', 'Opening Hook', 'YouTube Title', 'Source', 'Production Status'],
      rows, [12, 7, 12, 20, 11, 11, 9, 22, 40, 50, 14, 16], fills)

rows = []
for c in CAL:
    q = Q[c['question_id']]
    o = {x['key']: x['text'] for x in q['options']}
    rows.append([q['id'], c['date'], c['publish_time_ist'], q['category'], q['difficulty'], q['question'],
                 o['A'], o['B'], o['C'], o['D'], q['answer_key'], q['answer_text'], q['explanation'],
                 q['narration']['question'], q['narration']['explanation'], q['visual'],
                 f"{q['verification']['method']} ({q['verification']['check']})", q['verification']['status'],
                 q['original_id'] or '—'])
sheet(wb, 'Question Bank', ['ID', 'Date', 'Slot', 'Category', 'Difficulty', 'Question (on screen)', 'Option A',
                            'Option B', 'Option C', 'Option D', 'Answer', 'Answer Text', 'Explanation (on screen)',
                            'Voiceover: Question', 'Voiceover: Explanation', 'Visual', 'Verification',
                            'Status', 'Original ID'],
      rows, [9, 11, 7, 18, 10, 50, 14, 14, 14, 14, 7, 18, 50, 50, 50, 10, 22, 11, 9])

rows = [[q['id'], q['seo']['youtube']['title'], len(q['seo']['youtube']['title']), q['seo']['youtube']['description'],
         ' '.join(q['seo']['youtube']['hashtags']), ', '.join(q['seo']['youtube']['tags']),
         q['seo']['youtube']['thumbnail_text']] for q in (Q[c['question_id']] for c in CAL)]
sheet(wb, 'SEO YouTube', ['ID', 'Title', 'Title Length', 'Description', 'Hashtags', 'Tags', 'Thumbnail Text'],
      rows, [9, 50, 8, 80, 40, 60, 20])

rows = [[q['id'], q['seo']['instagram']['caption'], ' '.join(q['seo']['instagram']['hashtags']),
         q['seo']['instagram']['cover_text']] for q in (Q[c['question_id']] for c in CAL)]
sheet(wb, 'SEO Instagram', ['ID', 'Caption', 'Hashtags', 'Reel Cover Text'], rows, [9, 90, 60, 20])

rows = [[a['original_id'], a['verdict'], a['issue'], a['reason'], a['now_id'], a['now_slot'], a['now_question']]
        for a in AUD]
fl = [PatternFill('solid', fgColor='FDE2E0') if 'WRONG' in a['issue'] or 'broken' in a['issue'].lower() or 'Incorrect' in a['issue']
      else (PatternFill('solid', fgColor='E8F1E4') if a['verdict'] == 'KEEP' else PatternFill('solid', fgColor='FFFFFF'))
      for a in AUD]
sheet(wb, 'Audit Log', ['Original ID', 'Verdict', 'Issue', 'Reason', 'Now Used As', 'Scheduled', 'Question Now In That Slot'],
      rows, [11, 10, 28, 80, 11, 18, 70], fl)

rules = [
    ('Design', 'v3 "cinematic motion" (approved 3 Dec 2026): deep charcoal gradient, ivory text, orange / cobalt / yellow accents, faint dot grid, slowly rotating corner arcs.'),
    ('Never on screen', 'No publishing times or slot names (08:30, 13:30, 18:30, IST, Quick Curiosity, Analytical, Prime-Time). Checked automatically.'),
    ('Language', 'English voiceover (Kokoro af_heart) and English subtitles; numbers and key words highlighted in yellow.'),
    ('Layout', '1080x1920, 30 fps. Content fills y 250 to 1530; subtitles at y 1585; top progress bar; small wordmark only.'),
    ('Structure', 'Visual hook in the first second, puzzle animated as it is read, slide-in options, 5 s countdown ring, count-up reveal, animated explanation, comment CTA. 30 to 45 s.'),
    ('Animation', 'Every puzzle type gets its own animated stage (speed: car journey; sequence: flipping tiles + gap arcs; potato: draining tank). Puzzles without one fall back to kinetic typography and are flagged.'),
    ('Audio', 'Generated music bed ducked under voice, whoosh/pop/tick/chime SFX, two-pass loudnorm to about -14 LUFS, voice at least 15 dB over music.'),
    ('QC gates', 'Answer recomputed; specs; clean decode; loudness/peak; voice-over-music; no blank frames; motion present; no early reveal; no schedule labels; subtitles match script; spelling; thumbnails.'),
    ('Publishing', 'Files only. Manual upload. Internal schedule 08:30 / 13:30 / 18:30 IST is for automation only.'),
]
sheet(wb, 'Design + System Rules', ['Setting', 'Specification'], rules, [20, 120])

out = os.path.join(ROOT, 'data', 'Brain_Challenge_Approved_Calendar.xlsx')
wb.save(out); print('saved', out)
