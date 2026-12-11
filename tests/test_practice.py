"""Ball machine practice read from the game's log (practice.py), and how the follow-up of a plan uses it: what a plan
asked, what the logs show was done, what changed and whether there are enough tries, kept apart (plans.track,
plans.history). Every log line here is made up."""
import json
import math
import os
import shutil
import tempfile
import unittest

from elevendash import machine, plans, practice

ARM, BASE_Y, BASE_Z = machine.ARM, machine.BASE_Y, machine.BASE_Z


def stamp(ms):
    s = int(ms / 1000)
    return '[01/02/2030 %02d:%02d:%02d][%d,%d]' % (10 + s // 3600, s // 60 % 60, s % 60, ms, ms // 16)


def v3(t):
    return '(%s)' % ','.join(repr(float(x)) for x in t)


def preset(name, on, ours=False, item=None, h=0.0, v=20.0, speed=6.0, x=0.0):
    """A preset as the game saves it. ours: the dashboard's; item: the training plan item its Description names (none: one
    from before items were kinds of ball)."""
    f = lambda d: {k: str(w) for k, w in d.items()}      # noqa: E731
    return {'Description': ((machine.MARK + f', training plan [{item}]: made up.') if item else machine.MARK + ', training plan: made up.')
            if ours else 'my own',
            'isActive': 'True' if on else 'False',
            'position': {'raw': f({'x': x, 'y': -0.3, 'z': 0}), 'spread': f({'x': 0, 'y': 0, 'z': 0})},
            'direction': {'raw': f({'horizontalAngle': h, 'verticalAngle': v}), 'spread': f({'horizontalAngle': 0, 'verticalAngle': 0})},
            'spin': {'raw': f({'topBottom': 0, 'leftRight': 0, 'screw': 0}), 'spread': f({'topBottom': 0, 'leftRight': 0, 'screw': 0})},
            'speedAndRate': {'raw': f({'speed': speed, 'secondsPerLaunch': 1.2, 'PostDelay': 0}),
                             'spread': f({'speed': 0, 'secondsPerLaunch': 0, 'PostDelay': 0})},
            'DataName': name, 'CanUpdate': 'True'}


def launch_state(p):
    """Where a ball leaves the machine and how fast, from a preset's settings (what machine.preset turns back)."""
    r = {k: float(w) for k, w in {**p['position']['raw'], **p['direction']['raw'], **p['speedAndRate']['raw']}.items()}
    h, el = math.radians(r['horizontalAngle']), math.radians(r['verticalAngle'])
    sp = r['speed']
    vel = (-sp * math.sin(h) * math.cos(el), sp * math.sin(el), -sp * math.cos(h) * math.cos(el))
    pos = (r['x'] - ARM * math.sin(h), r['y'] + BASE_Y, r['z'] + BASE_Z - ARM * math.cos(h))
    return pos, vel


class Log:
    def __init__(self):
        self.lines = [stamp(100) + '[Info]app started']

    def add(self, ms, text):
        self.lines.append(stamp(ms) + text)

    def state(self, ms, frm, to):
        self.add(ms, '[Info]GAME STATE PREV %s CURRENT %s' % (frm, to))

    def presets(self, ms, table, how='save'):
        body = json.dumps({'settingsVersion': '1', 'shots': {'data': table}}, indent=2, separators=(',', ':')).split('\n')
        if how == 'save':
            self.add(ms, '[UI]Saving Json to (/x/settings/BallLauncherSettings.json)  :{')
            self.lines.extend(body[1:])
        else:
            self.add(ms, '[Info]Loading Settings JSON for object. null:length:string:BallLauncherDeviceSettings  ')
            self.lines.append('notnull:%d{' % len(body))
            self.lines.extend(body[1:])
        self.add(ms + 1, '[UI]after the json')

    def launch(self, ms, p, kind='toss'):
        pos, vel = launch_state(p)
        self.add(ms, '[MPMatch]Sending ball %s to opponent: p:%s  v:%s' % (kind, v3(pos), v3(vel)))

    def touch(self, ms, echo=False):
        pos, vel = (0.05, 0.98, -1.45), (0.3, 2.0, 7.5)
        self.add(ms, '[Physics-BallCollisions]Dynamic Collision...')
        self.add(ms, '[Physics-BallCollisions]..preCollisionState:{pos:%s,vel:%s,rRate:%s,Rot:(0,0,0,1),Time:(1)}'
                 % (v3(pos), v3((-0.4, -1.2, -4.0)), v3((100.0, 0.0, 5.0))))
        self.add(ms, '[Physics-BallCollisions]..postCollisionState:{pos:%s,vel:%s,rRate:%s,Rot:(0,0,0,1),Time:(1)}'
                 % (v3(pos), v3(vel), v3((0.0, 0.0, 0.0))))
        self.add(ms, '[Physics-BallCollisions]..originalPostCollisionState:{pos:%s,vel:%s,rRate:%s,Rot:(0,0,0,0),Time:(0)}'
                 % (v3((0, 0, 0)), v3((0, 0, 0)), v3((0, 0, 0))))
        if echo:
            self.add(ms + 1, '[MPMatch]Sending ball hit to opponent: p:%s  v:%s  r:%s' % (v3(pos), v3(vel), v3((0, 0, 0))))


SLOW = preset('49.1 Slow topspin to middle', True, ours=True, item='A-t-M-s-n', h=5.0, v=18.0, speed=5.5)
FAST = preset('50.1 Fast topspin to backhand', False, ours=True, item='A-t-B-f-n', h=-5.0, v=22.0, speed=5.0)
OLD = preset('48.1 Slower ball topspin', False, ours=True, h=12.0, v=14.0, speed=7.0, x=-0.2)     # before items were kinds of ball
MINE = preset('12.1 My serve', False, h=0.0, v=10.0, speed=9.0, x=0.2)


def practice_log():
    """One visit: 30 balls of 49.1 (touched 24, one echo), 10 of 50.1, 6 of an old one of the dashboard's, 5 of the player's
    own, then a pause of more than 5 minutes and 4 balls of 49.1 (a second run); a match afterwards with a launch-like line
    that is not practice."""
    log = Log()
    log.presets(1000, {'AAA': SLOW, 'BBB': FAST, 'CCC': MINE, 'DDD': OLD}, how='load')
    log.state(2000, 'Home', 'ballMachine')
    ms = 3000
    for i in range(30):
        log.launch(ms, SLOW)
        if i < 24:
            log.touch(ms + 500, echo=(i == 0))
        ms += 1300
    for _ in range(10):
        log.launch(ms, FAST)
        ms += 1300
    for _ in range(6):
        log.launch(ms, OLD)
        ms += 1300
    for _ in range(5):
        log.launch(ms, MINE)
        log.touch(ms + 600)
        ms += 1300
    ms += 400_000
    for _ in range(4):
        log.launch(ms, SLOW)
        ms += 1300
    log.state(ms + 1000, 'ballMachine', 'Home')
    log.launch(ms + 5000, SLOW)          # outside the ball machine: not practice
    return log.lines


class Reading(unittest.TestCase):
    def test_runs_count_balls_and_touches_by_preset(self):
        got = practice.runs(practice_log())
        self.assertEqual(len(got), 2)
        one, two = got
        self.assertEqual((one['balls'], one['touched'], one['unknown']), (51, 29, 0))
        self.assertEqual([(p['name'], p['ours'], p['items'], p['balls'], p['touched']) for p in one['presets']],
                         [('49.1 Slow topspin to middle', True, ['A-t-M-s-n'], 30, 24), ('50.1 Fast topspin to backhand', True, ['A-t-B-f-n'], 10, 0),
                          ('48.1 Slower ball topspin', True, ['easy', 'steady'], 6, 0), ('12.1 My serve', False, [], 5, 5)])
        self.assertEqual((two['balls'], two['touched']), (4, 0))
        self.assertEqual(one['start'], '2030-01-02 10:00:03')
        self.assertLess(one['end'], two['start'])

    def test_the_ball_put_away_under_the_floor_is_no_ball(self):
        # as the ball machine opens the game sends its ball to p:(0,-100,0) with no speed: not a launch, and a visit
        # that holds nothing else is no run
        parked = '[MPMatch]Sending ball toss to opponent: p:(0,-100,0)  v:(0,0,0)'
        lines = practice_log()
        at = next(i for i, line in enumerate(lines) if 'CURRENT ballMachine' in line) + 1
        lines.insert(at, stamp(2100) + parked)
        log = Log()
        log.state(900_000, 'Home', 'ballMachine')
        log.add(900_100, parked)
        log.state(905_000, 'ballMachine', 'Home')
        got = practice.runs(lines + log.lines[1:])
        self.assertEqual([(r['balls'], r['unknown'], r['touched']) for r in got], [(51, 0, 29), (4, 0, 0)])
        self.assertEqual(got[0]['start'], '2030-01-02 10:00:03')

    def test_a_combos_balls_are_its_own_though_a_plan_preset_fits_the_first(self):
        # a drill plays a combo's balls in order: the first, though the plan's preset of the same ball (switched on)
        # fits it as well, is the combo's when the combo's second ball comes right after it
        def ball(j, **kw):
            p = preset(f'51.{j} Combo ball {j}', False, ours=True, item='C-R-tBl-tM', **kw)
            p['Description'] = machine.MARK + f', training plan [C-R-tBl-tM]: made up (ball {j} of 2), from your recent sessions.'
            return p
        item, one, two = preset('49.1 Serve topspin BH long', True, ours=True, item='R-t-B-l-fF'), ball(1), ball(2, h=-5.0, v=22.0, speed=5.0)
        log = Log()
        log.presets(1000, {'AAA': item, 'BBB': one, 'CCC': two}, how='load')
        log.state(2000, 'Home', 'ballMachine')
        ms = 3000
        for _ in range(10):
            log.launch(ms, one)
            log.launch(ms + 1200, two)
            ms += 3200
        for _ in range(6):
            log.launch(ms, item)
            ms += 2000
        (run,) = practice.runs(log.lines)
        self.assertEqual(sorted((p['name'], p['items'], p['balls']) for p in run['presets']),
                         [('49.1 Serve topspin BH long', ['R-t-B-l-fF'], 6), ('51.1 Combo ball 1', ['C-R-tBl-tM'], 10),
                          ('51.2 Combo ball 2', ['C-R-tBl-tM'], 10)])
        # the same with the plan's preset fitting the combo's second ball instead, and the combo kept by the player
        kept = lambda p: dict(p, Description=p['Description'].replace(machine.MARK, machine.KEPT))      # noqa: E731
        item = preset('49.1 Topspin to BH', True, ours=True, item='A-t-B-f-n', h=-5.0, v=22.0, speed=5.0)
        log = Log()
        log.presets(1000, {'AAA': item, 'BBB': kept(one), 'CCC': kept(two)}, how='load')
        log.state(2000, 'Home', 'ballMachine')
        ms = 3000
        for _ in range(10):
            log.launch(ms, one)
            log.launch(ms + 1200, two)
            ms += 3200
        (run,) = practice.runs(log.lines)
        self.assertEqual(sorted((p['name'], p['balls']) for p in run['presets']), [('51.1 Combo ball 1', 10), ('51.2 Combo ball 2', 10)])
        # balls far apart are not a combo's
        self.assertEqual(practice.in_order(['P', 'B2'], [[('P', 0, True), ('B1', 0, False)], [('B2', 0, False)]],
                                           [{'P': {}, 'B1': practice._flat(kept(one))}, {'B2': practice._flat(two)}], [0, 9000]),
                         ['P', 'B2'])

    def test_a_log_with_no_ball_machine_or_no_presets(self):
        self.assertEqual(practice.runs([stamp(1) + '[Info]app started']), [])
        log = Log()
        log.state(1000, 'Home', 'ballMachine')
        log.launch(2000, SLOW)
        got = practice.runs(log.lines)
        self.assertEqual((got[0]['balls'], got[0]['unknown'], got[0]['presets']), (1, 1, []))

    def test_a_preset_says_which_item_it_is_for_in_its_description(self):
        # the Description names the item, whatever the preset is called; the name is only for the game's list
        flat = lambda p: practice._flat(p)          # noqa: E731
        self.assertEqual(practice.items_of(flat(SLOW)), ('A-t-M-s-n',))
        self.assertEqual(practice.items_of(flat(dict(SLOW, DataName='My name for it'))), ('A-t-M-s-n',))
        self.assertEqual(practice.items_of(flat(dict(MINE, DataName='49.1 Slow topspin to middle'))), ())     # a name proves nothing
        # a preset from the six-item plan: its name's label stood for those items, which a plan kept from then still asks for
        self.assertTrue(flat(OLD)['ours'])
        self.assertEqual(practice.items_of(flat(OLD)), ('easy', 'steady'))
        self.assertEqual(practice.items_of(flat(dict(MINE, DataName='48.1 Slower ball topspin'))), ())       # not the dashboard's
        self.assertEqual(practice.items_of(flat(MINE)), ())
        self.assertEqual(practice.items_of({}), ())

    def test_update_reads_only_new_or_grown_logs(self):
        tmp = tempfile.mkdtemp()
        try:
            logs, build = os.path.join(tmp, 'logs'), os.path.join(tmp, 'build')
            os.makedirs(logs)
            path = os.path.join(logs, 'ALL-01.02.2030.10.00.00.AM.log')
            with open(path, 'w', encoding='utf-8', newline='\n') as f:
                f.write('\n'.join(practice_log()) + '\n')
            self.assertIsNone(practice.rows(build))
            rows = practice.update(logs, build)
            self.assertEqual([r['balls'] for r in rows], [51, 4])
            self.assertEqual(practice.rows(build), rows)
            real = practice.runs
            practice.runs = lambda lines: self.fail('an unchanged log was read again')
            try:
                self.assertEqual(practice.update(logs, build), rows)
            finally:
                practice.runs = real
            with open(path, 'a', encoding='utf-8', newline='\n') as f:      # it grew: read again
                f.write(stamp(9_000_000) + '[Info]GAME STATE PREV Home CURRENT ballMachine\n')
            self.assertEqual(len(practice.update(logs, build)), 2)
            for name in (practice.FILE, practice.CACHE):
                with open(os.path.join(build, name), encoding='utf-8') as f:
                    kept = json.load(f)
                self.assertNotIn('Sending', json.dumps(kept))       # counts and names only, no log lines
            self.assertEqual(sorted(kept), ['logs', 'reader'])
            self.assertEqual(sorted(os.listdir(build)), sorted([practice.FILE, practice.CACHE]))    # no .part left
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


def rec(drills, created='2030-01-02 09:00:00', key='A-t-M-s-n', **more):
    return dict({'id': 'R1', 'created': created, 'saved_at': '2030-01-02T09:05:00', 'level': 100,
                 'items': {'P1': {'key': key, 'title': 'Keep the slower ball on the table'}},
                 'metrics_then': {'steady': [70.0, 400]},
                 'plan': {'focus': [{'plan_item': 'P1', 'title': 'Slow balls', 'drills': drills,
                                     'targets': [{'metric': 'steady', 'now_pct': 70.0, 'target_pct': 75.0, 'min_tries': 50}]}]}},
                **more)


MACHINE = [{'name': 'Slow-ball blocks', 'mode': 'ball_machine', 'ball_machine_preset': 'P1-topspin'},
           {'name': 'Play the AI', 'mode': 'ai_match'}]
RUNS = [{'start': '2030-01-02 10:00:03', 'end': '2030-01-02 10:01:00', 'balls': 45, 'touched': 29, 'unknown': 0,
         'presets': [{'name': '49.1 Slow topspin to middle', 'ours': True, 'items': ['A-t-M-s-n'], 'balls': 30, 'touched': 24},
                     {'name': '50.1 Fast topspin to backhand', 'ours': True, 'items': ['A-t-B-f-n'], 'balls': 10, 'touched': 0},
                     {'name': '12.1 My serve', 'ours': False, 'items': [], 'balls': 5, 'touched': 5}]},
        {'start': '2030-01-01 10:00:00', 'end': '2030-01-01 10:01:00', 'balls': 50, 'touched': 50, 'unknown': 0,
         'presets': [{'name': '49.1 Slow topspin to middle', 'ours': True, 'items': ['A-t-M-s-n'], 'balls': 50, 'touched': 50}]}]


def shots(pct, n, match='2030-01-02 12:00:00'):
    """Made-up rally shots at level 100 on the steady measure: pct of n landed."""
    hit = round(pct * n / 100)
    return [{'match': match, 'date': match[:10], 'level': 100, 'vs': 'AI', 'n': 3, 'inSpeed': 7.0, 'shot': 'D',
             'ok': 1 if i < hit else 0} for i in range(n)]


class FollowUp(unittest.TestCase):
    def test_asked_and_done_are_kept_apart(self):
        r = rec(MACHINE)
        ask = plans.asked(r, plans.focus(r['plan'])[0])
        self.assertEqual((ask['item'], ask['title'], ask['keys'], ask['drills'], ask['machine']),
                         ('P1', 'Keep the slower ball on the table', ['A-t-M-s-n'],
                          [{'name': 'Slow-ball blocks', 'mode': 'ball_machine'}, {'name': 'Play the AI', 'mode': 'ai_match'}],
                          ['Slow-ball blocks']))
        self.assertEqual(plans.asked_text(ask), 'Slow-ball blocks (on the ball machine); Play the AI (in a match against the AI).')
        d = plans.done(ask, RUNS, after=r['created'])
        self.assertEqual((d['balls'], d['touched'], d['days'], d['other_balls']), (30, 24, ['2030-01-02'], 15))
        self.assertEqual(plans.practice_state(ask, d), 'done')
        self.assertEqual(plans.done_text(d), '30 balls on the ball machine with its presets since the plan, on 1 day; your bat '
                         'touched 24. 15 other balls on the ball machine, not counted for it.')
        self.assertEqual(plans.done_text(dict(d, balls=0, other_balls=0), 'in its time'), 'No ball machine practice of it in its time.')
        self.assertEqual(plans.done(ask, RUNS, after=r['created'], upto='2030-01-02 09:30:00')['balls'], 0)
        self.assertEqual(plans.done(ask, None), {'read': False})
        # a preset the player kept in a drill of theirs (machine.KEPT) is theirs, and still counts for its item
        kept = [dict(r, presets=[dict(x, ours=False) for x in r['presets']]) for r in RUNS]
        self.assertEqual(plans.done(ask, kept, after=r['created'])['balls'], 30)
        self.assertEqual(plans.practice_state(ask, {'read': False}), 'not read')
        self.assertEqual(plans.practice_state(ask, dict(d, balls=5)), 'too little')
        self.assertEqual(plans.practice_state(ask, dict(d, balls=0)), 'not found')
        other = rec([{'name': 'Play the AI', 'mode': 'ai_match'}])
        oa = plans.asked(other, plans.focus(other['plan'])[0])
        self.assertEqual(plans.practice_state(oa, dict(d, balls=0)), 'not visible')

    def test_a_better_number_is_credited_only_with_practice(self):
        better = {'evidence': 'enough', 'change': 'better', 'status': 'better, target not reached'}
        flat = {'evidence': 'enough', 'change': 'no clear change', 'status': 'no clear change'}
        r = rec(MACHINE)
        ask = plans.asked(r, plans.focus(r['plan'])[0])
        did = plans.done(ask, RUNS, after=r['created'])
        none = dict(did, balls=0, touched=0, days=[])
        self.assertIn('may have helped', plans.reading(better, ask, did))
        self.assertIn('does not show in your matches yet', plans.reading(flat, ask, did))
        for d, a in ((none, ask), (dict(did, balls=3), ask), ({'read': False}, ask),
                     (none, dict(ask, machine=[]))):
            said = plans.reading(better, a, d)
            self.assertIn('not put down to the plan', said)
            self.assertNotIn('may have helped', said)
        self.assertIsNone(plans.reading({'evidence': 'too few', 'status': 'too few tries yet'}, ask, did))
        self.assertIsNone(plans.reading({'evidence': 'none', 'status': 'not played yet'}, ask, did))

    def test_judge_keeps_evidence_change_and_target_apart(self):
        r = rec(MACHINE)
        t = plans.focus(r['plan'])[0]['targets'][0]
        few = plans.judge(t, shots(90, 20), r)
        self.assertEqual((few['evidence'], few['change'], few['status']), ('too few', None, 'too few tries yet'))
        none = plans.judge(t, [], r)
        self.assertEqual((none['evidence'], none['status']), ('none', 'not played yet'))
        up = plans.judge(t, shots(90, 200), r)
        self.assertEqual((up['evidence'], up['change'], up['at_target'], up['status']), ('enough', 'better', True, 'reached'))
        close = plans.judge(t, shots(76, 60), r)           # past the target, but within chance of 70% of 400
        self.assertEqual((close['change'], close['at_target'], close['status']),
                         ('no clear change', True, 'at target, not clearly better'))
        down = plans.judge(t, shots(50, 200), r)
        self.assertEqual((down['change'], down['status']), ('worse', 'worse'))

    def test_track_and_the_brief_say_what_was_done(self):
        r = rec(MACHINE)
        rows = shots(90, 200)
        h = plans.track([r], rows, RUNS)[0]
        w = h['work'][0]
        self.assertEqual((w['state'], w['balls'], w['asked_text']), ('done', 30, 'Slow-ball blocks (on the ball machine); Play the AI (in a match against the AI).'))
        t = h['targets'][0]
        self.assertEqual((t['status'], t['practice']), ('reached', 'done'))
        self.assertIn('may have helped', t['reading'])
        bare = plans.track([r], rows, [])[0]
        self.assertEqual(bare['work'][0]['state'], 'not found')
        self.assertIn('not put down to the plan', bare['targets'][0]['reading'])
        self.assertIn('at the next import or rebuild', plans.track([r], rows, None)[0]['work'][0]['done_text'])
        facts_ = [f['text'] for f in plans.history([r], rows, prows=RUNS)]
        self.assertTrue(any('P1 practice asked: Slow-ball blocks (on the ball machine); Play the AI (in a match against the AI). Ball machine practice of it '
                            "in the logs since: 30 balls from the dashboard's presets for it on 1 day(s), the bat touched "
                            '24. Other ball machine balls since: 15. Practice: done.' in f for f in facts_), facts_)
        self.assertTrue(any(f.endswith(': reached; practice behind it: done.') for f in facts_), facts_)
        facts_ = [f['text'] for f in plans.history([r], rows, prows=[])]
        self.assertTrue(any(f.endswith(': reached; practice behind it: none in the logs.') for f in facts_), facts_)
        few = [f['text'] for f in plans.history([r], shots(90, 20), prows=[])]
        self.assertTrue(any(f.endswith(': too few tries yet.') for f in few), few)
        self.assertIn('credit a plan only where the EARLIER PLANS show its practice was done', ' '.join(plans.rules(2).split()))


if __name__ == '__main__':
    unittest.main()
