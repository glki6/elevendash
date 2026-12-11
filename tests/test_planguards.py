"""The AI coach and the commands around the plan, on a plan whose items are kinds of ball (their keys are not the old six)
and on one with no item: nothing raises where a lookup is by an item's key, and an empty plan says so. These guard the coach
until its measures are rebuilt on the plan's items; they do not test what the coach says."""
import contextlib
import io
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'src'))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elevendash import app, books, checks, cli, coach, facts, plans, workspace  # noqa: E402
from test_planbuild import Built  # noqa: E402


def kept_before(key='steady'):
    """A plan kept when the plan's items were the old six: its item has a key no plan has now."""
    return {'id': 'R1', 'created': '2026-01-31 09:00:00', 'saved_at': '2026-01-31T09:05:00', 'level': 100,
            'items': {'P1': {'key': key, 'title': 'Keep the slower ball on the table'}},
            'metrics_then': {'steady': [70.0, 400]},
            'plan': {'focus': [{'plan_item': 'P1', 'title': 'Slow balls',
                                'drills': [{'name': 'Slow-ball blocks', 'mode': 'ball_machine'}],
                                'targets': [{'metric': 'steady', 'now_pct': 70.0, 'target_pct': 75.0, 'min_tries': 50}]}]}}


class Guards(Built):
    def say(self):
        lines = []
        return lines, lines.append

    def entry_points_that_ask_about_the_plan(self):
        ws = workspace.Workspace(self.ws)
        rows = [r for r in facts.shots(self.build) if r.get('vs') == 'AI']
        return ws, rows

    def run_commands(self):
        ws, rows = self.entry_points_that_ask_about_the_plan()
        out = {}
        lines, say = self.say()
        out['machine'] = (cli.do_machine(ws, say=say), lines)
        lines, say = self.say()
        out['history'] = (cli.do_plan_history(ws, say=say), lines)
        out['view'] = app.App(ws, open_browser=False).machine_view()
        out['track'] = plans.track([kept_before()], rows, [])
        out['facts'] = plans.history([kept_before()], rows, prows=[])
        return out


class OnItemsThatAreKindsOfBall(Guards):
    patches = {'LEAST': 15, 'BAND_MIN': 5, 'Z_MIN': 0.5, 'GAP_MIN': 0.0}

    def test_the_brief_is_made_from_items_with_new_keys(self):
        made = coach.make(self.build, 'standard')
        keys = [e['key'] for e in made['pack']['plan']]
        self.assertEqual(len(keys), 6)
        self.assertFalse(set(keys) & set(facts.METRICS))
        self.assertEqual([e['id'] for e in made['pack']['plan']], [f'P{i}' for i in range(1, 7)])
        self.assertIn('[P1]', made['facts'])
        (w,) = self.rows('plan_window')
        self.assertEqual((made['pack']['player']['level'], made['pack']['player']['recent_window']['from']), (100, w['recentFrom']))
        short = coach.make(self.build, 'short')
        self.assertTrue(short['text'])
        self.assertTrue(books.measures(made['pack']))
        self.assertTrue(all(e['id'] for e in books.measures(made['pack'])))

    def test_a_pasted_plan_is_checked_without_raising(self):
        made = coach.make(self.build, 'standard')
        rx = {'schema': 'elevendash.prescription/1', 'brief': made['name'], 'summary': 'Work on this.',
              'focus': [{'plan_item': 'P1', 'title': 'The first item', 'observations': [{'text': 'A number.', 'evidence': ['P1']}],
                         'likely_causes': [], 'technique': [], 'drills': [], 'targets': []}], 'not_measurable': 'Your swing.'}
        import json
        got = plans.check(json.dumps(rx), made)
        self.assertEqual(sorted(got), ['errors', 'fix', 'notes', 'ok', 'plan', 'warnings'])
        self.assertIsInstance(checks.check(rx, made['pack'], made['facts'], strict_technique=True), dict)

    def test_the_commands_and_the_follow_up_of_an_older_plan(self):
        out = self.run_commands()
        code, lines = out['machine']
        self.assertEqual(code, 0)
        self.assertTrue(any('A-' in line or 'R-' in line for line in lines), lines)
        self.assertEqual(out['history'][0], 0)
        with_preset = {m['item'] for m in self.rows('plan_machine')}
        self.assertEqual([i['key'] for i in out['view']['items']], [r['key'] for r in self.rows('plan') if r['key'] in with_preset])
        self.assertEqual(len(out['track']), 1)
        self.assertTrue(out['facts'])


class OnAPlanWithNoItem(Guards):
    patches = {'Z_MIN': 1e9}         # the demo's own plan has items: this finder clears no kind of ball

    def test_there_is_no_brief_to_make_and_it_says_so(self):
        with self.assertRaisesRegex(ValueError, 'no training plan yet'):
            coach.make(self.build, 'standard')
        with self.assertRaisesRegex(ValueError, 'no training plan yet'):
            facts.pack(self.build)
        self.assertEqual(books.measures({'plan': []}), [])

    def test_the_commands_say_there_is_nothing_to_put_on_the_ball_machine(self):
        out = self.run_commands()
        code, lines = out['machine']
        self.assertEqual(code, 1)
        self.assertTrue(lines and 'ball machine settings' in lines[0])
        self.assertEqual(out['history'][0], 0)
        self.assertEqual(out['view']['items'], [])
        self.assertEqual(len(out['track']), 1)

    def test_the_machine_file_is_not_touched_without_items(self):
        from elevendash import machine
        with self.assertRaises(ValueError):
            machine.plan_items([], [], ['A-CP-B'])
        self.assertEqual(machine.choices([], []), [])
        self.assertEqual(machine.choices(None, None), [])


if __name__ == '__main__':
    unittest.main()
