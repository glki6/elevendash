"""How a miss ended: Shot analysis (landing.call) and the point replay's landing call (verdict() in the template) must
name every miss the same way. Made-up contacts for each kind of ending, and every miss of the demo data."""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'src'))
from elevendash import cli, landing  # noqa: E402

TEMPLATE = os.path.join(ROOT, 'src', 'elevendash', 'web', 'index.template.html')
NODE = shutil.which('node')
E = ('', '', '')


# Contacts in the replay's fields, your view: cm, 1/1000 s, velocities in 0.1 m/s ([x, y up, z]). Your half is z < 0.
def hit(x, z, y, t, post, who='y', shot='D', pre=E):
    return ['h', x, z, y, t, who, 60, 20, shot, 0, *pre, *post, *E]


def bounce(x, z, t, pre=E):
    return ['b', x, z, 78, t, *pre]


def net(x, z, y, t, pre=E):
    return ['n', x, z, y, t, *pre]


def floor(x, z, y, t, pre=E):
    return ['o', x, z, y, t, *pre]


SERVE = [hit(0, -170, 110, 0, (0, 10, 50), shot='S'), bounce(0, -80, 200, (0, -25, 50))]
# name: (contacts, the call Shot analysis gives, the replay's kind, its how, out at a corner)
CASES = {
    'into the net, back onto the floor': ([hit(0, -150, 95, 0, (0, 20, 80)), net(0, -2, 85, 200, (0, 0, 70)),
                                           floor(10, -30, 2, 700, (0, -40, -5))], 'n', 'net', '', False),
    # off the net the drawn flight bends back over it before it comes down on your side: it still did not cross
    'into the net, off it to the floor beside your half': ([hit(12, -130, 110, 0, (-30, -5, 108)), net(-24, -2, 92, 125, (-25, -24, 92)),
                                                           floor(-190, -6, 2, 1000, (-15, -48, -3))], 'n', 'net', '', False),
    'into the net, back onto your half': ([hit(0, -150, 95, 0, (0, 20, 80)), net(0, -2, 85, 200, (0, 0, 70)),
                                           bounce(5, -40, 500, (0, -20, -20))], 'n', 'net', '', False),
    'your own half': ([hit(0, -150, 95, 0, (0, -5, 40)), bounce(10, -30, 400, (0, -20, 40))], 'h', 'own', '', False),
    'backwards off the bat to the floor behind you': ([hit(-55, -158, 94, 0, (-11, 71, -33), pre=(-16, 19, -64)),
                                                        floor(-167, -482, 2, 1250, (-8, -62, -8))], 's', 'short', '', False),
    'off the side of your half': ([hit(60, -150, 95, 0, (30, 5, 40)), floor(120, -60, 2, 600, (30, -40, 40))], 's', 'short', '', False),
    'under the table': ([hit(88, -189, 95, 0, (-8, -5, 90)), floor(69, 32, 2, 240, (-8, -30, 90))], 's', 'short', '', False),
    'long': ([hit(0, -150, 100, 0, (0, 20, 100)), floor(5, 300, 2, 900, (0, -50, 80))], 'l', 'out', 'long', False),
    'wide': ([hit(0, -150, 100, 0, (60, 15, 70)), floor(150, 80, 2, 800, (60, -40, 60))], 'w', 'out', 'wide', False),
    'out at a corner, more long than wide': ([hit(0, -150, 100, 0, (25, 20, 110)), floor(110, 350, 2, 1000, (25, -50, 100))],
                                             'l', 'out', 'long', True),
    'out at a corner, more wide than long': ([hit(0, -150, 100, 0, (70, 20, 75)), floor(260, 240, 2, 1100, (70, -50, 70))],
                                             'w', 'out', 'wide', True),
    'a serve into the net, back onto your half': (SERVE + [net(0, -2, 85, 400, (0, 0, 50)), bounce(5, -30, 600, (0, -20, -20))],
                                                 'n', 'net', '', False),
    'a serve that bounced twice on your half': (SERVE + [bounce(0, -30, 500, (0, -20, 40))], 'h', 'own', '', False),
    'a serve straight onto the far half': ([hit(0, -170, 117, 0, (-13, 18, 44), shot='S'), bounce(-37, 29, 516, (-12, -25, 40))],
                                           'o', 'fault', '', False),
    'a serve that missed the table': ([hit(0, -170, 110, 0, (0, -20, 30), shot='S'), floor(0, -150, 2, 450, (0, -40, 30))],
                                      's', 'short', '', False),
    'landed': ([hit(0, -150, 100, 0, (0, 20, 80)), bounce(10, 80, 500, (0, -25, 60))], '', 'in', '', False),
    'the log stops': ([hit(0, -150, 95, 0, (0, 20, 80))], 'u', None, '', False),
    "the AI's shot into the net": ([hit(0, 150, 100, 0, (0, 10, -80), who='a'), net(0, 2, 85, 200, (0, 0, -70)),
                                    floor(0, 40, 2, 600, (0, -40, 5))], 'n', 'net', '', False),
    "the AI's shot long": ([hit(0, 150, 100, 0, (0, 20, -100), who='a'), floor(-5, -300, 2, 900, (0, -50, -80))], 'l', 'out', 'long', False),
}
CODE = {'net': 'n', 'own': 'h', 'short': 's', 'fault': 'o', 'in': '', None: 'u'}


def track(fields):
    """The replay track of these contacts, as builddata.replay_track writes it (a log that stops in mid-air goes on)."""
    rows = [list(f) for f in fields]
    if rows[-1][0] != 'o':
        end = rows[-1]
        rows.append(['x', end[1], end[2] + 30, end[3], end[4] + 400])
    return ';'.join(','.join(map(str, f)) for f in rows)


def replay_calls(tracks):
    r = subprocess.run([NODE, os.path.join(ROOT, 'tests', 'replay_calls.cjs'), TEMPLATE], input=json.dumps(tracks),
                       capture_output=True, text=True, encoding='utf-8', timeout=120)
    if r.returncode:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


class Builder(unittest.TestCase):
    def test_each_kind(self):
        for name, (fields, code, *_) in CASES.items():
            last = max(i for i, f in enumerate(fields) if f[0] == 'h')
            self.assertEqual(landing.call(fields, last), code, name)

    def test_stops_at_the_next_hit(self):
        # a shot the opponent took before it came down: nothing says how it would have ended
        fields = [hit(0, -150, 95, 0, (0, 20, 80)), hit(10, 140, 100, 300, (0, 10, -80), who='a'), floor(0, -300, 2, 900)]
        self.assertEqual(landing.call(fields, 0), 'u')

    def test_contacts_after_a_long_gap_are_not_part_of_the_point(self):
        fields = [hit(0, -150, 95, 0, (0, 20, 80)), bounce(10, -30, 400 + landing.GAP + 1)]
        self.assertEqual(landing.call(fields, 0), 'u')


@unittest.skipUnless(NODE, 'node is not installed')
class Replay(unittest.TestCase):
    def test_each_kind(self):
        names = list(CASES)
        got = replay_calls([track(CASES[k][0]) for k in names])
        for name, call in zip(names, got):
            fields, code, kind, how, corner = CASES[name]
            want = None if kind is None else [kind, how, corner]
            self.assertEqual(call, want, name)
            self.assertEqual(how[:1] if kind == 'out' else CODE[kind], code, name)


@unittest.skipUnless(NODE, 'node is not installed')
class Demo(unittest.TestCase):
    """Every miss of yours in the demo data that ended its point: Shot analysis names it as its replay does."""

    def test_every_miss(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = os.path.join(tmp, 'demo')
            with contextlib.redirect_stdout(io.StringIO()):
                cli.main(['demo', ws])
            build = os.path.join(ws, 'build')
            tracks = {}
            for f in os.listdir(build):
                if f.startswith('replay_') and f.endswith('.json') and not f.endswith('_h.json'):
                    with open(os.path.join(build, f), encoding='utf-8') as fh:
                        tracks.update((r['key'], r['track']) for r in json.load(fh)['rows'])
            with open(os.path.join(build, 'shots.json'), encoding='utf-8') as fh:
                rows = json.load(fh)['rows']
        misses = []
        for row in rows:
            for one in (row.get('s') or '').split(';'):
                a = one.split(',')
                if len(a) < 6 or a[4] == '1' or a[3] == 'X':
                    continue
                g, p = a[0].split('.')
                key = f"{row['key']}|{g}|{p}"
                tr = tracks.get(key)
                if tr and sum(s.startswith('h,') for s in tr.split(';')) == int(a[1]):      # the point's last shot
                    misses.append((key, a[5], tr))
        self.assertGreater(len(misses), 100)
        got = replay_calls([tr for _, _, tr in misses])
        kinds = set()
        for (key, code, _), call in zip(misses, got):
            said = 'u' if call is None else call[1][:1] if call[0] == 'out' else CODE[call[0]]
            self.assertEqual(code, said, key)
            kinds.add(code)
        self.assertTrue({'n', 'l'} <= kinds, kinds)      # the demo player misses into the net and long


if __name__ == '__main__':
    unittest.main()
