"""Ball machine practice, read from the game's own log: when the player used the ball machine, how many balls each
preset launched and how many of them the player's bat touched. The follow-up of a plan from the player's own AI
(plans.track, plans.history) takes it as the evidence that the plan's ball machine drills were done.

What the log holds while the ball machine is open (from the GAME STATE line into ballMachine to the one out of it, or
the end of the log):
  * every ball the machine launches: "Sending ball toss to opponent: p v" (where and how fast), or in older game
    versions "Sending ball hit to opponent: p v r" (with its spin); as the ball machine opens, the same line also puts
    the game's ball away under the floor (p:(0,-100,0), no speed), which is no ball;
  * every touch of the player's bat: a "Dynamic Collision..." block, whose post-collision state older versions also
    echo as a "hit" line with the same numbers (that echo is not a launch);
  * the machine's presets, as the JSON the game writes on every save and loads at start-up.
There are no bounce, net or score lines in it, so whether a ball went back onto the table is not read here: only
balls launched and balls touched.

Which preset launched a ball: the ball's start turned back into preset settings (machine.preset) fits a preset when
each setting lies within the preset's value plus or minus its spread. When several fit, the one switched on in the
presets as saved before or after the ball, else the one that also fits most of the balls around it (a drill keeps to
a few presets for a while), else the closest to its middle. The game writes its on/off switches late, so they decide
only between presets that fit. The dashboard's own presets (machine.MARK) say which training plan item they are for, in
their Description (machine.item_in); a preset from before items were kinds of ball names none, so its balls count as
other ball machine balls.

build/practice.json holds the runs, and build/practice.cache what each log read as, with the log's size, so a build
reads only the logs that are new or have grown. Both hold counts and the presets' names only: no log lines, no account
details.
"""
import bisect
import hashlib
import json
import os
import re

from . import __version__, logstore, machine

FILE = 'practice.json'          # in the build folder: the runs
CACHE = 'practice.cache'        # in the build folder: each log's runs and size, so unchanged logs are not read again
SCHEMA = 1
MAX_LAG = 1.6                   # seconds from a launch to the bat touch that belongs to it
IDLE = 300.0                    # seconds without a ball that end a run (the headset was put down)
WINDOW = 10                     # balls either side that count when telling presets apart
EPS = {'x': 0.003, 'y': 0.003, 'z': 0.003, 'h': 0.05, 'v': 0.05, 'speed': 0.01, 'tb': 0.3, 'lr': 0.3}
LINE = re.compile(r'^\[(\d+)/(\d+)/(\d+) (\d+:\d+:\d+)\](?:\[(\d+),)?')
STATE = re.compile(r'GAME STATE PREV (\S+) CURRENT (\S+)')
LAUNCH = re.compile(r'Sending ball (toss|hit) to opponent: p:\(([^)]*)\)\s+v:\(([^)]*)\)(?:\s+r:\(([^)]*)\))?')
POST = re.compile(r'postCollisionState:\{pos:\(([^)]*)\),vel:\(([^)]*)\)')


def _v3(s):
    try:
        v = tuple(float(x) for x in s.split(','))
    except (AttributeError, ValueError):
        return None
    return v if len(v) == 3 else None


def _flat(p):
    """A preset as the game saved it, as numbers: {name, on, ours, description, raw: {...}, spread: {...}}."""
    def num(group, part, k):
        try:
            return float(((p.get(group) or {}).get(part) or {}).get(k, 0))
        except (AttributeError, TypeError, ValueError):
            return 0.0
    keys = {'x': ('position', 'x'), 'y': ('position', 'y'), 'z': ('position', 'z'),
            'h': ('direction', 'horizontalAngle'), 'v': ('direction', 'verticalAngle'),
            'tb': ('spin', 'topBottom'), 'lr': ('spin', 'leftRight'), 'speed': ('speedAndRate', 'speed')}
    return {'name': str(p.get('DataName', ''))[:80], 'on': str(p.get('isActive', '')).lower() == 'true', 'ours': machine.ours(p),
            'description': str(p.get('Description', ''))[:300],
            'raw': {k: num(g, 'raw', f) for k, (g, f) in keys.items()},
            'spread': {k: num(g, 'spread', f) for k, (g, f) in keys.items()}}


# The presets the dashboard wrote before its plan items were kinds of ball named their item by a label at the start of the
# name ('49.1 Slower ball light backspin'), for these items of the six-item plan; a plan kept from then still asks for them.
OLD_LABELS = {'Slower ball': ('easy', 'steady'), 'Fast ball': ('fast',), 'Serve to BH side': ('bh',),
              'Serve to FH side': ('fh',)}


def items_of(p):
    """The training plan items (keys) a preset of the table is for: the one its Description names, or for a preset of the
    six-item plan the items its name's label stood for. () for a preset of the player's own."""
    key = machine.item_in(p.get('description'))
    if key:
        return (key,)
    m = re.match(r'\s*\d+\.\d+\s+(.+)$', p.get('name') or '') if p.get('ours') else None
    for label in sorted(OLD_LABELS, key=len, reverse=True) if m else ():
        if m[1].startswith(label + ' '):
            return OLD_LABELS[label]
    return ()


def _table(text):
    """{id: preset} from the ball machine JSON, or None."""
    try:
        data = json.loads(text)['shots']['data']
        return {k: _flat(p) for k, p in data.items() if isinstance(p, dict)}
    except (ValueError, KeyError, TypeError, AttributeError):
        return None


def events(lines):
    """The ball machine events of a log, in order: dicts with ev 'state' (frm, to), 'presets' (table), 'launch' (pos,
    vel, rr: None in the newer logs) or 'touch', each with ms (the game's clock in milliseconds since the app started:
    it keeps running while the headset sleeps; None on a line without it) and wall ('YYYY-MM-DD HH:MM:SS', the
    line's clock, as matches are keyed)."""
    out = []
    buf = head = None           # a ball machine JSON being read, and the line it began on
    last = None                 # the newest bat touch (position and velocity after it), to tell its echo from a launch
    wall, ms = None, None
    for raw in lines:
        line = raw.rstrip('\r\n')
        if buf is not None:
            if line.rstrip() == '}':
                buf.append('}')
                table = _table('\n'.join(buf))
                if table is not None:
                    out.append(dict(head, ev='presets', table=table))
                buf = None
                continue
            if not line.startswith('['):
                if not buf and line.startswith('notnull:'):
                    line = line[line.index('{'):] if '{' in line else '{'
                buf.append(line)
                continue
            buf = None              # it ended without its closing brace: give up on it
        t = LINE.match(line)
        if not t:
            continue
        wall = f'{t[3]}-{t[1]}-{t[2]} {t[4]}'
        ms = int(t[5]) if t[5] else None
        head = {'ms': ms, 'wall': wall}
        if 'GAME STATE PREV' in line:
            m = STATE.search(line)
            if m:
                out.append(dict(head, ev='state', frm=m[1], to=m[2]))
        elif 'BallLauncherSettings.json' in line and 'Saving Json to (' in line and line.rstrip().endswith('{'):
            buf = ['{']
        elif 'Loading Settings JSON for object' in line and 'BallLauncherDeviceSettings' in line:
            buf = []
        elif 'postCollisionState:' in line and 'originalPost' not in line:
            m = POST.search(line)
            if m and _v3(m[1]) and _v3(m[2]):
                last = _v3(m[1]) + _v3(m[2])
                out.append(dict(head, ev='touch'))
        elif 'Sending ball ' in line and 'to opponent: p:' in line:
            m = LAUNCH.search(line)
            pos, vel = (_v3(m[2]), _v3(m[3])) if m else (None, None)
            if not pos or not vel or pos[1] < 0:
                continue            # pos[1] < 0: the ball put away under the floor, not launched
            if m[1] == 'hit' and last and all(abs(a - b) < 1e-3 for a, b in zip(pos + vel, last)):
                last = None         # the echo of the player's own touch, not a launch
                continue
            out.append(dict(head, ev='launch', pos=pos, vel=vel, rr=_v3(m[4]) if m[4] else None))
    return out


def fitting(ball, table, after=None):
    """The presets of the table that could have launched this ball: [(id, closeness, on)], closeness 0 at the preset's
    middle. after: the presets as next saved (a preset switched on in either copy counts as on)."""
    if not table:
        return []
    got = machine.preset(ball['pos'], ball['vel'], ball['rr'] or (0.0, 0.0, 0.0))
    if got is None:
        return []
    keys = ('x', 'y', 'z', 'h', 'v', 'speed') + (('tb', 'lr') if ball['rr'] else ())
    out = []
    for pid, p in table.items():
        score = 0.0
        for k in keys:
            tol = p['spread'][k] + EPS[k]
            d = abs(got[k] - p['raw'][k])
            if d > tol:
                break
            score += (d / tol) ** 2
        else:
            out.append((pid, score, p['on'] or bool(after and pid in after and after[pid]['on'])))
    return out


def attribute(fits, window=WINDOW):
    """One preset id for each ball of a run (None when none fits), from fitting() of each."""
    sets = [{f[0] for f in fl} for fl in fits]
    out = []
    for i, fl in enumerate(fits):
        if len(fl) < 2:
            out.append(fl[0][0] if fl else None)
            continue
        lo, hi = max(0, i - window), min(len(fits), i + window + 1)
        near = {pid: sum(1 for j in range(lo, hi) if pid in sets[j]) for pid, _, _ in fl}
        out.append(min(fl, key=lambda f: (not f[2], -near[f[0]], f[1]))[0])
    return out


COMBO_GAP = 4.0     # seconds: the longest time between a combo's balls in a drill (builddata's gaps are under 4 s)


def _ball(p):
    """(combo key, which ball, of how many) for a preset of one of the dashboard's combos (machine.BALL), kept by the
    player or not, else None."""
    m = machine.BALL.search(p['description']) if p else None
    key = m and machine.item_in(p['description'])
    return (key, int(m[1]), int(m[2])) if key else None


def in_order(picked, fits, tables, at=None):
    """attribute's picks, with a combo's balls given to it in order: a drill plays them so, while the plain list's switches
    (which attribute goes by first) do not say which drill is played. A ball a combo's preset fits, launched within
    COMBO_GAP just before or after a ball given to the combo's ball before or after it, is that ball of the combo, though
    another preset fits it as well (one of the plan's for the same ball, say). tables: the presets for each ball, by id;
    at: each ball's time in ms (None: not known)."""
    out = list(picked)
    ball = lambda i, pid: _ball(tables[i].get(pid)) if pid is not None else None      # noqa: E731
    close = lambda i: not at or at[i] is None or at[i + 1] is None or at[i + 1] - at[i] <= 1000 * COMBO_GAP    # noqa: E731

    def move(i, j, step):
        c = ball(j, out[j])
        if c and 1 <= c[1] + step <= c[2]:
            out[i] = next((pid for pid, _, _ in fits[i] if ball(i, pid) == (c[0], c[1] + step, c[2])), out[i])
    for i in range(len(out) - 2, -1, -1):       # the ball before one of a combo's: its ball before
        if close(i):
            move(i, i + 1, -1)
    for i in range(1, len(out)):                # the ball after one of a combo's: its ball after
        if close(i - 1):
            move(i, i - 1, 1)
    return out


def _around(saves, ms):
    """The presets as last saved before ms, and as next saved after it."""
    before = after = None
    for t, table in saves:
        if t is None or ms is None:
            continue
        if t <= ms:
            before = table
        elif after is None:
            after = table
    return (before if before is not None else after), after


def _run(evs, saves):
    balls = [e for e in evs if e['ev'] == 'launch']
    if not balls:
        return None
    fits = [fitting(b, *_around(saves, b['ms'])) for b in balls]
    picked = in_order(attribute(fits), fits, [_around(saves, b['ms'])[0] or {} for b in balls], [b['ms'] for b in balls])
    touched = [False] * len(balls)
    at = [b['ms'] for b in balls]
    if None not in at:
        for e in evs:
            if e['ev'] == 'touch' and e['ms'] is not None:
                i = bisect.bisect_right(at, e['ms']) - 1
                if i >= 0 and (e['ms'] - at[i]) / 1000 <= MAX_LAG:
                    touched[i] = True
    by = {}
    for b, pid, hit in zip(balls, picked, touched):
        if pid is None:
            name, ours, items = None, False, ()
        else:
            p = _around(saves, b['ms'])[0][pid]
            name, ours, items = p['name'], p['ours'], items_of(p)
        one = by.setdefault((name, ours, items), {'name': name, 'ours': ours, 'items': list(items), 'balls': 0, 'touched': 0})
        one['balls'] += 1
        one['touched'] += hit
    known = [p for k, p in by.items() if k[0] is not None]
    return {'start': balls[0]['wall'], 'end': max(evs[-1]['wall'], balls[-1]['wall']), 'balls': len(balls),
            'touched': sum(touched), 'unknown': sum(p['balls'] for k, p in by.items() if k[0] is None),
            'presets': sorted(known, key=lambda p: (-p['balls'], p['name']))}


def runs(lines, idle=IDLE):
    """Every ball machine run in a log's lines, oldest first: one visit to the ball machine, cut where no ball came
    for more than idle seconds. Each: {start, end (the log's clock), balls, touched (balls the bat touched), unknown
    (balls no preset fits), presets: [{name, ours (the dashboard's), item (the training plan item it is for, a kind of
    ball's key, or None), balls, touched}], most balls first}."""
    saves, visit, visits = [], None, []
    for e in events(lines):
        if e['ev'] == 'presets':
            saves.append((e['ms'], e['table']))
        elif e['ev'] == 'state':
            if e['to'] == 'ballMachine' and visit is None:
                visit = []
            elif e['frm'] == 'ballMachine' and visit is not None:
                visits.append(visit)
                visit = None
        elif visit is not None:
            visit.append(e)
    if visit is not None:
        visits.append(visit)
    out = []
    for v in visits:
        part, last = [], None
        for e in v + [None]:
            if e is None or (last is not None and e['ms'] is not None and e['ms'] - last > idle * 1000):
                got = _run(part, saves) if part else None
                if got:
                    out.append(got)
                part = []
            if e is None:
                break
            part.append(e)
            if e['ms'] is not None:
                last = e['ms']
    return out


def reader_key():
    """Which code read the logs: a change to it reads every log again (the version stands in where sources are not
    files, as in the Windows app)."""
    h = hashlib.sha256(f'schema {SCHEMA}'.encode())
    for mod in (machine, logstore):
        try:
            with open(mod.__file__, 'rb') as f:
                h.update(f.read())
        except (OSError, TypeError):
            h.update(__version__.encode())
    try:
        with open(__file__, 'rb') as f:
            h.update(f.read())
    except (OSError, TypeError):
        h.update(__version__.encode())
    return h.hexdigest()[:16]


def update(logs_dir, build):
    """Read the ball machine practice of every log in logs_dir into build/practice.json, taking the logs unchanged
    since the last time from build/practice.cache. A log that cannot be read is left out (and tried again next time).
    Returns the runs, oldest first, each with its log's name."""
    path = os.path.join(build, FILE)
    cache = os.path.join(build, CACHE)
    key = reader_key()
    try:
        with open(cache, encoding='utf-8') as f:
            old = json.load(f)
        old = old.get('logs') if isinstance(old, dict) and old.get('reader') == key and isinstance(old.get('logs'), dict) else {}
    except (OSError, ValueError):
        old = {}
    logs = {}
    for name, p in logstore.files(logs_dir).items():
        try:
            size = logstore.size(p)
        except OSError:
            continue
        was = old.get(name)
        if isinstance(was, dict) and was.get('size') == size and isinstance(was.get('runs'), list):
            logs[name] = was
            continue
        try:
            with logstore.open_text(p) as f:
                logs[name] = {'size': size, 'runs': runs(f)}
        except Exception:       # a log this cannot read: leave it out, the rest of the build stands
            continue
    rows = sorted((dict(r, log=name) for name, v in logs.items() for r in v['runs']), key=lambda r: (r['start'], r['log']))
    os.makedirs(build, exist_ok=True)
    for where, what in ((cache, {'reader': key, 'logs': logs}), (path, {'rows': rows})):
        tmp = where + '.part'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(what, f, ensure_ascii=False, separators=(',', ':'))
        os.replace(tmp, where)
    return rows


def rows(build):
    """The runs the last build read, oldest first; None when no build has read the logs for practice yet."""
    try:
        with open(os.path.join(build, FILE), encoding='utf-8') as f:
            got = json.load(f)['rows']
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return [r for r in got if isinstance(r, dict) and isinstance(r.get('start'), str)] if isinstance(got, list) else None
