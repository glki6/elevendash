"""facts.py, checks.py and trainer.py read names.py: the shot record shape, the spin kinds, the bands. Made-up records only."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'src'))
from elevendash import checks, facts, kinds, names, trainer  # noqa: E402


def rec(**k):
    r = {'n': 3, 'role': 'A', 'shot': 'D', 'ok': 1, 'miss': '', 'speed': 9.0, 'top': 10, 'win': 0, 'kind': 't',
         'inSpeed': 7.0, 'spinIn': 't', 'side': 'M', 'depth': 'l', 'paceIn': 's', 'curveIn': 'n', 'date': '2026-12-01',
         'match': '2026-12-01 10:00:00', 'level': 75, 'vs': 'AI', 'since': 160, 'pointWon': 1}
    r.update(k)
    return r


class Facts(unittest.TestCase):
    def test_fields(self):
        self.assertEqual(len(facts.SHOT_FIELDS), 26)
        self.assertEqual(facts.SHOT_FIELDS[-4:], ['kind', 'sd', 'inSd', 'sk'])
        self.assertIn('cls', facts.SHOT_FIELDS)

    def test_names(self):
        self.assertEqual(facts.SPIN_NAME, names.KIND_NAME)
        self.assertEqual(facts.SHOT_NAME['L'], 'loop')
        self.assertNotIn('F', facts.SHOT_NAME)
        self.assertEqual(facts.FAST, names.FAST)
        self.assertEqual(facts.TIME_MS, (100, 140, 180, 250))
        self.assertIn('middle', facts.DEPTH_NAME['h'])

    def test_bands(self):
        g = facts.GROUPS
        self.assertEqual(g['speed_band'](rec(speed=5.9)), 'under 6 m/s')
        self.assertEqual(g['speed_band'](rec(speed=10.0)), '10-12 m/s')
        self.assertEqual(g['in_speed_band'](rec(inSpeed=14.0)), '14 m/s or more')
        self.assertEqual(g['timing_band'](rec(since=140)), '140-180 ms after bounce')
        self.assertEqual(g['timing_band'](rec(since=None)), 'unknown')

    def test_cls_has_five_letters(self):
        rows = [rec(cls='TBlfB'), rec(cls='-M---')]
        cls = rows[0]['cls']
        self.assertEqual((cls + '-----')[:5], 'TBlfB')
        self.assertEqual(facts.select(rows, {'curve_in': None}), rows)

    def test_sidespin_groups(self):
        # light and heavy sidespin, the ball that came (in your view) and your own shot (as you see it)
        g = facts.GROUPS
        self.assertEqual(g['curve_in'](rec(curveIn='F')), 'heavy sidespin curving toward your forehand side')
        self.assertEqual(g['curve_in'](rec(curveIn='b')), 'light sidespin curving toward your backhand side')
        self.assertEqual(g['curve'](rec(sk='R')), 'heavy sidespin curving to your right')
        self.assertEqual(g['curve'](rec(sk=None)), 'unknown sidespin')
        rows = [rec(sk=k) for k in 'lLrRn-']
        self.assertEqual(len(facts.select(rows, {'curve': ['L', 'R']})), 2)

    def test_serve_metric_is_heavy_topspin(self):
        serves = [rec(role='S', shot='S', kind=k, top=t) for k, t in (('T', 25), ('t', 25), ('b', -5), ('-', 30))]
        self.assertEqual(facts.tally(serves, 'serve'), (1, 4))
        self.assertIn('heavy topspin', facts.LEGACY['serve']['label'])

    def test_return_against_spin(self):
        rows = [rec(role='R', n=2, spinIn=s) for s in 'BbtT']
        self.assertEqual(facts.tally(rows, 'return_vs_backspin_landed'), (2, 2))
        self.assertEqual(facts.tally(rows, 'return_vs_topspin_landed'), (2, 2))

    def test_unmeasured_hit_counts_as_hit(self):
        rows = [rec(role='R', n=2, side='B', shot='-'), rec(role='R', n=2, side='B', shot='X', ok=0, miss='x')]
        self.assertEqual(facts.tally(rows, 'bh'), (1, 1))


    def test_metrics_by_key(self):
        """A metric is one the brief offers, one of the plan's old six (judged, never offered), or the share landed of the
        balls of the kind a key names; a target may write it with its M- id, which only a leading M- is cut from."""
        self.assertEqual(facts.metric_id('M-fh'), 'fh')
        self.assertEqual(facts.metric_id('[M-A-t-M-s-fF]'), 'A-t-M-s-fF')
        self.assertEqual(facts.metric_id(' A-t-M-s-fF '), 'A-t-M-s-fF')
        self.assertEqual(facts.metric_id(None), '')
        self.assertIs(facts.metric('rally_landed'), facts.METRICS['rally_landed'])
        for old in ('fh', 'easy', 'steady', 'fast', 'bh', 'serve'):
            self.assertIs(facts.metric(old), facts.LEGACY[old])
            self.assertNotIn(old, facts.METRICS)            # offered to nobody
        spec = facts.metric('M-A-t-M-s-fF')
        self.assertEqual((spec['filter'], spec['value']), ({'kind': ('A', '', 't', 'M', '', 's', 'fF')}, 'landed'))
        self.assertIsNone(facts.metric('nonsense'))
        self.assertIsNone(facts.metric('A-CP-t'))
        with self.assertRaises(KeyError):
            facts.tally([], 'nonsense')

    def test_the_share_landed_of_a_kind_counts_every_ball_of_it(self):
        """A try is a ball hit or not reached; only the balls of that kind, from the moment the window starts, at the level."""
        rows = [rec(role='R', n=2, cls='tBlsF', ok=1), rec(role='R', n=2, cls='tBlsF', ok=0, miss='n'),
                rec(role='R', n=2, cls='tBlsF', ok=0, miss='x', shot='X'),
                rec(role='R', n=2, cls='tBlsn'),                                           # another kind: no sidespin
                rec(role='R', n=2, cls='tBlsF', match='2026-11-30 10:00:00'),                # before the window
                rec(role='R', n=2, cls='tBlsF', level=50)]                                  # another level
        key = 'R-t-B-l-fF'
        self.assertEqual(kinds.kind(rows[0]), kinds.parse(key))
        self.assertEqual(facts.tally(rows, key, level=75, first='2026-12-01 10:00:00'), (1, 3))
        self.assertEqual(facts.measure(rows, key, level=75, first='2026-12-01 10:00:00'), (33.3, 3))
        self.assertEqual(facts.measure(rows, key, level=75, first='2026-12-01 10:00:01'), (None, 0))
        self.assertEqual(facts.tally(rows, key, level=75), (2, 4))


class Checks(unittest.TestCase):
    def test_spin_shares(self):
        """An item's balls are one kind, so one spin: topspin and heavy topspin count for topspin, heavy backspin for
        backspin in a rally, and light backspin (the bounce turns it to about no spin) for neither. The return of a heavy
        backspin serve reaches the bat as light topspin, so it counts for neither too."""
        for key, shares in (('A-t-B-s-n', (1.0, 0.0)), ('R-T-F-l-n', (1.0, 0.0)), ('A-CP-B', (0.0, 1.0)),
                            ('A-B-B-s-n', (0.0, 1.0)), ('A-CP-b', (0.0, 0.0)), ('R-b-B-s-n', (0.0, 0.0)),
                            ('R-B-M-l-n', (0.0, 0.0)), ('R-T-M-l-n', (1.0, 0.0)), ('R-B-M-h-bB', (0.0, 0.0))):
            self.assertEqual(checks.spin_shares({'key': key}), shares, key)
        self.assertEqual([checks.topspin_lean({'key': k}) for k in ('A-t-B-s-n', 'A-CP-B', 'A-CP-b')], [1.0, -1.0, 0.0])
        self.assertIsNone(checks.spin_shares({'key': 'steady'}))        # a plan entry from before the items were kinds of ball
        self.assertIsNone(checks.topspin_lean({}))


class Trainer(unittest.TestCase):
    def test_pace_and_side(self):
        self.assertEqual((trainer.PACE, trainer.HARD), (names.FAST, names.HARD))
        w = names.WIDTH_THIRD
        self.assertEqual(trainer._side(0.0, 'A', 'right'), 'mid')
        self.assertEqual(trainer._side(w, 'A', 'right'), 'mid')
        self.assertEqual(trainer._side(w + 0.01, 'A', 'right'), 'fh')
        self.assertEqual(trainer._side(-w - 0.01, 'A', 'right'), 'bh')
        self.assertEqual(trainer._side(w + 0.01, 'B', 'right'), 'bh')


if __name__ == '__main__':
    unittest.main()
