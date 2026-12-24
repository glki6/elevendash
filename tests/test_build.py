"""The whole path on generated logs: parse, build every dataset, write the dashboard, print the report."""
import contextlib
import io
import json
import math
import os
import re
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'src'))
from elevendash import cli, extract, i18n, sample, voice  # noqa: E402


class Build(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.ws = os.path.join(cls.tmp.name, 'demo')
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            cls.code = cli.main(['demo', cls.ws])
        cls.printed = out.getvalue()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def rows(self, name):
        with open(os.path.join(self.ws, 'build', name + '.json'), encoding='utf-8') as f:
            return json.load(f)['rows']

    def test_demo_ran(self):
        self.assertEqual(self.code, 0, self.printed)
        self.assertIn('ALL TIME', self.printed)

    def test_parse(self):
        logs = sorted(os.listdir(os.path.join(self.ws, 'logs')))
        self.assertEqual(len(logs), len(sample.SESSIONS) + len(sample.ONLINE))
        for name, (level, count) in zip(logs, sample.SESSIONS):
            ms = extract.extract_log(os.path.join(self.ws, 'logs', name))
            self.assertEqual(len(ms), count)
            for m in ms:
                self.assertTrue(m['ai'])
                self.assertEqual(m['difficulty'], level)
                self.assertEqual(m['hand'], 'right')
                wins = [g['score'][0] > g['score'][1] for g in m['games']]
                self.assertEqual(max(wins.count(True), wins.count(False)), 2)
                for g in m['games']:
                    a, b = g['score']
                    self.assertTrue(max(a, b) >= 11 and abs(a - b) >= 2, g['score'])
                    for p in g['points']:
                        self.assertTrue(p['hits'])
                        self.assertEqual(p['hits'][0]['shot'], 'Serve')

    def test_datasets(self):
        sessions = self.rows('sessions')
        self.assertEqual(len(sessions), len(sample.SESSIONS))
        self.assertEqual(sum(s['matches'] for s in sessions), sum(n for _, n in sample.SESSIONS))
        self.assertEqual(sorted({s['level'] for s in sessions}), [75, 100])
        months = sorted(f[:-5] for f in os.listdir(os.path.join(self.ws, 'build')) if f.startswith('replay'))
        self.assertTrue(months and all(re.fullmatch(r'replay_\d{4}_\d\d', m) for m in months), months)
        replay = [r for m in months for r in self.rows(m)]
        self.assertTrue(replay)
        online = {m['key'] for m in self.rows('matches') if m['vs'] != 'AI'}
        for m in months:                    # one file a month, each holding only its own month's points
            self.assertEqual({'replay_' + r['key'][:7].replace('-', '_') for r in self.rows(m)}, {m})
        self.assertTrue({r['key'] for r in replay} <= {p['key'] for p in self.rows('points')})
        for r in replay:                    # the 3D view's numbers: velocity arriving at every contact; leaving, and spin, on a hit
            ev = [e.split(',') for e in r['track'].split(';')]
            self.assertEqual(ev[0][0], 'h')
            for e in ev:
                self.assertEqual(len(e), {'h': 19, 'x': 5}.get(e[0], 8), r['track'])
                if e[0] == 'h':
                    vx, vy, vz = (int(x) / 10 for x in e[13:16])
                    self.assertAlmostEqual(math.hypot(vx, vy, vz), int(e[6]) / 10, delta=0.2)      # the logged speed
                    # an online opponent's hit comes from their game: it says how the ball left, not how it arrived
                    theirs = e[5] == 'a' and r['key'].split('|')[0] in online
                    self.assertTrue(e[16] != '' and (theirs or e[10] != ''), r['key'])
            ts = [int(e[4]) for e in ev]
            self.assertEqual(ts, sorted(ts))
        # the shot explorer: every shot of yours once, agreeing with the match totals
        sums = {r['key']: r for r in self.rows('match_sums')}
        points = {r['key'] for r in self.rows('points')}
        self.assertTrue(self.rows('shots'))
        curves = {}         # the sidespin letter of the ball that came (names.curve): the demo's players both use some
        online = {r['key'] for r in self.rows('matches') if r['vs'] != 'AI'}
        curves_h = {}       # the same over the online matches alone
        mine = {}           # the sidespin of your own shots (sk)
        for row in self.rows('shots'):
            n = {}
            recs = [s.split(',') for s in row['s'].split(';')]
            self.assertEqual(row['n'], len(recs))
            for a in recs:
                self.assertEqual(len(a), 27, a)
                self.assertIn(a[26], ('lLrRn-' if a[3] != 'X' else ['']), a)     # your shot's sidespin, as you see it
                if a[26]:
                    mine[a[26]] = mine.get(a[26], 0) + 1
                self.assertIn(a[23], 'BbtT-', a)                    # the shot's spin kind (names.py)
                if a[3] in 'DLPC':                                  # the stroke follows from the kind
                    self.assertIn(a[23], {'D': 't', 'L': 'T', 'P': 'Bb', 'C': 'Bb'}[a[3]], a)
                self.assertEqual(a[21] == '', a[22] == '', a)       # where your shot landed: both or neither
                self.assertTrue(a[21] == '' or (a[4] == '1' and int(a[22]) > 0), a)     # only a shot that landed, on the far half
                self.assertEqual(a[20] == '', a[3] == 'X', a)       # where you met it: every shot you hit
                self.assertTrue(a[3] != 'X' or a[19] == '', a)
                self.assertTrue(a[19] == '' or -900 <= int(a[19]) <= 900, a)    # the angle off your bat, tenths of a degree
                self.assertIn(row['key'] + '|' + a[0].replace('.', '|'), points)
                self.assertIn(a[2], 'SRA')
                self.assertEqual(a[5] == '', a[4] == '1', a)        # a miss says how, a shot that landed does not
                self.assertEqual(a[3] == 'X', a[5] == 'x', a)       # a ball you did not reach
                self.assertEqual(len(a[18]), 0 if a[2] == 'S' else 5, a)
                if a[18]:
                    curves[a[18][4]] = curves.get(a[18][4], 0) + 1
                    if row['key'] in online:
                        curves_h[a[18][4]] = curves_h.get(a[18][4], 0) + 1
                if a[3] != 'X':
                    n[a[2]] = n.get(a[2], 0) + 1
                    n[a[2] + 'ok'] = n.get(a[2] + 'ok', 0) + int(a[4])
            t = sums[row['key']]
            g = lambda k: n.get(k, 0)
            self.assertEqual([g('S'), g('R'), g('R') + g('A'), g('Sok'), g('Rok'), g('Rok') + g('Aok')],
                             [t['serves'], t['ret'], t['rally'], t['servesOk'], t['retOk'], t['rallyOk']])
        # light (lower case) and heavy (upper case) sidespin both ways, none, in all the matches and online alone
        self.assertTrue(all(curves.get(c) for c in 'bBfFn') and set(curves) <= set('bBfFn-'), curves)
        self.assertTrue(all(curves_h.get(c) for c in 'bBfF'), curves_h)
        self.assertTrue(all(mine.get(c) for c in 'lLrRn'), mine)
        sv = self.rows('serves')      # each serve's sidespin as its server sees it; the demo's serves carry some
        self.assertTrue(sv and all(r['sk'] in ('l', 'L', 'r', 'R', 'n', '-') for r in sv))
        self.assertTrue({r['sk'] for r in sv} & set('lLrR'))
        # sidespin: the demo's players put some on, so both tables split by it on both sides (the game's AI puts none)
        for name in ('serve_flow', 'serve_flow_h'):
            flow = self.rows(name)
            for who, letters in (('recv', 'nbBfF'), ('serve', 'nlLrR')):
                curves = [r for r in flow if r['who'] == who and r['group'] == 'curve']
                self.assertTrue(len({r['value'] for r in curves}) >= 2 and all(r['value'] in letters and r['n'] >= 30 for r in curves), (name, who))
                self.assertTrue(all(r['label'] for r in curves))
        for name in ('shot_groups', 'shot_groups_h'):
            self.assertTrue(any(r['curve'] in ('bB', 'fF') for r in self.rows(name)), name)
        for r in self.rows('shot_groups') + self.rows('shot_groups_h'):
            self.assertIn(r['scope'], ('recent', 'all'))
            self.assertTrue(r['n'] >= 30 and r['rate'] >= r['usual'] and r['extra'] > 0 and isinstance(r['clear'], bool) and r['id'], r)
            self.assertTrue(r['failed'] >= r['net'] + r['long'] + r['wide'] + r['unreached'], r)
            self.assertTrue(r['label'] and r['label_zh'])
            self.assertIn(r['came'], ('', 'CP'), r)          # chops and pushes: by spin kind alone, with no side or speed
            self.assertIn(r['curve'], ('n', 'bB', 'fF') if not r['came'] else ('',), r)       # sidespin: the way it curves
            if r['came']:
                self.assertEqual((r['role'], r['side'], r['pace']), ('A', '', ''), r)
                self.assertIn(r['spin'], ('B', 'b'), r)
        # form: the rolling shares are the plain shares over the last matches at the level, inside their ranges
        ms = [r for r in self.rows('matches') if r['vs'] == 'AI']
        form = self.rows('form')
        self.assertEqual(len(form), len(ms))
        for r in form:
            at = [m for m in ms if m['level'] == r['level']]
            self.assertEqual(at[r['i'] - 1]['key'], r['key'])
            for w in (10, 20, 50):
                last = at[r['i'] - w:r['i']] if r['i'] >= w else []
                if not last:
                    self.assertIsNone(r[f'm{w}'])
                    continue
                self.assertAlmostEqual(r[f'm{w}'], 100 * sum(m['result'] == 'Won' for m in last) / w, delta=0.06)
                self.assertAlmostEqual(r[f'p{w}'], 100 * sum(m['pointsWonN'] for m in last) / sum(m['points'] for m in last), delta=0.06)
                for f in ('m', 'p'):
                    self.assertTrue(0 <= r[f'{f}{w}lo'] <= r[f'{f}{w}'] <= r[f'{f}{w}hi'] <= 100, r)
        for r in self.rows('session_shape'):
            self.assertTrue(r['matches'] >= 5 and r['lo'] <= r['diff'] <= r['hi'], r)
            self.assertEqual(r['move'], 1 if r['lo'] > 0 else -1 if r['hi'] < 0 else 0, r)     # coloured when the range clears zero
            self.assertAlmostEqual(r['diff'], r['rate'] - r['rest'], delta=0.11)
        self.assertTrue(all(r['text'] and r['text_zh'] for r in self.rows('form_notes')))
        # the training plan (its items, history and ball machine presets are test_planbuild.py's): the plan's level and
        # recent window are in plan_window, one row, whether or not the plan has an item
        (window,) = self.rows('plan_window')
        self.assertEqual((window['level'], window['key']), (100, 'window'))
        self.assertEqual(window['items'], len(self.rows('plan')))
        self.assertEqual(window['recentSessions'], len({s['key'] for s in sessions if s['level'] == 100 and s['key'] >= window['recentSince']}))
        main = next(r for r in self.rows('findings') if r['key'] == 'main')
        self.assertEqual(main['level'], 100)                    # the level of the latest sessions
        self.assertTrue(0.3 < main['shotSecs'] < 1.5)
        for name in os.listdir(os.path.join(self.ws, 'build')):
            if not name.endswith('.json'):              # parsed.sqlite: what each log reads as, not a dataset
                continue
            with open(os.path.join(self.ws, 'build', name), encoding='utf-8') as f:
                for row in json.load(f)['rows']:          # flat rows only: hosts may turn nested values into text
                    self.assertFalse([k for k, v in row.items() if isinstance(v, (list, dict))], name)

    def test_points_end_as_insights_count_them(self):
        """How points end: the page puts each point in a row (its Replay) from who won it, its ending and its number of
        shots; each row's points are as many as the bar's count (insights n), at every level and online."""
        def end_of(p):
            e, h = p['ending'], p['hits']
            if p['won']:
                return ('ace' if h == 1 else 'winner') if e == 'your winner' else \
                    ('aiServeMiss' if h == 1 else 'aiReturnMiss' if h == 2 else 'aiMiss') if e == 'AI error' else 'other'
            return ('serveMiss' if h == 1 else 'returnMiss' if h == 2 else 'rallyMiss') if e == 'your error' else \
                ('aiAce' if h == 1 else 'aiWinner') if e == 'AI winner' else 'other'
        level = {m['key']: m['level'] for m in self.rows('matches')}
        got = {}
        for p in self.rows('points'):
            k = f"{level[p['match']]}|{'won' if p['won'] else 'lost'}|{end_of(p)}"
            got[k] = got.get(k, 0) + 1
        checked = 0
        for suffix in ('', '_h'):
            for r in self.rows('insights' + suffix):
                if r['topic'] in ('lost', 'won') and r['item'] not in ('yourMisses', 'aiOutright'):
                    self.assertEqual(got.get(r['key'], 0), r['n'], r['key'])
                    checked += 1
        self.assertGreater(checked, 20)

    def test_sidespin_finding(self):
        """The sidespin finding, on both sides: your rally shots with heavy sidespin against those with light or none hit at
        the same speeds (the light-or-none landing rate in each speed band, weighted by the heavy shots in it; a band with
        fewer than 10 light-or-none shots left out), and a headline that follows from its numbers."""
        from elevendash import names
        for suffix in ('', '_h'):
            fs = self.rows('findings' + suffix)
            main = next(r for r in fs if r['key'] == 'main')
            f = next((r for r in fs if r['key'] == 'sidespin'), None)
            self.assertIsNotNone(f, suffix)          # the demo's players put sidespin on, heavy and light
            self.assertTrue(0 < f['n'] <= f['nAll'], suffix)      # the shots it compared, of all it had
            keys = {m['key'] for m in self.rows('matches') if (m['vs'] == 'AI') == (suffix == '') and m['level'] == main['level']}
            H, O = {}, {}
            for row in self.rows('shots'):
                if row['key'] not in keys:
                    continue
                for s in row['s'].split(';'):
                    a = s.split(',')
                    if a[2] == 'A' and a[26] in ('l', 'L', 'r', 'R', 'n'):
                        c = (H if a[26] in 'LR' else O).setdefault(names.band(int(a[6]) / 10, names.SPEED_EDGES), [0, 0])
                        c[0] += 1
                        c[1] += int(a[4])
            bands = [b for b in H if b in O and O[b][0] >= 10]
            hn = sum(H[b][0] for b in bands)
            self.assertGreaterEqual(hn, 50, suffix)
            self.assertAlmostEqual(f['bar1'], 100 * sum(H[b][1] for b in bands) / hn, delta=0.051)
            self.assertAlmostEqual(f['bar2'], 100 * sum(H[b][0] * O[b][1] / O[b][0] for b in bands) / hn, delta=0.051)
            self.assertIn(f'({hn:,} shots)', f['text'])
            if f['flat']:
                self.assertIn('no clear difference', f['title'])
            else:
                self.assertGreaterEqual(abs(f['bar2'] - f['bar1']), 3)
                self.assertIn('less' if f['bar2'] > f['bar1'] else 'more', f['title'])

    def test_match_sums(self):
        """Each match's sums give back its 11hero metrics, and added up over a session they give the session's rates
        (the page adds them up over the matches picked)."""
        from elevendash.metrics import SUMS, from_sums
        matches, sums = self.rows('matches'), self.rows('match_sums')
        self.assertEqual([m['key'] for m in matches], [s['key'] for s in sums])
        for m, s in zip(matches, sums):
            self.assertEqual((s['pts'], s['won']), (m['points'], m['pointsWonN']))
            self.assertEqual(sum(s[f'e{i}'] for i in range(5)), s['pts'])
            for side in ('you_', 'ai_'):
                one = {k[len(side):]: v for k, v in s.items() if k.startswith(side)}
                for name in SUMS:
                    want, got = m[side + name], from_sums(one, name)
                    if want is None:
                        self.assertIsNone(got, name)
                    else:
                        self.assertAlmostEqual(got, want, delta=0.051, msg=f'{m["key"]} {side}{name}')
        by = {s['key']: s for s in sums}
        for ses in self.rows('sessions'):
            t = {}
            for m in matches:
                if m.get('session') == ses['key'] and m['vs'] == 'AI':
                    for k, v in by[m['key']].items():
                        if k != 'key':
                            t[k] = t.get(k, 0) + v
            self.assertAlmostEqual(100 * t['won'] / t['pts'], ses['pointRate'], delta=0.051)
            self.assertAlmostEqual(100 * t['servesOk'] / t['serves'], ses['servesLanded'], delta=0.051)
            self.assertAlmostEqual(100 * t['lostMiss'] / t['lost'], ses['missShare'], delta=0.051)
            self.assertAlmostEqual(t['spd'] / t['rally'], ses['rallySpeed'], delta=0.051)

    def test_online_logs(self):
        """The generated online sessions: matches against people, each with both ratings as the game logs them."""
        logs = sorted(os.listdir(os.path.join(self.ws, 'logs')))[len(sample.SESSIONS):]
        rating = sample.START_RATING
        for name, session in zip(logs, sample.ONLINE):
            ms = extract.extract_log(os.path.join(self.ws, 'logs', name))
            self.assertEqual(len(ms), len(session))
            for m, ranked in zip(ms, session):
                self.assertFalse(m['ai'])
                self.assertIsNone(m['difficulty'])
                r = m['rating']
                self.assertEqual((r['you'], r['ranked']), (rating, ranked), name)
                self.assertTrue(1000 < r['opp'] < 2000, r)
                if ranked:
                    self.assertTrue(r['win'] > 0 > r['lose'], r)
                    games = [g['score'] for g in m['games']]
                    mine = 0 if m['you'] == 'A' else 1
                    won = sum(g[mine] > g[1 - mine] for g in games) * 2 > len(games)
                    rating += r['win'] if won else r['lose']
                else:
                    self.assertIsNone(r['win'])

    def test_online_side(self):
        """The online pass: the same sums over the online matches in datasets ending _h, in words that name no AI and
        no level, and the ratings on top."""
        ms = [r for r in self.rows('matches') if r['vs'] != 'AI']
        ranked = [r for r in ms if r['ranked']]
        self.assertEqual(len(ms), sum(len(s) for s in sample.ONLINE))
        self.assertEqual(len(ranked), sum(sum(s) for s in sample.ONLINE))
        self.assertTrue(all(r['level'] == 999 and r['rYou'] and r['rOpp'] for r in ms))
        self.assertEqual(next(r for r in self.rows('summary') if r['key'] == 'online')['matches'], len(ms))
        sessions = self.rows('sessions_h')
        self.assertEqual([s['matches'] for s in sessions], [len(s) for s in sample.ONLINE])
        self.assertEqual({r['session'] for r in ms}, {s['key'] for s in sessions})
        ai = {f[:-5] for f in os.listdir(os.path.join(self.ws, 'build'))}
        sums = {n[:-2] for n in ai if n.endswith('_h')}
        self.assertTrue({'summary', 'sessions', 'plan_window', 'plan', 'form', 'findings', 'levels', 'insights', 'zones', 'rating', 'rating_bands',
                         'rating_notes'} <= sums, sums)
        self.assertTrue(sums - {'rating', 'rating_bands', 'rating_notes'} <= ai)       # each stands beside its AI dataset
        # ratings: every match once, each rating following from the one before, the sums agreeing with the matches
        rating = self.rows('rating_h')
        self.assertEqual([r['key'] for r in rating], [r['key'] for r in ms])
        for r, m in zip(rating, ms):
            self.assertEqual((r['you'], r['opp'], r['ranked'], r['won']), (m['rYou'], m['rOpp'], m['ranked'], int(m['result'] == 'Won')))
            self.assertEqual(r['after'], r['you'] + r['change'])
            self.assertEqual(r['change'], 0 if not r['ranked'] else m['rWin'] if r['won'] else m['rLose'])
            self.assertAlmostEqual(r['exp'], 100 / (1 + 10 ** ((r['opp'] - r['you']) / 400)), delta=0.06)
        for a, b in zip(rating, rating[1:]):
            self.assertEqual(b['you'], a['after'])
        top = next(r for r in self.rows('summary_h') if r['key'] == 'all')
        self.assertEqual((top['matches'], top['rankedMatches'], top['rating'], top['ratingFirst']),
                         (len(ms), len(ranked), rating[-1]['after'], sample.START_RATING))
        self.assertEqual(top['ratingChange'], top['rating'] - top['ratingFirst'])
        self.assertTrue(top['ratingLow'] <= top['rating'] <= top['ratingPeak'])
        bands = {r['key']: r for r in self.rows('rating_bands_h')}
        self.assertEqual(bands['all']['matches'], sum(bands[k]['matches'] for k in ('lower', 'near', 'higher')))
        self.assertAlmostEqual(bands['all']['expWins'], sum(r['exp'] for r in rating) / 100, delta=0.06)
        self.assertEqual(bands['all']['wins'], sum(r['won'] for r in rating))
        self.assertTrue(all(r['text'] and r['text_zh'] for r in self.rows('rating_notes_h')))
        # the words: no AI, no level, in either language. Left as they are: key-like fields, and the drills, which send
        # you to practise against the AI whoever your matches are against
        for name in sorted(sums):
            for row in self.rows(name + '_h'):
                for k, v in row.items():
                    if isinstance(v, str) and k not in ('key', 'server', 'levels', 'drill', 'drill_zh'):
                        self.assertIsNone(re.search(r'\bAI\b|[Ll]evel|等級|999', v), (name, k, v))
        self.assertIn('online', self.printed)
        self.assertIn('rating', self.printed)

    def test_site(self):
        path = os.path.join(self.ws, 'site', 'index.html')
        with open(path, encoding='utf-8') as f:
            html = f.read()
        self.assertGreater(len(html), 300_000)
        self.assertIn('d3js.org', html)
        self.assertIn('SIL Open Font License', html)          # like D3's, the typefaces' notice travels in the file
        self.assertNotIn('ALL-01.', html)                     # no log file names in the shared file
        self.assertIn('<title>Eleven Dashboard</title>', html)
        self.assertIn('<link rel="icon" href="data:image/svg+xml,', html)
        self.assertNotIn('Eleven vs AI', html)

    def test_last_day_only_when_it_adds(self):
        """The Overview names the last day played only when it held more matches than the last session."""
        rows = {r['key']: r for r in self.rows('summary')}
        day, last = rows['lastDay'], rows['last']
        self.assertEqual(day['moreThanLast'], int(day['matches'] > last['matches']))


class Translations(unittest.TestCase):
    def test_complete(self):
        self.assertEqual(i18n.check(out=io.StringIO()), 0)

    def test_online_wording(self):
        """Every sentence has a wording for matches against people that names no AI and no level (voice.py)."""
        out = io.StringIO()
        self.assertEqual(voice.check(out=out), 0, out.getvalue())
        self.assertEqual(voice.pair("Points won on the AI's serve", 'AI 發球時的得分率'), ("Points won on your opponent's serve", '對手發球時的得分率'))
        self.assertEqual(voice.en('At level {0} over {1} ({2}, {3} points): {4} of points.'), 'Online over {1} ({2}, {3} points): {4} of points.')
        self.assertEqual(voice.en('Connect your own AI'), 'Connect your own AI')       # the AI a brief goes to is no opponent
        page = __import__('elevendash.page', fromlist=['fill']).fill()
        self.assertIn('data-v="people"', page)
        self.assertNotIn('{{', page)


class Resilience(unittest.TestCase):
    def test_online_side_fails_alone(self):
        """If the online pass breaks, the AI side is still built and no half-made online data is left behind."""
        from elevendash import workspace
        with tempfile.TemporaryDirectory() as tmp:
            ws = workspace.init(os.path.join(tmp, 'w'))
            sample.write_logs(ws.logs)
            real = i18n.set_voice

            def broken(who):
                real(who)
                if who == 'people':
                    raise RuntimeError('made to fail')
            i18n.set_voice = broken
            said = []
            try:
                cli.do_build(ws, say=said.append)
            finally:
                i18n.set_voice = real
            names = os.listdir(ws.build)
            self.assertIn('summary.json', names)
            self.assertFalse([n for n in names if n.endswith('_h.json')], names)
            self.assertTrue(any('online side could not be built' in line for line in said), said)
            with open(os.path.join(ws.build, 'matches.json'), encoding='utf-8') as f:
                self.assertTrue(any(r['vs'] != 'AI' for r in json.load(f)['rows']))


class Levels(unittest.TestCase):
    """The generated logs with two changes: the first match of the first session has no level (its "[AI] Difficulty:"
    line is gone), and the third session mixes levels (its first three matches at 75, the rest at 100). The second says
    its level as game version 0.477 does, only as the AI plays."""

    @classmethod
    def setUpClass(cls):
        from elevendash import workspace
        cls.tmp = tempfile.TemporaryDirectory()
        ws = workspace.init(os.path.join(cls.tmp.name, 'w'))
        names = sorted(sample.write_logs(ws.logs))

        def edit(name, change):
            p = os.path.join(ws.logs, name)
            with open(p, encoding='utf-8') as f:
                lines = f.read().split('\n')
            with open(p, 'w', encoding='utf-8', newline='\n') as f:
                f.write('\n'.join(change(lines)))

        def no_level(lines):
            i = next(i for i, line in enumerate(lines) if 'Difficulty:' in line)
            return lines[:i] + lines[i + 1:]

        def mixed(lines):
            at = [i for i, line in enumerate(lines) if 'Difficulty: 100' in line][:3]
            return [line.replace('Difficulty: 100', 'Difficulty: 75') if i in at else line for i, line in enumerate(lines)]
        def as_the_ai_plays(lines):
            said = next(line for line in lines if 'Difficulty:' in line).split('Difficulty: ')[1].split()[0]
            out = []
            for line in lines:
                if 'Difficulty:' not in line:
                    out.append(line)
                if 'adding a round' in line:
                    out.append(f'{line.split("] ")[0]}] [AIAnimation][AI]: AI Difficulty level:{said}  AI reducedMistake:False')
            return out
        edit(names[0], no_level)
        edit(names[1], as_the_ai_plays)
        edit(names[2], mixed)
        cls.said = []
        cls.problems = cli.do_build(ws, say=cls.said.append)
        cls.build = ws.build

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def rows(self, name):
        with open(os.path.join(self.build, name + '.json'), encoding='utf-8') as f:
            return json.load(f)['rows']

    def test_an_ai_match_with_no_level_is_left_out(self):
        """It used to stop the whole build: sorting the levels met None."""
        ai = [r for r in self.rows('matches') if r['vs'] == 'AI']
        self.assertEqual(len(ai), sum(n for _, n in sample.SESSIONS) - 1)
        self.assertTrue(all(isinstance(r['level'], int) for r in ai))
        self.assertTrue(any('have no level, so they were left out' in s for found in self.problems.values() for s in found),
                        self.problems)

    def test_each_level_average_holds_only_its_own_matches(self):
        """A session is set against your earlier average at its main level. A session that mixed levels used to put
        all its points into its main level's average, so later sessions at that level counted the other level's
        matches as theirs."""
        ms = [r for r in self.rows('matches') if r['vs'] == 'AI']
        sessions = self.rows('sessions')
        self.assertEqual(sessions[2]['levels'], '75 / 100')
        checked = 0
        for s in sessions:
            if s['basePoints'] is None:
                continue
            before = [r for r in ms if r['session'] < s['key'] and r['level'] == s['level']]
            self.assertEqual((s['baseMatches'], s['basePoints']), (len(before), sum(r['points'] for r in before)), s['key'])
            checked += 1
        # the third session's matches at 100, not all of them
        self.assertEqual(sessions[3]['baseMatches'], sample.SESSIONS[2][1] - 3)
        self.assertGreaterEqual(checked, 1)


if __name__ == '__main__':
    unittest.main()


class Patches(unittest.TestCase):
    """The generated logs as if the game had been updated twice: the first four sessions on 0.436.37, the fifth on
    0.450.1, and the last two on 0.477.40, which brought a new AI. In the first of those two the last four matches are
    against the old one again (the game's setting for it)."""
    BACK = 4
    COUNTS = [n for _, n in sample.SESSIONS]
    SEEN = ['0.436.37', '0.450.1', '0.477.40', '0.477.40 old AI']

    @classmethod
    def setUpClass(cls):
        from elevendash import workspace
        cls.tmp = tempfile.TemporaryDirectory()
        cls.ws = ws = workspace.init(os.path.join(cls.tmp.name, 'w'))
        logs = sorted(sample.write_logs(ws.logs))[:len(sample.SESSIONS)]
        for n, name in enumerate(logs):
            path = os.path.join(ws.logs, name)
            with open(path, encoding='utf-8') as f:
                text = f.read()
            stamp = text[:21]
            says = (stamp + '[Settings]Loading AISettings\n{{\n  "useLegacyAI":"{}",\n}}\n').format
            patch = '0.436.37' if n < 4 else '0.450.1' if n == 4 else '0.477.40'
            if n == 5:
                at = [m.start() for m in re.finditer(r'.*\[matchRunning\] from \[False\] to \[True\]', text)][-cls.BACK]
                text = text[:at] + says('True') + text[at:]
            with open(path, 'w', encoding='utf-8', newline='\n') as f:
                f.write(f'{stamp}Beginning of log "ALL" -- application version -- {patch}\n' + (says('False') if n >= 5 else '') + text)
        cls.build(None)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    @classmethod
    def build(cls, picks):
        """Build with these patches picked for the levels (None: nothing saved), once for all the tests that ask for it."""
        if getattr(cls, 'built', 0) != picks:
            cls.ws.set(patches=picks)
            cli.do_build(cls.ws, say=lambda *a: None, picks_only=hasattr(cls, 'built'))
            cls.built = picks

    def rows(self, name):
        with open(os.path.join(self.ws.build, name + '.json'), encoding='utf-8') as f:
            return json.load(f)['rows']

    def level(self, lv):
        return {r['level']: r for r in self.rows('levels')}[lv]

    def test_a_day_stands_at_the_number_most_of_its_matches_do(self):
        self.build(None)
        day = next(m['date'] for m in self.rows('matches') if m['patch'] == '0.477.40 old AI')      # some of its matches count for level 100, and fewer do not
        stood = [m['level'] for m in self.rows('matches') if m['date'] == day]
        self.assertTrue(0 < stood.count(1100) < stood.count(100), stood)
        self.assertEqual({d['date']: d['level'] for d in self.rows('days')}[day], 100)

    def test_a_level_starts_on_its_newest_ai_alone(self):
        self.build(None)
        new = sum(self.COUNTS[5:]) - self.BACK
        self.assertEqual({r['name']: r['matches'] for r in self.rows('levels')},
                         {'75': 11, '100': new, '100 (old AI)': sum(self.COUNTS[2:5]) + self.BACK})
        self.assertEqual([(r['patch'], r['on'], r['newAI'], r['matches']) for r in self.rows('patches') if r['level'] == 100],
                         [('0.477.40 old AI', 0, 0, self.BACK), ('0.477.40', 1, 1, new), ('0.450.1', 0, 0, self.COUNTS[4]),
                          ('0.436.37', 0, 0, sum(self.COUNTS[2:4]))])
        w, = self.rows('plan_window')
        self.assertEqual((w['level'], w['levelMatches']), (100, new))
        ss = self.rows('sessions')
        self.assertEqual(ss[5]['levels'], '100 / 100 (old AI)')
        # it is not the first at level 100 in the logs, and is not called that
        firsts = {n['session']: n['text'] for n in self.rows('session_notes') if n['text'].startswith('Your first session')}
        self.assertEqual([(s['n'], s['otherPatches'], 'on the patches it counts' in firsts[s['key']]) for s in ss if s['key'] in firsts],
                         [(1, 0, False), (3, 0, False), (6, 1, True)])

    def test_several_patches_count_together_and_the_rest_stays_out(self):
        self.build({'100': {'on': ['0.436.37', '0.477.40'], 'seen': self.SEEN}})
        self.assertEqual((self.level(100)['matches'], self.level(1100)['name']),
                         (sum(self.COUNTS[2:4]) + sum(self.COUNTS[5:]) - self.BACK, '100 (other old AI patches)'))
        ms = [r for r in self.rows('matches') if r['vs'] == 'AI']
        self.assertEqual(len(ms), sum(self.COUNTS))                 # every match is still listed
        for lv in self.rows('levels'):
            mine = [r for r in ms if r['level'] == lv['level']]
            self.assertEqual(lv['points'], sum(r['points'] for r in mine), lv['name'])
            self.assertEqual({r['i'] for r in self.rows('form') if r['level'] == lv['level']}, set(range(1, len(mine) + 1)))
        checked = 0
        for s in self.rows('sessions'):
            if s['basePoints'] is not None:
                before = [r for r in ms if r['session'] < s['key'] and r['level'] == s['level']]
                self.assertEqual((s['baseMatches'], s['basePoints']), (len(before), sum(r['points'] for r in before)), s['key'])
                checked += 1
        self.assertGreater(checked, 1)

    def test_a_session_against_both_ais_is_compared_by_one_of_them(self):
        """Its matches the level counts, or most of them, against the earlier ones that stand there: never all of them."""
        self.build({'100': {'on': ['0.436.37', '0.450.1', '0.477.40 old AI'], 'seen': self.SEEN}})
        s = self.rows('sessions')[5]
        ms = [r for r in self.rows('matches') if r['session'] == s['key']]
        alike = [r for r in ms if r['level'] == s['level']]
        rate = lambda rs: round(100 * sum(r['pointsWonN'] for r in rs) / sum(r['points'] for r in rs), 1)
        self.assertEqual((s['matches'], s['alike'], s['pointRate'], s['at_pointRate']), (len(ms), len(alike), rate(ms), rate(alike)))
        self.assertNotIn(len(alike), (0, len(ms)))
        self.assertNotEqual(rate(ms), rate(alike))
        # the brief for the player's own AI says that such a session was against both
        from elevendash import facts
        said = {x['date']: x['level'] for x in facts.pack(self.ws.build)[0]['sessions']}
        self.assertEqual(said[s['date']], '100 / 100 (new AI)')

    def test_a_pick_never_moves_the_main_level(self):
        mains = set()
        for on in (['0.436.37'], ['0.477.40'], ['0.477.40 old AI'], self.SEEN):
            self.build({'100': {'on': on, 'seen': self.SEEN}})
            mains.add((self.rows('plan_window')[0]['level'], tuple(r['level'] % 1000 for r in self.rows('sessions'))))
        self.assertEqual(len(mains), 1)
        self.assertEqual(mains.pop()[0], 100)

    def test_matches_left_out_against_both_ais_have_two_names(self):
        self.build({'100': {'on': ['0.436.37', '0.477.40'], 'seen': self.SEEN}})
        from elevendash.patches import called
        both, old = {'0.450.1', '0.477.40'}, {'0.450.1'}
        self.assertEqual([called(lv, both) for lv in (100, 1100, 2100)], ['100', '100 (other old AI patches)', '100 (other new AI patches)'])
        self.assertEqual([called(lv, old) for lv in (100, 1100, 2100)], ['100', '100 (other patches)', '100 (new AI)'])
        self.assertEqual({r['name'] for r in self.rows('levels')}, {'75', '100', '100 (other old AI patches)'})

    def test_no_text_says_the_number_a_match_stands_at(self):
        from elevendash import facts, report
        self.build({'100': {'on': ['0.450.1'], 'seen': self.SEEN}})
        texts = [str(v) for f in os.listdir(self.ws.build) if f.endswith('.json') and not f.startswith('replay_')
                 for r in self.rows(f[:-5]) for k, v in r.items() if isinstance(v, str) and k not in ('key', 's')]
        brief = facts.text(facts.pack(self.ws.build)[0]).split('\n')
        texts += report.session_report(self.ws.build) + brief
        self.assertGreater(len(texts), 500)
        self.assertEqual([t for t in texts if re.search(r'(?i)\blevel[- ]?[12][01]\d\d\b|^[12](075|100)$|\b[12](075|100) \(', t)], [])
        self.assertIn("at level 100 (", brief[0])
        self.assertIn("counting the game's patches 0.450.1)", brief[0])
        self.assertTrue(any('level 100 (new AI)' in t for t in brief))

    def test_a_kept_plan_is_measured_against_the_ai_it_was_made_for(self):
        """Whichever patches its level counts now. One kept before plans said it goes by the last match before it."""
        from elevendash import facts, plans
        self.build(None)
        rows = [r for r in facts.shots(self.ws.build) if r['vs'] == 'AI']
        after = self.rows('sessions')[4]['key'][:10] + ' 00:00:00'
        new = sum(self.COUNTS[5:]) - self.BACK
        for ai, n in ((None, self.COUNTS[4] + self.BACK), (['new'], new), (['new', 'old'], sum(self.COUNTS[4:]))):
            rec = {'id': 'R1', 'created': after, 'level': 100, 'plan': {'focus': []}, **({'ai': ai} if ai else {})}
            (h,) = plans.track([rec], rows)
            self.assertEqual((h['matches'], h['other_matches']), (n, sum(self.COUNTS[4:]) - n), ai)
        late = [r['key'] for r in self.rows('matches') if r['vs'] == 'AI' and r['newAI']][-3]
        (h,) = plans.track([{'id': 'R1', 'created': late.replace(' ', 'T'), 'level': 100, 'plan': {'focus': []}}], rows)
        self.assertEqual((h['matches'], h['other_matches']), (2, 0))

    def test_the_export_has_the_level_the_patch_and_the_ai(self):
        from collections import Counter
        from elevendash import export
        self.build(None)
        cols, ms = export.tables(self.ws.build)['matches']
        i = cols.index('level')
        self.assertEqual(cols[i + 1:i + 3], ['patch', 'newAI'])
        got = Counter((r['level'], r['patch'], r['newAI']) for r in ms if r['vs'] == 'AI')
        self.assertEqual(got[100, '0.477.40', 1], sum(self.COUNTS[5:]) - self.BACK)
        self.assertEqual(got[100, '0.477.40 old AI', 0], self.BACK)
        self.assertEqual({r['level'] for r in ms if r['vs'] != 'AI'}, {999})

    def test_a_dashboard_of_some_matches_counts_every_one_of_them(self):
        self.build(None)
        keys = [r['key'] for r in self.rows('matches') if r['vs'] == 'AI' and r['level'] == 1100][:3]
        with tempfile.TemporaryDirectory() as d:
            cli.do_build(self.ws, say=lambda *a: None, only=keys, out=d)
            with open(os.path.join(d, 'levels.json'), encoding='utf-8') as f:
                self.assertEqual([(r['name'], r['matches']) for r in json.load(f)['rows']], [('100', 3)])


class Picked(unittest.TestCase):
    """Which patches a level counts, from what was saved (patches.picked), and which of them are the new AI's."""
    def test_the_new_ai_by_the_game_s_notes_and_its_setting(self):
        from elevendash.patches import is_new, of
        for patch, legacy, new, called in (
                ('0.99.1', None, False, '0.99.1'), ('0.399.7', None, False, '0.399.7'), ('0.468.2', None, False, '0.468.2'),
                ('0.469.0', None, True, '0.469.0'), ('0.472.0', None, True, '0.472.0'), ('0.475.0', False, True, '0.475.0'),
                ('0.475.0', True, False, '0.475.0 old AI'), ('0.1000.3', None, True, '0.1000.3'), ('1.0', None, True, '1.0'),
                # a log that does not say its version: by the setting, never both AIs under one name
                (None, None, False, ''), (None, False, True, 'new AI'), (None, True, False, 'old AI')):
            m = {'patch': patch, 'legacyAI': legacy}
            self.assertEqual((is_new(of(m)), of(m)), (new, called), m)

    def test_which(self):
        from elevendash.patches import keep, picked
        there = {'0.99.1': 900, '0.436.37': 900, '0.477.40': 300}
        later = dict(there, **{'0.480.0': 300})
        self.assertEqual(picked(there), {'0.477.40'})
        self.assertEqual(picked(dict(there, **{'0.477.40': 99})), {'0.99.1', '0.436.37'})     # too few points yet
        self.assertEqual(picked({'0.477.40': 5}), {'0.477.40'})                              # but nothing else
        self.assertEqual(picked({'': 900}), {''})
        self.assertEqual(keep(['0.477.40', '0.99.1'], there), {'on': ['0.99.1', '0.477.40'], 'seen': ['0.99.1', '0.436.37', '0.477.40']})
        # a patch not there at the time goes with the newest one there was against the same AI
        self.assertEqual(picked(later, keep(['0.477.40'], there)), {'0.477.40', '0.480.0'})
        self.assertEqual(picked(later, keep(['0.436.37'], there)), {'0.436.37'})
        back = dict(later, **{'0.480.0 old AI': 900})
        self.assertEqual(picked(back, keep(['0.477.40'], there)), {'0.477.40', '0.480.0'})
        self.assertEqual(picked(back, keep(['0.436.37'], there)), {'0.436.37', '0.480.0 old AI'})
        # also when that one's logs are gone since
        gone = {'0.436.37': 900, '0.475.0': 300, '0.481.0': 300}
        self.assertEqual(picked(gone, keep(['0.436.37', '0.480.0'], ['0.436.37', '0.475.0', '0.480.0'])), {'0.436.37', '0.481.0'})
        # a pick of nothing that is there, or one edited by hand, is no pick
        for odd in ({'on': ['0.1'], 'seen': []}, {'on': 'x', 'seen': 3}, {'on': [None], 'seen': []}, {'on': [3]}, [], 'text', {}):
            self.assertEqual(picked(there, odd), {'0.477.40'}, odd)
        for bad in ([], ['0.1'], 'x', None):
            with self.assertRaises(ValueError):
                keep(bad, there)
