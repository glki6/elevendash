"""The training plan as the builder writes it, on the generated demo logs: the made-up player's own plan, with the weaknesses
sample.py plants in it; a plan of no item (the finder given a bar no kind of ball clears); and (with the finder's thresholds
lowered) one whose plan has the most items it can have. Every number is checked against the records the build itself holds."""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'src'))
from elevendash import cli, drills, facts, kinds, machine, names, practice, sample, trainplan  # noqa: E402

PLAN_SETS = ('plan_window', 'plan', 'plan_small', 'plan_lately', 'plan_trend', 'plan_progress', 'plan_history', 'plan_machine', 'plan_combos')


class Built(unittest.TestCase):
    patches = {}            # the finder's thresholds for the build

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.ws = os.path.join(cls.tmp.name, 'demo')
        if cls.patches:
            patch = mock.patch.multiple(kinds, **cls.patches)
            patch.start()
            cls.addClassCleanup(patch.stop)
        with contextlib.redirect_stdout(io.StringIO()):
            cli.main(['demo', cls.ws])

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    @property
    def build(self):
        return os.path.join(self.ws, 'build')

    def rows(self, name):
        with open(os.path.join(self.build, name + '.json'), encoding='utf-8') as f:
            return json.load(f)['rows']

    def records(self):
        """The player's shots against the AI as the finder reads them (builddata's records: speeds in 0.1 m/s, miss a string)."""
        out = []
        for r in facts.shots(self.build):
            if r.get('vs') == 'AI':
                out.append(dict(r, miss=r.get('miss') or '', inSpeed=None if r.get('inSpeed') is None else round(r['inSpeed'] * 10)))
        return out


class Planted(Built):
    """The demo player has the weaknesses sample.WEAKNESSES plants: one kind of ball each, so the demo shows every state."""

    def test_the_planted_kinds_are_the_items_with_their_states(self):
        got = {r['key']: r['status'] for r in self.rows('plan')}
        # a slow topspin ball to the backhand side curving toward it; the return of a long topspin serve to the backhand
        # side curving toward the forehand side; both still to work on. A slow topspin ball to the middle curving toward the
        # forehand side was fixed in the latest sessions: reached.
        self.assertEqual(got, {'A-t-B-s-bB': 'working', 'R-t-B-l-fF': 'working', 'A-t-M-s-fF': 'reached'})
        self.assertEqual(len(sample.WEAKNESSES), len(got))

    def test_the_recent_window_is_a_part_of_the_level_and_the_working_items_have_presets(self):
        (w,) = self.rows('plan_window')
        self.assertLess(w['recentSessions'], len([s for s in sample.SESSIONS if s[0] == w['level']]))
        presets = {r['item'] for r in self.rows('plan_machine')}
        self.assertLessEqual({r['key'] for r in self.rows('plan') if r['status'] == 'working'}, presets)
        self.assertTrue(all(r['balls'] >= machine.MIN_BALLS for r in self.rows('plan_machine')))

    def test_the_history_shows_the_fix(self):
        states = {r['key']: r['states'] for r in self.rows('plan_progress')}
        self.assertTrue(states['A-t-M-s-fF'].startswith('1') and states['A-t-M-s-fF'].endswith('0'))
        self.assertTrue(all(s.endswith('1') for k, s in states.items() if k != 'A-t-M-s-fF'))

    def test_the_demo_player_has_no_kind_worse_lately_and_the_window_says_so(self):
        # the planted weaknesses are either on the plan (clear over every match) or fixed
        self.assertEqual((self.rows('plan_lately'), self.rows('plan_lately_h'), self.rows('plan_window')[0]['lately']), ([], [], 0))

    def test_the_online_side_has_an_item_too(self):
        self.assertTrue(self.rows('plan_h'))


class WorseLately(Built):
    """The rows of plan_lately, with the plan's own recent standings given in place of Level.lately (a made-up player's
    sessions rarely give one: trainplan's tests build such a player and name it)."""

    @classmethod
    def setUpClass(cls):
        def two(level):
            found = level.at(len(level.sessions) - 1)[0].values()
            return sorted((s for s in found if s.scope == 'recent'), key=lambda s: (-s.gain, s.key))[:2]
        patch = mock.patch.object(trainplan.Level, 'lately', two)
        patch.start()
        cls.addClassCleanup(patch.stop)
        super().setUpClass()

    def test_a_row_is_a_kind_with_its_shares_and_worth_and_the_window_counts_them(self):
        rows, (w,) = self.rows('plan_lately'), self.rows('plan_window')
        plan = {r['key']: r for r in self.rows('plan')}
        self.assertEqual(len(rows), 2)
        self.assertEqual(w['lately'], len(rows))
        self.assertEqual([r['rank'] for r in rows], [1, 2])
        for r in rows:
            self.assertLessEqual({'gain', 'key', 'rank', 'rate', 'short', 'title', 'usual'}, set(r))
            self.assertTrue(r['short'] and r['title'])
            self.assertEqual(r['gain'], plan[r['key']]['gain'])         # the same Standing, so the same worth
            self.assertGreater(r['rate'], r['usual'])
        self.assertGreaterEqual(rows[0]['gain'], rows[1]['gain'])
        self.assertEqual(self.rows('plan_window_h')[0]['lately'], len(self.rows('plan_lately_h')))      # the online side counts its own


class NoItems(Built):
    """With the finder given a bar no kind of ball clears the plan has no item, and says why."""
    patches = {'Z_MIN': 1e9, 'COMBO_Z': 1e9}

    def test_the_plan_is_empty_and_well_formed(self):
        for name in PLAN_SETS[1:]:
            self.assertEqual(self.rows(name), [], name)
            with open(os.path.join(self.build, name + '.json'), encoding='utf-8') as f:
                self.assertEqual(sorted(json.load(f)), ['meta', 'rows'])
        (w,) = self.rows('plan_window')
        self.assertEqual((w['level'], w['items'], w['kindsClear'], w['totalGain']), (100, 0, 0, 0))
        self.assertGreater(w['kindsRated'], 0)            # kinds were compared: none stood out
        self.assertEqual(w['levelMatches'], sum(1 for m in self.rows('matches') if m['vs'] == 'AI' and m['level'] == 100))
        self.assertTrue(w['recentFrom'] <= w['recentTo'] and w['recentPoints'] > 0)
        self.assertEqual(w['recentSince'][:10], w['recentFrom'])

    def test_the_online_side_has_its_window_too(self):
        (w,) = self.rows('plan_window_h')
        self.assertEqual(w['level'], 999)
        self.assertEqual(w['items'], len(self.rows('plan_h')))

    def test_the_shot_list_reads_the_same_window(self):
        (w,) = self.rows('plan_window')
        recent = [g for g in self.rows('shot_groups') if g['scope'] == 'recent']
        self.assertTrue(recent)
        self.assertEqual({g['from'] for g in recent}, {w['recentFrom']})
        self.assertEqual({g['matches'] for g in recent}, {w['recentMatches']})


class WithItems(Built):
    patches = {'LEAST': 15, 'BAND_MIN': 5, 'Z_MIN': 0.5, 'GAP_MIN': 0.0}

    def test_items_are_kinds_of_ball_ranked_by_cost(self):
        plan, small = self.rows('plan'), self.rows('plan_small')
        (w,) = self.rows('plan_window')
        # every clear kind is an item, up to six, or worth too little (under MIN_GAIN over every match) and named apart
        self.assertEqual(len(plan), min(trainplan.MAX_ITEMS, w['kindsClear'] - len(small)))
        self.assertTrue(small and all(r['gain'] <= trainplan.MIN_GAIN for r in small))
        self.assertEqual(([r['rank'] for r in small], w['small'], w['minGain']), (list(range(1, len(small) + 1)), len(small), trainplan.MIN_GAIN))
        self.assertFalse({r['key'] for r in plan} & {r['key'] for r in small})
        self.assertEqual([r['rank'] for r in plan], list(range(1, len(plan) + 1)))
        order = [(r['status'] == 'reached', -r['gain']) for r in plan]
        self.assertEqual(order, sorted(order))                          # the ones still to work on first, each worth most first
        self.assertEqual(len({r['key'] for r in plan}), len(plan))
        # the top line adds up the items still to work on (one already working shows no worth of its own)
        working = [r for r in plan if r['status'] == 'working']
        self.assertEqual((w['items'], w['totalGain']), (len(plan), round(sum(r['gain'] for r in working), 1)))
        self.assertAlmostEqual(w['beyond'], sum(max(r['extra'], 0) for r in working), delta=0.06)
        # each point lost in the recent window once, at the ball it ended on
        parts = sum(w[f] for f in ('lostServe', 'lostReturns', 'lostSlow', 'lostFast', 'lostChops', 'lostOther'))
        self.assertAlmostEqual(parts, w['lostPerMatch'], delta=0.35)
        self.assertAlmostEqual(w['lostPerMatch'], w['recentPerMatch'] * (1 - w['recentRate'] / 100), delta=0.11)
        # short of even on the same matches: half their points a match, less the ones won (the header's two cells agree)
        self.assertAlmostEqual(w['shortBy'], max(0.0, w['recentPerMatch'] * (0.5 - w['recentRate'] / 100)), delta=0.11)
        self.assertNotIn('pointsPerMatch', w)
        self.assertTrue(all(r['short'] for r in small))
        self.assertGreaterEqual(w['kindsClear'], len(plan))
        self.assertEqual(w['trendTries'], trainplan.TREND_TRIES)     # the page's note on an item with no chart names it
        for r in plan:
            k = (r['role'], r['came'], r['spin'], r['side'], r['depth'], r['pace'], r['curve'])
            self.assertEqual(kinds.key(k), r['key'])
            self.assertEqual(r['short'], drills.short(k))
            self.assertIsNotNone(r['target'], r['key'])
            self.assertIn(r['status'], ('working', 'reached'))
            self.assertGreaterEqual(r['gain'], 0)
            self.assertLessEqual(r['gain'], max(r['extra'], 0) + 0.01)     # a landed ball does not always win its point
            self.assertLessEqual(r['ends'], r['balls'])
            self.assertTrue(r['title'] and r['title_zh'] and r['why'] and r['drill'] and r['metric'])
            self.assertIn('you miss or do not reach', r['why'])
            self.assertEqual(r['drill'].split(' Train this')[0], drills.words(lambda s: s)[drills.family(k).id])

    def test_every_number_comes_from_the_same_tries(self):
        # now, its tries, and the balls the ball machine preset is made from are the item's balls in the recent window
        (w,) = self.rows('plan_window')
        recent = [r for r in self.records() if r['level'] == w['level'] and r['match'] >= w['recentSince']]
        for r in self.rows('plan'):
            mine = [x for x in recent if kinds.kind(x) is not None and kinds.key(kinds.kind(x)) == r['key']]
            self.assertEqual(len(mine), r['nowTries'], r['key'])
            self.assertEqual(round(100 * sum(x['ok'] for x in mine) / len(mine), 1), r['now'], r['key'])
        sessions = {s['key']: s for s in self.rows('sessions')}
        recent_keys = {m['key'] for m in self.rows('matches') if m['vs'] == 'AI' and m['level'] == w['level'] and m['key'] >= w['recentSince']}
        self.assertEqual(len(recent_keys), w['recentMatches'])
        self.assertTrue(sessions)

    def test_a_preset_is_made_from_the_balls_the_item_faced(self):
        plan = {r['key']: r for r in self.rows('plan')}
        mach = [m for m in self.rows('plan_machine') if not m['item'].startswith(machine.COMBO)]
        self.assertTrue(mach)
        for m in mach:
            r = plan[m['item']]
            self.assertEqual(m['key'], m['item'])
            self.assertEqual((m['order'], m['itemBalls']), (0, r['nowTries']))
            self.assertGreaterEqual(m['balls'], machine.MIN_BALLS)
            self.assertLessEqual(m['balls'], m['itemBalls'])
            self.assertEqual(m['share'], round(100 * m['balls'] / m['itemBalls'], 1))
            self.assertIn('Train this picks it for the ball machine.', r['drill'])
            self.assertEqual(m['kind'], names.KIND_NAME[r['spin']])
        # an item with too few balls has no preset, and its drill does not promise one
        for r in plan.values():
            if r['key'] not in {m['item'] for m in mach}:
                self.assertNotIn('Train this', r['drill'])
        # the preset turns back into the machine file with the item named in its Description
        text, info = machine.merge(_empty_file(), list(plan.values()), mach, today='2026-12-01')
        added = [p for p in machine.read(text)['shots']['data'].values() if machine.ours(p)]
        self.assertEqual([practice.items_of(practice._flat(p))[0] for p in added], info['items'])
        self.assertEqual({p['DataName'].split(' ', 1)[1] for p in added}, {plan[k]['short'] for k in info['items']})

    def test_a_combo_is_two_balls_of_the_ais_that_lose_you_points(self):
        combos, mach = self.rows('plan_combos'), self.rows('plan_machine')
        self.assertTrue(combos)
        self.assertEqual([c['rank'] for c in combos], list(range(1, len(combos) + 1)))
        self.assertEqual([c['costs'] for c in combos], sorted((c['costs'] for c in combos), reverse=True))
        for c in combos:
            self.assertRegex(c['key'], r'^C-(R-[BbtT][BMF][shl]|S-[BbtT][BMF])-[BbtT][BMF]$')
            self.assertEqual(machine.item_in(f"{machine.MARK}, training plan [{c['key']}]: x"), c['key'])
            self.assertGreaterEqual(c['points'], kinds.COMBO_MIN)
            self.assertLessEqual(c['z'], -kinds.COMBO_Z)
            self.assertLess(c['rate'], c['restRate'])
            self.assertGreater(c['costs'], 0)
            self.assertTrue(c['title'] and c['short1'] and c['short2'])
            self.assertLessEqual(len('99 ' + c['short']), 28)      # the drill's name: Eleven was seen to keep 28 characters
            one, two = sorted((m for m in mach if m['item'] == c['key']), key=lambda m: m['order'])
            self.assertEqual((one['order'], two['order'], one['key'], two['key']), (1, 2, c['key'] + '.1', c['key'] + '.2'))
            self.assertEqual(one['itemBalls'], c['points'])
            self.assertLess(two['every'], one['every'])         # the second ball comes at the AI's pace, then a rest
            self.assertEqual(two['kind'], names.KIND_NAME[c['key'].split('-')[3][0]])
        # on the ball machine: two presets named by the combo's short1 and short2, both naming it, and its drill plays them in order
        c = combos[0]
        text, info = machine.merge(_empty_file(), [c], mach, [c['key']], today='2026-12-01')
        self.assertEqual([a['name'].split(' ', 1)[1] for a in info['added']], [c['short1'], c['short2']])
        added = [p for p in machine.read(text)['shots']['data'].values() if machine.ours(p)]
        self.assertEqual([practice.items_of(practice._flat(p)) for p in added], [(c['key'],)] * 2)

    def test_history_is_per_item_and_ends_at_the_plan(self):
        plan = {r['key']: r for r in self.rows('plan')}
        n_sessions = sum(1 for s in self.rows('sessions') if s['level'] == 100)
        prog, hist, trend = self.rows('plan_progress'), self.rows('plan_history'), self.rows('plan_trend')
        self.assertEqual(sorted(g['key'] for g in prog), sorted(plan))
        for g in prog:
            r = plan[g['key']]
            mine = sorted((h for h in hist if h['item'] == g['key']), key=lambda h: h['session'])
            self.assertEqual(len(mine), n_sessions)
            self.assertEqual([h['key'] for h in mine], [f"{g['key']}|{h['session']}" for h in mine])
            self.assertEqual(''.join(h['state'] for h in mine), g['states'])
            self.assertEqual(g['state'], {'reached': '0', 'working': '1'}[r['status']])
            self.assertEqual(mine[-1]['gain'], r['gain'])
        self.assertEqual(len({h['key'] for h in hist}), len(hist))
        for t in trend:
            self.assertEqual(t['key'], f"{t['item']}|{t['session']}")
            self.assertIn(t['item'], plan)
            self.assertGreaterEqual(t['tries'], trainplan.TREND_TRIES)
            self.assertIn(t['recent'], (0, 1))

    def test_no_dataset_holds_a_level_for_an_item(self):
        # the plan's level is in plan_window alone
        for name in ('plan', 'plan_machine', 'plan_progress', 'plan_history', 'plan_trend'):
            for row in self.rows(name):
                self.assertNotIn('level', row, name)
                self.assertNotIn('recentFrom', row, name)


def _empty_file():
    shots = {}
    v = {'settingsVersion': '3', 'ballCount': '0', 'timeScale': '1', 'shuffle': 'False',
         'shots': {'LastModified': '1/1/0001 12:00:00 AM', 'Dirty': 'False', 'Deleted': 'False', 'data': shots},
         'showSidePanel': 'True'}
    return machine.dump(v)


if __name__ == '__main__':
    unittest.main()
