"""The coaching brief: one Markdown page for a coach or an AI tool, from the built data only, in three lengths."""
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
from elevendash import cli, coach, sample, workspace  # noqa: E402


class Coach(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.ws = workspace.init(os.path.join(cls.tmp.name, 'ws'))
        sample.write_logs(cls.ws.logs)
        with contextlib.redirect_stdout(io.StringIO()):
            cli.do_build(cls.ws)
        cls.en = coach.brief(cls.ws.build, 'en', 'short')        # the brief as it was before there were lengths
        cls.zh = coach.brief(cls.ws.build, 'zh', 'short')
        cls.std = coach.brief(cls.ws.build, 'en', 'standard')
        cls.det = coach.brief(cls.ws.build, 'en', 'detailed')
        cls.det_zh = coach.brief(cls.ws.build, 'zh', 'detailed')

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def rows(self, name):
        with open(os.path.join(self.ws.build, name + '.json'), encoding='utf-8') as f:
            return json.load(f)['rows']

    def test_plan_in_order_with_its_numbers(self):
        plan = sorted(self.rows('plan'), key=lambda r: r['rank'])
        self.assertTrue(plan)
        at = [self.en.index(f"### {r['rank']}. {r['title']}") for r in plan]
        self.assertEqual(at, sorted(at))
        for r in plan:
            block = self.en[self.en.index(f"### {r['rank']}. {r['title']}"):]
            block = block[:block.find('\n### ') if '\n### ' in block else len(block)]
            self.assertIn(f"now {r['now']:.1f}% ({r['nowTries']:,} tries)", block)
            on = r['status'] == 'gap' and (r['gain'] or 0) >= coach.PLAN_ON
            # an item on the plan has its why and drill; one already working is its numbers only, as on the page
            self.assertEqual(r['drill'] in block, on, r['key'])

    def test_ball_machine_for_items_on_the_plan(self):
        machine = []
        for tail in ('', '_h'):         # the AI side and the online side
            plan = self.rows('plan' + tail)
            if all(r['status'] == 'none' for r in plan):
                continue
            on = [r['key'] for r in plan if r['status'] == 'gap' and (r['gain'] or 0) >= coach.PLAN_ON]
            machine += [m for m in self.rows('plan_machine' + tail) if m['item'] in on]
        self.assertTrue(machine)
        self.assertEqual(self.en.count('seconds per launch'), len(machine))
        for m in machine:
            self.assertIn(f"speed {m['speed']:.2f}", self.en)

    def test_findings_sessions_and_terms(self):
        for r in self.rows('findings'):
            if r['key'] != 'main':
                self.assertIn(f"**{r['title']}**", self.en)
        last = self.rows('sessions')[-coach.SESSIONS:]
        for s in last:
            self.assertIn(f"| {s['n']} | {s['date']} |", self.en)
        self.assertIn('## Terms', self.en)
        self.assertLess(len(self.en.split()), 3000)         # small enough for a small model's context

    def test_chinese(self):
        self.assertTrue(self.zh.startswith('# 桌球教練簡報'))
        for r in self.rows('plan'):
            self.assertIn(r['title_zh'], self.zh)
        for text in (self.zh, self.det_zh):
            for heading in ('## The player', '## Training plan', '## Recent sessions', '## Terms', '## The balls you miss',
                            '## Serves and returns', '## Matches won and lost', '## Form', '## By AI level', '## Notes from',
                            '| Measure |', '| Serve |', 'By session, share'):
                self.assertNotIn(heading, text)

    def test_match_data_only(self):
        for text in (self.en, self.zh, self.std, self.det, self.det_zh):
            for word in ('AuthToken', 'PlatformAccessToken', 'UserName', 'Bearer', 'youtube'):
                self.assertNotIn(word, text)

    def test_three_lengths(self):
        """Short is the brief as it was; standard and detailed add to it, each about twice the one before."""
        new = ('## The balls you miss most', '## Serves and returns', '## Matches won and lost', '## Form',
               '## Notes from recent sessions')
        for h in new + ('## By AI level', '### How a session goes', '### Your serves'):
            self.assertNotIn(h, self.en)
        self.assertIn('## Last session', self.en)
        for h in new:
            self.assertIn(h, self.std)
            self.assertIn(h, self.det)
        for h in ('## By AI level', '### How a session goes', '### Your serves'):
            self.assertNotIn(h, self.std)
            self.assertIn(h, self.det)
        self.assertNotIn('## Last session', self.std)
        words = [len(t.split()) for t in (self.en, self.std, self.det)]
        self.assertTrue(words[0] < words[1] < words[2], words)
        self.assertGreater(words[1], words[0] * 1.4)
        # standard: every item's why and drill, and its last sessions; detailed: ball machine settings for every item
        plan = self.rows('plan')
        for r in plan:
            if r['status'] != 'none':
                self.assertIn(r['drill'], self.std)
        self.assertIn('By session, share (tries)', self.std)
        items = {r['key'] for r in plan if r['status'] != 'none'}
        machine = [m for m in self.rows('plan_machine') if m['item'] in items]
        self.assertGreater(self.det.count('seconds per launch'), self.std.count('seconds per launch'))
        self.assertGreaterEqual(self.det.count('seconds per launch'), len(machine))
        # each length shows as many recent sessions as it says
        sessions = self.rows('sessions')
        for text, n in ((self.std, coach.DEPTH['standard']['sessions']), (self.det, coach.DEPTH['detailed']['sessions'])):
            for s in sessions[-n:]:
                self.assertIn(f"| {s['n']} | {s['date']} |", text)
        self.assertIn('- More misses a match:', self.std)
        self.assertIn('- Likely range:', self.det)
        self.assertEqual(coach.brief(self.ws.build, 'en', 'detailed'), self.det)    # the same data gives the same text
        self.assertEqual(coach.brief(self.ws.build, 'en'), self.std)                # standard unless another is picked
        sizes = coach.sizes(self.tmp.name, self.ws.build)
        self.assertEqual(sorted(sizes), sorted(coach.LENGTHS))
        self.assertEqual(sizes['detailed']['en'], len(self.det.split()))
        self.assertEqual(sizes['detailed']['zh'], len(''.join(self.det_zh.split())))
        self.assertTrue(sizes['short']['zh'] < sizes['standard']['zh'] < sizes['detailed']['zh'])

    def test_errors(self):
        with self.assertRaises(ValueError):
            coach.brief(self.ws.build, 'fr')
        with self.assertRaises(ValueError):
            coach.brief(self.ws.build, 'en', 'huge')
        with self.assertRaises(ValueError):
            coach.brief(os.path.join(self.tmp.name, 'nothing'), 'en')

    def test_one_file_per_data(self):
        when = coach.stamp(self.ws.build)
        self.assertRegex(when, r'^\d{4}-\d\d-\d\d \d\d:\d\d$')
        self.assertIn(f'up to the match that ended {when}.', self.en)       # the brief says which data it is from
        self.assertEqual(coach.brief(self.ws.build, 'en', 'short'), self.en)   # the same data gives the same text
        with tempfile.TemporaryDirectory() as root:
            # shown, not kept: nothing is written
            peek = coach.latest(root, self.ws.build, 'en', length='short')
            self.assertEqual((peek['saved'], peek['new'], peek['previous'], peek['length']), (False, False, None, 'short'))
            self.assertFalse(os.path.exists(peek['file']))
            self.assertEqual(peek['text'], self.en)
            # kept: a file named after the newest match, not the time it was written; short as briefs were named
            # before there were lengths, so the ones kept then are short ones
            first = coach.latest(root, self.ws.build, 'en', keep=True, length='short')
            self.assertEqual((first['saved'], first['new']), (True, True))
            self.assertEqual(first['name'], coach.file_name(when, 'en', 'short'))
            self.assertRegex(first['name'], r'^coaching-\d{4}-\d\d-\d\d-\d{4}\.md$')
            self.assertEqual(os.path.dirname(first['file']), os.path.join(os.path.abspath(root), coach.FOLDER))
            # no new matches: the brief kept is read back as it is (even with the player's own lines in it), not written
            with open(first['file'], 'a', encoding='utf-8') as f:
                f.write('\nMy own note.\n')
            os.utime(first['file'], (1000000000, 1000000000))
            again = coach.latest(root, self.ws.build, 'en', keep=True, length='short')
            self.assertEqual((again['saved'], again['new'], again['file']), (True, False, first['file']))
            self.assertTrue(again['text'].endswith('My own note.\n'))
            self.assertEqual(os.path.getmtime(first['file']), 1000000000)
            # Chinese is its own file
            zh = coach.latest(root, self.ws.build, 'zh', keep=True, length='short')
            self.assertEqual(zh['name'], first['name'][:-3] + '-zh.md')
            self.assertTrue(zh['new'] and zh['text'].startswith('# 桌球教練簡報'))
            # each length is its own file too, with the length in its name; the short one kept is not its previous
            std = coach.latest(root, self.ws.build, 'en', keep=True)
            self.assertEqual((std['length'], std['new'], std['previous'], std['text']), ('standard', True, None, self.std))
            self.assertEqual(std['name'], first['name'][:-3] + '-standard.md')
            det_zh = coach.latest(root, self.ws.build, 'zh', keep=True, length='detailed')
            self.assertEqual(det_zh['name'], first['name'][:-3] + '-detailed-zh.md')
            self.assertEqual(det_zh['chars'], len(''.join(self.det_zh.split())))
            self.assertEqual(os.path.getmtime(first['file']), 1000000000)     # never written over
            for n in (first, zh, std, det_zh):
                self.assertTrue(coach.NAME.match(n['name']), n['name'])
            # a newer match: a new file, and the older one stays
            build2 = os.path.join(root, 'build2')
            shutil.copytree(self.ws.build, build2)
            with open(os.path.join(build2, 'matches.json'), encoding='utf-8') as f:
                doc = json.load(f)
            last = max(doc['rows'], key=lambda m: (m['date'], m['start']))
            doc['rows'].append(dict(last, key='later', date='2099-01-02', start='23:50:00', end='00:20:00'))
            with open(os.path.join(build2, 'matches.json'), 'w', encoding='utf-8') as f:
                json.dump(doc, f)
            self.assertEqual(coach.stamp(build2), '2099-01-03 00:20')         # past midnight: the next day
            newer = coach.latest(root, build2, 'en', keep=True, length='short')
            self.assertTrue(newer['new'])
            self.assertEqual((newer['name'], newer['previous']), ('coaching-2099-01-03-0020.md', first['name']))
            self.assertTrue(os.path.isfile(first['file']) and os.path.isfile(newer['file']))
            newer_std = coach.latest(root, build2, 'en', keep=True)
            self.assertEqual((newer_std['name'], newer_std['previous']), ('coaching-2099-01-03-0020-standard.md', std['name']))
            self.assertEqual(sorted(os.listdir(os.path.dirname(first['file']))),
                             sorted(n['name'] for n in (first, zh, std, det_zh, newer, newer_std)))  # no .part left behind

    def test_command_line(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(['--dir', self.ws.root, 'coach']), 0)
        self.assertIn('Match data only', out.getvalue())
        name = coach.file_name(coach.stamp(self.ws.build), 'en', 'standard')        # standard unless asked
        self.assertTrue(name.endswith('-standard.md'))
        with open(os.path.join(self.ws.root, coach.FOLDER, name), encoding='utf-8') as f:
            self.assertEqual(f.read(), self.std)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(['--dir', self.ws.root, 'coach']), 0)
        self.assertIn('No new matches since this standard brief', out.getvalue())
        self.assertIn(name, out.getvalue())
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(['--dir', self.ws.root, 'coach', '--length', 'short']), 0)
        short = coach.file_name(coach.stamp(self.ws.build), 'en', 'short')
        self.assertIn(short, out.getvalue())
        with open(os.path.join(self.ws.root, coach.FOLDER, short), encoding='utf-8') as f:
            self.assertEqual(f.read(), self.en)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(['--dir', self.ws.root, 'coach', '--lang', 'zh', '--length', 'detailed', '--out', '-']), 0)
        self.assertEqual(out.getvalue(), self.det_zh + '\n')


if __name__ == '__main__':
    unittest.main()
