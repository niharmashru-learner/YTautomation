"""Build approved content: data/*.json + the Excel workbook. Deterministic; safe to re-run.
Run: python3 tools/build_content.py"""
import json, os, sys, datetime as dt, re, collections
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, os.path.join(ROOT, 'content'))
from bank_src import QC, AC, PT
from audit_src import AUDIT

START = dt.date(2026, 12, 3)
TEST_DATE, TEST_TIME = '2026-12-03', '12:00'   # test video slot (change freely in the Sheet)
IST = '+05:30'
SLOTS = [  # (tier list, slot code, time, theme)
    (QC, 'S1', '08:30', 'Quick Curiosity'),
    (AC, 'S2', '13:30', 'Analytical Challenge'),
    (PT, 'S3', '18:30', 'Prime-Time Brain Test'),
]
LETTERS = 'ABCD'

CAT_KW = {
 'Counterintuitive maths': (['counterintuitive math', 'math puzzle', 'math riddle'], ['#MathPuzzle', '#Counterintuitive']),
 'Visual reasoning': (['visual puzzle', 'clock puzzle', 'visual reasoning'], ['#VisualPuzzle', '#ClockPuzzle']),
 'Probability': (['probability puzzle', 'probability paradox', 'math brain teaser'], ['#Probability', '#MathPuzzle']),
 'Pattern recognition': (['number pattern', 'sequence puzzle', 'what comes next'], ['#NumberPattern', '#IQTest']),
 'Spatial reasoning': (['spatial reasoning', 'visual puzzle', '3D puzzle'], ['#SpatialReasoning', '#VisualPuzzle']),
 'Real-world reasoning': (['critical thinking', 'cognitive bias', 'real world logic'], ['#CriticalThinking', '#CognitiveBias']),
 'Logical deduction': (['logic puzzle', 'deduction puzzle', 'liar puzzle'], ['#LogicPuzzle', '#Deduction']),
 'Strategy': (['strategy puzzle', 'game theory puzzle', 'interview puzzle'], ['#StrategyPuzzle', '#GameTheory']),
 'Visual counting': (['counting puzzle', 'how many squares', 'visual puzzle'], ['#CountingPuzzle', '#VisualPuzzle']),
 'Calendar logic': (['calendar puzzle', 'date logic', 'fun fact puzzle'], ['#CalendarPuzzle', '#LogicPuzzle']),
 'Number reasoning': (['number puzzle', 'math challenge', 'number theory puzzle'], ['#NumberPuzzle', '#MathChallenge']),
 'Optimization': (['optimization puzzle', 'interview puzzle', 'logic challenge'], ['#Optimization', '#InterviewPuzzle']),
 'Strategic decision-making': (['decision puzzle', 'probability game', 'strategy puzzle'], ['#DecisionMaking', '#Probability']),
 'Mystery deduction': (['mystery puzzle', 'detective puzzle', 'logic riddle'], ['#MysteryPuzzle', '#Detective']),
}
BASE_TAGS = ['brain teaser', 'logic puzzles', 'reasoning questions', 'analytical thinking', 'puzzle challenge', 'brain challenge']
SLOT_LINE = {'S1': 'Quick Curiosity', 'S2': 'Analytical Challenge', 'S3': 'Prime-Time Brain Test'}
DIFF_LABEL = lambda d: 'Accessible' if d <= 4 else 'Medium' if d <= 6 else 'Hard' if d <= 8 else 'Expert'


def one_line(q):
    return re.sub(r'\s*\n\s*', ' ', q).strip()


def seo(p, slot, n):
    kws, tags_h = CAT_KW[p['cat']]
    hashtags_yt = ['#Shorts', '#BrainTeaser', tags_h[0], tags_h[1], '#Puzzle']
    hashtags_ig = ['#brainteaser', '#puzzle', '#logicpuzzle', '#reasoning', '#thinkfast', '#iqtest',
                   tags_h[0].lower(), tags_h[1].lower(), '#reels', '#learnoninstagram']
    hashtags_ig = list(dict.fromkeys(hashtags_ig))
    yt_title = p['title'] if len(p['title']) <= 70 else p['title'][:67] + '…'
    desc = (f"{p['hook']}\n\n"
            f"{one_line(p['q'])}\n\n"
            f"Pause the video, work it out, and put your answer (A, B, C or D) in the comments before the reveal. "
            f"This {p['cat'].lower()} challenge is part of Brain Challenge, a daily series of reasoning puzzles that reward careful thinking. "
            f"If you enjoy {kws[0]}s, {kws[1]}s and analytical thinking, follow for the next one.\n\n"
            f"New puzzles every day.\n\n" + ' '.join(hashtags_yt))
    tags = list(dict.fromkeys(kws + BASE_TAGS + [p['cat'].lower(), 'shorts puzzle']))
    caption = (f"{p['hook']} 🧠\n\n{one_line(p['q'])}\n\n"
               f"Lock in your answer, A, B, C or D, in the comments 👇 then watch the reveal.\n"
               f"Tag the friend who'd get this wrong.\n\n" + ' '.join(hashtags_ig))
    return dict(
        youtube=dict(title=yt_title, description=desc, hashtags=hashtags_yt, tags=tags, thumbnail_text=p['thumb']),
        instagram=dict(caption=caption, hashtags=hashtags_ig, cover_text=p['thumb']),
    )


def _num(o):
    m = re.match(r'^[^0-9]*?(\d+(?:\.\d+)?)(?:/(\d+))?', o)
    if not m: return None
    return float(m.group(1)) / (float(m.group(2)) if m.group(2) else 1)


def balance_positions():
    """Move the correct option of non-ordered option lists so A-D are used evenly.
    Numeric lists stay ascending (re-ordering them would look odd on screen)."""
    used = collections.Counter()
    free = []
    for tier, *_ in SLOTS:
        for p in tier:
            nums = [_num(o) for o in p['opts']]
            if all(n is not None for n in nums) and nums == sorted(nums):
                used[p['ans']] += 1
            else:
                free.append(p)
    for p in free:
        target = min(range(4), key=lambda i: (used[i], i == p['ans'] and -1 or 0))
        if target != p['ans']:
            o = p['opts']; o[target], o[p['ans']] = o[p['ans']], o[target]; p['ans'] = target
        used[target] += 1


def build():
    balance_positions()
    qs, cal = [], []
    for tier, code, time, theme in SLOTS:
        assert len(tier) == 20, (code, len(tier))
    for day in range(20):
        date = START + dt.timedelta(days=day)
        for si, (tier, code, time, theme) in enumerate(SLOTS):
            p = tier[day]
            n = day * 3 + si + 1
            qid = f"BC-{n:03d}"
            slug = p.get('slug') or p['verify']
            q = dict(
                id=qid, slug=slug, source='kept:' + p['orig'] if p['orig'] else 'new',
                original_id=p['orig'], category=p['cat'], difficulty_score=p['diff'], difficulty=DIFF_LABEL(p['diff']),
                hook=p['hook'], question=p['q'], options=[dict(key=LETTERS[i], text=o) for i, o in enumerate(p['opts'])],
                answer_key=LETTERS[p['ans']], answer_text=p['opts'][p['ans']], explanation=p['expl'],
                narration=dict(hook=p['hook'], question=p['say_q'], explanation=p['say_expl'],
                               reveal=f"The answer is {LETTERS[p['ans']]}."),
                visual=p['visual'], verification=dict(method='computed' if p['verify'] != 'logic_note' else 'manual',
                                                      check=p['verify'], status='VERIFIED'),
                seo=seo(p, code, n), approved=True)
            qs.append(q)
            cal.append(dict(date=date.isoformat(), day=day + 1, slot=code, publish_time_ist=time,
                            publish_at=f"{date.isoformat()}T{time}:00{IST}", theme=theme, question_id=qid,
                            production_status='PENDING', video_file=None, thumbnail_file=None, last_error=None,
                            attempts=0, approved_for_upload=False))
    # --- integrity checks
    ids = [q['slug'] for q in qs]
    assert len(set(ids)) == 60, [k for k, v in collections.Counter(ids).items() if v > 1]
    titles = [q['seo']['youtube']['title'] for q in qs]
    assert len(set(titles)) == 60, 'duplicate titles'
    kept = {q['original_id'] for q in qs if q['original_id']}
    audit_rows = []
    targets = collections.Counter()
    by_slug = {q['slug']: q for q in qs}
    for oid in sorted(AUDIT):
        verdict, tag, reason, with_slug = AUDIT[oid]
        assert with_slug in by_slug, (oid, with_slug)
        targets[with_slug] += 1
        if verdict == 'KEEP':
            assert oid in kept and by_slug[with_slug]['original_id'] == oid, oid
        rq = by_slug[with_slug]
        audit_rows.append(dict(original_id=oid, verdict=verdict, issue=tag, reason=reason, now_id=rq['id'],
                               now_slot=next(c for c in cal if c['question_id'] == rq['id'])['date'] + ' ' +
                                        next(c for c in cal if c['question_id'] == rq['id'])['publish_time_ist'],
                               now_question=one_line(rq['question'])[:140]))
    assert len(AUDIT) == 60 and all(v == 1 for v in targets.values()) and len(targets) == 60, targets
    assert set(kept) == {k for k, v in AUDIT.items() if v[0] == 'KEEP'}
    # ---- test video: clone of BC-001 for checking the pipeline end to end (YouTube: always private)
    import copy
    tq = copy.deepcopy(next(q for q in qs if q['id'] == 'BC-001'))
    tq.update(id='TEST-001', source='test', script_of='BC-001')
    tq['seo']['youtube']['title'] = '[TEST] ' + tq['seo']['youtube']['title']
    qs.insert(0, tq)
    cal.insert(0, dict(date=TEST_DATE, day=0, slot='S1', publish_time_ist=TEST_TIME, publish_at=f"{TEST_DATE}T{TEST_TIME}:00{IST}",
                       theme='Test', question_id='TEST-001', production_status='PENDING', video_file=None, thumbnail_file=None,
                       last_error=None, attempts=0, approved_for_upload=False))
    pos = collections.Counter(q['answer_key'] for q in qs)
    os.makedirs(os.path.join(ROOT, 'data'), exist_ok=True)
    meta = dict(generated_at=dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds'), timezone='Asia/Kolkata',
                start_date=START.isoformat(), days=20, slots=[dict(code=c, time=t, theme=th) for _, c, t, th in SLOTS],
                counts=dict(total=60, kept=len(kept), replaced=60 - len(kept), test_videos=1), answer_position_balance=dict(pos))
    for name, obj in (('questions.json', dict(meta=meta, questions=qs)), ('calendar.json', dict(meta=meta, entries=cal)),
                      ('audit_log.json', dict(meta=meta, entries=audit_rows))):
        with open(os.path.join(ROOT, 'data', name), 'w', encoding='utf-8') as f:
            json.dump(obj, f, ensure_ascii=False, indent=2)
    print('kept', len(kept), 'replaced', 60 - len(kept), 'answer positions', dict(pos))
    return qs, cal, audit_rows, meta


if __name__ == '__main__':
    build()
