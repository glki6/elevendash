"""Coaching plans from the player's own AI: the rules a brief gives it, reading its answer, checking it, keeping it.

The way round (the Coaching area, app.py /api/coach and /api/plan):
1. coach.py writes a brief: these rules, the measured facts (facts.py) and the answer format. Copying it keeps it in
   export/coaching with the facts it gave, so an answer is checked against the brief it answers.
2. The player pastes the brief into their own AI (any chat AI). It answers with one JSON object, a plan of the shape
   the rules ask for (schema elevendash.prescription/1).
3. The player pastes the answer back. read() finds the JSON, normalise() fixes what is only notation, and checks.py
   checks it against the brief's facts. Errors come back as one message (fix_message) to paste to the AI, which sends
   the plan again.
4. A plan that passes, or one the player keeps anyway, is kept in plans.json in the workspace (backups take it, like
   notes.json) with the moment its data ended and the metrics then. The next brief says what happened since
   (history): each target measured again on the matches played after it.
4b. The follow-up (track, history) keeps four things apart: what the plan asked (its drills), what the logs show was
   done (ball machine practice of its items, practice.py: the only practice the logs show), what changed in the
   matches (better or worse only beyond chance), and whether there are enough tries to judge at all. A change is
   never put down to the plan unless its practice shows in the logs (reading).
5. The newest plan still used steers the dashboard page: to_build() writes it into build/ai_plan.json (each build,
   and when a plan is kept or stopped), and the Training plan shows its cues, drills and targets on the items it
   works on, which the ball machine manager then picks.

No AI runs in the dashboard: the player copies and pastes, or connects their own AI (model.py, Ask my AI), which
is sent the same brief and fix message and whose answer goes through the same check.
"""
import datetime
import json
import math
import os
import re

from . import books, checks, facts, names
from .patches import base

SCHEMA = 'elevendash.prescription/1'
FILE = 'plans.json'         # in the workspace
PAGE = 'ai_plan'            # build/ai_plan.json: the plan in use, as rows for the dashboard page
LAST = 3                   # earlier plans a brief tells the AI about
PRACTISED = 20             # ball machine balls of a focus's presets that count as having practised it (one set)

# What the AI is told. The rules are the ones the coaching tests used for a coach that chooses its own focus from the
# measured facts (rule 11), with technique cues the player can feel (rules 9 and 10).
RULES = """You are an experienced table tennis coach. Your player plays Eleven Table Tennis, a VR game whose physics \
match real table tennis, against the game's AI. You coach from MEASURED data: the game logs only the ball (position, \
speed, spin at every bat contact and bounce). It does not log the player's body, grip, racket angle, swing or footwork.

Rules:
1. observations: only facts that are in the EVIDENCE. Cite the ids of the facts you use, exactly as written inside \
the square brackets (e.g. {cite}); every number in an observation must appear in a \
fact it cites. Copy numbers exactly; do not compute new numbers (no differences, ratios or sums) in observations. \
Never describe the body, grip, racket or swing in an observation: those are not measured.
2. likely_causes: the technical causes (bat angle, swing direction, contact point on the ball, timing after the \
bounce, footwork and position) and tactical choices that most likely produce the measured ball pattern. These are \
SUSPECTED, never measured: give a confidence (low, medium, high), the evidence ids that point to it, and how the \
player can check it (a feel, a test in practice, a video of themselves).
3. technique: specific cues for how to play the stroke differently in the next practice (bat angle, swing direction, \
contact, timing, position), not only which shot or pace to choose; each with why. Prefer one or two changes over many.
4. drills: concrete drills the player can do in the game. mode is one of ball_machine (use a preset id from the \
evidence{preset}, which the dashboard can load into the game's ball machine), ai_match (play the AI at a \
level you name, with one focus), serve_practice, shadow, other. Give sets and repetitions, a measurable success \
criterion (e.g. "15 of 20 land"), and a progression of 2-4 steps from easy to match-like.
5. targets: measurable targets ONLY on metric keys from the METRICS list: the key is what follows "M-" in its id \
(e.g. "return_net_share"{keys}). Percentages \
are written 0-100 (72.5, not 0.725). Copy now_pct exactly from that list; set target_pct better than now and \
reachable in a few sessions{step}; give min_tries (how \
many tries before judging) and by (when to judge).
6. sources: cite passage ids (e.g. "B3") only where a passage actually supports the point. Do not invent what a book \
says. If no passages are given, cite none and coach from your own knowledge, unless the Books part \
below says you have the player's books yourself: then cite them as it says.
7. If EARLIER PLANS are listed, say whether to keep, progress, or change each, from what happened. A number that \
moved is not proof that a plan worked: credit a plan only where the EARLIER PLANS show its practice was done (the \
logs show ball machine practice only), and say nothing of a target with too few tries yet.
8. Write to the player as "you", plainly and briefly. No generic advice that would fit any player.
9. In the INVESTIGATIONS, each landed-vs-missed median carries a word for how different the two groups really are. \
Treat "no real difference" and "small difference" as no evidence for a cause, however the medians look; build causes \
on medium and large differences and on miss counts and breakdown rates.
10. Technique cues must be things the player can feel or see in the headset (where on the bounce to meet the ball, \
bat angle, swing direction, where to stand, how hard), never milliseconds or centimetres: numbers belong in \
observations and targets.
11. You choose what to coach. {pick} Say in the summary why you chose these."""

# What differs by the plan's number of items (the P ids of the brief): rules 1, 4, 5 and 11
WITH_ITEMS = {
    'cite': '"P1", "I-P1/miss=into the net"',
    'preset': ', e.g. "P1-topspin"',
    'keys': ", or the key of a plan measure (P1 and the others), as its M- line gives it",
    'step': " (the MEASURES give the dashboard's own target for each, as well as balls that came just as fast: set a "
            "step toward it; on a measure already at or above it, target_pct may equal now, to hold it there)",
    'pick': "The MEASURES are what the dashboard tracks: each is a kind of ball, named in its line, that the player misses "
            "or does not reach more often than other balls that came just as fast, with what closing its gap would be "
            "worth in points a match; the INVESTIGATIONS break each one down, and BALLS MISSED MORE THAN OTHER BALLS THAT "
            "CAME AS FAST shows where misses pile up. Choose one or two measures (their ids, {ids}; each focus names "
            "its own in plan_item) where practice will "
            "win the most points and the evidence shows a pattern you can coach. If one cause shows up under several "
            "measures, coach it under the one where it costs most and say so. A measure with status reached is already "
            "landed as well as other balls that came just as fast: choose it only to keep it up. The player's own serve is "
            "no measure (the SV fact: the measures compare balls that came at the player). When the brief has an SV fact "
            "and serve_landed is below 100% in the METRICS, a focus may be about the serve instead, with plan_item \"SV\" "
            "and its target on serve_landed.",
}
NO_ITEMS = {
    'cite': '"F1", "G1"',
    'preset': ' if it lists any',
    'keys': '',
    'step': '',
    'pick': "The dashboard found no kind of ball that the player misses or does not reach clearly more often than other "
            "balls that came just as fast, so the plan has no item and the brief has no P ids: leave plan_item out. Choose "
            "one or two things to coach from the MATCH-LEVEL FACTS, the BALLS MISSED MORE THAN OTHER BALLS THAT CAME AS FAST "
            "(a kind marked as not clearly beyond chance may be only chance: say so), the RECENT SESSIONS and the METRICS, "
            "where practice will win the most points. When the brief has an SV fact (the player's own serve) and serve_landed "
            "is below 100% in the METRICS, a focus about the serve names plan_item \"SV\" instead (its target on "
            "serve_landed).",
}


def rules(items):
    """The coaching rules for a brief whose plan has `items` items (P1 to P<items>; none when the player has no clear
    weakness)."""
    out = RULES
    for k, v in (WITH_ITEMS if items else NO_ITEMS).items():
        out = out.replace('{' + k + '}', v.replace('{ids}', 'P1' if items == 1 else f'P1 to P{items}'))
    return out


ANSWER = """Answer with one JSON object only, in a ```json block, of this shape:
{"schema": "elevendash.prescription/1",
 "brief": "{brief}",
 "summary": "two sentences: what to work on first and why",
 "focus": [
  {<plan_item>"title": "...",
   "observations": [{"text": "...", "evidence": [<evidence>]}],
   "likely_causes": [{"text": "...", "confidence": "medium", "evidence": ["..."], "how_to_check": "...", "sources": []}],
   "technique": [{"cue": "...", "why": "...", "sources": []}],
   "drills": [{"name": "...", "mode": "<mode>",<preset> "setup": "...",
               "sets": "3 sets of 20 balls", "success": "...", "progression": ["...", "..."], "sources": []}],
   "targets": [{"metric": "<the key of a metric in the METRICS list>", "now_pct": <percent now, copied>, "target_pct": <percent>, "min_tries": 150, "by": "after the next 4 sessions"}]}
  ],
 "not_measurable": "what the coach would want to see that the data cannot show"}
Keep "brief" exactly as it is: it tells the dashboard which facts your answer is about."""
ANSWER_WITH = {'<plan_item>': '"plan_item": "P1", ', '<evidence>': '"P1", "I-P1/miss=..."', '<mode>': 'ball_machine',
               '<preset>': ' "ball_machine_preset": "P1-topspin",'}
ANSWER_WITHOUT = {'<plan_item>': '', '<evidence>': '"F1", "G1"', '<mode>': 'ai_match', '<preset>': ''}


def answer(brief, items):
    """The answer format for the brief of this name, whose plan has `items` items (the example names one when it has)."""
    out = ANSWER
    for k, v in (ANSWER_WITH if items else ANSWER_WITHOUT).items():
        out = out.replace(k, v)
    return out.replace('{brief}', brief)


NO_BOOKS = books.NONE


# ---------------------------------------------------------------- reading an answer ----------------------------------
def read(text):
    """The JSON object in an AI's answer: a ```json block, or the outermost {...}. ValueError when there is none."""
    text = str(text or '')
    m = re.search(r'```(?:json)?\s*(\{.*\})\s*```', text, re.S)
    raw = m.group(1) if m else text[text.find('{'): text.rfind('}') + 1]
    if not raw:
        raise ValueError('there is no JSON in what was pasted: paste the whole answer of your AI')
    try:
        rx = json.loads(raw)
    except json.JSONDecodeError:
        try:
            rx = json.loads(re.sub(r',\s*([}\]])', r'\1', raw))      # trailing commas are the most common slip
        except json.JSONDecodeError as e:
            raise ValueError(f'the JSON in what was pasted is broken ({e.msg}, line {e.lineno})') from None
    if not isinstance(rx, dict):
        raise ValueError('the JSON in what was pasted is not one object')
    return rx


def normalise(rx, pack):
    """Fix the one slip that is only notation: targets written as fractions (0.725 for 72.5%), only when now_pct x 100
    matches the measured value. Returns notes on what it changed."""
    notes = []
    for f in (rx or {}).get('focus') or []:
        if not isinstance(f, dict):
            continue
        for t in f.get('targets') or []:
            if not isinstance(t, dict):
                continue
            m = pack['metrics'].get(facts.metric_id(t.get('metric')))
            now, tgt = t.get('now_pct'), t.get('target_pct')
            if m and isinstance(now, (int, float)) and 0 < now <= 1 and abs(now * 100 - m['now_pct']) <= 0.15:
                t['now_pct'] = round(now * 100, 1)
                if isinstance(tgt, (int, float)) and 0 <= tgt <= 1:
                    t['target_pct'] = round(tgt * 100, 1)
                notes.append(f"target {t.get('metric')}: fractions turned into percentages")
    return notes


def fix_message(errors, limit=25):
    """What the player pastes back to their AI when the plan has errors."""
    return ('The dashboard checked your plan against the facts in the brief and found these problems:\n- '
            + '\n- '.join(errors[:limit])
            + '\nSend the whole corrected JSON object again, in a ```json block, fixing every problem and changing '
              'nothing else.')


BROKEN = ('Your answer could not be read as JSON. Send the whole plan again as one JSON object in a ```json block, of '
          'the shape the brief asks for, with nothing left out.')


def check(text, brief):
    """Read and check a pasted answer against a kept brief ({'pack', 'facts'}, coach.kept). Returns {'ok', 'errors',
    'warnings', 'notes', 'fix', 'plan'}; plan is None when no JSON could be read (fix says so). ValueError for a brief
    made before 2.1 (its pack has no combos): its plan was six fixed items and its numbers were taken under the old ball
    names, so an answer to it can be neither checked by these rules nor kept."""
    if 'combos' not in brief['pack']:
        raise ValueError('this answer is to a brief made before version 2.1, which measured the plan another way: '
                         'copy a new brief for your AI and ask it again')
    try:
        rx = read(text)
    except ValueError as e:
        return {'ok': False, 'errors': [str(e)], 'warnings': [], 'notes': [], 'fix': BROKEN, 'plan': None}
    shape = checks.shape_errors(rx)
    notes = [] if shape else normalise(rx, brief['pack'])
    try:
        own = brief.get('books') == 'own'       # the AI cited books it has itself: titles and pages, not ids
        v = checks.check(rx, brief['pack'], brief['facts'], source_ids=None if own else brief.get('sources') or (),
                         strict_technique=True)
    except (TypeError, AttributeError, KeyError, IndexError, ValueError) as e:     # a shape shape_errors does not know
        v = {'ok': False, 'warnings': [], 'errors': [
            f'the plan could not be checked ({type(e).__name__}): send it in exactly the shape the brief asks for']}
    return {'ok': v['ok'], 'errors': v['errors'], 'warnings': v['warnings'], 'notes': notes,
            'fix': '' if v['ok'] else fix_message(v['errors']), 'plan': rx}


# ---------------------------------------------------------------- keeping plans --------------------------------------
def _path(root):
    return os.path.join(root, FILE)


def load(root):
    """Every plan kept in the workspace, oldest first ([] when there are none)."""
    try:
        with open(_path(root), encoding='utf-8') as f:
            got = json.load(f)
    except FileNotFoundError:
        return []
    return [r for r in got.get('plans') or [] if isinstance(r, dict)]


def _write(root, records):
    path = _path(root)
    part = path + '.part'
    with open(part, 'w', encoding='utf-8', newline='\n') as f:
        json.dump({'plans': records}, f, ensure_ascii=False, indent=1)
    os.replace(part, path)


def keep(root, rx, brief, result):
    """Keep a plan (checked against the kept brief it answers) as the next R<n>. Returns its record. The same plan on
    the same brief as the newest plan still used is that plan (a second paste, or one after an error, keeps no copy)."""
    recs = load(root)
    used = active(recs)
    if used and used[-1].get('brief') == brief['brief'] and used[-1].get('plan') == rx:
        return used[-1]
    pack = brief['pack']
    n = max([int(r['id'][1:]) for r in recs if re.fullmatch(r'R\d+', str(r.get('id')))] + [0]) + 1
    refs = {p.get('id'): p.get('ref') for p in _objs(brief.get('passages')) if isinstance(p.get('ref'), str)}
    rec = {'id': f'R{n}', 'created': pack['data_until'], 'saved_at': datetime.datetime.now().isoformat(timespec='seconds'),
           'names': names.VERSION,       # the ball names its numbers were taken under (RENAMED_V2)
           'brief': brief['brief'], 'length': pack.get('length'), 'level': pack['player']['level'],
           'ai': pack['player'].get('ai') or ['old'],      # which of the game's AIs its numbers are against (at_level)
           'items': {e['id']: {'key': e['key'], 'title': e['title']} for e in pack['plan']},
           'labels': {k: m['label'] for k, m in pack['metrics'].items()},
           'metrics_then': {k: [m['now_pct'], m['tries']] for k, m in pack['metrics'].items()},
           'books': brief.get('books') or 'passages',
           'sources': {s: refs[s] for f in focus(rx) for s in cites(f) if s in refs},     # where each passage cited is from
           'ok': result['ok'], 'errors': result['errors'], 'warnings': result['warnings'], 'plan': rx}
    _write(root, recs + [rec])
    return rec


def withdraw(root, rid):
    """Stop using a plan: it stays in plans.json, but the Coaching area and the next brief leave it out."""
    recs = load(root)
    hit = [r for r in recs if r.get('id') == rid]
    if not hit:
        raise ValueError(f'there is no plan {rid}')
    hit[0]['withdrawn'] = datetime.datetime.now().isoformat(timespec='seconds')
    _write(root, recs)
    return hit[0]


def active(records):
    return [r for r in records if not r.get('withdrawn')]


# ---------------------------------------------------------------- reading a kept plan --------------------------------
# A kept plan is what an AI wrote, kept anyway when it failed the checks, or edited by hand in plans.json: whatever
# reads it takes lists of objects only, and a plan item written "[P1]" as P1.
def _objs(v):
    return [x for x in v if isinstance(x, dict)] if isinstance(v, list) else []


def _texts(v):
    return [x for x in v if isinstance(x, (str, int, float)) and not isinstance(x, bool)] if isinstance(v, list) else []


def focus(rx):
    return _objs((rx if isinstance(rx, dict) else {}).get('focus'))


def item_id(v, most=8):
    """An id as the brief wrote it: the P<n> a focus names ("[P1]" and " P1 " are P1), or a preset's (most=80)."""
    return v.strip().strip('[]').strip()[:most] if isinstance(v, str) else ''


def cites(f):
    """What a focus item cites, in order, once each: passage ids as the brief gave them ("B3"), or, when the AI had
    the books itself, its own titles and pages."""
    out = []
    for part in ('likely_causes', 'technique', 'drills'):
        for x in _objs(f.get(part)):
            for s in _texts(x.get('sources')):
                s = _s(s, 200)
                if s and s not in out:
                    out.append(s)
    return out


def sources(rec, f):
    """Where a kept plan's focus item's citations are from: ['B3: Author, Title, chapter > section, p. 12', ...], or
    the AI's own citations when it had the books itself. Ids the brief did not give are left out."""
    if rec.get('books') == 'own':
        return cites(f)
    refs = rec.get('sources') if isinstance(rec.get('sources'), dict) else {}
    return [f'{s}: {_s(refs[s], 300)}' for s in cites(f) if isinstance(refs.get(s), str)]


def tries(v, default=100):
    """A target's min_tries as a number: a whole number as the format asks, else the default."""
    if checks.whole_tries(v):
        return int(v)
    if isinstance(v, str) and v.strip().isdigit() and int(v) >= 1:
        return int(v)
    return default


# ---------------------------------------------------------------- what happened since --------------------------------
# Measures whose meaning changed with the ball names of version 2 (names.py, 2026-12): a plan kept before then took
# its number under the old names, so that number and one taken now are not compared (status 'measure changed').
# The plan's old six measures (facts.LEGACY) kept their definitions when they stopped being plan items: of them only
# 'serve' is here, and a plan kept before the plan's items were kinds of ball is judged on all six as it always was.
RENAMED_V2 = {'serve', 'return_vs_backspin_landed', 'return_vs_topspin_landed'}


def _z(p1, n1, p0, n0):
    """z of the change from p0 (n0 tries) to p1 (n1 tries), percentages in."""
    a, b = p1 / 100, p0 / 100
    pool = (a * n1 + b * n0) / (n1 + n0)
    se = math.sqrt(max(pool * (1 - pool), 1e-9) * (1 / n1 + 1 / n0))
    return (a - b) / se


def _label(rec, m, spec):
    """A metric's words: as the plan's brief had them (a plan item's measure has left the plan by now, and its words were
    its ball's), else the metric's own."""
    labels = rec.get('labels') if isinstance(rec.get('labels'), dict) else {}
    return labels[m] if isinstance(labels.get(m), str) else spec['label']


def _ai(r):
    return 'new' if r.get('newAI') else 'old'


def with_ai(rec, rows):
    """A kept plan with the AI its numbers came from. One kept before plans said it: the AI of the last match at its
    level before it."""
    if isinstance(rec.get('ai'), list):
        return rec
    made = _moment(rec.get('created')) or ''
    before = [r for r in rows if isinstance(r.get('level'), int) and base(r['level']) == rec.get('level') and str(r.get('match')) <= made]
    return dict(rec, ai=[_ai(max(before, key=lambda r: r['match']))] if before else ['old'])


def at_level(rows, rec):
    """The shots a kept plan (with_ai) is measured on: at its level, against the AI its numbers came from, whichever
    patches the level counts now (patches.py)."""
    return [r for r in rows if isinstance(r.get('level'), int) and base(r['level']) == rec.get('level')
            and _ai(r) in (rec.get('ai') or ['old'])]


def judge(t, rows, rec, upto=None):
    """A target measured on the matches after the plan (up to the moment `upto`, if given), at its level. evidence:
    'none' (not played), 'too few' (fewer than its min_tries: no verdict) or 'enough'. Then change: better or worse
    only beyond chance (two-proportion z test, |z| >= 1.96), else no clear change; and at_target, whether the
    number is at or past the target. status says both: 'reached' (at the target and better beyond chance), 'at
    target, not clearly better' (at it, but within chance of before), 'better, target not reached', 'worse', 'no
    clear change'; or 'not played yet', 'too few tries yet'. None of it says why the number moved (reading)."""
    m = facts.metric_id(t.get('metric'))
    spec = facts.metric(m)
    if spec is None:
        return {'metric': m, 'status': 'unknown metric'}
    label = _label(rec, m, spec)
    if m in RENAMED_V2 and not (isinstance(rec.get('names'), int) and rec['names'] >= 2):
        return {'metric': m, 'label': label, 'status': 'measure changed'}
    lower = spec.get('lower_is_better', False)
    then = (rec.get('metrics_then') if isinstance(rec.get('metrics_then'), dict) else {}).get(m)
    then_pct, then_n = then if isinstance(then, list) and len(then) == 2 else [t.get('now_pct'), 0]
    if not isinstance(then_pct, (int, float)) or isinstance(then_pct, bool):
        then_pct, then_n = None, 0
    if not isinstance(then_n, int) or isinstance(then_n, bool) or then_n < 0:
        then_n = 0
    pct, n = facts.measure(at_level(rows, rec), m, after=_moment(rec.get('created')), upto=upto)
    need = tries(t.get('min_tries'))
    out = {'metric': m, 'label': label, 'then_pct': then_pct, 'then_tries': then_n,
           'target_pct': t.get('target_pct'), 'min_tries': need, 'after_pct': pct, 'after_tries': n,
           'lower_is_better': lower, 'evidence': 'none', 'change': None, 'at_target': None}
    if not n:
        out['status'] = 'not played yet'
        return out
    z = _z(pct, n, then_pct, then_n) if then_n and then_pct is not None else 0.0
    out['z'] = round(-z if lower else z, 2)        # positive = better
    if n < need:
        out.update(evidence='too few', status='too few tries yet')
        return out
    tgt = t.get('target_pct')
    out['evidence'] = 'enough'
    out['at_target'] = isinstance(tgt, (int, float)) and not isinstance(tgt, bool) and (pct <= tgt if lower else pct >= tgt)
    out['change'] = 'better' if out['z'] >= 1.96 else 'worse' if out['z'] <= -1.96 else 'no clear change'
    if out['change'] == 'worse':
        out['status'] = 'worse'
    elif out['at_target']:
        out['status'] = 'reached' if out['change'] == 'better' else 'at target, not clearly better'
    else:
        out['status'] = 'better, target not reached' if out['change'] == 'better' else 'no clear change'
    return out


MODES = {'ball_machine': 'on the ball machine', 'ai_match': 'in a match against the AI', 'serve_practice': 'serve practice',
         'shadow': 'shadow play', 'other': 'other'}


def asked(rec, f):
    """What a focus of a plan asked the player to practise: {'item', 'title' (the Training plan item's), 'keys' (the
    Training plan items it is about), 'drills': [{'name', 'mode'}], 'machine' (the names of its ball machine
    drills)}."""
    items = rec.get('items') if isinstance(rec.get('items'), dict) else {}
    pid = item_id(f.get('plan_item'))
    item = items.get(pid) if isinstance(items.get(pid), dict) else {}
    keys = [item['key']] if isinstance(item.get('key'), str) else []
    drills = [{'name': _s(d.get('name'), 120), 'mode': _s(d.get('mode'), 40).lower().replace(' ', '_') or 'other'}
              for d in _objs(f.get('drills')) if _s(d.get('name'))]
    return {'item': pid, 'title': _s(item.get('title'), 200) or _s(f.get('title'), 200), 'keys': keys, 'drills': drills,
            'machine': [d['name'] for d in drills if d['mode'] == 'ball_machine']}


def done(ask, prows, after=None, upto=None):
    """What the logs show of that practice between after and upto (match keys; None: open): the ball machine balls
    of the presets made for the focus's items (a run's preset says its item: the dashboard's, or one the player kept in
    a drill of theirs; never one of their own), the balls of them the bat touched,
    the days, and every other ball machine ball in that time (the dashboard's presets from before items were kinds of
    ball say no item, so theirs count as other). read False: no build has read the logs for practice yet.
    Nothing else the player practises shows in the logs."""
    if prows is None:
        return {'read': False}
    balls = touched = other = 0
    days = set()
    for r in prows:
        start = r.get('start')
        if not isinstance(start, str) or (after and start <= after) or (upto and start > upto):
            continue
        for p in _objs(r.get('presets')):
            n = p.get('balls') if isinstance(p.get('balls'), int) else 0
            if set(p.get('items') or ()) & set(ask['keys']):        # practice.items_of: none for the player's own
                balls += n
                touched += p.get('touched') if isinstance(p.get('touched'), int) else 0
                days.add(start[:10])
            else:
                other += n
        other += r.get('unknown') if isinstance(r.get('unknown'), int) else 0
    return {'read': True, 'balls': balls, 'touched': touched, 'days': sorted(days), 'other_balls': other}


def _n(n, one, many=None):
    return f"{n:,} {one if n == 1 else many or one + 's'}"


def asked_text(ask):
    """'Slow-ball blocks (on the ball machine); Play the AI (in a match against the AI).'"""
    if not ask['drills']:
        return 'No drills.'
    return '; '.join(f"{d['name']} ({MODES.get(d['mode'], d['mode'].replace('_', ' '))})" for d in ask['drills']) + '.'


def done_text(d, when='since the plan', ask=None):
    """What the logs show was practised, in a sentence or two."""
    if not d.get('read'):
        return 'Your logs are read for ball machine practice at the next import or rebuild.'
    if d['balls']:
        out = (f"{_n(d['balls'], 'ball')} on the ball machine with its presets {when}, on {_n(len(d['days']), 'day')}; "
               f"your bat touched {d['touched']:,}.")
    elif ask is not None and not ask['machine']:
        out = 'Its drills are not on the ball machine, and your logs show only ball machine practice.'
    else:
        out = f'No ball machine practice of it {when}.'
    if d['other_balls']:
        out += f" {_n(d['other_balls'], 'other ball')} on the ball machine, not counted for it."
    return out


def practice_state(ask, d):
    """'done' (at least PRACTISED balls of its presets on the ball machine), 'too little', 'not found' (it asked for
    ball machine drills and none show), 'not visible' (no ball machine drill: the logs cannot show the rest), or
    'not read' (no build has read the logs for practice yet)."""
    if not d.get('read'):
        return 'not read'
    if d['balls'] >= PRACTISED:
        return 'done'
    if d['balls']:
        return 'too little'
    return 'not found' if ask['machine'] else 'not visible'


def reading(t, ask, d, when='since the plan'):
    """What a target's numbers can and cannot say about the plan, given the practice the logs show: None while there
    are too few tries (the evidence says it); otherwise one sentence that never puts a change down to the plan
    unless its practice shows in the logs, and even then only as a possibility."""
    if t.get('evidence') != 'enough':
        return None
    moved = t.get('change') == 'better' or t.get('status') == 'at target, not clearly better'
    state = practice_state(ask, d)
    if state == 'not read':
        return ('Its practice has not been read from your logs yet, so the change is not put down to the plan.' if moved
                else "Its practice has not been read from your logs yet.")
    if state == 'done':
        return ('You practised it on the ball machine, so the plan may have helped; matches change for other reasons '
                'too.' if moved else 'You practised it on the ball machine, and it does not show in your matches yet.')
    if state == 'too little':
        few = (f"Only {_n(d['balls'], 'ball')} of its ball machine practice {'shows' if d['balls'] == 1 else 'show'} in "
               f"your logs {when}, too few to count as doing it")
        return few + (', so the change is not put down to the plan.' if moved else '.')
    if state == 'not found':
        return (f'Its ball machine practice does not show in your logs {when}, so the change is not put down to the plan.'
                if moved else f'Its ball machine practice does not show in your logs {when}.')
    return ('Its drills are not on the ball machine, so your logs cannot show whether you did them: the change is not '
            'put down to the plan.' if moved else
            'Its drills are not on the ball machine, so your logs cannot show whether you did them.')


def follow_up(rec, rows):
    """Every target of a kept plan, judged on the matches after it: focus is the item its focus names (P1), place the
    focus's place in the plan (0 for the first)."""
    rec = with_ai(rec, rows)
    return [dict(judge(t, rows, rec), focus=item_id(f.get('plan_item')), place=n) for n, f in enumerate(focus(rec.get('plan')))
            for t in _objs(f.get('targets'))]


def _moment(v):
    """A moment as matches are keyed ('YYYY-MM-DD HH:MM:SS'), from one kept with a T ('2026-12-03T21:47:00')."""
    return str(v).replace('T', ' ')[:19] if isinstance(v, str) and v.strip() else None


def period(records, rec):
    """A plan's own time: from the data its brief had up to the data of the next plan kept, or up to when it was
    stopped, whichever came first; the plan in use now (the newest still used) runs on (as the brief's H facts count
    it). Returns (upto, why): upto None for the plan in use; why 'stopped' when it was stopped before the next plan
    was kept, else the next plan's id."""
    used = active(records)
    if used and rec is used[-1]:
        return None, None
    later = records[records.index(rec) + 1:] if rec in records else []
    nxt = later[0] if later else None
    nxt_at, stop = (_moment(nxt.get('created')) if nxt is not None else None), _moment(rec.get('withdrawn'))
    ends = [m for m in (nxt_at, stop) if m]
    if not ends:
        return None, None
    kept = _moment(nxt.get('saved_at')) if nxt is not None else None
    why = 'stopped' if stop and (not nxt_at or not kept or stop <= kept) else str(nxt.get('id', ''))
    return min(ends), why


def runs(t, rows):
    """A target's measure since the plan as it stood after each match (rows already in the plan's time and at its
    level): [{'match', 'date', 'pct', 'tries'}], oldest first, counting every try up to that match; matches without a
    try at it left out. The last one is what judge measures."""
    m = facts.metric_id(t.get('metric'))
    if facts.metric(m) is None:
        return []
    by = {}
    for r in rows:
        by.setdefault(r.get('match'), []).append(r)
    hits = tries = 0
    out = []
    for key in sorted(k for k in by if isinstance(k, str)):
        h, n = facts.tally(by[key], m)
        if not n:
            continue
        hits, tries = hits + h, tries + n
        out.append({'match': key, 'date': by[key][0].get('date'), 'pct': round(100 * hits / tries, 1), 'tries': tries})
    return out


def track(records, rows, prows=None):
    """Every plan kept, newest first, with how it went in its own time (period), four things kept apart: what each
    focus asked (asked) and what the logs show of that practice in that time (done, from prows: practice.rows), and
    each target judged on the matches at its level in that time (judge: evidence, change, at_target), with its
    measure after each match (runs) and what it can say about the plan (reading). Also how many matches that was,
    and how many at other levels (which no target counts). For the follow-up on the page: the brief's H facts
    (history) judge every still-used plan on all the matches since it instead; for the plan in use the two are the
    same."""
    records = [with_ai(rec, rows) for rec in records]
    used = active(records)
    newest = used[-1] if used else None
    out = []
    for rec in reversed(records):
        upto, why = period(records, rec)
        after = _moment(rec.get('created'))
        when = 'since the plan' if rec is newest else 'in its time'
        mine = facts.select(rows, {'after': after, 'upto': upto})
        at = at_level(mine, rec)
        played = sorted({r['date'] for r in at if r.get('date')})
        targets, work = [], []
        for f in focus(rec.get('plan')):
            ask = asked(rec, f)
            d = done(ask, prows, after, upto)
            state = practice_state(ask, d)
            work.append(dict(ask, **d, state=state, asked_text=asked_text(ask), done_text=done_text(d, when, ask)))
            for t in _objs(f.get('targets')):
                j = judge(t, at, rec, upto)
                targets.append(dict(j, focus=ask['item'], by=_s(t.get('by'), 120), runs=runs(t, at), practice=state,
                                    reading=reading(j, ask, d, when)))
        out.append(dict(rec, used=not rec.get('withdrawn'), newest=rec is newest, upto=upto, ended_by=why,
                        matches=len({r['match'] for r in at}),
                        other_matches=len({r['match'] for r in mine} - {r['match'] for r in at}),
                        first=played[0] if played else None, last=played[-1] if played else None, targets=targets,
                        work=work))
    return out


PRACTICE_SAYS = {'done': 'done', 'too little': 'too little to count', 'not found': 'none in the logs',
                 'not visible': 'not visible in the logs (no ball machine drill)', 'not read': 'not read from the logs yet'}


def history(records, rows, last=LAST, prows=None):
    """The H facts for the next brief (facts.pack(history=...)): what each of the last few plans asked for, the
    practice of it the logs show since, and how its targets went since, with whether the practice behind each was
    done. Plans no longer used are left out."""
    out = []

    def add(text):
        out.append({'id': f'H{len(out) + 1}', 'text': text})
    for rec in active(records)[-last:]:
        fs = focus(rec.get('plan'))
        cues = '; '.join(_s(t.get('cue'), WHOLE).rstrip('.') for f in fs for t in _objs(f.get('technique'))[:2])
        drills = '; '.join(_s(d.get('name'), WHOLE) for f in fs for d in _objs(f.get('drills'))[:2])
        add(f"{rec['id']} (data until {rec['created']}) worked on "
            + ', '.join(f"{item_id(f.get('plan_item'))} {_s(f.get('title'), WHOLE)}".strip() for f in fs)
            + (f'. Cues: {cues}' if cues else '') + (f'. Drills: {drills}' if drills else '') + '.')
        state = {}
        for n, f in enumerate(fs):
            ask = asked(rec, f)
            d = done(ask, prows, _moment(rec.get('created')))
            state[n] = practice_state(ask, d)
            txt = f"{' '.join(x for x in (rec['id'], ask['item']) if x)} practice asked: {asked_text(ask)} Ball machine practice of it in the logs since: "
            if not d['read']:
                txt += 'not read yet.'
            elif d['balls']:
                txt += (f"{d['balls']} balls from the dashboard's presets for it on {len(d['days'])} day(s), the bat "
                        f"touched {d['touched']}.")
            else:
                txt += 'none.'
            if d.get('other_balls'):
                txt += f" Other ball machine balls since: {d['other_balls']}."
            add(txt + f" Practice: {PRACTICE_SAYS[state[n]]}.")
        for t in follow_up(rec, rows):
            if 'after_tries' not in t:
                continue
            txt = (f"{rec['id']} target {t['metric']} ({t['label']}): was {t['then_pct']}% of {t['then_tries']}, target "
                   f"{t['target_pct']}% judged after {t['min_tries']} tries. Since then: ")
            txt += f"{t['after_pct']}% of {t['after_tries']} tries at level {rec['level']}" if t['after_tries'] else 'no tries'
            txt += f": {t['status']}"
            if t.get('evidence') == 'enough':
                txt += f"; practice behind it: {PRACTICE_SAYS.get(state.get(t.get('place')), 'unknown')}"
            add(txt + '.')
    return out


# ---------------------------------------------------------------- on the dashboard page ------------------------------
WHOLE = 1 << 20       # _s without cutting: the brief's H facts quote a plan's cues and drills whole


def _s(v, most=600):
    """An answer's text as a plain string, cut short: what the page shows comes from an AI, so nothing but text."""
    v = '' if v is None or isinstance(v, (dict, list)) else str(v).strip()
    return v if len(v) <= most else v[:most - 1].rstrip() + '…'


def page_rows(rec, rows):
    """A kept plan as rows for the dashboard page: one row per item it works on, in its order, with what the AI saw
    in the data, its cues, drills and targets (each target judged on the matches since, as follow_up does). key is the Training plan item
    the brief called P<n>, so the page puts the row on that item."""
    rec = with_ai(rec, rows)
    rx = rec.get('plan') if isinstance(rec.get('plan'), dict) else {}
    items = rec.get('items') or {}
    out = []
    for f in focus(rx):
        pid = item_id(f.get('plan_item'))
        obs = f.get('observations') if isinstance(f.get('observations'), list) else []
        seen = [_s(o.get('text') if isinstance(o, dict) else o) for o in obs]
        cues = [{'cue': _s(t.get('cue')), 'why': _s(t.get('why'))} for t in _objs(f.get('technique')) if _s(t.get('cue'))]
        drills = [{'name': _s(d.get('name'), 120), 'setup': _s(d.get('setup')), 'sets': _s(d.get('sets'), 200),
                   'success': _s(d.get('success'), 200), 'preset': item_id(_s(d.get('ball_machine_preset'), 80), 80),
                   'progression': [_s(p, 300) for p in _texts(d.get('progression')) if _s(p)][:6]}
                  for d in _objs(f.get('drills')) if _s(d.get('name'))]
        for d in drills:            # a preset is named P<n>-<kind> in the brief (facts.py): the item's key and the kind
            m = re.fullmatch(r'(P\d+)-(\w+)', d['preset'])
            d['preset_key'] = (items.get(m.group(1)) or {}).get('key') if m else None
            d['preset_kind'] = m.group(2) if m else ''      # the kind without spaces: lightbackspin is "light backspin"
        targets = [dict(judge(t, rows, rec), by=_s(t.get('by'), 120)) for t in _objs(f.get('targets'))]
        out.append({'plan': rec['id'], 'created': rec.get('created'), 'brief': rec.get('brief'), 'level': rec.get('level'),
                    'ok': bool(rec.get('ok')), 'n': len(out) + 1, 'item': pid, 'key': (items.get(pid) or {}).get('key'),
                    'item_title': (items.get(pid) or {}).get('title'), 'title': _s(f.get('title'), 200),
                    'summary': _s(rx.get('summary'), 1000), 'seen': [t for t in seen if t][:8], 'cues': cues[:6],
                    'drills': drills[:6], 'targets': targets, 'books': sources(rec, f)[:12]})
    return out


def to_build(root, build):
    """Write the newest plan still used into build/ai_plan.json for the dashboard page, or remove the file when no
    plan is used. Returns the rows ([] for none)."""
    path = os.path.join(build, PAGE + '.json')
    recs = active(load(root))
    rows = page_rows(recs[-1], [r for r in facts.shots(build) if r.get('vs') == 'AI']) if recs else []
    if not rows:
        try:
            os.remove(path)
        except FileNotFoundError:
            pass
        return []
    part = path + '.part'
    with open(part, 'w', encoding='utf-8', newline='\n') as f:
        json.dump({'rows': rows}, f, ensure_ascii=False, separators=(',', ':'))
    os.replace(part, path)
    return rows


# ---------------------------------------------------------------- as a file ------------------------------------------
def _sentence(text):
    """The text ending in a full stop, so a cue and its why read as two sentences."""
    text = str(text or '').strip()
    return text + '.' if text and text[-1] not in '.!?' else text


def markdown(rec):
    """A kept plan as Markdown for the player (kept beside the briefs in export/coaching)."""
    rx = rec.get('plan') if isinstance(rec.get('plan'), dict) else {}
    labels = rec.get('labels') or {}
    out = [f"# Your coaching plan ({rec['id']})", '',
           f"From your AI, on the brief {rec.get('brief', '')} (your matches up to {rec.get('created', '')}).", '',
           str(rx.get('summary', '')), '']
    for f in focus(rx):
        obs = f.get('observations') if isinstance(f.get('observations'), list) else []
        pid = item_id(f.get('plan_item'))
        out += [f"## {f.get('title', '')}" + (f' ({pid})' if pid else ''), '', '**What the data shows** (measured)', '']
        out += [f"- {o.get('text', '') if isinstance(o, dict) else o}" for o in obs]
        if _objs(f.get('likely_causes')):
            out += ['', '**Likely causes** (suspected: the game logs the ball, not your body)', '']
            out += [f"- {c.get('text', '')} ({c.get('confidence', '?')} confidence). Check: {c.get('how_to_check', '')}"
                    for c in _objs(f.get('likely_causes'))]
        if _objs(f.get('technique')):
            out += ['', '**What to change**', '']
            out += [f"- {_sentence(t.get('cue', ''))} *Why:* {t.get('why', '')}" for t in _objs(f.get('technique'))]
        out += ['', '**Drills**', '']
        for d in _objs(f.get('drills')):
            pre = f" (ball machine preset {d['ball_machine_preset']})" if d.get('ball_machine_preset') else ''
            out.append(f"- **{d.get('name', '')}**{pre}: {_sentence(d.get('setup', ''))} {_sentence(d.get('sets', ''))} "
                       f"Success: {_sentence(d.get('success', ''))}")
            out += [f'  {k}. {s}' for k, s in enumerate(_texts(d.get('progression')), 1)]
        out += ['', '**Targets**', '']
        for t in _objs(f.get('targets')):
            lab = labels.get(facts.metric_id(t.get('metric')), t.get('metric'))
            out.append(f"- {lab}: {t.get('now_pct')}% now, aim for {t.get('target_pct')}% {t.get('by', '')} "
                       f"(judged on at least {t.get('min_tries', '?')} tries).")
        if sources(rec, f):
            out += ['', '**From your books**', '']
            out += [f'- {s}' for s in sources(rec, f)]
        out.append('')
    if rx.get('not_measurable'):
        out += ['**What the data cannot show**', '', str(rx['not_measurable']), '']
    return '\n'.join(out)
