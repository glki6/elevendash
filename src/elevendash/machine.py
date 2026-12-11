"""A ball as settings for Eleven's own ball machine (Practice, ball machine, advanced settings).

The ball machine launches a ball from a point it is told, in a direction, at a speed and with a spin. The game logs
every preset it saves (BallLauncherSettings.json) and every ball it launches, and the two match exactly, as measured
on a player's logs on 2026-12-01:
  - speed is in m/s;
  - horizontalAngle and verticalAngle are degrees: the aim left or right of straight down the table, and up or down;
  - topBottom and leftRight are turns a second about two axes square to the flight: topBottom about the level one
    (+ is topspin), leftRight about the other;
  - the ball leaves from the preset's position plus (0, 1.207, 1.800) m, moved 0.119 m along the horizontal aim.
In an AI match the AI plays from the same end as the machine (+z, the player at -z), so a ball the AI hit, taken as it
left the bat, turns straight into a preset. Screw (spin about the flight) is not worked out: every preset measured had
it at 0, so which way the game counts it is unknown.
"""
import datetime
import json
import math
import random
import string

BASE_Y, BASE_Z, ARM = 1.207, 1.800, 0.119      # metres: the launch point of a preset at position (0, 0, 0)

# ---- the game's ball machine file -------------------------------------------------------------------------------
# The game keeps every preset in settings/BallLauncherSettings.json (the File Sharing folder `settings`), reads it at
# every launch and writes it on every save in the ball machine's menu. Every value is a string ("True", "0.39"); the
# layout is two-space indents with "key":value and no space, and no newline at the end. The dashboard's presets are
# told apart from the player's own by their Description, which starts with MARK.
# From the game's update of December 2026 the file also has drills: lists of presets by key ({shotKey, isActive}).
# noDrillDrill is the plain ball machine as a drill, listing every preset with its switch; the game keeps that list in
# step with shots.data on every save (same keys, same isActive). specialDrills are the game's lists of shots saved from
# play (QuickShotSave), userDrills the player's own. Built-in drills are not in the file.
FILE = 'BallLauncherSettings.json'
QUEST_DIR = 'settings'
MARK = 'From Eleven Dashboard'
MAX_FILE = 4 << 20              # the largest ball machine file read (a preset is under 1 KB)
PLAN_ON = 0.15                  # an item is on the training plan from this gain on (as on the page)
PRESET_KEYS = ('Description', 'isActive', 'position', 'direction', 'spin', 'speedAndRate', 'DataName', 'CanUpdate')
# English only: the game's menu may have no Chinese letters.
NAME = {'easy': 'Slower ball', 'steady': 'Slower ball', 'fast': 'Fast ball', 'bh': 'Serve to BH side', 'fh': 'Serve to FH side'}
WHAT = {'easy': "the AI's slower balls in rallies", 'steady': "the AI's slower balls in rallies",
        'fast': "the AI's fast balls in rallies", 'bh': "the AI's serves to your backhand side",
        'fh': "the AI's serves to your middle or forehand side"}
FIELDS = ('x', 'y', 'z', 'h', 'v', 'speed', 'tb', 'lr', 'every')


def dump(v, ind=0):
    """JSON in the game's own layout: two-space indents, "key":value with no space, letters outside ASCII kept; a list
    as [ and its items each on their own lines, one step in, and ] on a line of its own."""
    pad = '  ' * (ind + 1)
    if isinstance(v, dict):
        if not v:
            return '{}'
        items = [pad + json.dumps(k, ensure_ascii=False) + ':' + dump(x, ind + 1) for k, x in v.items()]
        return '{\n' + ',\n'.join(items) + '\n' + '  ' * ind + '}'
    if isinstance(v, list):         # the newer files' drills: each item on its own lines, the bracket on its own line
        items = [pad + dump(x, ind + 1) for x in v]
        return '[\n' + (',\n'.join(items) + '\n' if items else '') + '  ' * ind + ']'
    return json.dumps(v, ensure_ascii=False)


def read(data):
    """A ball machine file (bytes or text) as a dict, or ValueError when it is not one."""
    if isinstance(data, bytes):
        if len(data) > MAX_FILE:
            raise ValueError('the ball machine file is larger than any the game writes')
        data = data.decode('utf-8-sig')
    try:
        v = json.loads(data)
    except ValueError:
        raise ValueError('the ball machine file is not JSON') from None
    shots = v.get('shots') if isinstance(v, dict) else None
    presets = shots.get('data') if isinstance(shots, dict) else None
    if not isinstance(presets, dict) or not all(isinstance(p, dict) for p in presets.values()):
        raise ValueError('that is not a ball machine file (no shots.data)')
    return v


def ours(p):
    return str(p.get('Description', '')).startswith(MARK)


def _num(x):
    s = ('%.4f' % x).rstrip('0').rstrip('.')
    return '0' if s in ('-0', '') else s


TEMPLATE = {'Description': '', 'isActive': 'False',
            'position': {'raw': {'x': '0', 'y': '0', 'z': '0'}, 'spread': {'x': '0', 'y': '0', 'z': '0'}},
            'direction': {'raw': {'horizontalAngle': '0', 'verticalAngle': '0'}, 'spread': {'horizontalAngle': '0', 'verticalAngle': '0'}},
            'spin': {'raw': {'topBottom': '0', 'leftRight': '0', 'screw': '0'}, 'spread': {'topBottom': '0', 'leftRight': '0', 'screw': '0'}},
            'speedAndRate': {'raw': {'speed': '0', 'secondsPerLaunch': '1', 'PostDelay': '0'},
                             'spread': {'speed': '0', 'secondsPerLaunch': '0', 'PostDelay': '0'}},
            'DataName': '', 'CanUpdate': 'True'}


def _preset(r, name, about, made, on):
    """One plan_machine row as a preset, keys in the game's order."""
    p = json.loads(json.dumps(TEMPLATE))
    p['Description'] = f'{MARK}, training plan: {about} with {r["kind"]}, from your recent sessions. Made {made}.'
    p['isActive'] = 'True' if on else 'False'
    p['position'] = {'raw': {'x': _num(r['x']), 'y': _num(r['y']), 'z': _num(r['z'])},
                     'spread': {'x': _num(r['xSpread']), 'y': _num(r['ySpread']), 'z': _num(r['zSpread'])}}
    p['direction'] = {'raw': {'horizontalAngle': _num(r['h']), 'verticalAngle': _num(r['v'])},
                      'spread': {'horizontalAngle': _num(r['hSpread']), 'verticalAngle': _num(r['vSpread'])}}
    p['spin'] = {'raw': {'topBottom': _num(r['tb']), 'leftRight': _num(r['lr']), 'screw': '0'},
                 'spread': {'topBottom': _num(r['tbSpread']), 'leftRight': _num(r['lrSpread']), 'screw': '0'}}
    p['speedAndRate'] = {'raw': {'speed': _num(r['speed']), 'secondsPerLaunch': _num(r['every']), 'PostDelay': '0'},
                         'spread': {'speed': _num(r['speedSpread']), 'secondsPerLaunch': '0', 'PostDelay': '0'}}
    p['DataName'] = name
    return p


def needs(r):
    """Still to work on, as the page splits the plan: not at its target, and not worth under PLAN_ON points a match."""
    return r.get('status') != 'reached' and not (r.get('gain') is not None and r['gain'] < PLAN_ON)


def choices(plan_rows, machine_rows):
    """Every item of the training plan that has ball machine settings, in the plan's order, on the AI side (the machine
    plays the AI's balls): [(plan row, [machine rows], still to work on)]."""
    out = []
    rows = [r for r in plan_rows or [] if isinstance(r.get('level'), (int, float)) and not isinstance(r.get('level'), bool)
            and isinstance(r.get('key'), str)]
    for r in sorted(rows, key=lambda r: r.get('rank') or 0):
        ms = sorted([m for m in machine_rows or [] if m.get('item') == r['key'] and m.get('level') == r['level']],
                    key=lambda m: m.get('order', 0))
        if ms:
            out.append((r, ms, needs(r)))
    return out


def plan_items(plan_rows, machine_rows, picks=None):
    """The items to put on the ball machine, in the plan's order: [(plan row, [machine rows])]. picks: the item keys
    picked on the page; None means every item still to work on. Two items about the same ball (both slower-ball
    items) give it once. ValueError for a pick that has no settings, or for none at all."""
    every = choices(plan_rows, machine_rows)
    if picks is None:
        chosen = [(r, ms) for r, ms, need in every if need]
    else:
        if not isinstance(picks, (list, tuple)) or not all(isinstance(k, str) for k in picks):
            raise ValueError('items must be a list of plan item keys')
        known = {r['key'] for r, _, _ in every}
        unknown = [k for k in picks if k not in known]
        if unknown:
            raise ValueError('These items have no ball machine settings: ' + ', '.join(unknown[:5]))
        if not picks:
            raise ValueError('Pick at least one item to train.')
        chosen = [(r, ms) for r, ms, _ in every if r['key'] in picks]
    out, seen = [], set()
    for r, ms in chosen:
        sig = tuple(tuple(m.get(f) for f in FIELDS) for m in ms)
        if sig not in seen:
            seen.add(sig)
            out.append((r, ms))
    return out


def merge(current, plan_rows, machine_rows, picks=None, today=None, rng=None):
    """The player's ball machine file with the picked items' presets in it (picks: see plan_items).

    current: the file now on the Quest (bytes or text). The dashboard's presets from before (Description starting with
    MARK) are taken out; the player's own are kept as they are, only switched off, so the machine sends the plan's ball
    alone. Each picked item gets a numbered group after the player's highest number (49.1, 49.2 ...); the first
    item's presets are switched on, the others are there to switch on in the game.
    Returns (text, info): the file in the game's layout, and {added: [{name, number ('49.1'), group (49), on, item,
    title, title_zh}], removed, kept, top (the player's own highest number, 0 for none), items}."""
    cur = read(current)
    items = plan_items(plan_rows, machine_rows, picks)
    if not items:
        raise ValueError('Nothing on the training plan needs work with ball machine settings: pick an item already working.'
                         if choices(plan_rows, machine_rows) else 'no item of the training plan has ball machine settings yet')
    today = today or datetime.date.today().isoformat()
    rng = rng or random.SystemRandom()
    new = json.loads(json.dumps(cur))
    data = new['shots']['data']
    removed = [k for k, p in data.items() if ours(p)]
    for k in removed:
        del data[k]
    for p in data.values():
        if 'isActive' in p:
            p['isActive'] = 'False'
    nums = [int(str(p.get('DataName', '')).split('.')[0]) for p in data.values() if str(p.get('DataName', '')).split('.')[0].isdigit()]
    top = max(nums, default=0)
    added = []
    for gi, (r, ms) in enumerate(items):
        for i, m in enumerate(ms, 1):
            while True:
                sid = ''.join(rng.choice(string.ascii_uppercase) for _ in range(6))
                if sid not in data:
                    break
            name = '%d.%d %s %s' % (top + 1 + gi, i, NAME.get(r['key'], r['key']), m['kind'])
            data[sid] = _preset(m, name, WHAT.get(r['key'], r.get('title', r['key'])), today, gi == 0)
            added.append({'name': name, 'number': '%d.%d' % (top + 1 + gi, i), 'group': top + 1 + gi, 'on': gi == 0,
                          'item': r['key'], 'title': r.get('title', ''), 'title_zh': r.get('title_zh', '')})
    _drills_in_step(new, set(removed))
    return dump(new), {'added': added, 'removed': len(removed), 'kept': len(data) - len(added), 'top': top,
                       'items': [r['key'] for r, _ in items]}


def _drills_in_step(v, removed):
    """The drills of a newer file kept in step with shots.data, as the game keeps them: presets taken out leave every
    drill's list, the plain machine's list (noDrillDrill) takes each preset's switch from shots.data, and presets new to
    it join it at the end. A file without drills is left as it is."""
    data = v['shots']['data']
    plain = v.get('noDrillDrill')
    lists = [plain] + [d for k in ('userDrills', 'specialDrills') if isinstance(v.get(k), list) for d in v[k]]
    for d in lists:
        if isinstance(d, dict) and isinstance(d.get('shots'), list):
            d['shots'] = [s for s in d['shots'] if not (isinstance(s, dict) and s.get('shotKey') in removed)]
    if not (isinstance(plain, dict) and isinstance(plain.get('shots'), list)):
        return
    listed = set()
    for s in plain['shots']:
        if isinstance(s, dict) and s.get('shotKey') in data:
            if 'isActive' in data[s['shotKey']]:
                s['isActive'] = data[s['shotKey']]['isActive']
            listed.add(s['shotKey'])
    plain['shots'] += [{'shotKey': k, 'isActive': p.get('isActive', 'False')} for k, p in data.items() if k not in listed]


RALLY_SPREAD = 0.5      # a rally ball preset's spread, as a share of the half-width of the AI's middle half


def spread(q1, q3, item):
    """A preset setting's spread from the quartiles of the AI's balls for a plan item: half the width of their middle
    half, and RALLY_SPREAD of that for a rally ball. The machine draws each setting on its own, while in the balls a
    preset comes from they go together, so at the full width a speed or an elevation at its edge sends a rally ball
    long or into the net (builddata, plan_machine). The serve items (bh, fh) keep it whole."""
    return (q3 - q1) / 2 * (1.0 if item in ('bh', 'fh') else RALLY_SPREAD)


def preset(pos, vel, rr):
    """The ball machine settings that launch this ball, or None.

    pos, vel, rr: where the ball was, its velocity (m/s) and its rotation rate (degrees a second) as it left the bat,
    in the frame where the player stands at -z (mirror a ball first when the player stood at +z).
    Returns {x, y, z (m), h, v (degrees), speed (m/s), tb, lr (turns a second)}."""
    if not pos or not vel or not rr:
        return None
    vx, vy, vz = vel
    sp = math.sqrt(vx * vx + vy * vy + vz * vz)
    if not sp or vz >= 0:           # not on its way to the player
        return None
    dx, dy, dz = vx / sp, vy / sp, vz / sp
    lev = math.hypot(dx, dz)
    h = math.atan2(-dx, -dz)
    ax, az = dz / lev, -dx / lev                    # the topspin axis: level, square to the flight
    bx, by, bz = dy * az, dz * ax - dx * az, -dy * ax   # the flight crossed with it
    rx, ry, rz = rr
    return {'x': pos[0] + ARM * math.sin(h), 'y': pos[1] - BASE_Y, 'z': pos[2] - BASE_Z + ARM * math.cos(h),
            'h': math.degrees(h), 'v': math.degrees(math.asin(max(-1.0, min(1.0, dy)))), 'speed': sp,
            'tb': (rx * ax + rz * az) / 360, 'lr': -(rx * bx + ry * by + rz * bz) / 360}
