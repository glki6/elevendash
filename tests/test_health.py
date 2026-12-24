"""The warning for logs that do not read as expected (a game update that changed the log format)."""
import contextlib
import io
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'src'))
from elevendash import cli, extract, health, sample  # noqa: E402


class Health(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.logs = os.path.join(cls.tmp.name, 'logs')
        cls.names = sample.write_logs(cls.logs)
        with open(os.path.join(cls.logs, cls.names[0]), encoding='utf-8') as f:
            cls.text = f.read()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def found(self, old, new):
        """The problems of the first log after a line of the game's changed its wording."""
        self.assertIn(old, self.text)
        path = os.path.join(self.tmp.name, 'changed.log')
        with open(path, 'w', encoding='utf-8') as f:
            f.write(self.text.replace(old, new))
        return health.check_log(path, extract.extract_log(path))

    def test_usual_logs_have_nothing_to_report(self):
        for name in self.names:
            path = os.path.join(self.logs, name)
            self.assertEqual(health.check_log(path, extract.extract_log(path)), [])
        self.assertEqual(health.advice({}), [])

    def test_match_start_reworded(self):
        got = self.found('[matchRunning] from [False] to [True]', '[matchRunning] changed [False] -> [True]')
        self.assertEqual(len(got), 1)
        self.assertIn('no match was found', got[0])

    def test_score_line_reworded(self):
        got = self.found('updating gameScore side', 'gameScore update, side')
        self.assertTrue(any('no points' in s for s in got), got)

    def test_contact_block_reworded(self):
        got = self.found('pongGameCollisionType', 'collisionKind')
        self.assertTrue(any('have no shots' in s for s in got), got)

    def test_state_after_hit_gone(self):
        got = self.found('postCollisionState:', 'stateAfter:')
        self.assertTrue(any('after a hit is missing' in s for s in got), got)
        said = health.pairs({'a.log': got, 'b.log': []})
        self.assertEqual(list(said), ['a.log'])
        self.assertTrue(all(x['en'] and x['zh'] and x['zh'] != x['en'] for x in said['a.log']), said)

    def test_state_gone_for_one_kind_of_hit(self):
        """The AI's rally shots alone: too few of all hits for a count over the whole log to notice."""
        lines, out = self.text.split(chr(10)), []
        for i, line in enumerate(lines):
            after = next((x for x in lines[i:i + 8] if 'pongGameCollisionType' in x), '')
            out.append(line.replace('postCollisionState:', 'stateAfter:') if after.endswith(' HitB') else line)
        path = os.path.join(self.tmp.name, 'one-kind.log')
        with open(path, 'w', encoding='utf-8') as f:
            f.write(chr(10).join(out))
        (got,) = health.check_log(path, extract.extract_log(path))
        self.assertIn("of the AI's rally shots", got)

    def test_a_match_left_before_the_ai_played_a_ball_is_not_reported(self):
        """0.477 says the level only as the AI plays; a match quit before that is not counted anyway."""
        path = os.path.join(self.tmp.name, 'left.log')
        lines = self.text.split(chr(10))
        level = next(i for i, x in enumerate(lines) if 'Difficulty:' in x)
        start = next(i for i, x in enumerate(lines) if 'adding a round' in x)
        with open(path, 'w', encoding='utf-8') as f:
            f.write(chr(10).join(lines[:level] + lines[level + 1:start + 1] + lines) )
        found = extract.extract_log(path)
        self.assertIsNone(found[0]['difficulty'])
        self.assertEqual(health.check_log(path, found), [])

    def changed_lines(self, how):
        """The problems of the first log with each score line passed through how(i, line) -> [lines]."""
        out, i = [], 0
        for line in self.text.split(chr(10)):
            if health.SCORE in line:
                out += how(i, line)
                i += 1
            else:
                out.append(line)
        path = os.path.join(self.tmp.name, 'scores.log')
        with open(path, 'w', encoding='utf-8') as f:
            f.write(chr(10).join(out))
        return extract.extract_log(path), health.check_log(path, extract.extract_log(path))

    def test_every_point_counted_twice(self):
        # what an online log of one game version reads as: each score line twice, so a shotless copy of each point
        ms, got = self.changed_lines(lambda i, line: [line, line])
        points = [p for m in ms for g in m['games'] for p in g['points']]
        copies = sum(1 for p in points if not p['hits'])
        self.assertGreater(copies, 20)
        said = [s for s in got if 'did not change the score' in s]
        self.assertEqual(len(said), 1, got)
        self.assertIn('none of them has a shot', said[0])
        self.assertIn('counted twice', said[0])
        self.assertFalse(any('have no shots' in s and 'did not change' not in s for s in got), got)    # said once
        still, bare, jumps = health.follow_on([g for m in ms for g in m['games']])
        games = sum(len(m['games']) for m in ms)
        self.assertEqual((bare, jumps), (still, 0))
        self.assertEqual(still, copies - games)         # every copy but each game's last is followed by its point

    def test_points_lost_between_others(self):
        ms, got = self.changed_lines(lambda i, line: [] if i % 9 == 4 else [line])
        self.assertTrue(any('the score jumps' in s for s in got), got)
        self.assertFalse(any('did not change the score' in s for s in got), got)

    def test_one_odd_point_is_not_reported(self):
        ms, got = self.changed_lines(lambda i, line: [line, line] if i == 5 else [line])
        self.assertEqual(health.follow_on([g for m in ms for g in m['games']])[0], 1)
        self.assertFalse(any('did not change the score' in s for s in got), got)

    def test_opponent_not_recognised(self):
        got = self.found('against AI', 'versus the computer')
        self.assertTrue(any('neither against the AI nor online' in s for s in got), got)

    def test_build_says_so_and_goes_on(self):
        ws = os.path.join(self.tmp.name, 'ws')
        with contextlib.redirect_stdout(io.StringIO()):
            cli.main(['init', ws])
        os.makedirs(os.path.join(ws, 'logs'), exist_ok=True)
        for name in self.names[1:]:
            with open(os.path.join(self.logs, name), encoding='utf-8') as f, \
                    open(os.path.join(ws, 'logs', name), 'w', encoding='utf-8') as g:
                g.write(f.read())
        with open(os.path.join(ws, 'logs', self.names[0]), 'w', encoding='utf-8') as g:
            g.write(self.text.replace('postCollisionState:', 'stateAfter:'))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cli.main(['--dir', ws, 'build'])
        self.assertEqual(code, 0)
        said = out.getvalue()
        self.assertIn('Warning: some logs did not read as expected', said)
        self.assertIn(self.names[0], said)
        self.assertNotIn(self.names[1] + ':', said)
        self.assertTrue(os.path.exists(os.path.join(ws, 'build', 'matches.json')))


if __name__ == '__main__':
    unittest.main()
