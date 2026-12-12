"""A ball as ball machine settings: the launches a real game logged, turned back into the presets that made them; the
training plan's presets merged into the game's ball machine file, and put on a stand-in Quest and taken back."""
import hashlib
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'src'))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elevendash import app, machine  # noqa: E402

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


# a combo (builddata's plan_combos) and its two balls, made up
COMBO = {'key': 'C-R-TBl-tB', 'rank': 1, 'title': 'Their heavy topspin serve, long, to your backhand, then topspin to your backhand',
         'short': 'Combo serve BH then BH', 'short1': 'Serve heavy topspin BH long', 'short2': 'then topspin to BH'}
COMBO_ROWS = [mrow('C-R-TBl-tB.1', 'heavy topspin', item='C-R-TBl-tB', order=1, every=1.8, tb=56.0),
              mrow('C-R-TBl-tB.2', 'topspin', item='C-R-TBl-tB', order=2, every=1.0, speed=10.5)]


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
        self.assertEqual([(r['key'], ms[0]['item']) for r, ms in items], [('A-CP-b', 'A-CP-b'), ('A-t-B-f-n', 'A-t-B-f-n'), ('R-b-B-l-n', 'R-b-B-l-n')])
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
        self.assertEqual([(r['key'], ms[0]['kind'], need) for r, ms, need in machine.choices(PLAN, ROWS)],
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

    @staticmethod
    def drilled_file():
        # the newer layout: the game's list in an order of its own, a drill of the player's own holding one of the
        # dashboard's presets from before, one the dashboard made before, an empty one, and a saved shot
        v = machine.read(made_up_file())
        keys = list(v['shots']['data'])
        v['settingsVersion'] = '4'
        v['noDrillDrill'] = {'id': '__no_drill_mode__', 'name': 'ballMachine', 'order': '0', 'ballsPerShot': '1', 'stopMode': '0',
                             'stopValue': '0', 'speed': '1',
                             'shots': [{'shotKey': k, 'isActive': v['shots']['data'][k]['isActive']} for k in reversed(keys)]}
        v['userDrills'] = [{'id': 'usr_11111111', 'name': 'Mine', 'order': '0', 'ballsPerShot': '1', 'stopMode': '0', 'stopValue': '0',
                            'speed': '1', 'shots': [{'shotKey': 'MNOPQR', 'isActive': 'True'}, {'shotKey': 'GHIJKL', 'isActive': 'True'}]},
                           {'id': 'usr_22222222', 'name': '40.1 Slower ball topspin', 'order': '0', 'ballsPerShot': '1', 'stopMode': '0',
                            'stopValue': '0', 'speed': '1', 'shots': [{'shotKey': 'MNOPQR', 'isActive': 'True'}]},
                           {'id': 'usr_33333333', 'name': 'Empty', 'order': '0', 'ballsPerShot': '1', 'stopMode': '0', 'stopValue': '0',
                            'speed': '1', 'shots': []}]
        v['specialDrills'] = [{'id': 'sp_all', 'name': 'bm_special_allSavedShots', 'shots': [{'shotKey': 'ABCDEF', 'isActive': 'False'}]},
                              {'id': 'sp_last', 'name': 'bm_special_lastSavedShot', 'shots': [{'shotKey': 'ABCDEF', 'isActive': 'False'}]}]
        return machine.dump(v)

    def test_each_item_a_drill_of_its_own(self):
        import random
        text, info = machine.merge(self.drilled_file(), PLAN, ROWS, today='2026-12-01', rng=random.Random(1))
        new = machine.read(text)
        data = new['shots']['data']
        key = {p['DataName']: k for k, p in data.items()}
        drills = new['userDrills']
        # the player's drills stay (less the dashboard's old preset), the dashboard's old drill goes, a new one for each item
        self.assertEqual([d['id'] for d in drills[:2]], ['usr_11111111', 'usr_33333333'])
        self.assertEqual(drills[0]['shots'], [{'shotKey': 'GHIJKL', 'isActive': 'True'}])
        made = drills[2:]
        self.assertEqual([d['name'] for d in made], [a['name'] for a in info['added']])
        for d in made:
            self.assertRegex(d['id'], r'^usr_[0-9a-f]{8}$')
            self.assertEqual(list(d), ['id', 'name', 'order', 'ballsPerShot', 'stopMode', 'stopValue', 'speed', 'shots'])
            self.assertEqual({k: d[k] for k in machine.DRILL}, machine.DRILL)
            self.assertEqual(d['shots'], [{'shotKey': key[d['name']], 'isActive': 'True'}])
        self.assertEqual(len({d['id'] for d in drills}), len(drills))
        self.assertTrue(all(a['drill'] for a in info['added']))
        self.assertEqual(new['specialDrills'], machine.read(self.drilled_file())['specialDrills'])
        # a second put replaces the dashboard's drills with its own, each holding its new preset; the drill picked in the
        # game moves to the new drill of its item, or to the first new one when its item is not put again
        v = machine.read(text)
        v['selectedDrillId'] = made[1]['id']                                    # the item A-t-B-f-n
        v['userDrills'].append(dict(made[0], id='usr_44444444', name='Two of the plan',
                                    shots=[made[0]['shots'][0], made[1]['shots'][0]]))   # the player's own, of plan presets
        text2, info2 = machine.merge(machine.dump(v), PLAN, ROWS, ['A-CP-b', 'A-t-B-f-n'], today='2026-12-02', rng=random.Random(1))
        new2 = machine.read(text2)
        drills2, data2 = new2['userDrills'], new2['shots']['data']
        # the player's drill of the plan's old presets alone goes (no drill is left empty); one already empty stays
        self.assertEqual([d['name'] for d in drills2], ['Mine', 'Empty'] + [a['name'] for a in info2['added']])
        self.assertEqual(info2['emptied'], ['Two of the plan'])
        for d in drills2[2:]:
            self.assertEqual([data2[x['shotKey']]['DataName'] for x in d['shots']], [d['name']])
        self.assertEqual(new2['selectedDrillId'], drills2[3]['id'])
        v2 = machine.read(text2)
        v2['selectedDrillId'] = drills2[3]['id']
        new3 = machine.read(machine.merge(machine.dump(v2), PLAN, ROWS, ['A-t-M-s-n'], today='2026-12-03')[0])
        self.assertEqual(new3['selectedDrillId'], new3['userDrills'][-1]['id'])
        v2['selectedDrillId'] = 'builtin_forehand_warmup'                       # a drill of the game's own stays picked
        self.assertEqual(machine.read(machine.merge(machine.dump(v2), PLAN, ROWS, today='2026-12-03')[0])['selectedDrillId'],
                         'builtin_forehand_warmup')
        # an older file gets no drills
        self.assertFalse(any(a['drill'] for a in machine.merge(made_up_file(), PLAN, ROWS, today='2026-12-01')[1]['added']))

    def test_what_the_game_holds(self):
        v = machine.read(self.drilled_file())
        v['shots']['data']['STUVWX'] = dict(json.loads(json.dumps(machine.TEMPLATE)), DataName='Shot 1')
        v['noDrillDrill']['shots'].append({'shotKey': 'STUVWX', 'isActive': 'True'})
        v['userDrills'][0]['shots'].append({'shotKey': 'GONE00', 'isActive': 'True'})      # a preset no longer there
        g = machine.inventory(v)
        self.assertEqual((g['presets'], g['drillsKnown'], g['saved']), (4, True, 1))
        # in the game's own order and with the game's switches; the dashboard's preset named with its item (none: old)
        self.assertEqual(g['plan'], [{'key': 'MNOPQR', 'name': '40.1 Slower ball topspin', 'item': None, 'on': True, 'drill': True,
                                      'balls': 1}])
        self.assertEqual(g['groups'], [{'number': '12', 'presets': [{'key': 'GHIJKL', 'name': '12.2 Long push', 'on': False, 'saved': False},
                                                                    {'key': 'ABCDEF', 'name': '12.1 My serve', 'on': True, 'saved': True}]},
                                       {'number': '', 'presets': [{'key': 'STUVWX', 'name': 'Shot 1', 'on': True, 'saved': False}]}])
        # each drill with its own switches; the dashboard's drills are not the player's
        self.assertEqual(g['drills'], [{'id': 'usr_11111111', 'name': 'Mine',
                                        'presets': [{'key': 'MNOPQR', 'name': '40.1 Slower ball topspin', 'on': True},
                                                    {'key': 'GHIJKL', 'name': '12.2 Long push', 'on': True}]},
                                       {'id': 'usr_33333333', 'name': 'Empty', 'presets': []}])
        # an older file: the presets as stored, no drills
        old = machine.inventory(machine.read(made_up_file()))
        self.assertEqual((old['drillsKnown'], old['drills'], [[x['name'] for x in g['presets']] for g in old['groups']]),
                         (False, [], [['12.1 My serve', '12.2 Long push']]))

    def test_no_changes_leave_the_file_as_it_is(self):
        self.assertEqual(machine.edit(self.drilled_file(), []), (self.drilled_file(), []))

    def changed(self, steps, start=None):
        """The file after the changes and what else changed: the file before, less what the changes are meant to touch,
        compared with after, less the same."""
        import random
        before = start or self.drilled_file()
        text, changes = machine.edit(before, steps, rng=random.Random(3))
        return machine.read(before), machine.read(text), changes

    def test_remove(self):
        old, new, changes = self.changed([{'do': 'remove', 'key': 'GHIJKL'}])
        self.assertEqual(changes, ['Remove 12.2 Long push; 40.1 Slower ball topspin is yours now, in a drill of yours '
                                   '(adding from the plan leaves it)'])
        del old['shots']['data']['GHIJKL']
        for d in [old['noDrillDrill']] + old['userDrills']:
            d['shots'] = [x for x in d['shots'] if x['shotKey'] != 'GHIJKL']
        mark = old['shots']['data']['MNOPQR']             # left alone in "Mine", the player's drill: theirs now
        mark['Description'] = machine.KEPT + mark['Description'][len(machine.MARK):]
        self.assertEqual(new, old)                         # the preset, out of every list, and nothing else
        # the dashboard's preset takes its own drill with it (and the game's pick moves to a drill still there)
        v = machine.read(self.drilled_file())
        v['selectedDrillId'] = 'usr_22222222'
        old, new, _ = self.changed([{'do': 'remove', 'key': 'MNOPQR'}], machine.dump(v))
        self.assertEqual([d['id'] for d in new['userDrills']], ['usr_11111111', 'usr_33333333'])
        self.assertEqual(new['selectedDrillId'], 'usr_11111111')
        self.assertNotIn('MNOPQR', json.dumps(new))
        # a saved shot goes from the game's lists of saved shots too
        _, new, _ = self.changed([{'do': 'remove', 'key': 'ABCDEF'}])
        self.assertEqual([d['shots'] for d in new['specialDrills']], [[], []])
        # the other switches stay as they are, even where the plain list and the presets disagree
        v = machine.read(self.drilled_file())
        v['noDrillDrill']['shots'][-1]['isActive'] = 'False'          # ABCDEF: on in shots.data, off in the list
        old, new, _ = self.changed([{'do': 'remove', 'key': 'GHIJKL'}], machine.dump(v))
        self.assertEqual(new['noDrillDrill']['shots'], [x for x in old['noDrillDrill']['shots'] if x['shotKey'] != 'GHIJKL'])
        # removing a drill's only preset takes the drill too; the last preset of all stays
        _, new, changes = self.changed([{'do': 'add', 'id': 'usr_33333333', 'key': 'ABCDEF'}, {'do': 'remove', 'key': 'ABCDEF'}])
        self.assertEqual(changes[-1], 'Remove 12.1 My serve, and the drill "Empty" it was alone in')
        self.assertNotIn('usr_33333333', [d['id'] for d in new['userDrills']])
        with self.assertRaisesRegex(ValueError, 'at least one preset'):
            machine.edit(self.drilled_file(), [{'do': 'remove', 'key': k} for k in ('ABCDEF', 'GHIJKL', 'MNOPQR')])

    def test_break_up_a_drill(self):
        v = machine.read(self.drilled_file())
        v['selectedDrillId'] = 'usr_11111111'
        old, new, changes = self.changed([{'do': 'ungroup', 'id': 'usr_11111111'}], machine.dump(v))
        self.assertEqual(changes, ['Remove the drill "Mine" (its presets stay)'])
        self.assertEqual(new['shots'], old['shots'])
        self.assertEqual([d['id'] for d in new['userDrills']], ['usr_22222222', 'usr_33333333'])
        self.assertEqual(new['selectedDrillId'], 'usr_22222222')          # a drill the file holds
        # the last drill picked in the game: no drill to move the pick to, so it is refused
        v['userDrills'] = v['userDrills'][:1]
        with self.assertRaisesRegex(ValueError, 'pick another drill in the game first'):
            machine.edit(machine.dump(v), [{'do': 'ungroup', 'id': 'usr_11111111'}])

    def test_a_new_drill_and_the_plan_presets_in_it_become_yours(self):
        import random
        from elevendash import practice
        text, info = machine.merge(self.drilled_file(), PLAN, ROWS, ['A-CP-b', 'A-t-B-f-n'], today='2026-12-01', rng=random.Random(1))
        data = machine.read(text)['shots']['data']
        key = {p['DataName']: k for k, p in data.items()}
        plan_key = key[info['added'][0]['name']]
        v = machine.read(text)
        own = next(d['id'] for d in v['userDrills'] if [x['shotKey'] for x in d['shots']] == [plan_key])
        v['selectedDrillId'] = own                                          # the plan's drill picked in the game
        old, new, changes = self.changed([{'do': 'drill', 'name': ' Warm-up ', 'keys': [plan_key, 'ABCDEF']}], machine.dump(v))
        self.assertEqual(changes, ['New drill "Warm-up" with 2 presets (in place of the plan\'s own drill for it)'])
        made = new['userDrills'][-1]
        self.assertEqual((made['name'], made['shots']), ('Warm-up', [{'shotKey': plan_key, 'isActive': 'True'},
                                                                      {'shotKey': 'ABCDEF', 'isActive': 'True'}]))
        self.assertEqual({k: made[k] for k in machine.DRILL}, machine.DRILL)
        kept = new['shots']['data'][plan_key]
        self.assertTrue(kept['Description'].startswith(machine.KEPT))
        self.assertFalse(machine.ours(kept))
        self.assertEqual(practice.items_of({'description': kept['Description'], 'name': kept['DataName'], 'ours': False}),
                         ('A-CP-b',))                                       # its balls still count for its item
        old['shots']['data'][plan_key]['Description'] = kept['Description']
        self.assertEqual(new['shots'], old['shots'])
        self.assertEqual(new['userDrills'][:-1], [d for d in old['userDrills'] if d['id'] != own])   # the plan's drill for it goes
        self.assertEqual(new['selectedDrillId'], made['id'])                                      # the pick follows it
        # adding from the plan again: the kept preset and the new drill stay, the other plan preset and its drill are replaced
        again = machine.read(machine.merge(machine.dump(new), PLAN, ROWS, ['A-t-M-s-n'], today='2026-12-02')[0])
        self.assertIn(plan_key, again['shots']['data'])
        self.assertIn(made, again['userDrills'])
        self.assertNotIn(key[info['added'][1]['name']], again['shots']['data'])
        inv = machine.inventory(again)
        self.assertIn('Warm-up', [d['name'] for d in inv['drills']])
        self.assertEqual([p['item'] for p in inv['plan']], ['A-t-M-s-n'])

    def test_a_drill_of_yours_stays_yours(self):
        # "Mine" holds a plan preset and one of the player's: taking out or removing theirs leaves it looking like one
        # of the dashboard's, so the plan preset left is kept, and adding from the plan leaves the drill
        for step in ({'do': 'out', 'id': 'usr_11111111', 'key': 'GHIJKL'}, {'do': 'remove', 'key': 'GHIJKL'}):
            with self.subTest(step=step['do']):
                text, _ = machine.edit(self.drilled_file(), [step])
                self.assertIn('Mine', [d['name'] for d in machine.inventory(machine.read(text))['drills']])
                after = machine.read(machine.merge(text, PLAN, ROWS, ['A-CP-b'], today='2026-12-02')[0])
                self.assertIn('usr_11111111', [d['id'] for d in after['userDrills']])
                self.assertIn('MNOPQR', after['shots']['data'])
        with self.assertRaisesRegex(ValueError, 'last preset in the drill'):
            machine.edit(self.drilled_file(), [{'do': 'out', 'id': 'usr_22222222', 'key': 'MNOPQR'}])

    def test_a_drill_made_is_named_the_same_each_time(self):
        # the page shows the file as the changes would leave it, then sends the same changes: a later change names a
        # drill an earlier one made, by the id it had when shown
        first = [{'do': 'drill', 'name': 'Warm-up', 'keys': ['ABCDEF', 'GHIJKL']}]
        made = machine.read(machine.edit(self.drilled_file(), first)[0])['userDrills'][-1]['id']
        text, changes = machine.edit(self.drilled_file(), first + [{'do': 'switch', 'id': made, 'key': 'GHIJKL', 'on': False}])
        self.assertEqual(machine.read(text)['userDrills'][-1]['shots'][1], {'shotKey': 'GHIJKL', 'isActive': 'False'})
        self.assertEqual(machine.edit(self.drilled_file(), first), machine.edit(self.drilled_file(), first))
        # and on the file as Eleven saved it since (a preset renamed): the same id, so the later step still finds it
        v = machine.read(self.drilled_file())
        v['shots']['data']['GHIJKL']['DataName'] = '12.2 Long push, renamed'
        text, _ = machine.edit(machine.dump(v), first + [{'do': 'switch', 'id': made, 'key': 'GHIJKL', 'on': False}])
        self.assertEqual(machine.read(text)['userDrills'][-1]['id'], made)

    def test_add_take_out_and_switch(self):
        old, new, changes = self.changed([{'do': 'add', 'id': 'usr_33333333', 'key': 'ABCDEF'},
                                          {'do': 'add', 'id': 'usr_33333333', 'key': 'MNOPQR'},
                                          {'do': 'switch', 'id': 'usr_33333333', 'key': 'ABCDEF', 'on': False},
                                          {'do': 'out', 'id': 'usr_11111111', 'key': 'GHIJKL'}])
        self.assertEqual(changes, ['Put 12.1 My serve in the drill "Empty"',
                                   'Put 40.1 Slower ball topspin in the drill "Empty" (in place of the plan\'s own drill for it)',
                                   'Switch 12.1 My serve off in the drill "Empty"', 'Take 12.2 Long push out of the drill "Mine"'])
        drills = {d['id']: d['shots'] for d in new['userDrills']}
        self.assertNotIn('usr_22222222', drills)
        self.assertEqual(drills['usr_33333333'], [{'shotKey': 'ABCDEF', 'isActive': 'False'}, {'shotKey': 'MNOPQR', 'isActive': 'True'}])
        self.assertEqual(drills['usr_11111111'], [{'shotKey': 'MNOPQR', 'isActive': 'True'}])
        self.assertTrue(new['shots']['data']['MNOPQR']['Description'].startswith(machine.KEPT))
        self.assertEqual(new['noDrillDrill'], old['noDrillDrill'])
        # what cannot be done is refused, naming it
        for steps, said in (([{'do': 'add', 'id': 'usr_11111111', 'key': 'GHIJKL'}], 'already'),
                            ([{'do': 'out', 'id': 'usr_33333333', 'key': 'GHIJKL'}], 'is not in the drill'),
                            ([{'do': 'add', 'id': 'usr_99999999', 'key': 'GHIJKL'}], 'no longer in the ball machine file'),
                            ([{'do': 'remove', 'key': 'ZZZZZZ'}], 'no longer in the ball machine file'),
                            ([{'do': 'remove', 'key': 'GHIJKL'}, {'do': 'remove', 'key': 'GHIJKL'}], 'no longer'),
                            ([{'do': 'drill', 'name': '', 'keys': ['ABCDEF']}], 'name of 1 to'),
                            ([{'do': 'drill', 'name': 'x' * 41, 'keys': ['ABCDEF']}], 'name of 1 to'),
                            ([{'do': 'drill', 'name': 'Two', 'keys': ['ABCDEF', 'ABCDEF']}], 'each once'),
                            ([{'do': 'drill', 'name': 'None', 'keys': []}], 'Tick the presets'),
                            ([{'do': 'switch', 'id': 'usr_11111111', 'key': 'GHIJKL', 'on': 'yes'}], 'on \\(true or false\\)'),
                            ([{'do': 'add', 'id': 'usr_22222222', 'key': 'ABCDEF'}], 'one the training plan made'),
                            ([{'do': 'shuffle'}], 'unknown change'),
                            ({'do': 'remove'}, 'must be a list')):
            with self.subTest(steps=steps), self.assertRaisesRegex(ValueError, said):
                machine.edit(self.drilled_file(), steps)
        v = machine.read(self.drilled_file())
        v['userDrills'][0]['shots'].append({'shotKey': 'GONE00', 'isActive': 'True'})
        text, _ = machine.edit(machine.dump(v), [{'do': 'add', 'id': 'usr_11111111', 'key': 'ABCDEF'}])
        self.assertIn({'shotKey': 'ABCDEF', 'isActive': 'True'}, machine.read(text)['userDrills'][0]['shots'])
        with self.assertRaisesRegex(ValueError, 'has no drills'):
            machine.edit(made_up_file(), [{'do': 'drill', 'name': 'New', 'keys': ['ABCDEF']}])
        self.assertEqual(machine.read(machine.edit(made_up_file(), [{'do': 'remove', 'key': 'GHIJKL'}])[0])['shots']['data'].keys(),
                         {'ABCDEF', 'MNOPQR'})                                  # removing works in an older file

    def test_a_name_that_starts_with_a_number_sign_but_no_number_takes_no_number(self):
        # "①" and "²" count as digits to str.isdigit but not to int: a preset named so is a name, not a group number
        for name in ('①.1 Long push', '1².1 Long push'):
            steps = [{'do': 'rename', 'key': 'GHIJKL', 'name': name}, {'do': 'plan', 'items': ['A-CP-b']}]
            text, changes = machine.edit(self.drilled_file(), steps, plan=(PLAN, ROWS), today='2026-12-01')
            self.assertIn('as 13.1', changes[-1])                   # after 12.1, the player's other preset
            self.assertEqual(machine.read(text)['shots']['data']['GHIJKL']['DataName'], name)

    def test_the_plan_as_a_change(self):
        import json
        import random
        step = [{'do': 'plan', 'items': ['A-CP-b', 'A-t-B-f-n']}]
        text, changes = machine.edit(self.drilled_file(), step, plan=(PLAN, ROWS), today='2026-12-01')
        # what adding from the plan made, its keys and ids following from the steps up to it, and said in words
        self.assertEqual(text, machine.merge(self.drilled_file(), PLAN, ROWS, ['A-CP-b', 'A-t-B-f-n'], today='2026-12-01',
                                             rng=random.Random(json.dumps(step, sort_keys=True)))[0])
        self.assertEqual(changes, ["Add 2 presets from your training plan as 13.1 to 14.1, each a drill of its own, in place of the "
                                   "plan's earlier preset and its drill; it is taken out of your drill \"Mine\"; your own presets "
                                   'are switched off'])
        # so a later step can name a preset it made, on the file as Eleven saved it since too
        made = [k for k, p in machine.read(text)['shots']['data'].items() if machine.ours(p)]
        more = step + [{'do': 'remove', 'key': made[1]}]
        v = machine.read(self.drilled_file())
        v['shots']['data']['GHIJKL']['DataName'] = '12.2 Long push, renamed'
        for start in (self.drilled_file(), machine.dump(v)):
            text2, _ = machine.edit(start, more, plan=(PLAN, ROWS), today='2026-12-01')
            self.assertEqual([k for k, p in machine.read(text2)['shots']['data'].items() if machine.ours(p)], made[:1])
        # a drill made in the game of the plan's presets alone, picked there: it goes, and the pick moves to a drill left
        v = machine.read(text)
        v['userDrills'].append(dict(v['userDrills'][0], id='usr_44444444', name='Both',
                                    shots=[{'shotKey': k, 'isActive': 'True'} for k in made]))
        v['selectedDrillId'] = 'usr_44444444'
        again = [{'do': 'plan', 'items': ['A-CP-b']}]
        text3, changes = machine.edit(machine.dump(v), again, plan=(PLAN, ROWS), today='2026-12-01')
        self.assertEqual(changes, ["Add 1 preset from your training plan as 13.1, a drill of its own, in place of the plan's 2 "
                                   'earlier presets and their drills; your drill "Both" held only those, so it is removed too'])
        after = machine.read(text3)
        self.assertNotIn('usr_44444444', [d['id'] for d in after['userDrills']])
        self.assertIn(after['selectedDrillId'], [d['id'] for d in after['userDrills']])
        self.assertTrue(all(d['shots'] for d in after['userDrills'] if d['name'] != 'Empty'))
        self.assertEqual(machine.merge(machine.dump(v), PLAN, ROWS, ['A-CP-b'], today='2026-12-01',
                                       rng=random.Random(json.dumps(again, sort_keys=True)))[0], text3)   # the CLI's too
        for steps, plan, said in (([{'do': 'plan', 'items': ['A-CP-b']}], None, 'not at hand'),
                                  ([{'do': 'plan'}], (PLAN, ROWS), 'must be a list'),
                                  ([{'do': 'plan', 'items': []}], (PLAN, ROWS), 'at least one item'),
                                  ([{'do': 'plan', 'items': ['nope']}], (PLAN, ROWS), 'no ball machine settings')):
            with self.subTest(steps=steps), self.assertRaisesRegex(ValueError, said):
                machine.edit(self.drilled_file(), steps, plan=plan)

    def test_rename(self):
        old, new, changes = self.changed([{'do': 'rename', 'key': 'GHIJKL', 'name': ' 15.1 Short push '},
                                          {'do': 'rename', 'id': 'usr_11111111', 'name': 'Warm-up'}])
        self.assertEqual(changes, ['Rename 12.2 Long push to "15.1 Short push"', 'Rename the drill "Mine" to "Warm-up"'])
        old['shots']['data']['GHIJKL']['DataName'] = '15.1 Short push'          # the whole name, its number too
        old['userDrills'][0]['name'] = 'Warm-up'
        self.assertEqual(new, old)                                              # and nothing else changes
        # a plan preset renamed is yours, with the plan's drill for it, so adding from the plan leaves both
        _, new, changes = self.changed([{'do': 'rename', 'key': 'MNOPQR', 'name': '40.1 Topspin, slow'}])
        self.assertEqual(changes, ['Rename 40.1 Slower ball topspin to "40.1 Topspin, slow", and its drill (yours now: adding '
                                   'from the plan leaves it)'])
        self.assertFalse(machine.ours(new['shots']['data']['MNOPQR']))
        self.assertEqual(new['userDrills'][1]['name'], '40.1 Topspin, slow')
        after = machine.read(machine.merge(machine.dump(new), PLAN, ROWS, ['A-CP-b'], today='2026-12-02')[0])
        self.assertEqual(after['shots']['data']['MNOPQR']['DataName'], '40.1 Topspin, slow')
        self.assertIn('usr_22222222', [d['id'] for d in after['userDrills']])
        # renamed again: its drill, named as it is, follows
        _, new, changes = self.changed([{'do': 'rename', 'key': 'MNOPQR', 'name': '40.1 One'}, {'do': 'rename', 'key': 'MNOPQR', 'name': '2.1 Two'}])
        self.assertEqual(changes[1], 'Rename 40.1 One to "2.1 Two", and its drill')
        self.assertEqual(new['userDrills'][1]['name'], '2.1 Two')
        # a drill the plan made, renamed: yours too
        _, new, changes = self.changed([{'do': 'rename', 'id': 'usr_22222222', 'name': 'Slow topspin'}])
        self.assertEqual(changes, ['Rename the drill "40.1 Slower ball topspin" to "Slow topspin" (yours now: adding from the plan '
                                   'leaves it)'])
        self.assertFalse(machine.ours(new['shots']['data']['MNOPQR']))
        # up to 40 characters, the number among them
        self.changed([{'do': 'rename', 'key': 'GHIJKL', 'name': '12.2 ' + 'x' * 35}])
        for steps, said in (([{'do': 'rename', 'key': 'GHIJKL', 'name': '12.2 ' + 'x' * 36}], 'name of 1 to 40 characters'),
                            ([{'do': 'rename', 'id': 'usr_11111111', 'name': 'x' * 41}], 'name of 1 to 40 characters'),
                            ([{'do': 'rename', 'key': 'GHIJKL', 'name': '  '}], 'name of 1 to'),
                            ([{'do': 'rename', 'key': 'GHIJKL', 'name': 'a\tb'}], 'name of 1 to'),
                            ([{'do': 'rename', 'key': 'GHIJKL', 'name': '12.2 Long push'}], 'has that name already'),
                            ([{'do': 'rename', 'id': 'usr_11111111', 'name': 'Mine'}], 'has that name already'),
                            ([{'do': 'rename', 'key': 'GONE00', 'name': 'x'}], 'no longer in the ball machine file'),
                            ([{'do': 'rename', 'id': 'usr_99999999', 'name': 'x'}], 'That drill is no longer')):
            with self.subTest(steps=steps), self.assertRaisesRegex(ValueError, said):
                machine.edit(self.drilled_file(), steps)
        # its number can go too
        _, new, _ = self.changed([{'do': 'rename', 'key': 'GHIJKL', 'name': 'x' * 40}])
        self.assertEqual(new['shots']['data']['GHIJKL']['DataName'], 'x' * 40)

    def test_a_combo_is_two_presets_and_a_drill_that_plays_them_in_order(self):
        import random
        plan, rows = PLAN + [COMBO], ROWS + COMBO_ROWS
        self.assertEqual([(r['key'], [m['order'] for m in ms], need) for r, ms, need in machine.choices(plan, rows)][-1],
                         ('C-R-TBl-tB', [1, 2], False))      # after the plan's items, and put only when picked
        self.assertNotIn('C-R-TBl-tB', [r['key'] for r, _ in machine.plan_items(plan, rows)])
        text, info = machine.merge(self.drilled_file(), plan, rows, ['C-R-TBl-tB', 'A-CP-b'], today='2026-12-01',
                                   rng=random.Random(1))
        new = machine.read(text)
        data = new['shots']['data']
        self.assertEqual([(a['name'], a['item'], a['on']) for a in info['added']],
                         [('13.1 Light backspin chop/push', 'A-CP-b', True),
                          ('14.1 Serve heavy topspin BH long', 'C-R-TBl-tB', False), ('14.2 then topspin to BH', 'C-R-TBl-tB', False)])
        key = {p['DataName']: k for k, p in data.items()}
        combo = new['userDrills'][-1]
        self.assertEqual(combo['name'], '14 Combo serve BH then BH')
        self.assertEqual(combo['shots'], [{'shotKey': key['14.1 Serve heavy topspin BH long'], 'isActive': 'True'},
                                          {'shotKey': key['14.2 then topspin to BH'], 'isActive': 'True'}])
        first, second = (data[s['shotKey']] for s in combo['shots'])
        self.assertEqual([machine.item_in(p['Description']) for p in (first, second)], ['C-R-TBl-tB'] * 2)
        self.assertIn('(ball 2 of 2)', second['Description'])
        self.assertEqual(second['speedAndRate']['raw']['secondsPerLaunch'], '1')     # the wait before it: the AI's pace
        # the page's view: both presets the plan's, in a drill of two
        g = machine.inventory(new)
        self.assertEqual([(p['name'], p['drill'], p['balls']) for p in g['plan'] if p['item'] == 'C-R-TBl-tB'],
                         [('14.1 Serve heavy topspin BH long', True, 2), ('14.2 then topspin to BH', True, 2)])
        self.assertNotIn(combo['id'], [d['id'] for d in g['drills']])
        # adding from the plan again takes the combo and its drill out like any item's
        again = machine.read(machine.merge(text, plan, rows, ['A-CP-b'], today='2026-12-02')[0])
        self.assertFalse(any(machine.item_in(p['Description']) == 'C-R-TBl-tB' for p in again['shots']['data'].values()))
        self.assertNotIn(combo['id'], [d['id'] for d in again['userDrills']])
        # the plan step says how many drills
        _, words = machine.edit(self.drilled_file(), [{'do': 'plan', 'items': ['C-R-TBl-tB']}], plan=(plan, rows), today='2026-12-01')
        self.assertTrue(words[0].startswith("Add 2 presets from your training plan as 13.1 to 13.2, in 1 drill (a combo's balls in order)"),
                        words[0])

    def test_a_drill_of_yours_with_a_combos_balls_stays_yours(self):
        import random
        plan, rows = PLAN + [COMBO], ROWS + COMBO_ROWS
        v = machine.read(machine.merge(self.drilled_file(), plan, rows, ['C-R-TBl-tB'], today='2026-12-01', rng=random.Random(1))[0])
        one, two = (s['shotKey'] for s in v['userDrills'][-1]['shots'])
        v['userDrills'].append(dict(v['userDrills'][0], id='usr_77777777', name='Backwards',
                                    shots=[{'shotKey': two, 'isActive': 'True'}, {'shotKey': one, 'isActive': 'True'}]))
        self.assertIn('usr_77777777', [d['id'] for d in machine.inventory(v)['drills']])
        _, words = machine.edit(machine.dump(v), [{'do': 'plan', 'items': ['A-CP-b']}], plan=(plan, rows), today='2026-12-02')
        self.assertIn('your drill "Backwards" held only those, so it is removed too', words[0])
        # one ball taken out of it: the other, left alone in a drill of yours, is yours, and so the combo's drill is too
        after = machine.read(machine.edit(machine.dump(v), [{'do': 'out', 'id': 'usr_77777777', 'key': one}])[0])
        for d in after['userDrills']:
            mine = {machine.ours(after['shots']['data'][s['shotKey']]) for s in d['shots']}
            self.assertNotEqual(mine, {True, False}, d['name'])

    def test_a_file_without_drills_is_told_no_drill(self):
        _, words = machine.edit(made_up_file(), [{'do': 'plan', 'items': ['A-CP-b', 'A-t-B-f-n']}], plan=(PLAN, ROWS), today='2026-12-01')
        self.assertNotIn('drill', words[0])

    def test_a_combo_drill_changed_by_you_is_yours(self):
        import random
        plan, rows = PLAN + [COMBO], ROWS + COMBO_ROWS
        text, _ = machine.merge(self.drilled_file(), plan, rows, ['C-R-TBl-tB'], today='2026-12-01', rng=random.Random(1))
        v = machine.read(text)
        combo = v['userDrills'][-1]
        one, two = (s['shotKey'] for s in combo['shots'])
        # one ball of it put in a drill of yours: the combo's drill stays, and is yours, both its presets with it
        after = machine.read(machine.edit(text, [{'do': 'drill', 'name': 'Mine', 'keys': [one]}])[0])
        self.assertIn(combo['id'], [d['id'] for d in after['userDrills']])
        self.assertFalse(any(machine.ours(after['shots']['data'][k]) for k in (one, two)))
        self.assertIn(combo['id'], [d['id'] for d in machine.inventory(after)['drills']])
        # renamed: yours, both presets kept when adding from the plan again
        renamed, words = machine.edit(text, [{'do': 'rename', 'id': combo['id'], 'name': 'Serve then block'}])
        self.assertTrue(words[0].endswith(machine.YOURS))
        kept = machine.read(machine.merge(renamed, plan, rows, ['A-CP-b'], today='2026-12-02')[0])
        self.assertEqual([d['shots'] for d in kept['userDrills'] if d['id'] == combo['id']], [combo['shots']])
        # one of its presets renamed: the drill and its other preset are yours too, and the change says so
        text2, words = machine.edit(text, [{'do': 'rename', 'key': two, 'name': '13.2 Then block BH'}])
        renamed = machine.read(text2)
        self.assertFalse(any(machine.ours(renamed['shots']['data'][k]) for k in (one, two)))
        self.assertTrue(words[0].endswith('; 13.1 Serve heavy topspin BH long is yours now, in a drill of yours (adding from the plan leaves it)'),
                        words[0])
        # the plan's own combo drill takes no preset out
        with self.assertRaisesRegex(ValueError, 'one the training plan made'):
            machine.edit(text, [{'do': 'out', 'id': combo['id'], 'key': one}])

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
        from elevendash import workspace
        from fake_quest import FakeQuest
        self.tmp = tempfile.TemporaryDirectory()
        self.quest = FakeQuest({'logs/ALL-12.01.2026.4.59.08.PM.log': b'a log', machine.QUEST_DIR + '/' + machine.FILE: made_up_file().encode('utf-8'),
                                machine.QUEST_DIR + '/other-eleven.json': b'{}'})
        self.ws = workspace.init(os.path.join(self.tmp.name, 'ws'), self.quest.host)
        os.makedirs(self.ws.build, exist_ok=True)
        for name, rows in (('plan', PLAN), ('plan_machine', ROWS), ('plan_window', [{'level': 100}])):
            with open(os.path.join(self.ws.build, name + '.json'), 'w', encoding='utf-8') as f:
                json.dump({'rows': rows}, f)
        self.app = app.App(self.ws, open_browser=False)
        self.kept = os.path.join(self.ws.root, app.MACHINE_BACKUPS)

    def test_the_record_of_the_file_is_kept_while_another_request_reads_it(self):
        # on Windows a file open for reading cannot be replaced: a page reading the record (GET /api/machine) just as a
        # write kept the new one left it a write behind, and the next change was refused as if Eleven had saved meanwhile
        import threading
        self.app.machine_read()
        f = open(os.path.join(self.kept, app.MACHINE_SEEN), encoding='utf-8')
        threading.Timer(0.3, f.close).start()
        self.app._seen_keep(dict(self.app._machine_seen(whole=True), at='later'))
        self.assertEqual(self.app._machine_seen(whole=True)['at'], 'later')

    def test_a_build_made_before_2_1_is_rebuilt_before_its_plan_goes_on_the_ball_machine(self):
        # a 2.0 build has no plan_window, and its plan_machine held one row per spin kind of six fixed items, which adding
        # from the plan would take for a combo's balls
        os.remove(os.path.join(self.ws.build, 'plan_window.json'))
        self.app.machine_read()
        with self.assertRaisesRegex(ValueError, 'rebuild it first'):
            self.app.machine_edit([{'do': 'plan', 'items': ['A-CP-b']}])
        self.assertNotIn('PUT', self.quest.methods())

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
        self.assertEqual((v['undo'], v['game']), ('', None))
        with self.assertRaisesRegex(ValueError, 'no ball machine settings'):
            self.app.machine_put(['R-T-F-s-n'])
        self.assertNotIn('PUT', self.quest.methods())
        r = self.app.machine_put()
        self.assertEqual(len(r['added']), 3)
        # the page lists what the game's ball machine holds now: as written, until the Quest is read again
        game = self.app.machine_view()['game']
        self.assertEqual([(p['name'], p['on'], p['drill']) for p in game['plan']],
                         [('13.1 Light backspin chop/push', True, False), ('14.1 Fast topspin to backhand', False, False),
                          ('15.1 Serve light backspin BH long', False, False)])
        self.assertTrue(game['written'])
        self.assertEqual(game, r['game'])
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
        names = lambda: [p['name'] for p in self.app.machine_view()['game']['plan']]
        self.assertEqual(names(), [a['name'] for a in r2['added']])
        self.app.machine_undo()
        self.assertEqual(self.on_quest(), after)
        self.assertEqual(names(), [a['name'] for a in r['added']])     # the first put's, on the Quest again
        self.app.machine_undo()
        self.assertEqual(self.on_quest(), first)
        self.assertEqual((self.app.machine_view()['undo'], names()), ('', ['40.1 Slower ball topspin']))
        with self.assertRaises(ValueError):
            self.app.machine_undo()
        self.assertEqual(len(os.listdir(os.path.join(self.kept, 'put-back'))), 4)    # two put back, two replaced
        # reading the Quest lists it as read: no write, nothing kept
        puts = len([m for m in self.quest.methods() if m == 'PUT'])
        v = self.app.machine_read()
        self.assertEqual((v['game']['written'], [[x['name'] for x in g['presets']] for g in v['game']['groups']]), (False, [['12.1 My serve', '12.2 Long push']]))
        self.assertEqual(len([m for m in self.quest.methods() if m == 'PUT']), puts)
        self.assertEqual(v['game'], self.app.machine_view()['game'])

    def test_put_and_undo_with_drills(self):
        with self.quest.lock:
            self.quest.files[machine.QUEST_DIR + '/' + machine.FILE] = File.drilled_file().encode('utf-8')
        r = self.app.machine_put(['A-CP-b', 'A-t-B-f-n'])
        game = self.app.machine_view()['game']
        self.assertEqual([(p['name'], p['drill']) for p in game['plan']], [(a['name'], True) for a in r['added']])
        self.assertEqual([d['name'] for d in game['drills']], ['Mine', 'Empty'])
        self.assertTrue(game['written'])
        self.app.machine_undo()
        game = self.app.machine_view()['game']
        self.assertEqual((game['written'], [p['name'] for p in game['plan']]), (True, ['40.1 Slower ball topspin']))
        self.assertFalse(self.app.machine_read()['game']['written'])

    def test_your_changes_previewed_then_written(self):
        path = machine.QUEST_DIR + '/' + machine.FILE
        with self.quest.lock:
            self.quest.files[path] = File.drilled_file().encode('utf-8')
        steps = [{'do': 'drill', 'name': 'Warm-up', 'keys': ['ABCDEF', 'GHIJKL']}, {'do': 'remove', 'key': 'MNOPQR'}]
        with self.assertRaisesRegex(ValueError, 'Read the Quest first'):
            self.app.machine_edit(steps)
        self.app.machine_read()
        puts = lambda: [r for r in self.quest.requests if r[0] == 'PUT']
        # a preview: what the file would hold, the changes in words and the file they were made on; nothing sent or kept
        r = self.app.machine_edit(steps)
        self.assertEqual(r['changes'], ['New drill "Warm-up" with 2 presets', 'Remove 40.1 Slower ball topspin'])
        self.assertEqual([d['name'] for d in r['game']['drills']], ['Mine', 'Empty', 'Warm-up'])
        self.assertNotIn('file', r['game'])
        self.assertEqual((puts(), self.app._machine_kept()[1]), ([], []))
        # written: exactly the file shown, the earlier one kept for Put back
        before = self.on_quest()
        self.assertEqual(r['base'], hashlib.sha256(before).hexdigest())
        w = self.app.machine_edit(steps, r['base'], r['result'])
        self.assertFalse(w['same'])
        self.assertEqual(len(puts()), 1)
        self.assertEqual(self.on_quest(), machine.edit(before, steps)[0].encode('utf-8'))
        self.assertEqual(w['game']['drills'], r['game']['drills'])
        self.assertTrue(w['game']['written'])
        with open(w['backup'], 'rb') as f:
            self.assertEqual(f.read(), before)
        # more changes on the file as written; a second write in the same second keeps its own copy
        r2 = self.app.machine_edit([{'do': 'ungroup', 'id': w['game']['drills'][-1]['id']}])
        w2 = self.app.machine_edit([{'do': 'ungroup', 'id': w['game']['drills'][-1]['id']}], r2['base'], r2['result'])
        self.assertNotEqual(w2['backup'], w['backup'])
        self.assertEqual(len(self.app._machine_kept()[1]), 2)
        self.app.machine_undo()
        self.assertEqual(self.on_quest(), machine.edit(before, steps)[0].encode('utf-8'))
        # the game saved the file meanwhile: refused, nothing sent
        shown = self.app.machine_edit([{'do': 'remove', 'key': 'GHIJKL'}])
        with self.quest.lock:
            self.quest.files[path] = File.drilled_file().encode('utf-8')
        n = len(puts())
        with self.assertRaisesRegex(app.Stale, 'changed since it was read'):
            self.app.machine_edit([{'do': 'remove', 'key': 'GHIJKL'}], shown['base'], shown['result'])
        # read again (in another tab, say): the changes shown before are on a file no longer held, so still refused,
        # until they are shown again on the file read
        self.app.machine_read()
        with self.assertRaisesRegex(app.Stale, 'changed since it was read'):
            self.app.machine_edit([{'do': 'remove', 'key': 'GHIJKL'}], shown['base'], shown['result'])
        self.assertEqual(len(puts()), n)
        again = self.app.machine_edit([{'do': 'remove', 'key': 'GHIJKL'}])
        self.app.machine_edit([{'do': 'remove', 'key': 'GHIJKL'}], again['base'], again['result'])
        self.assertNotIn(b'GHIJKL', self.on_quest())

    def test_the_plan_added_with_your_changes(self):
        with self.quest.lock:
            self.quest.files[machine.QUEST_DIR + '/' + machine.FILE] = File.drilled_file().encode('utf-8')
        self.app.machine_read()
        before = self.on_quest()
        # the plan's presets added in the list of changes, renamed and grouped there before one write
        r = self.app.machine_edit([{'do': 'plan', 'items': ['A-CP-b', 'A-t-B-f-n']}])
        made = [p['key'] for p in r['game']['plan']]
        steps = [{'do': 'plan', 'items': ['A-CP-b', 'A-t-B-f-n']}, {'do': 'rename', 'key': made[0], 'name': '13.1 My chop'},
                 {'do': 'drill', 'name': 'Plan session', 'keys': made}]
        r = self.app.machine_edit(steps)
        self.assertEqual(r['changes'][1:], ['Rename 13.1 Light backspin chop/push to "13.1 My chop", and its drill (yours now: '
                                            'adding from the plan leaves it)',
                                            'New drill "Plan session" with 2 presets (in place of the plan\'s own drill for it)'])
        w = self.app.machine_edit(steps, r['base'], r['result'])
        self.assertEqual(hashlib.sha256(self.on_quest()).hexdigest(), r['result'])
        self.assertEqual(w['game']['drills'], r['game']['drills'])
        with open(w['backup'], 'rb') as f:
            self.assertEqual(f.read(), before)
        # a rebuild between showing the changes and writing them changes the plan: refused, nothing sent
        shown = self.app.machine_edit([{'do': 'plan', 'items': ['A-CP-b']}])
        rows = [dict(m, top=m.get('top', 0) + 1) if m['item'] == 'A-CP-b' else m for m in ROWS]
        with open(os.path.join(self.ws.build, 'plan_machine.json'), 'w', encoding='utf-8') as f:
            json.dump({'rows': [dict(m, speed=m.get('speed', 10.0) + 1) for m in rows]}, f)
        puts = len([m for m in self.quest.methods() if m == 'PUT'])
        with self.assertRaisesRegex(app.Stale, 'training plan changed'):
            self.app.machine_edit([{'do': 'plan', 'items': ['A-CP-b']}], shown['base'], shown['result'])
        self.assertEqual(len([m for m in self.quest.methods() if m == 'PUT']), puts)

    def test_a_record_without_the_file_is_not_read_yet(self):
        os.makedirs(self.kept, exist_ok=True)
        with open(os.path.join(self.kept, 'in-game.json'), 'w', encoding='utf-8') as f:
            json.dump({'plan': [], 'drills': [], 'groups': [{'number': '12', 'names': ['12.1 My serve'], 'on': 1}]}, f)
        self.assertIsNone(self.app.machine_view()['game'])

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
