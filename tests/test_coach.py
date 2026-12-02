"""The coaching brief: one short Markdown page for a coach or an AI tool, from the built data only."""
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
        cls.en = coach.brief(cls.ws.build, 'en')
        cls.zh = coach.brief(cls.ws.build, 'zh')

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
        for heading in ('## The player', '## Training plan', '## Recent sessions', '## Terms'):
            self.assertNotIn(heading, self.zh)

    def test_match_data_only(self):
        for text in (self.en, self.zh):
            for word in ('AuthToken', 'PlatformAccessToken', 'UserName', 'Bearer', 'youtube'):
                self.assertNotIn(word, text)

    def test_errors(self):
        with self.assertRaises(ValueError):
            coach.brief(self.ws.build, 'fr')
        with self.assertRaises(ValueError):
            coach.brief(os.path.join(self.tmp.name, 'nothing'), 'en')

    def test_one_file_per_data(self):
        when = coach.stamp(self.ws.build)
        self.assertRegex(when, r'^\d{4}-\d\d-\d\d \d\d:\d\d$')
        self.assertIn(f'up to the match that ended {when}.', self.en)       # the brief says which data it is from
        self.assertEqual(coach.brief(self.ws.build, 'en'), self.en)        # the same data gives the same text
        with tempfile.TemporaryDirectory() as root:
            # shown, not kept: nothing is written
            peek = coach.latest(root, self.ws.build, 'en')
            self.assertEqual((peek['saved'], peek['new'], peek['previous']), (False, False, None))
            self.assertFalse(os.path.exists(peek['file']))
            self.assertEqual(peek['text'], self.en)
            # kept: a file named after the newest match, not the time it was written
            first = coach.latest(root, self.ws.build, 'en', keep=True)
            self.assertEqual((first['saved'], first['new']), (True, True))
            self.assertEqual(first['name'], coach.file_name(when, 'en'))
            self.assertRegex(first['name'], r'^coaching-\d{4}-\d\d-\d\d-\d{4}\.md$')
            self.assertEqual(os.path.dirname(first['file']), os.path.join(os.path.abspath(root), coach.FOLDER))
            # no new matches: the brief kept is read back as it is (even with the player's own lines in it), not written
            with open(first['file'], 'a', encoding='utf-8') as f:
                f.write('\nMy own note.\n')
            os.utime(first['file'], (1000000000, 1000000000))
            again = coach.latest(root, self.ws.build, 'en', keep=True)
            self.assertEqual((again['saved'], again['new'], again['file']), (True, False, first['file']))
            self.assertTrue(again['text'].endswith('My own note.\n'))
            self.assertEqual(os.path.getmtime(first['file']), 1000000000)
            # Chinese is its own file
            zh = coach.latest(root, self.ws.build, 'zh', keep=True)
            self.assertEqual(zh['name'], first['name'][:-3] + '-zh.md')
            self.assertTrue(zh['new'] and zh['text'].startswith('# 桌球教練簡報'))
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
            newer = coach.latest(root, build2, 'en', keep=True)
            self.assertTrue(newer['new'])
            self.assertEqual((newer['name'], newer['previous']), ('coaching-2099-01-03-0020.md', first['name']))
            self.assertTrue(os.path.isfile(first['file']) and os.path.isfile(newer['file']))
            self.assertEqual(sorted(os.listdir(os.path.dirname(first['file']))),
                             sorted([first['name'], zh['name'], newer['name']]))      # no .part left behind

    def test_command_line(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(['--dir', self.ws.root, 'coach']), 0)
        self.assertIn('Match data only', out.getvalue())
        name = coach.file_name(coach.stamp(self.ws.build), 'en')
        with open(os.path.join(self.ws.root, coach.FOLDER, name), encoding='utf-8') as f:
            self.assertTrue(f.read().startswith('# Table tennis coaching brief'))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(['--dir', self.ws.root, 'coach']), 0)
        self.assertIn('No new matches since this brief', out.getvalue())
        self.assertIn(name, out.getvalue())
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(['--dir', self.ws.root, 'coach', '--lang', 'zh', '--out', '-']), 0)
        self.assertTrue(out.getvalue().startswith('# 桌球教練簡報'))


if __name__ == '__main__':
    unittest.main()
