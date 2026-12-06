"""The trainer: a tip from each game just played and one for the match, read from a log as it grows on a stand-in Quest.
Made-up logs only (sample.py); no Quest needed."""
import json
import os
import sys
import tempfile
import threading
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'src'))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elevendash import extract, sample, trainer  # noqa: E402
from fake_quest import FakeQuest  # noqa: E402


def game_ends(text):
    """Where in the text each game's last point ends (just after its score line)."""
    score, pos, cuts = {}, 0, []
    for line in text.splitlines(keepends=True):
        pos += len(line)
        if 'adding a round' in line:
            score = {'A': 0, 'B': 0}
        if 'updating gameScore side' in line:
            p = line.split()
            score[p[-5]] = int(p[-1])
            if max(score.values()) >= 11 and abs(score['A'] - score['B']) >= 2:
                cuts.append(pos)
    return cuts


class Logs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.names = sample.write_logs(cls.tmp.name)
        cls.ai = [n for n in cls.names if any(m['ai'] for m in extract.extract_log(os.path.join(cls.tmp.name, n)))]
        cls.online = [n for n in cls.names if n not in cls.ai]

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def text(self, name):
        with open(os.path.join(self.tmp.name, name), encoding='utf-8') as f:
            return f.read()


class Tips(Logs):
    def test_each_game_as_it_ends(self):
        name = self.ai[0]
        text = self.text(name)
        full = extract.extract_log(os.path.join(self.tmp.name, name))
        games = [(m, gi) for m in full for gi in range(len(m['games']))]
        cuts = game_ends(text)
        self.assertEqual(len(cuts), len(games))
        for cut, (m, gi) in zip(cuts, games):
            live = trainer.latest_match(text[:cut], name)
            self.assertEqual((live['date'], live['start']), (m['date'], m['start']))
            self.assertEqual(len(live['games']), gi + 1)
            self.assertTrue(trainer.finished(live['games'][gi]))
            self.assertEqual(trainer.points_to_end(live), 11)
            tip = trainer.game_tip(live, gi)
            you = m['you']
            mine = sum(p['winner'] == you for p in m['games'][gi]['points'])
            self.assertEqual((tip['game'], tip['you'], tip['ai']), (gi + 1, mine, len(m['games'][gi]['points']) - mine))
            self.assertIn(tip['why'], trainer.ORDER + ('clean',))
            self.assertTrue(tip['en'].startswith(f'Game {gi + 1} to '))
            self.assertTrue(tip['zh'].startswith(f'第 {gi + 1} 局'))
            self.assertNotIn('{', tip['en'] + tip['zh'])
            if tip['why'] != 'clean':
                self.assertIn(str(tip['n']), tip['en'])
                self.assertGreaterEqual(tip['n'], 2)

    def test_points_to_end(self):
        def match(a, b):
            pts = [{'winner': 'A'}] * a + [{'winner': 'B'}] * b
            return {'games': [{'points': pts}]}
        for (a, b), need in (((0, 0), 11), ((5, 3), 6), ((10, 9), 1), ((10, 10), 2), ((12, 11), 1), ((9, 10), 1), ((11, 3), 11)):
            self.assertEqual(trainer.points_to_end(match(a, b)), need, (a, b))
        self.assertEqual(trainer.points_to_end({'games': []}), 11)

    def test_how_a_point_was_lost(self):
        hit = lambda side, n, ok, speed=8.0: {'side': side, 'n': n, 'serve': n == 1, 'ok': ok, 'speed': speed}
        bounce = lambda side, x: {'side': side, 'pos': (x, 0.76, -1.0)}
        p = lambda hits, bounces=(): {'hits': hits, 'bounces': list(bounces), 'winner': 'B'}
        self.assertEqual(trainer.lost_how(p([hit('A', 1, False)]), 'A', 'right'), ('serve', None))
        # the AI's serve bounced on your left: your backhand when you hold the paddle in your right hand
        self.assertEqual(trainer.lost_how(p([hit('B', 1, True), hit('A', 2, False)], [bounce('B', 0), bounce('A', -0.5)]), 'A', 'right'), ('return', 'bh'))
        self.assertEqual(trainer.lost_how(p([hit('B', 1, True), hit('A', 2, False)], [bounce('B', 0), bounce('A', -0.5)]), 'A', 'left'), ('return', 'fh'))
        rally = [hit('A', 1, True), hit('B', 2, True)]
        self.assertEqual(trainer.lost_how(p(rally + [hit('A', 3, False)]), 'A', 'right'), ('slow', None))
        self.assertEqual(trainer.lost_how(p([hit('A', 1, True), hit('B', 2, True, 11.0), hit('A', 3, False)]), 'A', 'right'), ('fast', None))
        self.assertEqual(trainer.lost_how(p(rally + [hit('A', 3, False, 13.0)]), 'A', 'right'), ('hard', None))
        self.assertEqual(trainer.lost_how(p([hit('B', 1, True)]), 'A', 'right'), ('ace', None))
        self.assertEqual(trainer.lost_how(p(rally), 'A', 'right'), ('winner', None))
        self.assertEqual(trainer.lost_how(p([]), 'A', 'right'), ('other', None))


class Watching(Logs):
    """The trainer against a stand-in Quest whose newest log grows as a match is played."""

    def setUp(self):
        self.quest = FakeQuest()
        self.ws = type('W', (), {'root': self.tmp.name})()
        self.t = trainer.Trainer(self.ws, lambda: self.quest.host)
        self.t.on = True            # on, without its own thread: the test takes the steps, on its own clock
        self.clock = 1000.0

    def tearDown(self):
        self.quest.close()

    def grow(self, name, text):
        self.quest.put('logs/' + name, text.encode('utf-8'))

    def step(self, dt=trainer.POLL):
        self.clock += dt
        return self.t.step(self.clock)

    def test_a_tip_after_each_game_and_few_reads(self):
        name = self.ai[0]
        text = self.text(name)
        cuts = game_ends(text)
        full = extract.extract_log(os.path.join(self.tmp.name, name))
        self.grow('ALL-01.01.2020.1.00.00.PM.log', 'an older log, not read')
        # switched on during the first game: the games before stay untold
        self.grow(name, text[:cuts[0] - 2000])
        self.assertEqual(self.step(), [])
        self.assertEqual(self.t.state, 'watching')
        told, reads = [], []
        for i, cut in enumerate(cuts):
            # the log grows a little at a time up to the game's end, and on a little after it
            prev = cuts[i - 1] if i else cuts[0] - 2000
            for k in range(1, 11):
                self.grow(name, text[:prev + (cut - prev) * k // 10])
                told += self.step()
            for _ in range(4):          # within the time the fewest points would take, a read comes
                self.grow(name, text[:cut + 2500])
                told += self.step(trainer.MIN_GAP)
            reads.append(self.t.reads)
        self.grow(name, text)
        told += self.step(60)
        # every game told once, in order, with its score; then each match played out, once, after its last game
        games = [t for t in told if t['kind'] == 'game']
        want = [(gi + 1, sum(p['winner'] == m['you'] for p in g['points'])) for m in full for gi, g in enumerate(m['games'])]
        self.assertEqual([(t['game'], t['you']) for t in games], want)
        self.assertEqual([t['id'] for t in told], list(range(1, len(told) + 1)))
        self.assertTrue(any(t['over'] for t in games))
        matches = [t for t in told if t['kind'] == 'match']
        played = [m for m in full if m['end'] and trainer.finished(m['games'][-1])]
        self.assertEqual(len(matches), len(played))
        for t, m in zip(matches, played):
            scores = [(sum(p['winner'] == m['you'] for p in g['points']),) for g in m['games']]
            scores = [(a, len(g['points']) - a) for (a,), g in zip(scores, m['games'])]
            self.assertEqual(t['scores'], scores)
            self.assertIn(', '.join(f'{a} to {b}' for a, b in scores), t['en'])
            self.assertTrue(t['en'].startswith('Match over: '))
            self.assertTrue(t['zh'].startswith('比賽結束：'))
            self.assertNotIn('Next game', t['en'])
            before = told.index(t) - 1      # after the match's last game (its end may be logged a read later)
            self.assertEqual((told[before]['kind'], told[before]['game']), ('game', len(m['games'])))
        # not every look reads the log: far fewer reads than looks
        looks = sum(1 for m, p, q in self.quest.requests if p == '/getListing')
        self.assertLess(self.t.reads, looks / 2)
        self.assertTrue(all(q.get('path', '').startswith('logs/' + name) for m, p, q in self.quest.requests if p == '/downloadFile'))
        self.assertEqual({m for m, _, _ in self.quest.requests}, {'GET'})
        v = self.t.view(since=told[0]['id'])
        self.assertEqual([x['id'] for x in v['tips']], [t['id'] for t in told[1:]][-trainer.KEEP:])

    def test_a_game_that_ended_just_before_the_next_match(self):
        name = self.ai[0]
        text = self.text(name)
        cuts = game_ends(text)
        full = extract.extract_log(os.path.join(self.tmp.name, name))
        last = len(full[0]['games'])            # the first match's last game, then straight into the second match
        self.grow(name, text[:cuts[last - 1] - 2000])
        self.step()
        second = text.find(trainer.START, cuts[last - 1])
        self.grow(name, text[:second + 5000])
        tips = self.step(60)
        self.assertEqual((tips[0]['game'], tips[0]['over']), (last, True))
        self.assertEqual([t['kind'] for t in tips], ['game', 'match'])

    def test_how_often_is_the_players(self):
        """With trainer_every set, the whole log is read no sooner than that, however near a game's end."""
        name = self.ai[0]
        text = self.text(name)
        cuts = game_ends(text)
        self.t.every_of = lambda: '30'
        self.assertEqual(self.t.every(), 30.0)
        self.grow(name, text[:cuts[0] - 2000])
        self.step()
        r = self.t.reads
        for k in range(1, 6):               # 25 s of growth near game point: not read again
            self.grow(name, text[:cuts[0] - 2000 + k * 300 + 2000])
            self.step(5)
        self.assertEqual(self.t.reads, r)
        self.step(6)
        self.assertEqual(self.t.reads, r + 1)
        for bad in (lambda: 'x', lambda: None, lambda: '-5'):
            self.t.every_of = bad
            self.assertIsNone(self.t.every())     # the built-in pace

    def test_online_no_tips_and_rare_reads(self):
        name = self.online[0]
        text = self.text(name)
        cuts = game_ends(text)
        self.grow(name, text[:cuts[0] - 3000])
        self.step()
        self.assertEqual(self.t.state, 'online')
        r = self.t.reads
        for c in cuts[:3]:
            self.grow(name, text[:c + 2500])
            self.assertEqual(self.step(trainer.MIN_GAP), [])
        self.assertEqual(self.t.reads, r)              # under a minute: not read again
        self.step(trainer.ONLINE_GAP)
        self.assertEqual(self.t.reads, r + 1)

    def test_unreachable_and_switching(self):
        self.quest.close()
        with self.assertRaises(trainer.fetch.QuestUnreachable):
            self.step()
        self.t.on = False
        v = self.t.set(True)
        self.assertTrue(v['on'])
        self.assertEqual(self.t.set(False)['state'], 'off')
        self.t.thread.join(10)
        self.assertFalse(self.t.thread.is_alive())

    def test_switching_to_the_state_it_is_in(self):
        """A second Stop, or a tab that missed another tab's switch, changes nothing and does not lock the trainer up
        (set() used to call view() inside the lock view() takes)."""
        self.t.on = False
        got = []
        for on in (False, False):
            th = threading.Thread(target=lambda on=on: got.append(self.t.set(on)), daemon=True)
            th.start()
            th.join(5)
            self.assertFalse(th.is_alive(), 'set() locked up')
        self.assertEqual([v['state'] for v in got], ['off', 'off'])
        self.assertTrue(self.t.lock.acquire(timeout=1))
        self.t.lock.release()
        self.quest.close()
        on = self.t.set(True)
        self.assertTrue(on['on'])
        th = threading.Thread(target=lambda: got.append(self.t.set(True)), daemon=True)
        th.start()
        th.join(5)
        self.assertFalse(th.is_alive(), 'set() locked up')
        self.assertTrue(got[-1]['on'])
        self.t.set(False)
        self.t.thread.join(10)


if __name__ == '__main__':
    unittest.main()
