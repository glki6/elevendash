"""The coaching brief (facts only), the checks on an AI's plan, keeping plans, and the commands that use them.
Runs on generated logs in a temporary workspace; nothing from the player's own folder is read or written."""
import contextlib
import io
import json
import os
import re
import shutil
import sys
import tempfile
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'src'))
sys.path.insert(0, HERE)
from elevendash import checks, cli, coach, facts, plans, sample, workspace  # noqa: E402
from coachkit import changed, fenced, old_six_builds, valid_plan  # noqa: E402


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.ws = workspace.init(os.path.join(cls.tmp.name, 'ws'))
        sample.write_logs(cls.ws.logs)
        old_six_builds(cls)         # the coach still measures the plan's old six items (coachkit.py)
        with contextlib.redirect_stdout(io.StringIO()):
            cli.do_build(cls.ws)
        cls.std = coach.make(cls.ws.build, 'standard')
        cls.pack, cls.facts = cls.std['pack'], cls.std['facts']

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def setUp(self):
        """A workspace root of its own for what a test keeps (the built data is shared and only read)."""
        self.root = tempfile.mkdtemp(dir=self.tmp.name)

    def plan(self, **kw):
        return valid_plan(self.pack, self.std['name'], **kw)

    def rows(self):
        return [r for r in facts.shots(self.ws.build) if r.get('vs') == 'AI']

    def brief_kept(self, length='standard'):
        coach.latest(self.root, self.ws.build, keep=True, length=length)
        return coach.kept(self.root)


class Facts(Base):
    def test_sample_has_a_plan(self):
        """The generated logs are enough for a training plan: six measures, a window, metrics, some sessions."""
        self.assertEqual([e['id'] for e in self.pack['plan']], [f'P{i}' for i in range(1, 7)])
        self.assertTrue(self.pack['metrics'] and self.pack['sessions'] and self.pack['findings'] and self.pack['missed'])

    def test_standard_investigates_every_measure(self):
        """Standard breaks down every measure; items on the same balls share one investigation."""
        inv = self.pack['investigations']
        self.assertEqual(set(inv), {'I-fh', 'I-bh', 'I-steady', 'I-fast', 'I-serve'})
        for iid, one in inv.items():
            self.assertTrue(one['breakdowns'], iid)
        for e in self.pack['plan']:
            self.assertIn(e['investigation'], inv)
            self.assertTrue(e['presets_shown'])
        self.assertEqual(next(e for e in self.pack['plan'] if e['key'] == 'easy')['investigation'], 'I-steady')

    def test_short_keeps_depth_for_what_is_worth_it(self):
        """Short: breakdowns and presets only for items worth PLAN_ON or the top two by worth."""
        pack, _ = facts.pack(self.ws.build, [], 'short')
        top = {e['id'] for e in sorted(pack['plan'], key=lambda e: e['worth_points_per_match'] or 0, reverse=True)[:2]}
        for e in pack['plan']:
            shown = (e['worth_points_per_match'] or 0) >= facts.PLAN_ON or e['id'] in top
            self.assertEqual(e['presets_shown'], shown, e['id'])
        deep = {e['investigation'] for e in pack['plan'] if e['presets_shown']}
        self.assertTrue(deep)
        for iid, one in pack['investigations'].items():
            self.assertEqual(bool(one['breakdowns']), iid in deep, iid)
        self.assertLess(len(pack['sessions']), len(self.pack['sessions']) + 1)
        self.assertLessEqual(len(pack['sessions']), facts.LENGTHS['short']['sessions'])
        self.assertLess(len(pack['missed']), len(self.pack['missed']))
        text = facts.text(pack)
        for e in pack['plan']:
            if not e['presets_shown']:
                for m in e['machine_presets']:
                    self.assertNotIn(f"[{m['id']}]", text)
            else:
                for m in e['machine_presets']:
                    self.assertIn(f"[{m['id']}]", text)

    def test_detailed_adds_more(self):
        """Detailed adds the EXTRA breakdown groups, and never fewer sessions or kinds of ball than standard."""
        det, _ = facts.pack(self.ws.build, [], 'detailed')
        std_groups = {k: set(v['breakdowns']) for k, v in self.pack['investigations'].items()}
        added = False
        for iid, one in det['investigations'].items():
            self.assertTrue(std_groups[iid] <= set(one['breakdowns']), iid)
            key = iid[2:]
            for g in set(one['breakdowns']) - std_groups[iid]:
                self.assertIn(g, facts.EXTRA[key])
                added = True
        self.assertTrue(added)
        self.assertGreaterEqual(len(det['sessions']), len(self.pack['sessions']))
        self.assertGreaterEqual(len(det['missed']), len(self.pack['missed']))
        self.assertEqual(det['length'], 'detailed')

    def test_length_must_be_known(self):
        with self.assertRaises(ValueError):
            facts.pack(self.ws.build, [], 'huge')

    def test_text_lines_have_ids(self):
        """Every fact line starts with its [id]; preset lines sit under the measure they belong to."""
        text = facts.text(self.pack)
        ids = [m.group(1) for m in re.finditer(r'(?m)^\[([^\]]+)\]', text)]
        for want in ('P1', 'F1', 'G1', 'I-fh', 'M-fh', self.pack['sessions'][0]['id']):
            self.assertIn(want, ids)
        self.assertEqual(len(ids), len(set(ids)))
        for line in text.splitlines():
            if line.startswith('   '):
                self.assertIn('ball machine preset [', line)

    def test_text_is_facts_only(self):
        """No plan titles, reasons or drills: the player's AI chooses what to coach."""
        text = facts.text(self.pack)
        with open(os.path.join(self.ws.build, 'plan.json'), encoding='utf-8') as f:
            rows = json.load(f)['rows']
        for r in rows:
            self.assertNotIn(r['title'], text)
            for k in ('why', 'drill'):
                if r.get(k):
                    self.assertNotIn(str(r[k]), text)
        for e in self.pack['plan']:
            self.assertNotIn(e['title'], text)
        self.assertNotIn('Drill', text)

    def test_every_id_in_the_text_is_accepted_by_the_checks(self):
        """A plan may cite any [id] the brief shows: exact ids, or breakdowns that resolve."""
        ids, presets = checks._ids(self.pack)
        bl = checks.blocks(self.facts)
        self.assertTrue(bl)
        for fid in re.findall(r'(?m)^\[([^\]]+)\]', self.facts):
            self.assertTrue(checks._evidence_ok(fid, ids, bl), fid)
            self.assertTrue(checks.resolve(fid, bl), fid)
            if '/' not in fid:
                self.assertIn(fid, ids)
        for p in presets:
            self.assertIn(f'[{p}]', self.facts)

    def test_measure_matches_the_pack(self):
        """measure() on a plan metric gives the pack's own value."""
        level, since = self.pack['player']['level'], self.pack['player']['recent_window']['from']
        for k, m in self.pack['metrics'].items():
            self.assertEqual(facts.measure(self.rows(), k, since=since, level=level), (m['now_pct'], m['tries']), k)
        with self.assertRaises(ValueError):
            facts.measure(self.rows(), {'filter': {}, 'value': 'nonsense'})

    def test_balls_that_did_not_get_over_are_named_apart(self):
        """Into the net, own side of the table and short of the net are three kinds of miss, named as the dashboard's
        Shot analysis names them; the legend says what each means, and the net-share measures count all three."""
        def shot(miss, since=150):
            return {'ok': miss is None, 'miss': miss, 'since': since, 'speed': 10, 'up': 8, 'cy': 95, 'cz': -150}
        rs = [shot(None, 150), shot(None, 160), shot('n', 200), shot('n', 210), shot('h'), shot('s'), shot('l')]
        self.assertEqual(facts.summary(rs)['misses'], {'into the net': 2, 'own side of the table': 1,
                                                       'short of the net': 1, 'long': 1})
        groups = facts.stats(rs, by='miss', min_n=1)['groups']
        self.assertEqual(set(groups), {'landed', 'into the net', 'own side of the table', 'short of the net', 'long'})
        self.assertEqual([facts.VALUES['net'](shot(m)) for m in ('n', 'h', 's', 'l', None)], [True, True, True, False, False])
        g = {'failed': 9, 'net': 2, 'own': 1, 'short': 3, 'long': 1, 'wide': 0, 'unreached': 2}
        self.assertEqual(facts._how(g), {'into the net': 2, 'own side of the table': 1, 'short of the net': 3, 'long': 1,
                                         'unreached': 2})
        self.assertIn(facts.MISS_LEGEND, self.facts)
        for k in ('return_net_share', 'rally_net_share'):
            self.assertIn('did not get over the net', self.pack['metrics'][k]['label'])
        self.assertNotIn('did not get over)', self.facts)

    def test_a_kind_of_miss_is_set_against_all_the_landed_balls(self):
        """In the miss breakdown, each kind of miss is compared with all the landed balls of that measure (the same
        landed medians as the measure's own landed-vs-missed), and the brief says so."""
        def shot(miss, since):
            return {'ok': miss is None, 'miss': miss, 'since': since, 'speed': 10, 'up': 8, 'cy': 95, 'cz': -150}
        rs = [shot(None, t) for t in range(140, 190, 5)] + [shot('n', t) for t in range(200, 250, 5)] + [shot('l', 150)]
        got = facts.stats(rs, by='miss', min_n=1)['groups']
        net = got['into the net']
        self.assertTrue(net['vs_landed_of_all'])
        self.assertEqual(net['landed_vs_missed']['ms_after_bounce'], [162.5, 222.5])
        self.assertEqual(net['landed_vs_missed_effect']['ms_after_bounce'], 'large difference')
        self.assertNotIn('landed_vs_missed', got['landed'])
        self.assertNotIn('vs_landed_of_all', facts.summary(rs))     # a group with landed balls keeps its own
        compared = 0
        for iid, inv in self.pack['investigations'].items():
            for name, s in (inv['breakdowns'].get('miss') or {}).items():
                if s.get('landed_vs_missed'):
                    compared += 1
                    self.assertTrue(s['vs_landed_of_all'], (iid, name))
                    for k, (landed, _) in s['landed_vs_missed'].items():
                        self.assertEqual(landed, inv['overall']['landed_vs_missed'][k][0], (iid, name, k))
        self.assertTrue(compared)
        self.assertIn('all landed balls vs these misses, medians: ', self.facts)


class Checks(Base):
    def run_check(self, rx, strict=True, sources=()):
        return checks.check(rx, self.pack, self.facts, source_ids=sources, strict_technique=strict)

    def errors_of(self, edit, **kw):
        got = self.run_check(changed(self.plan(), edit), **kw)
        self.assertFalse(got['ok'], got['errors'])
        return '\n'.join(got['errors'])

    def test_valid_plan_passes_strictly(self):
        got = self.run_check(self.plan())
        self.assertEqual((got['ok'], got['errors']), (True, []))
        self.assertEqual(got['stats']['drills_with_success'], 1)
        self.assertEqual(got['stats']['targets'], 1)
        self.assertEqual(got['stats']['technique_flags'], 0)

    def test_valid_plan_on_every_item(self):
        """A plan citing any of the six measures passes (their numbers and metrics all line up)."""
        for e in self.pack['plan']:
            got = self.run_check(self.plan(item=e['id']))
            self.assertTrue(got['ok'], (e['id'], got['errors']))

    def test_not_an_object(self):
        self.assertEqual(self.run_check([1])['errors'], ['not a JSON object'])

    def test_number_in_no_fact(self):
        def edit(rx):
            rx['focus'][0]['observations'][0]['text'] = 'You land 8123.7% of 725 tries.'
        self.assertNotIn(8123.7, checks.numbers_in(self.facts))
        self.assertIn('numbers not in the evidence: [8123.7]', self.errors_of(edit))

    def test_number_from_a_fact_not_cited(self):
        """A number that is in the facts, but not in the fact the observation cites."""
        p1 = checks.blocks(self.facts)['P1']
        other = next(n for n in checks.numbers_in(checks.blocks(self.facts)['P2'])
                     if n > 10 and not checks.grounded(n, checks.numbers_in(p1)))
        self.assertTrue(checks.grounded(other, checks.numbers_in(self.facts)))

        def edit(rx):
            rx['focus'][0]['observations'][0]['text'] = f'You land {other:g}% of the balls.'
        msg = self.errors_of(edit)
        self.assertIn('are not in the facts this observation cites', msg)
        self.assertNotIn('not in the evidence', msg)

    def test_unknown_evidence_id(self):
        def edit(rx):
            rx['focus'][0]['observations'][0]['evidence'] = ['Z99']
        self.assertIn('evidence id Z99 does not exist', self.errors_of(edit))

    def test_observation_without_evidence(self):
        def edit(rx):
            rx['focus'][0]['observations'][0]['evidence'] = []
        self.assertIn('cites no evidence', self.errors_of(edit))

    def test_body_word_in_an_observation(self):
        def edit(rx):
            rx['focus'][0]['observations'][0]['text'] = 'Your wrist is too stiff on these.'
        self.assertIn('talks about the body/racket', self.errors_of(edit))

    def test_unknown_metric(self):
        def edit(rx):
            rx['focus'][0]['targets'][0]['metric'] = 'nonsense'
        self.assertIn('target metric nonsense is not one of the metrics given', self.errors_of(edit))

    def test_now_pct_mismatch(self):
        def edit(rx):
            rx['focus'][0]['targets'][0]['now_pct'] += 7
        self.assertIn('differs from the measured', self.errors_of(edit))

    def test_target_not_better(self):
        def edit(rx):
            t = rx['focus'][0]['targets'][0]
            t['target_pct'] = t['now_pct'] - 3
        self.assertIn('is not better than now', self.errors_of(edit))

    def test_lower_is_better_metric_wants_a_lower_target(self):
        """For a share of misses, a higher target is the wrong way."""
        key = next(k for k, m in self.pack['metrics'].items() if m['lower_is_better'])
        m = self.pack['metrics'][key]

        def edit(rx):
            rx['focus'][0]['targets'] = [{'metric': key, 'now_pct': m['now_pct'], 'target_pct': m['now_pct'] + 2, 'min_tries': 100}]
        self.assertIn('is not better than now', self.errors_of(edit))

        def edit2(rx):
            rx['focus'][0]['targets'] = [{'metric': key, 'now_pct': m['now_pct'], 'target_pct': max(0, m['now_pct'] - 2), 'min_tries': 100}]
        self.assertTrue(self.run_check(changed(self.plan(), edit2))['ok'])

    def test_unknown_preset(self):
        def edit(rx):
            rx['focus'][0]['drills'][0]['ball_machine_preset'] = 'P1-nothing'
        self.assertIn('ball machine preset P1-nothing does not exist', self.errors_of(edit))

    def test_no_drill(self):
        def edit(rx):
            rx['focus'][0]['drills'] = []
        self.assertIn('no drill', self.errors_of(edit))

    def test_drill_without_success(self):
        def edit(rx):
            del rx['focus'][0]['drills'][0]['success']
        self.assertIn('has no success criterion', self.errors_of(edit))

    def test_no_target(self):
        def edit(rx):
            rx['focus'][0]['targets'] = []
        self.assertIn('no measurable target', self.errors_of(edit))

    def test_sources_not_given(self):
        def edit(rx):
            rx['focus'][0]['drills'][0]['sources'] = ['B3']
        self.assertIn("sources cited that were not given: ['B3']", self.errors_of(edit))
        got = self.run_check(changed(self.plan(), edit), sources=['B3'])
        self.assertTrue(got['ok'], got['errors'])
        self.assertEqual(got['stats']['distinct_sources'], 1)

    def test_cause_needs_a_confidence(self):
        def edit(rx):
            rx['focus'][0]['likely_causes'][0]['confidence'] = 'sure'
        self.assertIn('needs confidence low/medium/high', self.errors_of(edit))

    def test_open_bat_on_an_item_of_topspin_balls(self):
        """An open-bat cue on an item whose incoming balls are mostly topspin is a technique error."""
        leaning = [e for e in self.pack['plan'] if (checks.topspin_lean(self.pack, e) or 0) >= checks.TOPSPIN_LEAN]
        if not leaning:
            self.skipTest('no item in the generated data has mostly topspin balls')
        item = leaning[0]['id']

        def edit(rx):
            rx['focus'][0]['technique'][0]['cue'] = 'Open the bat a little and get under the ball.'
        rx = changed(self.plan(item=item), edit)
        got = self.run_check(rx)
        self.assertFalse(got['ok'])
        self.assertTrue(any('open bat against topspin' in e for e in got['errors']), got['errors'])
        soft = self.run_check(rx, strict=False)           # without strict_technique it is only a warning
        self.assertTrue(soft['ok'], soft['errors'])
        self.assertTrue(any('open bat against topspin' in w for w in soft['warnings']))
        # for backspin it is sound
        rx['focus'][0]['technique'][0]['cue'] = 'Against backspin, open the bat a little.'
        self.assertTrue(self.run_check(rx)['ok'])

    def test_open_bat_where_the_balls_are_not_topspin(self):
        """The same cue is left alone on an item whose balls lean to backspin."""
        backs = [e for e in self.pack['plan'] if (checks.topspin_lean(self.pack, e) or 0) < 0]
        if not backs:
            self.skipTest('no item in the generated data leans to backspin')

        def edit(rx):
            rx['focus'][0]['technique'][0]['cue'] = 'Open the bat a little and get under the ball.'
        rx = changed(self.plan(item=backs[0]['id']), edit)
        self.assertEqual(checks.item_flags(rx, self.pack), [])

    def test_units_in_a_cue(self):
        """Centimetres and milliseconds are for observations and targets, not for what the player does."""
        for cue in ('Meet it 30 cm in front of you.', 'Hit it about 200 ms after the bounce.'):
            def edit(rx, cue=cue):
                rx['focus'][0]['technique'][0]['cue'] = cue
            self.assertIn('unfeelable unit in a cue', self.errors_of(edit))

        def edit(rx):
            rx['focus'][0]['technique'][0]['cue'] = 'Meet it 30 cm in front of you.'
        soft = self.run_check(changed(self.plan(), edit), strict=False)
        self.assertTrue(soft['ok'])
        self.assertTrue(any('unfeelable unit' in w for w in soft['warnings']))

    def test_late_contact_on_an_item_about_pace(self):
        """Waiting for the ball to drop works against the 'easy' and 'fast' items."""
        def edit(rx):
            rx['focus'][0]['technique'][0]['cue'] = 'Wait for the ball to drop before you hit it.'
        fast = next(e['id'] for e in self.pack['plan'] if e['key'] == 'fast')
        rx = changed(self.plan(item=fast), edit)
        got = self.run_check(rx)
        self.assertTrue(any('late contact on this item' in e for e in got['errors']), got['errors'])

    def test_a_timing_cause_about_net_balls_is_checked_on_those_balls(self):
        """'You meet the net balls late' is checked against the balls that went into the net (set against all the
        landed balls), not against all the misses together, which can show no difference."""
        e = self.pack['plan'][0]
        pack = json.loads(json.dumps(self.pack))
        inv = pack['investigations'][e['investigation']]
        inv['overall']['landed_vs_missed']['ms_after_bounce'] = [168, 168]
        inv['overall']['landed_vs_missed_effect']['ms_after_bounce'] = 'no real difference'
        net = {'n': 35, 'landed_vs_missed': {'ms_after_bounce': [168, 192]},
               'landed_vs_missed_effect': {'ms_after_bounce': 'small difference'}, 'vs_landed_of_all': True}
        inv['breakdowns']['miss'] = {'into the net': net}

        def flags(text):
            def edit(rx):
                rx['focus'][0]['likely_causes'][0].update(text=text, confidence='medium')
            return [f for f in checks.item_flags(changed(self.plan(item=e['id']), edit), pack)
                    if f[1] == 'timing cause the numbers do not show']
        self.assertEqual(flags('On the net misses you meet the ball late, as it drops.'), [])
        self.assertEqual(flags('The balls you put into the net are met too late.'), [])
        self.assertTrue(flags('You meet the ball too late, as it drops.'))                  # all the misses: no difference
        net['landed_vs_missed']['ms_after_bounce'] = [168, 150]
        self.assertTrue(flags('On the net misses you meet the ball late, as it drops.'))   # those balls were met earlier


class Plans(Base):
    def test_read_a_fenced_block(self):
        self.assertEqual(plans.read(fenced({'a': 1}, chatter=False)), {'a': 1})
        self.assertEqual(plans.read(fenced({'a': 1})), {'a': 1})

    def test_read_a_bare_object_with_chatter(self):
        self.assertEqual(plans.read('Sure! {"a": {"b": [1, 2]}} Hope that helps.'), {'a': {'b': [1, 2]}})

    def test_read_tolerates_trailing_commas(self):
        self.assertEqual(plans.read('```json\n{"a": [1, 2,], "b": 3,}\n```'), {'a': [1, 2], 'b': 3})

    def test_read_without_json(self):
        for text in ('no plan here', '', None):
            with self.assertRaisesRegex(ValueError, 'no JSON'):
                plans.read(text)

    def test_read_broken_json(self):
        with self.assertRaisesRegex(ValueError, 'broken'):
            plans.read('{"a": [1, 2}')

    def test_read_a_list(self):
        """A JSON list is not a plan (a fenced list has no object to find, so it reads as no JSON)."""
        with self.assertRaises(ValueError):
            plans.read('```json\n[1, 2]\n```')
        with self.assertRaises(ValueError):
            plans.read('[1, 2]')

    def test_normalise_fractions(self):
        """Targets written as 0.77 for 77% are turned into percentages, with a note; others are left alone."""
        rx = self.plan()
        m = self.pack['metrics']['steady']
        t = rx['focus'][0]['targets'][0]
        t['now_pct'], t['target_pct'] = round(m['now_pct'] / 100, 4), 0.8
        notes = plans.normalise(rx, self.pack)
        self.assertEqual(len(notes), 1)
        self.assertAlmostEqual(t['now_pct'], m['now_pct'], delta=0.1)
        self.assertEqual(t['target_pct'], 80.0)
        before = json.dumps(self.plan())
        rx = self.plan()
        self.assertEqual(plans.normalise(rx, self.pack), [])
        self.assertEqual(json.dumps(rx), before)

    def test_check_passes_a_valid_answer(self):
        brief = self.brief_kept()
        got = plans.check(fenced(self.plan()), brief)
        self.assertEqual((got['ok'], got['errors'], got['fix']), (True, [], ''))
        self.assertEqual(got['plan']['brief'], self.std['name'])

    def test_check_gives_a_fix_message(self):
        brief = self.brief_kept()

        def edit(rx):
            rx['focus'][0]['drills'] = []
            rx['focus'][0]['targets'][0]['metric'] = 'nonsense'
        got = plans.check(fenced(changed(self.plan(), edit)), brief)
        self.assertFalse(got['ok'])
        self.assertEqual(len(got['errors']), 2)
        self.assertTrue(got['fix'].startswith('The dashboard checked your plan'))
        for e in got['errors']:
            self.assertIn(e, got['fix'])
        self.assertIn('```json', got['fix'])

    def test_check_unreadable_text(self):
        brief = self.brief_kept()
        got = plans.check('I could not make a plan.', brief)
        self.assertEqual((got['ok'], got['fix'], got['plan']), (False, plans.BROKEN, None))
        self.assertEqual(plans.check('{"a": [1, 2}', brief)['fix'], plans.BROKEN)

    def test_check_odd_shapes_give_errors_not_crashes(self):
        """Valid JSON of another shape (a number where a text belongs, a text where a list belongs) comes back as
        errors to fix, never as an exception."""
        brief = self.brief_kept()
        cases = {
            ('focus',): {}, ('focus', 0): 1, ('summary',): 5,
            ('focus', 0, 'observations'): 'You miss a lot.', ('focus', 0, 'observations', 0, 'text'): 5,
            ('focus', 0, 'observations', 0, 'evidence'): 'P1', ('focus', 0, 'likely_causes', 0, 'sources'): [{'id': 1}],
            ('focus', 0, 'technique', 0, 'cue'): ['Brush up'], ('focus', 0, 'drills', 0, 'progression'): 'a, then b',
            ('focus', 0, 'drills', 0, 'ball_machine_preset'): {'id': 'P1'}, ('focus', 0, 'drills', 0, 'mode'): ['x'],
            ('focus', 0, 'targets'): [1], ('focus', 0, 'targets', 0, 'min_tries'): '150 tries',
        }
        for path, value in cases.items():
            def edit(rx, path=path, value=value):
                at = rx
                for k in path[:-1]:
                    at = at[k]
                at[path[-1]] = value
            got = plans.check(fenced(changed(self.plan(), edit)), brief)
            self.assertFalse(got['ok'], path)
            self.assertTrue(got['errors'] and got['fix'], path)
        for v, ok in (('150', False), (0, False), (True, False), (12.5, False), (150.0, True), (150, True)):
            def edit(rx, v=v):
                rx['focus'][0]['targets'][0]['min_tries'] = v
            got = plans.check(fenced(changed(self.plan(), edit)), brief)
            self.assertEqual(got['ok'], ok, v)
            if not ok:
                self.assertIn('"min_tries" must be a whole number of tries', got['errors'][0])

        def edit(rx):
            rx['focus'][0]['observations'][0]['text'] = None       # a null where a text belongs is read as no text
        self.assertEqual(plans.check(fenced(changed(self.plan(), edit)), brief)['errors'], [])

    def test_a_kept_plan_of_any_shape_is_read_without_crashing(self):
        """A plan kept anyway, or edited by hand, may hold anything: the follow-up, the next brief's H facts, the
        Training plan rows and the Markdown copy read what they can and leave the rest."""
        rec = self.kept_plan()
        rows = self.rows()
        good = rec['plan']
        paths = []

        def walk(v, path):
            if path:
                paths.append(path)
            if isinstance(v, dict):
                for k, x in v.items():
                    walk(x, path + (k,))
            elif isinstance(v, list):
                for i, x in enumerate(v[:1]):
                    walk(x, path + (i,))
        walk(good, ())
        self.assertGreater(len(paths), 30)
        for path in paths:
            for odd in (None, 7, 'text', [], {}, [3], [{}], True):
                rx = json.loads(json.dumps(good))
                at = rx
                for k in path[:-1]:
                    at = at[k]
                at[path[-1]] = odd
                bad = dict(rec, plan=rx)
                plans.follow_up(bad, rows)
                plans.history([bad], rows)
                plans.page_rows(bad, rows)
                plans.markdown(bad)
            plans.track([bad], rows)
        for odd in (None, 7, 'text', [], {'focus': 3}):
            bad = dict(rec, plan=odd)
            self.assertEqual((plans.follow_up(bad, rows), plans.page_rows(bad, rows)), ([], []))
            self.assertEqual(plans.track([bad], rows)[0]['targets'], [])
            plans.history([bad], rows)
            plans.markdown(bad)
        # and the record's own fields, edited by hand
        for k in ('created', 'level', 'metrics_then', 'withdrawn', 'saved_at', 'id'):
            for odd in (None, 7, 'text', [], {}):
                plans.track([dict(rec, **{k: odd}), rec], rows)

    def test_min_tries_written_as_text_in_a_kept_plan(self):
        """A kept plan's min_tries is read as a whole number where it is one, else the default 100."""
        rec = self.kept_plan()
        t = rec['plan']['focus'][0]['targets'][0]
        for v, need in (('150 tries', 100), ('200', 200), (None, 100), (250, 250), (-3, 100), ('lots', 100)):
            self.assertEqual(plans.judge(dict(t, min_tries=v), self.rows(), rec)['min_tries'], need, v)

    def test_a_plan_item_in_brackets_is_that_item(self):
        """The brief writes ids in brackets ([P1]); an AI that copies them names the same item, on the page too."""
        brief = self.brief_kept()

        def edit(rx):
            rx['focus'][0]['plan_item'] = '[P1]'
        got = plans.check(fenced(changed(self.plan(), edit)), brief)
        self.assertTrue(got['ok'], got['errors'])
        rec = plans.keep(self.root, got['plan'], brief, got)
        row = plans.page_rows(rec, self.rows())[0]
        p1 = next(e for e in self.pack['plan'] if e['id'] == 'P1')
        self.assertEqual((row['item'], row['key']), ('P1', p1['key']))
        self.assertTrue(all(t['focus'] == 'P1' for t in plans.follow_up(rec, self.rows())))
        self.assertIn('worked on P1 ', plans.history([rec], self.rows())[0]['text'])
        self.assertIn('(P1)', plans.markdown(rec))
        self.assertEqual(plans.item_id('[P1-topspin]', 80), 'P1-topspin')

    def test_fix_message_limits_its_list(self):
        msg = plans.fix_message([f'problem {i}' for i in range(40)])
        self.assertIn('problem 24', msg)
        self.assertNotIn('problem 25', msg)

    def titled(self, title):
        """A valid plan of its own (plans differ by their focus title)."""
        def edit(rx):
            rx['focus'][0]['title'] = title
        return changed(self.plan(), edit)

    def test_keep_numbers_plans_and_withdraw_keeps_counting(self):
        brief = self.brief_kept()
        got = plans.check(fenced(self.plan()), brief)
        self.assertEqual(plans.load(self.root), [])
        r1 = plans.keep(self.root, got['plan'], brief, got)
        r2 = plans.keep(self.root, self.titled('Second'), brief, got)
        self.assertEqual((r1['id'], r2['id']), ('R1', 'R2'))
        self.assertEqual(r1['brief'], self.std['name'])
        self.assertEqual(r1['created'], self.pack['data_until'])
        self.assertEqual(r1['level'], self.pack['player']['level'])
        self.assertEqual(r1['metrics_then']['steady'], [self.pack['metrics']['steady']['now_pct'], self.pack['metrics']['steady']['tries']])
        self.assertEqual([r['id'] for r in plans.load(self.root)], ['R1', 'R2'])
        plans.withdraw(self.root, 'R2')
        r3 = plans.keep(self.root, self.titled('Third'), brief, got)
        self.assertEqual(r3['id'], 'R3')
        self.assertEqual([r['id'] for r in plans.load(self.root)], ['R1', 'R2', 'R3'])

    def test_keep_the_same_plan_twice_keeps_one(self):
        """A second paste of the plan in use (a double click, or a paste again after an error) keeps no copy; the
        same plan on another brief, or after the plan in use changed, is a plan of its own."""
        brief = self.brief_kept()
        got = plans.check(fenced(self.plan()), brief)
        r1 = plans.keep(self.root, got['plan'], brief, got)
        self.assertEqual(plans.keep(self.root, json.loads(json.dumps(got['plan'])), brief, got)['id'], 'R1')
        self.assertEqual([r['id'] for r in plans.load(self.root)], ['R1'])
        plans.keep(self.root, self.titled('Other'), brief, got)
        self.assertEqual(plans.keep(self.root, got['plan'], brief, got)['id'], 'R3')
        self.assertEqual(plans.keep(self.root, got['plan'], dict(brief, brief='brief-other'), got)['id'], 'R4')
        self.assertEqual(r1['id'], 'R1')

    def test_withdraw_unknown(self):
        with self.assertRaisesRegex(ValueError, 'no plan R9'):
            plans.withdraw(self.root, 'R9')

    def test_active_leaves_out_withdrawn(self):
        brief = self.brief_kept()
        got = plans.check(fenced(self.plan()), brief)
        plans.keep(self.root, got['plan'], brief, got)
        plans.keep(self.root, self.titled('Second'), brief, got)
        plans.withdraw(self.root, 'R1')
        recs = plans.load(self.root)
        self.assertTrue(recs[0]['withdrawn'])
        self.assertEqual([r['id'] for r in plans.active(recs)], ['R2'])

    def test_load_without_a_file(self):
        self.assertEqual(plans.load(os.path.join(self.root, 'nowhere')), [])

    def kept_plan(self, created=None, min_tries=None, title=None):
        brief = self.brief_kept()
        rx = self.titled(title) if title else self.plan()
        if min_tries:
            rx['focus'][0]['targets'][0]['min_tries'] = min_tries
        got = plans.check(fenced(rx), brief)
        rec = plans.keep(self.root, got['plan'], brief, got)
        if created:
            rec['created'] = created
        return rec

    def test_judge_not_played_yet(self):
        """Nothing after the moment the plan's data ended."""
        rec = self.kept_plan()
        rows = self.rows()
        for t in rec['plan']['focus'][0]['targets']:
            got = plans.judge(t, rows, rec)
            self.assertEqual((got['status'], got['after_tries']), ('not played yet', 0))
        self.assertEqual(plans.judge({'metric': 'nonsense'}, rows, rec)['status'], 'unknown metric')
        # a measure renamed with the ball names of version 2: a plan kept before then is not compared across the change
        self.assertEqual(plans.judge({'metric': 'serve'}, rows, dict(rec, names=None))['status'], 'measure changed')
        self.assertNotEqual(plans.judge({'metric': 'serve'}, rows, dict(rec, names=2))['status'], 'measure changed')

    def test_judge_measures_the_matches_since(self):
        """With the plan dated far back, every match counts as played since; the verdict waits for min_tries."""
        rec = self.kept_plan(created='2000-01-01 00:00:00', min_tries=10 ** 6)
        t = rec['plan']['focus'][0]['targets'][0]
        got = plans.judge(t, self.rows(), rec)
        self.assertGreater(got['after_tries'], 0)
        self.assertEqual(got['status'], 'too few tries yet')
        self.assertEqual(got['then_pct'], self.pack['metrics']['steady']['now_pct'])
        rec = self.kept_plan(created='2000-01-01 00:00:00', min_tries=20)
        got = plans.judge(rec['plan']['focus'][0]['targets'][0], self.rows(), rec)
        self.assertIn(got['status'], ('reached', 'better, target not reached', 'worse', 'no clear change'))
        self.assertIn('z', got)

    def test_judge_a_lower_is_better_metric(self):
        rec = self.kept_plan(created='2000-01-01 00:00:00')
        m = self.pack['metrics']['return_net_share']
        rec['metrics_then']['return_net_share'] = [m['now_pct'], m['tries']]
        got = plans.judge({'metric': 'return_net_share', 'target_pct': 0.0, 'min_tries': 10 ** 6}, self.rows(), rec)
        self.assertTrue(got['lower_is_better'])
        self.assertEqual(got['status'], 'too few tries yet')

    def test_follow_up_lists_every_target(self):
        rec = self.kept_plan()
        got = plans.follow_up(rec, self.rows())
        self.assertEqual([(g['focus'], g['metric']) for g in got], [('P1', 'steady')])

    def test_history_gives_h_facts_and_leaves_withdrawn_out(self):
        rec = self.kept_plan()
        records = plans.load(self.root)
        got = plans.history(records, self.rows())
        self.assertEqual([h['id'] for h in got], ['H1', 'H2', 'H3'])
        self.assertTrue(got[0]['text'].startswith(f"{rec['id']} (data until {rec['created']}) worked on P1 Keep the ball on the table"))
        self.assertIn('Cues: Brush the ball forward and finish high', got[0]['text'])
        self.assertIn('Drills: Ball machine block', got[0]['text'])
        # what it asked and what the logs show was done, apart from how its target went
        self.assertTrue(got[1]['text'].startswith(f"{rec['id']} P1 practice asked: "), got[1]['text'])
        self.assertTrue(got[1]['text'].endswith('Practice: not read from the logs yet.'), got[1]['text'])
        self.assertTrue(got[2]['text'].endswith(': not played yet.'), got[2]['text'])
        plans.withdraw(self.root, rec['id'])
        self.assertEqual(plans.history(plans.load(self.root), self.rows()), [])

    def test_history_looks_back_only_so_far(self):
        brief = self.brief_kept()
        got = plans.check(fenced(self.plan()), brief)
        for i in range(plans.LAST + 2):
            plans.keep(self.root, self.titled(f'Plan {i}'), brief, got)
        text = ' '.join(h['text'] for h in plans.history(plans.load(self.root), self.rows()))
        self.assertIn('R5 ', text)
        self.assertIn('R3 ', text)
        self.assertNotIn('R2 ', text)

    def test_period_runs_to_the_next_plan_still_used_or_a_stop(self):
        recs = [{'id': 'R1', 'created': '2026-01-01 10:00:00', 'saved_at': '2026-01-01T11:00:00'},
                {'id': 'R2', 'created': '2026-01-02 10:00:00', 'saved_at': '2026-01-02T11:00:00', 'withdrawn': '2026-01-02T12:00:00'},
                {'id': 'R3', 'created': '2026-01-03 10:00:00', 'saved_at': '2026-01-03T11:00:00'}]
        self.assertEqual(plans.period(recs, recs[0]), ('2026-01-02 10:00:00', 'R2'))     # R2 took over, though stopped since
        self.assertEqual(plans.period(recs, recs[1]), ('2026-01-02 12:00:00', 'stopped'))
        self.assertEqual(plans.period(recs, recs[2]), (None, None))                     # the plan in use runs on
        # stopped after the next plan was kept: its time ends at the next plan's data, and that plan is why
        recs[1]['withdrawn'] = '2026-01-05T09:00:00'
        self.assertEqual(plans.period(recs, recs[1]), ('2026-01-03 10:00:00', 'R3'))
        # stopped before the next one was kept: stopped, though the next plan's data ends its time first
        recs[0]['withdrawn'] = '2026-01-02T10:30:00'
        self.assertEqual(plans.period(recs, recs[0]), ('2026-01-02 10:00:00', 'stopped'))
        # the newest plan stopped: the one before it is in use again and runs on from its own data
        recs[2]['withdrawn'] = '2026-01-06T09:00:00'
        recs[1].pop('withdrawn')
        self.assertEqual(plans.period(recs, recs[1]), (None, None))
        self.assertEqual(plans.period(recs, recs[2]), ('2026-01-06 09:00:00', 'stopped'))

    def test_track_judges_each_plan_in_its_own_time(self):
        """Two plans split the matches at the moment the second one's data ends: the first is judged up to it, the
        second after it; each target's number after each match ends at what judge measures, and no match is counted
        twice."""
        brief = self.brief_kept()
        got = plans.check(fenced(self.plan()), brief)
        plans.keep(self.root, self.titled('First'), brief, got)
        plans.keep(self.root, self.titled('Second'), brief, got)
        recs = plans.load(self.root)
        rows = self.rows()
        level = recs[0]['level']
        keys = sorted({r['match'] for r in rows if r['level'] == level})
        self.assertGreater(len(keys), 3)
        cut = keys[len(keys) // 2]
        recs[0]['created'], recs[1]['created'] = '2000-01-01 00:00:00', cut
        first, second = plans.track(recs, rows)[::-1]
        self.assertEqual((second['id'], second['newest'], second['used'], second['upto'], second['ended_by']), ('R2', True, True, None, None))
        self.assertEqual((first['id'], first['newest'], first['used'], first['upto'], first['ended_by']), ('R1', False, True, cut, 'R2'))
        self.assertEqual(first['matches'] + second['matches'], len(keys))
        self.assertEqual(first['matches'], len([k for k in keys if k <= cut]))
        others = {r['match'] for r in rows if r['level'] != level}
        self.assertEqual(first['other_matches'] + second['other_matches'], len(others))
        for h, after, upto in ((first, '2000-01-01 00:00:00', cut), (second, cut, None)):
            (t,) = h['targets']
            self.assertEqual((t['focus'], t['metric']), ('P1', 'steady'))
            pct, n = facts.measure(rows, 'steady', level=level, after=after, upto=upto)
            self.assertEqual((t['after_pct'], t['after_tries']), (pct, n))
            got = t['runs']
            self.assertEqual((got[-1]['pct'], got[-1]['tries']), (pct, n))
            self.assertEqual([p['match'] for p in got], sorted({p['match'] for p in got}))
            self.assertTrue(all(a['tries'] < b['tries'] for a, b in zip(got, got[1:])))
            # each point counts every try up to its match, exactly
            mid = got[len(got) // 2]
            self.assertEqual((mid['pct'], mid['tries']), facts.measure(rows, 'steady', level=level, after=after, upto=mid['match']))
            self.assertEqual((h['first'], h['last']), (got[0]['date'], got[-1]['date']))
            self.assertEqual(t['by'], 'after the next 4 sessions')
        # the brief's H facts still judge a plan on every match since it
        since = plans.follow_up(recs[0], rows)[0]
        self.assertEqual(since['after_tries'], facts.measure(rows, 'steady', level=level, after='2000-01-01 00:00:00')[1])

    def test_track_lists_stopped_plans_and_the_newest_one_used(self):
        brief = self.brief_kept()
        got = plans.check(fenced(self.plan()), brief)
        plans.keep(self.root, self.titled('First'), brief, got)
        plans.keep(self.root, self.titled('Second'), brief, got)
        plans.withdraw(self.root, 'R2')
        got = plans.track(plans.load(self.root), self.rows())
        self.assertEqual([(h['id'], h['used'], h['newest'], h['ended_by']) for h in got],
                         [('R2', False, False, 'stopped'), ('R1', True, True, None)])
        self.assertEqual(plans.track([], self.rows()), [])

    def test_plan_history_on_the_command_line(self):
        from elevendash import cli
        ws = types.SimpleNamespace(root=self.root, build=self.ws.build)
        out = []
        self.assertEqual(cli.do_plan_history(ws, say=out.append), 0)
        self.assertTrue(out[0].startswith('No plan kept yet'))
        brief = self.brief_kept()
        got = plans.check(fenced(self.plan()), brief)
        plans.keep(self.root, self.titled('First'), brief, got)
        plans.keep(self.root, self.titled('Second'), brief, got)
        plans.withdraw(self.root, 'R1')
        out = []
        cli.do_plan_history(ws, say=out.append)
        label = self.pack['metrics']['steady']['label']
        self.assertEqual(len(out), 10)
        self.assertRegex(out[0], r'^R2, kept \d{4}-\d\d-\d\d \d\d:\d\d, in use: P1 Second\.$')
        self.assertTrue(out[1].startswith('  Since it (matches after '))
        self.assertIn(': 0 match(es) at level ', out[1])
        self.assertTrue(out[2].startswith('  P1 asked: '))
        self.assertTrue(out[3].startswith('  P1 done: '))
        self.assertTrue(out[4].startswith(f'  {label}: before '))
        self.assertTrue(out[4].endswith('(judged after 150 tries): not played yet.'))
        self.assertRegex(out[5], r'^R1, kept .*, stopped \d{4}-\d\d-\d\d \d\d:\d\d: P1 First\.$')
        self.assertTrue(out[6].startswith('  In its time (matches after '))

    def test_markdown_holds_the_plans_parts(self):
        rec = self.kept_plan()
        md = plans.markdown(rec)
        rx = rec['plan']['focus'][0]
        self.assertTrue(md.startswith('# Your coaching plan (R1)'))
        for bit in (rec['plan']['summary'], rx['title'], rx['observations'][0]['text'], rx['likely_causes'][0]['text'],
                    'Brush the ball forward and finish high.', 'It keeps the ball low over the net.', 'Ball machine block',
                    'ball machine preset P1-topspin', '15 of 20 land', 'Slow it down', rec['labels']['steady'],
                    'aim for', 'judged on at least 150 tries', 'What the data cannot show', 'Your swing.'):
            self.assertIn(bit, md)

    def test_page_rows_carry_cues_drills_and_targets(self):
        rec = self.kept_plan()
        e = self.pack['plan'][0]
        rows = plans.page_rows(rec, self.rows())
        self.assertEqual(len(rows), 1)
        r = rows[0]
        self.assertEqual((r['plan'], r['n'], r['item'], r['key'], r['item_title'], r['ok'], r['level'], r['brief']),
                         ('R1', 1, 'P1', e['key'], e['title'], True, rec['level'], self.std['name']))
        self.assertEqual((r['title'], r['summary']), ('Keep the ball on the table', 'Work on this first, because it costs most.'))
        self.assertEqual(r['seen'], [f"You land {e['now_pct']}% of {e['tries']} tries here."])
        self.assertEqual(r['cues'], [{'cue': 'Brush the ball forward and finish high.', 'why': 'It keeps the ball low over the net.'}])
        preset = e['machine_presets'][0]['id']
        self.assertEqual(r['drills'], [{'name': 'Ball machine block', 'setup': 'Machine at the preset.', 'sets': '3 sets of 20 balls',
                                        'success': '15 of 20 land', 'preset': preset, 'preset_key': e['key'],
                                        'preset_kind': preset.split('-', 1)[1],
                                        'progression': ['Slow it down', 'Play it as in a match']}])
        self.assertEqual([(t['metric'], t['status'], t['by']) for t in r['targets']],
                         [(e['key'], 'not played yet', 'after the next 4 sessions')])
        self.assertEqual(r['targets'][0]['then_pct'], self.pack['metrics'][e['key']]['now_pct'])

    def test_page_rows_take_plain_text_only(self):
        """What the page shows came from an AI: only text, cut short, and nothing that is not a cue or a drill."""
        rec = self.kept_plan()
        f = rec['plan']['focus'][0]
        f['technique'] += [{'cue': {'html': '<b>'}, 'why': 'no'}, {'cue': 'x' * 2000, 'why': ['a list']}, 'not a cue']
        f['observations'] += [{'text': ['a list']}, 'a plain line', None]
        f['drills'][0]['progression'] = ['ok', 5, None, '', {'a': 1}]
        f['drills'][0]['ball_machine_preset'] = 'somewhere else'
        f['drills'].append('not a drill')
        rec['plan']['focus'].append('not a focus')
        rows = plans.page_rows(rec, self.rows())
        self.assertEqual(len(rows), 1)
        cues = rows[0]['cues']
        self.assertEqual(len(cues), 2)
        self.assertEqual(rows[0]['seen'][1:], ['a plain line'])
        self.assertEqual((len(cues[1]['cue']), cues[1]['cue'][-1], cues[1]['why']), (600, '…', ''))
        d = rows[0]['drills']
        self.assertEqual(len(d), 1)
        self.assertEqual((d[0]['progression'], d[0]['preset_key'], d[0]['preset_kind']), (['ok', '5'], None, ''))

    def test_to_build_writes_the_newest_plan_used_and_removes_it_after(self):
        from elevendash import site
        build = os.path.join(self.root, 'build')
        shutil.copytree(self.ws.build, build)
        path = os.path.join(build, plans.PAGE + '.json')
        self.assertEqual(plans.to_build(self.root, build), [])
        self.assertFalse(os.path.exists(path))
        self.kept_plan()
        self.kept_plan(title='Second')
        rows = plans.to_build(self.root, build)
        self.assertEqual([r['plan'] for r in rows], ['R2'])
        with open(path, encoding='utf-8') as f:
            self.assertEqual(json.load(f), {'rows': rows})
        self.assertEqual(site.load_data(build)[plans.PAGE], rows)          # the page gets it like every dataset
        plans.withdraw(self.root, 'R2')
        self.assertEqual([r['plan'] for r in plans.to_build(self.root, build)], ['R1'])
        plans.withdraw(self.root, 'R1')
        self.assertEqual(plans.to_build(self.root, build), [])
        self.assertFalse(os.path.exists(path))
        self.assertNotIn(plans.PAGE, site.load_data(build))


class Coaching(Base):
    def test_name_of(self):
        self.assertEqual(coach.name_of('2026-02-04 21:50'), 'brief-2026-02-04-2150-standard')
        self.assertEqual(coach.name_of('2026-02-04 21:50', 'short'), 'brief-2026-02-04-2150-short')
        self.assertTrue(coach.NAME.match(coach.name_of('2026-02-04 21:50', 'detailed')))

    def test_stamp_is_when_the_newest_match_ended(self):
        self.assertRegex(coach.stamp(self.ws.build), r'^\d{4}-\d\d-\d\d \d\d:\d\d$')
        self.assertEqual(self.std['name'], coach.name_of(coach.stamp(self.ws.build)))
        self.assertIsNone(coach.stamp(os.path.join(self.root, 'no-build')))

    def test_latest_without_keep_writes_nothing(self):
        got = coach.latest(self.root, self.ws.build, keep=False)
        self.assertEqual((got['saved'], got['new'], got['name']), (False, False, self.std['name']))
        self.assertEqual(os.listdir(self.root), [])
        self.assertEqual(got['words'], len(got['text'].split()))
        self.assertIsNone(coach.kept(self.root))

    def test_latest_with_keep_writes_the_brief_and_its_facts(self):
        got = coach.latest(self.root, self.ws.build, keep=True)
        folder = os.path.join(self.root, 'export', 'coaching')
        self.assertEqual(sorted(os.listdir(folder)), [self.std['name'] + '.json', self.std['name'] + '.md'])
        self.assertEqual((got['saved'], got['new']), (True, True))
        self.assertEqual(got['file'], os.path.join(folder, self.std['name'] + '.md'))
        with open(got['file'], encoding='utf-8') as f:
            self.assertEqual(f.read(), got['text'])
        self.assertFalse(coach.latest(self.root, self.ws.build, keep=True)['new'])
        one = coach.kept(self.root, self.std['name'])
        self.assertEqual((one['brief'], one['length'], one['facts'], one['sources']), (self.std['name'], 'standard', self.facts, []))
        self.assertEqual(one['pack']['plan'][0]['id'], 'P1')
        self.assertEqual(coach.kept(self.root)['brief'], self.std['name'])

    def test_kept_newest(self):
        coach.latest(self.root, self.ws.build, keep=True, length='short')
        old = os.path.join(self.root, 'export', 'coaching', coach.name_of(self.std['stamp'], 'short') + '.json')
        os.utime(old, (1_000_000_000, 1_000_000_000))
        coach.latest(self.root, self.ws.build, keep=True, length='detailed')
        self.assertEqual(coach.kept(self.root)['length'], 'detailed')
        self.assertEqual(coach.kept(self.root, coach.name_of(self.std['stamp'], 'short'))['length'], 'short')

    def test_kept_refuses_other_names(self):
        coach.latest(self.root, self.ws.build, keep=True)
        for name in ('../x', 'brief-x', 'brief-2000-01-01-0000-standard', '', self.std['name'] + '/../x', '..\\x'):
            self.assertIsNone(coach.kept(self.root, name), name)

    def test_kept_ignores_a_damaged_file(self):
        coach.latest(self.root, self.ws.build, keep=True)
        with open(os.path.join(self.root, 'export', 'coaching', self.std['name'] + '.json'), 'w') as f:
            f.write('{"pack": 1')
        self.assertIsNone(coach.kept(self.root))

    def test_the_brief_text(self):
        text = self.std['text']
        name = self.std['name']
        self.assertTrue(text.startswith('# Table tennis coaching brief (standard)'))
        self.assertIn(plans.RULES, text)
        self.assertIn('## EVIDENCE\n\n' + self.facts, text)
        self.assertIn(plans.NO_BOOKS, text)
        self.assertIn(plans.ANSWER.replace('{brief}', name), text)
        self.assertIn(f'Brief: {name}.', text)
        self.assertNotIn('{brief}', text)
        self.assertNotIn('EARLIER PLANS AND WHAT HAPPENED SINCE', text)
        self.assertEqual(coach.brief(self.ws.build), text)

    def test_the_brief_has_no_chinese(self):
        self.assertFalse(re.search('[\u4e00-\u9fff]', self.std['text']))

    def test_sizes_for_the_three_lengths(self):
        got = coach.sizes(self.root, self.ws.build)
        self.assertEqual(list(got), ['short', 'standard', 'detailed'])
        self.assertTrue(all(isinstance(n, int) and n > 0 for n in got.values()))
        self.assertLess(got['short'], got['standard'])
        self.assertLess(got['standard'], got['detailed'])
        self.assertEqual(got['standard'], len(self.std['text'].split()))
        self.assertEqual(os.listdir(self.root), [])

    def test_length_must_be_known(self):
        with self.assertRaises(ValueError):
            coach.make(self.ws.build, 'huge')

    def test_a_kept_plan_shows_in_the_next_brief(self):
        before = coach.make(self.ws.build, 'standard', self.root)
        self.assertNotIn('EARLIER PLANS AND WHAT HAPPENED SINCE', before['text'])
        brief = self.brief_kept()
        got = plans.check(fenced(self.plan()), brief)
        plans.keep(self.root, got['plan'], brief, got)
        after = coach.make(self.ws.build, 'standard', self.root)
        self.assertIn('EARLIER PLANS AND WHAT HAPPENED SINCE:\n[H1] R1 (data until', after['text'])
        self.assertEqual(after['name'], before['name'])
        self.assertEqual([h['id'] for h in after['pack']['history']], ['H1', 'H2', 'H3'])
        # the H facts are citable in the next plan
        ids, _ = checks._ids(after['pack'])
        self.assertIn('H1', ids)
        plans.withdraw(self.root, 'R1')
        self.assertNotIn('EARLIER PLANS AND WHAT HAPPENED SINCE', coach.make(self.ws.build, 'standard', self.root)['text'])

    def test_no_matches(self):
        empty = workspace.init(os.path.join(self.tmp.name, 'empty'))
        for fn in (lambda: coach.make(empty.build), lambda: coach.latest(empty.root, empty.build, keep=True),
                   lambda: coach.sizes(empty.root, empty.build)):
            with self.assertRaisesRegex(ValueError, 'no match data'):
                fn()
        self.assertFalse(os.path.exists(os.path.join(empty.root, 'export')))


class CommandLine(Base):
    def setUp(self):
        """A copy of the workspace to run the commands on (they write into the workspace they are given)."""
        super().setUp()
        self.dir = os.path.join(self.root, 'ws')
        shutil.copytree(self.ws.root, self.dir)

    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(['--dir', self.dir] + list(args))
        return code, out.getvalue(), err.getvalue()

    def answer(self, rx):
        path = os.path.join(self.root, 'answer.txt')
        with open(path, 'w', encoding='utf-8') as f:
            f.write(fenced(rx))
        return path

    def folder(self):
        return os.path.join(self.dir, 'export', 'coaching')

    def test_coach_out_dash_prints_the_brief(self):
        code, out, _ = self.run_cli('coach', '--out', '-')
        self.assertEqual(code, 0)
        self.assertEqual(out.strip(), self.std['text'].strip())
        self.assertFalse(os.path.exists(self.folder()))

    def test_coach_length(self):
        code, out, _ = self.run_cli('coach', '--length', 'short', '--out', '-')
        self.assertEqual(code, 0)
        self.assertIn('Table tennis coaching brief (short)', out)

    def test_coach_keeps_in_export_coaching(self):
        code, out, _ = self.run_cli('coach')
        self.assertEqual(code, 0)
        self.assertIn(self.std['name'], out)
        self.assertEqual(sorted(os.listdir(self.folder())), [self.std['name'] + '.json', self.std['name'] + '.md'])

    def test_coach_out_file_is_not_kept(self):
        dest = os.path.join(self.root, 'mine.md')
        code, out, _ = self.run_cli('coach', '--out', dest)
        self.assertEqual(code, 0)
        self.assertIn('It is not kept', out)
        with open(dest, encoding='utf-8') as f:
            self.assertEqual(f.read(), self.std['text'])
        self.assertFalse(os.path.exists(self.folder()))

    def test_plan_without_a_kept_brief(self):
        code, out, _ = self.run_cli('plan', self.answer(self.plan()))
        self.assertEqual(code, 1)
        self.assertIn('No brief is kept yet', out)
        self.assertFalse(os.path.exists(os.path.join(self.dir, 'plans.json')))

    def test_plan_passes_and_is_kept(self):
        self.run_cli('coach')
        code, out, _ = self.run_cli('plan', self.answer(self.plan()))
        self.assertEqual(code, 0, out)
        self.assertIn('it passes.', out)
        self.assertIn('Kept as R1', out)
        self.assertEqual([r['id'] for r in plans.load(self.dir)], ['R1'])

    def test_plan_fails_with_the_fix_message(self):
        self.run_cli('coach')

        def edit(rx):
            rx['focus'][0]['drills'] = []
        code, out, _ = self.run_cli('plan', self.answer(changed(self.plan(), edit)))
        self.assertEqual(code, 1)
        self.assertIn('1 problem(s).', out)
        self.assertIn('Paste this back to your AI', out)
        self.assertIn('no drill', out)
        self.assertIn('The dashboard checked your plan', out)
        self.assertNotIn('Kept as', out)
        self.assertEqual(plans.load(self.dir), [])

    def test_plan_keep_keeps_a_failing_one(self):
        self.run_cli('coach')

        def edit(rx):
            rx['focus'][0]['drills'] = []
        code, out, _ = self.run_cli('plan', self.answer(changed(self.plan(), edit)), '--keep')
        self.assertEqual(code, 1)
        self.assertIn('Kept as R1', out)
        rec = plans.load(self.dir)[0]
        self.assertFalse(rec['ok'])
        self.assertTrue(rec['errors'])

    def test_plan_kept_steers_the_page_and_the_ball_machine(self):
        """A kept plan goes into build/ai_plan.json at once and at every build; machine picks its items by default."""
        path = os.path.join(self.dir, 'build', plans.PAGE + '.json')
        code, before, _ = self.run_cli('machine')
        self.assertEqual(code, 0)
        self.assertIn('[x]: still to work on', before)
        self.run_cli('coach')
        item = [e for e in self.pack['plan'] if e['machine_presets']][-1]     # the picks differ from the plan's own
        code, out, _ = self.run_cli('plan', self.answer(self.plan(item=item['id'])))
        self.assertEqual(code, 0, out)
        self.assertIn('Train in game picks its items', out)
        with open(path, encoding='utf-8') as f:
            self.assertEqual([(r['plan'], r['key']) for r in json.load(f)['rows']], [('R1', item['key'])])
        os.remove(path)
        self.run_cli('build')
        self.assertTrue(os.path.exists(path))
        code, out, _ = self.run_cli('machine')
        self.assertEqual(code, 0)
        picked = [line.split()[1] for line in out.splitlines() if line.startswith('[x] ')]
        self.assertEqual(picked, [item['key']])
        self.assertIn('[x]: in your AI plan R1, put by default', out)
        self.assertNotEqual([line.split()[1] for line in before.splitlines() if line.startswith('[x] ')], picked)
        plans.withdraw(self.dir, 'R1')
        self.run_cli('build')
        self.assertFalse(os.path.exists(path))
        self.assertEqual(self.run_cli('machine')[1], before)

    def test_plan_from_unreadable_text(self):
        self.run_cli('coach')
        path = os.path.join(self.root, 'bad.txt')
        with open(path, 'w', encoding='utf-8') as f:
            f.write('sorry, no plan today')
        code, out, _ = self.run_cli('plan', path)
        self.assertEqual(code, 1)
        self.assertIn(plans.BROKEN, out)
        self.assertEqual(plans.load(self.dir), [])


if __name__ == '__main__':
    unittest.main()
