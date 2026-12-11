"""A ball as ball machine settings: the launches a real game logged, turned back into the presets that made them; the
training plan's presets merged into the game's ball machine file, and put on a stand-in Quest and taken back."""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'src'))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elevendash import machine  # noqa: E402

# (preset as saved: x, y, z, horizontalAngle, verticalAngle, topBottom, leftRight, speed),
# (the launch the game logged for it: position, velocity, rotation rate). Three presets with no spread, from a log of
# 2026-10 in which the player used the ball machine; ball machine data only.
LAUNCHES = [
    ((0.717395, -0.245392, 0.180000, 20.344719, -7.118683, 86.423050, 35.561310, 8.878535),
     ((0.676023, 0.961608, 1.868623), (-3.062985, -1.100273, -8.260503), (-28619.871, -12703.389, 12304.269))),
    ((0.0, 0.0, 0.0, 0.0, 36.643456, 8.0, 0.0, 5.4),
     ((0.0, 1.207000, 1.681200), (0.0, 3.222901, -4.332771), (-2880.0, 0.0, 0.0))),
    ((-0.427691, -0.290000, -0.217724, -17.920000, 19.040001, 30.130000, 0.0, 7.740000),
     ((-0.391076, 0.917000, 1.469249), (2.251221, 2.525006, -6.961605), (-10320.590, 0.0, -3337.438))),
]


class Preset(unittest.TestCase):
    def test_a_logged_launch_gives_back_its_preset(self):
        for want, (pos, vel, rr) in LAUNCHES:
            got = machine.preset(pos, vel, rr)
            for k, w, tol in zip(('x', 'y', 'z', 'h', 'v', 'tb', 'lr', 'speed'), want, (2e-3,) * 3 + (0.01,) * 5):
                self.assertAlmostEqual(got[k], w, delta=tol, msg=f'{k} for the preset {want}')

    def test_a_ball_not_heading_to_the_player_has_no_preset(self):
        self.assertIsNone(machine.preset((0, 1, 1.5), (0, 1, 5), (0, 0, 0)))
        self.assertIsNone(machine.preset((0, 1, 1.5), (0, 0, 0), (0, 0, 0)))
        self.assertIsNone(machine.preset(None, (0, 1, -5), (0, 0, 0)))


# ---- the game's ball machine file, made up: two presets of the player's own and one the dashboard put there before
def made_up_file():
    shots = {}
    for sid, name, on, desc in (('ABCDEF', '12.1 My serve', 'True', 'Short backspin, long'),
                                ('GHIJKL', '12.2 Long push', 'False', ''),
                                ('MNOPQR', '40.1 Slower ball topspin', 'True', machine.MARK + ', training plan: old. Made 2026-11-01.')):   # from before items were kinds of ball
        p = json.loads(json.dumps(machine.TEMPLATE))
        p.update(Description=desc, isActive=on, DataName=name)
        p['position']['raw']['x'] = '0.389999985694885'
        shots[sid] = p
    v = {'settingsVersion': '3', 'ballCount': '0', 'timeScale': '1', 'shuffle': 'False',
         'shots': {'LastModified': '1/1/0001 12:00:00 AM', 'Dirty': 'False', 'Deleted': 'False', 'data': shots},
         'showSidePanel': 'True'}
    return machine.dump(v)


def item(key, short, rank, status, gain, title=None):
    return {'key': key, 'rank': rank, 'short': short, 'status': status, 'gain': gain, 'title': title or f'Rally shots against {short}',
            'title_zh': 'made up zh ' + key}


PLAN = [item('A-CP-b', 'Light backspin chop/push', 1, 'working', 0.29),
        item('A-t-B-f-n', 'Fast topspin to backhand', 2, 'working', 0.2),
        item('R-b-B-l-n', 'Serve light backspin BH long', 3, 'none', 0.18),
        item('A-t-M-s-n', 'Slow topspin to middle', 4, 'reached', 0.3),        # at its target: kept up, not worked on
        item('R-T-F-s-n', 'Serve heavy topspin FH short', 5, 'working', 0.05)]  # no preset: fewer than MACHINE_MIN balls


def mrow(key, kind, **kw):
    r = {'key': key, 'item': key, 'kind': kind, 'order': 0, 'balls': 40, 'itemBalls': 40,
         'share': 100.0, 'every': 0.98, 'x': -0.02, 'xSpread': 0.41, 'y': -0.28, 'ySpread': 0.06, 'z': -0.24, 'zSpread': 0.14,
         'h': -1.1, 'hSpread': 10.8, 'v': 4.8, 'vSpread': 1.5, 'speed': 8.25, 'speedSpread': 0.79, 'tb': 39.0,
         'tbSpread': 15.2, 'lr': 0.0, 'lrSpread': 7.0}
    r.update(kw)
    return r


ROWS = [mrow('A-CP-b', 'backspin', tb=-40.0), mrow('A-t-B-f-n', 'topspin', speed=12.0), mrow('R-b-B-l-n', 'backspin', tb=-20.0, every=1.8),
        mrow('A-t-M-s-n', 'topspin')]


def strings(v):
    return all(strings(x) for x in v.values()) if isinstance(v, dict) else isinstance(v, str)


class File(unittest.TestCase):
    def test_the_layout_is_the_games(self):
        text = made_up_file()
        self.assertTrue(text.startswith('{\n  "settingsVersion":"3",\n'))
        self.assertFalse(text.endswith('\n'))
        self.assertEqual(machine.dump(machine.read(text)), text)
        self.assertEqual(machine.dump(machine.read(text.encode('utf-8'))), text)
        # the newer files' drills: lists as the game writes them (from a save of 2026-12, values made up)
        drills = ('{\n  "noDrillDrill":{\n    "id":"__bm_noDrill__",\n    "shots":[\n      {\n        "shotKey":"ABCDEF",\n'
                  '        "isActive":"True"\n      },\n      {\n        "shotKey":"GHIJKL",\n        "isActive":"False"\n      }\n'
                  '    ]\n  },\n  "userDrills":[\n  ],\n  "specialDrills":[\n    {\n      "id":"bm_all",\n      "shots":[\n      ]\n'
                  '    }\n  ]\n}')
        import json as j
        self.assertEqual(machine.dump(j.loads(drills)), drills)

    def test_plan_items(self):
        # the items still to work on that have a preset, in the plan's order; one without balls enough has none
        items = machine.plan_items(PLAN, ROWS)
        self.assertEqual([(r['key'], m['item']) for r, m in items], [('A-CP-b', 'A-CP-b'), ('A-t-B-f-n', 'A-t-B-f-n'), ('R-b-B-l-n', 'R-b-B-l-n')])
        self.assertEqual(machine.plan_items(PLAN[3:], ROWS), [])
        self.assertEqual(machine.plan_items([], ROWS), [])
        self.assertEqual(machine.plan_items(PLAN, []), [])

    def test_needs_is_not_having_reached_the_target(self):
        # no split by what an item is worth: only its status says
        for status, want in (('working', True), ('none', True), ('reached', False)):
            self.assertEqual(machine.needs({'status': status, 'gain': 0.01}), want)
            self.assertEqual(machine.needs({'status': status, 'gain': 9.0}), want)

    def test_picks(self):
        # every item with a preset can be picked, in the plan's order; those still to work on are the default
        self.assertEqual([(r['key'], m['kind'], need) for r, m, need in machine.choices(PLAN, ROWS)],
                         [('A-CP-b', 'backspin', True), ('A-t-B-f-n', 'topspin', True), ('R-b-B-l-n', 'backspin', True), ('A-t-M-s-n', 'topspin', False)])
        pick = lambda keys: [r['key'] for r, m in machine.plan_items(PLAN, ROWS, keys)]
        self.assertEqual(pick(['A-t-M-s-n', 'A-t-B-f-n']), ['A-t-B-f-n', 'A-t-M-s-n'])      # the plan's order, not the pick's
        self.assertEqual(pick(['A-t-M-s-n']), ['A-t-M-s-n'])
        for bad in ([], ['R-T-F-s-n'], ['nope'], 'A-CP-b', [3]):
            with self.assertRaises(ValueError):
                machine.plan_items(PLAN, ROWS, bad)
        text, info = machine.merge(made_up_file(), PLAN, ROWS, ['A-t-M-s-n', 'A-t-B-f-n'], today='2026-12-01')
        added = [p for k, p in machine.read(text)['shots']['data'].items() if k not in machine.read(made_up_file())['shots']['data']]
        self.assertEqual([(p['DataName'], p['isActive']) for p in added],
                         [('13.1 Fast topspin to backhand', 'True'), ('14.1 Slow topspin to middle', 'False')])
        self.assertEqual(info['items'], ['A-t-B-f-n', 'A-t-M-s-n'])
        # nothing still to work on: the default says to pick one already working
        with self.assertRaisesRegex(ValueError, 'pick an item already working'):
            machine.merge(made_up_file(), PLAN[3:], ROWS)

    def test_a_preset_says_its_item_and_old_ones_say_none(self):
        text, info = machine.merge(made_up_file(), PLAN, ROWS, today='2026-12-01', rng=__import__('random').Random(1))
        data = machine.read(text)['shots']['data']
        added = [p for p in data.values() if machine.ours(p)]
        self.assertEqual([machine.item_in(p['Description']) for p in added], ['A-CP-b', 'A-t-B-f-n', 'R-b-B-l-n'])
        self.assertEqual([machine.item_in(p['Description']) for p in added], info['items'])
        self.assertTrue(all(p['Description'].startswith(machine.MARK) for p in added))
        # a preset of the player's own, one from before items were kinds of ball, and anything else say no item
        for d in (machine.MARK + ', training plan: old. Made 2026-11-01.', 'Short backspin, long', '', None, 5, machine.MARK, machine.MARK + ', training plan []: x'):
            self.assertIsNone(machine.item_in(d))

    def test_merge(self):
        text, info = machine.merge(made_up_file(), PLAN, ROWS, today='2026-12-01', rng=__import__('random').Random(1))
        old = machine.read(made_up_file())
        new = machine.read(text)
        self.assertEqual(machine.dump(new), text)
        self.assertEqual({k: v for k, v in new.items() if k != 'shots'}, {k: v for k, v in old.items() if k != 'shots'})
        self.assertEqual({k: v for k, v in new['shots'].items() if k != 'data'}, {k: v for k, v in old['shots'].items() if k != 'data'})
        data = new['shots']['data']
        # the player's own: kept as they were, only switched off; the dashboard's from before: gone
        for sid in ('ABCDEF', 'GHIJKL'):
            self.assertEqual(data[sid], dict(old['shots']['data'][sid], isActive='False'))
        self.assertNotIn('MNOPQR', data)
        self.assertEqual((info['removed'], info['kept'], info['items']), (1, 2, ['A-CP-b', 'A-t-B-f-n', 'R-b-B-l-n']))
        added = [p for k, p in data.items() if k not in old['shots']['data']]
        # named by the group's number and the item's short label; the first is switched on, the others wait in the game
        self.assertEqual([(p['DataName'], p['isActive']) for p in added],
                         [('13.1 Light backspin chop/push', 'True'), ('14.1 Fast topspin to backhand', 'False'), ('15.1 Serve light backspin BH long', 'False')])
        self.assertEqual([a['name'] for a in info['added']], [p['DataName'] for p in added])
        # the numbers they got in the game, after the player's own highest (12)
        self.assertEqual(info['top'], 12)
        self.assertEqual([(a['number'], a['group']) for a in info['added']], [('13.1', 13), ('14.1', 14), ('15.1', 15)])
        for p in added:
            self.assertEqual(tuple(p), machine.PRESET_KEYS)
            self.assertTrue(p['Description'].startswith(machine.MARK) and 'Made 2026-12-01' in p['Description'])
            self.assertTrue(strings(p))
        a = added[0]
        self.assertEqual(a['position'], {'raw': {'x': '-0.02', 'y': '-0.28', 'z': '-0.24'}, 'spread': {'x': '0.41', 'y': '0.06', 'z': '0.14'}})
        self.assertEqual(a['spin']['raw'], {'topBottom': '-40', 'leftRight': '0', 'screw': '0'})
        self.assertEqual(a['speedAndRate']['raw'], {'speed': '8.25', 'secondsPerLaunch': '0.98', 'PostDelay': '0'})
        self.assertEqual(added[2]['speedAndRate']['raw']['secondsPerLaunch'], '1.8')
        self.assertEqual(added[1]['speedAndRate']['raw']['speed'], '12')
        self.assertTrue(all(len(k) == 6 and k.isalpha() and k.isupper() for k in data))
        # again on its own output: the dashboard's presets are replaced, not added twice
        again, info2 = machine.merge(text, PLAN, ROWS, today='2026-12-02')
        self.assertEqual((info2['removed'], info2['kept'], len(machine.read(again)['shots']['data'])), (3, 2, 5))
        self.assertEqual([a['name'] for a in info2['added']], [a['name'] for a in info['added']])

    def test_spread(self):
        # the machine draws each setting on its own, so a rally ball's spread is half the half-width of the AI's middle
        # half; the ball a return faces (a serve) keeps it whole
        self.assertEqual(machine.spread(1.0, 3.0, 'R'), 1.0)
        self.assertEqual(machine.spread(1.0, 3.0, 'A'), 0.5)
        self.assertEqual(machine.RALLY_SPREAD, 0.5)

    def test_drills_kept_in_step(self):
        # the newer layout: the plain machine as a drill listing every preset with its switch, the game's lists of saved
        # shots, and a drill of the player's own that holds one of the dashboard's presets from before
        v = machine.read(made_up_file())
        keys = list(v['shots']['data'])
        v['noDrillDrill'] = {'id': '__bm_noDrill_id__', 'name': 'ballMachine', 'order': '0', 'ballsPerShot': '1', 'stopMode': '0',
                             'stopValue': '0', 'speed': '1',
                             'shots': [{'shotKey': k, 'isActive': v['shots']['data'][k].get('isActive', 'False')} for k in keys]}
        v['userDrills'] = [{'id': 'mine', 'name': 'Mine', 'shots': [{'shotKey': 'MNOPQR', 'isActive': 'True'}, {'shotKey': 'ABCDEF', 'isActive': 'True'}]}]
        v['specialDrills'] = [{'id': 'bm_all', 'name': 'bm_special_allSavedShots', 'shots': []}]
        text, info = machine.merge(machine.dump(v), PLAN, ROWS, today='2026-12-01', rng=__import__('random').Random(1))
        new = machine.read(text)
        data = new['shots']['data']
        plain = new['noDrillDrill']['shots']
        # every preset listed once, the removed one gone, each switch as in shots.data, the new ones at the end
        self.assertEqual(sorted(s['shotKey'] for s in plain), sorted(data))
        self.assertEqual([s['shotKey'] for s in plain[:2]], [k for k in keys if k != 'MNOPQR'])
        self.assertTrue(all(s['isActive'] == data[s['shotKey']]['isActive'] for s in plain))
        self.assertEqual([tuple(s) for s in plain], [('shotKey', 'isActive')] * len(plain))
        self.assertEqual(sum(s['isActive'] == 'True' for s in plain), sum(a['on'] for a in info['added']))
        # the player's drill keeps their own preset (switch and all) and loses the one taken out
        self.assertEqual(new['userDrills'][0]['shots'], [{'shotKey': 'ABCDEF', 'isActive': 'True'}])
        self.assertEqual(new['specialDrills'], v['specialDrills'])
        self.assertEqual({k: x for k, x in new['noDrillDrill'].items() if k != 'shots'}, {k: x for k, x in v['noDrillDrill'].items() if k != 'shots'})
        # a file without drills gets none
        self.assertNotIn('noDrillDrill', machine.read(machine.merge(made_up_file(), PLAN, ROWS, today='2026-12-01')[0]))

    def test_not_a_file(self):
        for bad in ('', 'nope', '[]', '{"shots": {}}', '{"shots": {"data": {"A": 1}}}'):
            with self.assertRaises(ValueError):
                machine.read(bad)
        with self.assertRaises(ValueError):
            machine.merge(made_up_file(), PLAN[3:], ROWS)


class OnTheQuest(unittest.TestCase):
    """Put and Undo against a stand-in for File Sharing: what is sent, what is kept, and that nothing else is touched."""

    def setUp(self):
        import tempfile
        from elevendash import app, workspace
        from fake_quest import FakeQuest
        self.tmp = tempfile.TemporaryDirectory()
        self.quest = FakeQuest({'logs/ALL-12.01.2026.4.59.08.PM.log': b'a log', machine.QUEST_DIR + '/' + machine.FILE: made_up_file().encode('utf-8'),
                                machine.QUEST_DIR + '/other-eleven.json': b'{}'})
        self.ws = workspace.init(os.path.join(self.tmp.name, 'ws'), self.quest.host)
        os.makedirs(self.ws.build, exist_ok=True)
        for name, rows in (('plan', PLAN), ('plan_machine', ROWS)):
            with open(os.path.join(self.ws.build, name + '.json'), 'w', encoding='utf-8') as f:
                json.dump({'rows': rows}, f)
        self.app = app.App(self.ws, open_browser=False)
        self.kept = os.path.join(self.ws.root, app.MACHINE_BACKUPS)

    def tearDown(self):
        self.quest.close()
        self.tmp.cleanup()

    def on_quest(self):
        return self.quest.get(machine.QUEST_DIR + '/' + machine.FILE)

    def test_put_and_undo(self):
        first = self.on_quest()
        v = self.app.machine_view()
        self.assertEqual([(i['key'], i['presets'], i['needs']) for i in v['items']],
                         [('A-CP-b', 1, True), ('A-t-B-f-n', 1, True), ('R-b-B-l-n', 1, True), ('A-t-M-s-n', 1, False)])
        self.assertEqual((v['undo'], v['last']), ('', None))
        with self.assertRaisesRegex(ValueError, 'no ball machine settings'):
            self.app.machine_put(['R-T-F-s-n'])
        self.assertNotIn('PUT', self.quest.methods())
        r = self.app.machine_put()
        self.assertEqual(len(r['added']), 3)
        # the page can say where they are in the game's ball machine, until they are put back
        last = self.app.machine_view()['last']
        self.assertEqual((last['top'], [a['number'] for a in last['added']]), (12, ['13.1', '14.1', '15.1']))
        self.assertEqual(last['at'], self.app.machine_view()['undo'])
        after = self.on_quest()
        self.assertNotEqual(after, first)
        self.assertEqual(len(machine.read(after)['shots']['data']), 5)
        with open(r['backup'], 'rb') as f:
            self.assertEqual(f.read(), first)
        # what was sent: reads, one upload of that one file, a read back; never a delete
        self.assertNotIn('DELETE', self.quest.methods())
        puts = [(p, q) for m, p, q in self.quest.requests if m == 'PUT']
        self.assertEqual(puts, [('/uploadFile', {'path': 'settings', 'filename': 'BallLauncherSettings.json'})])
        self.assertEqual(self.quest.get('settings/other-eleven.json'), b'{}')
        self.assertEqual(self.quest.get('logs/ALL-12.01.2026.4.59.08.PM.log'), b'a log')
        # a second put replaces the dashboard's presets; Undo then steps back one put at a time
        import time
        time.sleep(1.1)                     # the copies kept are named to the second
        r2 = self.app.machine_put(['A-t-M-s-n'])
        self.assertEqual(len(machine.read(self.on_quest())['shots']['data']), 3)
        self.assertTrue(self.app.machine_view()['undo'])
        self.assertEqual([a['number'] for a in self.app.machine_view()['last']['added']], [a['number'] for a in r2['added']])
        self.app.machine_undo()
        self.assertEqual(self.on_quest(), after)
        self.assertEqual(self.app.machine_view()['last']['added'], r['added'])     # the first put's, on the Quest again
        self.app.machine_undo()
        self.assertEqual(self.on_quest(), first)
        self.assertEqual((self.app.machine_view()['undo'], self.app.machine_view()['last']), ('', None))
        with self.assertRaises(ValueError):
            self.app.machine_undo()
        names = os.listdir(os.path.join(self.kept, 'put-back'))
        self.assertEqual(len([n for n in names if not n.endswith('.added.json')]), 4)    # two put back, two replaced
        self.assertEqual(len([n for n in names if n.endswith('.added.json')]), 2)

    def test_put_what_was_picked(self):
        r = self.app.machine_put(['A-t-M-s-n'])
        self.assertEqual([(p['name'], p['on'], p['item']) for p in r['added']], [('13.1 Slow topspin to middle', True, 'A-t-M-s-n')])
        data = machine.read(self.on_quest())['shots']['data']
        self.assertEqual(sorted(p['DataName'] for p in data.values() if machine.ours(p)), ['13.1 Slow topspin to middle'])
        self.assertEqual([machine.item_in(p['Description']) for p in data.values() if machine.ours(p)], ['A-t-M-s-n'])

    def test_no_file_yet_and_no_quest(self):
        from elevendash import fetch
        with self.quest.lock:
            del self.quest.files[machine.QUEST_DIR + '/' + machine.FILE]
        with self.assertRaisesRegex(ValueError, 'no ball machine file'):
            self.app.machine_put()
        self.assertNotIn('PUT', self.quest.methods())
        self.quest.close()
        with self.assertRaises(fetch.QuestUnreachable):
            self.app.machine_put()
        self.ws.set(quest='')
        with self.assertRaisesRegex(ValueError, 'No Quest address'):
            self.app.machine_put()

    def test_a_file_changed_meanwhile_is_left_alone(self):
        from elevendash import fetch
        real = fetch.machine_get
        calls = []

        def get(host, timeout=20):
            calls.append(1)
            data = real(host, timeout)
            return data if len(calls) == 1 else data + b' '       # the game saved again between the two reads
        fetch.machine_get = get
        try:
            with self.assertRaisesRegex(ValueError, 'changed while this ran'):
                self.app.machine_put()
        finally:
            fetch.machine_get = real
        self.assertNotIn('PUT', self.quest.methods())
        self.assertFalse(os.path.isdir(self.kept) and os.listdir(self.kept))


if __name__ == '__main__':
    unittest.main()
