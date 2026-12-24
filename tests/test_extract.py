"""Reading an online match: the opponent's tosses and hits come from the messages their game sent."""
import math
import os
import sys
import tempfile
import unittest
import datetime as dt

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'src'))
from elevendash import extract, health, names, sample  # noqa: E402

TY = sample.TABLE_Y
SERVE = ((0.25, 1.0, -1.8), (-0.5, -0.6, 4.5), (9970.0, 1475.0, 23.0))     # the opponent's serve: pos, vel, rrate


def remote(log, t, kind, pos, vel, rr=(0.0, 0.0, 0.0)):
    log.say(t, f'[MPMatch]Received ball {kind} from opponent: pos:{sample.vec(pos)} vel:{sample.vec(vel)} rrate:{sample.vec(rr)}')


def online_log(path):
    """Two points of an online match, you on side B: the opponent serves the first and you win it; you serve the
    second and lose it. Around them: what the game also sends that is not a shot."""
    log = sample.Log(dt.datetime(2026, 2, 1, 20, 0, 0))
    log.say(1, '[Match] MoveUserIntoPosition(TableSideB)')
    log.say(2, '[GameState] [matchRunning] from [False] to [True]')
    log.say(2, '[Match] adding a round')
    remote(log, 2.1, 'hit', (0, -10, 0), (0, 0, 0))                          # a ball at rest out of play
    remote(log, 3.0, 'hit', (0.2, 0.8, -0.76), (0.1, 0.4, 0.2), (90, 0, 0))     # playing with the ball before the toss
    remote(log, 4.0, 'toss', (0.3, 1.1, -1.6), (0.0, 2.5, 0.0))
    remote(log, 4.6, 'hit', *SERVE)
    remote(log, 4.6, 'hit', *SERVE)                                             # logged twice
    log.contact(4.8, 'TableA', (0.2, TY, -0.9), sender='BallA')
    log.contact(5.2, 'TableB', (0.1, TY, 0.8), sender='BallA')
    log.contact(5.5, 'HitB', (0.1, 1.0, 1.6), (0.3, 0.8, -6.0), (-3000.0, 0.0, 200.0), 'PaddleB')
    log.contact(6.0, 'TableA', (0.2, TY, -0.7), sender='BallB')
    log.say(7.0, '[Score] updating gameScore side B from 0 to 1')
    remote(log, 7.2, 'hit', (0.4, 1.0, -1.7), (0.2, 0.5, 5.0), (100, 0, 0))      # a shot sent after the point was given
    log.contact(9.0, 'TossB', (-0.2, 1.4, 1.6), (0.0, 2.6, 0.0), game_time=0)
    log.contact(9.6, 'HitB', (-0.2, 1.0, 1.65), (0.1, -0.5, -5.0), (1500.0, 0.0, 0.0), 'PaddleB')
    log.contact(9.8, 'TableB', (-0.2, TY, 0.9), sender='BallB')
    log.contact(10.2, 'TableA', (-0.2, TY, -0.9), sender='BallB')
    remote(log, 10.5, 'hit', (-0.2, 0.96, -1.4), (0.3, 2.0, 4.4), (2359.0, -729.0, -414.0))
    log.contact(10.9, 'TableB', (-0.1, TY, 0.5), sender='BallA')
    log.say(11.5, '[Score] updating gameScore side A from 0 to 1')
    log.say(12, '[GameState] [matchRunning] from [True] to [False]')
    with open(path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(log.lines) + '\n')


class Online(unittest.TestCase):
    def test_opponent_shots(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, 'ALL-02.01.2026.8.00.00.PM.log')
            online_log(path)
            (m,) = extract.extract_log(path)
        self.assertFalse(m['ai'])
        self.assertEqual(m['you'], 'B')
        p1, p2 = m['games'][0]['points']

        self.assertEqual([h['side'] for h in p1['hits']], ['A', 'B'])
        self.assertEqual((p1['server'], p1['toss']['side'], p1['winner']), ('A', 'A', 'B'))
        sv = p1['hits'][0]
        self.assertTrue(sv['serve'] and sv['ok'])
        self.assertAlmostEqual(sv['speed'], math.hypot(*SERVE[1]), places=3)
        self.assertAlmostEqual(sv['spin'], math.hypot(*SERVE[2]) / 360, places=3)
        self.assertAlmostEqual(sv['top'], extract.top_back(SERVE[1], SERVE[2]), places=3)
        self.assertTrue(p1['hits'][1]['ok'] and p1['hits'][1]['win'])

        self.assertEqual([h['side'] for h in p2['hits']], ['B', 'A'])
        self.assertEqual((p2['server'], p2['winner']), ('B', 'A'))
        self.assertTrue(p2['hits'][1]['ok'] and p2['hits'][1]['win'])
        self.assertEqual(p2['hits'][1]['shot'], 'Drive')


class CutLog(unittest.TestCase):
    def test_a_log_cut_halfway_through_a_line(self):
        """A copy taken while the game writes the log can end halfway through a line. That line is left for the next
        import and everything before it is read; a cut score, level or collision line used to raise, and the whole
        log was left out of the build."""
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, 'ALL-02.01.2026.8.00.00.PM.log')
            online_log(path)
            with open(path, encoding='utf-8') as f:
                text = f.read()
        name = os.path.basename(path)
        whole = extract.extract_log(name, text=text)
        score = text.rindex('updating gameScore side A from 0 to 1')
        for cut in ('updating gameScore side A from 0 to', 'updating gameScore side'):
            (m,) = extract.extract_log(name, text=text[:score + len(cut)])
            self.assertEqual(len(m['games'][0]['points']), 1)       # the second point's score is not in yet
        stamp = text[text.rindex('\n', 0, len(text) - 1) + 1:].split(' ')[0]
        for tail in ('[AI]Difficulty:', '[Physics-BallCollisions]MyCollision:\n\tgameTime:'):
            self.assertEqual(extract.extract_log(name, text=f'{text}{stamp} {tail}'), whole)
        self.assertEqual(extract.extract_log(name, text=text.rstrip('\n')), extract.extract_log(name, text=text[:text.rindex('\n', 0, len(text) - 1) + 1]))


# One of the AI's serves as an older game version logged it whole: the ball at the bat, its velocity and rotation rate
# off it, and its first bounce (where, and its velocity and rotation rate as it arrived).
AI_SERVE = ((-0.0448593, 1.0642122, 1.4226547), (0.3315319, -1.1820740, -5.8751130), (-17279.3203, 0.0, -975.0698))
AI_BOUNCE = ((-0.0009044, 0.7786086, 0.6437258), (0.2876301, -2.7968209, -5.0971265), (-17279.3203, 0.0, -975.0698))
LEVEL_SAID = '[AIAnimation][AI]: AI Difficulty level:{}  AI reducedMistake:False'


def block(log, t, kind, pos, vel, rr, sender):
    """A contact with no physics block before it: the ball only as it arrived."""
    log.say(t, '[GameLogic]0-0 : MyCollision: ')
    log.lines += [f'\t gameTime:{t:.4f}', f'\t position:{sample.vec(pos)}', f'\t velocity:{sample.vec(vel)}',
                  f'\t rotationRate:{sample.vec(rr)}', f'\t relativeSender:{sender}', f'\t pongGameCollisionType:{kind}']


def log_0_477(path, levels=(100,), bounce=True, first=True):
    """Matches against the AI as game version 0.477 logs them, one per level: the level is said only as the AI plays a
    ball, and the state of the AI's serve off its bat is not logged. Each match is one point, the AI serving. bounce:
    whether the serve bounced (else it went into the net); first: whether its first bounce was logged. Practice against
    a level 80 AI comes before the first."""
    log = sample.Log(dt.datetime(2026, 12, 23, 21, 0, 0))
    log.say(1, LEVEL_SAID.format(80))
    for i, level in enumerate(levels):
        t = 10 + 20 * i
        log.say(t, '[Replay]Entering OnSingleMatchActivityStarted against AI but server doesn\'t allow auto recording of AI matches')
        log.say(t, '[RoomPosition]calling MoveUserIntoPosition(TableSideA, lateral:0)')
        log.say(t, '[GameLogic]Changing [matchRunning] from [False] to [True] from changeIndex:3')
        log.say(t, '[Activity]StartGame called with !gameIsContinuing ..and thus adding a round')
        block(log, t + 1, 'TossB', (-0.0448593, 0.9585800, 1.4226547), (0, 3.5543084, 0), (0, 0, 0), 'SideB')
        block(log, t + 1.665, 'HitB', AI_SERVE[0], (0, -3.0313029, 0), (0, 0, 0), 'SideB')
        if bounce:
            if first:
                block(log, t + 1.805, 'TableB', *AI_BOUNCE, 'SideB')
            block(log, t + 2.205, 'TableA', (0.1092833, 0.7786089, -1.3089211), (0.2346432, -2.3490086, -4.1581383),
                  (-15673.0430, 0.0, -884.4277), 'SideB')
            log.contact(t + 2.33, 'HitA', (0.1413641, 0.9563338, -1.8774251), (0.1375786, 1.4564729, 6.6272621),
                        (15816.4922, 1320.9149, -561.6647), 'SideB')
            log.say(t + 2.34, LEVEL_SAID.format(level))
        else:
            block(log, t + 1.9, 'Net', (0.02, 0.85, 0.0), (0.2, -2.0, -4.0), (-17279.3203, 0.0, -975.0698), 'SideB')
        log.say(t + 4, '[Info]updating gameScore side B from 0 to 1')
        log.say(t + 5, '[GameLogic]Changing [matchRunning] from [True] to [False] from changeIndex:9')
    with open(path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(log.lines) + '\n')


class Game0477(unittest.TestCase):
    """Game version 0.477 (2026-12-23) stopped logging two things: the level as it is set, and the AI's serve off its bat."""
    def read(self, **kw):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, 'ALL-12.23.2026.9.00.00.PM.log')
            log_0_477(path, **kw)
            found = extract.extract_log(path)
            return found, health.check_log(path, found)

    def test_each_match_has_the_level_the_ai_played_it_at(self):
        found, problems = self.read(levels=(100, 90))
        self.assertEqual([(m['ai'], m['difficulty']) for m in found], [(True, 100), (True, 90)])
        self.assertEqual(problems, [])

    def test_each_match_says_which_ai_it_was_against(self):
        """The settings as they stood when the match began; a log from before there were two AIs says nothing."""
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, 'ALL.log')
            log_0_477(path, levels=(100, 100, 100))
            with open(path, encoding='utf-8') as f:
                text = f.read()
        says = '[12/23/2026 21:00:00][1,1] [Settings]AISettings notnull:\n{{\n  "version":"4",\n  "useLegacyAI":"{}",\n}}\n'.format
        begins = [i for i in range(len(text)) if text.startswith('Changing [matchRunning] from [False] to [True]', i)]
        ends = [text.index('\n', i) + 1 for i in begins]
        lines = [text.rfind('\n', 0, i) + 1 for i in begins]
        self.assertEqual([m['legacyAI'] for m in extract.extract_log('ALL.log', text=text)], [None] * 3)
        # as the game starts: the new AI. Changed to the old one after the first match began: the second is against that
        changed = says('False') + text[:ends[0]] + says('True') + text[ends[0]:lines[2]] + says('False') + text[lines[2]:]
        self.assertEqual([m['legacyAI'] for m in extract.extract_log('ALL.log', text=changed)], [False, True, False])

    def test_each_match_has_the_patch_the_log_says_on_its_first_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, 'ALL.log')
            log_0_477(path)
            with open(path, encoding='utf-8') as f:
                text = f.read()
        said = '[12/23/2026 21:00:00]Beginning of log "ALL" Full filename: ALL-12.23.log -- application version -- 0.477.40\n'
        self.assertEqual([m['patch'] for m in extract.extract_log('ALL.log', text=said + text)], ['0.477.40'])
        self.assertEqual([m['patch'] for m in extract.extract_log('ALL.log', text=text)], [None])

    def test_the_ai_serve_is_read_from_its_first_bounce(self):
        ((m,), _) = self.read()
        p = m['games'][0]['points'][0]
        serve, hit = p['hits'][0], p['track'][1]
        self.assertTrue(serve['serve'] and serve['ok'])
        self.assertEqual(hit['rr'], AI_SERVE[2])                                    # spin does not change in flight
        self.assertAlmostEqual(serve['spin'], math.hypot(*AI_SERVE[2]) / 360, places=6)
        self.assertLess(math.dist(hit['vel'], AI_SERVE[1]), 0.11)
        self.assertAlmostEqual(serve['speed'], math.hypot(*AI_SERVE[1]), delta=0.1)
        self.assertAlmostEqual(serve['top'], extract.top_back(AI_SERVE[1], AI_SERVE[2]), delta=0.1)
        names.describe_point(p)
        self.assertEqual((serve['measured'], serve['kind']), (True, 'T'))

    def test_an_online_match_after_one_against_the_ai_is_online(self):
        """The game also says "against AI" as such a match ends, which made the next match one against the AI."""
        with tempfile.TemporaryDirectory() as tmp:
            ai, online = os.path.join(tmp, 'ai.log'), os.path.join(tmp, 'online.log')
            log_0_477(ai)
            online_log(online)
            with open(ai, encoding='utf-8') as f, open(online, encoding='utf-8') as g:
                ended = '[12/23/2026 21:00:16][16000,1152] [Replay]Entering OnSingleMatchActivityEnded against AI but server'
                text = f.read() + ended + '\n' + g.read()
        self.assertEqual([(m['ai'], m['difficulty'], m['legacyAI']) for m in extract.extract_log('ALL.log', text=text)],
                         [(True, 100, None), (False, None, None)])

    def test_a_serve_whose_first_bounce_is_not_known_is_not_measured(self):
        """Into the net, or only its second bounce logged, which has changed its spin."""
        for kw in ({'bounce': False}, {'first': False}):
            ((m,), _) = self.read(**kw)
            p = m['games'][0]['points'][0]
            names.describe_point(p)
            self.assertEqual((p['hits'][0]['measured'], p['hits'][0]['kind']), (False, None), kw)

    def test_a_contact_with_no_place_leaves_the_log_readable(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, 'ALL.log')
            log_0_477(path)
            with open(path, encoding='utf-8') as f:
                text = f.read()
        for contact in (AI_SERVE, AI_BOUNCE):
            line = f'\t position:{sample.vec(contact[0])}\n'
            self.assertIn(line, text)
            (m,) = extract.extract_log('ALL.log', text=text.replace(line, ''))
            self.assertEqual(len(m['games'][0]['points']), 1)

    def test_a_ball_that_turned_on_its_way_is_not_flown_back(self):
        """So slow and with so much spin that, flown back, it turns around long before the bat."""
        self.assertIsNone(extract.flown_from((0, 0.7786, 0.5), (0, -3, -0.001), (18000, 0, 0), 1.4))


if __name__ == '__main__':
    unittest.main()
