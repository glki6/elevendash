"""Kinds of ball and the weakness finder (kinds.py): a kind against the player's other balls of the same role at the same speeds."""
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'src'))
from elevendash import drills, kinds  # noqa: E402


def rec(role, ok, cls, came='D', miss=None, speed=30):
    r = {'role': role, 'ok': int(ok), 'miss': '' if ok else (miss or 'n'), 'cls': cls, 'inShot': came}
    if speed is not None:
        r['inSpeed'] = speed          # 0.1 m/s, as the explorer's records have it
    return r


def balls(n, failed, role, cls, came='D', miss='n', speed=30):
    """n balls of one kind at one speed (3.0 m/s unless given): the first `failed` fail."""
    return [rec(role, i >= failed, cls, came, miss, speed) for i in range(n)]


def found(rs, matches=10):
    return {w.kind: w for w in kinds.finder(rs, matches)}


TB = ('A', '', 't', 'B', '', 'f', 'n')       # topspin to the backhand side, fast
CP_B = ('A', 'CP', 'B', '', '', '', '')      # heavy backspin chops and pushes


class Kinds(unittest.TestCase):
    def test_kind(self):
        self.assertEqual(kinds.kind(rec('A', 1, 'tBhfn')), TB)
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

    def test_a_kind_failed_more_than_balls_of_the_same_speed_is_clear(self):
        # other balls fail 30 % at 3 m/s; this kind 60 % at the same speed
        w = found(balls(300, 90, 'A', 'tMhsn') + balls(60, 36, 'A', 'tBhfn'))[TB]
        self.assertEqual((w.n, w.failed, w.clear), (60, 36, True))
        self.assertAlmostEqual(w.rate, 0.6)
        self.assertAlmostEqual(w.yardstick, 0.3)
        self.assertAlmostEqual(w.extra, 0.3 * 60 / 10)
        # the gap over its spread: both shares are counted from balls, around the shared rate of all 360 (126 failed)
        self.assertAlmostEqual(w.z, 0.3 / (0.35 * 0.65 * (1 / 60 + 1 / 300)) ** 0.5)

    def test_a_kind_that_fails_only_because_it_is_fast_is_not_a_weakness(self):
        # the player fails 10 % of balls at 3 m/s and 60 % at 9 m/s; fast topspin to the backhand side is all at 9 m/s.
        # Against all other balls it looks bad (60 % against about 25 %); against balls at its speed it is no worse
        rs = balls(300, 30, 'A', 'tMhsn') + balls(100, 60, 'A', 'tMhfn', speed=90) + balls(60, 36, 'A', 'tBhfn', speed=90)
        w = found(rs)[TB]
        self.assertAlmostEqual(w.yardstick, 0.6)
        self.assertFalse(w.clear)
        self.assertAlmostEqual(w.extra, 0)
        # failing more than the others at that speed is a weakness
        rs = balls(300, 30, 'A', 'tMhsn') + balls(100, 30, 'A', 'tMhfn', speed=90) + balls(60, 42, 'A', 'tBhfn', speed=90)
        self.assertTrue(found(rs)[TB].clear)

    def test_a_small_or_chance_gap_is_not_clear(self):
        self.assertFalse(found(balls(300, 90, 'A', 'tMhsn') + balls(60, 20, 'A', 'tBhfn'))[TB].clear)     # 3 points
        self.assertFalse(found(balls(300, 90, 'A', 'tMhsn') + balls(30, 14, 'A', 'tBhfn'))[TB].clear)     # 17 points, z 1.9

    def test_the_other_balls_are_not_taken_as_exact(self):
        # the other balls' share is counted from balls too: 2 of 30 failed against none of the 10 others at that speed
        # is no evidence (a share of 0 taken as exact once made it look certain)
        w = found(balls(10, 0, 'A', 'tMhsn') + balls(30, 2, 'A', 'tBhfn'))[TB]
        self.assertEqual((w.n, w.failed, w.yardstick), (30, 2, 0))
        self.assertFalse(w.clear)
        self.assertLess(w.z, 1)
        # 7 points worse on 340 balls against 340 others: the others' share varies by chance as much as the kind's
        w = found(balls(340, 75, 'A', 'tMhsn') + balls(340, 99, 'A', 'tBhfn'))[TB]
        self.assertGreaterEqual(w.rate - w.yardstick, kinds.GAP_MIN)
        self.assertFalse(w.clear)
        # against 3400 others failing as often, the same kind is clear: the others' share is then known closely
        self.assertTrue(found(balls(3400, 750, 'A', 'tMhsn') + balls(340, 99, 'A', 'tBhfn'))[TB].clear)
        # every ball failed, or every ball landed: no gap, and no spread to divide by
        self.assertEqual(found(balls(40, 40, 'A', 'tMhsn') + balls(30, 30, 'A', 'tBhfn'))[TB].z, 0)
        # the same band by band: every ball failed at one speed and every ball landed at another
        w = found(balls(20, 20, 'A', 'tMhsn') + balls(30, 30, 'A', 'tBhfn') +
                  balls(20, 0, 'A', 'tMhsn', speed=50) + balls(10, 0, 'A', 'tBhfn', speed=50))[TB]
        self.assertEqual((w.n, w.rate - w.yardstick, w.z, w.clear), (40, 0, 0, False))

    def test_the_spread_is_added_up_band_by_band(self):
        # three kept speeds and one left out (9 others): the kind's 40 balls fail 27 times (0.675) against a yardstick of
        # (10 x 0.1 + 20 x 0.3 + 10 x 1) / 40 = 0.425. Each kept band adds (its share of the 40)^2 x p(1-p) x (1/kind's +
        # 1/others') at its own shared rate p; the band where every ball failed adds to the gap but not to the spread.
        rs = []
        for speed, n, failed, others, others_failed in ((30, 10, 5, 10, 1), (40, 20, 12, 20, 6), (50, 10, 10, 10, 10),
                                                        (80, 50, 50, 9, 0)):
            rs += balls(n, failed, 'A', 'tBhfn', speed=speed) + balls(others, others_failed, 'A', 'tMhsn', speed=speed)
        w = found(rs)[TB]
        self.assertEqual((w.n, w.failed), (40, 27))
        self.assertAlmostEqual(w.yardstick, 0.425)
        spread = (10 / 40) ** 2 * 0.3 * 0.7 * (1 / 10 + 1 / 10) + (20 / 40) ** 2 * 0.45 * 0.55 * (1 / 20 + 1 / 20)
        self.assertAlmostEqual(w.z, 0.25 / spread ** 0.5)
        self.assertTrue(w.clear)

    def test_a_gap_of_exactly_five_points_counts_as_before(self):
        # 546 of 728 failed (75 %) against 1400 of 2000 others (70 %): a gap of exactly GAP_MIN, which the release's sums
        # put at 0.05 or just over; the new spread must not move the yardstick and drop the kind below it
        w = found(balls(2000, 1400, 'A', 'tMhsn') + balls(728, 546, 'A', 'tBhfn'))[TB]
        self.assertGreaterEqual(w.rate - w.yardstick, kinds.GAP_MIN)
        self.assertGreater(w.z, kinds.Z_MIN)
        self.assertTrue(w.clear)

    def test_a_weakness_the_same_in_every_match_is_found(self):
        # ten matches alike, each with 30 other balls failing 30 % and 6 of the kind failing 4 in 6: no match is better
        # than another, and the finder, which never compares a player with their own best matches, still finds it
        rs = []
        for _ in range(10):
            rs += balls(30, 9, 'A', 'tMhsn') + balls(6, 4, 'A', 'tBhfn')
        w = found(rs, 10)[TB]
        self.assertTrue(w.clear)
        self.assertAlmostEqual(w.extra, (40 / 60 - 0.3) * 60 / 10)

    def test_bands_with_too_few_other_balls_are_left_out_on_both_sides(self):
        # 40 balls of the kind at 3 m/s and 30 at 8 m/s, where the others number 9: those 30 are left out
        rs = balls(200, 60, 'A', 'tMhsn') + balls(9, 0, 'A', 'tMhsn', speed=80)
        rs += balls(40, 24, 'A', 'tBhfn') + balls(30, 30, 'A', 'tBhfn', speed=80)
        w = found(rs)[TB]
        self.assertEqual((w.n, w.failed), (40, 24))
        self.assertAlmostEqual(w.yardstick, 0.3)
        self.assertEqual((w.balls, w.balls_failed), (70, 54))                 # every ball of the kind is still counted
        self.assertNotIn(TB, found(balls(200, 60, 'A', 'tMhsn') + balls(9, 0, 'A', 'tMhsn', speed=80)
                                   + balls(29, 24, 'A', 'tBhfn') + balls(30, 30, 'A', 'tBhfn', speed=80)))   # 29 left: too few

    def test_a_ball_with_no_speed_is_left_out(self):
        rs = balls(300, 90, 'A', 'tMhsn') + balls(40, 24, 'A', 'tBhfn') + balls(20, 20, 'A', 'tBhfn', speed=None)
        rs += [dict(r, inSpeed='-') for r in balls(20, 20, 'A', 'tBhfn')]
        w = found(rs)[TB]
        self.assertEqual((w.n, w.failed, w.balls), (40, 24, 80))
        rs = balls(300, 90, 'A', 'tMhsn', speed=None) + balls(60, 36, 'A', 'tBhfn')       # others with no speed: no yardstick
        self.assertEqual(kinds.finder(rs, 10), [])

    def test_backspin_pieces_too_small_alone_stand_out_together(self):
        # topspin balls fail 40 %; 90 light-backspin chops and pushes over three side and depth pieces of 30 each fail
        # 70 %: together they are one weakness, and no piece of them is listed
        rs = balls(300, 120, 'A', 'tMhsn')
        rs += balls(30, 21, 'A', 'bMhsn', 'C', 'h') + balls(30, 21, 'A', 'bFhsn', 'C', 'n') + balls(30, 21, 'A', 'bBlsn', 'P', 'h')
        f = found(rs)
        self.assertEqual(sorted(f), [('A', '', 't', 'M', '', 's', 'n'), ('A', 'CP', 'b', '', '', '', '')])
        w = f[('A', 'CP', 'b', '', '', '', '')]
        self.assertEqual((w.n, w.failed, w.miss['own'], w.miss['net'], w.clear), (90, 63, 42, 21, True))
        self.assertAlmostEqual(w.yardstick, 0.4)

    def test_heavy_and_light_backspin_apart(self):
        rs = balls(300, 120, 'A', 'tMhsn') + balls(40, 32, 'A', 'BMhsn', 'C') + balls(40, 12, 'A', 'bMhsn', 'P')
        f = found(rs)
        self.assertTrue(f[CP_B].clear)
        self.assertFalse(f[('A', 'CP', 'b', '', '', '', '')].clear)

    def test_a_player_who_handles_chops_has_no_gap_there(self):
        w = found(balls(300, 120, 'A', 'tMhsn') + balls(60, 18, 'A', 'bMhsn', 'C'))[('A', 'CP', 'b', '', '', '', '')]
        self.assertFalse(w.clear)
        self.assertLess(w.extra, 0)

    def test_returns_keep_their_own_yardstick(self):
        # returns are compared with returns, rally shots with rally shots
        rs = balls(100, 20, 'R', 'bMlsn', 'S') + balls(100, 60, 'A', 'tMhfn')
        self.assertFalse(any(w.clear for w in kinds.finder(rs, 5)))
        rs += balls(40, 20, 'R', 'bFlsn', 'S')
        w = found(rs, 5)[('R', '', 'b', 'F', 'l', '', 'n')]
        self.assertAlmostEqual(w.yardstick, 0.2)
        self.assertTrue(w.clear)

    def test_order_and_floor(self):
        rs = (balls(400, 160, 'A', 'tMhsn') + balls(29, 29, 'A', 'tFhfn') + balls(40, 30, 'A', 'tBhfn')
              + balls(50, 30, 'A', 'bMhsn', 'P'))
        f = kinds.finder(rs, 10)
        self.assertNotIn(('A', '', 't', 'F', '', 'f', 'n'), [w.kind for w in f])        # 29 balls: too few to rate
        costly = [w for w in f if w.extra > 0]
        self.assertEqual([w.kind for w in costly], [TB, ('A', 'CP', 'b', '', '', '', '')])
        self.assertGreater(costly[0].extra, costly[1].extra)

    def test_sidespin_splits_by_the_way_it_curves(self):
        # topspin balls to the backhand: 100 with no sidespin fail 30 %; 40 curving toward the forehand side, light and
        # heavy, fail 75 %: that is the kind listed, light and heavy together
        rs = balls(300, 90, 'A', 'tMhsn') + balls(100, 30, 'A', 'tBhfn')
        rs += balls(20, 15, 'A', 'tBhff', miss='w') + balls(20, 15, 'A', 'tBhfF', miss='w')
        w = found(rs)[('A', '', 't', 'B', '', 'f', 'fF')]
        self.assertEqual((w.n, w.miss['wide'], w.clear), (40, 30, True))

    def test_keys_are_slug_safe_and_unique(self):
        sides, spins, curves = 'BMF', 'btBT', ('n', 'bB', 'fF')
        ks = [('A', '', sp, sd, '', pc, c) for sp in spins for sd in sides for pc in 'fs' for c in curves]
        ks += [('A', 'CP', sp, '', '', '', '') for sp in 'bB']
        ks += [('R', '', sp, sd, d, '', c) for sp in spins for sd in sides for d in 'shl' for c in curves]
        keys = [kinds.key(k) for k in ks]
        self.assertEqual(len(set(keys)), len(ks))
        self.assertTrue(all(re.fullmatch(r'[A-Za-z0-9-]+', k) for k in keys))
        self.assertEqual(kinds.key(CP_B), 'A-CP-B')
        self.assertEqual(found(balls(300, 90, 'A', 'tMhsn') + balls(60, 36, 'A', 'tBhfn'))[TB].key, kinds.key(TB))

    def test_a_key_parses_back_to_its_kind(self):
        """parse is key's inverse for every shape of kind, so a measure built from a key alone is of the same balls; the
        parts of a key hold hyphens and an M (the middle), which a key must survive."""
        sides, spins, curves = 'BMF', 'btBT', ('n', 'bB', 'fF')
        ks = [('A', '', sp, sd, '', pc, c) for sp in spins for sd in sides for pc in 'fs' for c in curves]
        ks += [('A', 'CP', sp, '', '', '', '') for sp in 'bB']
        ks += [('R', '', sp, sd, d, '', c) for sp in spins for sd in sides for d in 'shl' for c in curves]
        for k in ks:
            self.assertEqual(kinds.parse(kinds.key(k)), k, kinds.key(k))
            drills.family(k)                    # and it is a kind the plan has a drill for
        self.assertEqual(kinds.parse('A-t-M-s-fF'), ('A', '', 't', 'M', '', 's', 'fF'))
        self.assertEqual(kinds.parse('A-CP-b'), ('A', 'CP', 'b', '', '', '', ''))
        # and the kinds records make
        for r in (rec('A', 1, 'TBhfF'), rec('R', 1, 'bFlsB', 'S'), rec('A', 1, 'bMhsn', 'P'), rec('A', 1, 'tMhsn')):
            self.assertEqual(kinds.parse(kinds.key(kinds.kind(r))), kinds.kind(r))
        for bad in ('steady', 'fh', '', None, 'A-CP-t', 'A-CP', 'A-t-B-s', 'A-t-B-s-n-x', 'R-t-B-n', 'R-t-B-x-n', 'R-t-B-l-N',
                    'A-t-B-m-n', 'a-t-b-s-n', 'A--B-s-n', 'M-A-t-B-s-n'):
            with self.assertRaises(ValueError, msg=bad):
                kinds.parse(bad)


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


class Tallies(unittest.TestCase):
    """The finder over a Tally (what each session of the training plan is counted into) is the finder over the records."""

    def test_tallies_add_up_to_the_finder_over_all_records(self):
        a = balls(300, 90, 'A', 'tMhsn') + balls(60, 36, 'A', 'tBhfn')
        b = balls(200, 70, 'A', 'tMhsn') + balls(40, 20, 'A', 'tBhfn', speed=40) + balls(50, 5, 'R', 'bFlsn', came='S')
        together = kinds.finder(a + b, 10)
        added = kinds.finder(kinds.Tally(a).update(kinds.Tally(b)), 10)
        self.assertEqual(added, together)
        self.assertEqual(kinds.finder(kinds.Tally(), 10), [])

    def test_a_tally_counts_the_balls_that_landed_in_a_point_won(self):
        rs = [dict(rec('A', i < 8, 'tBhfn'), pw=int(i % 2 == 0)) for i in range(10)]
        rs.append(rec('A', 1, 'tBhfn', speed=None))             # no speed, no pw: still a ball of the kind
        seen = kinds.Tally(rs).seen[TB]
        self.assertEqual((seen['n'], seen['failed'], seen['won']), (11, 2, 4))


if __name__ == '__main__':
    unittest.main()
