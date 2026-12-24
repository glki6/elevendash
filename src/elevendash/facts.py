"""The measured facts for a coaching brief (coach.py), from the built data (build/), never from the logs.

- shots(build): every shot record of the player, decoded (what came in, what they did, how it missed, ball timing).
- metric(key): a measure a coaching target can be set on, by its key. Each is computed from the shot records and points,
  so a target set today can be measured again later ("did it work?", plans.py). Three kinds: METRICS, offered to the AI
  beside the plan's measures; a plan item's measure, named by its kind's key (item_metric: the share landed of every ball
  of that kind, which is what the plan counts, so it can be judged after the item has left the plan); and LEGACY, the
  six measures the plan had before its items were kinds of ball, kept only to judge plans kept then.
- pack(build, history, length): the facts as JSON with an id on every fact (P plan items, F match-level facts, G kinds
  of ball missed most, I investigations of each item, M metrics, S sessions, H earlier plans and what happened),
  and text(pack) for the brief. A plan must cite these ids, and checks.py checks that it does.

stats(rows, filt, by) is the investigation tool: any filter, grouped by any field, with landed rate, how misses missed,
and the ball's measured speed, spin, launch angle, contact height, distance from the net and timing after the bounce.
All of these are ball measurements. None of them observes the player's body, grip or racket directly.
"""
import json
import os
import statistics
from collections import Counter, defaultdict

from . import drills, kinds, names

SHOT_FIELDS = ['n', 'role', 'shot', 'ok', 'miss', 'speed', 'top', 'win', 'cx', 'cy', 'inShot', 'inSpeed', 'inTop', 'bx', 'bz',
               'since', 'rise', 'cls', 'up', 'cz', 'lx', 'lz', 'kind', 'sd', 'inSd', 'sk']      # builddata.SHOT_FIELDS, after the point id
INT = {'n', 'ok', 'speed', 'top', 'win', 'cx', 'cy', 'inSpeed', 'inTop', 'bx', 'bz', 'since', 'up', 'cz', 'lx', 'lz', 'sd', 'inSd'}
# the stroke letters of builddata.SHOT_CODE (names.STROKES); X is a ball the player never touched, - a hit the log has no
# state after
SHOT_NAME = {'S': 'serve', 'D': 'drive', 'L': 'loop', 'P': 'push', 'C': 'chop', 'X': 'not reached', '-': 'not measured'}
# builddata.landing_call splits a ball that did not get over the net into n (into it), h (onto the player's own half)
# and s (down off the table on their side without touching the net); the facts name the three apart, as the
# dashboard's Shot analysis does (tested 2026-12-03: plans as good as with one merged 'net' kind, and fewer of them
# told the player to open the bat against topspin), and the net-share measures count all three
NOT_OVER = ('n', 'h', 's')
MISS_NAME = {'n': 'into the net', 'h': 'own side of the table', 's': 'short of the net', 'l': 'long', 'w': 'wide',
             'o': 'other', 'u': 'unknown', 'x': 'not reached'}
MISS_LEGEND = ("HOW A MISS ENDED: into the net (it touched the net and came down on the player's side); own side of the "
               "table (it bounced on the player's own half); short of the net (it came down off the table on the "
               "player's side without touching the net); long or wide (it crossed the net and missed the table); not "
               "reached (no bat contact). The two net-share measures count the first three together.")
# what the spin names mean (names.py; research/DEFINITIONS.md), for the player's AI: the kinds are named off the bat,
# and what a ball carries when it reaches the receiver's bat is not the same
SPIN_LEGEND = ("HOW SPIN IS NAMED (spin_in, serves): by the spin as the ball left the hitter's bat, judged against its "
               "speed. Heavy backspin keeps backspin through a bounce, so a rally ball of that kind reaches the bat with "
               "backspin; light backspin is turned into light topspin by the bounce; topspin lands below rolling; heavy "
               "topspin lands rolling or faster and kicks on. A serve is named by the spin the server put on it, but it "
               "bounces on the server's own half first, which takes most of its backspin: in the logs measured, every backspin "
               "serve (cut down to about -0.5 of rolling off the bat) met the receiver's bat with topspin; a harder cut "
               "may keep some. Strokes are named from the ball too: push or chop = backspin off the bat (push met over "
               "the table), loop = heavy topspin, drive = other topspin.")


def _miss(code, default=None):
    return MISS_NAME.get(code or 'u', code if default is None else default)


SPIN_NAME = dict(names.KIND_NAME)       # B heavy backspin, b light backspin, t topspin, T heavy topspin
SIDE_NAME = {'B': 'backhand side', 'F': 'forehand side', 'M': 'middle', '-': 'unknown side'}
# sidespin by how far it bends the ball over the table's length (names.curve): light from a ball's width, heavy from
# half a bat's width; the ball that came in your view (cls), your own shot as you see it (sk)
CURVE_NAME = {'b': 'light sidespin curving toward your backhand side', 'B': 'heavy sidespin curving toward your backhand side',
              'f': 'light sidespin curving toward your forehand side', 'F': 'heavy sidespin curving toward your forehand side',
              'n': 'no sidespin', '-': 'unknown sidespin'}
MY_CURVE_NAME = {'l': 'light sidespin curving to your left', 'L': 'heavy sidespin curving to your left',
                 'r': 'light sidespin curving to your right', 'R': 'heavy sidespin curving to your right',
                 'n': 'no sidespin', '-': 'unknown sidespin'}
_L = names.LENGTH_THIRD
DEPTH_NAME = {'s': f'short (under {_L:.2f} m from net)', 'h': f'middle ({_L:.2f}-{2 * _L:.2f} m)',
              'l': f'long (over {2 * _L:.2f} m)', '-': 'unknown depth'}      # thirds of a half table, names.depth_of
FAST = names.FAST                 # m/s, the pace filter
TIME_MS = tuple(round(e * 1000) for e in names.TIME_EDGES)      # 'since' is in ms


def _rows(build, name):
    try:
        with open(os.path.join(build, name + '.json'), encoding='utf-8') as f:
            return json.load(f)['rows']
    except (FileNotFoundError, KeyError, ValueError):
        return []


def level_names(build):
    """What the reader sees of the numbers matches stand at (patches.called): {100: '100', 1100: '100 (old AI)'}."""
    return {r['level']: r.get('name') or str(r['level']) for r in _rows(build, 'levels')}


def shots(build):
    """Every shot record of the player at every match, decoded. Speeds in m/s, angles in degrees, cm, ms."""
    matches = {m['key']: m for m in _rows(build, 'matches')}
    called = level_names(build)
    won = {p['key']: p['won'] for p in _rows(build, 'points')}
    out = []
    for row in _rows(build, 'shots'):
        m = matches.get(row['key'])
        if not m:
            continue
        for rec in row['s'].split(';') if row['s'] else []:
            parts = rec.split(',')
            pid, vals = parts[0], parts[1:]
            r = {}
            for k, v in zip(SHOT_FIELDS, vals):
                if v == '':
                    r[k] = None
                elif k in INT:
                    try:
                        r[k] = int(v)
                    except ValueError:
                        r[k] = None
                else:
                    r[k] = v
            g, _, p = pid.partition('.')
            r['match'], r['date'], r['level'], r['vs'] = m['key'], m['date'], m['level'], m.get('vs')
            r['levelName'], r['newAI'] = called.get(m['level'], str(m['level'])), m.get('newAI')
            r['point'] = f"{m['key']}|{g}|{p}"
            r['pointWon'] = won.get(r['point'])
            for k in ('speed', 'inSpeed'):
                if r.get(k) is not None:
                    r[k] = r[k] / 10
            if r.get('up') is not None:
                r['up'] = r['up'] / 10
            cls = r.get('cls') or '-----'
            r['spinIn'], r['side'], r['depth'], r['paceIn'], r['curveIn'] = (cls + '-----')[:5]
            out.append(r)
    return out


# ---------------------------------------------------------------- filters and stats -----------------------------------
def _match(r, f):
    for k, want in f.items():
        if want is None:
            continue
        if k == 'since':
            if r['date'] < want:
                return False
        elif k == 'until':
            if r['date'] > want:
                return False
        elif k == 'after':      # matches that started after a moment ('YYYY-MM-DD HH:MM:SS'; a match's key is its start)
            if r['match'] <= want:
                return False
        elif k == 'upto':       # matches that started at or before a moment
            if r['match'] > want:
                return False
        elif k == 'in_speed_min':
            if r.get('inSpeed') is None or r['inSpeed'] < want:
                return False
        elif k == 'in_speed_max':
            if r.get('inSpeed') is None or r['inSpeed'] >= want:
                return False
        elif k == 'speed_min':
            if r.get('speed') is None or r['speed'] < want:
                return False
        elif k == 'speed_max':
            if r.get('speed') is None or r['speed'] >= want:
                return False
        elif k == 'first':      # matches from a moment on, that one included: the plan's recent window
            if r['match'] < want:
                return False
        elif k == 'kind':       # one kind of ball (kinds.kind), every ball of it: what a plan item counts
            if kinds.kind(r) != want:
                return False
        elif k == 'rally':      # rally shots: the player's shots after the serve and the return (n >= 3)
            if (r.get('n') or 0) < 3 if want else (r.get('n') or 0) >= 3:
                return False
        else:
            v = r.get({'spin_in': 'spinIn', 'pace_in': 'paceIn', 'in_shot': 'inShot', 'curve_in': 'curveIn', 'curve': 'sk'}.get(k, k))
            if isinstance(want, (list, tuple, set)):
                if v not in want:
                    return False
            elif v != want:
                return False
    return True


def select(rows, filt):
    return [r for r in rows if _match(r, filt or {})]


def _band(v, edges, unit):
    """The name of the band v falls in (names.band gives its index), with its numbers."""
    i = names.band(v, edges)
    if i is None:
        return 'unknown'
    if i == 0:
        return f'under {edges[0]}{unit}'
    return f'{edges[i - 1]}{unit} or more' if i == len(edges) else f'{edges[i - 1]}-{edges[i]}{unit}'


GROUPS = {
    'shot': lambda r: SHOT_NAME.get(r['shot'], r['shot']),
    'spin_in': lambda r: SPIN_NAME.get(r['spinIn'], 'unknown spin'),
    'side': lambda r: SIDE_NAME.get(r['side'], r['side']),
    'depth': lambda r: DEPTH_NAME.get(r['depth'], r['depth']),
    'curve_in': lambda r: CURVE_NAME.get(r['curveIn'], 'unknown sidespin'),
    'curve': lambda r: MY_CURVE_NAME.get(r.get('sk') or '-', 'unknown sidespin'),
    'pace_in': lambda r: f'incoming fast ({FAST} m/s or more)' if r['paceIn'] == 'f' else f'incoming slow (under {FAST} m/s)' if r['paceIn'] == 's' else 'unknown',
    'speed_band': lambda r: _band(r.get('speed'), names.SPEED_EDGES, ' m/s'),
    'in_speed_band': lambda r: _band(r.get('inSpeed'), names.SPEED_EDGES, ' m/s'),
    'miss': lambda r: 'landed' if r['ok'] else _miss(r.get('miss')),
    'rise': lambda r: {'r': 'still rising at contact', 'f': 'already falling at contact'}.get(r.get('rise'), 'unknown'),
    'timing_band': lambda r: _band(r.get('since'), TIME_MS, ' ms after bounce'),
    'role': lambda r: {'S': 'serve', 'R': 'return', 'A': 'rally shot'}.get(r['role'], r['role']),
    'date': lambda r: r['date'],
    'level': lambda r: f"level {r['levelName']}",
    'third': lambda r: 'third ball' if r.get('n') == 3 else 'later rally shot' if (r.get('n') or 0) > 3 else 'serve or return',
}


def _med(xs):
    xs = [x for x in xs if x is not None]
    return round(statistics.median(xs), 1) if xs else None


def cliffs_delta(a, b):
    """P(a > b) - P(a < b) over all pairs: how far apart two groups are, whatever their spread (None below 10 each)."""
    from bisect import bisect_left, bisect_right
    a = [x for x in a if x is not None]
    b = sorted(x for x in b if x is not None)
    if len(a) < 10 or len(b) < 10:
        return None
    gt = lt = 0
    for x in a:
        gt += bisect_left(b, x)                 # b below x
        lt += len(b) - bisect_right(b, x)       # b above x
    return (gt - lt) / (len(a) * len(b))


def effect(a, b):
    """A word for how different two groups are (Romano et al.'s thresholds for Cliff's delta)."""
    d = cliffs_delta(a, b)
    if d is None:
        return 'too few to tell'
    d = abs(d)
    return 'no real difference' if d < 0.147 else 'small difference' if d < 0.33 else \
        'medium difference' if d < 0.474 else 'large difference'


def summary(rs, landed_ref=None):
    """Shots the player touched (n, landed, how the misses missed, ball measurements), and separately the balls they
    never reached (not counted in n or landed, as on the dashboard's plan). landed_ref: for a group of misses only (one
    kind of miss), the landed balls to set them against in landed_vs_missed (vs_landed_of_all True)."""
    unreached = sum(1 for r in rs if r.get('miss') == 'x')
    rs = [r for r in rs if r.get('miss') != 'x']
    n = len(rs)
    if not n:
        return {'n': 0, 'not_reached': unreached}
    ok = sum(r['ok'] for r in rs)
    miss = Counter(_miss(r.get('miss'), 'unknown') for r in rs if not r['ok'])
    landed, missed = [r for r in rs if r['ok']], [r for r in rs if not r['ok']]
    ref = bool(landed_ref and missed and not landed)
    landed = landed_ref if ref else landed
    s = {'n': n, 'landed': ok, 'landed_pct': round(100 * ok / n, 1), 'not_reached': unreached,
         'misses': dict(miss.most_common()),
         'speed_ms': _med(r.get('speed') for r in rs if r.get('miss') != 'x'),
         'topspin_rps': _med(r.get('top') for r in rs if r.get('miss') != 'x'),
         'launch_angle_deg': _med(r.get('up') for r in rs),
         'contact_height_cm': _med(r.get('cy') for r in rs),
         'contact_from_net_cm': _med(-r['cz'] if r.get('cz') is not None else None for r in rs),
         'ms_after_bounce': _med(r.get('since') for r in rs),
         'rising_pct': round(100 * sum(r.get('rise') == 'r' for r in rs) / max(1, sum(r.get('rise') in ('r', 'f') for r in rs)), 1),
         'incoming_speed_ms': _med(r.get('inSpeed') for r in rs),
         'incoming_spin_rps': _med(r.get('inTop') for r in rs)}
    if landed and missed:
        fields = (('speed_ms', lambda r: r.get('speed')), ('launch_angle_deg', lambda r: r.get('up')),
                  ('contact_height_cm', lambda r: r.get('cy')), ('ms_after_bounce', lambda r: r.get('since')),
                  ('contact_from_net_cm', lambda r: -r['cz'] if r.get('cz') is not None else None))
        s['landed_vs_missed'] = {k: [_med(f(r) for r in landed), _med(f(r) for r in missed)] for k, f in fields}
        s['landed_vs_missed_effect'] = {k: effect([f(r) for r in landed], [f(r) for r in missed]) for k, f in fields}
        if ref:
            s['vs_landed_of_all'] = True
    won = [r['pointWon'] for r in rs if r.get('pointWon') is not None]
    if won:
        s['point_won_pct'] = round(100 * sum(won) / len(won), 1)
    return {k: v for k, v in s.items() if v is not None}


def stats(rows, filt=None, by=None, min_n=10):
    """The investigation tool: rows matching filt, overall and grouped by one of GROUPS."""
    rs = select(rows, filt)
    out = {'filter': filt or {}, 'all': summary(rs)}
    if by:
        if by not in GROUPS:
            raise ValueError(f'by must be one of {", ".join(GROUPS)}')
        g = defaultdict(list)
        for r in rs:
            g[GROUPS[by](r)].append(r)
        out['by'] = by
        # a kind of miss is set against all the landed balls ("into the net: met later than the landed balls")
        ref = [r for r in rs if r['ok'] and r.get('miss') != 'x'] if by == 'miss' else None
        sums = ((k, summary(v, ref)) for k, v in sorted(g.items(), key=lambda kv: -len(kv[1])))
        out['groups'] = {k: sm for k, sm in sums if sm.get('n', 0) >= min_n}
    return out


# ---------------------------------------------------------------- metrics --------------------------------------------
def _rate(rs, num):
    rs = list(rs)
    return (round(100 * sum(1 for r in rs if num(r)) / len(rs), 1), len(rs)) if rs else (None, 0)


HIT = ['S', 'D', 'L', 'P', 'C', '-']     # shots the player actually hit, '-' one the log has no state after (X: never touched)
# Offered to the AI beside the plan's measures, for narrower targets.
METRICS = {
    'bh_return_landed': {'label': 'Returns landed when the AI serves to your backhand side', 'filter': {'role': 'R', 'n': 2, 'side': 'B'}, 'value': 'landed'},
    'return_vs_backspin_landed': {'label': 'Returns landed against backspin serves (heavy or light)', 'filter': {'role': 'R', 'n': 2, 'spin_in': ['B', 'b']}, 'value': 'landed'},
    'return_vs_topspin_landed': {'label': 'Returns landed against topspin serves (heavy or not)', 'filter': {'role': 'R', 'n': 2, 'spin_in': ['t', 'T']}, 'value': 'landed'},
    'return_net_share': {'label': 'Returns that did not get over the net (share of all returns)', 'filter': {'role': 'R', 'n': 2}, 'value': 'net', 'lower_is_better': True},
    'return_long_share': {'label': 'Returns that went long (share of all returns)', 'filter': {'role': 'R', 'n': 2}, 'value': 'long', 'lower_is_better': True},
    'third_ball_landed': {'label': 'Third balls landed (your shot after your serve and their return)', 'filter': {'n': 3}, 'value': 'landed'},
    'rally_landed': {'label': 'All rally shots landed', 'filter': {'rally': True}, 'value': 'landed'},
    'rally_net_share': {'label': 'Rally shots that did not get over the net (share of all rally shots)', 'filter': {'rally': True}, 'value': 'net', 'lower_is_better': True},
    'rally_long_share': {'label': 'Rally shots that went long (share of all rally shots)', 'filter': {'rally': True}, 'value': 'long', 'lower_is_better': True},
    'fast_ball_reached': {'label': f"Fast balls ({FAST} m/s or more) you got your bat to", 'filter': {'rally': True, 'in_speed_min': FAST}, 'value': 'reached'},
    'serve_landed': {'label': 'Serves landed', 'filter': {'role': 'S'}, 'value': 'landed'},
}
# The six measures the plan had before its items were kinds of ball (fh, easy, steady, fast, bh, serve), with the
# definitions they had (these count only balls the player touched). They are not offered to the AI; they are here so that
# a plan kept then, whose targets name them, is judged as before (plans.judge), and none of them is a measure D1 renamed
# without saying so (plans.RENAMED_V2 does that: 'serve').
LEGACY = {
    'fh': {'label': "Returns landed when the AI serves to the middle or your forehand side",
           'filter': {'role': 'R', 'n': 2, 'side': ['F', 'M', '-'], 'shot': HIT}, 'value': 'landed'},
    'easy': {'label': f"Rally shots hit at {FAST} m/s or more when the AI's ball comes in under {FAST} m/s",
             'filter': {'rally': True, 'in_speed_max': FAST, 'shot': HIT}, 'value': 'pace'},
    'steady': {'label': f"Rally shots landed when the AI's ball comes in under {FAST} m/s",
               'filter': {'rally': True, 'in_speed_max': FAST, 'shot': HIT}, 'value': 'landed'},
    'fast': {'label': f"Rally shots landed when the AI's ball arrives at {FAST} m/s or more",
             'filter': {'rally': True, 'in_speed_min': FAST, 'shot': HIT}, 'value': 'landed'},
    'bh': {'label': 'Points won when the AI serves to your backhand side',
           'filter': {'role': 'R', 'n': 2, 'side': 'B', 'shot': HIT}, 'value': 'point_won'},
    'serve': {'label': 'Serves hit with heavy topspin', 'filter': {'role': 'S'}, 'value': 'topspin'},
}
VALUES = {
    'landed': lambda r: r['ok'] == 1,
    'pace': lambda r: (r.get('speed') or 0) >= FAST,
    'topspin': lambda r: r.get('kind') == 'T',      # id kept for saved specs: it means heavy topspin (names.spin_kind)
    'net': lambda r: not r['ok'] and r.get('miss') in NOT_OVER,
    'long': lambda r: not r['ok'] and r.get('miss') == 'l',
    'reached': lambda r: r.get('miss') != 'x',
}


def item_metric(key, label=None):
    """A plan item's measure: the share landed of every ball of its kind (key is kinds.key's), a try being a ball the player
    hit or one that got past them, as the plan counts it. ValueError when key is not a kind's."""
    kind = kinds.parse(key)
    return {'label': label or f'{drills.short(kind)}: share of these balls landed', 'filter': {'kind': kind}, 'value': 'landed'}


def metric_id(v):
    """The metric key a target names: 'M-fh' as the brief lists it, or 'fh'. Only a leading M- goes (a kind's key holds
    'M-' where the ball came to the middle)."""
    v = str(v or '').strip().strip('[] ')
    return v[2:] if v.startswith('M-') else v


def metric(key):
    """The spec of a metric by its key, or None: one the brief offers, one of the plan's old six, or a kind of ball's."""
    key = metric_id(key)
    if key in METRICS or key in LEGACY:
        return METRICS.get(key) or LEGACY[key]
    try:
        return item_metric(key)
    except ValueError:
        return None


def tally(rows, key_or_spec, since=None, until=None, level=None, after=None, upto=None, first=None):
    """A metric over the rows (optionally a date window, matches after a moment and up to one, matches from one on, and AI
    level) as counts: (hits, tries). A spec may be a metric's key (metric) or {'filter': {...}, 'value': one of VALUES or
    'point_won'}."""
    spec = metric(key_or_spec) if isinstance(key_or_spec, str) else key_or_spec
    if spec is None:
        raise KeyError(key_or_spec)
    f = dict(spec['filter'], since=since, until=until, level=level, after=after, upto=upto, first=first)
    rs = select(rows, f)
    if spec['value'] == 'point_won':
        rs = [r for r in rs if r.get('pointWon') is not None]
        num = lambda r: r['pointWon'] == 1      # noqa: E731
    elif spec['value'] in VALUES:
        num = VALUES[spec['value']]
    else:
        raise ValueError(f"value must be one of {', '.join(VALUES)} or point_won")
    return sum(1 for r in rs if num(r)), len(rs)


def measure(rows, key_or_spec, since=None, until=None, level=None, after=None, upto=None, first=None):
    """A metric over the rows, as tally counts it: (percent to one decimal, tries); (None, 0) without a try."""
    hits, n = tally(rows, key_or_spec, since, until, level, after, upto, first)
    return (round(100 * hits / n, 1), n) if n else (None, 0)


# ---------------------------------------------------------------- investigations --------------------------------------
# What to break down for a plan item's balls, by the family of its kind (drills.FAMILIES): the breakdowns worth reading,
# and the ones the detailed brief adds. A kind fixes the ball's spin (and a return's side, depth and sidespin), so those
# are never broken down; what is left is how the ball came (its speed, depth or side), what the player did with it
# (shot, speed, timing after the bounce, rising or falling) and how its misses missed.
RETURNS = (['shot', 'in_speed_band', 'speed_band', 'miss'], ['timing_band', 'rise'])
CHOPS = (['shot', 'side', 'depth', 'speed_band', 'miss'], ['timing_band', 'rise', 'in_speed_band'])
BREAKDOWNS = {
    'chop-heavy': CHOPS, 'chop-light': CHOPS, 'return-back': RETURNS, 'return-top': RETURNS,
    'rally-fast': (['shot', 'timing_band', 'depth', 'miss'], ['rise', 'in_speed_band', 'speed_band']),
    'rally-slow': (['shot', 'speed_band', 'depth', 'miss'], ['timing_band', 'rise', 'in_speed_band']),
}


def investigate(rows, key, first=None, level=None, extra=False, breakdowns=True):
    """One plan item's balls (the kind its key names): overall, and broken down by the groups worth reading for its
    family (extra: the detailed brief's more; breakdowns False: overall only)."""
    kind = kinds.parse(key)
    base, more = BREAKDOWNS[drills.family(kind).id]
    groups = (base + [g for g in more if g not in base] if extra else base) if breakdowns else []
    f = {'kind': kind, 'first': first, 'level': level}
    return {'item': key, 'overall': stats(rows, f)['all'], 'breakdowns': {g: stats(rows, f, g)['groups'] for g in groups}}


# ---------------------------------------------------------------- the pack -------------------------------------------
# What each length of the brief holds. Standard is the one tested most: every item investigated, eight sessions,
# the eight kinds of ball missed most. Short is for a small model: breakdowns and ball machine presets only on the
# items worth practising (PLAN_ON, or the two worth most), five sessions. Detailed adds more breakdowns, sessions
# and kinds of ball.
PLAN_ON = 0.15      # points a match: an item worth this much or more is worth practising (books, short brief)
LENGTHS = {
    'short': {'sessions': 5, 'missed': 5, 'breakdowns': 'worth', 'extra': False},
    'standard': {'sessions': 8, 'missed': 8, 'breakdowns': 'all', 'extra': False},
    'detailed': {'sessions': 20, 'missed': 12, 'breakdowns': 'all', 'extra': True},
}


def _worth(r):
    return r.get('gain') or 0


OLD_BUILD = ('the data was built by an earlier version of the dashboard: rebuild it first (import your logs again, or run '
             'elevendash build)')


def built_before(build):
    """Whether the build was made by a version before 2.1, which wrote no plan_window (nor combos): its plan was six
    fixed items, so the brief and the ball machine wait for a rebuild."""
    return not os.path.exists(os.path.join(build, 'plan_window.json'))


def pack(build, history=None, length='standard'):
    """The facts for a brief, as JSON with an id on every fact: P the plan's items (one for each kind of ball the player
    fails clearly more than other balls that came just as fast: none for a player with no such kind, and then the brief
    stands on the findings, the balls missed most and the sessions), F match-level facts, G kinds of ball missed most, I
    investigations of each item, M metrics, S sessions, H earlier plans and what happened since. An item's measure is the
    share landed of every ball of its kind, over the plan's recent window at the plan's level, the same balls the plan
    counts. Returns (pack, the player's shots against the AI). ValueError when the build has no plan level yet (no
    matches against the AI at one level)."""
    if length not in LENGTHS:
        raise ValueError(f'length must be one of {", ".join(LENGTHS)}')
    d = LENGTHS[length]
    plan = sorted(_rows(build, 'plan'), key=lambda r: r['rank'])
    window = next(iter(_rows(build, 'plan_window')), None)
    if window is None and built_before(build):
        raise ValueError(OLD_BUILD)
    if window is None:
        raise ValueError('there is no training plan yet: it needs matches against the AI at one level')
    level = window['level']
    since, first = window['recentFrom'], window['recentSince']      # the plan's recent window: matches from `first` on
    rows = [r for r in shots(build) if r.get('vs') == 'AI']
    called, counted = level_names(build), [r for r in _rows(build, 'patches') if r['level'] == level and r['on']]
    machine = _rows(build, 'plan_machine')
    findings = [f for f in _rows(build, 'findings') if f['key'] != 'main']
    main = next((f for f in _rows(build, 'findings') if f['key'] == 'main'), {})
    groups = sorted((g for g in _rows(build, 'shot_groups') if g.get('scope') == 'recent' and g.get('level') == level),
                    key=lambda g: g['rank'])[:d['missed']]
    sessions = _rows(build, 'sessions')[-d['sessions']:]
    top = {r['key'] for r in sorted(plan, key=_worth, reverse=True)[:2]}
    deep = {r['key'] for r in plan if d['breakdowns'] == 'all' or _worth(r) >= PLAN_ON or r['key'] in top}
    p = {'schema': 'elevendash.evidence/1', 'length': length,
         'data_until': max((m['date'] + ' ' + (m.get('end') or '')) for m in _rows(build, 'matches')),
         'player': {'hand': main.get('hand'), 'level': level, 'patches': [r['patch'] for r in counted if r['patch']],
                    'ai': sorted({'new' if r['newAI'] else 'old' for r in counted}), 'level_matches': window['levelMatches'],
                    'level_wins': window['levelWins'], 'recent_point_rate': window['recentRate'],
                    'recent_window': {'from': since, 'to': window['recentTo'], 'sessions': window['recentSessions'],
                                      'points': window['recentPoints']},
                    'note': 'Eleven Table Tennis is a VR game. All numbers come from the ball as the game logs it: '
                            'position, speed and spin at each contact and bounce. The game does not log the player\'s '
                            'body, grip, racket angle or swing.'},
         'coverage': _coverage(window), 'serve': None,
         'plan': [], 'lately': [], 'findings': [], 'missed': [], 'combos': [], 'sessions': [], 'investigations': {}, 'metrics': {}, 'history': []}
    for r in plan:
        e = {'id': f"P{r['rank']}", 'key': r['key'], 'family': drills.family(kinds.parse(r['key'])).id, 'title': r['title'],
             'now_pct': r['now'], 'tries': r['nowTries'], 'target_pct': r['target'], 'before_pct': r['was'],
             'all_matches_pct': r['all'], 'worth_points_per_match': r['gain'], 'status': r['status'],
             'judged_on_recent': r['scope'] == 'recent',
             'machine_presets': _presets(machine, r['key'], lambda m: f"P{r['rank']}-{m['kind'].replace(' ', '')}"),
             'presets_shown': r['key'] in deep, 'investigation': f"I-P{r['rank']}"}
        p['plan'].append(e)
        p['investigations'][e['investigation']] = investigate(rows, r['key'], first=first, level=level, extra=d['extra'],
                                                              breakdowns=r['key'] in deep)
    for r in sorted(_rows(build, 'plan_lately'), key=lambda r: r['rank']):
        p['lately'].append({'id': f"L{r['rank']}", 'key': r['key'], 'ball': r['title'], 'missed_pct': r['rate'],
                            'same_speed_others_pct': r['usual'], 'worth_points_per_match': r['gain']})
    for i, f in enumerate(sorted(findings, key=lambda f: (f.get('flat', 0), f['rank'])), 1):
        p['findings'].append({'id': f'F{i}', 'text': f.get('text') or f.get('levelText'), 'clear': not f.get('flat')})
    for i, g in enumerate(groups, 1):
        p['missed'].append({'id': f'G{i}', 'ball': g['label'], 'missed': g['failed'], 'of': g['n'], 'rate_pct': g['rate'],
                            'same_speed_others_pct': g['usual'], 'kind_key': g['id'], 'clear': g['clear'], 'extra_misses_per_match': g['extra'],
                            'how': _how(g)})
    for c in _rows(build, 'plan_combos'):      # two balls of the AI's in a row, for a drill that plays them in order
        p['combos'].append({'id': f"K{c['rank']}", 'key': c['key'], 'ball': c['title'], 'points': c['points'], 'won_pct': c['rate'],
                            'others_won_pct': c['restRate'], 'lost_points_per_match': c['costs'],
                            'machine_presets': _presets(machine, c['key'], lambda m: f"K{c['rank']}-{m['order']}")})
    for s in sessions:
        p['sessions'].append({'id': f"S{s['n']}", 'date': s['date'], 'level': s['levels'] if s.get('alike', s['matches']) < s['matches'] else called.get(s['level'], s['level']), 'matches_won': f"{s['wins']}/{s['matches']}",
                              'point_pct': s['pointRate'], 'returns_landed_pct': s.get('returnsLanded'),
                              'rally_landed_pct': s.get('rallyLanded'), 'serve_point_pct': s.get('servePointRate'),
                              'return_point_pct': s.get('returnPointRate')})
    specs = {e['key']: item_metric(e['key'], f"{e['title']} (share landed)") for e in p['plan']}
    items = {e['key']: e for e in p['plan']}
    for k, spec in list(specs.items()) + list(METRICS.items()):
        v, n = measure(rows, spec, first=first, level=level)
        if n:
            p['metrics'][k] = {'id': f'M-{k}', 'label': spec['label'], 'now_pct': v, 'tries': n,
                               'lower_is_better': spec.get('lower_is_better', False), 'window': f'{since} on, level {level}'}
            if k in items:      # an item's measure at or above the plan's own target may be held there (checks)
                t = items[k]['target_pct']
                p['metrics'][k].update(dashboard_target_pct=t, at_target=t is not None and v >= t)
    p['serve'] = _serve(window, p['metrics'].get('serve_landed'))
    p['history'] = history or []
    return p, rows


def _coverage(window):
    if not all(k in window for k in ('facedBalls', 'comparedBalls', 'unknownBalls')):
        return None
    return {'faced': window['facedBalls'], 'compared': window['comparedBalls'], 'unknown': window['unknownBalls']}


def _coverage_line(c):
    if c['faced'] <= 0:
        return None
    return (f"COVERAGE: over every match at this level, the measures compared {c['compared']:,} of the {c['faced']:,} balls "
            f"that came at the player ({100 * c['compared'] / c['faced']:.1f}%). {c['unknown']:,} could not be placed "
            f"(missing their speed, spin, side or depth); the other {c['faced'] - c['compared'] - c['unknown']:,} were of a kind "
            'too rare to rate or in a speed band with too few other balls. Serves are not compared.')


def _serve(window, landed):
    sv = {}
    if landed:
        sv.update(landed_pct=landed['now_pct'], serves=landed['tries'])
    if 'lostServe' in window and 'lostPerMatch' in window:
        sv.update(lost_to_serve_per_match=window['lostServe'], lost_per_match=window['lostPerMatch'])
    return sv or None


def _serve_line(sv):
    bits = []
    if 'landed_pct' in sv:
        bits.append(f"in the recent window serves landed {sv['landed_pct']}% of {sv['serves']}")
    if 'lost_per_match' in sv:
        bits.append(f"the player lost {sv['lost_to_serve_per_match']} of the {sv['lost_per_match']} points lost a match to "
                    'their own serve faults (counted from the points, not an estimate of what a better serve would win)')
    return ('[SV] YOUR OWN SERVE, which no measure covers (the measures compare balls that came at the player): '
            + '; '.join(bits) + '.')


def _fmt_summary(s):
    if not s.get('n'):
        return 'no shots'
    bits = [f"n={s['n']} touched", f"landed {s['landed_pct']}%"]
    if s.get('not_reached'):
        bits.append(f"plus {s['not_reached']} balls not reached")
    if s.get('misses'):
        bits.append('misses: ' + ', '.join(f'{k} {v}' for k, v in s['misses'].items()))
    for k, lab in (('speed_ms', 'speed m/s'), ('topspin_rps', 'topspin r/s'), ('launch_angle_deg', 'launch angle deg'),
                   ('contact_height_cm', 'contact height cm'), ('contact_from_net_cm', 'contact distance from net cm'),
                   ('ms_after_bounce', 'ms after bounce'), ('rising_pct', '% still rising at contact'),
                   ('incoming_speed_ms', 'incoming m/s'), ('incoming_spin_rps', 'incoming spin r/s'), ('point_won_pct', 'points won %')):
        if s.get(k) is not None:
            bits.append(f'{lab} {s[k]}')
    if s.get('landed_vs_missed'):
        eff = s.get('landed_vs_missed_effect') or {}
        lab = 'all landed balls vs these misses, medians: ' if s.get('vs_landed_of_all') else 'landed vs missed medians: '
        bits.append(lab + '; '.join(
            f'{k} {a} vs {b}' + (f' ({eff[k]})' if k in eff else '') for k, (a, b) in s['landed_vs_missed'].items()))
    return ', '.join(bits)


def _presets(machine, key, name):
    """The ball machine presets of a plan item or a combo (plan_machine's rows of its key, in their order), as the brief
    gives them; name: a row's id in the brief."""
    return [{'id': name(m), 'kind': m['kind'], 'share_pct': m['share'], 'speed_ms': m['speed'], 'topspin_rps': m['tb'],
             'every_s': m['every'], 'position_m': [m['x'], m['y'], m['z']], 'angles_deg': [m['h'], m['v']]}
            for m in sorted(machine, key=lambda m: m['order']) if m['item'] == key]


def _preset_line(m):
    return (f"   ball machine preset [{m['id']}]: {m['kind']} ({m['share_pct']}% of these balls), {m['speed_ms']} m/s, "
            f"{m['topspin_rps']} r/s topspin (negative = backspin), one ball every {m['every_s']} s")


def _how(g):
    """How the balls of a shot group were missed, named as MISS_NAME names them."""
    names = (('net', 'into the net'), ('own', 'own side of the table'), ('short', 'short of the net'), ('long', 'long'),
             ('wide', 'wide'), ('unreached', 'unreached'))
    return {name: g[k] for k, name in names if g.get(k)}


def _pct(v, none='unknown'):
    return none if v is None else f'{v}%'


def _plan_line(e):
    """One plan item: the ball it is about, then its numbers."""
    now = (f"now {e['now_pct']}% landed of {e['tries']} balls" if e['tries'] else
           'no ball of this kind came in the recent window, so there is no now')
    return (f"[{e['id']}] {e['title']}. {now.capitalize()}, target {_pct(e['target_pct'])}, before "
            f"{_pct(e['before_pct'], 'unknown: too few balls then')}, landing them as well as balls that came just as fast "
            f"is worth {e['worth_points_per_match']} "
            f"points/match. Status: {e['status']}"
            + ('.' if e.get('judged_on_recent', True) or e['status'] != 'working' else
               ': too few of these balls in the recent window to tell whether it is fixed.'))


def text(p):
    """The pack as compact text for the brief, every line starting with its fact id. Measured facts only, without the
    dashboard's conclusions (its plan reasons, drills and finding headlines), so the player's AI chooses what to coach
    from the numbers; a plan item is named by its ball. Each landed-vs-missed median says how different the two groups
    really are (Cliff's delta in words: no real, small, medium, large difference)."""
    pl = p['player']
    on = f", counting the game's patches {', '.join(reversed(pl['patches']))}" if pl.get('patches') else ''
    out = [f"PLAYER: {pl['hand'] or 'unknown'}-handed, plays the game's AI at level {pl['level']} "
           f"({pl['level_wins']} of {pl['level_matches']} matches won at this level{on}). Recent window {pl['recent_window']['from']} "
           f"to {pl['recent_window']['to']}: {pl['recent_window']['points']} points, {pl['recent_point_rate']}% won. "
           f"Data until {p['data_until']}.", 'MEASUREMENT LIMITS: ' + pl['note']]
    line = p.get('coverage') and _coverage_line(p['coverage'])
    out += ([line] if line else []) + [MISS_LEGEND, SPIN_LEGEND, '']
    if p['plan']:
        out.append('MEASURES (recent window): one for each kind of ball the player misses or does not reach clearly more '
                   'often than other balls that came just as fast. Its measure is the share of those balls landed, every '
                   'ball of the kind counting (hit or not reached). Each has what it is now, the dashboard\'s target (landing '
                   'these about as well as balls that came just as fast), before, and what landing them as well as those '
                   'balls would be worth in points a match:')
    else:
        out.append('MEASURES: none. No kind of ball is missed or not reached clearly more often than other balls that came '
                   'just as fast, so the plan has no item (no P ids): coach from the facts below.')
    for e in p['plan']:
        out.append(_plan_line(e))
        if e.get('presets_shown', True):
            out += [_preset_line(m) for m in e['machine_presets']]
    if p.get('serve'):
        out += ['', _serve_line(p['serve'])]
    if p.get('lately'):
        out += ['', f'WORSE LATELY (clear in the recent window, with a gap of {100 * kinds.GAP_MIN:g} points or more in the sessions just before it '
                'too, but not clear over every match, so not a measure; facts only, never a plan item):']
        out += [f"[{e['id']}] {e['ball']}: missed {e['missed_pct']}% lately, other balls as fast {e['same_speed_others_pct']}%, "
                f"worth {e['worth_points_per_match']} points/match if landed as well as those" for e in p['lately']]
    if p['findings']:
        out += ['', 'MATCH-LEVEL FACTS:']
        out += [f"[{f['id']}] {f['text']}" + ('' if f['clear'] else ' (no clear difference)') for f in p['findings']]
    if p['missed']:
        out += ['', 'BALLS MISSED MORE THAN OTHER BALLS THAT CAME AS FAST (recent window):']
        out += [f"[{g['id']}] {g['ball']}: missed {g['missed']} of {g['of']} ({g['rate_pct']}%, other balls as fast {g['same_speed_others_pct']}%), "
                f"{g['extra_misses_per_match']} extra misses/match{'' if g['clear'] else ' (not clearly beyond chance)'}; how: {g['how']}" for g in p['missed']]
    if p.get('combos'):
        out += ['', 'TWO AI BALLS IN A ROW WHOSE POINTS ARE WON CLEARLY LESS OFTEN THAN OTHERS THAT GOT AS FAR (all matches at the '
                'plan level; the player can put each on the ball machine as a drill of its two balls, played in order; facts '
                'only: they are not plan items, so a focus is never about one and its practice counts for no item):']
        for c in p['combos']:
            out.append(f"[{c['id']}] {c['ball']}: won {c['won_pct']}% of {c['points']} points (others that got as far "
                       f"{c['others_won_pct']}%), about {c['lost_points_per_match']} points lost/match")
            # its balls without an id: a focus's ball machine drill names a plan item's preset, whose practice the
            # follow-up counts for that item
            out += [_preset_line(m).replace(f"ball machine preset [{m['id']}]", f'ball {i}') for i, m in enumerate(c['machine_presets'], 1)]
    if p['investigations']:
        out += ['', 'INVESTIGATIONS OF EACH MEASURE (recent window, plan level; ball measurements only; n counts the balls '
                'the player touched, the balls never reached are added beside it):']
        for iid, inv in p['investigations'].items():
            out.append(f"[{iid}] overall: {_fmt_summary(inv['overall'])}")
            for g, groups in inv['breakdowns'].items():
                for name, s in groups.items():
                    out.append(f"[{iid}/{g}={name}] {_fmt_summary(s)}")
    out += ['', 'METRICS a target can be set on, by the key after M- (current value, recent window):']
    items = {e['key']: e for e in p['plan']}
    for k, m in p['metrics'].items():
        line = f"[{m['id']}] {m['label']}: {m['now_pct']}% of {m['tries']}" + (' (lower is better)' if m['lower_is_better'] else '')
        out.append(line + (f"; the measure of {items[k]['id']}" if k in items else '')
                   + ("; at or above the dashboard's target already: a target here holds it at its now" if m.get('at_target') else ''))
    out += ['', 'RECENT SESSIONS:']
    out += [f"[{s['id']}] {s['date']} level {s['level']}: matches {s['matches_won']}, points {s['point_pct']}%, returns landed "
            f"{s['returns_landed_pct']}%, rally shots landed {s['rally_landed_pct']}%" for s in p['sessions']]
    if p['history']:
        out += ['', 'EARLIER PLANS AND WHAT HAPPENED SINCE:']
        out += [f"[{h['id']}] {h['text']}" for h in p['history']]
    return '\n'.join(out)
