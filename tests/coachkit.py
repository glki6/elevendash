"""Shared by the coaching tests (test_coach.py, test_app.py, test_books.py, test_model.py): a plan an AI could have written
from a brief's facts, and the training plan those tests ask their brief about.

The AI coach's measures (facts.py METRICS, INVESTIGATE, EXTRA; checks.py; books.py) are still the six items the plan had
before its items were kinds of ball found by kinds.finder, and the demo player has no kind of ball that stands out, so
no item. Until the coach is rebuilt on the plan's items (the next stage), the coaching tests build the demo as usual and
then put the old six items in the build (old_six_plan.json, made from the demo as it was before: made-up numbers): the
coach is tested on the six, and the new plan on its own (test_trainplan.py, test_build.py).
"""
import copy
import json
import os
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))


def write_old_six(build):
    """Replace the build's plan, plan_machine and plan_window with the old six items (the first two are what the coach
    reads, and the window is where the plan's level and recent window are now)."""
    with open(os.path.join(HERE, 'old_six_plan.json'), encoding='utf-8') as f:
        old = json.load(f)
    for name, rows in (('plan', old['plan']), ('plan_machine', old['plan_machine']), ('plan_window', [old['window']])):
        path = os.path.join(build, name + '.json')
        with open(path, encoding='utf-8') as f:
            meta = json.load(f).get('meta', [])
        with open(path, 'w', encoding='utf-8', newline='\n') as f:
            json.dump({'rows': rows, 'meta': meta}, f, ensure_ascii=False)


def old_six_builds(cls):
    """In a test class's setUpClass, before it builds: every build in the class (the demo's, and one the app runs on an
    import) ends with the old six items in place (write_old_six), until the class is done."""
    from elevendash import cli
    real = cli.do_build

    def build(ws, *a, **kw):
        out = real(ws, *a, **kw)
        write_old_six(ws.build)
        return out
    patch = mock.patch.object(cli, 'do_build', build)
    patch.start()
    cls.addClassCleanup(patch.stop)


def valid_plan(pack, brief, item='P1'):
    """A plan that passes every check against this pack: it cites one measure, copies its numbers, sets one target on
    that measure's metric (better than now), and gives one drill with a success criterion and a preset that exists."""
    e = next(x for x in pack['plan'] if x['id'] == item)
    m = pack['metrics'][e['key']]
    now = m['now_pct']
    target = round(now + 4, 1) if not m['lower_is_better'] else round(now - 4, 1)
    drill = {'name': 'Ball machine block', 'mode': 'ball_machine', 'setup': 'Machine at the preset.', 'sets': '3 sets of 20 balls',
             'success': '15 of 20 land', 'progression': ['Slow it down', 'Play it as in a match'], 'sources': []}
    if e['machine_presets']:
        drill['ball_machine_preset'] = e['machine_presets'][0]['id']
    return {'schema': 'elevendash.prescription/1', 'brief': brief, 'summary': 'Work on this first, because it costs most.',
            'focus': [{'plan_item': item, 'title': 'Keep the ball on the table',
                       'observations': [{'text': f"You land {e['now_pct']}% of {e['tries']} tries here.", 'evidence': [item]}],
                       'likely_causes': [{'text': 'The contact point on the ball is a little high.', 'confidence': 'low',
                                          'evidence': [item], 'how_to_check': 'Film one session.', 'sources': []}],
                       'technique': [{'cue': 'Brush the ball forward and finish high.', 'why': 'It keeps the ball low over the net.',
                                      'sources': []}],
                       'drills': [drill],
                       'targets': [{'metric': e['key'], 'now_pct': now, 'target_pct': target, 'min_tries': 150,
                                    'by': 'after the next 4 sessions'}]}],
            'not_measurable': 'Your swing.'}


def changed(rx, edit):
    """A copy of the plan with edit(copy) applied (edit may return a replacement)."""
    rx = copy.deepcopy(rx)
    return edit(rx) or rx


def fenced(rx, chatter=True):
    """The plan as an AI chat would answer: a ```json block with a line before and after."""
    body = '```json\n' + json.dumps(rx, indent=1) + '\n```'
    return ('Here is your plan.\n\n' + body + '\n\nGood luck!') if chatter else body
