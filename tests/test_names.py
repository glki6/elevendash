"""The names of balls and shots (names.py): one rule for every hitter, against the AI and online, on made-up balls."""
import json
import math
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'src'))
from elevendash import names  # noqa: E402

DEG = 360       # the log's rotation rate is in degrees a second: r/s * 360


def rr(x, y, z):
    return (x * DEG, y * DEG, z * DEG)


class Spin(unittest.TestCase):
    def test_parts(self):
        top, side, screw = names.spin_parts((0, 0, 10), rr(30, 0, 0))
        self.assertAlmostEqual(top, 30)
        self.assertAlmostEqual(side, 0)
        self.assertAlmostEqual(screw, 0)
        top, side, screw = names.spin_parts((0, 0, 10), rr(0, 0, 25))          # about the path: corkscrew only
        self.assertAlmostEqual((top, side), (0, 0))
        self.assertAlmostEqual(screw, 25)
        self.assertIsNone(names.spin_parts((0, 0, 0), rr(30, 0, 0)))
        self.assertIsNone(names.spin_parts(None, rr(30, 0, 0)))

    def test_either_end_of_the_table(self):
        # the same ball hit from the other end: every vector turned half a turn about the vertical, the same parts
        vel, w = (1.5, 0.8, 9.0), rr(28, -7, 5)
        turned = lambda v: (-v[0], v[1], -v[2])
        a, b = names.spin_parts(vel, w), names.spin_parts(turned(vel), turned(w))
        for x, y in zip(a, b):
            self.assertAlmostEqual(x, y)

    def test_mirror_image_flips_only_the_side(self):
        # a mirror image (a left-hander's ball against a right-hander's): the side part changes sign, top stays
        vel, w = (1.5, 0.8, 9.0), rr(28, -7, 5)
        mv = (-vel[0], vel[1], vel[2])
        mw = (w[0], -w[1], -w[2])               # rotation is a pseudovector: mirrored, then reversed
        a, b = names.spin_parts(vel, w), names.spin_parts(mv, mw)
        self.assertAlmostEqual(a[0], b[0])
        self.assertAlmostEqual(a[1], -b[1])

    def test_kind_goes_by_spin_for_the_speed(self):
        k = lambda speed, top: names.spin_kind(names.ratio((0, 0, speed), top))
        self.assertEqual(k(10, 60), 'T')
        self.assertEqual(k(10, 30), 't')
        self.assertEqual(k(10, -10), 'b')
        self.assertEqual(k(10, -20), 'B')
        self.assertEqual(k(5, 30), 'T')         # the same 30 r/s is heavy on a slow ball
        self.assertEqual(k(15, 30), 't')        # and not on a fast one
        self.assertEqual(names.spin_kind(names.HEAVY_BACK), 'b')
        self.assertEqual(names.spin_kind(0), 't')
        self.assertEqual(names.spin_kind(names.ROLLING), 'T')
        self.assertIsNone(names.spin_kind(None))

    def test_sidespin(self):
        # by how far it bends the ball over the table's length: none under a ball's width, light to half a bat's, heavy
        L2 = (2 * names.TABLE_L) ** 2
        self.assertAlmostEqual(names.BEND_K * names.SIDE_LIGHT * L2, names.BALL_D)
        self.assertAlmostEqual(names.BEND_K * names.SIDE_HEAVY * L2, names.HALF_BAT)
        self.assertEqual([names.curve(b) for b in (0.0, 0.039, 0.041, 0.074, 0.076, -0.05, -0.2)], [0, 0, 1, 1, 2, -1, -2])
        self.assertIsNone(names.curve(None))
        # the bend goes with the sidespin for the speed: the same spin bends a slow ball more, the same ratio the same
        self.assertAlmostEqual(names.bend((0, 0, 5), 10), 2 * names.bend((0, 0, 10), 10))
        self.assertAlmostEqual(names.bend((0, 0, 5), 10), names.bend((0, 0, 10), 20))
        self.assertIsNone(names.bend(None, 10))

    def test_sidespin_apart_from_topspin(self):
        # a loop with topspin and some sidespin: heavy topspin and heavy sidespin both, whatever the topspin (the axis
        # leans only 18 degrees off pure topspin, which the old rule called no sidespin)
        h = names.describe(hit(), {'vel': (0, 0, 10), 'rr': rr(60, -20, 0)})       # toward +z: +side is -y rotation
        self.assertEqual(h['kind'], 'T')
        self.assertAlmostEqual(h['sd'], 20)
        self.assertEqual(h['curve'], 2)
        h = names.describe(hit(), {'vel': (0, 0, 10), 'rr': rr(60, 7, 0)})
        self.assertEqual(h['curve'], -1)                # 7 r/s at 10 m/s bends it about 5 cm: light, to the right
        h = names.describe(hit(), {'vel': (0, 0, 10), 'rr': rr(0, 0, 40)})
        self.assertEqual(h['curve'], 0)                 # corkscrew does not bend the flight


class Strokes(unittest.TestCase):
    def test_stroke(self):
        self.assertEqual(names.stroke('B', 1.0), 'Push')
        self.assertEqual(names.stroke('b', -1.2), 'Push')
        self.assertEqual(names.stroke('b', 1.5), 'Chop')
        self.assertEqual(names.stroke('B', -2.0), 'Chop')
        self.assertEqual(names.stroke('T', 2.0), 'Loop')
        self.assertEqual(names.stroke('t', 0.5), 'Drive')
        self.assertIsNone(names.stroke(None, 1.0))


class Table(unittest.TestCase):
    def test_thirds(self):
        self.assertAlmostEqual(names.WIDTH_THIRD, 0.2542, places=4)
        self.assertEqual(names.side_of(0.25), 'middle')
        self.assertEqual(names.side_of(0.26), 'right')
        self.assertEqual(names.side_of(-0.26), 'left')
        self.assertEqual(names.depth_of(0.45), 'short')
        self.assertEqual(names.depth_of(-0.46), 'middle')
        self.assertEqual(names.depth_of(0.92), 'long')

    def test_bands(self):
        e = names.SPEED_EDGES
        self.assertEqual([names.band(v, e) for v in (5.9, 6, 9.99, 10, 14, 30)], [0, 1, 2, 3, 5, 5])
        self.assertIsNone(names.band(None, e))


def hit(serve=False, z=1.0):
    return {'serve': serve, 'pos': (0.0, 0.9, z)}


class Describe(unittest.TestCase):
    def test_measured(self):
        h = names.describe(hit(), {'vel': (0, 1, -10), 'rr': rr(60, 0, 0), 'pre': (0, -1, 9), 'prr': rr(-20, 0, 0)})
        self.assertTrue(h['measured'])
        self.assertIn(h['kind'], names.KINDS)
        self.assertEqual(h['stroke'], names.stroke(h['kind'], 1.0))
        self.assertEqual(h['curve'], 0)

    def test_online_ball_without_the_arriving_state(self):
        # an online log may carry no arriving state: the same rule, measured all the same
        h = names.describe(hit(), {'vel': (0, 1, -10), 'rr': rr(30, 0, 0)})        # going toward -z: +x turns it backward
        self.assertTrue(h['measured'])
        self.assertIn(h['kind'], 'Bb')

    def test_no_state_after_the_hit(self):
        # the reader fell back to the ball as it arrived: nothing measured, no names
        e = {'vel': (0, -1, 9), 'rr': rr(-20, 0, 0), 'pre': (0, -1, 9), 'prr': rr(-20, 0, 0)}
        h = names.describe(hit(), dict(e))
        self.assertEqual((h['measured'], h['kind'], h['stroke'], h['curve'], h['sd']), (False, None, None, None, None))
        s = names.describe(hit(serve=True), dict(e))
        self.assertEqual((s['kind'], s['stroke']), (None, 'Serve'))
        self.assertFalse(names.describe(hit(), None)['measured'])

    def test_point_needs_one_contact_a_hit(self):
        p = {'hits': [hit(), hit()], 'track': [{'k': 'hit', 'vel': (0, 1, -10), 'rr': rr(60, 0, 0)}, {'k': 'table'}]}
        names.describe_point(p)
        self.assertEqual([h['measured'] for h in p['hits']], [False, False])


class Page(unittest.TestCase):
    def test_page_default_is_the_same_as_the_build(self):
        # the page's fallback for data built before the definitions dataset must say what names.py says
        with open(os.path.join(ROOT, 'src', 'elevendash', 'web', 'index.template.html'), encoding='utf-8') as f:
            page = f.read()
        m = re.search(r'ER\.DEFS_DEFAULT = (\{.*?\});', page, re.S)
        self.assertIsNotNone(m)
        js = re.sub(r'([{,]\s*)([A-Za-z]\w*)\s*:', r'\1"\2":', m[1])
        self.assertEqual(json.loads(js), json.loads(json.dumps(names.DEFS)))

    def test_defs(self):
        self.assertEqual(names.DEFS['version'], names.VERSION)
        self.assertEqual((names.DEFS['sideLight'], names.DEFS['sideHeavy']), (round(names.SIDE_LIGHT, 4), round(names.SIDE_HEAVY, 4)))
        self.assertEqual(names.DEFS['speedEdges'], list(names.SPEED_EDGES))


if __name__ == '__main__':
    unittest.main()
