"""facts.py, checks.py and trainer.py read names.py: the shot record shape, the spin kinds, the bands. Made-up records only."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'src'))
from elevendash import checks, facts, names, trainer  # noqa: E402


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
        self.assertIn('heavy topspin', facts.METRICS['serve']['label'])

    def test_return_against_spin(self):
        rows = [rec(role='R', n=2, spinIn=s) for s in 'BbtT']
        self.assertEqual(facts.tally(rows, 'return_vs_backspin_landed'), (2, 2))
        self.assertEqual(facts.tally(rows, 'return_vs_topspin_landed'), (2, 2))

    def test_unmeasured_hit_counts_as_hit(self):
        rows = [rec(role='R', n=2, side='B', shot='-'), rec(role='R', n=2, side='B', shot='X', ok=0, miss='x')]
        self.assertEqual(facts.tally(rows, 'bh'), (1, 1))


class Checks(unittest.TestCase):
    def pack(self, **n):
        groups = {names.KIND_NAME[k]: {'n': v} for k, v in n.items()}
        return {'investigations': {'I-x': {'breakdowns': {'spin_in': groups}}}}, {'investigation': 'I-x'}

    def test_spin_shares(self):
        pack, e = self.pack(T=20, t=40, b=30, B=10)
        # light backspin reaches the bat with about no spin: it counts for neither side
        self.assertEqual(checks.spin_shares(pack, e), (0.6, 0.1))
        self.assertAlmostEqual(checks.topspin_lean(pack, e), 0.5)

    def test_spin_groups(self):
        heavy, light = (checks.SPIN_GROUPS[names.KIND_NAME[k]] for k in 'Bb')
        self.assertTrue(heavy.search('too early against heavy backspin') and not light.search('against heavy backspin'))
        self.assertTrue(light.search('light backspin') and not heavy.search('light backspin'))
        self.assertTrue(heavy.search('backspin') and light.search('backspin'))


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
