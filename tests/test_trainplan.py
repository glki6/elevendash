"""The training plan's numbers (trainplan.py) and the words for each kind of ball (drills.py), on made-up players only."""
import itertools
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'src'))
from elevendash import drills, kinds, trainplan  # noqa: E402

SLOW = 'tMhsn'          # a topspin ball to the middle, slower: the player's other balls
TB = ('A', '', 't', 'B', '', 'f', 'n')       # topspin to the backhand side, fast
TB_CLS = 'tBhfn'


def rec(cls, ok, speed=30, won=1, came='D', role='A'):
    """One ball: every ball at 3 m/s unless given; a landed ball is in a point won when `won`."""
    return {'role': role, 'ok': int(ok), 'miss': '' if ok else 'n', 'cls': cls, 'inShot': came, 'inSpeed': speed, 'pw': int(bool(ok and won))}


def balls(cls, n, landed, **kw):
    """n balls of one kind: `landed` of them land, the rest fail."""
    return [rec(cls, i < landed, **kw) for i in range(n)]


def session(n, records, points=100, matches=2):
    return trainplan.Session(n, f'2026-12-{n:02d} 20:00:00', f'2026-12-{n:02d}', matches, points, kinds.Tally(records))


def wobble(i):
    """7 or 9 landed of 20: 40 % on average, and no more different from session to session than chance would make them."""
    return 7 if i % 2 == 0 else 9


def player(kind_landed, sessions=12, kind_cls=TB_CLS, kind_n=20, others=(SLOW, 100, 80), points=100):
    """A made-up player: in every session `kind_n` balls of one kind of which kind_landed(i) land, and the others balls at the
    same speed that land 80 % of the time."""
    cls, n, landed = others
    return trainplan.Level([session(i + 1, balls(cls, n, landed) + balls(kind_cls, kind_n, kind_landed(i)), points=points)
                            for i in range(sessions)])


class Plan(unittest.TestCase):
    def test_a_kind_that_fails_the_same_in_every_match_is_an_item(self):
        # 40 % landed in every session, against 80 % for the player's other balls at the same speed: the old plan, which
        # scored each session against the player's own best, saw no gap here
        level = player(wobble)
        items, rated, clear = level.plan()
        self.assertEqual([s.key for s in items], ['A-t-B-f-n'])
        s = items[0]
        self.assertGreater(s.gain, 0)
        recent = level.sessions[level.start():]
        self.assertEqual((s.now_n, s.now_ok), (20 * len(recent), sum(wobble(i) for i in range(12) if level.sessions[i] in recent)))
        self.assertEqual(s.scope, 'recent')
        self.assertEqual((rated, clear), (2, 1))
        # the gain is the balls a match that fail beyond the target (GAP_MIN above the other balls), times what landing a
        # ball of the kind is worth (here every landed ball wins its point)
        beyond = (s.row.rate - s.row.yardstick - kinds.GAP_MIN) * s.row.n / sum(x.matches for x in recent)
        self.assertAlmostEqual(s.gain, beyond * s.worth)
        self.assertAlmostEqual(s.worth, 1.0)

    def test_worth_is_the_share_of_points_won_after_landing_the_kind(self):
        level = trainplan.Level([session(i + 1, balls(SLOW, 100, 80) + [rec(TB_CLS, j < 8, won=j % 2) for j in range(20)]) for i in range(12)])
        s = level.plan()[0][0]
        self.assertAlmostEqual(s.worth, 0.5)
        self.assertAlmostEqual(s.gain, s.row.extra * (1 - kinds.GAP_MIN / (s.row.rate - s.row.yardstick)) * 0.5)

    def test_a_kind_that_fails_only_because_it_is_fast_is_not_an_item(self):
        # fast balls land 40 % for every kind of ball the player meets at 9 m/s; this kind is no worse than the others there
        rs = lambda i: (balls(SLOW, 100, 80) + balls('tMhfn', 100, 40, speed=90) + balls(TB_CLS, 20, 8, speed=90))
        level = trainplan.Level([session(i + 1, rs(i)) for i in range(12)])
        items, rated, clear = level.plan()
        self.assertEqual(items, [])
        self.assertGreaterEqual(rated, 1)
        self.assertEqual(clear, 0)

    def test_items_rank_by_cost_and_there_are_at_most_six(self):
        # eight kinds, each failing more than the player's other balls; the more balls of one, the more it costs a match
        kinds_ = [f'{spin}{side}hfn' for spin in 'tT' for side in 'BMF'] + ['tBhsn', 'TFhsn']
        def one(i):
            out = balls(SLOW, 400, 320)
            for j, cls in enumerate(kinds_):
                out += balls(cls, 10 + 4 * j, int((10 + 4 * j) * 0.4))
            return out
        level = trainplan.Level([session(i + 1, one(i)) for i in range(12)])
        items, rated, clear = level.plan()
        self.assertEqual(len(items), trainplan.MAX_ITEMS)
        self.assertGreater(clear, trainplan.MAX_ITEMS)
        gains = [s.gain for s in items]
        self.assertEqual(gains, sorted(gains, reverse=True))
        self.assertEqual(items[0].key, kinds.key(kinds.kind(rec(kinds_[-1], 1))))        # the most balls costs most

    def test_zero_items_is_a_state_not_an_error(self):
        # no kind stands out: every ball lands 80 %
        level = trainplan.Level([session(i + 1, balls(SLOW, 100, 80) + balls('tFhfn', 100, 80)) for i in range(6)])
        self.assertEqual(level.plan(), ([], 2, 0))
        self.assertEqual(level.history([]), {})
        # a player with no ball in the records at all, and one with a single session
        empty = trainplan.Level([session(1, []), session(2, [])])
        self.assertEqual(empty.plan(), ([], 0, 0))
        self.assertEqual(trainplan.Level([session(1, balls(SLOW, 50, 40))]).plan(), ([], 0, 0))

    def test_the_target_is_to_land_them_about_as_well_as_balls_just_as_fast(self):
        # the other balls at the same speed land 80 %: the target is to miss these at most GAP_MIN more often than those
        s = player(wobble).plan()[0][0]
        self.assertAlmostEqual(trainplan.target(s), 1 - 0.2 - kinds.GAP_MIN)
        self.assertAlmostEqual(trainplan.target(s), 1 - s.row.yardstick - kinds.GAP_MIN)

    def test_a_weakness_that_does_not_change_is_never_reached(self):
        # 40 % in every session against 80 %: rated from the second session on (30 balls to compare), working ever after,
        # whatever luck each session brings (a target from the player's own sessions sat at this player's average, so
        # reaching it was a coin flip)
        level = player(wobble, sessions=12)
        states = ''.join(trainplan.state(s) for s in level.history(level.plan()[0])['A-t-B-f-n'])
        self.assertEqual(states, '-' + '1' * 11)

    def test_a_player_who_closes_the_gap_reaches_it_once_and_stays(self):
        # 30 % for eight sessions, then 80 %, as well as the other balls; the recent window holds the last two sessions
        level = player(lambda i: 16 if i >= 8 else 6, sessions=12, points=500)
        items = level.plan()[0]
        self.assertEqual([s.key for s in items], ['A-t-B-f-n'])        # every match together still shows the weakness
        states = ''.join(trainplan.state(s) for s in level.history(items)['A-t-B-f-n'])
        # after session 9 the window is one bad session and one good one: not yet
        self.assertEqual(states, '-' + '1' * 8 + '000')
        self.assertEqual(trainplan.status(items[0]), 'reached')

    def test_too_few_recent_balls_is_no_evidence_of_a_fix(self):
        # the last session holds the whole recent window but only 10 balls of the kind, every one landed: too few to rate the
        # kind there, so the item stays working, though its number is above the target
        level = trainplan.Level([session(i + 1, balls(SLOW, 100, 80) + balls(TB_CLS, 20 if i < 11 else 10, 6 if i < 11 else 10),
                                         points=1000 if i == 11 else 100) for i in range(12)])
        s = level.plan()[0][0]
        self.assertEqual((s.now_n, s.now_ok, s.scope), (10, 10, 'all'))
        self.assertGreater(trainplan.now(s), trainplan.target(s))
        self.assertEqual(trainplan.status(s), 'working')

    def test_now_and_the_target_count_the_same_balls(self):
        # the last session holds the recent window: 40 balls of the kind at 3 m/s, where the other balls are, 31 landed
        # (2.5 points short of them: reached), and 20 at 9 m/s, where no other ball came, 4 landed. The comparison leaves
        # the 20 out; now counts every ball, so the target is moved by as much, and now stays at or above it
        def last(i):
            if i < 11:
                return balls(SLOW, 100, 80) + balls(TB_CLS, 20, 6)
            return balls(SLOW, 100, 80) + balls(TB_CLS, 40, 31) + balls(TB_CLS, 20, 4, speed=90)
        level = trainplan.Level([session(i + 1, last(i), points=1000 if i == 11 else 100) for i in range(12)])
        s = level.plan()[0][0]
        self.assertEqual((s.now_n, s.now_ok, s.row.n, trainplan.status(s)), (60, 35, 40, 'reached'))
        self.assertGreaterEqual(trainplan.now(s), trainplan.target(s))
        self.assertLess(trainplan.now(s), 1 - s.row.yardstick - kinds.GAP_MIN)     # the other balls' share alone: not the same balls
        self.assertEqual(s.gain, 0)          # nothing left to gain from reaching it

    def test_history_marks_the_sessions_before_the_kind_was_on_the_plan(self):
        # 35 % failed against 20 %: rated from the second session, but too few balls to be clear until the third
        level = player(lambda i: 13, sessions=12)
        states = ''.join(trainplan.state(s) for s in level.history(level.plan()[0])['A-t-B-f-n'])
        self.assertEqual(states, '--' + '1' * 10)
        self.assertEqual(level.progress(level.history(level.plan()[0])['A-t-B-f-n'])['session'], 3)

    def test_reaching_the_target_moves_an_item_to_keep_it_up(self):
        # the recent window is the last session alone (it holds all the points the window needs), with 40 balls of the kind
        def mk(last):
            return trainplan.Level([session(i + 1, balls(SLOW, 100, 80) + balls(TB_CLS, 40 if i == 11 else 20, last if i == 11 else 6),
                                            points=1000 if i == 11 else 100) for i in range(12)])
        low, high = mk(12).plan()[0][0], mk(32).plan()[0][0]
        self.assertEqual((low.now_n, high.now_n), (40, 40))
        self.assertEqual((trainplan.status(low), trainplan.state(low)), ('working', '1'))
        self.assertEqual((trainplan.status(high), trainplan.state(high)), ('reached', '0'))
        self.assertLess(trainplan.now(low), trainplan.target(low))
        self.assertGreaterEqual(trainplan.now(high), trainplan.target(high))
        # a kind still on the plan: reached or not, it stays while it is a clear weakness (the finder's rows are over every match)
        self.assertEqual(high.key, 'A-t-B-f-n')

    def test_recent_window(self):
        pts = [300] * 10
        self.assertEqual(trainplan.recent_start(pts, 9), 6)             # 4 sessions hold 1,200
        self.assertEqual(trainplan.recent_start(pts, 9, floor=900), 7)
        self.assertEqual(trainplan.recent_start([100, 100], 1), 0)      # fewer points than the window: all of them
        self.assertEqual(trainplan.recent_start([100, 2000], 1), 1)

    def test_history_is_the_plan_as_of_each_session_and_ends_at_the_plan(self):
        level = player(wobble, sessions=12)
        items = level.plan()[0]
        hist = level.history(items)
        self.assertEqual(list(hist), ['A-t-B-f-n'])
        h = hist['A-t-B-f-n']
        self.assertEqual(len(h), 12)
        self.assertEqual(h[-1], items[0])
        # too few balls to compare after the first session; working ever after
        states = ''.join(trainplan.state(s) for s in h)
        self.assertEqual(states, '-' + '1' * 11)
        self.assertEqual(states[-1], trainplan.state(items[0]))
        prog = level.progress(h)
        self.assertEqual(prog['states'], states)
        self.assertEqual((prog['state'], prog['ever']), (states[-1], int('1' in states)))
        if prog['ever']:
            self.assertEqual((prog['session'], prog['sessionsOn']), (states.index('1') + 1, states[states.index('1'):].count('1')))
        rows = level.history_rows(h)
        self.assertEqual([r['key'] for r in rows[:2]], ['A-t-B-f-n|1', 'A-t-B-f-n|2'])
        self.assertEqual(rows[-1]['gain'], round(items[0].gain, 2))
        trend = level.trend(items[0])
        self.assertEqual([r['key'] for r in trend][:2], ['A-t-B-f-n|1', 'A-t-B-f-n|2'])
        self.assertEqual({r['tries'] for r in trend}, {20})
        self.assertEqual(sum(r['recent'] for r in trend), len(level.sessions[level.start():]))

    def test_the_move_since_an_item_joined_the_plan(self):
        self.assertEqual(trainplan.moved(20, 100, 40, 100), 1)
        self.assertEqual(trainplan.moved(40, 100, 20, 100), -1)
        self.assertEqual(trainplan.moved(20, 100, 24, 100), 0)           # inside chance
        self.assertEqual(trainplan.moved(2, 10, 9, 10), 0)               # too few tries to say
        # an item that has gone from 30 % to 70 % since it joined
        level = trainplan.Level([session(i + 1, balls(SLOW, 100, 80) + balls(TB_CLS, 20, (5 if i % 2 == 0 else 7) if i < 6 else 14), points=100) for i in range(14)])
        items = level.plan()[0]
        prog = level.progress(level.history(items)[items[0].key])
        self.assertEqual(prog['ever'], 1)
        self.assertEqual(prog['move'], 1)
        self.assertGreater(prog['since'], prog['then'])


class Words(unittest.TestCase):
    ALL = {'R': [(spin, side, depth) for spin in 'BbtT' for side in 'BMF' for depth in 'shl'],
           'A': [(spin, side) for spin in 'BbtT' for side in 'BMF']}

    def every_kind(self):
        for spin, side, depth in self.ALL['R']:
            for curve in ('n', 'bB', 'fF'):
                yield ('R', '', spin, side, depth, '', curve)
        for spin in 'Bb':
            yield ('A', 'CP', spin, '', '', '', '')
        for (spin, side), pace, curve in itertools.product(self.ALL['A'], 'fs', ('n', 'bB', 'fF')):
            yield ('A', '', spin, side, '', pace, curve)

    def test_every_kind_has_one_family_with_a_drill_and_a_short_name(self):
        text = drills.words(lambda s: s)
        self.assertEqual(set(text), {f.id for f in drills.FAMILIES})
        for k in self.every_kind():
            f = drills.family(k)
            self.assertIn(f.id, text, k)
            short = drills.short(k)
            self.assertTrue(0 < len(short) <= drills.LONGEST, (k, short))
            self.assertNotIn('{', short)
            self.assertNotRegex(short, r'  |^ | $')

    def test_the_families_are_the_six_the_plan_teaches(self):
        fam = lambda *k: drills.family(k).id
        self.assertEqual(fam('A', 'CP', 'B', '', '', '', ''), 'chop-heavy')
        self.assertEqual(fam('A', 'CP', 'b', '', '', '', ''), 'chop-light')
        self.assertEqual(fam('A', '', 't', 'F', '', 'f', 'n'), 'rally-fast')
        self.assertEqual(fam('A', '', 'T', 'B', '', 's', 'n'), 'rally-slow')
        self.assertEqual(fam('R', '', 'B', 'M', 'l', '', 'n'), 'return-back')
        self.assertEqual(fam('R', '', 'b', 'M', 's', '', 'n'), 'return-back')
        self.assertEqual(fam('R', '', 'T', 'F', 'h', '', 'n'), 'return-top')
        self.assertEqual(drills.short(('A', 'CP', 'B', '', '', '', '')), 'Heavy backspin chop/push')
        self.assertEqual(drills.short(('A', '', 't', 'F', '', 'f', 'n')), 'Fast topspin to forehand')
        self.assertEqual(drills.short(('R', '', 'B', 'B', 'l', '', 'n')), 'Serve heavy backspin BH long')

    def test_the_drills_agree_with_the_ball_physics_and_do_not_name_the_ai_or_a_level(self):
        text = drills.words(lambda s: s)
        for id_, d in text.items():
            self.assertNotRegex(d, r'\bAI\b|[Ll]evel', id_)
            self.assertRegex(d, r'20', id_)                      # sets of 20, counting the ones that land
        # heavy backspin keeps its spin through the bounce: lifted; light backspin turns to light topspin: played as a topspin ball
        self.assertRegex(text['chop-heavy'], r'lift')
        self.assertRegex(text['chop-light'], r'turned into light topspin')
        self.assertRegex(text['chop-light'], r'topspin stroke')

    def test_the_game_lists_a_preset_by_its_name_whole(self):
        for k in self.every_kind():
            self.assertTrue(re.fullmatch(r'[A-Za-z/ ]+', drills.short(k)), k)


if __name__ == '__main__':
    unittest.main()
