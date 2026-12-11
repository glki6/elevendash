"""Shared by the coaching tests (test_coach.py, test_app.py, test_books.py, test_model.py): a plan an AI could have written
from a brief's facts. The tests build the demo as usual and ask its real training plan (three items at level 100)."""
import copy
import json


def valid_plan(pack, brief, item='P1'):
    """A plan that passes every check against this pack: it cites one plan item, copies its numbers, sets one target on
    that item's measure (better than now), and gives one drill with a success criterion and a preset that exists. A pack
    with no plan item (item None) gets a plan that cites a metric the brief offers and sets its target on it, with no
    plan_item and no preset."""
    if item is None:
        key, e = 'rally_landed', None
        m = pack['metrics'][key]
        cite = m['id']
    else:
        e = next(x for x in pack['plan'] if x['id'] == item)
        cite, key = item, e['key']
        m = pack['metrics'][key]
    now = m['now_pct']
    target = round(now + 4, 1) if not m['lower_is_better'] else round(now - 4, 1)
    drill = {'name': 'Ball machine block', 'mode': 'ball_machine', 'setup': 'Machine at the preset.', 'sets': '3 sets of 20 balls',
             'success': '15 of 20 land', 'progression': ['Slow it down', 'Play it as in a match'], 'sources': []}
    if e and e['machine_presets']:
        drill['ball_machine_preset'] = e['machine_presets'][0]['id']
    else:
        drill['mode'] = 'ai_match'
    focus = {'title': 'Keep the ball on the table',
             'observations': [{'text': f"You land {now}% of {m['tries']} tries here.", 'evidence': [cite]}],
             'likely_causes': [{'text': 'The contact point on the ball is a little high.', 'confidence': 'low',
                                'evidence': [cite], 'how_to_check': 'Film one session.', 'sources': []}],
             'technique': [{'cue': 'Brush the ball forward and finish high.', 'why': 'It keeps the ball low over the net.',
                            'sources': []}],
             'drills': [drill],
             'targets': [{'metric': key, 'now_pct': now, 'target_pct': target, 'min_tries': 150,
                          'by': 'after the next 4 sessions'}]}
    if item is not None:
        focus = dict({'plan_item': item}, **focus)
    return {'schema': 'elevendash.prescription/1', 'brief': brief, 'summary': 'Work on this first, because it costs most.',
            'focus': [focus], 'not_measurable': 'Your swing.'}


def changed(rx, edit):
    """A copy of the plan with edit(copy) applied (edit may return a replacement)."""
    rx = copy.deepcopy(rx)
    return edit(rx) or rx


def fenced(rx, chatter=True):
    """The plan as an AI chat would answer: a ```json block with a line before and after."""
    body = '```json\n' + json.dumps(rx, indent=1) + '\n```'
    return ('Here is your plan.\n\n' + body + '\n\nGood luck!') if chatter else body
