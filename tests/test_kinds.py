"""Kinds of ball for "Where your misses pile up" (kinds.py): chops and pushes by spin kind alone, other balls by kind, side, pace."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'src'))
from elevendash import kinds  # noqa: E402


def rec(role, ok, cls, came='D', miss=None):
    return {'role': role, 'ok': int(ok), 'miss': '' if ok else (miss or 'n'), 'cls': cls, 'inShot': came}


def balls(n, failed, role, cls, came='D', miss='n'):
    return [rec(role, i >= failed, cls, came, miss) for i in range(n)]


class Kinds(unittest.TestCase):
    def test_kind(self):
        self.assertEqual(kinds.kind(rec('A', 1, 'tBhfn')), ('A', '', 't', 'B', '', 'f', 'n'))
        self.assertEqual(kinds.kind(rec('A', 1, 'TBhfF')), ('A', '', 'T', 'B', '', 'f', 'fF'))
        self.assertEqual(kinds.kind(rec('A', 1, 'TBhfb')), ('A', '', 'T', 'B', '', 'f', 'bB'))
        self.assertEqual(kinds.kind(rec('R', 1, 'bFlsn', 'S')), ('R', '', 'b', 'F', 'l', '', 'n'))
        self.assertEqual(kinds.kind(rec('R', 1, 'bFlsB', 'S')), ('R', '', 'b', 'F', 'l', '', 'bB'))
        self.assertEqual(kinds.kind(rec('R', 1, 'bFlsB', 'C')), ('R', '', 'b', 'F', 'l', '', 'bB'))     # a return is by the serve
        self.assertIsNone(kinds.kind(rec('A', 1, 'tBhf-')))                                 # sidespin not measured
        # a chop or a push is grouped by its spin kind alone, whatever its side, speed or sidespin
        for cls, spin in (('bMhsn', 'b'), ('BFlsn', 'B'), ('bB-sn', 'b'), ('bMhsF', 'b')):
            for came in 'CP':
                self.assertEqual(kinds.kind(rec('A', 1, cls, came)), ('A', 'CP', spin, '', '', '', ''))
        self.assertIsNone(kinds.kind(rec('A', 1, 'b-hsn', 'C')))                            # side unknown
        self.assertIsNone(kinds.kind(rec('R', 1, 'tB-sn', 'S')))                            # a return's depth unknown
        self.assertIsNone(kinds.kind(rec('A', 1, '-Mhs-', '-')))                            # no state after the hit: no kind
        self.assertIsNone(kinds.kind(rec('S', 1, '')))
        self.assertIsNone(kinds.kind({'role': 'A', 'ok': 1, 'miss': '', 'cls': None, 'inShot': 'C'}))

    def test_backspin_pieces_too_small_alone_stand_out_together(self):
        # 300 topspin balls missed at 40 %; 90 light-backspin chops and pushes over three side and depth pieces of 30
        # each, missed at 70 %: together they are one costly kind, and no piece of them is listed
        rs = balls(300, 120, 'A', 'tMhsn')
        rs += balls(30, 21, 'A', 'bMhsn', 'C', 'h') + balls(30, 21, 'A', 'bFhsn', 'C', 'n') + balls(30, 21, 'A', 'bBlsn', 'P', 'h')
        found = kinds.costly(rs, 10)
        self.assertEqual([k for _, k, _, _ in found], [('A', 'CP', 'b', '', '', '', '')])
        extra, _, t, usual = found[0]
        self.assertEqual((t['n'], t['failed'], t['miss_h'], t['miss_n']), (90, 63, 42, 21))
        self.assertAlmostEqual(usual, 183 / 390)
        self.assertAlmostEqual(extra, round((63 / 90 - 183 / 390) * 90 / 10, 3))

    def test_heavy_and_light_backspin_apart(self):
        rs = balls(300, 120, 'A', 'tMhsn') + balls(40, 32, 'A', 'BMhsn', 'C') + balls(40, 12, 'A', 'bMhsn', 'P')
        found = [k for _, k, _, _ in kinds.costly(rs, 10)]
        self.assertIn(('A', 'CP', 'B', '', '', '', ''), found)
        self.assertNotIn(('A', 'CP', 'b', '', '', '', ''), found)

    def test_no_row_for_a_player_who_handles_chops(self):
        rs = balls(300, 120, 'A', 'tMhsn') + balls(60, 18, 'A', 'bMhsn', 'C')
        self.assertNotIn(('A', 'CP', 'b', '', '', '', ''), [k for _, k, _, _ in kinds.costly(rs, 10)])

    def test_returns_keep_their_own_usual(self):
        # returns of serve are compared with returns, rally shots with rally shots; a return off a backspin serve is
        # still grouped by the serve (its stroke letter is S)
        rs = balls(100, 20, 'R', 'bMlsn', 'S') + balls(100, 60, 'A', 'tMhfn')
        found = kinds.costly(rs, 5)
        self.assertEqual(found, [])
        rs += balls(40, 20, 'R', 'bFlsn', 'S')
        found = kinds.costly(rs, 5)
        self.assertEqual([k for _, k, _, _ in found], [('R', '', 'b', 'F', 'l', '', 'n')])
        self.assertAlmostEqual(found[0][3], 40 / 140)

    def test_order_and_floor(self):
        rs = (balls(400, 160, 'A', 'tMhsn') + balls(29, 29, 'A', 'tFhfn') + balls(40, 30, 'A', 'tBhfn')
              + balls(50, 30, 'A', 'bMhsn', 'P'))
        found = kinds.costly(rs, 10)
        self.assertEqual([k for _, k, _, _ in found], [('A', '', 't', 'B', '', 'f', 'n'), ('A', 'CP', 'b', '', '', '', '')])
        self.assertGreater(found[0][0], found[1][0])

    def test_sidespin_splits_by_the_way_it_curves(self):
        # topspin balls to the backhand: 100 with no sidespin missed at 30 %; 40 curving toward the forehand side, light
        # and heavy, missed at 75 %: that is the kind listed, light and heavy together
        rs = balls(300, 90, 'A', 'tMhsn') + balls(100, 30, 'A', 'tBhfn')
        rs += balls(20, 15, 'A', 'tBhff', miss='w') + balls(20, 15, 'A', 'tBhfF', miss='w')
        found = kinds.costly(rs, 10)
        self.assertEqual([k for _, k, _, _ in found], [('A', '', 't', 'B', '', 'f', 'fF')])
        self.assertEqual((found[0][2]['n'], found[0][2]['miss_w']), (40, 30))

    def test_no_sidespin_anywhere_groups_as_before(self):
        # against a player who puts no sidespin on the ball (the AI) every kind is the one it was before sidespin
        rs = balls(400, 160, 'A', 'tMhsn') + balls(40, 30, 'A', 'tBhfn') + balls(50, 30, 'A', 'bMhsn', 'P')
        self.assertEqual([k[:6] for _, k, _, _ in kinds.costly(rs, 10)], [('A', '', 't', 'B', '', 'f'), ('A', 'CP', 'b', '', '', '')])



def shots(band, n, landed, wide=0):
    """n shots in one speed band: the first `landed` landed, the next `wide` went wide."""
    return [(band, i < landed, landed <= i < landed + wide) for i in range(n)]


class SameSpeeds(unittest.TestCase):
    """kinds.at_same_speeds, the rule of the sidespin finding: these against others at the same speeds."""
    def cmp(self, these, others):
        return kinds.at_same_speeds(these, others, 10, 50, 3, 1.64)

    def test_less_and_more(self):
        c = self.cmp(shots(1, 200, 120, 20), shots(1, 400, 300, 8))
        self.assertEqual((c['n'], c['clear']), (200, -1))
        self.assertAlmostEqual(c['landed'], 60)
        self.assertAlmostEqual(c['other_landed'], 75)
        self.assertAlmostEqual(c['wide'], 10)
        self.assertAlmostEqual(c['other_wide'], 2)
        self.assertEqual(self.cmp(shots(1, 400, 300), shots(1, 200, 120))['clear'], 1)

    def test_a_small_gap_is_no_clear_difference(self):
        c = self.cmp(shots(1, 10000, 7000), shots(1, 10000, 7200))     # 2 points: beyond chance, under 3
        self.assertEqual(c['clear'], 0)

    def test_a_gap_chance_makes_is_no_clear_difference(self):
        c = self.cmp(shots(1, 60, 36), shots(1, 60, 40))               # 6.7 points on 60 shots each
        self.assertEqual(c['clear'], 0)

    def test_compared_at_the_same_speeds(self):
        # these are mostly slow shots and others mostly fast; at each speed both land as often: no difference, though
        # their plain rates are 75 % against about 52 %
        these = shots(0, 100, 80) + shots(3, 20, 10)
        others = shots(0, 20, 16) + shots(3, 200, 100)
        c = self.cmp(these, others)
        self.assertEqual(c['clear'], 0)
        self.assertAlmostEqual(c['landed'], c['other_landed'])

    def test_too_few_and_bands_left_out(self):
        self.assertIsNone(self.cmp(shots(1, 40, 20), shots(1, 400, 300)))
        self.assertIsNone(self.cmp(shots(1, 400, 300), shots(1, 40, 20)))
        # a band with fewer than 10 of the others leaves its shots of these out too
        c = self.cmp(shots(1, 100, 50) + shots(5, 30, 0), shots(1, 100, 80) + shots(5, 9, 9))
        self.assertEqual(c['n'], 100)
        self.assertAlmostEqual(c['landed'], 50)
        self.assertIsNone(self.cmp(shots(1, 40, 20) + shots(5, 30, 0), shots(1, 100, 80) + shots(5, 9, 9)))


if __name__ == '__main__':
    unittest.main()
